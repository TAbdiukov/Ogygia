"""AUXADC configuration can request sampling but never supplies a sample."""
import os
import struct

import pytest

from ot208.auxadc import AuxiliaryADC, BASE, CON0, CON1, CON2, CON3, NATIVE_CON3, SAMPLE_ADDRESSES
from ot208.variant import load_unlocked
from ot208.tdma_clock import TDMAClock, BASE as TDMA_BASE
from phoneemu.errors import Trap


def configured():
    backing = {CON3: NATIVE_CON3, 0x80000300: 0xB04D}
    return AuxiliaryADC(backing), backing


def timed_configuration(*, notify=True, counter=3479, divisor=32):
    now, events = [0], []
    model = AuxiliaryADC({CON3: NATIVE_CON3}, timing_snapshot=lambda: tdma.snapshot())
    def event(record):
        events.append(record)
        if notify:
            model.observe_tdma_event(record)
    tdma = TDMAClock(lambda: now[0], instructions_per_qbit=divisor, timed_events=True, on_event=event)
    tdma.write(TDMA_BASE + 0xC, 2, 4939)
    tdma.write(TDMA_BASE + 0x400, 2, 2323)
    tdma.write(TDMA_BASE + 0x404, 2, 4675)
    tdma.write(TDMA_BASE + 0x16C, 2, 3)
    now[0] = (5000 + counter) * divisor + divisor - 1
    tdma.advance()
    return model, now, tdma, events


def test_documented_control_reset_fields_and_reserved_zero_policy_are_explicit():
    backing = {}
    model = AuxiliaryADC(backing)
    assert [model.read_override(address, 2) for address in (CON0, CON1, CON2, CON3)] == [0] * 4
    assert backing == {CON0: 0, CON1: 0, CON2: 0, CON3: 0}
    state = model.snapshot()
    assert state['documented_reset_fields']['CON0_SYN_mask'] == 0x7F
    assert 'EMULATOR POLICY' in state['reserved_read_bits']
    assert not state['conversion_pending_unknown'] and state['request'] is None


def test_existing_native_con3_and_other_peripheral_configuration_are_preserved():
    model, backing = configured()
    assert model.backing is backing and model.read_override(CON3, 2) == NATIVE_CON3
    assert backing[0x80000300] == 0xB04D
    assert model.write_override(CON3, 2, NATIVE_CON3)
    assert model.snapshot()['counts']['timer_requests'] == 0
    for address in (CON0, CON1, CON2):
        assert model.write_override(address, 2, 0)
        assert model.read_override(address, 2) == 0


@pytest.mark.parametrize('value', [1, 2, 4, 8, 0x10, 0x20, 0x40, 0x7F])
def test_timer_channel_request_retains_only_mcu_intent_then_invalidates_all_controls(value):
    model, backing = configured()
    assert model.write_override(CON0, 2, value, pc=0x08108B70)
    assert backing[CON0] == value and backing[CON3] == NATIVE_CON3
    state = model.snapshot()
    assert state['conversion_pending_unknown']
    assert state['request']['selected_channels'] == [n for n in range(7) if value & (1 << n)]
    assert state['request']['trigger'] == 'TDMA_AUXEV1'
    for address in (CON0, CON1, CON2, CON3):
        with pytest.raises(Trap, match='unknown sampling/autoclear'):
            model.read_override(address, 2)
    assert backing[CON0] == value  # No synthetic completion or autoclear.
    with pytest.raises(Trap, match='pending-conversion'):
        model.write_override(CON0, 2, 0)
    assert backing[CON0] == value
    state['request']['selected_channels'].clear()
    assert model.snapshot()['request']['selected_channels']


@pytest.mark.parametrize('pending', [False, True])
@pytest.mark.parametrize('address', SAMPLE_ADDRESSES)
def test_sample_reads_are_diagnostic_even_before_any_request(pending, address):
    model, backing = configured()
    if pending:
        assert model.write_override(CON0, 2, 0x40)
    with pytest.raises(Trap, match='analog sample is unavailable'):
        model.read_override(address, 2)
    with pytest.raises(Trap, match='read-only'):
        model.write_override(address, 2, 0)
    assert address not in backing


@pytest.mark.parametrize('width', [1, 4, 8, True, None])
def test_every_owned_access_preserves_exact_halfword_width(width):
    model, backing = configured()
    before = dict(backing)
    for address in (CON0, CON3, SAMPLE_ADDRESSES[0]):
        with pytest.raises(Trap, match='exact halfword'):
            model.read_override(address, width)
        with pytest.raises(Trap, match='exact halfword'):
            model.write_override(address, width, 0)
    assert backing == before


@pytest.mark.parametrize('offset', [1, 2, 3, 5, 0x11, 0x2E])
def test_undefined_or_partial_register_access_does_not_fall_back_to_ram(offset):
    model, backing = configured()
    before = dict(backing)
    with pytest.raises(Trap):
        model.read_override(BASE + offset, 2)
    with pytest.raises(Trap):
        model.write_override(BASE + offset, 2, 0)
    assert backing == before


@pytest.mark.parametrize('address,value', [(CON0, 0x80), (CON0, 0xFFFF), (CON0, -1), (CON0, True),
    (CON0, 0x10000), (CON1, 1), (CON2, 1), (CON2, 2), (CON3, 0), (CON3, 0x8000), (CON3, NATIVE_CON3 | 1)])
def test_unobserved_start_modes_reserved_bits_and_configuration_changes_remain_strict(address, value):
    model, backing = configured()
    before = dict(backing)
    with pytest.raises(Trap):
        model.write_override(address, 2, value)
    assert backing == before and model.snapshot()['request'] is None


def test_a_timer_request_requires_the_actual_preceding_native_configuration():
    model = AuxiliaryADC({})
    with pytest.raises(Trap, match='preceding native CON3'):
        model.write_override(CON0, 2, 0x40)
    assert model.snapshot()['request'] is None and model.backing[CON0] == 0


@pytest.mark.parametrize('address,value', [(CON0, 1), (CON1, 1), (CON2, 1), (CON3, 1),
                                        (CON0, False), (CON3, False)])
def test_invalid_inherited_controls_are_rejected_without_mutating_shared_backing(address, value):
    backing = {address: value, 0x80000300: 0xB04D}
    before = dict(backing)
    with pytest.raises(ValueError, match='inherited control'):
        AuxiliaryADC(backing)
    assert backing == before


def test_other_devices_are_not_owned_and_a_changed_retained_value_is_not_assumed_known():
    model, backing = configured()
    assert model.read_override(0x80260000, 2) is None
    assert not model.write_override(0x80260000, 2, 1)
    backing[CON3] = 1
    with pytest.raises(Trap, match='retained control'):
        model.read_override(CON3, 2)


@pytest.mark.parametrize('address', [CON0, CON1, CON2, CON3])
def test_shared_backing_mutation_cannot_hide_an_unmodeled_request_before_a_new_write(address):
    model, backing = configured()
    backing[address] = 1
    before = dict(backing)
    with pytest.raises(Trap, match='retained control'):
        model.write_override(CON0, 2, 0x40)
    assert backing == before and model.snapshot()['request'] is None


def test_external_native_channel6_rmw_consumes_documented_reset_and_captures_request_only():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x1049C + 8, b'\x06')
    for reg, value in ((arm.UC_ARM_REG_R4, 0x1049C), (arm.UC_ARM_REG_R5, 1)):
        cpu.reg_write(reg, value)
    model, backing = configured()
    reads, writes = [], []
    def read(cpu, access, address, width, value, user):
        if model.owns(address):
            pc = cpu.reg_read(arm.UC_ARM_REG_PC)
            result = model.read_override(address, width, pc=pc)
            reads.append((pc, address, width, result))
            cpu.mem_write(address, struct.pack('<H', result))
    def write(cpu, access, address, width, value, user):
        if model.owns(address):
            pc = cpu.reg_read(arm.UC_ARM_REG_PC)
            assert model.write_override(address, width, value, pc=pc)
            writes.append((pc, address, width, value))
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(0x08108B65, 0x08108B72, count=10)
    assert reads == [(0x08108B66, CON0, 2, 0)]
    assert writes == [(0x08108B70, CON0, 2, 0x40)]
    assert backing[CON0] == 0x40 and backing[CON3] == NATIVE_CON3
    assert model.snapshot()['request']['selected_channels'] == [6]
    with pytest.raises(Trap, match='unknown sampling/autoclear'):
        model.read_override(CON0, 2, pc=0x08108C3A)


def test_timing_callback_is_optional_lazy_and_cannot_adopt_a_preexisting_selector_epoch():
    calls = []
    model = AuxiliaryADC({}, timing_snapshot=lambda: calls.append('called'))
    assert not calls and model.snapshot()['pretrigger_accumulation']['enabled']
    assert model.read_override(CON0, 2) == 0 and not calls
    with pytest.raises(ValueError, match='inherited control'):
        AuxiliaryADC({CON0: 0x40}, timing_snapshot=lambda: calls.append('late'))
    assert not calls
    for invalid in (True, 0, 'clock'):
        with pytest.raises(ValueError, match='callable'):
            AuxiliaryADC({}, timing_snapshot=invalid)


def test_channel6_then_channel0_accumulate_only_before_the_actual_event1_notification():
    model, now, tdma, events = timed_configuration()
    assert model.read_override(CON0, 2) == 0
    assert model.write_override(CON0, 2, 0x40, pc=0x08108B70)
    baseline = model.snapshot()['pretrigger_accumulation']['baseline']
    now[0] += 1015  # The actual two-descriptor interval also crosses many qbits.
    assert model.read_override(CON0, 2, pc=0x08108B66) == 0x40
    assert model.write_override(CON0, 2, 0x41, pc=0x08108B70)
    assert model.read_override(CON0, 2) == 0x41
    state = model.snapshot()
    assert state['request']['initial_value'] == 0x40 and state['request']['selected_channels'] == [0, 6]
    assert state['counts']['pretrigger_accumulations'] == 1
    assert state['pretrigger_accumulation']['baseline'] == baseline
    assert tdma.aux_event_counts[1] == baseline['event1_count']
    now[0] = (5000 + 4675) * 32
    with pytest.raises(Trap, match='matching timer trigger'):
        model.read_override(CON0, 2)
    state = model.snapshot()
    assert state['pretrigger_accumulation']['last_matching_trigger'] == dict(kind='auxadc_timing_request',
        index=1, total_qbits=9675, counter=4675, instruction=9675 * 32, selected_channel_mask=0x41)
    assert model.backing[CON0] == 0x41  # Still no fabricated conversion/autoclear.
    assert tdma.irq_levels == {1: False, 2: False}


@pytest.mark.parametrize('delta,readable', [(-1, True), (0, False), (1, False)])
def test_pretrigger_read_has_an_exact_genuine_event_boundary(delta, readable):
    model, now, tdma, events = timed_configuration(divisor=3)
    assert model.write_override(CON0, 2, 0x40)
    now[0] = 9675 * 3 + delta
    if readable:
        assert model.read_override(CON0, 2) == 0x40
        assert not model.snapshot()['pretrigger_accumulation']['matching_trigger_observed']
    else:
        with pytest.raises(Trap, match='matching timer trigger'):
            model.read_override(CON0, 2)
        assert model.snapshot()['pretrigger_accumulation']['matching_trigger_observed']


def test_event0_cannot_consume_con0_and_write_bank_does_not_replace_active_comparator():
    model, now, tdma, events = timed_configuration(counter=2000)
    assert model.write_override(CON0, 2, 0x40)
    now[0] = (5000 + 2323) * 32
    assert model.read_override(CON0, 2) == 0x40  # Genuine AUXEV0; SYN7 is known0.
    assert not model.snapshot()['pretrigger_accumulation']['matching_trigger_observed']
    tdma.write(TDMA_BASE + 0x404, 2, 0)
    assert tdma.aux_event_positions[0x404] == 0 and tdma.active_aux_positions[0x404] == 4675
    now[0] = (5000 + 4675) * 32 - 1
    assert model.read_override(CON0, 2) == 0x40
    now[0] += 1
    with pytest.raises(Trap, match='matching timer trigger'):
        model.read_override(CON0, 2)


def test_lost_event_notification_cannot_leave_stale_configuration_readable():
    model, now, tdma, events = timed_configuration(notify=False)
    assert model.write_override(CON0, 2, 0x40)
    now[0] = 9675 * 32
    with pytest.raises(Trap, match='uncertain event history'):
        model.read_override(CON0, 2)
    state = model.snapshot()['pretrigger_accumulation']
    assert state['timing_history_invalidated'] and not state['matching_trigger_observed']
    actual = next(record for record in reversed(events) if record.get('kind') == 'auxadc_timing_request' and record['index'] == 1)
    model.observe_tdma_event(actual)  # A late notification cannot repair the missing history.
    with pytest.raises(Trap, match='matching timer trigger'):
        model.read_override(CON0, 2)


@pytest.mark.parametrize('address,value', [(CON0, 1), (CON0, 0), (CON0, 0xC0),
    (CON1, 0), (CON2, 0), (CON3, NATIVE_CON3)])
def test_pretrigger_exception_allows_only_defined_accumulation_not_other_controls(address, value):
    model, now, tdma, events = timed_configuration()
    assert model.write_override(CON0, 2, 0x40)
    before = dict(model.backing)
    with pytest.raises(Trap):
        model.write_override(address, 2, value)
    assert model.backing == before
    for other in (CON1, CON2, CON3, *SAMPLE_ADDRESSES):
        with pytest.raises(Trap):
            model.read_override(other, 2)


@pytest.mark.parametrize('failure', ['epoch', 'divisor', 'backwards', 'qbits', 'counter', 'phase',
    'count', 'bool_count', 'enabled', 'positions', 'wrap', 'untimed'])
def test_uncertain_timing_history_never_falls_back_to_the_retained_channel_mask(failure):
    model, now, tdma, events = timed_configuration()
    assert model.write_override(CON0, 2, 0x40)
    state = tdma.snapshot()
    if failure == 'epoch':
        state['epoch_instruction'] += 1
        state['last_instruction'] += 1
    elif failure == 'divisor':
        state['instructions_per_qbit'] += 1
    elif failure == 'backwards':
        state['timed_events']['total_qbits'] -= 1
        state['counter'] -= 1
        state['last_instruction'] -= 32
    elif failure == 'qbits':
        state['timed_events']['total_qbits'] += 1
    elif failure == 'counter':
        state['counter'] ^= 1
    elif failure == 'phase':
        state['phase_instructions'] = 32
    elif failure in ('count', 'bool_count'):
        state['timed_events']['auxiliary_adc']['event_counts'][1] = 1 if failure == 'count' else True
    elif failure == 'enabled':
        state['timed_events']['auxiliary_adc']['enabled'] = True
    elif failure == 'positions':
        state['timed_events']['auxiliary_adc']['active_positions'][0x80200404] = False
    elif failure == 'wrap':
        state['wrap'] -= 1
    else:
        del state['timed_events']
    model._timing_source = lambda: state
    with pytest.raises(Trap):
        model.read_override(CON0, 2)
    assert model.backing[CON0] == 0x40


@pytest.mark.parametrize('failure', ['index', 'bool_index', 'qbits', 'counter', 'instruction', 'duplicate'])
def test_matching_event_notifications_require_new_real_counter_boundaries(failure):
    model, now, tdma, events = timed_configuration()
    assert model.write_override(CON0, 2, 0x40)
    record = dict(kind='auxadc_timing_request', index=1, counter=4675, total_qbits=9675, instruction=9675 * 32)
    if failure == 'duplicate':
        model.observe_tdma_event(record)
    else:
        record[dict(bool_index='index').get(failure, failure)] = dict(
            index=2, bool_index=True, qbits=8479, counter=0, instruction=0)[failure]
        if failure == 'qbits':
            record['total_qbits'] = record.pop('qbits')
    with pytest.raises(Trap):
        model.observe_tdma_event(record)


def test_external_native_two_descriptors_accumulate40_then41_under_real_tdma_history():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x1049C + 8, b'\x06')
    cpu.mem_write(0x104B4 + 8, b'\x00')
    model, now, tdma, events = timed_configuration()
    reads, writes = [], []
    def code(cpu, pc, width, user):
        now[0] += 1
    def read(cpu, access, address, width, value, user):
        if model.owns(address):
            result = model.read_override(address, width, pc=cpu.reg_read(arm.UC_ARM_REG_PC))
            reads.append(result)
            cpu.mem_write(address, struct.pack('<H', result))
    def write(cpu, access, address, width, value, user):
        if model.owns(address):
            assert model.write_override(address, width, value, pc=cpu.reg_read(arm.UC_ARM_REG_PC))
            writes.append(value)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    for descriptor in (0x1049C, 0x104B4):
        cpu.reg_write(arm.UC_ARM_REG_R4, descriptor)
        cpu.reg_write(arm.UC_ARM_REG_R5, 1)
        cpu.emu_start(0x08108B65, 0x08108B72, count=10)
        now[0] += 1000
    assert reads == [0, 0x40] and writes == [0x40, 0x41]
    assert model.snapshot()['request']['selected_channels'] == [0, 6]
    assert not model.snapshot()['pretrigger_accumulation']['matching_trigger_observed']
    now[0] = 9675 * 32
    with pytest.raises(Trap, match='matching timer trigger'):
        model.read_override(CON0, 2)
