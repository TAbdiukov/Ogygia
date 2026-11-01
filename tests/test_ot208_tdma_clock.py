"""Native TDMA halfword sampling advances with instructions, never reads."""
import pytest

from ot208.tdma_clock import BASE, DEFAULT_WRAP, PASSIVE_CONFIG_MASKS, TDMAClock
from phoneemu.errors import Trap


class Clock:
    def __init__(self, now=0):
        self.now = now

    def __call__(self):
        return self.now


def test_counter_uses_zero_phase_at_construction_and_preserves_fractional_instructions():
    clock = Clock(123)
    tdma = TDMAClock(clock, instructions_per_qbit=4)
    assert tdma.read(BASE, 2) == 0
    clock.now = 126
    assert tdma.read(BASE, 2) == 0 and tdma.phase == 3
    clock.now = 127
    assert tdma.read(BASE, 2) == 1 and tdma.phase == 0
    clock.now = 133
    assert tdma.read(BASE, 2) == 2 and tdma.phase == 2
    assert tdma.epoch_instruction == 123


def test_wrap_includes4999_and_large_instruction_jumps_preserve_modulo():
    clock = Clock()
    tdma = TDMAClock(clock)
    clock.now = DEFAULT_WRAP * 32
    assert tdma.read(BASE, 2) == 4999
    clock.now += 32
    assert tdma.read(BASE, 2) == 0
    clock.now += 32 * (5000 * 3 + 17) + 7
    assert tdma.read(BASE, 2) == 17 and tdma.phase == 7


def test_same_instruction_read_and_snapshot_never_advance_time():
    clock = Clock(90)
    tdma = TDMAClock(clock)
    clock.now += 63
    for _ in range(20):
        assert tdma.read(BASE, 2) == 1
        assert tdma.snapshot()['counter'] == 1
    assert tdma.phase == 31
    clock.now += 1
    assert tdma.read(BASE, 2) == 2 and tdma.phase == 0


@pytest.mark.parametrize('offset', [4, 8])
def test_reassert_existing_wrap_is_a_configuration_noop_not_phase_reset(offset):
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=4)
    clock.now = 10
    assert tdma.read(BASE + offset, 2) == 4999
    assert tdma.counter == 2 and tdma.phase == 2
    tdma.write(BASE + offset, 2, 4999)
    assert tdma.counter == 2 and tdma.phase == 2
    clock.now += 2
    assert tdma.read(BASE, 2) == 3


def test_native_critical_section_samples_both_before_and_after_a_counter_wrap():
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=2)
    clock.now = 4998 * 2
    saved_counter = tdma.read(BASE, 2)
    clock.now += 8
    current_counter = tdma.read(BASE, 2)
    assert (saved_counter, current_counter) == (4998, 2)
    assert tdma.read(BASE + 4, 2) == 4999
    assert (current_counter - saved_counter) % (tdma.wrap + 1) == 4


@pytest.mark.parametrize('offset', [0, 4, 8, 0xC, 0x10, 0x14, 0x18])
@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0])
def test_known_register_preserves_halfword_access_width(offset, width):
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='width'):
        tdma.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        tdma.write(BASE + offset, width, 4999)


@pytest.mark.parametrize('value', [0, 4998, 5000, 0xFFFF, -1, True, None])
@pytest.mark.parametrize('offset', [4, 8])
def test_changed_wrap_or_invalid_values_remain_diagnostic(offset, value):
    clock = Clock()
    tdma = TDMAClock(clock)
    clock.now = 32
    tdma.read(BASE, 2)
    before = tdma.counter, tdma.phase, tdma.wrap, tdma.last_instruction
    with pytest.raises(Trap, match='wrap change'):
        tdma.write(BASE + offset, 2, value)
    assert (tdma.counter, tdma.phase, tdma.wrap, tdma.last_instruction) == before


def test_counter_is_read_only_and_events_pause_and_rtccount_are_unowned():
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='read-only'):
        tdma.write(BASE, 2, 0)
    for offset in (2, 0x150, 0x218, 0x230):
        with pytest.raises(Trap, match='Unknown essential'):
            tdma.read(BASE + offset, 2)
        with pytest.raises(Trap, match='Unknown essential'):
            tdma.write(BASE + offset, 2, 0)


@pytest.mark.parametrize('now', [-1, 1.5, True, None])
def test_invalid_instruction_clock_values_are_diagnostic(now):
    clock = Clock()
    tdma = TDMAClock(clock)
    clock.now = now
    with pytest.raises(Trap, match='nonnegative integer'):
        tdma.read(BASE, 2)


def test_instruction_clock_cannot_move_backwards_and_rejection_keeps_state():
    clock = Clock(100)
    tdma = TDMAClock(clock)
    clock.now = 164
    assert tdma.read(BASE, 2) == 2
    clock.now = 163
    with pytest.raises(Trap, match='backwards'):
        tdma.read(BASE, 2)
    assert tdma.counter == 2 and tdma.phase == 0 and tdma.last_instruction == 164


@pytest.mark.parametrize('divisor', [0, -1, True, 1.5])
def test_instruction_ratio_must_be_an_explicit_positive_integer(divisor):
    with pytest.raises(ValueError, match='positive integer'):
        TDMAClock(Clock(), instructions_per_qbit=divisor)


def test_snapshot_labels_virtual_timing_and_separate_rtc_domain():
    snapshot = TDMAClock(Clock()).snapshot()
    assert snapshot['instructions_per_qbit'] == 32
    assert snapshot['counter'] == 0 and snapshot['wrap'] == snapshot['wrap_immediate'] == 4999
    assert 'EMULATOR POLICY' in snapshot['policy']
    assert snapshot['physical_clock_calibration'] == 'UNKNOWN'
    assert 'separate' in snapshot['rtccount_relationship']
    assert snapshot['events_and_interrupts'] == 'unsupported'


@pytest.mark.parametrize('offset', [0x10, 0x14, 0x18])
def test_native_out_of_frame_event_position_can_be_read_only_after_programming(offset):
    clock = Clock()
    tdma = TDMAClock(clock)
    with pytest.raises(Trap, match='no prior native'):
        tdma.read(BASE + offset, 2)
    clock.now = 32 * 17 + 9
    tdma.write(BASE + offset, 2, 10000)
    assert tdma.read(BASE + offset, 2) == 10000
    assert tdma.counter == 17 and tdma.phase == 9
    assert tdma.snapshot()['programmed_inactive_events'] == {BASE + offset: 10000}
    # Reasserting an inactive position neither resets time nor produces an
    # interrupt event when subsequent counter cycles pass through their wrap.
    tdma.write(BASE + offset, 2, 10000)
    clock.now += 32 * 15000
    assert tdma.read(BASE, 2) == 17 and tdma.phase == 9
    assert tdma.read(BASE + offset, 2) == 10000
    assert tdma.snapshot()['events_and_interrupts'] == 'unsupported'


@pytest.mark.parametrize('offset', [0x10, 0x14, 0x18])
@pytest.mark.parametrize('position', [0, 2, 2756, 3381, 4999, 5000, 10001, 0x4000, -1, True, None])
def test_active_or_unobserved_event_positions_stay_diagnostic(offset, position):
    tdma = TDMAClock(Clock())
    tdma.write(BASE + offset, 2, 10000)
    with pytest.raises(Trap, match='interrupt event'):
        tdma.write(BASE + offset, 2, position)
    assert tdma.read(BASE + offset, 2) == 10000


def test_native_disable_sequence_keeps_validation_position_passive_and_counter_advancing():
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=2)
    for offset in (0x14, 0x18, 0x10):
        tdma.write(BASE + offset, 2, 10000)
    native_wait_target = tdma.read(BASE + 0xC, 2) + 2
    assert native_wait_target == 2
    tdma.write(BASE + 4, 2, 4999)
    tdma.write(BASE + 0xC, 2, 4939)
    assert tdma.read(BASE + 0xC, 2) == 4939
    assert tdma.read(BASE, 2) == 0
    clock.now += 4
    assert tdma.read(BASE, 2) == native_wait_target
    snapshot = tdma.snapshot()
    assert snapshot['event_validation_position'] == 4939
    assert snapshot['programmed_inactive_events'] == {
        BASE + offset: 10000 for offset in (0x10, 0x14, 0x18)}
    assert snapshot['events_and_interrupts'] == 'unsupported'


@pytest.mark.parametrize('position', [0, 2, 4938, 4999, 0x4000, True, None])
def test_unobserved_validation_positions_are_rejected_without_state_change(position):
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='validation position'):
        tdma.write(BASE + 0xC, 2, position)
    assert tdma.read(BASE + 0xC, 2) == 0


def test_native_startup_window_configuration_retains_values_and_counter_phase():
    clock = Clock(123)
    tdma = TDMAClock(clock, instructions_per_qbit=4)
    clock.now += 10
    configuration = {0x188: 0x2F00, 0x18C: 0x971E, 0x190: 0x35, 0x180: 0}
    for offset, value in configuration.items():
        tdma.write(BASE + offset, 2, value)
        assert tdma.read(BASE + offset, 2) == value
    assert tdma.counter == 2 and tdma.phase == 2
    assert tdma.snapshot()['passive_configuration'] == {
        BASE + offset: value for offset, value in configuration.items()}
    clock.now += 2 + 4 * 15000
    assert tdma.read(BASE, 2) == 3
    for offset, value in configuration.items():
        assert tdma.read(BASE + offset, 2) == value
    assert tdma.snapshot()['events_and_interrupts'] == 'unsupported'
    with pytest.raises(Trap, match='Unknown essential'):
        tdma.write(BASE + 0x154, 2, 0xFFFF)


@pytest.mark.parametrize('offset', PASSIVE_CONFIG_MASKS)
def test_passive_configuration_has_no_invented_reset_and_readback_is_independent(offset):
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='no prior native'):
        tdma.read(BASE + offset, 2)
    tdma.write(BASE + offset, 2, PASSIVE_CONFIG_MASKS[offset])
    assert tdma.read(BASE + offset, 2) == PASSIVE_CONFIG_MASKS[offset]
    tdma.write(BASE + offset, 2, 0)
    assert tdma.read(BASE + offset, 2) == 0
    for other in PASSIVE_CONFIG_MASKS.keys() - {offset}:
        with pytest.raises(Trap, match='no prior native'):
            tdma.read(BASE + other, 2)


@pytest.mark.parametrize('offset', PASSIVE_CONFIG_MASKS)
@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0])
def test_passive_configuration_preserves_exact_halfword_access(offset, width):
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='width'):
        tdma.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        tdma.write(BASE + offset, width, 0)
    assert tdma.passive_configuration == {}


@pytest.mark.parametrize(('offset', 'value'), [
    (0x180, 0x10), (0x188, 0x40), (0x188, 0x80), (0x18C, 0x10000), (0x190, 0x100),
    *((offset, value) for offset in PASSIVE_CONFIG_MASKS for value in (-1, True, None, 0.0)),
])
def test_passive_reserved_or_invalid_fields_stop_without_changing_state_or_time(offset, value):
    clock = Clock()
    tdma = TDMAClock(clock)
    tdma.write(BASE + offset, 2, 0)
    before = tdma.snapshot()
    clock.now += 123
    with pytest.raises(Trap, match='passive configuration'):
        tdma.write(BASE + offset, 2, value)
    assert tdma.passive_configuration == {offset: 0}
    assert tdma.counter == before['counter'] and tdma.last_instruction == before['last_instruction']


@pytest.mark.parametrize('base', [0xFFFFFF00, 0xFFFFFE70, -4, True])
def test_base_leaves_room_for_entire_supported_register_extent(base):
    with pytest.raises(ValueError):
        TDMAClock(Clock(), base=base)
