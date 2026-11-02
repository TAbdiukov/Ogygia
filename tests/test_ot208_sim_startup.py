"""SIM IRQ disable is configuration, never a fabricated card response."""
import os

import pytest

from ot208.sim_startup import BASE, IRQ_ENABLE, IRQ_ENABLE_MASK, SIMPassiveStartup
from phoneemu.errors import Trap


def test_documented_irq_enable_fields_reset_disabled_and_retain_disable_writes():
    model = SIMPassiveStartup()
    assert model.read_override(IRQ_ENABLE, 2) == 0
    assert model.write_override(IRQ_ENABLE, 2, 0, pc=0x080F6EB4)
    assert model.write_override(IRQ_ENABLE, 2, 0)
    assert model.read_override(IRQ_ENABLE, 2) == 0
    state = model.snapshot()
    assert state['irq_enable'] == 0
    assert state['irq_enable_field_mask'] == IRQ_ENABLE_MASK == 0x7FF
    assert state['disable_writes'] == state['enable_reads'] == 2
    assert state['last_write_pc'] is None
    assert 'UNKNOWN' in state['physical_card_presence']
    assert 'UNKNOWN' in state['status_pending_atr_clock_completion_and_data']


@pytest.mark.parametrize('address', [BASE - 2, BASE + 0x1000, 0x80130010, 0x80180010, None, '0x80140010', True])
def test_other_pages_remain_unowned(address):
    model = SIMPassiveStartup()
    assert model.read_override(address, 2) is None
    assert model.write_override(address, 2, 0) is False
    assert model.snapshot()['disable_writes'] == model.snapshot()['enable_reads'] == 0


@pytest.mark.parametrize('width', [1, 4, 8, 0, -1, True, None, '2'])
def test_exact_halfword_width_is_preserved(width):
    model = SIMPassiveStartup()
    with pytest.raises(Trap, match='width'):
        model.read_override(IRQ_ENABLE, width)
    with pytest.raises(Trap, match='width'):
        model.write_override(IRQ_ENABLE, width, 0)
    assert model.snapshot()['disable_writes'] == model.snapshot()['enable_reads'] == 0


@pytest.mark.parametrize('offset', [0, 4, 8, 0x11, 0x14, 0x20, 0x24, 0x30, 0x34, 0x40, 0x48, 0x60, 0xFFF])
def test_other_control_status_fifo_and_protocol_registers_stay_diagnostic(offset):
    model = SIMPassiveStartup()
    with pytest.raises(Trap):
        model.read_override(BASE + offset, 2)
    with pytest.raises(Trap):
        model.write_override(BASE + offset, 2, 0)
    assert model.snapshot()['disable_writes'] == model.snapshot()['enable_reads'] == 0


@pytest.mark.parametrize('value', [1, 8, 0x40, 0x7FF, 0x8000, 0x10000, -1, True, False, None, '0'])
def test_nonzero_enables_and_invalid_bus_values_cannot_silently_succeed(value):
    model = SIMPassiveStartup()
    before = model.snapshot()
    with pytest.raises(Trap, match='interrupt enable'):
        model.write_override(IRQ_ENABLE, 2, value)
    assert model.snapshot() == before


@pytest.mark.parametrize('pc', [True, -1, 0x100000000, '0x80f6eb4'])
def test_invalid_diagnostic_pc_does_not_record_a_native_write(pc):
    model = SIMPassiveStartup()
    with pytest.raises(ValueError, match='diagnostic PC'):
        model.write_override(IRQ_ENABLE, 2, 0, pc=pc)
    assert model.snapshot()['disable_writes'] == 0


def test_snapshots_are_independent_metadata_and_never_change_controller_state():
    model = SIMPassiveStartup()
    state = model.snapshot()
    state.update(irq_enable=0x7FF, disable_writes=999)
    assert model.snapshot()['irq_enable'] == 0
    assert model.snapshot()['disable_writes'] == 0


def test_external_native_f6eb4_is_an_actual_halfword_irq_disable_without_card_or_status_reads():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R5, UC_ARM_REG_PC
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_map(BASE, 0x1000)
    cpu.reg_write(UC_ARM_REG_R1, 0)
    cpu.reg_write(UC_ARM_REG_R5, BASE)
    model, writes, reads = SIMPassiveStartup(), [], []
    def write(uc, access, address, size, value, user):
        assert model.write_override(address, size, value, pc=cpu.reg_read(UC_ARM_REG_PC))
        writes.append((address, size, value))
    cpu.hook_add(UC_HOOK_MEM_READ, lambda uc, access, address, size, value, user: reads.append((address, size)))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(0x080F6EB5, 0x080F6EB6, count=1)
    assert writes == [(IRQ_ENABLE, 2, 0)]
    assert not reads
    assert model.snapshot()['disable_writes'] == 1
    assert model.snapshot()['last_write_pc'] == 0x080F6EB4
    assert model.snapshot()['irq_enable'] == 0
