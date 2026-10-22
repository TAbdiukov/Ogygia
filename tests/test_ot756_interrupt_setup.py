"""Exact write-only IRQ setup; controlled original calls are not native boot."""
from copy import deepcopy
import json
from types import SimpleNamespace
import zipfile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import interrupt_setup as irq_setup_module
from ot756.interrupt_setup import CONTROL, GATE, HANDLERS
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


STACK = 0x2A3C
EXPECTED_HANDLERS = ((0x3C308, 0x16BD5), (0x3C30C, 0x16E35),
                     (0x3C314, 0x16E6D), (0x3C320, 0x16F69), (0x3C324, 0x16F85))
SOURCE_CONFIGURATION = {0: 11, 1: 19, 3: 14, 6: 17, 7: 18}


def at(machine, index):
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(14, 0x03B76A71)
    machine.cpu.set_reg(0, 0x60 if index == 0 else 1)
    machine.cpu.set_reg(1, 0x06006000 if index == 0 else 0x06004000)
    machine.cpu.branch((0x03B76A74 if index == 0 else 0x03B76A7A) | 1)


@pytest.fixture
def setup(controlled_library):
    """Synthetic native013-equivalent frame/table/configuration, not a boot."""
    machine = controlled_library
    machine.write(STACK, bytes(8))
    machine.w32(STACK, 0x58D9)
    machine.w32(STACK+4, 0x03B48DA1)
    for address, pointer in EXPECTED_HANDLERS:
        machine.w32(address, pointer)
    irq = machine.board.interrupts
    irq.initialization_control = 0
    for source, configuration in SOURCE_CONFIGURATION.items():
        irq.configuration[source] = configuration
        irq.mask &= ~(1 << source)
    machine.write(0x03166AE0, b'\xA5\x5A\xC3\x3C')
    at(machine, 0)
    return machine


def protected(machine):
    timers = deepcopy({key: value for key, value in vars(machine.board.timers).items() if key not in ('trace','_machine')})
    return (export_context(machine.cpu.save(), machine.cpu), machine.read(STACK, 8),
            machine.read(0x03166AE0, 4), machine.read(0x3C308, 0x20),
            deepcopy(machine.board.interrupt_setup.summary()), machine.board.interrupts.snapshot(),
            machine.board.requested_clock_mask, timers, machine.flash.snapshot())


def first(machine):
    at(machine, 0)
    machine.board.write(CONTROL, 2, 0x60)


def complete(machine):
    first(machine)
    at(machine, 1)
    machine.board.write(GATE, 2, 1)


def test_declared_virtual_reset_has_no_readback_or_device_effect_without_image():
    component = irq_setup_module.InterruptSetup(SimpleNamespace())
    component.validate_state()
    assert component.step == 0 and component.configuration == {}
    assert component.owner is component.retired_sp is None


def test_two_native_configuration_stores_do_not_clear_ram_or_raise_interrupts(setup):
    machine = setup
    component = machine.board.interrupt_setup
    assert tuple(HANDLERS) == EXPECTED_HANDLERS
    old = (machine.read(0x03166AE0, 4), machine.board.interrupts.snapshot(),
           machine.board.requested_clock_mask, machine.board.timers.counter)
    first(machine)
    assert component.configuration == {CONTROL: 0x60} and component.step == 1
    assert component.owner == {'sp': STACK, 'frame': machine.read(STACK, 8)}
    assert json.loads(json.dumps(component.summary()))['owner'] == {
        'sp': STACK, 'frame_hex': machine.read(STACK, 8).hex()}
    assert json.loads(json.dumps(machine.summary()))['interrupt_setup']['step'] == 1
    at(machine, 1)
    machine.board.write(GATE, 2, 1)
    assert component.configuration == {CONTROL: 0x60, GATE: 1} and component.step == 2
    assert component.owner is None and component.retired_sp == STACK
    assert (machine.read(0x03166AE0, 4), machine.board.interrupts.snapshot(),
            machine.board.requested_clock_mask, machine.board.timers.counter) == old
    component.validate_state()


@pytest.mark.parametrize('index,width,value', ((0, 1, 0x60), (0, 4, 0x60), (1, 1, 1),
    (1, 4, 1), (0, 2, 0), (0, 2, 0x61), (1, 2, 0), (1, 2, True)))
def test_only_exact_original_halfword_values_are_accepted(setup, index, width, value):
    if index: first(setup)
    at(setup, index)
    before = protected(setup)
    with pytest.raises(Trap): setup.board.write(GATE if index else CONTROL, width, value)
    assert protected(setup) == before


@pytest.mark.parametrize('changed', ('pc', 'lr', 'mode', 'state', 'sp-alignment', 'saved-return',
    'copied-stack', 'gate', 'r0', 'r1', 'slot', 'source-config', 'source-mask',
    'copied-handler', 'initializer', 'literal', 'caller', 'lifetime', 'wrong-image',
    'initialization-control', 'cause'))
def test_initial_setup_requires_owned_native_frame_code_slots_and_controller(setup, changed):
    machine = setup
    if changed == 'pc': machine.cpu.branch(0x03B76A77)
    elif changed == 'lr': machine.cpu.set_reg(14, 0x03B76A73)
    elif changed == 'mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x32)
    elif changed == 'state': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'sp-alignment': machine.cpu.set_reg(13, STACK+2)
    elif changed == 'saved-return': machine.w32(STACK+4, 0x03B48D9F)
    elif changed == 'copied-stack': machine.cpu.set_reg(13, 0xD0C8)
    elif changed == 'gate': machine.board.interrupts.depth = 1
    elif changed == 'r0': machine.cpu.set_reg(0, 0x61)
    elif changed == 'r1': machine.cpu.set_reg(1, 0x06006004)
    elif changed == 'slot': machine.w32(0x3C324, 0x16F87)
    elif changed == 'source-config': machine.board.interrupts.configuration[7] ^= 1
    elif changed == 'source-mask': machine.board.interrupts.mask |= 1 << 7
    elif changed == 'initialization-control': machine.board.interrupts.initialization_control = None
    elif changed == 'cause': machine.board.interrupts.set_source(19, True, owner='deferred-work')
    elif changed == 'lifetime': machine.remapped = False
    elif changed == 'wrong-image':
        image = machine.firmware
        raw = image.file_data[:-1]+bytes([image.file_data[-1] ^ 1])
        machine.firmware = SimpleNamespace(data=raw, file_data=raw, sha256=image.sha256)
    else:
        address = {'copied-handler': 0x16F84, 'initializer': 0x03B76A1C,
                   'literal': 0x03B76A9C, 'caller': 0x03B48D9C}[changed]
        machine.memory.write_code(address, bytes([machine.read(address, 1)[0] ^ 1]))
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(CONTROL, 2, 0x60)
    assert protected(machine) == before


@pytest.mark.parametrize('kind', ('skip-first', 'repeat-first', 'repeat-complete', 'foreign-frame'))
def test_setup_order_and_single_live_initializer_are_not_reusable(setup, kind):
    machine = setup
    if kind == 'skip-first': at(machine, 1); address, value = GATE, 1
    elif kind == 'repeat-first': first(machine); at(machine, 0); address, value = CONTROL, 0x60
    elif kind == 'foreign-frame':
        first(machine)
        machine.w32(STACK, 0x11223344)
        at(machine, 1); address, value = GATE, 1
    else:
        complete(machine); at(machine, 0); address, value = CONTROL, 0x60
    before = protected(machine)
    if kind == 'skip-first':
        # With no active initializer owner this is ordinary demand storage,
        # not permission to skip the initializer's CONTROL transaction.
        demand = deepcopy(machine.board.dsp_mailbox.summary())
        machine.board.write(address, 2, value)
        demand['demand_word'] = 1
        assert machine.board.dsp_mailbox.summary() == demand
        assert machine.board.interrupt_setup.step == 0
        assert machine.board.interrupt_setup.configuration == {}
        assert machine.board.interrupt_setup.owner is None
    else:
        with pytest.raises(Trap): machine.board.write(address, 2, value)
    assert protected(machine) == before


@pytest.mark.parametrize('address,width', ((CONTROL, 2), (GATE, 2), (0x06006014, 2),
    (0x0600400C, 2), (CONTROL, 4), (GATE, 1)))
def test_completed_setup_preserves_passive_gate_storage_but_not_unknown_status_reads(setup, address, width):
    complete(setup)
    before = protected(setup)
    demand = deepcopy(setup.board.dsp_mailbox.summary())
    if (address, width) == (GATE, 2):
        assert setup.board.read(address, width) == 1
        assert setup.board.dsp_mailbox.demand_word is None
    else:
        with pytest.raises(Trap): setup.board.read(address, width)
    assert setup.board.dsp_mailbox.summary() == demand
    assert protected(setup) == before


@pytest.mark.parametrize('point', ('reset', 'first-store', 'complete'))
def test_setup_state_roundtrip_reset_and_retired_frame_reuse(setup, tmp_path, point):
    machine = setup
    if point == 'first-store': first(machine)
    elif point == 'complete':
        complete(machine)
        machine.write(STACK, b'R'*8)
    before = protected(machine)
    assert json.loads(json.dumps(machine.summary()))['interrupt_setup']['step'] == machine.board.interrupt_setup.step
    path = tmp_path/f'{point}.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before and protected(machine) == before
    assert restored.board.interrupt_setup.machine is restored
    if point == 'first-store':
        at(restored, 1)
        restored.board.write(GATE, 2, 1)
        assert restored.board.interrupt_setup.step == 2
    reset = restored.reset()
    assert reset.board.interrupt_setup.configuration == {} and reset.board.interrupt_setup.step == 0
    assert reset.board.interrupt_setup.owner is reset.board.interrupt_setup.retired_sp is None
    assert not reset.flash.path.exists()


@pytest.mark.parametrize('corruption', ('policy', 'step', 'value', 'key', 'owner', 'frame', 'retired', 'extra'))
def test_setup_archive_rejects_incompatible_or_impossible_owned_state(setup, tmp_path, corruption):
    machine = setup
    first(machine)
    path = tmp_path/'valid.ppst'; save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json']); nodes = manifest['graph']['nodes']
    component = next(node for node in nodes if node.get('cls') == 'ot756.interrupt_setup.InterruptSetup')
    def item(node, key, value): next(pair for pair in node['items'] if pair[0] == key)[1] = value
    if corruption == 'policy': manifest['identity']['configuration_sha256'] = '0'*64
    elif corruption == 'step': component['attrs']['step'] = True
    elif corruption in ('value', 'key'):
        config = nodes[component['attrs']['configuration']['ref']]
        config['items'][0][1 if corruption == 'value' else 0] = 1 if corruption == 'value' else GATE
    elif corruption in ('owner', 'frame'):
        owner = nodes[component['attrs']['owner']['ref']]
        item(owner, 'sp' if corruption == 'owner' else 'frame', STACK+4 if corruption == 'owner' else [])
    elif corruption == 'retired': component['attrs']['retired_sp'] = STACK
    else: component['attrs']['unproved_status'] = 1
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path/'invalid.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, bad)
    assert protected(machine) == before


def test_original_installer_executes_own_slot_stores_ram_clear_and_pop_from_reset_seed(firmware, tmp_path):
    """Natural reset/LCD, then controlled original BL; no handler/return injection."""
    machine = OT756Machine(firmware, OT756Profile(startup_latch=16,
        hold_startup_contact=True, counter_ticks_per_opportunity=32),
        output=tmp_path/'native-irq-setup', fresh=True, stop_at='LCD_STARTUP_FRAME')
    assert machine.run(10000) == 'LCD_STARTUP_FRAME'
    # Execute the actual platform BL to create LR, followed by native PUSH/POP.
    # No caller link, handler slot, queue, RAM output or return value is supplied.
    before_sp = machine.cpu.reg(13)
    before_clock = machine.board.requested_clock_mask
    before_irq_entries = machine.irq_entries
    before_nor = machine.flash.snapshot()
    machine.cpu.branch(0x03B48D9D)
    events = []
    def observe(uc, address, width, data):
        if address in (0x03B76A70, 0x03B76A76, 0x03B76A7C, 0x03B76A80,
                       0x03B76A82, 0x03B48DA0):
            events.append(dict(pc=address, context=machine.context(), r0=machine.cpu.reg(0),
                r1=machine.cpu.reg(1), native_word=machine.u32(0x03166AE0),
                step=machine.board.interrupt_setup.step))
        if address == 0x03B48DA0:
            machine.pending = ('stop', 'CONTROLLED_ORIGINAL_INTERRUPT_SETUP_RETURN')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert machine.run(1000, quantum=100) == 'CONTROLLED_ORIGINAL_INTERRUPT_SETUP_RETURN'
    finally:
        machine.uc.hook_del(hook)
    assert [event['pc'] for event in events] == [0x03B76A70, 0x03B76A76,
        0x03B76A7C, 0x03B76A80, 0x03B76A82, 0x03B48DA0]
    assert [event['step'] for event in events] == [0, 1, 2, 2, 2, 2]
    assert events[1]['r0'] == 0x60 and events[1]['r1'] == 0x06006000
    assert events[2]['r0'] == 1 and events[2]['r1'] == 0x06004000
    assert events[3]['r0'] == 0 and events[3]['r1'] == 0x03166ADC
    assert events[4]['native_word'] == events[5]['native_word'] == 0
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == before_sp
    assert machine.board.interrupt_setup.configuration == {CONTROL: 0x60, GATE: 1}
    assert machine.board.interrupt_setup.retired_sp == before_sp-8
    assert machine.board.requested_clock_mask == before_clock
    assert machine.irq_entries == before_irq_entries and machine.board.interrupts.causes == 0
    for slot, pointer in EXPECTED_HANDLERS: assert machine.u32(slot) == pointer
    for source, value in SOURCE_CONFIGURATION.items():
        assert machine.board.interrupts.configuration[source] == value
        assert not machine.board.interrupts.mask & (1 << source)
    after_nor = machine.flash.snapshot()
    assert after_nor['elapsed_ticks'] > before_nor['elapsed_ticks']
    assert {key: value for key, value in after_nor.items() if key != 'elapsed_ticks'} == {
        key: value for key, value in before_nor.items() if key != 'elapsed_ticks'}
    assert not machine.flash.path.exists()
