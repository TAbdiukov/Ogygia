"""Native OT-208 calendar ownership and strict RTC register boundaries."""
import pytest

from ot208.rtc import RTC_BASE, RTCRegisters
from phoneemu.errors import Trap


BASE = RTC_BASE


def test_reset_has_no_preinstalled_date_signatures_or_completion_bits():
    rtc = RTCRegisters()
    assert all(rtc.read(BASE + offset, 2) == 0 for offset in rtc.LATCH_OFFSETS)
    assert rtc.read(BASE + 4, 2) == 0
    assert rtc.read(BASE + 0x50, 2) != 0xA357
    assert rtc.read(BASE + 0x54, 2) != 0x67D2


def test_native_cold_calendar_sequence_and_late_signature_writes_read_back():
    rtc = RTCRegisters()
    # Raw calendar bytes originate in the external image, not in this model.
    fields = ((0x14, 0), (0x18, 0), (0x1C, 0), (0x20, 1), (0x28, 1), (0x2C, 9))
    for offset, value in fields:
        rtc.write(BASE + offset, 2, value)
    assert all(rtc.read(BASE + offset, 2) == value for offset, value in fields)
    assert not rtc.read(BASE + 0x2C, 2) & 0x8000
    assert rtc.read(BASE + 4, 2) == 0
    for offset, value in ((0x24, 1), (8, 0), (0x10, 0), (0, 0x4302)):
        rtc.write(BASE + offset, 2, value)
    assert rtc.read(BASE + 0x50, 2) == rtc.read(BASE + 0x54, 2) == 0
    # Native 0x081A7394 creates the cold signatures only at this point.
    for offset, value in ((0x50, 0xA357), (0x54, 0x67D2), (0x4C, 0x1F)):
        rtc.write(BASE + offset, 2, value)
    assert rtc.read(BASE + 0x50, 2) == 0xA357
    assert rtc.read(BASE + 0x54, 2) == 0x67D2
    assert rtc.read(BASE, 2) == 0x4302
    rtc.write(BASE, 2, rtc.read(BASE, 2) | 0x430F)
    assert rtc.read(BASE, 2) & 4
    rtc.write(BASE + 0x58, 2, rtc.read(BASE + 0x58, 2) & 0xFFF1)
    rtc.write(BASE + 0x40, 2, rtc.read(BASE + 0x24, 2))
    assert rtc.read(BASE + 0x40, 2) == 1
    assert all(rtc.read(BASE + offset, 2) == value for offset, value in fields)


def test_raw_calendar_is_frozen_and_no_hidden_date_normalization_occurs():
    rtc = RTCRegisters()
    for offset in (0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C):
        rtc.write(BASE + offset, 2, 0xABCD)
    for _ in range(3):
        assert all(rtc.read(BASE + offset, 2) == 0xABCD
                   for offset in (0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C))
    # Even an unknown busy-looking bit is preserved, rather than auto-cleared.
    assert rtc.read(BASE + 0x2C, 2) & 0x8000


def test_power_cause_override_and_snapshot_are_independent_copies():
    overrides = {BASE + 0x5C: 0x80}
    rtc = RTCRegisters(reset_values=overrides)
    overrides[BASE + 0x5C] = 0
    assert rtc.read(BASE + 0x5C, 2) == 0x80
    rtc.write(BASE + 0x5C, 2, 0)
    assert rtc.read(BASE + 0x5C, 2) == 0
    snapshot = rtc.snapshot()
    snapshot['registers'][BASE + 0x14] = 59
    assert rtc.read(BASE + 0x14, 2) == 0
    assert snapshot['calendar_progression'] == 'frozen'


def test_read_ack_is_idle_and_read_only_without_changing_other_fields():
    rtc = RTCRegisters(reset_values={BASE + 8: 0x80})
    assert rtc.read(BASE + 4, 2) == rtc.read(BASE + 4, 2) == 0
    assert rtc.read(BASE + 8, 2) == 0x80
    with pytest.raises(Trap):
        rtc.write(BASE + 4, 2, 0)
    assert rtc.read(BASE + 8, 2) == 0x80


def test_alarm_fields_retain_native_settings_without_replacing_calendar_or_firing_irq():
    rtc = RTCRegisters()
    rtc.write(BASE + 0x14, 2, 17)
    for offset, value in ((0x30, 59), (0x34, 12), (0x38, 23), (0x3C, 31),
                          (0x40, 4), (0x44, 11), (0x48, 24)):
        assert rtc.read(BASE + offset, 2) == 0
        rtc.write(BASE + offset, 2, value)
        assert rtc.read(BASE + offset, 2) == value
        for width in (1, 4):
            with pytest.raises(Trap):
                rtc.read(BASE + offset, width)
            with pytest.raises(Trap):
                rtc.write(BASE + offset, width, value)
    assert rtc.read(BASE + 0x14, 2) == 17
    assert rtc.read(BASE + 4, 2) == 0


@pytest.mark.parametrize('offset', [2, 6, 0x0C, 0x32, 0x3A, 0x46, 0x60, 0x100])
def test_unestablished_registers_remain_diagnostic(offset):
    rtc = RTCRegisters()
    with pytest.raises(Trap):
        rtc.read(BASE + offset, 2)
    with pytest.raises(Trap):
        rtc.write(BASE + offset, 2, 0)


@pytest.mark.parametrize('width', [1, 4, 8, True])
def test_wrong_width_traps_and_does_not_mutate_calendar(width):
    rtc = RTCRegisters()
    with pytest.raises(Trap):
        rtc.read(BASE + 0x14, width)
    with pytest.raises(Trap):
        rtc.write(BASE + 0x14, width, 59)
    assert rtc.read(BASE + 0x14, 2) == 0


@pytest.mark.parametrize('value', [-1, 0x10000, True, None])
def test_invalid_values_trap_without_mutation(value):
    rtc = RTCRegisters()
    with pytest.raises(Trap):
        rtc.write(BASE + 0x14, 2, value)
    assert rtc.read(BASE + 0x14, 2) == 0


@pytest.mark.parametrize('overrides', [
    [], {0x14: 0}, {BASE + 4: 1}, {BASE + 0x60: 0},
    {BASE + 0x5C: -1}, {BASE + 0x5C: 0x10000}, {BASE + 0x5C: True},
])
def test_reset_override_validation(overrides):
    with pytest.raises(ValueError):
        RTCRegisters(reset_values=overrides)


def test_custom_base_and_constructor_validation():
    rtc = RTCRegisters(base=0x91000000)
    rtc.write(0x91000014, 2, 30)
    assert rtc.read(0x91000014, 2) == 30
    for base in (BASE + 1, -1, 0x100000000, True):
        with pytest.raises(ValueError):
            RTCRegisters(base=base)
