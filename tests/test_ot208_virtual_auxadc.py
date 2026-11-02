"""Explicit virtual ADC codes are gated by fresh native timer requests."""
import os
import struct

import pytest

from ot208.auxadc import BASE, CON0, CON1, CON2, CON3, NATIVE_CON3, SAMPLE_ADDRESSES
from ot208.virtual_auxadc import VirtualAuxiliaryADC
from ot208.tdma_clock import TDMAClock, BASE as TDMA_BASE
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


REVIEW_CODES = {6: 684, 0: 294}


def fixture(*, enabled=True, raw_samples=None, notify=True):
    now, events, irqs = [0], [], []
    backing = {CON3: NATIVE_CON3, 0x10000: 0xBEEF}
    model = VirtualAuxiliaryADC(backing, enabled=enabled,
        raw_samples=REVIEW_CODES if raw_samples is None else raw_samples, timing_snapshot=lambda: tdma.snapshot())
    def event(record):
        events.append(record)
        if notify:
            model.observe_tdma_event(record)
    tdma = TDMAClock(lambda: now[0], timed_events=True, on_event=event,
                     on_irq=lambda *args: irqs.append(args))
    for offset, value in ((0xC, 4939), (0x400, 2323), (0x404, 4675), (0x16C, 3)):
        tdma.write(TDMA_BASE + offset, 2, value)
    now[0] = (5000 + 3479) * 32 + 31
    tdma.advance()
    return model, now, tdma, events, irqs


def request(model, mask=0x41):
    assert model.write_override(CON0, 2, 0x40, pc=0x08108B70)
    if mask != 0x40:
        assert model.write_override(CON0, 2, mask, pc=0x08108B70)


def complete(model, now, tdma, *, qbits=9675):
    now[0] = qbits * 32
    tdma.advance()
    assert model.snapshot()['virtual_adc']['complete']
    assert model.read_override(CON0, 2) == 0


def test_default_disabled_requires_explicit_configuration_and_preserves_strict_adc():
    model = VirtualAuxiliaryADC({CON3: NATIVE_CON3}, raw_samples=REVIEW_CODES)
    assert not model.enabled
    request(model, 0x40)
    with pytest.raises(Trap, match='unknown sampling/autoclear'):
        model.read_override(CON0, 2)
    with pytest.raises(Trap, match='analog sample'):
        model.read_override(BASE + 0x28, 2)
    assert model.snapshot()['virtual_adc']['counts']['published_samples'] == 0
    with pytest.raises(AttributeError):
        model.enabled = True  # No late-enable/history-seeding API.
    with pytest.raises(TypeError):
        VirtualAuxiliaryADC({CON3: NATIVE_CON3})  # No raw-input defaults.


def test_disabled_timed_subclass_keeps_the_parent_posttrigger_diagnostic():
    model, now, tdma, events, irqs = fixture(enabled=False)
    request(model)
    now[0] = 9675 * 32
    tdma.advance()
    with pytest.raises(Trap, match='matching timer trigger'):
        model.read_override(CON0, 2)
    assert model.backing[CON0] == 0x41 and not model.snapshot()['virtual_adc']['complete']
    assert not irqs


@pytest.mark.parametrize('samples', [None, {}, {0: 1}, {6: 1}, {0: 1, 6: 2, 1: 3},
    {0: -1, 6: 1}, {0: 1, 6: 1024}, {0: False, 6: 1}, {0: 1, 6: '684'}, {0: 1.0, 6: 1}])
def test_only_explicit_exact_ten_bit_channel0_6_configuration_is_accepted(samples):
    backing = {CON3: NATIVE_CON3}
    with pytest.raises(ValueError, match='explicit 10-bit'):
        VirtualAuxiliaryADC(backing, raw_samples=samples)
    assert backing == {CON3: NATIVE_CON3}


@pytest.mark.parametrize('enabled', [0, 1, None, 'true'])
def test_enable_must_be_boolean(enabled):
    with pytest.raises(ValueError, match='boolean'):
        VirtualAuxiliaryADC({}, raw_samples=REVIEW_CODES, enabled=enabled)


def test_enabled_candidate_requires_timing_and_cannot_adopt_an_existing_request():
    with pytest.raises(ValueError, match='actual TDMA'):
        VirtualAuxiliaryADC({}, raw_samples=REVIEW_CODES, enabled=True)
    with pytest.raises(ValueError, match='inherited control'):
        VirtualAuxiliaryADC({CON0: 0x40, CON3: NATIVE_CON3}, raw_samples=REVIEW_CODES,
                            enabled=True, timing_snapshot=lambda: None)


def test_raw_configuration_is_copied_and_snapshots_cannot_change_input_codes():
    supplied = dict(REVIEW_CODES)
    model, now, tdma, events, irqs = fixture(raw_samples=supplied)
    expected_hash = model.snapshot()['virtual_adc']['input_config_sha256']
    supplied[6] = 0
    state = model.snapshot()['virtual_adc']
    state['configured_raw_samples'][0] = 0
    request(model)
    complete(model, now, tdma)
    assert model.read_override(BASE + 0x28, 2) == 684 and model.read_override(BASE + 0x10, 2) == 294
    assert model.snapshot()['virtual_adc']['input_config_sha256'] == expected_hash


@pytest.mark.parametrize('samples', [REVIEW_CODES, {6: 0, 0: 1023}, {6: 1023, 0: 0}])
def test_only_the_actual_event_publishes_exact_configured_codes_and_clears_native_syn(samples):
    model, now, tdma, events, irqs = fixture(raw_samples=samples)
    request(model)
    for address in (BASE + 0x10, BASE + 0x28):
        with pytest.raises(Trap, match='analog sample'):
            model.read_override(address, 2)
    now[0] = 9675 * 32 - 1
    assert model.read_override(CON0, 2) == 0x41
    assert model.backing[CON0] == 0x41
    now[0] += 1
    assert model.read_override(CON0, 2) == 0
    assert [model.read_override(address, 2) for address in (CON1, CON2, CON3)] == [0, 0, NATIVE_CON3]
    assert model.read_override(BASE + 0x10, 2) == samples[0]
    assert model.read_override(BASE + 0x28, 2) == samples[6]
    state = model.snapshot()['virtual_adc']
    assert state['complete'] and state['provenance_verified'] and state['completion_event']['total_qbits'] == 9675
    assert state['counts']['completed_epochs'] == state['counts']['verified_epochs'] == 1
    assert state['counts']['published_samples'] == 2
    assert model.backing[0x10000] == 0xBEEF and not irqs
    assert all(address not in model.backing for address in SAMPLE_ADDRESSES)


def test_genuine_event0_does_not_publish_or_clear_timer_channel_selection():
    model, now, tdma, events, irqs = fixture()
    # Rewind is prohibited, so use a later frame's event0 with a new epoch.
    request(model)
    complete(model, now, tdma)
    now[0] += 100
    request(model)
    now[0] = (10000 + 2323) * 32
    assert model.read_override(CON0, 2) == 0x41
    assert not model.snapshot()['virtual_adc']['complete']
    with pytest.raises(Trap, match='analog sample'):
        model.read_override(BASE + 0x28, 2)


def test_next_native_request_invalidates_prior_samples_and_needs_another_real_trigger():
    model, now, tdma, events, irqs = fixture()
    request(model)
    complete(model, now, tdma)
    first_event = model.snapshot()['virtual_adc']['completion_event']
    assert model.read_override(BASE + 0x28, 2) == 684
    now[0] += 100
    request(model)
    second_epoch = model.snapshot()['virtual_adc']
    assert second_epoch['request_epoch'] == 2 and not second_epoch['complete']
    assert second_epoch['available_channels'] == []
    with pytest.raises(Trap, match='analog sample'):
        model.read_override(BASE + 0x28, 2)
    now[0] = 14675 * 32 - 1
    assert model.read_override(CON0, 2) == 0x41
    now[0] += 1
    assert model.read_override(CON0, 2) == 0
    assert model.read_override(BASE + 0x28, 2) == 684
    state = model.snapshot()['virtual_adc']
    assert state['completion_event']['epoch_id'] == 2
    assert state['completion_event']['total_qbits'] > first_event['total_qbits']
    assert state['counts']['request_epochs'] == state['counts']['completed_epochs'] == 2
    assert state['counts']['published_samples'] == 4


def test_unselected_later_events_do_not_republish_an_old_conversion():
    model, now, tdma, events, irqs = fixture()
    request(model)
    complete(model, now, tdma)
    first = dict(model.snapshot()['virtual_adc']['completion_event'])
    now[0] = 14675 * 32
    tdma.advance()
    assert model.read_override(BASE + 0x28, 2) == 684
    state = model.snapshot()['virtual_adc']
    assert state['completion_event'] == first and state['counts']['completed_epochs'] == 1
    assert state['counts']['published_samples'] == 2 and state['counts']['unselected_event1_notifications'] == 1


def test_prior_trigger_replay_cannot_satisfy_a_new_request_epoch():
    model, now, tdma, events, irqs = fixture()
    request(model)
    complete(model, now, tdma)
    previous = next(record for record in reversed(events) if record.get('kind') == 'auxadc_timing_request' and record['index'] == 1)
    now[0] += 100
    request(model)
    with pytest.raises(Trap, match='fresh actual'):
        model.observe_tdma_event(previous)
    with pytest.raises(Trap):
        model.read_override(BASE + 0x28, 2)
    assert not model.snapshot()['virtual_adc']['complete']


def test_a_missing_or_forged_future_event_cannot_expose_configured_input_codes():
    model, now, tdma, events, irqs = fixture(notify=False)
    request(model)
    now[0] = 9675 * 32
    with pytest.raises(Trap, match='missing or extra'):
        model.read_override(BASE + 0x28, 2)
    assert not model.snapshot()['virtual_adc']['complete']
    model, now, tdma, events, irqs = fixture()
    request(model)
    model.observe_tdma_event(dict(kind='auxadc_timing_request', index=1,
        total_qbits=9675, counter=4675, instruction=9675 * 32))
    with pytest.raises(Trap, match='missing or extra'):
        model.read_override(BASE + 0x28, 2)
    assert not model.snapshot()['virtual_adc']['provenance_verified']


def test_a_wrong_comparator_notification_cannot_balance_a_lost_real_event_count():
    model, now, tdma, events, irqs = fixture(notify=False)
    request(model)
    with pytest.raises(Trap, match='fresh actual matching'):
        model.observe_tdma_event(dict(kind='auxadc_timing_request', index=1,
            total_qbits=9000, counter=4000, instruction=9000 * 32))
    assert model.backing[CON0] == 0x41  # No early virtual publication or AUTOCLR.
    now[0] = 9675 * 32
    tdma.advance()  # Actual event count advances despite its deliberately dropped callback.
    with pytest.raises(Trap):
        model.read_override(BASE + 0x28, 2)
    assert model.snapshot()['virtual_adc']['counts']['completed_epochs'] == 0


@pytest.mark.parametrize('channel', [1, 2, 3, 4, 5, 7])
def test_unknown_channels_remain_diagnostic_even_after_virtual_completion(channel):
    model, now, tdma, events, irqs = fixture()
    if channel < 7:
        with pytest.raises(Trap, match='only for channels0 and6'):
            model.write_override(CON0, 2, 1 << channel)
        assert model.backing[CON0] == 0
    request(model)
    complete(model, now, tdma)
    with pytest.raises(Trap, match='no selected explicit virtual input'):
        model.read_override(BASE + 0x10 + channel * 4, 2)


def test_unselected_supported_channel_cannot_reuse_a_configured_or_prior_epoch_sample():
    model, now, tdma, events, irqs = fixture()
    request(model, 0x40)
    complete(model, now, tdma)
    with pytest.raises(Trap, match='no selected explicit virtual input'):
        model.read_override(BASE + 0x10, 2)
    assert model.read_override(BASE + 0x28, 2) == 684


@pytest.mark.parametrize('width', [1, 4, 8, True, None])
def test_virtual_control_and_sample_widths_remain_exact(width):
    model, now, tdma, events, irqs = fixture()
    request(model)
    complete(model, now, tdma)
    for address in (CON0, CON3, BASE + 0x10, BASE + 0x28):
        with pytest.raises(Trap, match='exact halfword'):
            model.read_override(address, width)
        with pytest.raises(Trap, match='exact halfword'):
            model.write_override(address, width, 0)


def test_sample_registers_stay_read_only_and_no_unmodeled_control_starts_are_enabled():
    model, now, tdma, events, irqs = fixture()
    request(model)
    complete(model, now, tdma)
    for address in SAMPLE_ADDRESSES:
        with pytest.raises(Trap, match='read-only'):
            model.write_override(address, 2, 0)
    for address, value in ((CON1, 1), (CON2, 1), (CON3, 0x8000)):
        with pytest.raises(Trap):
            model.write_override(address, 2, value)
    assert model.snapshot()['virtual_adc']['counts']['completed_epochs'] == 1


@pytest.mark.parametrize('failure', ['CON0', 'CON1', 'CON2', 'CON3', 'count'])
def test_completed_values_cannot_escape_after_configuration_or_event_provenance_changes(failure):
    model, now, tdma, events, irqs = fixture()
    request(model)
    complete(model, now, tdma)
    if failure == 'count':
        tdma.aux_event_counts[1] += 1
    else:
        model.backing[dict(CON0=CON0, CON1=CON1, CON2=CON2, CON3=CON3)[failure]] ^= 1
    with pytest.raises(Trap):
        model.read_override(BASE + 0x28, 2)


@pytest.mark.parametrize('channel,expected', [(6, 684), (0, 294)])
def test_unchanged_native_poll_and_data_consumer_read_only_after_genuine_virtual_completion(channel, expected):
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
    cpu.reg_write(arm.UC_ARM_REG_R0, channel)
    model, now, tdma, events, irqs = fixture()
    request(model)
    complete(model, now, tdma)
    reads, writes = [], []
    def read(cpu, access, address, width, value, user):
        if model.owns(address):
            result = model.read_override(address, width, pc=cpu.reg_read(arm.UC_ARM_REG_PC))
            reads.append((cpu.reg_read(arm.UC_ARM_REG_PC), address, width, result))
            cpu.mem_write(address, struct.pack('<H', result))
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, width, value, user: writes.append((address, width, value)))
    cpu.emu_start(0x08108C21, 0x08108C46, count=20)
    assert reads == [(0x08108C3A, CON0, 2, 0), (0x08108C44, BASE + 0x10 + 4 * channel, 2, expected)]
    assert cpu.reg_read(arm.UC_ARM_REG_R7) == expected
    assert not writes and not irqs and model.backing[0x10000] == 0xBEEF
