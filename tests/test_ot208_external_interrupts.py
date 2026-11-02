import pytest
from phoneemu.errors import Trap
from ot208.external_interrupts import CONFIG_ADDRESSES, CONFIG_MASK, ExternalInterrupts


def test_external_pin_configuration_and_explicit_absent_connector():
    device = ExternalInterrupts()
    assert device.read(0x80020100, 4) == 0
    device.write(0x80020104, 4, 0x80)
    device.write(0x80020190, 2, 0)
    device.write(0x80020110, 4, 0x80)
    device.pending = 0xFF
    device.write(0x8002010C, 4, 0x80)
    assert device.pending == 0xFF  # MASK_SET cannot acknowledge a request.
    device.write(0x80020110, 4, 0x80)
    assert device.pending == 0x7F
    assert device.read(0x80020104, 4) == 0x80
    assert device.last_mask_command == 0x80
    assert ExternalInterrupts(levels=0x80).read(0x80020100, 4) == 0x80


@pytest.mark.parametrize('address,width', [(0x80020100, 2), (0x80020108, 4),
    (0x80020104, 1), (0x80020192, 2), (0x80020190, 4)])
def test_unknown_external_reads_trap(address, width):
    with pytest.raises(Trap):
        ExternalInterrupts().read(address, width)


@pytest.mark.parametrize('address,width', [(0x800201A0, 2), (0x80020190, 4),
    (0x80020110, 2), (0x80020114, 4)])
def test_unknown_external_writes_trap(address, width):
    with pytest.raises(Trap):
        ExternalInterrupts().write(address, width, 0)


@pytest.mark.parametrize('address', sorted(CONFIG_ADDRESSES))
def test_documented_debounce_reset_and_all_defined_fields_read_back(address):
    device = ExternalInterrupts(levels=0x80)
    assert device.read(address, 2) == 0
    for value in (0x8000, 0x0800, 0x07FF, CONFIG_MASK, 0):
        device.write(address, 2, value)
        assert device.read(address, 2) == value
    # Control programming alone must not manufacture a signal or event.
    assert device.read(0x80020100, 4) == 0x80
    assert device.pending == 0


def test_native_channel7_registration_sequence_retains_config_then_acknowledges_and_unmasks():
    device = ExternalInterrupts()
    assert device.read(0x80020104, 4) == 0xFF
    # Native080DD242/254 clears polarity, then25E/268/26E enables debounce.
    value = device.read(0x80020190, 2)
    device.write(0x80020190, 2, value & ~0x0800)
    value = device.read(0x80020190, 2)
    assert not value & 0x8000
    device.write(0x80020190, 2, value | 0x87FF)
    assert device.read(0x80020190, 2) == 0x87FF
    # Native080DD2B0/B2 are word ACK/MASK_CLR commands, not mask/ack aliases.
    device.write(0x80020110, 4, 0x80)
    device.write(0x80020108, 4, 0x80)
    assert device.read(0x80020104, 4) == 0x7F
    assert device.pending == 0 and device.read(0x80020100, 4) == 0


def test_mask_set_clear_and_ack_have_independent_effects_and_zero_is_a_noop():
    device = ExternalInterrupts()
    device.pending = 0xA5  # Independent synthetic retained requests, not pins.
    device.write(0x80020104, 4, 0x5A)
    device.write(0x80020108, 4, 0x18)
    assert device.read(0x80020104, 4) == 0x42
    device.write(0x8002010C, 4, 0x81)
    assert device.read(0x80020104, 4) == 0xC3 and device.pending == 0xA5
    device.write(0x80020110, 4, 0x24)
    assert device.pending == 0x81 and device.read(0x80020104, 4) == 0xC3
    for address in (0x80020108, 0x8002010C, 0x80020110):
        device.write(address, 4, 0)
    assert device.pending == 0x81 and device.read(0x80020104, 4) == 0xC3


@pytest.mark.parametrize('value', [0x1000, 0x2000, 0x4000, 0xFFFF])
def test_reserved_debounce_bits_remain_diagnostic_without_changing_control(value):
    device = ExternalInterrupts()
    device.write(0x80020190, 2, 0x87FF)
    with pytest.raises(Trap, match='reserved EINTn_CON'):
        device.write(0x80020190, 2, value)
    assert device.read(0x80020190, 2) == 0x87FF


@pytest.mark.parametrize('address', [0x80020104, 0x80020108, 0x8002010C, 0x80020110])
def test_reserved_source_bits_remain_diagnostic_without_mutation(address):
    device = ExternalInterrupts()
    device.pending = 0xFF
    with pytest.raises(Trap, match='reserved source bits'):
        device.write(address, 4, 0x100)
    assert device.read(0x80020104, 4) == 0xFF and device.pending == 0xFF


@pytest.mark.parametrize('value', [-1, 0x10000, True, None, 1.5])
def test_debounce_write_requires_an_unsigned_halfword(value):
    with pytest.raises(Trap):
        ExternalInterrupts().write(0x80020190, 2, value)


def test_held_upgrade_does_not_guess_or_replay_lost_mask_history():
    device = ExternalInterrupts(levels=0x80)
    device.mode = 0xA5
    device.config[0x80020190] = 0x87FF
    device.pending = 0x40
    device.last_mask_command = 0x80
    del device.mask_known_mask
    device.initialize_documented_control()
    device.initialize_documented_control()
    assert device.mask_known_mask == 0
    assert device.mode == 0xA5 and device.pending == 0x40
    assert device.read(0x80020190, 2) == 0x87FF
    assert device.read(0x80020100, 4) == 0x80
    with pytest.raises(Trap, match='history UNKNOWN'):
        device.read(0x80020104, 4)
    device.write(0x80020108, 4, 0x80)
    assert device.mask_known_mask == 0x80
    with pytest.raises(Trap, match='history UNKNOWN'):
        device.read(0x80020104, 4)
    device.write(0x8002010C, 4, 0x7F)
    assert device.read(0x80020104, 4) == 0x7F
    assert device.pending == 0x40 and device.last_mask_command == 0x80
    snapshot = device.snapshot()
    assert snapshot['mask'] == 0x7F and snapshot['mask_known_mask'] == 0xFF
    assert snapshot['last_ack_command'] == 0x80


def test_native_full_mask_write_establishes_a_held_mask_without_inventing_requests():
    device = ExternalInterrupts()
    del device.mask_known_mask
    device.write(0x80020104, 4, 0x80)
    assert device.read(0x80020104, 4) == 0x80
    assert device.pending == 0


def test_snapshot_reports_control_scope_and_copies_configuration():
    device = ExternalInterrupts()
    snapshot = device.snapshot()
    assert snapshot['mask'] == 0xFF
    assert 'no timed debounce' in snapshot['debounce']
    assert snapshot['physical_connector_and_irq_pulse_semantics'] == 'UNKNOWN'
    snapshot['config'][0x80020190] = 0xFFFF
    assert device.read(0x80020190, 2) == 0
