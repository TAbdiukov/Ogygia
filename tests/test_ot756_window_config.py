"""General stored window fields and retained native programmer evidence.

Caller/descriptor/frame data no longer grants bus permission. Original native
initializer/setter positives remain; storage never supplies an engine result.
Controlled routines are not boot evidence.
"""
from copy import deepcopy
import json
from types import SimpleNamespace
import zipfile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import window_config as window_module
from ot756.window_config import CONTROL, ENABLE, DESCRIPTOR
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


CONTROL_SP, RANGE_SP = 0x2A00, 0x2A10
START, END = 0x03BEB000, 0x03BFD380
STORES = ((0x03BB90F6, 0x06004824, 0xB000),
          (0x03BB9100, 0x06004834, 0x03BE),
          (0x03BB910A, 0x06004804, 0xD380),
          (0x03BB9114, 0x06004814, 0x03BF))
TABLES = (0x06004814, 0x06004818, 0x0600481C, 0x06004820,
          0x06004804, 0x06004808, 0x0600480C, 0x06004810,
          0x06004834, 0x06004838, 0x0600483C, 0x06004840,
          0x06004824, 0x06004828, 0x0600482C, 0x06004830)


def frame(machine, sp, *, control):
    """Explicit instruction-derived synthetic frames, never native execution."""
    machine.write(sp, bytes(0x70 if control else 0x60))
    for index, address in enumerate(TABLES): machine.w32(sp+4*index, address)
    machine.w32(sp+0x40, 0 if control else 0x03169768)
    machine.w32(sp+0x44, DESCRIPTOR+0x20 if control else 0x03169D90)
    machine.w32(sp+0x48, DESCRIPTOR if control else 0)
    machine.w32(sp+0x4C, 0x03B4D31D if control else 0x03B4D211)
    if control:
        machine.w32(sp+0x54, 0xA55A0003)  # Only the handle halfword is native-owned.
        machine.w32(sp+0x58, 0x02FFDD56)
        machine.w32(sp+0x6C, 0x03B48DB5)
    else:
        machine.w32(sp+0x50, 0x58D9)
        machine.w32(sp+0x54, 0x03B4D01B)
        machine.w32(sp+0x58, 0x10)
        machine.w32(sp+0x5C, 0x03B48DB9)


def at_control(machine):
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x20000033)
    for register, value in enumerate((0x11, CONTROL, 0x10, 0x0600481C,
                                     2, 0x06004820, CONTROL_SP+0x10, DESCRIPTOR+0x30)):
        machine.cpu.set_reg(register, value)
    machine.cpu.set_reg(13, CONTROL_SP)
    machine.cpu.set_reg(14, 0x03B4D31D)
    machine.cpu.branch(0x03BB9175)


def at_range(machine, index):
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    values = ((DESCRIPTOR, 0, 0, START, 1, 0x06004824, RANGE_SP+0x10),
              (DESCRIPTOR, 0, 0, START >> 16, 1, 0x06004834, RANGE_SP+0x10),
              (DESCRIPTOR, 0, 0, DESCRIPTOR, 1, END, 0x06004804),
              (DESCRIPTOR, 0, 0x06004814, END >> 16, 1, RANGE_SP, 0x06004804),
              (DESCRIPTOR, 0, 0x06004814, 0x06004840, 1, RANGE_SP, 0x06004804),
              (DESCRIPTOR, 1, 0xFFFFFFFE, 0x06004840, 1, RANGE_SP, 0x06004804))[index]
    for register, value in enumerate(values): machine.cpu.set_reg(register, value)
    machine.cpu.set_reg(7, 0x58D9)
    machine.cpu.set_reg(13, RANGE_SP)
    machine.cpu.set_reg(14, 0x03B4D211)
    machine.cpu.branch((STORES[index][0] if index < 4 else 0x03BB9134 if index == 4 else 0x03BB9156) | 1)


@pytest.fixture
def window(controlled_library):
    machine = controlled_library
    machine.write(DESCRIPTOR, bytes(0x40))
    machine.write(DESCRIPTOR+0x22, b'\1\2\0')
    machine.write(DESCRIPTOR+0x33, b'\2')
    machine.w32(0x0316980C, 0x031697D0)
    machine.write(0x031697D0, b'\xA8\0\0\0\x61\xD2\xB4\3')
    frame(machine, CONTROL_SP, control=True)
    at_control(machine)
    return machine


def control(machine):
    at_control(machine)
    machine.board.write(CONTROL, 2, 0x11)


def prepare_range(machine):
    control(machine)
    prepare_range_after_control(machine)


def prepare_range_after_control(machine):
    machine.w32(0x03169790, START)
    machine.w32(0x03169794, END)
    machine.write(0x03169798, b'\1')
    machine.w32(DESCRIPTOR, START)
    machine.w32(DESCRIPTOR+0x10, END)
    machine.write(DESCRIPTOR+0x20, b'\0\0')
    machine.write(DESCRIPTOR+0x33, b'\1')
    frame(machine, RANGE_SP, control=False)


def reach(machine, count):
    prepare_range(machine)
    for index in range(count):
        at_range(machine, index)
        machine.board.write(STORES[index][1], 2, STORES[index][2])
    at_range(machine, count)


def complete(machine):
    reach(machine, 4)
    assert machine.board.read(ENABLE, 2) == 0
    at_range(machine, 5)
    machine.board.write(ENABLE, 2, 1)


def protected(machine):
    architecture = export_context(machine.cpu.save())
    architecture['cp15'] = {name: machine.uc.reg_read(UC_ARM_REG_CP_REG, register)
                            for name, register in CP15.items()}
    return (architecture, machine.read(CONTROL_SP, 0x70),
            machine.read(RANGE_SP, 0x60), machine.read(0x03169790, 0x90),
            deepcopy(machine.board.window_config.summary()), machine.board.interrupts.snapshot(),
            machine.board.requested_clock_mask,
            deepcopy({key: value for key, value in vars(machine.board.timers).items() if key not in ('trace','_machine')}),
            machine.flash.snapshot(), machine.read(START, 32), machine.read(END-32, 32))


def assert_storage_only(machine, before, configuration):
    after = protected(machine)
    assert after[:4] == before[:4] and after[5:] == before[5:]
    assert machine.board.window_config.configuration == configuration
    assert set(vars(machine.board.window_config)) == {'machine', 'firmware', 'configuration'}


def test_virtual_enable_baseline_has_no_ready_or_transfer_side_effect_without_image():
    component = window_module.WindowConfig(SimpleNamespace())
    assert component.configuration == {ENABLE: 0}
    assert set(vars(component)) == {'machine', 'firmware', 'configuration'}
    assert component.firmware is None
    # Construction needs no image; a live access still needs real ownership.
    with pytest.raises(ValueError): component.validate_state()


@pytest.mark.parametrize('token', (0, 2, 4))
def test_storage_does_not_consume_the_old_five_record_registration_catalog(window, token):
    machine = window
    machine.w32(DESCRIPTOR+0x2C, token)
    machine.write(0x031697D0, b'\xCC'*0x28)
    slot = 0x031697D0+8*token
    machine.write(slot, b'\xA8\0\xFA\xCE')
    machine.w32(slot+4, 0x03B4D261)
    machine.w32(CONTROL_SP+0x54, 0xDEADBEEF)  # Closed historical handle is not consumed.
    before = protected(machine)
    control(machine)
    assert_storage_only(machine, before, {ENABLE: 0, CONTROL: 0x11})
    prepare_range_after_control(machine)
    for index in range(4):
        at_range(machine, index)
        machine.board.write(STORES[index][1], 2, STORES[index][2])
    at_range(machine, 4); assert machine.board.read(ENABLE, 2) == 0
    at_range(machine, 5); machine.board.write(ENABLE, 2, 1)
    assert machine.board.window_config.configuration[ENABLE] == 1


def test_native_resource_control_then_address_fields_store_only(window):
    machine = window
    before = (machine.read(0x03169790, 0x90), machine.board.interrupts.snapshot(),
              machine.board.requested_clock_mask, machine.board.timers.counter,
              machine.read(START, 32), machine.read(END-32, 32))
    control(machine)
    component = machine.board.window_config
    assert component.configuration == {ENABLE: 0, CONTROL: 0x11}
    assert machine.board.read(CONTROL, 2) == 0x11
    assert (machine.read(0x03169790, 0x90), machine.board.interrupts.snapshot(),
            machine.board.requested_clock_mask, machine.board.timers.counter,
            machine.read(START, 32), machine.read(END-32, 32)) == before
    # No CPU backing, permission or data movement follows from these fields.
    assert any(r.base <= START < END <= r.base+r.size and r.permissions == 'rx'
               for r in machine.memory.descriptors)


def test_halfword_address_stores_and_readback_preserve_ram_without_a_live_frame_lease(window):
    machine = window
    reach(machine, 4)
    component = machine.board.window_config
    assert component.configuration == {ENABLE: 0, CONTROL: 0x11,
        0x06004824: 0xB000, 0x06004834: 0x03BE, 0x06004804: 0xD380, 0x06004814: 0x03BF}
    before = protected(machine)
    assert machine.board.read(ENABLE, 2) == 0
    assert protected(machine) == before
    assert json.loads(json.dumps(machine.summary()))['window_config']['configuration'] == {
        str(address): value for address, value in component.configuration.items()}
    at_range(machine, 5)
    machine.board.write(ENABLE, 2, 1)
    assert component.configuration[ENABLE] == 1
    assert machine.read(0x03169790, 0x90) == before[3]
    assert machine.board.interrupts.snapshot() == before[5]
    assert machine.read(START, 32) == before[-2] and machine.read(END-32, 32) == before[-1]
    component.validate_state()


@pytest.mark.parametrize('old', (0, 1, 0xA55A, 0xFFFF))
def test_original_enable_field_algebra_preserves_other_bits_without_exposing_them_as_reset(window, old):
    machine = window
    machine.board.write(ENABLE, 2, old)
    prepare_range(machine)
    at_range(machine, 4)
    # Execute original LDRH/AND/ADD/STRH rather than a model arithmetic helper.
    def stop(uc, address, width, data):
        if address == 0x03BB9158: uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x03BB9158, end=0x03BB9158)
    try: machine.cpu.run(20)
    finally: machine.uc.hook_del(hook)
    assert machine.cpu.reg(15) == 0x03BB9158
    assert machine.board.read(ENABLE, 2) == old | 1


@pytest.mark.parametrize('old', (True, 1.0, -1, 0x10000))
def test_enable_storage_requires_typed_bounded_halfwords(window, old):
    before = protected(window)
    with pytest.raises(Trap): window.board.write(ENABLE, 2, old)
    assert protected(window) == before


@pytest.mark.parametrize('width', (1, 4))
def test_the_owned_enable_read_remains_halfword_only(window, width):
    reach(window, 4)
    before = protected(window)
    with pytest.raises(Trap): window.board.read(ENABLE, width)
    assert protected(window) == before


@pytest.mark.parametrize('address', (CONTROL, ENABLE, 0x06004824))
def test_completed_configuration_provides_stored_readback_without_status_effects(window, address):
    complete(window)
    before = protected(window)
    assert window.board.read(address, 2) == window.board.window_config.configuration[address]
    assert protected(window) == before


@pytest.mark.parametrize('changed', ('pc', 'lr', 'mode', 'state', 'sp', 'gate',
    'resource-byte', 'descriptor-state', 'token-bound', 'last-pointer', 'caller',
    'frame-table', 'provider', 'callback', 'callback-tag', 'source-register',
    'code', 'literal-table', 'wrong-image'))
def test_control_storage_ignores_old_caller_catalog_but_rejects_wrong_image(window, changed):
    machine = window
    if changed == 'pc': machine.cpu.branch(0x03BB9173)
    elif changed == 'lr': machine.cpu.set_reg(14, 0x03B4D31F)
    elif changed == 'mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x32)
    elif changed == 'state': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'sp': machine.cpu.set_reg(13, CONTROL_SP+2)
    elif changed == 'gate': machine.board.interrupts.depth = 1
    elif changed == 'resource-byte': machine.write(DESCRIPTOR+0x23, b'\3')
    elif changed == 'descriptor-state': machine.write(DESCRIPTOR+0x33, b'\1')
    elif changed == 'token-bound': machine.w32(DESCRIPTOR+0x2C, 5)
    elif changed == 'last-pointer': machine.w32(CONTROL_SP+0x58, 0x02FFDD55)
    elif changed == 'caller': machine.w32(CONTROL_SP+0x6C, 0x03B48DB1)
    elif changed == 'frame-table': machine.w32(CONTROL_SP+0x10, 0x06004808)
    elif changed == 'provider': machine.w32(0x0316980C, 0x031697D8)
    elif changed == 'callback': machine.w32(0x031697D4, 0x03B4D263)
    elif changed == 'callback-tag': machine.write(0x031697D0, b'\xA9\0')
    elif changed == 'source-register': machine.cpu.set_reg(0, 0x10)
    elif changed == 'wrong-image':
        image = machine.firmware
        raw = image.file_data[:-1]+bytes([image.file_data[-1] ^ 1])
        machine.firmware = SimpleNamespace(data=raw, file_data=raw, sha256=image.sha256)
    else:
        address = 0x03BB90BC if changed == 'code' else 0x03BBBBC0
        machine.memory.write_code(address, bytes([machine.read(address, 1)[0] ^ 1]))
    before = protected(machine)
    if changed == 'wrong-image':
        with pytest.raises(Trap): machine.board.write(CONTROL, 2, 0x11)
        assert protected(machine) == before
    else:
        machine.board.write(CONTROL, 2, 0x11)
        assert_storage_only(machine, before, {ENABLE: 0, CONTROL: 0x11})


@pytest.mark.parametrize('index,changed', ((0, 'source-lowhalf'), (2, 'source-lowhalf'),
    (0, 'channel'), (0, 'start'), (0, 'end'), (0, 'outer-return'),
    (1, 'changed-frame'), (3, 'out-of-order'), (4, 'write-before-read'), (5, 'old-value')))
def test_range_storage_does_not_reopen_old_frame_or_require_rmw_order(window, index, changed):
    machine = window
    reach(machine, min(index, 4))
    if index == 5:
        assert machine.board.read(ENABLE, 2) == 0
        at_range(machine, 5)
    if changed == 'source-lowhalf': machine.cpu.set_reg(3 if index == 0 else 5, 0xB000 if index == 0 else 0xD380)
    elif changed == 'channel': machine.write(DESCRIPTOR+0x20, b'\1\0')
    elif changed == 'start': machine.w32(DESCRIPTOR, START+2)
    elif changed == 'end': machine.w32(DESCRIPTOR+0x10, END-2)
    elif changed == 'outer-return': machine.w32(RANGE_SP+0x54, 0x03B4D01D)
    elif changed == 'changed-frame': machine.w32(RANGE_SP+0x40, 0x11223344)
    elif changed == 'out-of-order': at_range(machine, 2)
    elif changed == 'write-before-read': at_range(machine, 5)
    address, value = (ENABLE, 0 if changed == 'old-value' else 1) if index >= 4 else STORES[2 if changed == 'out-of-order' else index][1:]
    before = protected(machine)
    expected = dict(machine.board.window_config.configuration)
    expected[address] = value
    machine.board.write(address, 2, value)
    assert_storage_only(machine, before, expected)


@pytest.mark.parametrize('operation,address,width,value', (
    ('write', CONTROL, 1, 0x11), ('write', CONTROL, 4, 0x11), ('write', CONTROL, 2, True),
    ('read', CONTROL, 2, None), ('read', 0x06004848, 2, None),
    ('write', 0x06004824, 4, START)))
def test_unknown_or_unstored_fields_and_invalid_widths_do_not_create_storage(window, operation, address, width, value):
    before = protected(window)
    with pytest.raises(Trap):
        if operation == 'read': window.board.read(address, width)
        else: window.board.write(address, width, value)
    assert protected(window) == before


@pytest.mark.parametrize('address,value', ((CONTROL, 0x10), (0x06004828, 0)))
def test_known_fields_accept_other_uint16_values_without_transfer_effects(window, address, value):
    before = protected(window)
    expected = dict(window.board.window_config.configuration)
    expected[address] = value
    window.board.write(address, 2, value)
    assert window.board.read(address, 2) == value
    assert_storage_only(window, before, expected)


@pytest.mark.parametrize('changed', ('foreign-lease', 'read-lease', 'pending',
                                     'component-attachment', 'library-attachment'))
def test_genuine_bus_and_component_ownership_conflicts_reject_atomically(window, changed):
    machine = window
    component = machine.board.window_config
    if changed == 'foreign-lease': machine.device_transaction = (machine.flash, CONTROL, CONTROL+2)
    elif changed == 'read-lease': machine.device_transaction = (machine.board, ENABLE, ENABLE+2)
    elif changed == 'pending': machine.pending = ('stop', 'UNFINISHED_OWNER')
    elif changed == 'component-attachment': machine.board.window_config = window_module.WindowConfig(machine)
    else: machine.rom_library.machine = SimpleNamespace()
    before = protected(machine)
    with pytest.raises(Trap):
        if changed == 'read-lease': component.read(ENABLE, 2)
        else: component.write(CONTROL, 2, 0x11)
    assert protected(machine) == before


def test_exact_owned_halfword_write_lease_is_supported(window):
    machine = window
    lease = (machine.board, CONTROL, CONTROL+2)
    machine.device_transaction = lease
    before = protected(machine)
    machine.board.window_config.write(CONTROL, 2, 0x21)
    assert machine.device_transaction is lease
    assert_storage_only(machine, before, {ENABLE: 0, CONTROL: 0x21})


@pytest.mark.parametrize('point', ('control', 'first-range', 'pending-rmw', 'done'))
def test_window_state_roundtrip_reset_and_retired_frames(window, tmp_path, point):
    machine = window
    if point == 'control': control(machine); machine.write(CONTROL_SP, b'X'*0x70)
    elif point == 'done':
        complete(machine)
        machine.write(CONTROL_SP, b'X'*0x70); machine.write(RANGE_SP, b'Y'*0x60)
    else:
        reach(machine, 1 if point == 'first-range' else 4)
        if point == 'pending-rmw': assert machine.board.read(ENABLE, 2) == 0
    before = protected(machine)
    assert json.loads(json.dumps(machine.summary()))['window_config']['policy'] == window_module.POLICY
    path = tmp_path/f'{point}.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before and protected(machine) == before
    assert restored.board.window_config.machine is restored
    if point == 'pending-rmw':
        at_range(restored, 5); restored.board.write(ENABLE, 2, 1)
        assert restored.board.window_config.configuration[ENABLE] == 1
    reset = restored.reset()
    assert reset.board.window_config.configuration == {ENABLE: 0}
    assert set(vars(reset.board.window_config)) == {'machine', 'firmware', 'configuration'}
    assert not reset.flash.path.exists()


@pytest.mark.parametrize('corruption', ('policy', 'missing-enable', 'unknown-address',
    'bool-value', 'wide-value', 'negative-value', 'extra'))
def test_archive_rejects_foreign_or_impossible_configuration_before_adoption(window, tmp_path, corruption):
    machine = window
    reach(machine, 4); assert machine.board.read(ENABLE, 2) == 0
    path = tmp_path/'valid.ppst'; save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json']); nodes = manifest['graph']['nodes']
    component = next(node for node in nodes if node.get('cls') == 'ot756.window_config.WindowConfig')
    def item(node, key, value): next(pair for pair in node['items'] if pair[0] == key)[1] = value
    backing = nodes[component['attrs']['configuration']['ref']]
    if corruption == 'policy': manifest['identity']['configuration_sha256'] = '0'*64
    elif corruption == 'missing-enable': backing['items'] = [pair for pair in backing['items'] if pair[0] != ENABLE]
    elif corruption == 'unknown-address': backing['items'].append([0x06004848, 0])
    elif corruption == 'bool-value': item(backing, ENABLE, True)
    elif corruption == 'wide-value': item(backing, ENABLE, 0x10000)
    elif corruption == 'negative-value': item(backing, ENABLE, -1)
    else: component['attrs']['ready'] = True
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path/'invalid.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, bad)
    assert protected(machine) == before


def test_original_platform_calls_allocate_register_and_store_window_fields_from_reset_lcd(firmware, tmp_path):
    """Natural reset/LCD then controlled original BL sequence, not full boot."""
    machine = OT756Machine(firmware, OT756Profile(startup_latch=16,
        hold_startup_contact=True, counter_ticks_per_opportunity=32),
        output=tmp_path/'native-window', fresh=True, stop_at='LCD_STARTUP_FRAME')
    assert machine.run(10000) == 'LCD_STARTUP_FRAME'
    before_sp = machine.cpu.reg(13)
    before_nor = machine.flash.snapshot()
    before_irq_entries = machine.irq_entries
    rom = machine.read(START, 32), machine.read(END-32, 32)
    # Two controlled fragments execute actual platform BLs. The first publishes
    # the original provider, the second allocates/registers/configures through
    # the original resource APIs. No caller link or successful output is supplied.
    machine.cpu.branch(0x03B48D91)
    events = []
    target = [0x03B48D94]
    boundaries = (0x03B48DB0, 0x03B4D2C8, 0x03B4D2E2, 0x03B4D2F8,
                  0x03BB9176, 0x03B48DB4, 0x03B4CFE0, 0x03BB90F8,
                  0x03BB9102, 0x03BB910C, 0x03BB9116, 0x03BB9136,
                  0x03BB9158, 0x03B48DB8)
    def observe(uc, address, width, data):
        # These shared PCs also execute without the corresponding store on the
        # other flag branch. Distinguish the original branches before counting
        # retirement boundaries; both paths still have their own assertions.
        if address == 0x03BB9158 and machine.cpu.reg(4) == 2:
            assert machine.board.window_config.configuration == {ENABLE: 0}
            return
        if address == 0x03BB9176 and machine.cpu.reg(4) == 1:
            assert machine.board.window_config.configuration[ENABLE] == 1
            return
        if address in boundaries:
            events.append(dict(pc=address, r0=machine.cpu.reg(0), r1=machine.cpu.reg(1),
                configuration=dict(machine.board.window_config.configuration),
                descriptor=machine.read(DESCRIPTOR, 0x34)))
        if address == target[0]:
            machine.pending = ('stop', 'CONTROLLED_ORIGINAL_WINDOW_RETURN')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert machine.run(1000, quantum=100) == 'CONTROLLED_ORIGINAL_WINDOW_RETURN'
        assert machine.cpu.reg(13) == before_sp
        target[0] = 0x03B48DB8
        machine.cpu.branch(0x03B48DAD)
        assert machine.run(2000, quantum=100) == 'CONTROLLED_ORIGINAL_WINDOW_RETURN'
    finally:
        machine.uc.hook_del(hook)
    assert [event['pc'] for event in events] == list(boundaries)
    assert [event['r0'] for event in events[1:4]] == [0x02FFDD54, 0x02FFDD55, 0x02FFDD56]
    assert [int.from_bytes(event['descriptor'][0x22:0x25], 'little') for event in events[4:]] == [0x201]*(len(events)-4)
    assert events[4]['configuration'][CONTROL] == 0x11
    assert events[5]['r0'] == 0 and events[5]['descriptor'][0x33] == 1
    expected = {ENABLE: 0, CONTROL: 0x11}
    for event, (_, address, value) in zip(events[7:11], STORES):
        expected[address] = value
        assert event['configuration'] == expected
    assert events[11]['configuration'] == expected
    assert events[12]['configuration'] == expected | {ENABLE: 1}
    assert events[11]['r1'] == 0  # Original enable LDRH consumed the virtual baseline.
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == before_sp
    assert machine.u32(0x03169790) == machine.u32(DESCRIPTOR) == START
    assert machine.u32(0x03169794) == machine.u32(DESCRIPTOR+0x10) == END
    assert machine.read(0x03169798, 1) == b'\1'
    assert machine.u32(0x0316980C) == 0x031697D0
    assert machine.read(0x031697D0, 2) == b'\xA8\0' and machine.u32(0x031697D4) == 0x03B4D261
    assert machine.u32(0x031697FC) != 0  # Actual native provider allocation was published.
    assert machine.board.window_config.configuration[ENABLE] == 1
    assert (machine.read(START, 32), machine.read(END-32, 32)) == rom
    assert machine.irq_entries == before_irq_entries and machine.board.interrupts.causes == 0
    after_nor = machine.flash.snapshot()
    assert after_nor['elapsed_ticks'] > before_nor['elapsed_ticks']
    assert {key: value for key, value in after_nor.items() if key != 'elapsed_ticks'} == {
        key: value for key, value in before_nor.items() if key != 'elapsed_ticks'}
    assert not machine.flash.path.exists()
