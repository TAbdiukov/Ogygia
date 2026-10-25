"""Acoustic diagnostics must distinguish startup latency and ongoing loss."""
import importlib.util
from pathlib import Path
import struct
import json
from types import SimpleNamespace
import pytest


spec = importlib.util.spec_from_file_location('vox_throughput_tool',
    Path(__file__).resolve().parents[1]/'scripts/measure_ot715_vox_throughput.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def pcm(*values):
    return struct.pack('<'+'h'*len(values), *values)


def test_complete_stream_ignores_initial_callback_padding_and_source_silence():
    chunks = [pcm(0, 0, 11, 12), pcm(0, 0, 0, 0), pcm(31, 32, 0, 0)]
    actual = pcm(*([0]*512))+b''.join(chunks)+pcm(*([0]*512))
    row = tool.continuity(actual, chunks)
    assert row['complete_contiguous']
    assert row['initial_pad_samples'] == 512
    assert row['ongoing_gap_samples'] == 0
    assert row['ongoing_gap_count'] == 0


def test_inserted_silence_is_reported_as_an_ongoing_gap():
    chunks = [pcm(11, 12, 13), pcm(21, 22, 23), pcm(31, 32, 33)]
    actual = chunks[0]+pcm(0, 0)+chunks[1]+chunks[2]
    row = tool.continuity(actual, chunks)
    assert not row['complete_contiguous']
    assert row['ongoing_gap_count'] == 1
    assert row['ongoing_gap_samples'] == 2
    assert row['exact_nonsilent_chunks_found'] == 3


def test_duplicated_or_missing_sound_never_passes_continuity():
    chunks = [pcm(11, 12), pcm(21, 22), pcm(31, 32)]
    assert not tool.continuity(chunks[0]+chunks[0]+b''.join(chunks[1:]), chunks)['complete_contiguous']
    assert not tool.continuity(b''.join(chunks)+chunks[-1], chunks)['complete_contiguous']
    assert not tool.continuity(chunks[0]+chunks[2], chunks)['complete_contiguous']


def test_exact_contract_comparison_reports_state_and_pcm_differences():
    before = dict(guest={'cpu': [1, 2], 'ram_sha256': 'a'}, dsp={'sequence': 7}, raw_pcm_sha256='p')
    after = dict(guest={'cpu': [1, 3], 'ram_sha256': 'a'}, dsp={'sequence': 7}, raw_pcm_sha256='q')
    assert tool.compare_contracts(before, before) == dict(equal=True, changed_fields=[])
    assert tool.compare_contracts(before, after) == dict(equal=False,
        changed_fields=['guest', 'raw_pcm_sha256'])


def test_partial_native_output_is_only_valid_as_a_deterministic_prefix():
    media = dict(accepted_native_frames=3, correct_resource=True, correct_prefix=True,
        correct_sample_rate=True,
        errors=[], output_error=None, cancellations=0, complete_resource=False,
        starts=1, eof=False, phase='controlled')
    assert tool.media_passed(media, complete=False)
    assert not tool.media_passed(media, complete=True)
    media.update(complete_resource=True, eof=True, phase='idle')
    assert tool.media_passed(media, complete=True)
    media['correct_sample_rate'] = False
    assert not tool.media_passed(media, complete=True)
    media['correct_sample_rate'] = True
    media['cancellations'] = 1
    assert not tool.media_passed(media, complete=True)


def test_complete_prebuffering_cannot_mask_a_slow_native_producer():
    rows = [dict(board=0, wall=0, process=0), dict(board=5200, wall=6, process=5)]
    assert not tool.producer_timing(rows, 22050, 512)['keeps_realtime']
    rows[-1].update(wall=3.01, process=1)
    assert tool.producer_timing(rows, 22050, 512)['keeps_realtime']


def test_controlled_clock_supplies_exact_phases_to_the_elapsed_policy():
    from phoneemu.timing import HostTickClock
    clock = tool.PhaseClock()
    elapsed = HostTickClock('5200/3', clock_ns=clock)
    assert elapsed.advance(True) == 0
    assert [elapsed.advance(True) for _ in range(5200)] == [1]*5200
    assert elapsed.elapsed_ns == 3_000_000_000


@pytest.mark.parametrize('field', ['success','validation_passed','source_unchanged','tool_unchanged'])
def test_compare_rejects_failed_or_mutated_measurements(tmp_path, field):
    report = dict(success=True, validation_passed=True, source_unchanged=True,
        tool_unchanged=True, contract={'guest': {'cpu': [1]}})
    report[field] = False
    path = tmp_path/'measurement.json'
    path.write_text(json.dumps(report))
    with pytest.raises(SystemExit) as error:
        tool.main(['compare', str(path), str(path)])
    assert error.value.code == 2


def test_window_mode_requires_realtime_before_opening_inputs():
    with pytest.raises(SystemExit) as error:
        tool.main(['capture', 'unread-firmware.dat', '--checkpoint', 'unread-state.ppst',
            '--output', 'unused-output', '--window'])
    assert error.value.code == 2


@pytest.mark.parametrize('backend', ['dummy', 'offscreen', 'windows'])
def test_window_evidence_rejects_invisible_backends_and_keeps_product_defaults(monkeypatch, backend):
    machine = SimpleNamespace(display=SimpleNamespace(dump_frames=False), keypad=object(), sim_card=object(),
        profile=SimpleNamespace(scale=4, enable_cyberpoint=False))
    calls = []
    window = SimpleNamespace(pg=SimpleNamespace(display=SimpleNamespace(get_driver=lambda: backend)),
        close=lambda: calls.append('close'), set_cyberpoint_enabled=lambda value: calls.append(('hack', value)))

    def create(display, keypad, **kwargs):
        assert display is machine.display and keypad is machine.keypad
        assert kwargs == dict(scale=4, sim=machine.sim_card, host_settings={'native_poll_cache': True})
        return window

    monkeypatch.setattr('ot715.window.OT715Window', create)
    if backend in ('dummy', 'offscreen'):
        with pytest.raises(RuntimeError, match='actual display'):
            tool.open_window(machine, {'native_poll_cache': True})
        assert calls == ['close'] and not machine.display.dump_frames
    else:
        actual, identity = tool.open_window(machine, {'native_poll_cache': True})
        assert actual is window and identity['backend'] == 'windows' and identity['dump_frames']
        assert calls == [('hack', False)] and machine.display.dump_frames


@pytest.mark.parametrize('changed', ['none', 'lcd', 'lcd_hash'])
def test_compare_checks_complete_lcd_observation_contract(tmp_path, capsys, changed):
    before = dict(success=True, validation_passed=True, source_unchanged=True,
        tool_unchanged=True, mode='policy-equivalence', contract={'guest': {'cpu': [1]}},
        lcd_contract={'port_history': [1, 2], 'pixels': 'original'})
    before['contract_sha256'] = tool.digest(tool.canonical(before['contract']))
    before['lcd_contract_sha256'] = tool.digest(tool.canonical(before['lcd_contract']))
    after = json.loads(json.dumps(before))
    if changed != 'none':
        after['lcd_contract']['pixels'] = 'changed'
        if changed == 'lcd':
            after['lcd_contract_sha256'] = tool.digest(tool.canonical(after['lcd_contract']))
    paths = [tmp_path/'before.json', tmp_path/'after.json']
    for path, report in zip(paths, (before, after)):
        path.write_text(json.dumps(report))
    if changed == 'lcd_hash':
        with pytest.raises(SystemExit) as error:
            tool.main(['compare', *map(str, paths)])
        assert error.value.code == 2
    else:
        assert tool.main(['compare', *map(str, paths)]) == int(changed == 'lcd')
        result = json.loads(capsys.readouterr().out)
        assert result['equal'] is (changed == 'none')
        assert result['lcd']['changed_fields'] == ([] if changed == 'none' else ['pixels'])


def test_lcd_digest_preserves_original_numeric_register_order_after_json_round_trip():
    original = {'bus': {'registers': {1: 7, 2: 8, 16: 9, 17: 10}, 'widths': {1: 123, 2: 4}},
        'pixels': 'original'}
    decoded = json.loads(json.dumps(original))
    assert tool.lcd_contract_digest(original) == tool.digest(tool.canonical(original))
    assert tool.lcd_contract_digest(decoded) == tool.lcd_contract_digest(original)
    decoded['bus']['registers']['16'] += 1
    assert tool.lcd_contract_digest(decoded) != tool.lcd_contract_digest(original)
