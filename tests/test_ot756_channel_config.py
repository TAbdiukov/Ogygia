"""Stored native channel fields; controlled routines do not establish boot."""
from copy import deepcopy
import json
from types import SimpleNamespace
import zipfile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import channel_config as channel_module
from ot756.channel_config import C0, C4, D0, PIN, E808, CONTROL
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_external_port import controlled_native_configuration, native_probe_context


STACK = 0x2A34
# The masks/PCs below are independently decoded original instructions, not an
# iteration over the implementation's transaction table.
STEPS = (
    (0x03B2BC78, 0x03B2BC82, C0, 0x03B2BCA7, lambda old: old & 0xFF00, 0),
    (0x03B2BC64, 0x03B2BC70, D0, 0x03B2BCAD, lambda old: (old & 0xFFF8) | 2, 0),
    (0x03B2BCAE, 0x03B2BCB8, D0, 0x03B2BCAD, lambda old: (old & 0xFFF7)+8, 0),
    (0x03B2BC4C, 0x03B2BC56, C4, 0x03B2BCC1, lambda old: old & 0xFFFC, 1),
    (0x03B2BCC0, 0x03B2BCC8, C4, 0x03B2BCC1, lambda old: old & 0xFFFB, 0),
    (0x03B2BC38, 0x03B2BC3E, C0, 0x03B2BCCF, lambda old: old & 0xFEFF, 1),
    (0x03B2BCD2, 0x03B2BCDE, PIN, 0x03B2BCCF, lambda old: 7, 1),
    (0x03B2BCE2, 0x03B2BCEC, E808, 0x03B2BCCF, lambda old: (old & 0xFFC7)+8, 1),
    (0x03B2BCEE, 0x03B2BCF4, CONTROL, 0x03B2BCCF, lambda old: old & 0xDFFF, 1),
)


def at(machine, index, *, write=False, value=0, sp=STACK):
    read_pc, write_pc, address, lr, transform, source = STEPS[index]
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x40000033)
    for register, contents in ((13, sp), (14, lr), (0, 0), (1, 0), (2, C0),
                                (3, 0), (4, 16 if index < 2 else C0)):
        machine.cpu.set_reg(register, contents)
    if index == 1:
        machine.cpu.set_reg(0, 2 if write else 0x40000000)
        machine.cpu.set_reg(3, 0xFFF8)
    elif index == 2:
        machine.cpu.set_reg(0, 1)
        machine.cpu.set_reg(1, 0xFFF7)
    elif index == 3:
        machine.cpu.set_reg(3, 0xFFFC)
    elif index == 4:
        machine.cpu.set_reg(0, 1)
        machine.cpu.set_reg(1, 0xFFFB)
    elif index == 5:
        machine.cpu.set_reg(0, C0)
        machine.cpu.set_reg(2, 0xFEFF)
    elif index == 6:
        machine.cpu.set_reg(0, 0x060080C0)
        machine.cpu.set_reg(1, 7 if write else 0x031639A7)
    elif index in (7, 8):
        machine.cpu.set_reg(0, CONTROL)
        machine.cpu.set_reg(2, 0xFFC7 if index == 7 else 0xDFFF)
    if write:
        machine.cpu.set_reg(source, value)
    machine.cpu.branch((write_pc if write else read_pc) | 1)


@pytest.fixture
def channel(controlled_library):
    """Synthetic frame after original external configuration/error instructions."""
    machine = controlled_library
    controlled_native_configuration(machine)
    native_probe_context(machine)
    machine.cpu.run(11)
    assert machine.board.external_port.stage == 'unavailable'
    assert machine.board.external_port.configuration[CONTROL] == 0x80
    machine.write(STACK, bytes(0x10))
    machine.w32(STACK, 16)
    machine.w32(STACK+4, 0x03B2BD27)
    machine.w32(STACK+0xC, 0x03B48D91)
    machine.board.requested_clock_mask |= 0x200
    at(machine, 0)
    return machine


def rmw(machine, index):
    at(machine, index)
    old = machine.board.read(STEPS[index][2], 2)
    value = STEPS[index][4](old)
    at(machine, index, write=True, value=value)
    machine.board.write(STEPS[index][2], 2, value)
    return old, value


def reach(machine, index):
    for completed in range(index):
        rmw(machine, completed)
    at(machine, index)


def protected(machine):
    return (export_context(machine.cpu.save(), machine.cpu), machine.read(STACK, 0x10),
            machine.read(0x031639A4, 4), deepcopy(machine.board.channel_config.summary()),
            deepcopy(machine.board.external_port.summary()), machine.board.interrupts.snapshot(),
            machine.board.requested_clock_mask, deepcopy({key: value for key, value in vars(machine.board.timers).items() if key not in ('trace','_machine')}), machine.flash.snapshot())


def test_virtual_zero_storage_and_native_field_pairs_preserve_external_owner(channel):
    machine = channel
    component = machine.board.channel_config
    port = machine.board.external_port
    before_ram = machine.read(STACK, 0x10), machine.read(0x031639A4, 4)
    before_port = deepcopy(port.summary())
    assert component.configuration == {C0: 0, C4: 0, D0: 0, PIN: 0, E808: 0}
    observed = [rmw(machine, index) for index in range(9)]
    assert observed == [(0, 0), (0, 2), (2, 10), (0, 0), (0, 0), (0, 0), (0, 7), (0, 8), (0x80, 0x80)]
    assert component.configuration == {C0: 0, C4: 0, D0: 10, PIN: 7, E808: 8}
    assert component.step == 9 and component.pending is component.owner is None
    assert component.retired_sp == STACK
    assert port.summary() == before_port and port.configuration[CONTROL] == 0x80
    assert CONTROL not in component.configuration and E808 not in port.configuration
    assert (machine.read(STACK, 0x10), machine.read(0x031639A4, 4)) == before_ram
    component.validate_state()


def test_new_component_can_validate_virtual_reset_without_image_or_live_services():
    component = channel_module.ChannelConfig(SimpleNamespace())
    component.validate_state()
    assert component.step == 0 and component.owner is component.pending is None
    assert component.configuration == {C0: 0, C4: 0, D0: 0, PIN: 0, E808: 0}


def test_idle_external_reset_zero_is_shared_without_fabricating_a_probe(controlled_library):
    machine = controlled_library
    machine.write(STACK, bytes(0x10)); machine.w32(STACK, 16)
    machine.w32(STACK+4, 0x03B2BD27); machine.w32(STACK+0xC, 0x03B48D91)
    machine.board.requested_clock_mask |= 0x200
    before_port = deepcopy(machine.board.external_port.summary())
    for index in range(9): rmw(machine, index)
    assert machine.board.external_port.summary() == before_port
    assert machine.board.external_port.stage == 'reset' and machine.board.external_port.probe_count == 0
    assert machine.board.external_port.configuration[CONTROL] == 0
    machine.board.channel_config.validate_state()


@pytest.mark.parametrize('old', (0, 4, 0xA55A, 0xFFFF))
@pytest.mark.parametrize('index', range(9))
def test_instruction_field_algebra_retains_only_binary_selected_bits(index, old):
    # Algebra is independently useful with nonzero retained fields. Such bits
    # are not made reachable saved states under the supported virtual reset0.
    expected = None if index == 6 and old & 7 == 4 else STEPS[index][4](old)
    assert channel_module.ChannelConfig.transform(index, old) == expected


@pytest.mark.parametrize('step,old', ((True, 0), (0, False), (-1, 0), (9, 0), (0, -1), (0, 0x10000), (0.0, 0)))
def test_field_algebra_requires_typed_bounded_step_and_halfword(step, old):
    with pytest.raises(ValueError): channel_module.ChannelConfig.transform(step, old)


@pytest.mark.parametrize('index', range(9))
def test_active_native_rmw_owns_completion_without_reserving_unstarted_storage(channel, index):
    machine = channel
    reach(machine, index)
    value = STEPS[index][4](0x80 if index == 8 else 2 if index == 2 else 0)
    at(machine, index, write=True, value=value)
    before = protected(machine)
    if index==0:
        # Before any read receipt exists this is an ordinary stored halfword.
        machine.board.write(STEPS[index][2],2,value)
        assert machine.board.channel_config.step==0
        assert machine.board.channel_config.owner is machine.board.channel_config.pending is None
    else:
        with pytest.raises(Trap):machine.board.write(STEPS[index][2],2,value)
        assert protected(machine)==before
    at(machine, index)
    old = machine.board.read(STEPS[index][2], 2)
    value = STEPS[index][4](old) ^ 1
    at(machine, index, write=True, value=value)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(STEPS[index][2], 2, value)
    assert protected(machine) == before


@pytest.mark.parametrize('changed', ('pc', 'lr', 'mode', 'state', 'clock', 'gate', 'sp-alignment',
    'saved-inner-return', 'saved-platform-return', 'copied-stack', 'base-register',
    'code', 'literal', 'wrapper-code', 'caller-code', 'image-property', 'wrong-image'))
def test_recognized_initializer_entry_keeps_protocol_guards_while_other_callers_use_storage(channel, changed):
    machine = channel
    if changed == 'pc': machine.cpu.branch(0x03B2BC7B)
    elif changed == 'lr': machine.cpu.set_reg(14, 0x03B2BCA9)
    elif changed == 'mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x32)
    elif changed == 'state': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'clock': machine.board.requested_clock_mask &= ~0x200
    elif changed == 'gate': machine.board.interrupts.depth = 1
    elif changed == 'sp-alignment': machine.cpu.set_reg(13, STACK+2)
    elif changed == 'saved-inner-return': machine.w32(STACK+4, 0x03B2BD25)
    elif changed == 'saved-platform-return': machine.w32(STACK+0xC, 0x03B48D8F)
    elif changed == 'copied-stack': machine.cpu.set_reg(13, 0xD0C8)
    elif changed == 'base-register': machine.cpu.set_reg(2, C4)
    elif changed in ('image-property', 'wrong-image'):
        image = machine.firmware
        raw = image.file_data if changed == 'image-property' else image.file_data[:-1]+bytes([image.file_data[-1] ^ 1])
        machine.firmware = SimpleNamespace(data=raw, file_data=raw,
            sha256='0'*64 if changed == 'image-property' else image.sha256)
    else:
        address = {'code': 0x03B2BC76, 'literal': 0x03B2BFC8,
                   'wrapper-code': 0x03B2BD22, 'caller-code': 0x03B48D8C}[changed]
        machine.memory.write_code(address, bytes([machine.read(address, 1)[0] ^ 1]))
    before = protected(machine)
    # Entering IRQ mode selects its separate LR bank, so this is an ordinary
    # new caller rather than the recognized initializer PC/LR pair.
    if changed in ('pc','lr','mode'):
        assert machine.board.read(C0,2)==0
        assert machine.board.channel_config.step==0 and machine.board.channel_config.owner is None
    else:
        with pytest.raises(Trap):machine.board.read(C0,2)
    assert protected(machine)==before


@pytest.mark.parametrize('index,width', ((0, 1), (0, 4), (1, 1), (6, 4), (7, 1), (8, 4)))
def test_channel_only_accepts_proven_halfword_bus_transactions(channel, index, width):
    reach(channel, index)
    before = protected(channel)
    with pytest.raises(Trap): channel.board.read(STEPS[index][2], width)
    assert protected(channel) == before


@pytest.mark.parametrize('address', (0x060068C2, 0x060068D4, 0x060080C6, 0x0600E80C, 0x02000000))
def test_channel_configuration_does_not_open_neighbor_or_peer_status_registers(channel, address):
    before = protected(channel)
    with pytest.raises(Trap): channel.board.read(address, 2)
    assert protected(channel) == before


def test_image_cache_rejects_same_object_with_both_raw_references_replaced(channel):
    machine = channel
    machine.board.read(C0, 2)
    original = machine.firmware.file_data
    replaced = original[:-1]+bytes([original[-1] ^ 1])
    object.__setattr__(machine.firmware, 'data', replaced)
    object.__setattr__(machine.firmware, 'file_data', replaced)
    at(machine, 0, write=True, value=0)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(C0, 2, 0)
    assert protected(machine) == before


def test_shared_e800_and_board_ownership_reject_foreign_component(channel):
    machine = channel
    before = protected(machine)
    foreign = channel_module.ChannelConfig(machine)
    with pytest.raises(Trap): foreign.read(C0, 2)
    with pytest.raises(Trap): machine.board.external_port.channel_control(foreign)
    assert protected(machine) == before


def test_changed_configuration_or_frame_cannot_complete_an_old_rmw(channel):
    machine = channel
    assert machine.board.read(C0, 2) == 0
    machine.board.channel_config.configuration[C0] = 0x100
    at(machine, 0, write=True, value=0)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(C0, 2, 0)
    assert protected(machine) == before
    machine.board.channel_config.configuration[C0] = 0
    machine.w32(STACK+8, 0xCAFEBABE)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(C0, 2, 0)
    assert protected(machine) == before


@pytest.mark.parametrize('phase', ('field-read', 'field-written', 'control-read', 'configured'))
def test_shared_port_partial_or_unfinished_probe_lease_cannot_be_reused(channel, phase):
    machine = channel
    port = machine.board.external_port
    port.stage = phase
    port.probe_count = 0
    port.configuration = {0x0600E810: 0 if phase == 'field-read' else 0x2000,
                          CONTROL: 0x80 if phase == 'configured' else 0}
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(C0, 2)
    assert protected(machine) == before


@pytest.mark.parametrize('index', range(9))
def test_channel_pending_rmw_roundtrip_preserves_exact_owner_and_reset_isolation(channel, tmp_path, index):
    machine = channel
    reach(machine, index)
    old = machine.board.read(STEPS[index][2], 2)
    before = protected(machine)
    # A budget stop after LDRH must still write the ordinary CLI JSON report.
    reported = json.loads(json.dumps(machine.summary()))['channel_config']['owner']
    assert reported == {'sp': STACK, 'frame_hex': machine.read(STACK, 16).hex()}
    saved = tmp_path/f'pending-{index}.ppst'
    save_state(machine, saved)
    restored = load_state(machine, saved)
    assert protected(restored) == before and protected(machine) == before
    assert restored.board.channel_config.machine is restored
    value = STEPS[index][4](old)
    at(restored, index, write=True, value=value)
    restored.board.write(STEPS[index][2], 2, value)
    assert restored.board.channel_config.step == index+1
    reset = restored.reset()
    assert reset.board.channel_config.step == 0
    assert reset.board.channel_config.pending is reset.board.channel_config.owner is None
    assert reset.board.channel_config.configuration == {C0: 0, C4: 0, D0: 0, PIN: 0, E808: 0}
    assert reset.board.external_port.configuration[CONTROL] == 0
    assert protected(machine) == before and not reset.flash.path.exists()


def test_completed_channel_releases_frame_and_clock_lease_for_native_reuse(channel, tmp_path):
    machine = channel
    for index in range(9): rmw(machine, index)
    machine.write(STACK, b'R'*0x10)
    machine.board.requested_clock_mask &= ~0x200
    machine.cpu.set_reg(13, 0x45000)
    machine.board.channel_config.validate_state()
    path = tmp_path/'retired.ppst'
    before = protected(machine)
    save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before and restored.board.channel_config.retired_sp == STACK


def test_pending_rmw_restore_validates_captured_frame_independently_of_current_irq_context(channel, tmp_path):
    machine = channel
    reach(machine, 2)
    assert machine.board.read(D0, 2) == 2
    machine.cpu.set_reg(13, 0x45000)
    machine.cpu.set_reg(14, 0x214)
    machine.cpu.branch(0x13925)
    machine.board.interrupts.depth = 2
    before = protected(machine)
    path = tmp_path/'suspended-rmw.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before and protected(machine) == before
    restored.board.interrupts.depth = 0
    at(restored, 2, write=True, value=10)
    restored.board.write(D0, 2, 10)
    assert restored.board.channel_config.step == 3


@pytest.mark.parametrize('corruption', ('policy', 'step', 'pending-old', 'pending-step', 'owner',
    'config', 'config-key', 'external-control', 'extra-field'))
def test_channel_archive_rejects_foreign_or_impossible_rmw_before_adoption(channel, tmp_path, corruption):
    machine = channel
    reach(machine, 2)
    machine.board.read(D0, 2)
    path = tmp_path/'valid.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json']); nodes = manifest['graph']['nodes']
    component = next(node for node in nodes if node.get('cls') == 'ot756.channel_config.ChannelConfig')
    def item(node, key, value): next(pair for pair in node['items'] if pair[0] == key)[1] = value
    if corruption == 'policy': manifest['identity']['configuration_sha256'] = '0'*64
    elif corruption == 'step': component['attrs']['step'] = 1
    elif corruption == 'pending-old': item(nodes[component['attrs']['pending']['ref']], 'old', 3)
    elif corruption == 'pending-step': item(nodes[component['attrs']['pending']['ref']], 'step', True)
    elif corruption == 'owner': item(nodes[component['attrs']['owner']['ref']], 'sp', STACK+4)
    elif corruption in ('config', 'config-key'):
        values = nodes[component['attrs']['configuration']['ref']]
        if corruption == 'config': next(pair for pair in values['items'] if pair[0] == D0)[1] = 0xFFFF
        else: values['items'][0][0] = CONTROL
    elif corruption == 'external-control':
        port = next(node for node in nodes if node.get('cls') == 'ot756.external_port.ExternalPort')
        values = nodes[port['attrs']['configuration']['ref']]
        next(pair for pair in values['items'] if pair[0] == CONTROL)[1] = 0
    else: component['attrs']['unproved_status'] = True
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path/'invalid.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, bad)
    assert protected(machine) == before


def test_original_wrapper_initializes_channel_fields_and_native_ram_before_object_creation(firmware, tmp_path):
    """Natural LCD prefix, then explicit original BD20 entry; not native boot."""
    machine = OT756Machine(firmware, OT756Profile(startup_latch=16,
        hold_startup_contact=True, counter_ticks_per_opportunity=32),
        output=tmp_path/'native-channel', fresh=True, stop_at='LCD_STARTUP_FRAME')
    assert machine.run(10000) == 'LCD_STARTUP_FRAME'
    port_before = deepcopy(machine.board.external_port.summary())
    assert port_before['stage'] in ('reset', 'unavailable')
    old_control = machine.board.external_port.configuration[CONTROL]
    old_clock = machine.board.configuration[0x06000004]
    before_nor = machine.flash.snapshot()
    before_irq = machine.board.interrupts.snapshot()
    sp = 0x3A000
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x40000033)
    machine.cpu.set_reg(13, sp)
    machine.cpu.set_reg(14, 0x03B48D91)
    machine.cpu.branch(0x03B2BD21)
    events = []
    target = [0x03B2BC7A]
    def observe(uc, address, width, data):
        if address in (0x03B2BC5A, 0x03B2BC5C, 0x03B2BC44, 0x03B2BC46,
                       0x03B2BD04, 0x03B2BD08, 0x03B2BD0E, 0x03B2BD16, 0x03B2BD18,
                       0x03B2BD1C, 0x03B2BD1E, 0x03B2BD26):
            events.append(dict(pc=address, r0=machine.cpu.reg(0), r1=machine.cpu.reg(1),
                fields=machine.read(0x031639A4, 4), clock=machine.board.configuration[0x06000004]))
        if address == target[0]:
            machine.pending = ('stop', 'CONTROLLED_CHANNEL_BOUNDARY')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert machine.run(1000, quantum=100) == 'CONTROLLED_CHANNEL_BOUNDARY'
        assert machine.cpu.reg(15) == 0x03B2BC7A  # Original LDRH retired, STRH has not.
        assert machine.board.channel_config.pending == {'step': 0, 'address': C0, 'old': 0}
        state = tmp_path/'native-pending-rmw.ppst'
        save_state(machine, state)
        clone = load_state(machine, state)
        assert export_context(clone.cpu.save(), clone.cpu) == export_context(machine.cpu.save(), machine.cpu)
        assert clone.read(sp-0x10, 0x10) == machine.read(sp-0x10, 0x10)
        target[0] = 0x03B2BD26
        assert machine.run(1000, quantum=100) == 'CONTROLLED_CHANNEL_BOUNDARY'
    finally:
        machine.uc.hook_del(hook)
    assert [event['pc'] for event in events] == [0x03B2BC5A, 0x03B2BC5C,
        0x03B2BC44, 0x03B2BC46, 0x03B2BD04, 0x03B2BD08, 0x03B2BD0E,
        0x03B2BD16, 0x03B2BD18, 0x03B2BD1C, 0x03B2BD1E, 0x03B2BD26]
    assert events[0]['r0'] == 0 and events[0]['r1'] == 0x031639A6
    assert events[1]['fields'][2] == 0
    assert events[2]['r0'] == 0 and events[2]['r1'] == 0x031639A7
    assert events[3]['fields'][3] == 0
    # Independent exact-image metadata: resource180A is one byte FF at raw
    # 7FDB39/runtime02FFDB39. A NULL/vector pointer cannot count as this proof.
    assert events[4]['r0'] == 0x02FFDB39
    assert machine.firmware.data[0x7FDB39] == 0xFF and events[5]['r0'] == 0xFF
    assert events[6]['clock'] == old_clock
    assert events[7]['r1'] == old_clock | 0x100 and events[8]['clock'] == old_clock | 0x100
    assert events[9]['r0'] == 0 and events[9]['r1'] == 0x031639A4
    assert events[10]['fields'][:2] == b'\0\0'
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == sp-8
    assert machine.board.channel_config.configuration == {C0: 0, C4: 0, D0: 10, PIN: 7, E808: 8}
    assert machine.board.channel_config.step == 9 and machine.board.channel_config.retired_sp == sp-0x10
    assert machine.board.external_port.summary() == port_before
    assert machine.board.external_port.configuration[CONTROL] == old_control
    assert machine.board.interrupts.snapshot() == before_irq
    assert not machine.board.requested_clock_mask & 0x200
    assert not machine.flash.path.exists()
    after_nor = machine.flash.snapshot()
    assert after_nor['elapsed_ticks'] > before_nor['elapsed_ticks']
    assert {key: value for key, value in after_nor.items() if key != 'elapsed_ticks'} == {
        key: value for key, value in before_nor.items() if key != 'elapsed_ticks'}
    # Restoration resumes at the real post-LDR instruction; it does not replay
    # the consumed endpoint read or set a PC/result to simulate completion.
    def clone_return(uc, address, width, data):
        clone.pending = ('stop', 'CONTROLLED_CHANNEL_RESTORED_RETURN')
        uc.emu_stop()
    clone_hook = clone.uc.hook_add(UC_HOOK_CODE, clone_return, begin=0x03B2BD26, end=0x03B2BD26)
    try:
        assert clone.run(1000, quantum=100) == 'CONTROLLED_CHANNEL_RESTORED_RETURN'
    finally:
        clone.uc.hook_del(clone_hook)
    assert export_context(clone.cpu.save(), clone.cpu) == export_context(machine.cpu.save(), machine.cpu)
    assert clone.read(0x031639A4, 4) == machine.read(0x031639A4, 4)
    assert clone.board.channel_config.summary() == machine.board.channel_config.summary()
    assert clone.board.external_port.summary() == machine.board.external_port.summary()
