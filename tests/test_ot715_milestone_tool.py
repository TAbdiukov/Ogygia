"""Diagnostic evidence readers must not infer native success from wrong fields."""
import importlib.util
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest
from PIL import Image

from ot715.display_views import VOICE_MEMO_VIEW, display_view, native_view_id
from ot715.startup_settings import arm
from test_ot715_factory_resources import firmware  # noqa: F401


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'validate_ot715_milestones.py'
spec = importlib.util.spec_from_file_location('ot715_milestone_tool', SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class ReadOnlyView:
    """Ordinary native-structure fixtures, never a phone/firmware checkpoint."""
    def __init__(self):
        self.bytes = bytearray(0x200000)
        self.seed32(0x030989A8,0x030A81F4)
        self.seed32(0x030989AC,0x0309E0A0)

    def seed32(self,address,value):
        self.seed(address,value.to_bytes(4,'little'))

    def seed(self,address,value):
        offset=address-0x03000000
        self.bytes[offset:offset+len(value)]=value

    def read(self,address,length):
        assert 0x03000000 <= address <= 0x03200000-length
        return self.bytes[address-0x03000000:address-0x03000000+length]

    def u32(self,address):
        return int.from_bytes(self.read(address,4),'little')


def test_native_voice_memo_record_uses_warning_and_returns_to_tools(firmware, tmp_path):
    args = SimpleNamespace(firmware=firmware, config=None, sound_diagnostics=None,
                           quantum=None, nvram=tmp_path / 'phone.nv', trace='dsp',
                           host_config=None, host_set=['timing_mode=deterministic'],
                           max_quanta=25_000, timeout=240)
    run = tool.Run(args, tmp_path / 'voice-memo')
    machine = run.machine
    success = False
    try:
        arm(machine, 'optimized-first')
        run.boot_home()
        for index in range(4):
            run.contact('down', f'carousel-tools-{index + 1}')
        run.contact('select', 'tools')
        run.choose_menu_entry(23, 'voice-memo')

        def memo_open():
            return native_view_id(machine) == VOICE_MEMO_VIEW

        run.until(memo_open, 'voice-memo-visible')
        assert display_view(machine) == 'Voice memo'
        for attempt in range(2):
            run.contact('select', f'record-{attempt}')
            run.until(lambda: native_view_id(machine) == 0x018E, f'warning-{attempt}')
            run.contact('select', f'dismiss-warning-{attempt}')
            run.until(memo_open, f'voice-memo-return-{attempt}')
        run.contact('back', 'back-to-tools')
        run.until(lambda: display_view(machine) == 'Tools', 'tools-visible')
        rows = map(json.loads, machine.sound_diagnostics.log_path.read_text(encoding='utf8').splitlines())
        recording = [row for row in rows if row['kind'] == 'voice_memo_record']
        assert [row['native_error_status'] for row in recording] == [1, 1]
        success = True
    finally:
        run.close(success=success)
    trace = (run.output / 'trace.jsonl').read_text(encoding='utf8')
    packets = [row['packet'] for row in map(json.loads, trace.splitlines())
               if row['event'] == 'mailbox_transaction']
    assert packets  # The native startup DSP traffic was observed.
    assert all(packet[0] != 0x030C for packet in packets)


def home_view():
    view=ReadOnlyView()
    view.seed32(0x030989B0,0x0309DB20)
    view.seed32(0x030989AC,0x0309DD74)
    view.seed(0x030989E4,b'\1\2')
    view.seed(0x030989EE,b'\2\x0a')  # Adjacent mode byte is not part of depth.
    view.seed(0x0309DB20,bytes((25,0,12,28)))
    return view


def test_menu_navigation_reobserves_native_list_after_physical_contact(monkeypatch):
    current = {'selected': 0, 'entries': [1, 24]}
    contacts = []
    observations = []
    run = SimpleNamespace(machine=object())
    monkeypatch.setattr(tool, 'native_menu', lambda machine: current)

    def until(predicate, label):
        nonlocal current
        observations.append(label)
        if current is None:
            assert not predicate()
            current = {'selected': 1, 'entries': [1, 24]}
        assert predicate()

    def contact(key, label):
        nonlocal current
        contacts.append((key, label))
        if key == 'down':
            current = None  # Original menu transition, not a sound blocker.

    run.until, run.contact = until, contact
    tool.Run.choose_menu_entry(run, 24, 'settings')
    assert contacts == [('down', 'settings-down'), ('select', 'settings')]
    assert observations == ['settings-filtered-list', 'settings-filtered-list']


def test_observation_retains_transaction_state_at_the_recorded_boundary():
    view = home_view()
    view.seed32(tool.GAME_STATE, 60)
    cpu = SimpleNamespace(reg=lambda index: 0, cpsr=0x33)
    machine = SimpleNamespace(cpu=cpu, time=7, quanta=9, read=view.read,
                              u32=lambda address: view.u32(address) if address >= 0x03000000 else 0)
    witness = {'prestart': {'released': False, 'allocation': [1, 2, 3]}}
    observation = tool.Run.event(SimpleNamespace(machine=machine), 'sound_release',
                                 key_stream=witness)
    witness['prestart']['released'] = True
    witness['prestart']['allocation'][0] = 99
    assert observation['key_stream']['prestart'] == {'released': False, 'allocation': [1, 2, 3]}
    assert (observation['time'], observation['quanta'], observation['state']) == (7, 9, 60)


def test_home_reader_uses_byte_depth_and_current_native_view_together():
    view=home_view()
    assert tool.home_fields(view)
    view.seed(0x030989EE,b'\3')
    assert not tool.home_fields(view)


@pytest.mark.parametrize('missing', [None, 'pending', 'baseline', 'unchecked', 'header',
                                     'view', 'callback', 'return', 'old_return'])
def test_language_selection_keeps_original_apply_baseline_and_awaits_native_return(missing):
    view = ReadOnlyView()
    context = 0x0309E484
    header = view.u32(0x030989A8)
    view.seed32(0x030989AC, context)
    view.seed32(header + 0x1C, 0x03D83AFB)
    view.seed(header + 0x2C, b'\1\0')
    view.seed(context + 12, b'\1\3')
    event = dict(name='language_choice_return', view=context, selected=1, checked=[1, 3])
    run = SimpleNamespace(machine=view, pending_language={}, events=[event])
    after = 0
    if missing == 'pending': run.pending_language[(0, 0, 0)] = {'popped': True}
    if missing == 'baseline': view.seed(context + 13, b'\1')
    if missing == 'unchecked': view.seed(context + 12, b'\3')
    if missing == 'header': view.seed(header + 0x2C, b'\3\0')
    if missing == 'view': view.seed32(0x030989AC, context + 32)
    if missing == 'callback': view.seed32(header + 0x1C, 0x03D572F5)
    if missing == 'return': event['name'] = 'language_choice_pop'
    if missing == 'old_return': after = 1
    before = bytes(view.bytes)
    assert tool.language_choice_committed(run, context, 1, 3, after=after) == (missing is None)
    assert bytes(view.bytes) == before


@pytest.mark.parametrize('missing', [None, 'only_setter', 'unrelated_nor', 'automatic',
                                     'package', 'locale', 'pending_nor', 'pending_fs', 'failed'])
def test_language_durability_requires_its_original_queued_record_commits(missing):
    events = [dict(name='record_durable', record=0x622B, value='01'),
              dict(name='record_durable', record=0x6205, value='04'),
              dict(name='record_durable', record=0x541C, value='656e00')]
    flash = SimpleNamespace(pending=None, failed=0, completed=9000)
    run = SimpleNamespace(machine=SimpleNamespace(flash=flash), events=events,
                          pending_setters={}, pending_fs_commits={})
    if missing == 'only_setter':
        for event in events: event['name'] = 'record_write_return'
    if missing == 'unrelated_nor':
        events[:] = [dict(name='fs_retired', record=0x541D, value='656e00')]
    if missing == 'automatic': events[0]['value'] = '00'
    if missing == 'package': events[1]['value'] = '90'
    if missing == 'locale': events[2]['value'] = '7a6800'
    if missing == 'pending_nor': flash.pending = {'operation': 'program'}
    if missing == 'pending_fs': run.pending_fs_commits[(1, 2)] = {'result': 0}
    if missing == 'failed': flash.failed = 1
    assert tool.language_nor_committed(run, after=0) == (missing is None)
    assert not tool.language_nor_committed(run, after=3)


@pytest.mark.parametrize('missing', [None, 'pending', 'return', 'callback', 'count',
                                     'lcd', 'pixels', 'old_settings_frame', 'view'])
def test_language_visibility_rejects_preloaded_fields_and_old_settings_frame(missing):
    view = ReadOnlyView()
    context = 0x0309E484
    header = view.u32(0x030989A8)
    view.seed32(0x030989AC, context)
    view.seed32(header + 0x1C, 0x03D83AFB)
    view.seed(header + 0x32, b'\4\0')
    frame = SimpleNamespace(raw=b'languages')
    view.display = SimpleNamespace(lcd_writes=30, changed={'main': 7}, frames={'main': frame})
    returned = dict(name='language_init_return', view=context, lcd_before=20,
                    changed_before=6, frame_before=tool.digest(b'settings'))
    run = SimpleNamespace(machine=view, pending_language_init={}, events=[returned])
    if missing == 'pending': run.pending_language_init[(0, 0, 0)] = {'popped': True}
    if missing == 'return': returned['name'] = 'language_init_pop'
    if missing == 'callback': view.seed32(header + 0x1C, 0x03D572F5)
    if missing == 'count': view.seed(header + 0x32, b'\0\0')
    if missing == 'lcd': view.display.lcd_writes = 20
    if missing == 'pixels': view.display.changed['main'] = 6
    if missing == 'old_settings_frame': frame.raw = b'settings'
    if missing == 'view': view.seed32(0x030989AC, context + 32)
    before = bytes(view.bytes)
    assert tool.language_visible(run, context) == (missing is None)
    assert bytes(view.bytes) == before


def test_external_original_filesystem_queue_copies_the_owned_record_before_return(firmware):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    machine.load_image(firmware, format='raw', base=0x03A00000); machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0, 0x60000, 'original copied FS memcpy/task', 'rwx', 0))
    machine.memory.map(MemoryRegion(0x03000000, 0x200000, 'isolated FS queue', 'rw', 0))
    image = Path(firmware).read_bytes()
    machine.write(0, image[0x507188:0x507188 + 0x60000])
    machine._code_hook = lambda callback, pc: machine.uc.hook_add(UC_HOOK_CODE, callback, begin=pc, end=pc)
    machine.time = 0; machine.w32(0x25D4, 0x1720)
    queue, metadata, source, node = 0x03010000, 0x03010400, 0x03010500, 0x03011000
    machine.w32(0x0308020C, queue)
    machine.write(queue + 0x16, bytes.fromhex('00100000ffff'))
    packet = bytes(8) + bytes.fromhex('2b0000000200fe00') + b'\4'
    machine.write(metadata, packet[:16]); machine.write(source, packet[16:])
    run = tool.Run.__new__(tool.Run)
    run.machine = machine; run.counts = Counter(); run.events = []
    run.pending_setters = {(0x03021000, 0x03DDA336, 0x1720):
                           dict(record=0x6205, value='04', length=1)}
    run.pending_fs_copies = {}; run.queued_records = {}; run.pending_fs_commits = {}
    run.code = {pc: machine.read(pc, 8) for pc in tool.PROBES}
    allocated = []
    def isolated_service(uc, address, size, data):
        if address == 0x03C41410:
            pointer = node if not allocated else node + 0x100
            allocated.append((pointer, machine.cpu.reg(1)))
            machine.w32(machine.cpu.reg(2), pointer)
        elif address == 0x03C13158:
            machine.w32(machine.cpu.reg(1), queue)
        machine.cpu.return_call(0)
    def completed(uc, address, size, data):
        machine.pending = ('stop', 'native_record_queued'); uc.emu_stop()
    hooks = [machine._code_hook(isolated_service, pc) for pc in
             (0x03C41410, 0x03C13158, 0x03C382E6, 0x03C382F8, 0x03C415D0)]
    for pc in (0x03C1323A, 0x03C0B736): hooks.append(machine._code_hook(run.observe, pc))
    hooks.append(machine._code_hook(completed, 0x03C0B736))
    original = machine.read(0x03C131A6, 0x140)
    machine.cpu.set_reg(0, queue); machine.cpu.set_reg(1, metadata)
    machine.cpu.set_reg(2, source); machine.cpu.set_reg(3, 16)
    machine.cpu.set_reg(13, 0x03020000); machine.cpu.set_reg(14, 0x03C0B737)
    machine.w32(0x03020000, 1); machine.w32(0x03020004, 0xFE)
    machine.cpu.branch(0x03C131A7)
    try:
        # Isolate allocator/locks/notification; original metadata and data
        # memcpy, linked insertion and success return still execute.
        assert machine.run(1, quantum=500) == 'native_record_queued'
        assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == 0x03020000
        assert machine.read(node + 8, 17) == packet
        assert allocated == [(node, 25)]
        assert run.queued_records[node + 8]['record'] == 0x6205
        assert run.queued_records[node + 8]['value'] == '04'
        assert not run.pending_fs_copies
        assert machine.read(0x03C131A6, 0x140) == original
    finally:
        for hook in hooks: machine.uc.hook_del(hook)


@pytest.mark.parametrize('selected,previous,expected',
                         [(1, 3, [(0x622B, 1), (0x6205, 4)]),
                          (1, 1, []), (3, 1, [(0x622B, 1), (0x6205, 0x90)])])
def test_external_original_language_selection_and_apply_require_distinct_retained_index(
        firmware, selected, previous, expected):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    machine.load_image(firmware, format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0, 0x8000, 'isolated Language caller', 'rwx', 0))
    machine.memory.map(MemoryRegion(0x03000000, 0x200000, 'isolated Language view', 'rw', 0))
    machine._code_hook = lambda callback, pc: machine.uc.hook_add(UC_HOOK_CODE, callback, begin=pc, end=pc)
    machine.time = 0
    machine.w32(0x25D4, 0x1720)
    machine.write(0x7000, bytes.fromhex('c046fee7'))
    context, header, packages = 0x0309E484, 0x030A8568, 0x0300A6EC
    machine.w32(0x030989AC, context); machine.w32(0x030989A8, header)
    machine.w32(header + 0x1C, 0x03D83AFB)
    machine.write(header + 0x2C, selected.to_bytes(2, 'little'))
    machine.write(context + 12, bytes((previous, previous)))
    machine.w32(context + 8, packages)
    machine.write(packages, bytes((4, 0x15, 0x90, 0x91)))
    run = tool.Run.__new__(tool.Run)
    run.machine = machine; run.counts = Counter()
    run.events = [dict(name='language_selected', view=context)]
    run.pending_language = {}; run.language_return_hooks = {}
    run.code = {pc: machine.read(pc, 8) for pc in tool.PROBES}
    original = machine.read(0x03D83C1E, 0xA0)
    writes = []
    def unrelated_boundary(uc, address, size, data):
        # Isolate rendering, record I/O and refresh; execute the original
        # selector store, comparison, setter arguments, POPs and caller.
        if address == 0x03DDA32C:
            writes.append((machine.cpu.reg(0), machine.cpu.reg(1)))
        machine.cpu.return_call(0)
    def completed(uc, address, size, data):
        machine.pending = ('stop', 'native_language_returned'); uc.emu_stop()
    hooks = [machine._code_hook(unrelated_boundary, pc)
             for pc in (0x03E0580A, 0x03DDA32C, 0x03DE0D28)]
    hooks.append(machine._code_hook(completed, 0x7002))
    for pc in (0x03D83C8A, 0x03D83C9C):
        hooks.append(machine._code_hook(run.observe, pc))
    try:
        machine.cpu.set_reg(13, 0x03020000); machine.cpu.set_reg(14, 0x7001)
        machine.cpu.branch(0x03D83C8B)
        assert machine.run(1, quantum=100) == 'native_language_returned'
        assert machine.read(context + 12, 2) == bytes((selected, previous))
        assert tool.language_choice_committed(run, context, selected, previous, after=1)
        assert not run.pending_language and run.counts['language_choice_return'] == 1
        machine.cpu.set_reg(14, 0x7001); machine.cpu.branch(0x03D83C1F)
        assert machine.run(1, quantum=100) == 'native_language_returned'
        assert writes == expected
        assert machine.cpu.reg(13) == 0x03020000
        assert machine.read(0x03D83C1E, 0xA0) == original
    finally:
        for hook in hooks + list(run.language_return_hooks.values()):
            machine.uc.hook_del(hook)


@pytest.mark.parametrize('missing', [None, 'preloaded', 'count', 'pending', 'init', 'timer',
                                      'render', 'lcd', 'pixels', 'foreign_row'])
def test_games_splash_requires_native_timer_render_and_visible_completion(missing):
    view = home_view()
    view.seed(tool.GAME_STATE, b'\x3c')
    view.seed(0x030DA5B4, b'\1')
    row = 0x030E4DD4 + 32 * 0x3C
    for offset, value in ((8, 0x03EEC47B), (16, 0x03EEC49B),
                          (20, 0x03EEC4BD), (28, 0x030DA5B4)):
        view.seed32(row + offset, value)
    view.display = SimpleNamespace(lcd_writes=20, changed={'main': 2})
    run = SimpleNamespace(machine=view, pending_splash={},
                          counts=Counter(splash_init_return=1, splash_timer_return=1,
                                         splash_render_return=1),
                          events=[dict(name='splash_init_return', lcd_writes=10, changed=1)])
    if missing == 'preloaded': view.seed(tool.GAME_STATE, b'\x3d')
    if missing == 'count': view.seed(0x030DA5B4, b'\0')
    if missing == 'pending': run.pending_splash[(0, 0, 0)] = {'popped': True}
    if missing in ('init', 'timer', 'render'): run.counts[f'splash_{missing}_return'] = 0
    if missing == 'lcd': view.display.lcd_writes = 10
    if missing == 'pixels': view.display.changed['main'] = 1
    if missing == 'foreign_row': view.seed32(row + 28, 0x030DA5C0)
    before = bytes(view.bytes)
    assert tool.games_splash_ready(run) == (missing is None)
    assert bytes(view.bytes) == before


@pytest.mark.parametrize('action,count,next_count,result',
                         [(19, 0, 1, 19), (19, 10, 10, 7), (7, 0, 0, 7), (1, 0, 0, 1)])
def test_external_original_games_splash_timer_counter(firmware, action, count, next_count, result):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    machine.load_image(firmware, format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0, 0x8000, 'isolated splash caller', 'rwx', 0))
    machine.memory.map(MemoryRegion(0x03000000, 0x200000, 'isolated splash RAM', 'rw', 0))
    machine.write(0x7000, bytes.fromhex('c046fee7'))
    machine.write(tool.GAME_STATE, b'\x3c')
    machine.w32(0x030E4DD4 + 32 * 0x3C + 28, 0x030DA5B4)
    machine.write(0x030DA5B4, bytes((count,)))
    original = machine.read(0x03EEC49A, 0x22)
    getter = machine.read(0x03EE8A7C, 14)
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original_splash_returned')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, returned, begin=0x7002, end=0x7002)
    machine.cpu.set_reg(0, action)
    machine.cpu.set_reg(13, 0x03020000); machine.cpu.set_reg(14, 0x7001)
    machine.cpu.branch(0x03EEC49B)
    try:
        assert machine.run(1, quantum=150) == 'original_splash_returned'
        assert (machine.read(0x030DA5B4, 1)[0], machine.cpu.reg(0)) == (next_count, result)
        assert machine.cpu.reg(13) == 0x03020000
        assert machine.read(0x03EEC49A, 0x22) == original
        assert machine.read(0x03EE8A7C, 14) == getter
    finally:
        machine.uc.hook_del(hook)


def test_contact_waits_for_committed_native_release_after_matrix_acknowledgement():
    keypad=SimpleNamespace(held_keys=set(),pending_events=0)
    machine=SimpleNamespace(keypad=keypad,time=0,quanta=0,
                            frame_timer=SimpleNamespace(frame_events=0),
                            read=lambda address,length:bytes(length))
    logical=tool.KEY_LOGICAL_CODES['down']
    run=SimpleNamespace(machine=machine,events=[dict(name='key_release_return',logical=logical,time=-1)],
                        contacts=[],sound_idle=lambda:True,capture=lambda label:None)
    def press(key):
        keypad.held_keys.add(key);keypad.pending_events=2
        return True
    def release(key):
        keypad.held_keys.remove(key);keypad.pending_events=1
        return True
    keypad.press, keypad.release=press,release
    def advance():
        machine.time+=1;machine.quanta+=1;machine.frame_timer.frame_events+=1
        keypad.pending_events=0
        if machine.time==1:
            run.events.append(dict(name='ui_key',logical=logical,event_id=0x1680,flags=8,time=1))
        elif machine.time==2:
            run.events.append(dict(name='key_release_publish',logical=logical,time=2))
        elif machine.time==3:
            run.events.append(dict(name='key_release_pop',logical=logical,time=3))
        elif machine.time==4:
            run.events.append(dict(name='key_release_return',logical=logical,time=4))
        elif machine.time==5:
            run.events.append(dict(name='ui_key',logical=logical,event_id=0x1682,flags=8,time=5))
        else:
            pytest.fail('Contact missed its committed native release')
    run.advance=advance
    tool.Run.contact(run,'down','next-row')
    assert machine.time==5 and not keypad.held_keys
    assert run.contacts[0]['released_at']==1
    assert run.contacts[0]['native_release_return_at']==4
    assert run.contacts[0]['ui_release_consumed_at']==5


def test_release_completion_cannot_be_inferred_from_publication_or_another_key():
    logical=tool.KEY_LOGICAL_CODES['down']
    events=[dict(name='key_release_publish',logical=logical),
            dict(name='key_release_pop',logical=logical),
            dict(name='key_release_return',logical=tool.KEY_LOGICAL_CODES['up'])]
    assert not tool.release_consumed(events,logical)


@pytest.mark.parametrize('epoch,previous,count,ready',[
    (27,27,4,True), (27,27,5,False), (27,27,255,False),
    (28,27,5,True), (0,0xFFFF,5,True), (0xFFFF,0,5,True),
])
def test_native_contact_admission_observes_original_epoch_and_burst_predicate(epoch,previous,count,ready):
    view=ReadOnlyView()
    view.seed(0x03084DF0,epoch.to_bytes(2,'little'))
    view.seed(0x030800A0,previous.to_bytes(2,'little')+bytes((count,1,0)))
    before=bytes(view.bytes)
    assert tool.native_contact_admission(view)==dict(epoch=epoch,previous_epoch=previous,
                                                     burst_count=count,ready=ready)
    assert bytes(view.bytes)==before


@pytest.mark.parametrize('epoch,previous,count,accepted,next_count,next_rejected',[
    (27,27,4,True,5,1), (27,27,5,False,5,1),
    (28,27,5,True,1,0), (0,0xFFFF,5,True,1,0),
])
def test_external_original_burst_guard_rejects_sixth_contact_and_resets_on_new_epoch(
        firmware,epoch,previous,count,accepted,next_count,next_rejected):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    machine=CoreMachine(CPUModel('TI925T'),reset_state=ResetState(cpsr=0xD3),native_hooks='python')
    machine.load_image(firmware,format='raw',base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0,0x8000,'isolated caller fixture','rwx',0))
    machine.memory.map(MemoryRegion(0x03000000,0x200000,'isolated key-driver RAM','rw',0))
    machine.write(0x7000,bytes.fromhex('c046fee7'))
    machine.write(0x03084DF0,epoch.to_bytes(2,'little'))
    machine.write(0x030800A0,previous.to_bytes(2,'little')+bytes((count,1,0)))
    assert tool.native_contact_admission(machine)['ready']==accepted
    original=machine.read(0x03C0A8CA,0xD0)
    getter=machine.read(0x03C25666,6)
    def stop(uc,address,size,data):
        machine.pending=('stop','accepted_guard' if address==0x03C0A8FA else 'rejected_return')
        uc.emu_stop()
    hooks=[machine.uc.hook_add(UC_HOOK_CODE,stop,begin=pc,end=pc)
           for pc in (0x03C0A8FA,0x7002)]
    machine.cpu.set_reg(0,0x03010000)
    machine.cpu.set_reg(13,0x03020000);machine.cpu.set_reg(14,0x7001)
    machine.cpu.branch(0x03C0A8CB)
    try:
        # No HLE: execute the original getter, comparison, count store and,
        # when rejected, its original POP/caller. Accepted cases stop after
        # the guard's store, before unrelated key decoding/subscriber work.
        assert machine.run(1,quantum=150)==('accepted_guard' if accepted else 'rejected_return')
        assert machine.read(0x030800A2,2)==bytes((next_count,next_rejected))
        expected_epoch=epoch if accepted else previous
        assert machine.read(0x030800A0,2)==expected_epoch.to_bytes(2,'little')
        if not accepted:
            assert machine.cpu.reg(13)==0x03020000
        assert machine.read(0x03C0A8CA,0xD0)==original
        assert machine.read(0x03C25666,6)==getter
    finally:
        for hook in hooks:machine.uc.hook_del(hook)


def test_ui_release_requires_native_receipt_in_addition_to_driver_return():
    logical=tool.KEY_LOGICAL_CODES['down']
    events=[dict(name='key_release_return',logical=logical)]
    assert tool.release_consumed(events,logical)
    assert not tool.release_consumed(events,logical,ui=True)
    events.append(dict(name='ui_key',logical=logical,event_id=0x1680,flags=8))
    events.append(dict(name='ui_key',logical=tool.KEY_LOGICAL_CODES['up'],event_id=0x1682,flags=8))
    assert not tool.release_consumed(events,logical,ui=True)
    events.append(dict(name='ui_key',logical=logical,event_id=0x1682,flags=8))
    assert tool.release_consumed(events,logical,ui=True)


def test_external_native_release_producer_and_pop_own_the_observed_return(firmware):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    machine=CoreMachine(CPUModel('TI925T'),reset_state=ResetState(cpsr=0xD3),native_hooks='python')
    machine.load_image(firmware,format='raw',base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0,0x8000,'isolated caller/task fixture','rwx',0))
    machine.memory.map(MemoryRegion(0x03000000,0x200000,'isolated key-driver RAM','rw',0))
    machine.time=0
    machine._code_hook=lambda callback,pc:machine.uc.hook_add(UC_HOOK_CODE,callback,begin=pc,end=pc)
    machine.w32(0x25D4,0x1720)
    machine.write(0x0308001D,b'\x0d')
    machine.write(0x0308009A,b'\x01');machine.write(0x030800A4,b'\x01')
    machine.write(0x7000,bytes.fromhex('c046fee7'))  # Isolated caller, never firmware bytes.
    run=tool.Run.__new__(tool.Run)
    run.machine=machine;run.counts=Counter();run.events=[]
    run.pending_releases={};run.release_return_hooks={}
    run.code={pc:machine.read(pc,8) for pc in tool.PROBES}
    hooks=[];published=[]
    def dispatch_boundary(uc,address,size,data):
        published.append((machine.cpu.reg(0),machine.cpu.reg(1)))
        machine.cpu.return_call(0)  # Isolate subscribers; execute the real producer and POP.
    def completed(uc,address,size,data):
        machine.pending=('stop','native_release_returned');uc.emu_stop()
    hooks.append(machine._code_hook(dispatch_boundary,0x03C32028))
    hooks.append(machine._code_hook(completed,0x7002))
    for pc in (0x03C0A884,0x03C0A8B2):
        hooks.append(machine._code_hook(run.observe,pc))
    before=machine.read(0x03C0A87C,0x38)
    machine.cpu.set_reg(13,0x03010000);machine.cpu.set_reg(14,0x7001)
    machine.cpu.branch(0x03C0A87D)
    try:
        assert machine.run(1,quantum=150)=='native_release_returned'
        assert published==[(13,0x1682)]
        assert run.counts['key_release_return']==1 and not run.pending_releases
        assert tool.release_consumed(run.events,13)
        assert machine.cpu.reg(13)==0x03010000
        assert machine.read(0x0308009A,1)==b'\0' and machine.read(0x030800A4,1)==b'\0'
        assert machine.read(0x03C0A87C,0x38)==before
        # Shared literal1682 is offset by-1/+1 in the distinct long/repeat producers.
        assert machine.u32(0x03C0AA60)==0x1682
        assert 0x03C0A972 not in tool.PROBES and 0x03C0A8BE not in tool.PROBES
    finally:
        for hook in hooks+list(run.release_return_hooks.values()):machine.uc.hook_del(hook)


def test_home_visibility_requires_native_animation_return_and_new_lcd_frame():
    view=home_view()
    frame=SimpleNamespace(raw=b'startup',image=Image.new('L',(2,2)))
    view.display=SimpleNamespace(lcd_writes=32300,gui_writes=68400,frames={'main':frame})
    view.dsp_mailbox=None
    view.system=SimpleNamespace(write=lambda *args:None)
    boot=tool.BootMeasurement(view)
    boot.active=True;boot._stamp=lambda:{}
    run=SimpleNamespace(machine=view,boot=boot,events=[],counts=Counter(),sound_idle=lambda:True)
    # The Home fields can already be initialized behind the startup animation.
    assert not tool.Run.home_visible(run)
    boot.events['home_entry']={}
    boot.events['animation_end']={}
    boot.events['home_return']={}
    boot._home_render_origin=(view.display.lcd_writes,tool.digest(frame.raw))
    boot._animation_writes=view.display.lcd_writes+view.display.gui_writes
    boot._animation_digest=tool.digest(frame.raw)
    boot.observe()
    assert not tool.Run.home_visible(run)
    run.counts['home_return']=1
    run.events.append(dict(name='home_return',lcd_writes=32300,frame_sha256=tool.digest(frame.raw)))
    assert not tool.Run.home_visible(run)
    view.display.lcd_writes+=3750
    boot.observe()
    assert not tool.Run.home_visible(run)  # Bus traffic alone is not a new picture.
    frame.raw=b'home'
    boot.observe()
    assert tool.Run.home_visible(run)
    run.sound_idle=lambda:False
    assert not tool.Run.home_visible(run)


@pytest.mark.parametrize('address,value',[
    (0x030989E4,b'\1\4'),(0x0309DB20,bytes((6,0,5,1))),
    (0x030989AC,(0x0309E0A0).to_bytes(4,'little')),
    (0x030989B0,(0xFFFFFFFF).to_bytes(4,'little')),
])
def test_home_reader_cannot_accept_animation_other_stack_or_unmapped_pointer(address,value):
    view=home_view();view.seed(address,value)
    assert not tool.home_fields(view)


def menu_view():
    view=ReadOnlyView()
    view.seed32(0x030A8210,0x03D572F5)
    view.seed(0x030A8220,b'\3\0')
    view.seed(0x030A8228,b'\0\0\x0e\0')
    entries=[25,65,82,83,84,85,86,87,88,89,93,94,95,96]
    view.seed(0x0309E0C2,bytes(entries))
    return view,entries


def test_menu_reader_uses_live_filtered_ids_and_actual_count_halfword():
    view,entries=menu_view()
    actual=tool.native_menu(view)
    assert actual['selected']==3 and actual['entries']==entries
    assert 92 not in actual['entries'] and actual['entries'].index(83)==3
    view.seed(0x030A8228,b'\xff\xff')  # Adjacent field cannot change count.
    assert tool.native_menu(view)==actual


def test_menu_reader_waits_for_initializer_but_rejects_completed_bad_selection():
    view,_=menu_view();view.seed(0x030A822A,b'\0\0')
    assert tool.native_menu(view) is None
    view.seed(0x030A822A,b'\x0e\0');view.seed(0x030A8220,b'\x0e\0')
    with pytest.raises(RuntimeError,match='count/selection'):
        tool.native_menu(view)


def test_menu_reader_rejects_foreign_callbacks_and_unmapped_contexts():
    view,_=menu_view();view.seed32(0x030A8210,0x03D83AFB)
    assert tool.native_menu(view) is None
    view.seed32(0x030989AC,0xFFFFFFFF)
    with pytest.raises(RuntimeError,match='outside RAM'):
        tool.native_menu(view)


def test_supported_external_reset_budget_failure_never_claims_later_milestones(firmware,tmp_path):
    output=tmp_path/'bounded-reset'
    result=subprocess.run([sys.executable,'-X','utf8',str(SCRIPT),str(firmware),
                           '--output',str(output),'--case','game','--max-quanta','1',
                           '--timeout','30'],capture_output=True,text=True,check=False)
    assert result.returncode==1,result.stdout+result.stderr
    report=json.loads((output/'game'/'report.json').read_text())
    assert report['initial']['cold_reset']
    assert report['native_helper']['backend'] in ('native','python')
    if report['native_helper'].get('library'):
        assert len(report['native_helper']['library_sha256']) == 64
    assert (report['initial']['pc'],report['initial']['time'],report['initial']['quanta'])==(0,0,0)
    assert report['final']['milestones']['MILESTONE_RESET_VECTOR']
    assert 'MILESTONE_GAME_START' not in report['final']['milestones']
    assert not report['success'] and 'budget exhausted' in report['error']
    assert (output/'game'/'failure-low.bin').stat().st_size == 0x60000
    assert (output/'game'/'failure-ram.bin').stat().st_size == 0x200000
    assert not list(output.rglob('*.ppst'))  # A failed instruction is not archived.
    summary=json.loads((output/'summary.json').read_text())
    assert not summary['success'] and summary['firmware_unchanged'] and summary['source_unchanged']


def test_existing_capture_directory_is_preserved(firmware,tmp_path):
    output=tmp_path/'prior-captures';output.mkdir()
    marker=output/'retained.txt';marker.write_text('keep original evidence')
    result=subprocess.run([sys.executable,str(SCRIPT),str(firmware),'--output',str(output)],
                           capture_output=True,text=True,check=False)
    assert result.returncode==2
    assert marker.read_text()=='keep original evidence'
    assert list(output.iterdir())==[marker]
