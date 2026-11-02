"""Optional native BRR retention is digital configuration, never card status."""
import os

import pytest

from ot208.sim_startup import BASE, BAUD_RATE, IRQ_ENABLE, NATIVE_BAUD_RATE, SIMPassiveStartup
from phoneemu.errors import Trap


def configured():
    model = SIMPassiveStartup(retain_baud_rate=True)
    model.write_override(IRQ_ENABLE, 2, 0, pc=0x080F6EB4)
    return model


def test_default_off_and_read_before_write_do_not_invent_a_baud_reset():
    model = SIMPassiveStartup()
    for operation in (lambda: model.read_override(BAUD_RATE, 2),
                      lambda: model.write_override(BAUD_RATE, 2, NATIVE_BAUD_RATE)):
        with pytest.raises(Trap, match='SIM register'):
            operation()
    model.configure_baud_rate(enabled=True)
    with pytest.raises(Trap, match='before an actual native'):
        model.read_override(BAUD_RATE, 2)
    with pytest.raises(Trap, match='after IRQ disable'):
        model.write_override(BAUD_RATE, 2, NATIVE_BAUD_RATE)
    assert model.snapshot()['baud_rate']['value'] is None


def test_only_actual_native_value_is_retained_with_documented_fields_and_no_clock_reply():
    model = configured()
    for count in (1, 2):
        assert model.write_override(BAUD_RATE, 2, NATIVE_BAUD_RATE, pc=0x0817F6C0)
        assert model.read_override(BAUD_RATE, 2) == NATIVE_BAUD_RATE
        state = model.snapshot()['baud_rate']
        assert state['writes'] == state['reads'] == count and state['value'] == 0x5D1
        assert state['ETU'] == 372 and state['SIMCLK_selector'] == 1
        assert state['field_mask'] == 0x7FF and state['ETU_field_mask'] == 0x7FC and state['SIMCLK_field_mask'] == 3
    assert model.read_override(IRQ_ENABLE, 2) == 0
    assert 'UNKNOWN' in model.snapshot()['physical_card_presence']
    model.configure_baud_rate(enabled=False)
    with pytest.raises(Trap):
        model.read_override(BAUD_RATE, 2)
    model.configure_baud_rate(enabled=True)
    assert model.read_override(BAUD_RATE, 2) == 0x5D1  # Configuration toggling never fabricates/replays a write.
    assert model.snapshot()['baud_rate']['writes'] == 2


@pytest.mark.parametrize('value', [0, 1, 0x5D0, 0x5D3, 0x8000, -1, 0x10000, True, False, None, 1489.0])
def test_other_dividers_reserved_bits_and_invalid_values_fail_without_mutation(value):
    model = configured()
    before = model.snapshot()
    with pytest.raises(Trap, match='BRR configuration'):
        model.write_override(BAUD_RATE, 2, value)
    assert model.snapshot() == before


@pytest.mark.parametrize('width', [1, 4, 0, True, None])
def test_exact_halfword_is_required_before_and_after_native_write(width):
    model = configured()
    with pytest.raises(Trap, match='width/alignment'):
        model.write_override(BAUD_RATE, width, NATIVE_BAUD_RATE)
    model.write_override(BAUD_RATE, 2, NATIVE_BAUD_RATE)
    with pytest.raises(Trap, match='width/alignment'):
        model.read_override(BAUD_RATE, width)


@pytest.mark.parametrize('enabled', [1, 0, None, 'true'])
def test_retention_selection_is_explicit_boolean(enabled):
    with pytest.raises(ValueError, match='boolean'):
        SIMPassiveStartup(retain_baud_rate=enabled)
    model = SIMPassiveStartup()
    with pytest.raises(ValueError, match='boolean'):
        model.configure_baud_rate(enabled=enabled)
    assert not model.snapshot()['baud_rate']['enabled']


def test_held_metadata_upgrade_preserves_prior_disable_without_seeding_baud_value():
    model = SIMPassiveStartup()
    model.write_override(IRQ_ENABLE, 2, 0, pc=0x080F6EB4)
    for key in ('retain_baud_rate', 'baud_rate', 'baud_rate_writes', 'baud_rate_reads', 'last_baud_write_pc'):
        delattr(model, key)
    model.configure_baud_rate(enabled=True)
    assert model.disable_writes == 1 and model.last_write_pc == 0x080F6EB4
    assert model.snapshot()['baud_rate']['value'] is None
    assert model.write_override(BAUD_RATE, 2, NATIVE_BAUD_RATE)


def test_passive_baud_configuration_does_not_admit_activation_timeout_or_fifo_registers():
    model = configured()
    model.write_override(BAUD_RATE, 2, NATIVE_BAUD_RATE)
    for offset in (0, 4, 0x14, 0x20, 0x30, 0x34, 0x40, 0x48, 0x60):
        with pytest.raises(Trap): model.read_override(BASE + offset, 2)
        with pytest.raises(Trap): model.write_override(BASE + offset, 2, 0)
    assert model.snapshot()['baud_rate']['writes'] == 1
    assert model.snapshot()['disable_writes'] == 1


def test_external_native_zero_mode_writes_only_documented_brr_value():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.reg_write(arm.UC_ARM_REG_SP, 0x40005000)
    cpu.reg_write(arm.UC_ARM_REG_R0, 0)
    cpu.reg_write(arm.UC_ARM_REG_LR, 0x080F6EC3)
    model, writes, reads = configured(), [], []
    def write(c, access, address, width, value, user):
        if BASE <= address < BASE + 0x1000:
            assert model.write_override(address, width, value, pc=c.reg_read(arm.UC_ARM_REG_PC))
            writes.append((address, width, value))
    def read(c, access, address, width, value, user):
        if BASE <= address < BASE + 0x1000: reads.append(address)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.emu_start(0x0817F6A5, 0x0817F6C2, count=30)
    assert writes == [(BAUD_RATE, 2, 0x5D1)] and not reads
    assert model.snapshot()['baud_rate']['last_write_pc'] == 0x0817F6C0
