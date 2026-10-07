"""Diagnostic failure paths execute native cleanup/returns before publication."""
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.profile import OT715Profile
from ot715.sound_diagnostics import SoundDiagnostics
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware  # noqa: F401


@pytest.fixture
def diagnostic(abi, tmp_path):
    abi.profile = OT715Profile(sound_diagnostics=True)
    abi.display = SimpleNamespace(output_dir=tmp_path)
    abi.frame_timer = SimpleNamespace(frame_events=7)
    abi.dsp_mailbox = SimpleNamespace(guard=SimpleNamespace(
        sound_endpoint=SimpleNamespace(started=False, request_id=None)))
    abi.time = 123
    abi.memory.map(MemoryRegion(0x2000, 0x1000, 'fixture task selector', 'rw', 0))
    task = dict(tcb=0x03000080, handle=2, entry=0x03C38385,
                stack_base=0x03001000, stack_size=0x1000)
    abi.tasks = [task]
    abi.write(0x25D4, task['tcb'].to_bytes(4, 'little'))
    abi.write(task['tcb'] + 0x18, task['stack_base'].to_bytes(4, 'little'))
    abi.write(task['tcb'] + 0x1C, task['stack_size'].to_bytes(4, 'little'))
    manager = SoundDiagnostics(abi)
    abi.sound_diagnostics = manager
    yield abi, manager
    manager.close()


def invoke(machine, entry, caller, *arguments, stack_argument=None):
    stack = 0x03001F00
    machine.cpu.set_reg(13, stack)
    machine.cpu.set_reg(14, caller)
    for index, value in enumerate(arguments):
        machine.cpu.set_reg(index, value)
    if stack_argument is not None:
        machine.write(stack, stack_argument.to_bytes(4, 'little'))

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'native diagnostic return')
        uc.emu_stop()

    hook = machine._code_hook(returned, caller & ~1)
    machine.cpu.branch(entry | 1)
    try:
        assert machine.run(1, quantum=1000) == 'native diagnostic return'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(13) == stack
    return machine.cpu.reg(0)


@pytest.mark.parametrize('selector,caller', [(selector, caller) for selector in (0, 1)
    for caller in SoundDiagnostics.KEY_CALLERS if (selector, caller) != (1, 0x03C0A543)])
def test_native_key_decline_before_message_or_dsp_ownership(diagnostic, selector, caller):
    machine, manager = diagnostic
    before = machine.read(0x0307EB84, 0x90)
    allocations = []

    def allocated(*args):
        allocations.append(True)
        raise Trap('unexpected allocation')

    hook = machine._code_hook(allocated, 0x03C38BAE)
    try:
        assert invoke(machine, 0x03C02D8C, caller, selector) == 0x10003C00
    finally:
        machine.uc.hook_del(hook)
    assert allocations == []
    assert machine.read(0x0307EB84, 0x90) == before
    record = json.loads(manager.log_path.read_text().splitlines()[0])
    assert record['request'] == {'selector': selector}
    assert record['native_error_status'] == 0x10003C00
    assert record['mode'] == 0x13 and record['state'] == 'Thumb'
    assert record['guest_ticks'] == 123 and record['frame_events'] == 7
    assert caller in record['caller_stack_words']


def test_invalid_key_uses_original_failure_without_diagnostic_record(diagnostic):
    machine, manager = diagnostic
    assert invoke(machine, 0x03C02D8C, manager.KEY_CALLERS[0], 2) == 0x10003C00
    assert manager.declined == 0 and not manager.log_path.exists()


def test_only_observed_long_c_alternate_key_reaches_original_allocation(diagnostic):
    machine, manager = diagnostic

    def allocated(*args):
        raise Trap('observed native key allocation')

    hook = machine._code_hook(allocated, 0x03C38BAE)
    try:
        with pytest.raises(Trap, match='observed native key allocation'):
            invoke(machine, 0x03C02D8C, 0x03C0A543, 1)
    finally:
        machine.uc.hook_del(hook)
    assert manager.declined == 0 and not manager.log_path.exists()


@pytest.mark.parametrize('caller', SoundDiagnostics.TONE_CALLERS)
def test_native_generated_tone_error_and_fifth_argument(diagnostic, caller):
    machine, manager = diagnostic
    assert invoke(machine, 0x03C0580E, caller, 12, 3, 4, 5, stack_argument=2) == 0x10004405
    record = json.loads(manager.log_path.read_text())
    assert record['request'] == dict(selector=12, r1=3, r2=4, r3=5, mode=2)


@pytest.mark.parametrize('kind,format_id', [(1, 2), (1, 0), (0, 1)])
def test_native_stream_decline_and_original_owned_buffer_cleanup(diagnostic, kind, format_id):
    machine, manager = diagnostic
    pointer, source = 0x03000200, 0x03000400
    descriptor = source.to_bytes(4, 'little') + bytes((kind, format_id, 0, 1, 255, 255, 1, 0))
    machine.write(pointer, descriptor)
    machine.write(source, bytes(range(128)))
    freed = []

    def free(uc, address, size, data):
        # Isolated heap boundary: the native request's cleanup call still runs.
        # A complete reset regression exercises the real allocator.
        freed.append(machine.cpu.reg(0))
        machine.cpu.return_call(0)

    hook = machine._code_hook(free, 0x03C384D6)
    before = machine.read(0x0307EB84, 0x90)
    try:
        assert invoke(machine, 0x03C0592E, manager.STREAM_CALLER, pointer) == 0x10003C00
    finally:
        machine.uc.hook_del(hook)
    assert freed == ([source] if kind == 0 else [])
    assert machine.read(0x0307EB84, 0x90) == before
    record = json.loads(manager.log_path.read_text())
    assert record['request']['descriptor_hex'] == descriptor.hex()
    if kind == 0:
        assert record['request']['source_evidence']['prefix_hex'] == bytes(range(128)).hex()


def test_startup_exact_file_identity_reaches_original_allocator(diagnostic):
    machine, manager = diagnostic
    pointer = 0x03000200
    machine.write(pointer, manager.STARTUP_FILE.to_bytes(4, 'little')
                  + bytes((1, 1, 0, 1, 255, 255, 1, 0)))
    reached = []

    def allocate(uc, address, size, data):
        reached.append((machine.cpu.reg(0), machine.cpu.reg(1)))
        machine.pending = ('stop', 'original startup request allocation')
        uc.emu_stop()

    hook = machine._code_hook(allocate, 0x03C38BAE)
    machine.cpu.set_reg(0, pointer)
    machine.cpu.set_reg(13, 0x03001F00)
    machine.cpu.set_reg(14, manager.STREAM_CALLER)
    machine.cpu.branch(0x03C0592F)
    try:
        assert machine.run(1, quantum=1000) == 'original startup request allocation'
    finally:
        machine.uc.hook_del(hook)
    assert reached == [(0x03C466C4, 28)]
    assert manager.startup_allowed == 1 and manager.declined == 0
    assert not manager.log_path.exists()
    evidence = manager._source(manager.STARTUP_FILE, 1)
    assert evidence['resource_address'] == 0x03AFB880
    assert evidence['resource_bytes'] == 0x86
    assert bytes.fromhex(evidence['prefix_hex'])[:4] == b'.SEQ'


def test_native_generated_array_error_precedes_copy(diagnostic):
    machine, manager = diagnostic
    pointer = 0x03000200
    machine.write(pointer, b'\x03ABC')
    assert invoke(machine, 0x03C05896, manager.ARRAY_CALLER, pointer, 5, 2) == 0x10004404
    record = json.loads(manager.log_path.read_text())
    assert record['request']['source_prefix_hex'] == b'\x03ABC'.hex()
    assert record['request']['count'] == 3


def test_startup_file_cannot_be_replayed_as_general_supported_music(diagnostic):
    machine, manager = diagnostic
    machine.dsp_mailbox.guard.sound_endpoint.started = True
    machine.dsp_mailbox.guard.sound_endpoint.request_id = 0
    pointer = 0x03000200
    machine.write(pointer, manager.STARTUP_FILE.to_bytes(4, 'little')
                  + bytes((1, 1, 0, 1, 255, 255, 1, 0)))
    assert invoke(machine, 0x03C0592E, manager.STREAM_CALLER, pointer) == 0x10003C00
    assert manager.startup_allowed == 0 and manager.declined == 1


def test_native_volume_error_precedes_request_allocation(diagnostic):
    machine, manager = diagnostic
    assert invoke(machine, 0x03C05A0A, manager.VOLUME_CALLER, 4, 5, 6) == 0x10004402
    assert json.loads(manager.log_path.read_text())['request'] == dict(index=4, first_level=5, second_level=6)


def test_preview_volume_uses_original_event190f_packet_and_native_idle_cache(diagnostic):
    machine, manager = diagnostic
    packet = 0x03000400
    allocated, published = [], []
    machine.write(0x0307EC14, (0x1234).to_bytes(2, 'little'))
    machine.write(0x0307EC18, (0x5678).to_bytes(2, 'little'))
    protected = machine.read(0x03A00000, len(machine.firmware.data))

    def allocate(uc, address, size, data):
        # Only the fixture's uninitialised RTOS allocator boundary is supplied.
        # Firmware writes every packet field and makes the original post call.
        allocated.append(tuple(machine.cpu.reg(index) for index in (0, 1, 2)))
        machine.write(machine.cpu.reg(3), packet.to_bytes(4, 'little'))
        machine.cpu.return_call(0)

    def publish(uc, address, size, data):
        published.append((machine.cpu.reg(0), machine.read(packet, 19)))
        machine.cpu.return_call(0)

    hooks = [machine._code_hook(allocate, 0x03C38BAE),
             machine._code_hook(publish, 0x03C38B54)]
    try:
        assert invoke(machine, 0x03C05A0A, manager.VOLUME_CALLER, 0, 6, 3) == 0
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
    assert allocated == [(0x03C46744, 19, 0)]
    assert len(published) == 1 and published[0][0] == packet
    assert published[0][1][8:12] == bytes.fromhex('34127856')
    assert published[0][1][16:19] == bytes((0, 6, 3))
    assert manager.declined == 0 and not manager.log_path.exists()

    # The real event consumer maps index0 to context0 and retains both levels
    # while idle. No synth gain, completion, ramp timer or source is supplied.
    def request(uc, address, size, data):
        machine.write(machine.cpu.reg(1), packet.to_bytes(4, 'little'))
        machine.cpu.return_call(0)

    def state(uc, address, size, data):
        machine.write(machine.cpu.reg(1), b'\0')
        machine.cpu.return_call(0)

    def boundary(uc, address, size, data):
        machine.cpu.return_call(0)

    hooks = [machine._code_hook(request, 0x03C383FC),
             machine._code_hook(state, 0x03C383D8),
             machine._code_hook(boundary, 0x03C38BC0),
             machine._code_hook(boundary, 0x03C02EBE)]
    before = machine.read(0x0307EB84, 0x90)
    try:
        assert invoke(machine, 0x03C04D42, 0x00100005) == 0
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
    expected = before[:0x80] + bytes((6, 3)) + before[0x82:]
    assert machine.read(0x0307EB84, 0x90) == expected
    assert machine.read(0x03A00000, len(machine.firmware.data)) == protected


@pytest.mark.parametrize('values', [(0, 5, 3), (0, 6, 2), (1, 6, 3), (8, 0, 0)])
def test_other_valid_volume_requests_retain_diagnostic_decline(diagnostic, values):
    machine, manager = diagnostic
    assert invoke(machine, 0x03C05A0A, manager.VOLUME_CALLER, *values) == 0x10004402
    assert manager.declined == 1


@pytest.mark.parametrize('values,status', [((9, 6, 3), 0x10004402),
                                         ((0, 7, 3), 0x10004409),
                                         ((0, 6, 7), 0x10004409)])
def test_invalid_volume_uses_original_argument_errors(diagnostic, values, status):
    machine, manager = diagnostic
    assert invoke(machine, 0x03C05A0A, manager.VOLUME_CALLER, *values) == status
    assert manager.declined == 0 and not manager.log_path.exists()


def test_preview_volume_rejects_changed_native_prologue_values(diagnostic):
    machine, manager = diagnostic
    machine.cpu.branch(manager.VOLUME_PC | 1)
    machine.cpu.set_reg(13, 0x03001EE8)
    machine.cpu.set_reg(14, manager.VOLUME_CALLER)
    for index, value in ((0, 0), (1, 6), (2, 3), (5, 0), (6, 5), (7, 3)):
        machine.cpu.set_reg(index, value)
    machine.write(0x03001EFC, manager.VOLUME_CALLER.to_bytes(4, 'little'))
    before = machine.cpu.snapshot()
    with pytest.raises(Trap, match='preview volume prologue'):
        manager.volume(None, manager.VOLUME_PC, 2, None)
    assert machine.cpu.snapshot() == before
    assert manager.declined == 0 and not manager.log_path.exists()


@pytest.mark.parametrize('address', [0x03C05B14, 0x03C46744, 0x03C46574, 0x03C04D42])
def test_preview_volume_rejects_changed_native_post_or_consumer_contract(diagnostic, address):
    machine, manager = diagnostic
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    with pytest.raises(Trap, match='preview volume contract'):
        invoke(machine, 0x03C05A0A, manager.VOLUME_CALLER, 0, 6, 3)
    assert manager.declined == 0 and not manager.log_path.exists()


def test_repeated_request_is_durable_even_without_sound_trace_and_rotates(diagnostic):
    machine, manager = diagnostic
    manager.MAX_LOG_BYTES = 1
    manager.LOG_BACKUPS = 2
    for repeat in range(1, 5):
        assert invoke(machine, 0x03C02D8C, manager.KEY_CALLERS[0], 0) == 0x10003C00
        assert json.loads(manager.log_path.read_text())['repeat_count'] == repeat
    assert sorted(path.name for path in manager.log_path.parent.iterdir()) == [
        'sound-errors.jsonl', 'sound-errors.jsonl.1', 'sound-errors.jsonl.2']


@pytest.mark.parametrize('mutation', ['code', 'mode', 'task_stack', 'saved_return', 'policy'])
def test_invalid_provenance_cannot_redirect_request(diagnostic, mutation):
    machine, manager = diagnostic
    machine.cpu.branch(manager.KEY_PC | 1)
    machine.cpu.set_reg(0, 0)
    machine.cpu.set_reg(13, 0x03001EF0)
    machine.cpu.set_reg(14, manager.KEY_CALLERS[0])
    machine.write(0x03001EFC, manager.KEY_CALLERS[0].to_bytes(4, 'little'))
    if mutation == 'code':
        machine.write(manager.KEY_ERROR, b'\0')
    elif mutation == 'mode':
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif mutation == 'task_stack':
        machine.write(0x03000098, bytes(4))
    elif mutation == 'saved_return':
        machine.write(0x03001EFC, bytes(4))
    else:
        machine.profile = replace(machine.profile, sound_diagnostics=False)
    before = machine.cpu.snapshot()
    with pytest.raises(Trap):
        manager.key(None, manager.KEY_PC, 2, None)
    assert machine.cpu.snapshot() == before
    assert manager.declined == 0 and not manager.log_path.exists()


def test_unproved_native_caller_keeps_strict_route(diagnostic):
    machine, manager = diagnostic
    machine.cpu.set_reg(14, 0x00100001)
    before = machine.cpu.snapshot()
    manager.key(None, manager.KEY_PC, 2, None)
    assert machine.cpu.snapshot() == before and manager.declined == 0


def test_logging_failure_does_not_redirect_or_publish(diagnostic, monkeypatch):
    machine, manager = diagnostic
    machine.cpu.branch(manager.KEY_PC | 1)
    machine.cpu.set_reg(0, 0)
    machine.cpu.set_reg(13, 0x03001EF0)
    machine.cpu.set_reg(14, manager.KEY_CALLERS[0])
    machine.write(0x03001EFC, manager.KEY_CALLERS[0].to_bytes(4, 'little'))
    def fail(*args, **kwargs):
        raise OSError('diagnostic disk full')
    monkeypatch.setattr(manager, '_log', fail)
    before = machine.cpu.snapshot()
    with pytest.raises(OSError, match='disk full'):
        manager.key(None, manager.KEY_PC, 2, None)
    assert machine.cpu.snapshot() == before


def test_sound_policy_is_strict_boolean_with_distinct_archive_identity():
    from ot715 import state
    def config(profile):
        return state.configuration(SimpleNamespace(profile=profile,
            elapsed_work_pacing=False, native_irq_gate=True, native_poll_cache_enabled=True))
    assert OT715Profile().sound_diagnostics is True
    enabled = config(OT715Profile())
    strict = config(OT715Profile(sound_diagnostics=False))
    assert enabled['sound_diagnostics'] is True
    assert 'sound_diagnostics' not in strict
    for value in (1, 'true', None):
        with pytest.raises(ValueError, match='boolean'):
            OT715Profile(sound_diagnostics=value)
    assert 'sound_diagnostics' in state.EXCLUDED['OT715Machine']
    assert 'ot715.sound_diagnostics.SoundDiagnostics' not in state.CLASSES


def test_state_reconstructs_host_only_logging_hooks_and_rejects_policy_mismatch(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715 import state
    from phoneemu.savestates import save_state, load_state, export_context
    from zipfile import ZipFile
    machine = OT715Machine(firmware, output_dir=tmp_path / 'active',
        profile=OT715Profile(auto_power_on=False, sound_diagnostics=True),
        nvram=tmp_path / 'phone.nv', fresh_nvram=True,
        audio_config={'playback': False, 'wav_dump': False})
    clone = strict = None
    try:
        manager = machine.sound_diagnostics
        manager.declined = 12
        manager.repeats[('host-only',)] = 5
        path = tmp_path / 'sound-policy.ppst'
        save_state(machine, path)
        with ZipFile(path) as archive:
            manifest = json.loads(archive.read('manifest.json'))
        assert all(node.get('cls') != 'ot715.sound_diagnostics.SoundDiagnostics'
                   for node in manifest['graph']['nodes'])
        node = next(node for node in manifest['graph']['nodes']
                    if node.get('cls') == 'ot715.machine.OT715Machine')
        assert 'sound_diagnostics' not in node['attrs']
        clone = load_state(machine, path)
        assert clone.sound_diagnostics is not manager
        assert clone.sound_diagnostics.declined == 0 and not clone.sound_diagnostics.repeats
        assert len(clone.sound_diagnostics.hooks) == 5
        assert clone.sound_diagnostics.log_path.parent == clone.display.output_dir
        strict = OT715Machine(firmware, output_dir=tmp_path / 'strict',
            profile=replace(machine.profile, sound_diagnostics=False),
            audio_config={'playback': False, 'wav_dump': False})
        before = export_context(strict.cpu.save(), strict.cpu)
        with pytest.raises(ValueError, match='configuration'):
            load_state(strict, path)
        assert export_context(strict.cpu.save(), strict.cpu) == before
    finally:
        if strict is not None: state.dispose(strict)
        if clone is not None: state.dispose(clone)
        state.dispose(machine)
