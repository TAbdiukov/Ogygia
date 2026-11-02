"""The actual native interrupt-disable store provides no SIM card response."""
import os

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.sim_startup import BASE, IRQ_ENABLE
from phoneemu.errors import Trap


@pytest.fixture
def native_sim():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    def create(*, startup=True):
        events = []
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
            entry=0x080F6EB0, reset_cpsr=0xF3, remap=False, nor_identification=False,
            startup_config=startup, assert_bootstrap=False, timers=False, interrupts=False,
            boot_power=False, boot_inputs=False, security_engine=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        machine.cpu.set_reg(5, BASE)
        return machine, events
    return create


def test_actual_native_zero_irqen_store_reaches_only_documented_passive_latch(native_sim):
    machine, events = native_sim()
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_sim_interrupt_disable')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080F6EB6, end=0x080F6EB6)
    machine.cpu.branch(0x080F6EB3)
    try:
        assert machine.run(1, quantum=5) == 'native_sim_interrupt_disable'
    finally:
        machine.uc.hook_del(hook)
    state = machine.board.sim_startup.snapshot()
    assert state['disable_writes'] == 1 and state['last_write_pc'] == 0x080F6EB4
    assert state['irq_enable'] == 0 and state['irq_enable_field_mask'] == 0x7FF
    assert state['physical_card_presence'] == 'UNKNOWN; no input supplied'
    assert machine.board.read(IRQ_ENABLE, 2) == 0
    assert machine.device_transaction is None
    stores = [data for category, event, data in events if category == 'mmio' and event == 'access'
              and data['direction'] == 'write']
    assert [(data['address'], data['width'], data['value'], data['pc']) for data in stores] == [
        (IRQ_ENABLE, 2, 0, 0x080F6EB4)]
    assert machine.diagnostic('review')['sim_startup']['disable_writes'] == 1


@pytest.mark.parametrize('offset', [0, 0x14, 0x30, 0x40, 0x60])
def test_no_card_status_count_data_clock_or_activation_response_is_supplied(native_sim, offset):
    machine, _ = native_sim()
    with pytest.raises(Trap, match='Unsupported essential OT208 SIM register'):
        machine.board.read(BASE + offset, 2)
    with pytest.raises(Trap, match='Unsupported essential OT208 SIM register'):
        machine.board.write(BASE + offset, 2, 0)
    assert machine.board.sim_startup.snapshot()['disable_writes'] == 0


@pytest.mark.parametrize('width', [1, 4])
def test_sim_enable_access_does_not_widen_native_halfword_contract(native_sim, width):
    machine, _ = native_sim()
    with pytest.raises(Trap, match='width/alignment'):
        machine.board.read(IRQ_ENABLE, width)
    with pytest.raises(Trap, match='width/alignment'):
        machine.board.write(IRQ_ENABLE, width, 0)


def test_nonzero_irq_enable_and_byte_memory_apis_remain_diagnostic(native_sim):
    machine, _ = native_sim()
    for value in (0x40, 0x3E, 0x7FF):
        with pytest.raises(Trap, match='nonzero enables'):
            machine.board.write(IRQ_ENABLE, 2, value)
    for reader in (machine.read, machine.diagnostic_memory_read):
        with pytest.raises(Trap, match='MMIO or unmapped'):
            reader(IRQ_ENABLE, 2)
    assert machine.board.sim_startup.snapshot()['disable_writes'] == 0


def test_startup_disabled_profile_has_no_optional_sim_owner_or_page(native_sim):
    machine, _ = native_sim(startup=False)
    assert machine.board.sim_startup is None
    assert not any(start <= BASE <= end for start, end, permissions in machine.uc.mem_regions())
    with pytest.raises(Trap, match='Unknown essential MMIO'):
        machine.board.read(IRQ_ENABLE, 2)
