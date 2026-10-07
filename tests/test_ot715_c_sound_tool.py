"""The native C tracer separates cue PCM, completion and genuine cancellation."""
import importlib
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    return importlib.import_module('trace_ot715_c_sound')


def test_immediate_alternate_key_and_later_generated_tone_are_separate(tool):
    assert tool.request_domain(dict(name='key_request', regs=[1])) == '1709 alternate C cue'
    assert tool.request_domain(dict(name='key_request', regs=[0])) == '1708 ordinary key'
    assert tool.request_domain(dict(name='generated1907_request', regs=[44])) == 'separate generated1907 selector domain'
    assert tool.request_domain(dict(name='long_contact', regs=[16])) is None


def test_low_ram_probe_proof_comes_from_original_relocation_not_initial_zero(tool):
    image = bytearray(0x510000)
    pc = 0x6022
    image[pc+0x507188:pc+0x507188+8] = b'original'
    assert tool.original_probe(image, pc) == b'original'


def test_terminal_payload_has_fourteen_bytes_and_separate_native_trailer(tool):
    from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS
    data = CUE_PACKED_PARAMETERS + bytes(6)
    packet = (0x093C, *struct.unpack('<7H', data), 0x0400)
    assert tool.terminal_data(packet) == data
    for malformed in (packet[:-1], packet[:-1]+(0,), (0x093D,)+packet[1:],
                      (0x093C, True)+packet[2:]):
        with pytest.raises(ValueError, match='bounded key DATA'):
            tool.terminal_data(malformed)


@pytest.mark.parametrize('counter', ['replies', 'acknowledgements', 'stops', 'releases'])
def test_trace_pass_requires_each_native_terminal_stage(tool, counter):
    from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS
    stream = dict(pinned_source=CUE_PACKED_PARAMETERS.hex(), audio_data=CUE_PACKED_PARAMETERS.hex(),
                  playback_ticks=139, rendered=True, replies=1, acknowledgements=1,
                  starts=1, phase='idle', stops=1, releases=1, cleanup={'completions': 1})
    host = dict(frames_written=2999, recent=[dict(channel='ot715-key-cue', frames=2999,
                                                sample_rate=22050, wav_start_frame=0)])
    assert all(tool.cue_checks(stream, host, 0).values())
    stream[counter] = 0
    assert not all(tool.cue_checks(stream, host, 0).values())


def test_file_or_startup_pcm_cannot_satisfy_missing_cue_pcm(tool):
    from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS
    stream = dict(pinned_source=CUE_PACKED_PARAMETERS.hex(), audio_data=CUE_PACKED_PARAMETERS.hex(),
                  playback_ticks=139, rendered=True, replies=1, acknowledgements=1,
                  starts=1, phase='idle', stops=1, releases=1, cleanup={'completions': 1})
    host = dict(frames_written=70293, recent=[
        dict(channel='ot715-key-cue', frames=2999, sample_rate=22050, wav_start_frame=0),
        dict(channel='ot715-startup', frames=67294, sample_rate=22050, wav_start_frame=2999)])
    assert not tool.cue_checks(stream, host, 2999)['rendered_frames']
    host['recent'].append(dict(channel='ot715-key-cue', frames=2999,
                               sample_rate=22050, wav_start_frame=70293))
    assert all(tool.cue_checks(stream, host, 2999).values())


def test_cancelled_pcm_is_not_claimed_as_natural_b7_completion(tool):
    from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS
    stream = dict(pinned_source=CUE_PACKED_PARAMETERS.hex(), audio_data=CUE_PACKED_PARAMETERS.hex(),
                  playback_ticks=139, rendered=True, replies=0, acknowledgements=0,
                  starts=1, phase='idle', stops=1, releases=1, cleanup={'completions': 1},
                  audio_epoch=100, audio_cancelled=True, cancelled=1)
    host = dict(frames_written=2999, recent=[dict(channel='ot715-key-cue', frames=2999,
                                                sample_rate=22050, wav_start_frame=0)])
    checks = tool.cue_checks(stream, host, 0)
    assert all(checks.values()) and 'native_b7' not in checks and 'native_ack' not in checks
    events = [dict(name='key_cancel_callback', emulated_time=120,
                   key_stream={'pinned_source': CUE_PACKED_PARAMETERS.hex()})]
    result = tool.cue_lifecycle(stream, host, 0, events)
    assert result['outcome'] == 'cancelled_after_data'
    assert result['target_sound_observed'] and result['protocol_progress']
    assert not result['natural_completion']
    assert result['native_cancel_elapsed_ticks'] == 20
    assert result['submitted_duration_ms'] > result['native_cancel_elapsed_ms']
    stream['releases'] = 0
    assert not tool.cue_lifecycle(stream, host, 0, events)['protocol_progress']


def test_cancel_before_data_reports_protocol_progress_without_target_sound(tool):
    stream = dict(audio_data='', rendered=False, replies=0, acknowledgements=0,
                  starts=0, phase='idle', stops=0, releases=0, cleanup={'completions': 0},
                  prestart_cancellations=1, prestart_releases=1)
    result = tool.cue_lifecycle(stream, dict(frames_written=67294, recent=[]), 67294, [])
    assert result['outcome'] == 'cancelled_before_data'
    assert result['protocol_progress'] and not result['target_sound_observed']
    assert not result['natural_completion'] and result['submitted_frames'] == 0


def test_earlier_key_completion_cannot_finish_current_cue(tool):
    stream = dict(starts=2, phase='reply', replies=1, acknowledgements=1,
                  stops=1, releases=1, cleanup={'completions': 1})
    checks = tool.cue_terminal_checks(stream)
    assert not checks['native_b7'] and not checks['native_ack']
    assert not checks['native_stop'] and not checks['native_cleanup']
    assert not checks['native_idle']
    stream.update(phase='idle', replies=2, acknowledgements=2, stops=2, releases=2,
                  cleanup={'completions': 2})
    assert all(tool.cue_terminal_checks(stream).values())


def test_repeat_keeps_contact_down_until_the_new_cue_retires(tool):
    from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS
    key = SimpleNamespace(packed=1, last_selector=1)
    stream = SimpleNamespace(source=CUE_PACKED_PARAMETERS, row_generation=1, releases=1,
        starts=1, cleanup=SimpleNamespace(completions=1), prestart_releases=0)
    released = []
    machine = SimpleNamespace(time=10, factory_fallback=SimpleNamespace(key_sound_resources=key),
        dsp_mailbox=SimpleNamespace(guard=SimpleNamespace(key_sound_stream=stream)))
    machine.keypad = SimpleNamespace(press=lambda name: True,
                                     release=lambda name: released.append(machine.time))
    run = SimpleNamespace(machine=machine, events=[], requests=[], contacts=[],
                          args=SimpleNamespace(hold_quanta=10, tail_quanta=1,
                                               release_on_cue_retirement=True))
    def until(predicate, label):
        run.events.append(dict(name='ui_key', logical=16, event_id=0x1681, flags=8))
        assert predicate()
    def advance():
        machine.time += 1
        if machine.time == 11:
            key.packed = 2
        elif machine.time == 12:
            stream.row_generation = stream.starts = 2
        elif machine.time == 13:
            stream.releases = stream.cleanup.completions = 2
    run.until, run.advance = until, advance
    tool.Capture.held_c(run)
    assert released == [13]  # The completed earlier cue cannot release this contact.
    assert run.contacts[0]['released_at'] == 13 and machine.time == 14


def test_full_hold_budget_survives_native_prestart_retirement(tool):
    key = SimpleNamespace(packed=0, last_selector=None)
    stream = SimpleNamespace(row_generation=0, prestart_releases=0)
    stream.cleanup = SimpleNamespace(completions=0)
    released = []
    machine = SimpleNamespace(time=10, factory_fallback=SimpleNamespace(key_sound_resources=key),
        dsp_mailbox=SimpleNamespace(guard=SimpleNamespace(key_sound_stream=stream)))
    machine.keypad = SimpleNamespace(press=lambda name: True,
                                     release=lambda name: released.append(machine.time))
    run = SimpleNamespace(machine=machine, events=[], requests=[], contacts=[],
                          args=SimpleNamespace(hold_quanta=6, tail_quanta=1))
    def until(predicate, label):
        run.events.append(dict(name='ui_key', logical=16, event_id=0x1681, flags=8))
        assert predicate()
    def advance():
        machine.time += 1
        key.packed, key.last_selector = 1, 1
        stream.row_generation = stream.prestart_releases = 1
    run.until, run.advance = until, advance
    tool.Capture.held_c(run)
    assert released == [16] and machine.time == 17
    assert not run.contacts[0]['release_on_cue_retirement']
    parsed = tool.parser().parse_args(['external.dat', '--output', 'ignored'])
    assert not parsed.release_on_cue_retirement


def test_full_hold_releases_physical_contact_when_native_advance_traps(tool):
    key = SimpleNamespace(packed=0, last_selector=None)
    stream = SimpleNamespace(cleanup=SimpleNamespace(completions=0), prestart_releases=0)
    released = []
    machine = SimpleNamespace(time=10, factory_fallback=SimpleNamespace(key_sound_resources=key),
        dsp_mailbox=SimpleNamespace(guard=SimpleNamespace(key_sound_stream=stream)))
    machine.keypad = SimpleNamespace(press=lambda name: True,
                                     release=lambda name: released.append(machine.time))
    run = SimpleNamespace(machine=machine, events=[], requests=[], contacts=[],
                          args=SimpleNamespace(hold_quanta=6, tail_quanta=1))
    def until(predicate, label):
        run.events.append(dict(name='ui_key', logical=16, event_id=0x1681, flags=8))
        assert predicate()
    def advance():
        machine.time += 1
        raise RuntimeError('native boundary')
    run.until, run.advance = until, advance
    with pytest.raises(RuntimeError, match='native boundary'):
        tool.Capture.held_c(run)
    assert released == [11] and run.contacts[0]['released_at'] == 11


@pytest.mark.parametrize('proof', [True, False, None, 1])
def test_powered_off_is_normal_only_with_the_native_terminal_guard(tool, monkeypatch, proof):
    run = object.__new__(tool.Capture)
    run.machine = SimpleNamespace(dsp_mailbox=SimpleNamespace(
        guard=SimpleNamespace(shutdown=SimpleNamespace(powered_off=proof))))
    def stopped(self, quanta=1):
        raise RuntimeError('Original firmware stopped: powered_off')
    monkeypatch.setattr(tool.Run, 'advance', stopped)
    expected = tool.NativePowerOff if proof is True else RuntimeError
    with pytest.raises(expected) as raised:
        run.advance()
    assert type(raised.value) is expected


def test_unrelated_native_stop_is_not_hidden_by_terminal_flag(tool, monkeypatch):
    run = object.__new__(tool.Capture)
    run.machine = SimpleNamespace(dsp_mailbox=SimpleNamespace(
        guard=SimpleNamespace(shutdown=SimpleNamespace(powered_off=True))))
    def stopped(self, quanta=1):
        raise RuntimeError('Original firmware stopped: other boundary')
    monkeypatch.setattr(tool.Run, 'advance', stopped)
    with pytest.raises(RuntimeError, match='other boundary') as raised:
        run.advance()
    assert type(raised.value) is RuntimeError


def test_repeat_requires_both_current_cues_to_complete_naturally(tool):
    first = dict(checks={'pcm': True}, lifecycle={'natural_completion': True})
    second = dict(checks={'pcm': True}, lifecycle={'natural_completion': True})
    assert tool.cue_cases_pass([first, second], 2)
    first['checks']['pcm'] = False
    assert not tool.cue_cases_pass([first, second], 2)
    first['checks']['pcm'] = True
    first['lifecycle']['natural_completion'] = False
    assert not tool.cue_cases_pass([first, second], 2)
    assert tool.cue_cases_pass([first], 1)  # Single cancelled playback is reported separately.


@pytest.mark.parametrize('arguments', [('--repeat', '0'), ('--repeat', '3'),
                                      ('--repeat', '2', '--context', 'home')])
def test_repeat_limits_reject_before_opening_firmware(tool, tmp_path, arguments):
    with pytest.raises(SystemExit, match='Repeat'):
        tool.main([str(tmp_path/'absent.dat'), '--output', str(tmp_path/'out'), *arguments])
    assert not (tmp_path/'out').exists()


def test_invalid_budget_rejects_before_opening_any_external_firmware(tool, tmp_path):
    with pytest.raises(SystemExit, match='bounded positive'):
        tool.main([str(tmp_path/'absent.dat'), '--output', str(tmp_path/'out'), '--max-quanta', '0'])
    assert not (tmp_path/'out').exists()
