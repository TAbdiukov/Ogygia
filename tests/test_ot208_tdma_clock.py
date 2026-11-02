"""Native TDMA halfword sampling advances with instructions, never reads."""
import os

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
    with pytest.raises(Trap, match='Unsupported TDMA EVTENA1'):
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


def test_native_receive_interrupt_configuration_has_no_reset_or_generated_window():
    clock = Clock(123)
    tdma = TDMAClock(clock, instructions_per_qbit=4)
    assert tdma.snapshot()['receive_interrupt_configuration'] is None
    with pytest.raises(Trap, match='no prior native'):
        tdma.read(BASE + 0x184, 2)
    clock.now += 10
    tdma.write(BASE + 0x184, 2, 0x26F)
    assert tdma.read(BASE + 0x184, 2) == 623
    assert tdma.counter == 2 and tdma.phase == 2
    snapshot = tdma.snapshot()
    assert snapshot['receive_interrupt_configuration']['interval_qbits'] == 623
    assert snapshot['receive_interrupt_configuration']['repetitive_window_mask'] == 0
    assert 'no receive window' in snapshot['receive_interrupt_configuration']['scope']
    clock.now += 4 * 10000
    assert tdma.read(BASE + 0x184, 2) == 623
    assert tdma.snapshot()['events_and_interrupts'] == 'unsupported'


@pytest.mark.parametrize('value', [1 << bit for bit in range(10, 16)] + [0xFFFF])
def test_repetitive_receive_modes_remain_diagnostic_without_state_or_time_mutation(value):
    clock = Clock()
    tdma = TDMAClock(clock)
    tdma.write(BASE + 0x184, 2, 623)
    clock.now = 123
    with pytest.raises(Trap, match='repetitive receive IRQ modes'):
        tdma.write(BASE + 0x184, 2, value)
    assert tdma.passive_configuration == {0x184: 623}
    assert tdma.last_instruction == tdma.counter == tdma.phase == 0


def test_external_native_receive_and_afc_positions_return_without_hardware_response():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000),
                          (0xB0000, 0x10000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    tdma, writes = TDMAClock(Clock()), []

    def write(cpu, kind, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        tdma.write(address, width, value)

    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.reg_write(UC_ARM_REG_SP, 0x40009000)
    cpu.reg_write(UC_ARM_REG_LR, 0x08000001)
    cpu.emu_start(0x080EDB69, 0x08000000, count=1000)
    assert writes == [(0x080EDB6E, BASE + 0x184, 2, 623), (0x080EDB74, BASE + 0x20, 2, 0),
                      (0x080EDB7A, BASE + 0x24, 2, 2756)]
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x08000000
    assert tdma.read(BASE + 0x184, 2) == 623
    assert tdma.read(BASE + 0x20, 2) == 0 and tdma.read(BASE + 0x24, 2) == 2756
    assert tdma.snapshot()['events_and_interrupts'] == 'unsupported'


def test_afc_event_positions_are_only_programmed_buffers_and_cannot_enable_an_event():
    clock = Clock()
    tdma = TDMAClock(clock)
    for offset in (0x20, 0x24):
        with pytest.raises(Trap, match='no prior native'):
            tdma.read(BASE + offset, 2)
    tdma.write(BASE + 0x20, 2, 0)
    tdma.write(BASE + 0x24, 2, 2756)
    clock.now = 32 * (5000 * 3 + 2756)
    snapshot = tdma.snapshot()
    assert snapshot['counter'] == 2756
    assert snapshot['programmed_afc_event_positions'] == {BASE + 0x20: 0, BASE + 0x24: 2756}
    assert 'no validation, event or analog action' in snapshot['afc_event_position_scope']
    for value in (0, 0x1000, 0x2000, 0xF000):
        with pytest.raises(Trap, match='Unknown essential'):
            tdma.write(BASE + 0x150, 2, value)
    assert tdma.snapshot()['events_and_interrupts'] == 'unsupported'


@pytest.mark.parametrize('offset', [0x20, 0x24])
@pytest.mark.parametrize('value', [0x4000, 0xFFFF, -1, True, None])
def test_afc_event_position_rejects_undefined_fields_without_mutating_or_advancing(offset, value):
    clock = Clock()
    tdma = TDMAClock(clock)
    clock.now = 123
    with pytest.raises(Trap, match='passive configuration'):
        tdma.write(BASE + offset, 2, value)
    assert tdma.passive_configuration == {}
    assert tdma.last_instruction == tdma.counter == tdma.phase == 0


def timed_native_configuration(*, divisor=4, on_irq=None, on_event=None):
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=divisor, timed_events=True,
                     on_irq=on_irq, on_event=on_event)
    for offset in (0x14, 0x18, 0x10):
        tdma.write(BASE + offset, 2, 10000)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x20, 2, 0)
    tdma.write(BASE + 0x24, 2, 2756)
    clock.now = 4941 * divisor
    tdma.advance()
    for offset, position in ((0x14, 3381), (0x18, 2756), (0x10, 2)):
        tdma.write(BASE + offset, 2, position)
    tdma.write(BASE + 0x150, 2, 0x3006)
    return clock, tdma


def test_timed_copy_completes_only_after_entire_evtval_plus_one_qbit():
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=4, timed_events=True)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x14, 2, 3381)
    for instruction in (4939 * 4, 4940 * 4, 4940 * 4 + 3):
        clock.now = instruction
        tdma.advance()
        assert tdma.active_event_positions == {}
    clock.now += 1
    tdma.advance()
    assert tdma.counter == 4941
    assert tdma.active_event_positions == {0x14: 3381}
    assert tdma.validation_count == 1


def test_native_active_positions_written_after_validation_wait_for_next_copy():
    events, pulses = [], []
    clock, tdma = timed_native_configuration(on_event=events.append,
                                            on_irq=lambda *edge: pulses.append(edge))
    assert tdma.active_event_positions == {0x10: 10000, 0x14: 10000, 0x18: 10000}
    assert tdma.read(BASE + 0x14, 2) == 3381
    clock.now = (5000 + 4940) * 4 + 3
    tdma.advance()
    assert pulses == []
    assert tdma.active_event_positions[0x14] == 10000
    clock.now += 1
    tdma.advance()
    assert tdma.active_event_positions == {0x10: 2, 0x14: 3381, 0x18: 2756}
    clock.now = (10000 + 2756) * 4
    tdma.advance()
    assert pulses == [(2, True)]
    assert tdma.irq_levels == {1: False, 2: True}
    assert tdma.event_counts == dict(ctirq1=0, ctirq2=1, afc0=2, afc1=2)
    # DTIRQ is programmed but its enablebit0 stays clear; no DSP reply occurs.
    assert not any(record.get('logical_source') == 0 for record in events)
    clock.now += 3
    tdma.advance()
    assert pulses == [(2, True)]
    clock.now += 1
    tdma.advance()
    assert pulses == [(2, True), (2, False)]
    clock.now = (10000 + 3381) * 4
    tdma.advance()
    assert pulses[-1] == (1, True)


def test_deadline_includes_copy_and_both_pulse_edges_with_fractional_instructions():
    clock, tdma = timed_native_configuration(divisor=4)
    clock.now += 3
    assert tdma.instructions_until_event() == 59 * 4 - 3  # Existing AFC0 at next wrap.
    clock.now = 5000 * 4
    assert tdma.instructions_until_event() == 2756 * 4
    clock.now = (5000 + 2756) * 4
    assert tdma.instructions_until_event() == (4941 - 2756) * 4
    clock.now = (5000 + 4941) * 4
    assert tdma.instructions_until_event() == 59 * 4
    clock.now = (10000 + 2756) * 4
    assert tdma.instructions_until_event() == 4
    clock.now += 3
    assert tdma.instructions_until_event() == 1
    clock.now += 1
    assert tdma.instructions_until_event() == (3381 - 2757) * 4


def test_bulk_advance_matches_deadline_steps_and_never_drops_masked_edges():
    from ot208.interrupts import InterruptController
    def run(bulk):
        controller = InterruptController()
        records = []
        clock, tdma = timed_native_configuration(
            on_irq=lambda logical, asserted: controller.set_level(logical - 1, asserted),
            on_event=records.append)
        target = 4 * (20000 + 3382) + 3
        if bulk:
            clock.now = target
            tdma.advance()
        else:
            while clock.now < target:
                clock.now += min(tdma.instructions_until_event(), target - clock.now)
                tdma.advance()
        return tdma, controller, records
    bulk, irq, bulk_records = run(True)
    steps, step_irq, step_records = run(False)
    assert bulk.snapshot() == steps.snapshot()
    assert bulk_records == step_records
    assert irq.pending == step_irq.pending == 3
    assert irq.asserted == 0  # Pulses ended, captured edges remain while masked.
    irq.write(0x80020020, 4, 3)
    assert irq.read(0x80020040, 4) == 0
    irq.write(0x80020044, 4, 0)
    assert irq.read(0x80020040, 4) == 1
    irq.write(0x80020044, 4, 1)
    assert irq.read(0x80020040, 4) == 0x100


def test_event_position_reprogramming_and_disable_never_reset_counter_or_fake_ack():
    pulses = []
    clock, tdma = timed_native_configuration(on_irq=lambda *edge: pulses.append(edge))
    clock.now = (10000 + 2756) * 4
    tdma.advance()
    assert pulses == [(2, True)]
    tdma.write(BASE + 0x18, 2, 10000)
    tdma.write(BASE + 0x150, 2, 0)
    assert tdma.counter == 2756 and tdma.irq_levels[2]
    clock.now += 4
    tdma.advance()
    assert pulses[-1] == (2, False)
    assert tdma.instructions_until_event() is None
    # Readback is the write bank; activepositions retain the earlier program
    # until real validation and cannot be used as fabricated IRQ acknowledgments.
    assert tdma.read(BASE + 0x18, 2) == 10000
    assert tdma.active_event_positions[0x18] == 2756
    clock.now = (10000 + 4941) * 4
    tdma.advance()
    assert tdma.active_event_positions[0x18] == 10000
    clock.now += 50000 * 4
    tdma.advance()
    assert pulses == [(2, True), (2, False)]


@pytest.mark.parametrize('value', [8, 0x40, 0x4000, 0xFFFF, -1, True, None])
def test_timed_unknown_event_enable_is_diagnostic_before_mutation_or_time_advance(value):
    clock, tdma = timed_native_configuration()
    before = tdma.last_instruction, tdma.counter, tdma.event_enable
    clock.now += 17
    with pytest.raises(Trap, match='Unsupported TDMA event enable'):
        tdma.write(BASE + 0x150, 2, value)
    assert (tdma.last_instruction, tdma.counter, tdma.event_enable) == before


@pytest.mark.parametrize(('enable', 'position'), [(2, 0x14), (4, 0x18), (0x1000, 0x20), (0x2000, 0x24)])
def test_enable_requires_native_programmed_position_without_inventing_reset(enable, position):
    tdma = TDMAClock(Clock(), timed_events=True)
    with pytest.raises(Trap, match='prior native programmed position'):
        tdma.write(BASE + 0x150, 2, enable)
    assert tdma.event_enable == 0
    with pytest.raises(Trap, match='no prior native'):
        tdma.read(BASE + position, 2)


@pytest.mark.parametrize('offset', [0x10, 0x14, 0x18, 0x20, 0x24])
def test_event_copy_collision_is_diagnostic_and_does_not_mutate_program(offset):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    tdma.write(BASE + 0xC, 2, 4939)
    clock.now = 123
    with pytest.raises(Trap, match='interrupt event|validation-copy collision'):
        tdma.write(BASE + offset, 2, 4940)
    assert tdma.last_instruction == 0
    assert tdma.inactive_events == {} and tdma.passive_configuration == {}


def test_later_evtval_cannot_place_existing_event_at_the_undefined_copy_collision():
    tdma = TDMAClock(Clock(), timed_events=True)
    tdma.write(BASE + 0x14, 2, 4940)
    with pytest.raises(Trap, match='collides with copy'):
        tdma.write(BASE + 0xC, 2, 4939)
    assert tdma.event_validation_position == 0


@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0])
def test_timed_enable_register_has_exact_halfword_width(width):
    tdma = TDMAClock(Clock(), timed_events=True)
    with pytest.raises(Trap, match='width'):
        tdma.read(BASE + 0x150, width)
    with pytest.raises(Trap, match='width'):
        tdma.write(BASE + 0x150, width, 0)
    assert tdma.read(BASE + 0x150, 2) == 0


def test_timed_upgrade_retains_counter_epoch_and_phase_without_retroactive_events():
    clock = Clock(91)
    tdma = TDMAClock(clock, instructions_per_qbit=4)
    tdma.write(BASE + 0x14, 2, 10000)
    tdma.write(BASE + 0xC, 2, 4939)
    clock.now += 40010
    tdma.advance()
    before = tdma.counter, tdma.phase, tdma.epoch_instruction, tdma.last_instruction
    events = []
    tdma.enable_timed_events(on_event=events.append)
    assert (tdma.counter, tdma.phase, tdma.epoch_instruction, tdma.last_instruction) == before
    assert tdma.active_event_positions == {} and events == []
    assert tdma.total_qbits == 10002
    with pytest.raises(ValueError, match='already enabled'):
        tdma.enable_timed_events()


@pytest.mark.parametrize('kwargs', [dict(timed_events=1), dict(on_irq=lambda *args: None),
                                  dict(timed_events=True, on_event=1)])
def test_timed_engine_options_are_explicit_and_callbacks_validated(kwargs):
    with pytest.raises(ValueError):
        TDMAClock(Clock(), **kwargs)


def test_external_native_timed_setup_executes_exact_positions_enable_and_normal_return():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    for offset in (0x10, 0x14, 0x18):
        tdma.write(BASE + offset, 2, 10000)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x20, 2, 0)
    tdma.write(BASE + 0x24, 2, 2756)
    writes = []
    def instruction(cpu, address, size, user):
        clock.now += 1
    def read(cpu, kind, address, width, value, user):
        cpu.mem_write(address, tdma.read(address, width).to_bytes(width, 'little'))
    def write(cpu, kind, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        tdma.write(address, width, value)
    cpu.hook_add(UC_HOOK_CODE, instruction)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.reg_write(UC_ARM_REG_SP, 0x40009000)
    cpu.reg_write(UC_ARM_REG_LR, 0x08000001)
    cpu.reg_write(UC_ARM_REG_R0, 1)
    cpu.emu_start(0x080EDC61, 0x08000000, count=1000000)
    assert writes == [(0x080EDC7E, BASE + 0x14, 2, 3381), (0x080EDC82, BASE + 0x18, 2, 2756),
                      (0x080EDC86, BASE + 0x10, 2, 2), (0x080EDC8C, BASE + 0x150, 2, 0x3006)]
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x08000000
    assert tdma.active_event_positions == {0x10: 10000, 0x14: 10000, 0x18: 10000}
    assert tdma.irq_levels == {1: False, 2: False}
    assert tdma.event_enable == 0x3006


def test_timed_upgrade_discards_elapsed_passive_history_before_enabling_callbacks():
    clock = Clock(91)
    tdma = TDMAClock(clock, instructions_per_qbit=4)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x14, 2, 10000)
    # No passive advance/read occurs before upgrading this held object.
    clock.now += (10000 + 4941) * 4 + 2
    events = []
    tdma.enable_timed_events(on_event=events.append)
    assert tdma.counter == 4941 and tdma.phase == 2
    assert tdma.last_instruction == clock.now
    assert tdma.validation_count == 0 and tdma.active_event_positions == {}
    assert events == []
    tdma.advance()
    assert tdma.validation_count == 0 and tdma.active_event_positions == {}
    clock.now += 5000 * 4
    tdma.advance()
    assert tdma.validation_count == 1 and tdma.active_event_positions == {0x14: 10000}
    assert len(events) == 1 and events[0]['kind'] == 'event_validation_copy'


def test_timed_snapshot_distinguishes_programmed_active_positions_from_inactive_ones():
    _, tdma = timed_native_configuration()
    snapshot = tdma.snapshot()
    assert snapshot['programmed_inactive_events'] == {}
    assert snapshot['timed_events']['programmed_interrupt_positions'] == {
        BASE + 0x10: 2, BASE + 0x14: 3381, BASE + 0x18: 2756}
    assert 'timed active-buffer digital requests' in snapshot['afc_event_position_scope']
    assert 'no analog output' in snapshot['afc_event_position_scope']


@pytest.mark.parametrize('offset', [0x400, 0x404])
def test_auxiliary_position_has_no_invented_reset_and_uses_programmed14bit_readback(offset):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    with pytest.raises(Trap, match='no prior native'):
        tdma.read(BASE + offset, 2)
    # Documented14bit positions outside theframe cannot match; legacy6000
    # configuration therefore needs no manufactured ADC conversion.
    tdma.write(BASE + offset, 2, 6000)
    assert tdma.read(BASE + offset, 2) == 6000
    assert tdma.active_aux_positions == {}
    assert tdma.aux_event_counts == {0: 0, 1: 0}


def test_auxiliary_positions_copy_at_validation_and_emit_requests_without_adc_or_irq_results():
    clock, events, irq_edges = Clock(), [], []
    tdma = TDMAClock(clock, instructions_per_qbit=2, timed_events=True,
                     on_event=events.append, on_irq=lambda *args: irq_edges.append(args))
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x400, 2, 2323)
    tdma.write(BASE + 0x404, 2, 4675)
    tdma.write(BASE + 0x16C, 2, 3)
    assert tdma.instructions_until_event() == 4941 * 2
    clock.now = 4940 * 2 + 1
    tdma.advance()
    assert events == [] and tdma.active_aux_positions == {}
    clock.now += 1
    tdma.advance()
    assert tdma.active_aux_positions == {0x400: 2323, 0x404: 4675}
    assert tdma.instructions_until_event() == (5000 + 2323 - 4941) * 2
    clock.now = (5000 + 2323) * 2
    tdma.advance()
    assert events[-1]['kind'] == 'auxadc_timing_request' and events[-1]['index'] == 0
    assert events[-1]['selector'] == 'AUXADC_CON2 SYN7'
    assert tdma.instructions_until_event() == (4675 - 2323) * 2
    clock.now = (10000 + 4675) * 2
    tdma.advance()
    assert tdma.aux_event_counts == {0: 2, 1: 2}
    assert events[-1]['selector'] == 'AUXADC_CON0 SYNn'
    assert irq_edges == [] and tdma.irq_levels == {1: False, 2: False}
    assert all('data' not in event and 'result' not in event and 'status' not in event for event in events)
    snapshot = tdma.snapshot()['timed_events']['auxiliary_adc']
    assert snapshot['event_counts'] == {0: 2, 1: 2}
    assert 'no ADC data' in snapshot['scope']
    # Measuring peripherals remain outside this request-only component.
    with pytest.raises(Trap, match='Unknown essential'):
        tdma.read(0x80270000, 2)


def test_auxiliary_enable_changes_gate_requests_without_rewriting_active_positions_or_counter():
    clock, events = Clock(), []
    tdma = TDMAClock(clock, instructions_per_qbit=1, timed_events=True, on_event=events.append)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x400, 2, 2323)
    tdma.write(BASE + 0x404, 2, 4675)
    tdma.write(BASE + 0x16C, 2, 1)
    clock.now = 10000
    tdma.advance()
    assert tdma.aux_event_counts == {0: 1, 1: 0}
    tdma.write(BASE + 0x16C, 2, 0)
    assert tdma.counter == 0 and tdma.active_aux_positions == {0x400: 2323, 0x404: 4675}
    assert tdma.instructions_until_event() is None
    clock.now += 10000
    tdma.advance()
    assert tdma.aux_event_counts == {0: 1, 1: 0}
    tdma.write(BASE + 0x16C, 2, 2)
    clock.now += 5000
    tdma.advance()
    assert tdma.aux_event_counts == {0: 1, 1: 1}
    assert tdma.read(BASE + 0x16C, 2) == 2


def test_auxiliary_position_reprogramming_does_not_change_active_bank_before_next_copy():
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=1, timed_events=True)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x400, 2, 6000)
    tdma.write(BASE + 0x404, 2, 0)
    tdma.write(BASE + 0x16C, 2, 3)
    clock.now = 4941
    tdma.advance()
    tdma.write(BASE + 0x400, 2, 2323)
    tdma.write(BASE + 0x404, 2, 4675)
    clock.now = 9940
    tdma.advance()
    assert tdma.active_aux_positions == {0x400: 6000, 0x404: 0}
    assert tdma.aux_event_counts == {0: 0, 1: 1}
    assert tdma.read(BASE + 0x400, 2) == 2323
    clock.now += 1
    tdma.advance()
    assert tdma.active_aux_positions == {0x400: 2323, 0x404: 4675}


@pytest.mark.parametrize('offset', [0x16C, 0x400, 0x404])
@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0])
def test_auxiliary_registers_preserve_exact_halfword_access(offset, width):
    tdma = TDMAClock(Clock(), timed_events=True)
    with pytest.raises(Trap, match='width'):
        tdma.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        tdma.write(BASE + offset, width, 0)
    assert tdma.aux_event_positions == {} and tdma.aux_event_enable == 0


@pytest.mark.parametrize(('offset', 'value'), [
    *((offset, value) for offset in (0x400, 0x404) for value in (0x4000, 0xFFFF, -1, True, None)),
    *((0x16C, value) for value in (4, 0x800, 0xFFFF, -1, True, None)),
])
def test_auxiliary_undefined_fields_reject_before_mutation_or_clock_advance(offset, value):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    clock.now = 123
    with pytest.raises(Trap, match='Unsupported TDMA AUX'):
        tdma.write(BASE + offset, 2, value)
    assert tdma.last_instruction == 0
    assert tdma.aux_event_positions == {} and tdma.aux_event_enable == 0


@pytest.mark.parametrize('index', [0, 1])
def test_auxiliary_enable_requires_corresponding_native_program_and_rejects_copy_collision(index):
    tdma = TDMAClock(Clock(), timed_events=True)
    with pytest.raises(Trap, match='prior native programmed position'):
        tdma.write(BASE + 0x16C, 2, 1 << index)
    tdma.write(BASE + 0xC, 2, 4939)
    with pytest.raises(Trap, match='validation-copy collision'):
        tdma.write(BASE + 0x400 + index * 4, 2, 4940)
    tdma.write(BASE + 0x400 + index * 4, 2, 2323)
    tdma.write(BASE + 0x16C, 2, 1 << index)
    assert tdma.aux_event_enable == 1 << index


def test_auxiliary_bookkeeping_upgrade_preserves_existing_timed_history_and_phase():
    clock, tdma = timed_native_configuration()
    # Simulate a held object created before the AUX request slice existed.
    for name in ('aux_event_enable', 'aux_event_positions', 'active_aux_positions', 'aux_event_counts'):
        delattr(tdma, name)
    before = tdma.counter, tdma.phase, tdma.total_qbits, tdma.validation_count, list(tdma.recent_events)
    tdma.initialize_auxadc_events()
    assert (tdma.counter, tdma.phase, tdma.total_qbits, tdma.validation_count, list(tdma.recent_events)) == before
    assert tdma.aux_event_enable == 0 and tdma.active_aux_positions == {}
    with pytest.raises(ValueError):
        tdma.initialize_auxadc_events()
    with pytest.raises(ValueError):
        TDMAClock(Clock()).initialize_auxadc_events()


def test_auxiliary_default_passive_boundary_and_adjacent_unknowns_remain_diagnostic():
    for offset in (0x16C, 0x400, 0x404):
        with pytest.raises(Trap, match='Unknown essential'):
            TDMAClock(Clock()).write(BASE + offset, 2, 0)
    tdma = TDMAClock(Clock(), timed_events=True)
    for offset in (0x16A, 0x170, 0x3FC, 0x408):
        with pytest.raises(Trap, match='Unknown essential'):
            tdma.read(BASE + offset, 2)


def test_external_native_auxiliary_setup_executes_exact_positions_and_enable_without_adc_response():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    tdma, writes = TDMAClock(Clock(), timed_events=True), []
    def write(cpu, kind, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        tdma.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.reg_write(UC_ARM_REG_SP, 0x40009000)
    cpu.reg_write(UC_ARM_REG_LR, 0x08000001)
    cpu.reg_write(UC_ARM_REG_R0, 4675)
    cpu.reg_write(UC_ARM_REG_R1, 2323)
    cpu.emu_start(0x081B3855, 0x08000000, count=1000)
    assert writes == [(0x081B3858, BASE + 0x400, 2, 2323), (0x081B385A, BASE + 0x404, 2, 4675),
                      (0x081B3860, BASE + 0x16C, 2, 3)]
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x08000000
    assert tdma.aux_event_positions == {0x400: 2323, 0x404: 4675}
    assert tdma.aux_event_enable == 3 and tdma.aux_event_counts == {0: 0, 1: 0}


@pytest.mark.parametrize('timed', [False, True])
def test_register_bias_has_documented_zero_reset_and_only_retains_native_field(timed):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=timed)
    assert tdma.read(BASE + 0x174, 2) == 0
    tdma.write(BASE + 0x174, 2, 0x100)
    assert tdma.read(BASE + 0x174, 2) == 0x100
    tdma.write(BASE + 0x174, 2, 0x370)
    assert tdma.snapshot()['register_bias'] == 0x370
    assert tdma.counter == 0 and tdma.phase == 0
    if timed:
        assert tdma.event_enable == tdma.aux_event_enable == 0 and not tdma.recent_events


@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0])
def test_register_bias_is_exact_halfword_only(width):
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='width'):
        tdma.read(BASE + 0x174, width)
    with pytest.raises(Trap, match='width'):
        tdma.write(BASE + 0x174, width, 0)
    assert tdma.register_bias == 0


@pytest.mark.parametrize('value', [-1, 0x4000, 0xFFFF, True, None])
def test_register_bias_invalid_fields_cannot_mutate_or_advance(value):
    clock = Clock()
    tdma = TDMAClock(clock)
    clock.now = 123
    with pytest.raises(Trap, match='register bias'):
        tdma.write(BASE + 0x174, 2, value)
    assert tdma.register_bias == 0 and tdma.last_instruction == 0


@pytest.mark.parametrize('bias,payload,expected', [(0x100, 0xFFD0, 208), (0x370, 0, 880),
    (0, 10000, 10000), (0x2000, 0xE000, 0), (0, 0x3FFF, 0x3FFF)])
def test_in_range_native_raw_halfword_offset_addition_has_no_clock_or_event_effect(bias, payload, expected):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    tdma.write(BASE + 0x174, 2, bias)
    clock.now = 456
    assert tdma.bias_event_position(payload) == expected
    assert tdma.last_instruction == 0 and tdma.register_bias == bias and not tdma.recent_events


@pytest.mark.parametrize('bias,payload', [(0, 0xFFFF), (0x100, 0x3FFF), (0, 0x4000),
    (0x100, 0xDFFF), (0, -1), (0, True), (0, 0x10000)])
def test_unestablished_bias_wrap_underflow_and_noncanonical_payload_remain_diagnostic(bias, payload):
    tdma = TDMAClock(Clock())
    tdma.write(BASE + 0x174, 2, bias)
    with pytest.raises(Trap, match='biased position'):
        tdma.bias_event_position(payload)
    assert tdma.register_bias == bias


def test_only_documented_afc_and_aux_families_receive_bias_and_later_bias_is_not_retroactive():
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    tdma.write(BASE + 0x174, 2, 0x100)
    for offset in (0x20, 0x24, 0x400, 0x404):
        tdma.write(BASE + offset, 2, 0xFFD0)
        assert tdma.read(BASE + offset, 2) == 208
    for offset in (0x10, 0x14, 0x18):
        tdma.write(BASE + offset, 2, 10)
        assert tdma.read(BASE + offset, 2) == 10
    tdma.write(BASE + 0x184, 2, 0x26F)
    assert tdma.read(BASE + 0x184, 2) == 0x26F
    tdma.write(BASE + 0x174, 2, 0x370)
    assert all(tdma.read(BASE + offset, 2) == 208 for offset in (0x20, 0x24, 0x400, 0x404))
    assert tdma.wrap == DEFAULT_WRAP and tdma.counter == 0
    assert tdma.active_afc_positions == tdma.active_aux_positions == {}
    assert tdma.event_enable == tdma.aux_event_enable == 0


@pytest.mark.parametrize('offset', [0x20, 0x400])
def test_validation_collision_is_checked_after_bias_before_any_mutation(offset):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x174, 2, 200)
    clock.now = 99
    with pytest.raises(Trap, match='validation-copy collision'):
        tdma.write(BASE + offset, 2, 4740)
    assert tdma.last_instruction == 0
    assert offset not in tdma.passive_configuration and offset not in tdma.aux_event_positions


def test_held_register_bias_upgrade_does_not_replay_or_retime():
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    clock.now = 999
    del tdma.register_bias
    tdma.initialize_register_bias()
    assert tdma.register_bias == 0 and tdma.last_instruction == 0 and not tdma.recent_events
    tdma.register_bias = 0x100
    tdma.initialize_register_bias()
    assert tdma.register_bias == 0x100


def test_new_bias_contract_does_not_claim_receive_window_or_time_advance_register():
    tdma = TDMAClock(Clock(), timed_events=True)
    for offset in (0x60, 0x64, 0x170):
        with pytest.raises(Trap, match='Unknown essential'):
            tdma.write(BASE + offset, 2, 0)
    with pytest.raises(Trap, match='Unsupported TDMA event enable'):
        tdma.write(BASE + 0x150, 2, 0x40)


def test_external_native_first_bias_store_is_exact_configuration_without_device_reply():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    tdma, writes, reads = TDMAClock(Clock(), timed_events=True), [], []
    def write(cpu, access, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        tdma.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda cpu, access, address, width, value, user: reads.append(address),
                 begin=BASE, end=BASE + 0xFFF)
    cpu.reg_write(UC_ARM_REG_SP, 0x40009000)
    cpu.reg_write(UC_ARM_REG_LR, 0x08000001)
    cpu.reg_write(UC_ARM_REG_R0, 1)
    cpu.emu_start(0x080EDCDD, 0x080EDCF6, count=100)
    assert writes == [(0x080EDCF4, BASE + 0x174, 2, 0x100)] and not reads
    assert tdma.register_bias == 0x100 and not tdma.recent_events


def test_bdl0_native_signed_positions_receive_bias_and_copy_only_at_validation():
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=1, timed_events=True)
    for offset in (0x30, 0x34):
        with pytest.raises(Trap, match='no prior native'):
            tdma.read(BASE + offset, 2)
    tdma.write(BASE + 0x174, 2, 0x100)
    tdma.write(BASE + 0x30, 2, 0xFFD0)
    tdma.write(BASE + 0x174, 2, 0x370)
    tdma.write(BASE + 0x34, 2, 0)
    assert tdma.read(BASE + 0x30, 2) == 208
    assert tdma.read(BASE + 0x34, 2) == 880
    assert tdma.active_bdl_positions == {}
    clock.now = 1
    tdma.advance()
    assert tdma.active_bdl_positions == {}
    clock.now = 2
    tdma.advance()
    assert tdma.active_bdl_positions == {0x30: 208, 0x34: 880}
    assert tdma.event_enable == 0 and tdma.irq_levels == {1: False, 2: False}
    assert [event['kind'] for event in tdma.recent_events] == ['event_validation_copy']
    tdma.write(BASE + 0x174, 2, 0)
    tdma.write(BASE + 0x30, 2, 10000)
    assert tdma.active_bdl_positions[0x30] == 208
    clock.now = 5002
    tdma.advance()
    assert tdma.active_bdl_positions[0x30] == 10000


@pytest.mark.parametrize('offset', [0x30, 0x34])
@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0])
def test_bdl0_widths_are_exact_and_invalid_writes_do_not_advance(offset, width):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    clock.now = 99
    with pytest.raises(Trap, match='width'):
        tdma.write(BASE + offset, width, 0)
    with pytest.raises(Trap, match='width'):
        tdma.read(BASE + offset, width)
    assert tdma.bdl_event_positions == {} and tdma.last_instruction == 0


def test_bdl0_collision_is_checked_after_bias_and_when_validation_position_changes():
    tdma = TDMAClock(Clock(), timed_events=True)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x174, 2, 0x100)
    with pytest.raises(Trap, match='validation-copy collision'):
        tdma.write(BASE + 0x30, 2, 4940 - 0x100)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x174, 2, 0)
    # Check the opposite order using the original validation reset0.
    another = TDMAClock(Clock(), timed_events=True)
    another.write(BASE + 0x30, 2, 4940)
    with pytest.raises(Trap, match='collides with copy'):
        another.write(BASE + 0xC, 2, 4939)


def test_bdl0_held_upgrade_has_no_history_and_passive_defaults_stay_diagnostic():
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    del tdma.bdl_event_positions, tdma.active_bdl_positions
    clock.now = 123
    tdma.initialize_receive_window0_positions()
    assert tdma.bdl_event_positions == tdma.active_bdl_positions == {} and tdma.last_instruction == 0
    for offset in (0x30, 0x34, 0x50, 0x54):
        with pytest.raises(Trap, match='Unknown essential'):
            TDMAClock(Clock()).write(BASE + offset, 2, 0)
    with pytest.raises(Trap, match='Unsupported TDMA event enable'):
        tdma.write(BASE + 0x150, 2, 0x40)


def test_external_native_bdl0_bias_and_position_stores_stop_before_receive_enable():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R2, UC_ARM_REG_R3
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image)
    cpu.mem_map(BASE, 0x1000)
    tdma, writes, reads = TDMAClock(Clock(), timed_events=True), [], []
    tdma.write(BASE + 0x174, 2, 0x100)
    def write(cpu, access, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        tdma.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda cpu, access, address, width, value, user: reads.append(address),
                 begin=BASE, end=BASE + 0xFFF)
    cpu.reg_write(UC_ARM_REG_R2, BASE + 0x140)
    cpu.reg_write(UC_ARM_REG_R3, BASE + 0x160)
    cpu.emu_start(0x080EDCF7, 0x080EDD0A, count=100)
    assert writes == [(0x080EDCFC, BASE + 0x30, 2, 0xFFD0), (0x080EDD02, BASE + 0x174, 2, 880),
                      (0x080EDD08, BASE + 0x34, 2, 0)]
    assert tdma.bdl_event_positions == {0x30: 208, 0x34: 880} and not reads
    assert not tdma.active_bdl_positions and tdma.event_enable == 0


def receive_window0(clock=None, *, on_event=None, on_irq=None):
    clock = clock or Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=1, timed_events=True, on_event=on_event, on_irq=on_irq)
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x184, 2, 623)
    tdma.write(BASE + 0x188, 2, 0x2F00)
    tdma.write(BASE + 0x174, 2, 256)
    tdma.write(BASE + 0x30, 2, 0xFFD0)
    tdma.write(BASE + 0x174, 2, 880)
    tdma.write(BASE + 0x34, 2, 0)
    return clock, tdma


def test_bdl0_requests_follow_buffered_positions_and_single_shot_ignores623_interval():
    events, irq = [], []
    clock, tdma = receive_window0(on_event=events.append, on_irq=lambda *args: irq.append(args))
    tdma.write(BASE + 0x150, 2, 0x40)
    assert tdma.instructions_until_event() == 4941
    clock.now = 4940
    tdma.advance()
    assert tdma.bdl_event_counts == dict(on=0, off=0, rxwin=0)
    clock.now = 4941
    tdma.advance()
    assert tdma.active_bdl_positions == {0x30: 208, 0x34: 880}
    assert tdma.instructions_until_event() == 267
    clock.now = 5208
    tdma.advance()
    assert tdma.bdl_event_counts == dict(on=1, off=0, rxwin=0)
    assert tdma.instructions_until_event() == 672
    clock.now += 623
    tdma.advance()
    assert tdma.bdl_event_counts == dict(on=1, off=0, rxwin=0)
    assert tdma.instructions_until_event() == 49
    clock.now = 5880
    tdma.advance()
    assert tdma.bdl_event_counts == dict(on=1, off=1, rxwin=1)
    requests = [event for event in events if event['kind'] != 'event_validation_copy']
    assert [(event['kind'], event['counter']) for event in requests] == [
        ('bdl0_timing_request', 208), ('bdl0_timing_request', 880), ('rxwin0_single_shot_request', 880)]
    assert requests[-1]['interval_qbits'] == 623
    assert irq == [] and tdma.pulse_ends == {} and tdma.irq_levels == {1: False, 2: False}
    assert tdma.event_counts == dict(ctirq1=0, ctirq2=0, afc0=0, afc1=0)
    assert tdma.aux_event_counts == {0: 0, 1: 0}


def test_bdl0_large_advance_preserves_chronology_and_disable_creates_no_completion():
    events = []
    clock, tdma = receive_window0(on_event=events.append)
    tdma.write(BASE + 0x150, 2, 0x40)
    clock.now = 15880
    tdma.advance()
    assert tdma.bdl_event_counts == dict(on=3, off=3, rxwin=3)
    on_events = [event['total_qbits'] for event in events if event['kind'] == 'bdl0_timing_request' and event['transition'] == 'on']
    assert on_events == [5208, 10208, 15208]
    tdma.write(BASE + 0x150, 2, 0)
    before = dict(tdma.bdl_event_counts)
    clock.now += 15000
    tdma.advance()
    assert tdma.bdl_event_counts == before
    assert tdma.instructions_until_event() is None


@pytest.mark.parametrize('failure', ['position', 'rxcon', 'bdlcon', 'equal', 'cross_frame', 'setup_overlap'])
def test_bdl0_enable_requires_complete_known_single_shot_configuration(failure):
    clock, tdma = receive_window0()
    if failure == 'position':
        del tdma.bdl_event_positions[0x34]
    elif failure in ('rxcon', 'bdlcon'):
        del tdma.passive_configuration[0x184 if failure == 'rxcon' else 0x188]
    elif failure == 'equal':
        tdma.bdl_event_positions[0x34] = 208
    elif failure == 'cross_frame':
        tdma.bdl_event_positions[0x34] = 10000
    else:
        tdma.bdl_event_positions[0x34] = 240
    clock.now = 200
    with pytest.raises(Trap, match='Unsupported TDMA event enable'):
        tdma.write(BASE + 0x150, 2, 0x40)
    assert tdma.last_instruction == 0 and tdma.event_enable == 0


def test_other_receive_windows_and_repetitive_mode_stay_diagnostic():
    clock, tdma = receive_window0()
    for value in (0x80, 0x100, 0xFC0, 0x304E):
        with pytest.raises(Trap, match='Unsupported TDMA event enable'):
            tdma.write(BASE + 0x150, 2, value)
    with pytest.raises(Trap, match='repetitive receive IRQ'):
        tdma.write(BASE + 0x184, 2, 0x400 | 623)
    assert tdma.event_enable == 0 and tdma.bdl_event_counts == dict(on=0, off=0, rxwin=0)


def test_receive_request_upgrade_preserves_phase_buffers_and_counts():
    clock, tdma = receive_window0()
    del tdma.bdl_event_counts
    before = tdma.counter, tdma.phase, tdma.last_instruction, dict(tdma.bdl_event_positions), list(tdma.recent_events)
    clock.now = 123
    tdma.initialize_receive_window0_requests()
    assert tdma.bdl_event_counts == dict(on=0, off=0, rxwin=0)
    tdma.bdl_event_counts['on'] = 7
    tdma.initialize_receive_window0_requests()
    assert tdma.bdl_event_counts['on'] == 7
    assert (tdma.counter, tdma.phase, tdma.last_instruction, tdma.bdl_event_positions, list(tdma.recent_events)) == before


def test_external_native_read_enable_3046_preserves_existing_cpu_afc_bits_without_measurement():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R2
    import struct
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image)
    cpu.mem_map(BASE, 0x1000)
    _, tdma = receive_window0()
    tdma.write(BASE + 0x174, 2, 0)
    for offset, value in ((0x14, 3381), (0x18, 2756), (0x20, 0), (0x24, 2756)):
        tdma.write(BASE + offset, 2, value)
    tdma.write(BASE + 0x150, 2, 0x3006)
    reads, writes = [], []
    def read(cpu, access, address, width, value, user):
        assert address == BASE + 0x150 and width == 2
        value = tdma.read(address, width)
        reads.append(value)
        cpu.mem_write(address, struct.pack('<H', value))
    def write(cpu, access, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        tdma.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.reg_write(UC_ARM_REG_R2, BASE + 0x140)
    cpu.emu_start(0x080EDD0B, 0x080EDD12, count=100)
    assert reads == [0x3006] and writes == [(0x080EDD10, BASE + 0x150, 2, 0x3046)]
    assert tdma.event_enable == 0x3046 and tdma.bdl_event_counts == dict(on=0, off=0, rxwin=0)
    assert not tdma.recent_events


@pytest.mark.parametrize('timed', [False, True])
def test_evtena1_has_documented_disabled_reset_and_zero_disable_without_other_bank_changes(timed):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=timed)
    before = tdma.snapshot()
    assert tdma.read(BASE + 0x154, 2) == 0
    tdma.write(BASE + 0x154, 2, 0)
    assert tdma.snapshot() == before
    assert 'TX/APC/GPRS events unsupported' in before['event_enable1_scope']


@pytest.mark.parametrize('bit', range(16))
def test_evtena1_each_nonzero_defined_or_reserved_bit_remains_diagnostic(bit):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    before = tdma.snapshot()
    clock.now = 100
    with pytest.raises(Trap, match='Unsupported TDMA EVTENA1'):
        tdma.write(BASE + 0x154, 2, 1 << bit)
    assert tdma.last_instruction == 0 and tdma.event_enable1 == 0
    clock.now = 0
    assert tdma.snapshot() == before


@pytest.mark.parametrize('value', [-1, 0x10000, True, None, 0.0])
def test_evtena1_disable_requires_exact_integer_zero(value):
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='Unsupported TDMA EVTENA1'):
        tdma.write(BASE + 0x154, 2, value)


@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0, None])
def test_evtena1_preserves_exact_native_halfword_width(width):
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='access width'):
        tdma.read(BASE + 0x154, width)
    with pytest.raises(Trap, match='access width'):
        tdma.write(BASE + 0x154, width, 0)


def test_evtena1_passive_access_does_not_change_existing_timed_event_chronology():
    clock, tdma = timed_native_configuration()
    reference_clock, reference = timed_native_configuration()
    for now in (clock.now + 3, 5000 * 4, (10000 + 2756) * 4,
                (10000 + 2757) * 4, (10000 + 3382) * 4 + 1):
        clock.now = reference_clock.now = now
        assert tdma.read(BASE + 0x154, 2) == 0
        tdma.write(BASE + 0x154, 2, 0)
        reference.advance()
        assert tdma.snapshot() == reference.snapshot()
        assert tdma.instructions_until_event() == reference.instructions_until_event()
    assert tdma.event_counts['ctirq1'] == tdma.event_counts['ctirq2'] == 1


def test_evtena1_held_upgrade_retains_phase_banks_and_counts_without_replay():
    clock, tdma = timed_native_configuration()
    clock.now += 3
    before = tdma.snapshot()
    del tdma.event_enable1
    clock.now += 100
    tdma.initialize_event_enable1()
    tdma.initialize_event_enable1()
    assert tdma.event_enable1 == 0
    # Upgrade itself must not consume elapsed admissions or synthesize history.
    assert tdma.last_instruction == before['last_instruction']
    assert tdma.phase == before['phase_instructions']
    assert tdma.event_enable == before['timed_events']['enabled']
    assert tdma.event_counts == before['timed_events']['event_counts']
    assert tdma.validation_count == before['timed_events']['validation_count']


def test_external_native_evtena1_debug_read_caches_documented_reset_without_event_output():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R4, UC_ARM_REG_R6, UC_ARM_REG_R7
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    # Independent debug-disabled MCU/cache fixtures, not live guest patches.
    cpu.reg_write(UC_ARM_REG_R4, 0x10000)
    cpu.reg_write(UC_ARM_REG_R6, 0x11000)
    cpu.mem_write(0x11012, bytes.fromhex('3412'))
    tdma, reads = TDMAClock(Clock()), []
    def read(cpu, access, address, width, value, user):
        result = tdma.read(address, width)
        reads.append((cpu.reg_read(UC_ARM_REG_PC), address, width, result))
        cpu.mem_write(address, result.to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=BASE, end=BASE + 0xFFF)
    cpu.emu_start(0x080ED4EF, 0x080ED514, count=100)
    assert reads == [(0x080ED4F0, BASE + 0x154, 2, 0)]
    assert cpu.reg_read(UC_ARM_REG_R7) == 0
    assert bytes(cpu.mem_read(0x11012, 2)) == b'\0\0'
    assert tdma.snapshot()['events_and_interrupts'] == 'unsupported'


def test_dtirq_request_uses_native_position_validation_and_one_qbit_pulse_without_mcu_irq():
    events, irq = [], []
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=4, timed_events=True,
                     on_event=events.append, on_irq=lambda *args: irq.append(args))
    tdma.write(BASE + 0xC, 2, 4939)
    tdma.write(BASE + 0x10, 2, 2)
    tdma.write(BASE + 0x150, 2, 1)
    assert tdma.instructions_until_event() == 4941 * 4
    clock.now = 4941 * 4
    tdma.advance()
    assert tdma.active_event_positions[0x10] == 2 and tdma.dtirq_request_counts == dict(asserted=0, withdrawn=0)
    assert tdma.instructions_until_event() == 61 * 4
    clock.now = 5002 * 4
    tdma.advance()
    assert tdma.dtirq_request_active and tdma.dtirq_request_counts == dict(asserted=1, withdrawn=0)
    assert tdma.instructions_until_event() == 4
    clock.now += 3
    tdma.advance()
    assert tdma.dtirq_request_active and tdma.instructions_until_event() == 1
    clock.now += 1
    tdma.advance()
    assert not tdma.dtirq_request_active and tdma.dtirq_request_counts == dict(asserted=1, withdrawn=1)
    assert tdma.dtirq_pulse_end is None
    assert irq == [] and tdma.pulse_ends == {} and tdma.irq_levels == {1: False, 2: False}
    assert tdma.event_counts == dict(ctirq1=0, ctirq2=0, afc0=0, afc1=0)
    assert [(event['counter'], event['asserted']) for event in events if event['kind'] == 'dtirq_timing_request'] == [(2, True), (3, False)]


def test_dtirq_pending_withdrawal_survives_enable_clear_without_fabricating_ack():
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=1, timed_events=True)
    tdma.write(BASE + 0x10, 2, 2)
    tdma.write(BASE + 0x150, 2, 1)
    clock.now = 2
    tdma.advance()
    assert tdma.dtirq_request_active
    tdma.write(BASE + 0x150, 2, 0)
    assert tdma.dtirq_request_active and tdma.instructions_until_event() == 1
    clock.now = 3
    tdma.advance()
    assert tdma.dtirq_request_counts == dict(asserted=1, withdrawn=1)
    assert tdma.instructions_until_event() is None
    clock.now = 10003
    tdma.advance()
    assert tdma.dtirq_request_counts == dict(asserted=1, withdrawn=1)


def test_dtirq_enable_requires_native_position_and_keeps_other_dsp_bits_diagnostic():
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    clock.now = 99
    with pytest.raises(Trap, match='prior native programmed position'):
        tdma.write(BASE + 0x150, 2, 1)
    for value in (8, 0x10, 0x20):
        with pytest.raises(Trap, match='Unsupported TDMA event enable'):
            tdma.write(BASE + 0x150, 2, value)
    assert tdma.last_instruction == 0 and tdma.event_enable == 0


def test_dtirq_inactive_position_and_disabled_gate_create_no_dsp_request():
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=1, timed_events=True)
    tdma.write(BASE + 0x10, 2, 10000)
    tdma.write(BASE + 0x150, 2, 1)
    clock.now = 20002
    tdma.advance()
    assert tdma.dtirq_request_counts == dict(asserted=0, withdrawn=0)
    assert not tdma.dtirq_request_active


def test_dtirq_multi_frame_request_counts_are_separate_from_existing_dictionary():
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=1, timed_events=True)
    tdma.write(BASE + 0x10, 2, 2)
    tdma.write(BASE + 0x150, 2, 1)
    clock.now = 15003
    tdma.advance()
    assert tdma.dtirq_request_counts == dict(asserted=4, withdrawn=4)
    assert tdma.event_counts == dict(ctirq1=0, ctirq2=0, afc0=0, afc1=0)
    assert tdma.bdl_event_counts == dict(on=0, off=0, rxwin=0)
    assert tdma.aux_event_counts == {0: 0, 1: 0}


def test_dtirq_held_upgrade_is_idempotent_and_does_not_replay_or_retime():
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    del tdma.dtirq_request_counts, tdma.dtirq_request_active, tdma.dtirq_pulse_end
    before = tdma.counter, tdma.phase, tdma.last_instruction, list(tdma.recent_events)
    clock.now = 50000
    tdma.initialize_dtirq_requests()
    assert tdma.dtirq_request_counts == dict(asserted=0, withdrawn=0)
    tdma.dtirq_request_counts['asserted'] = 7
    tdma.initialize_dtirq_requests()
    assert tdma.dtirq_request_counts['asserted'] == 7
    assert (tdma.counter, tdma.phase, tdma.last_instruction, list(tdma.recent_events)) == before
    with pytest.raises(ValueError):
        TDMAClock(clock).initialize_dtirq_requests()


def test_external_native_sram_enable_3047_reads_native_flag_and_sets_only_dtirq_bit():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
    from unicorn.arm_const import UC_ARM_REG_PC
    import struct
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x40000000, 0xA000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x40000000, image[0x27C590:0x27C590 + 0x5EC0])
    cpu.mem_write(0xBB544, struct.pack('<H', 2))  # Independent MCU flag fixture.
    _, tdma = receive_window0()
    tdma.write(BASE + 0x174, 2, 0)
    for offset, value in ((0x10, 2), (0x14, 3381), (0x18, 2756), (0x20, 0), (0x24, 2756)):
        tdma.write(BASE + offset, 2, value)
    tdma.write(BASE + 0x150, 2, 0x3046)
    reads, writes = [], []
    def read(cpu, access, address, width, value, user):
        assert address == BASE + 0x150 and width == 2
        value = tdma.read(address, width)
        reads.append(value)
        cpu.mem_write(address, struct.pack('<H', value))
    def write(cpu, access, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        tdma.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.emu_start(0x400036D7, 0x400036F0, count=100)
    assert reads == [0x3046] and writes == [(0x400036EE, BASE + 0x150, 2, 0x3047)]
    assert tdma.event_enable == 0x3047 and tdma.dtirq_request_counts == dict(asserted=0, withdrawn=0)
    assert not tdma.recent_events
