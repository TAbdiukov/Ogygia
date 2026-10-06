"""Complete decoded clips retain one host playback and the existing PCM ABI."""
from array import array
import sys
from types import SimpleNamespace
import wave

import pytest

from phoneemu.audio import HostAudio


def pcm(values):
    samples = array('h', values)
    if sys.byteorder != 'little':
        samples.byteswap()
    return samples.tobytes()


def decoded(data):
    samples = array('h')
    samples.frombytes(data)
    if sys.byteorder != 'little':
        samples.byteswap()
    return list(samples)


@pytest.fixture
def sink(tmp_path):
    output = HostAudio(dict(playback=False, sample_rate=8000, volume=0.5,
                            keyclick_fallback=False), lambda *args, **kwargs: None, tmp_path)
    yield output
    output.close()


def test_complete_long_clip_captures_all_samples_with_common_gain(sink):
    values = [-32768, -16000, 0, 16000, 32767] * 9601  # Slightly more than six seconds.
    assert sink.firmware_pcm_clip(pcm(values), 8000, channel='score', level=0.5)
    sink.close()
    with wave.open(str(sink.wav_path), 'rb') as output:
        assert (output.getnchannels(), output.getsampwidth(), output.getframerate()) == (1, 2, 8000)
        assert output.getnframes() == len(values)
        assert decoded(output.readframes(output.getnframes())) == [round(value * 0.25) for value in values]
    assert sink.counts == {'firmware_pcm': 1}
    assert sink.recent[-1]['frames'] == len(values)
    assert sink.recent[-1]['channel'] == 'score'


def test_short_pcm_contract_still_rejects_long_clip_without_output(sink):
    with pytest.raises(ValueError, match='at most five seconds'):
        sink.firmware_pcm(bytes(8000 * 2 * 6), 8000)
    assert sink.frames_written == 0 and not sink.wav_path.exists()
    assert not sink.counts and not sink.recent


def test_complete_clip_resamples_once_across_the_old_chunk_boundary(sink):
    sink.sample_rate = 22050
    source = [1000] * 8000 * 5 + [-1000] * 8000
    assert sink.firmware_pcm_clip(pcm(source), 8000)
    sink.close()
    with wave.open(str(sink.wav_path), 'rb') as output:
        result = decoded(output.readframes(output.getnframes()))
    assert len(result) == 6 * 22050
    assert result[:5 * 22050 - 3] == [500] * (5 * 22050 - 3)
    assert result[5 * 22050:] == [-500] * 22050
    assert sink.counts['firmware_pcm'] == 1


class Mixer:
    def __init__(self):
        self.initialized = None
        self.sounds = []
        self.channels = []
        self.quit_count = 0

    def get_init(self):
        return self.initialized

    def init(self, **options):
        self.initialized = (options['frequency'], options['size'], options['channels'])

    def get_driver(self):
        return 'fixture'

    def Sound(self, *, file):
        with wave.open(file, 'rb') as output:
            data = output.readframes(output.getnframes())
        sound = SimpleNamespace(data=data, play_count=0)
        channel = SimpleNamespace(stop_count=0, current=sound)

        def stop():
            channel.stop_count += 1
            channel.current = None

        def play():
            sound.play_count += 1
            self.channels.append(channel)
            return channel

        channel.stop = stop
        channel.get_busy = lambda: channel.current is not None
        channel.get_sound = lambda: channel.current
        sound.play = play
        self.sounds.append(sound)
        return sound

    def quit(self):
        self.quit_count += 1
        self.initialized = None


def test_complete_clip_is_one_async_submission_with_native_owned_replacement_and_stop(sink, monkeypatch):
    mixer = Mixer()
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=mixer))
    sink.config['playback'] = True
    first = bytes(8000 * 2 * 9)
    assert sink.firmware_pcm_clip(first, 8000, channel='score')
    assert len(mixer.sounds) == len(mixer.channels) == 1
    assert len(mixer.sounds[0].data) == len(first)
    assert mixer.sounds[0].play_count == 1 and mixer.channels[0].stop_count == 0
    assert sink.firmware_pcm_clip(bytes(8000 * 2 * 6), 8000, channel='score')
    assert len(mixer.sounds) == len(mixer.channels) == 2
    assert mixer.channels[0].stop_count == 1 and mixer.channels[1].stop_count == 0
    sink.stop('score')
    assert mixer.channels[1].stop_count == 1 and not sink.channels
    assert sink.counts['played'] == 2 and sink.counts['firmware_pcm'] == 2
    sink.close()
    assert mixer.quit_count == 1 and mixer.channels[1].stop_count == 1


@pytest.mark.parametrize('options', [{'enabled': False}, {'volume': 0.0}])
def test_long_clip_mute_creates_no_capture_or_mixer(sink, options):
    sink.config.update(options)
    assert not sink.firmware_pcm_clip(bytes(8000 * 2 * 6), 8000)
    assert sink.counts == {'muted': 1}
    assert sink.frames_written == 0 and not sink.wav_path.exists()
    assert sink._mixer is None and not sink.channels


def test_long_clip_output_failure_keeps_complete_capture_and_does_not_raise(sink, monkeypatch):
    class Unavailable:
        def get_init(self):
            return None

        def init(self, **options):
            raise OSError('deliberately unavailable output')

    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=Unavailable()))
    sink.config['playback'] = True
    assert sink.firmware_pcm_clip(bytes(8000 * 2 * 6), 8000)
    assert sink.backend == 'unavailable' and sink.counts['errors'] == 1
    assert sink.errors[-1]['stage'] == 'playback'
    assert sink.frames_written == 8000 * 6


@pytest.mark.parametrize('data,rate,level', [
    (b'\0', 8000, 1.0), (None, 8000, 1.0),
    (b'\0\0', 7999, 1.0), (b'\0\0', 96001, 1.0),
    (b'\0\0', 8000, -0.1), (b'\0\0', 8000, float('nan')),
    (bytes(8000 * 2 * 60 + 2), 8000, 1.0),
], ids=['partial-sample', 'not-pcm', 'low-rate', 'high-rate',
        'negative-level', 'nonfinite-level', 'over-duration'])
def test_long_clip_rejects_invalid_or_unbounded_pcm_before_output(sink, data, rate, level):
    with pytest.raises(ValueError):
        sink.firmware_pcm_clip(data, rate, level=level)
    assert sink.frames_written == 0 and not sink.wav_path.exists()
    assert not sink.counts and sink._mixer is None


def test_closed_sink_does_not_restart_long_clip(sink):
    sink.close()
    assert not sink.firmware_pcm_clip(bytes(8000 * 2 * 6), 8000)
    assert sink.counts == {'muted': 1} and not sink.channels


def test_native_completion_drains_but_retains_ownership_for_explicit_stop(sink, monkeypatch):
    mixer = Mixer()
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=mixer))
    sink.config['playback'] = True
    assert sink.firmware_pcm_clip(bytes(8000 * 2 * 6), 8000, channel='score')
    sink.finish('score')
    assert mixer.channels[0].stop_count == 0 and 'score' in sink.channels
    assert sink.finishing == {'score'}
    sink.stop('score')
    assert mixer.channels[0].stop_count == 1 and not sink.finishing


def test_new_firmware_sound_retires_draining_clip_even_on_another_channel(sink, monkeypatch):
    mixer = Mixer()
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=mixer))
    sink.config['playback'] = True
    sink.firmware_pcm_clip(bytes(16000), 8000, channel='score')
    sink.finish('score')
    sink.firmware_pcm_clip(bytes(16000), 8000, channel='tone')
    assert mixer.channels[0].stop_count == 1 and mixer.channels[1].stop_count == 0
    assert set(sink.channels) == {'tone'} and not sink.finishing
    sink.finish('tone')
    sink.close()
    assert mixer.channels[1].stop_count == 1


def test_actual_sdl_native_completion_does_not_abort_queued_clip(sink, monkeypatch):
    import pygame
    pygame.mixer.quit()
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    sink.config['playback'] = True
    sink.firmware_pcm_clip(bytes(8000 * 2 * 6), 8000, channel='score')
    playing, _ = sink.channels['score']
    sink.finish('score')
    assert playing.get_busy() and sink.finishing == {'score'}
    sink.stop('score')
    assert not playing.get_busy()
    sink.close()
    assert pygame.mixer.get_init() is None


def test_actual_sdl_plays_complete_long_clip_as_one_sound(sink, monkeypatch):
    import pygame
    pygame.mixer.quit()
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    sink.config['playback'] = True
    assert sink.firmware_pcm_clip(bytes(8000 * 2 * 6), 8000, channel='score')
    assert sink.backend == 'pygame.mixer' and sink.counts['played'] == 1
    assert pygame.mixer.get_busy()
    playing, sound = sink.channels['score']
    assert sound.get_length() == pytest.approx(6.0)
    assert playing.get_busy()
    sink.stop('score')
    assert not playing.get_busy() and not sink.channels
