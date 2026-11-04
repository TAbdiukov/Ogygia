"""Actual A-order queued FF; no start reply or physical readback supplied."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.analog_audio_power_request import AnalogAudioPowerRequest, PORT, STORE_PC, FRAME_SP
from ot208.analog_second_keytone_queued_ff import AnalogSecondKeytoneQueuedFFRequest
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from tests import test_ot208_second_keytone_queued_ff as old


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_SECOND_KEYTONE_INITIAL_FF_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine A-order second-tone prezero archive required')
    root = Path(value)
    path = root / 'pre_queued_ff.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '557cd0db6f88e6becf1284c73a3bc36c2d0b854b8e9bc8e260e6076a6bb7406b'
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    return root, Path(firmware), load_unlocked(firmware)[0].data, diagnostic, (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()


@pytest.fixture
def f(evidence):
    root, firmware, image, diagnostic, low, sram = evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        regs=diagnostic['registers']['registers'][:],
        backing={int(k, 16): v for k, v in diagnostic['afe_configuration']['registers'].items()},
        **{name: deepcopy(diagnostic[key]) for name, key in (
            ('keytone', 'virtual_second_keytone_start'), ('low2', 'opaque_second_analog_audio_power_low2_clear'),
            ('wt', 'virtual_second_wt_stop_service'), ('vbi', 'vbi_third_audio_notification'),
            ('fir', 'dsp_third_upsample_fir_copy'), ('med', 'afe_third_med_configuration_cycle'),
            ('operation', 'opaque_third_afe_audio_operation_reassert'), ('afe', 'afe_pending_audio_start'),
            ('zero', 'analog_second_keytone_queued_zero'))})

    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])

    f.read = read
    f.analog = AnalogAudioPowerRequest(image, f.backing, memory_read=read, registers=lambda n: f.regs[n],
        afe_start_snapshot=lambda: f.afe, vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'], enabled=True)
    actual = diagnostic['analog_audio_power_request']
    for field, key in (('_request', 'captured_request'), ('_partial_low2_clear', 'captured_partial_low2_clear'),
        ('_second_queued_zero', 'captured_second_queued_zero'), ('_third_queued_ff', 'captured_third_queued_ff'),
        ('_second_shutdown_low2', 'captured_second_shutdown_low2_clear'),
        ('_second_keytone_zero', 'captured_second_keytone_zero')):
        setattr(f.analog, field, deepcopy(actual[key]))
    assert f.analog.snapshot() == actual
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], analog_power_snapshot=f.analog.snapshot,
        keytone_snapshot=lambda: f.keytone, second_low2_snapshot=lambda: f.low2, second_wt_snapshot=lambda: f.wt,
        third_vbi_snapshot=lambda: f.vbi, third_fir_snapshot=lambda: f.fir, third_med_snapshot=lambda: f.med,
        third_operation_snapshot=lambda: f.operation, afe_start_snapshot=lambda: f.afe,
        zero_snapshot=lambda: f.zero, known_gain_word=lambda: f.backing[0x80500200],
        record_queued_ff=f.analog.record_second_keytone_queued_ff)
    f.owner = AnalogSecondKeytoneQueuedFFRequest(image, **f.kwargs)
    return f


def test_actual_ff_preserves_zero_and_all_original_a_records(f):
    f.owner.enabled = True
    before = old.parents(f), bytes(f.low), bytes(f.sram), f.analog.snapshot()
    assert old.issue(f)
    expected = before[3] | dict(authored_configuration_word=255, mcu_second_keytone_ff_requests=1,
        captured_second_keytone_ff=dict(address=PORT, width=2, value=255, pc=STORE_PC),
        partial_control_word=dict(representative=31, known_mask=31, unknown_mask=0xFFE0))
    assert f.analog.snapshot() == expected
    assert (old.parents(f), bytes(f.low), bytes(f.sram)) == before[:3]
    proof = f.owner.snapshot()['captured_request']['proof']
    assert proof['keytone_request_write_ordinal'] == 53059
    assert proof['keytone_observed_write_count'] == 53086 and proof['known_gain_word'] == 0x44
    assert f.keytone['issued_start_replies'] == 0 and f.keytone['native_sleep_return'] is None


def test_original_native_single_ff_strh_leaves_memory_and_inputs_unchanged(f):
    old.test_native_single_ff_strh_has_no_ram_readback_irq_or_reply_effect(f)


def test_disabled_or_before_zero_delegate(f):
    old.test_default_and_unissued_zero_delegate_without_guest_inspection(f)


def test_later_fullword_reads_and_replayed_outputs_stay_diagnostic(f):
    old.test_replay_readback_and_original_authority_retirement_remain_strict(f)


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=4), dict(value=False),
    dict(value=0), dict(pc=STORE_PC+2), dict(sp=FRAME_SP+4)])
def test_bad_ff_bus_shape_is_atomic(f, changes):
    old.test_exact_ff_bus_shape_is_required_before_publication(f, changes)


@pytest.mark.parametrize('bad', ['fir', 'med', 'operation', 'vbi', 'nested', 'wait-descriptor',
    'zero-request', 'zero-source', 'zero-predecessor', 'old-zero', 'old-ff', 'timer', 'queue',
    'sleep-return', 'spent-second-stop', 'write-cursor'])
def test_exact_a_request_zero_and_current_timer_sources_are_mandatory(f, bad):
    if bad in ('fir', 'med', 'operation', 'vbi'):
        getattr(f, bad)['initial_followup_request']['handle_address'] = True
    elif bad == 'nested':f.vbi['captured_request']['proof'].pop('initial_followup_request')
    elif bad == 'wait-descriptor':f.keytone['initial_followup_request']['native_open_write']['value'] = False
    elif bad == 'zero-request':f.zero['captured_request']['proof']['keytone_request_sha256'] = '0'*64
    elif bad == 'zero-source':f.zero['captured_request']['proof']['source_analog_history_sha256'] = '0'*64
    elif bad == 'zero-predecessor':f.zero['captured_request']['proof']['predecessor_history_sha256'] = '0'*64
    elif bad == 'old-zero':f.analog._second_queued_zero['value'] = 255
    elif bad == 'old-ff':f.analog._third_queued_ff['pc'] += 2
    elif bad == 'timer':f.low[0x280AC+0x84] ^= 4
    elif bad == 'queue':f.low[0x45B7C] = 4
    elif bad == 'sleep-return':f.keytone['native_sleep_return'] = {'synthetic':'late'}
    elif bad == 'spent-second-stop':f.wt['issued_notifications'] = 6
    else:f.keytone['observed_absolute_writes'] = 53058
    f.owner.enabled = True
    before = f.owner.snapshot(), f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap):old.issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot(), f.backing) == before


@pytest.mark.parametrize('gain',[True,0,0x45])
def test_current_gain_word_remains_typed_and_exact(f,gain):
    old.test_authored_gain44_is_fresh_typed_input_to_output_guard(f,gain)


def test_packet_lifetime_ends_before_actual_ff(f):
    f.low[0x12820:0x12844] = bytes(36)
    f.owner.enabled = True
    assert old.issue(f)
