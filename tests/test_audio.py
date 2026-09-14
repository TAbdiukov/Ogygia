"""Audio signal, capture, transition, and actual SDL mixer regressions."""
from array import array
import math
import sys
from types import SimpleNamespace
import wave

import pytest

from w5200.audio import HostAudio, synthesize_tone


def samples(pcm):
    result = array('h')
    result.frombytes(pcm)
    if sys.byteorder != 'little':
        result.byteswap()
    return result


def magnitude(values, frequency, rate):
    real = sum(value * math.cos(2 * math.pi * frequency * index / rate) for index, value in enumerate(values))
    imag = sum(value * math.sin(2 * math.pi * frequency * index / rate) for index, value in enumerate(values))
    return math.hypot(real, imag) / len(values)


@pytest.fixture
def audio_factory(tmp_path):
    instances = []
    events = []
    def make(**options):
        config = dict(playback=False, **options)
        instance = HostAudio(config, lambda category, event, **fields: events.append((category, event, fields)), tmp_path / str(len(instances)))
        instances.append(instance)
        return instance
    make.events = events
    yield make
    for instance in instances:
        instance.close()


def test_sine_wave_frequency_duration_volume_and_click_free_endpoints():
    rate = 22050
    signal = samples(synthesize_tone([1000], 200, rate, 0.25))
    assert len(signal) == 4410
    assert signal[0] == signal[-1] == 0
    assert 8100 < max(signal) <= 8192
    assert magnitude(signal, 1000, rate) > 3900
    assert magnitude(signal, 1000, rate) > 50 * magnitude(signal, 1300, rate)


def test_two_frequency_tone_preserves_both_components_without_clipping():
    rate = 24000
    signal = samples(synthesize_tone([697, 1209], 250, rate, 1.0))
    assert max(abs(value) for value in signal) <= 32767
    assert magnitude(signal, 697, rate) > 7000
    assert magnitude(signal, 1209, rate) > 7000
    assert magnitude(signal, 900, rate) < 100


def test_key_down_only_repeat_suppressed_and_wav_readable(audio_factory):
    audio = audio_factory()
    assert audio.key(6, 1)
    assert not audio.key(6, 1)
    assert not audio.key(6, 0)
    assert audio.key(6, 1)
    assert not audio.key(6, 0)
    audio.close()
    with wave.open(str(audio.wav_path), 'rb') as captured:
        assert (captured.getnchannels(), captured.getsampwidth(), captured.getframerate()) == (1, 2, 22050)
        assert captured.getnframes() == 2 * round(22050 * 0.045)
        signal = samples(captured.readframes(captured.getnframes()))
    assert any(signal)
    assert audio.snapshot()['counts']['host_keyclick'] == 2
    assert audio.snapshot()['counts']['repeat_ignored'] == 1
    assert audio.snapshot()['pressed'] == []


def test_fallback_can_be_disabled_without_disabling_firmware_pcm(audio_factory):
    audio = audio_factory(keyclick_fallback=False)
    assert not audio.key(6, 1)
    assert audio.firmware_tone([800], 60, channel=4, level=0.5)
    assert audio.snapshot()['counts'] == {'firmware_tone': 1}


@pytest.mark.parametrize('options', [{'enabled': False}, {'volume': 0.0}])
def test_master_mute_creates_no_pcm_or_device(audio_factory, options):
    audio = audio_factory(**options)
    assert not audio.key(6, 1)
    assert not audio.firmware_tone([800], 60)
    assert audio.snapshot()['wav_path'] is None
    assert not audio.wav_path.exists()
    assert audio.snapshot()['backend'] == 'headless'


def test_accessory_transitions_do_not_generate_host_click(audio_factory):
    audio = audio_factory()
    for code in (250, 251, 252, 253):
        assert not audio.key(code, 1)
        assert not audio.key(code, 0)
    assert not audio.wav_path.exists()


def test_decoded_pcm_resamples_and_applies_master_and_firmware_volume(audio_factory):
    audio = audio_factory(volume=0.5)
    pcm = synthesize_tone([400], 100, 8000, 0.8)
    assert audio.firmware_pcm(pcm, 8000, channel=2, level=0.25)
    audio.close()
    with wave.open(str(audio.wav_path), 'rb') as captured:
        assert captured.getnframes() == 2205
        signal = samples(captured.readframes(2205))
    assert 3200 < max(signal) < 3300
    assert magnitude(signal, 400, 22050) > 1500
    assert magnitude(signal, 900, 22050) < 20


def test_firmware_stop_is_not_mistaken_for_a_tone_or_successful_hle(audio_factory):
    audio = audio_factory()
    assert audio.firmware_request(4, 2, format_id=11, data_pointer=0) is None
    assert audio.snapshot()['counts'] == {'firmware_requests': 1}
    assert not audio.wav_path.exists()
    assert audio.firmware_request(4, 1, format_id=2, data_pointer=0x08100000) is None
    assert audio.snapshot()['counts']['firmware_starts'] == 1
    assert audio.snapshot()['counts'].get('undecoded_requests', 0) == 0
    audio.firmware_request(4, 8, format_id=2)
    assert audio.snapshot()['counts']['undecoded_requests'] == 1
    assert not audio.wav_path.exists()
    assert any(event == 'firmware_command_unsupported' for _, event, _ in audio_factory.events)


def test_playback_failure_preserves_wav_and_guest_progress(audio_factory, monkeypatch):
    class BrokenMixer:
        def get_init(self): return None
        def init(self, **options): raise RuntimeError('device deliberately unavailable')
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=BrokenMixer()))
    # Explicit construction because playback must differ from fixture default.
    audio = audio_factory()
    audio.config['playback'] = True
    assert audio.key(6, 1)
    assert audio.snapshot()['backend'] == 'unavailable'
    assert audio.snapshot()['errors'][0]['stage'] == 'playback'
    assert audio.snapshot()['frames_written'] > 0
    audio.key(6, 0)
    assert audio.key(6, 1)
    assert len(audio.snapshot()['errors']) == 1


def test_actual_sdl_device_accepts_pcm_and_plays_asynchronously(audio_factory, monkeypatch):
    import pygame
    pygame.mixer.quit()
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    audio = audio_factory()
    audio.config['playback'] = True
    assert audio.key(6, 1)
    assert audio.snapshot()['backend'] == 'pygame.mixer'
    assert audio.snapshot()['driver'] == 'dummy'
    assert audio.snapshot()['counts']['played'] == 1
    assert pygame.mixer.get_init() == (22050, -16, 1)
    assert pygame.mixer.get_busy()
    audio.close()
    assert pygame.mixer.get_init() is None


def test_existing_stereo_ui_mixer_is_reused_and_not_closed(audio_factory, monkeypatch):
    import pygame
    pygame.mixer.quit()
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    pygame.mixer.init(frequency=44100, size=-16, channels=2, allowedchanges=0)
    try:
        audio = audio_factory()
        audio.config['playback'] = True
        assert audio.key(6, 1)
        assert audio.snapshot()['counts']['played'] == 1
        assert pygame.mixer.get_init() == (44100, -16, 2)
        audio.close()
        assert pygame.mixer.get_init() == (44100, -16, 2)
    finally:
        pygame.mixer.quit()


@pytest.mark.parametrize('frequencies,duration,rate,volume', [
    ([], 40, 22050, 0.25), ([12000], 40, 22050, 0.25),
    ([float('nan')], 40, 22050, 0.25), ([1000], -1, 22050, 0.25),
    ([1000], 5001, 22050, 0.25), ([1000], 40, 7999, 0.25),
    ([1000], 40, 22050, 1.1), ([1000], 40, 22050, float('nan')),
])
def test_invalid_signal_requests_rejected(frequencies, duration, rate, volume):
    with pytest.raises(ValueError):
        synthesize_tone(frequencies, duration, rate, volume)


def test_partial_pcm_sample_rejected(audio_factory):
    with pytest.raises(ValueError):
        audio_factory().firmware_pcm(b'\x00', 8000)

def _smaf_fixture(encoded=b'\x00\x08\x77', *, params=0x11, wave_id=1, sequence=None):
    def chunk(tag, payload):
        return tag + len(payload).to_bytes(4, 'big') + payload
    if sequence is None:
        sequence = bytes([0, wave_id, 5, 5, 255, 0, 0, 0, 0, 0])
    track = bytes([0, 0, params, 0, 2, 2]) + chunk(b'Atsq', sequence) + chunk(b'Awa' + bytes([wave_id]), encoded)
    body = chunk(b'CNTI', bytes(5)) + chunk(b'ATR\x00', track) + bytes(2)
    return b'MMMD' + len(body).to_bytes(4, 'big') + body


def test_yamaha_adpcm_known_predictor_and_adaptation_vectors():
    from w5200.audio import decode_yamaha_adpcm
    assert list(samples(decode_yamaha_adpcm(b'\x00\x08'))) == [15, 30, 15, 30]
    assert list(samples(decode_yamaha_adpcm(b'\x77'))) == [238, 808]
    clipped = samples(decode_yamaha_adpcm(bytes([0xFF]) * 100))
    assert min(clipped) == -32768
    assert clipped[-1] == -32768


def test_smaf_single_wave_decodes_declared_rate_and_referenced_wave():
    from w5200.audio import decode_smaf_wave
    pcm, rate, metadata = decode_smaf_wave(_smaf_fixture())
    assert rate == 8000
    assert list(samples(pcm)) == [15, 30, 15, 30, 268, 838]
    assert metadata['wave_id'] == 1
    assert metadata['encoded_bytes'] == 3


def test_smaf_wave_reaches_wav_capture(audio_factory):
    audio = audio_factory(keyclick_fallback=False)
    assert audio.firmware_smaf(_smaf_fixture(b'\x77' * 100), channel=4, level=0.2)
    assert audio.snapshot()['counts'] == {'smaf_waves': 1, 'firmware_pcm': 1}
    assert audio.snapshot()['frames_written'] == round(200 * 22050 / 8000)
    assert not audio.snapshot()['errors']


@pytest.mark.parametrize('data', [
    b'MMMD',
    _smaf_fixture()[:-1],
    _smaf_fixture(params=0x91),
    _smaf_fixture(params=0x21),
    _smaf_fixture(sequence=bytes([0, 2, 5, 5, 255, 0, 0, 0, 0, 0])),
    _smaf_fixture(sequence=bytes([0, 1, 5, 5, 255, 1, 0, 0, 0, 0])),
])
def test_smaf_unsupported_or_malformed_assets_are_rejected(data):
    from w5200.audio import decode_smaf_wave
    with pytest.raises(ValueError):
        decode_smaf_wave(data)

def test_original_firmware_selects_decodable_audio_without_key_fallback(tmp_path):
    """External-firmware regression: asset choice stays inside guest execution."""
    import os
    from pathlib import Path
    from w5200.config import load_config
    from w5200.machine import Machine
    from w5200.trace import Trace
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    assert Path(firmware).is_file()
    config = load_config()
    config['audio'].update(playback=False, keyclick_fallback=False)
    config['nvram'].update(path=None, fresh=True)
    trace = Trace(tmp_path, 'audio,lcd')
    machine = None
    try:
        machine = Machine(firmware, config, trace, stop_at='nonblank_frame')
        assert machine.run(400) == 'nonblank_frame'
        audio = machine.audio.snapshot()
        assert audio['counts']['smaf_waves'] >= 1
        assert audio['counts']['firmware_pcm'] >= 1
        assert audio['counts'].get('host_keyclick', 0) == 0
        assert not audio['errors']
        assert audio['frames_written'] > 0
        machine.audio.close()
        with wave.open(audio['wav_path'], 'rb') as captured:
            assert captured.getframerate() == config['audio']['sample_rate']
            signal = samples(captured.readframes(captured.getnframes()))
            assert any(signal)
    finally:
        if machine is not None:
            machine.audio.close()
        trace.close()


def _score_sink_fixture():
    from w5200.smaf_score import SmafNote, SmafScore
    return SmafScore((SmafNote(1, 0, 0, 100, 69, 127, 0, 0, 127, 127),),
                     (), (), 100, 1)


def test_composer_score_pcm_has_original_pitch_and_firmware_gain(audio_factory):
    audio = audio_factory(volume=0.5, keyclick_fallback=False)
    assert audio.firmware_score(_score_sink_fixture(), channel=4, level=0.5)
    audio.close()
    with wave.open(str(audio.wav_path), 'rb') as captured:
        signal = samples(captured.readframes(captured.getnframes()))
        rate = captured.getframerate()
    assert len(signal) == 2205
    assert magnitude(signal, 440, rate) > 20 * magnitude(signal, 510, rate)
    assert max(abs(value) for value in signal) <= 8192
    assert audio.counts['firmware_score'] == 1 and audio.counts['host_keyclick'] == 0
    assert 'approximate' in audio.recent[-1]['rendering']


@pytest.mark.parametrize('options', [{'enabled': False}, {'volume': 0}])
def test_muted_composer_score_still_records_decoding_without_pcm(audio_factory, options):
    audio = audio_factory(**options)
    assert not audio.firmware_score(_score_sink_fixture())
    assert audio.counts['smaf_scores'] == 1
    assert audio.counts['muted'] == 1
    assert audio.frames_written == 0


def test_composer_output_failure_is_diagnostic_not_a_guest_exception(audio_factory, monkeypatch):
    import w5200.smaf_score
    def unavailable(*args):
        raise RuntimeError('injected host renderer failure')
    monkeypatch.setattr(w5200.smaf_score, 'render_smaf_score', unavailable)
    audio = audio_factory()
    assert not audio.firmware_score(_score_sink_fixture())
    assert audio.errors[-1]['stage'] == 'score_output'
    assert audio.frames_written == 0
