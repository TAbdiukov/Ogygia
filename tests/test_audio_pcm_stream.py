"""PCM frames retain their order across SDL's single queued-Sound slot."""
from array import array
from types import SimpleNamespace
import sys
import wave

import pytest

from phoneemu.audio import HostAudio
from phoneemu.savestates import StateGraph


class Channel:
    def __init__(self, sound):
        self.current, self.queued = sound, None
        self.history, self.stop_count = [sound], 0

    def get_busy(self): return self.current is not None
    def get_sound(self): return self.current
    def get_queue(self): return self.queued

    def queue(self, sound):
        assert self.queued is None
        self.queued = sound

    def advance(self):
        self.current, self.queued = self.queued, None
        if self.current is not None:
            self.history.append(self.current)

    def stop(self):
        self.stop_count += 1
        self.current = self.queued = None


class Mixer:
    def __init__(self):
        self.sounds, self.channels = [], []

    def get_init(self): return (8000, -16, 1)
    def get_driver(self): return 'fixture'

    def Sound(self, *, file):
        with wave.open(file, 'rb') as reader:
            sound = SimpleNamespace(data=reader.readframes(reader.getnframes()))
        def play():
            channel = Channel(sound)
            self.channels.append(channel)
            return channel
        sound.play = play
        self.sounds.append(sound)
        return sound


@pytest.fixture
def sink(tmp_path, monkeypatch):
    mixer = Mixer()
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=mixer))
    output = HostAudio(dict(playback=True, sample_rate=8000, volume=1.0),
                       lambda *args, **kwargs: None, tmp_path)
    yield output, mixer
    output.close()


def frame(value):
    data = array('h', [value] * 160)
    if sys.byteorder != 'little': data.byteswap()
    return data.tobytes()


def append(output, value):
    assert output.firmware_pcm_append(frame(value), 8000, channel='voice')


def test_fifo_preserves_every_frame_and_merges_backlog_without_replacement(sink):
    output, mixer = sink
    for value in (1, 2, 3, 4): append(output, value)
    playing, = mixer.channels
    assert playing.stop_count == 0 and len(mixer.sounds) == 2
    assert output._pcm_streams['voice']['bytes'] == 640
    playing.advance()
    output.service()
    assert playing.get_queue().data == frame(3) + frame(4)
    playing.advance()
    output.service()
    assert b''.join(sound.data for sound in playing.history) == b''.join(frame(i) for i in (1, 2, 3, 4))
    assert output.frames_written == 640 and output.counts['firmware_pcm'] == 4


def test_finish_drains_pending_fifo_then_releases_only_the_completed_owner(sink):
    output, mixer = sink
    for value in (1, 2, 3): append(output, value)
    playing, = mixer.channels
    output.finish('voice')
    assert playing.stop_count == 0 and output.finishing == {'voice'}
    for _ in range(3):
        playing.advance()
        output.service()
    assert playing.stop_count == 0
    assert not output._pcm_streams and not output.channels and not output.finishing
    assert b''.join(sound.data for sound in playing.history) == frame(1) + frame(2) + frame(3)


@pytest.mark.parametrize('promoted', [False, True])
def test_finished_callback_promotion_never_starts_an_overlapping_channel(sink, monkeypatch, promoted):
    output, mixer = sink
    for value in (1, 2, 3): append(output, value)
    playing, = mixer.channels
    if promoted:
        playing.advance()
    # SDL marks the old chunk finished before pygame's callback can move its
    # queued Sound and restart the channel. Both callback boundaries retain a
    # Sound owner while get_busy() is temporarily false.
    with monkeypatch.context() as patch:
        patch.setattr(playing, 'get_busy', lambda: False)
        output.service()
        assert mixer.channels == [playing]
        assert len(mixer.sounds) == 2
        assert output._pcm_streams['voice']['bytes'] == len(frame(3))
        assert playing.stop_count == 0
    if not promoted:
        playing.advance()
    output.service()
    playing.advance()
    assert b''.join(sound.data for sound in playing.history) == frame(1) + frame(2) + frame(3)


@pytest.mark.parametrize('promoted', [False, True])
@pytest.mark.parametrize('replace', [False, True])
def test_stop_and_replacement_cancel_an_owned_callback_promotion(sink, monkeypatch, promoted, replace):
    output, mixer = sink
    append(output, 1)
    append(output, 2)
    playing, = mixer.channels
    if promoted:
        playing.advance()
    monkeypatch.setattr(playing, 'get_busy', lambda: False)
    if replace:
        output.firmware_pcm(frame(9), 8000, channel='voice')
    else:
        output.stop('voice')
    assert playing.stop_count == 1 and not output._pcm_streams
    assert playing.get_sound() is playing.get_queue() is None


def test_callback_cancellation_leaves_a_nonbusy_foreign_owner_alone(sink, monkeypatch):
    output, mixer = sink
    append(output, 1)
    playing, = mixer.channels
    foreign = playing.current = object()
    monkeypatch.setattr(playing, 'get_busy', lambda: False)
    output.stop('voice')
    assert playing.stop_count == 0 and playing.current is foreign
    assert not output._pcm_streams and not output.channels


def test_completed_stream_with_no_sound_is_not_an_owned_callback(sink):
    output, mixer = sink
    append(output, 1)
    playing, = mixer.channels
    playing.advance()
    output.stop('voice')
    assert playing.stop_count == 0
    assert not output._pcm_streams and not output.channels


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows bundled SDL_mixer postmix probe')
def test_real_sdl_postmix_retains_each_stream_sample_in_order(tmp_path, monkeypatch):
    import ctypes
    from pathlib import Path
    import struct
    import time
    import pygame

    pygame.mixer.quit()
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    output = HostAudio(dict(playback=True, volume=1.0, wav_dump=False),
                       lambda *args, **kwargs: None, tmp_path)
    output._open_mixer()
    pygame.mixer.set_reserved(0)
    library = ctypes.CDLL(str(Path(pygame.__file__).parent / 'SDL2_mixer.dll'))
    callback_type = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)
    captured = []

    @callback_type
    def postmix(userdata, stream, length):
        captured.extend(struct.unpack('<' + 'h'*(length//2), ctypes.string_at(stream, length)))

    library.Mix_SetPostMix.argtypes = [callback_type, ctypes.c_void_p]
    library.Mix_SetPostMix.restype = None
    library.Mix_SetPostMix(postmix, None)
    try:
        # Real VOX framing: 160 samples at 8 kHz becomes 441 mixer samples,
        # shorter than a 512-sample callback. All PCM is already available;
        # this tests queue transport independently of guest/host throughput.
        for value in range(1000, 1030):
            output.firmware_pcm_append(frame(value), 8000, channel='voice')
        output.finish('voice')
        deadline = time.monotonic() + 3
        while output._pcm_streams:
            assert time.monotonic() < deadline, 'SDL stream did not drain'
            output.service()
            time.sleep(.001)
        time.sleep(.03)  # Retain the postmix of the final finished callback.
        first = next(index for index, value in enumerate(captured) if value)
        end = len(captured) - next(index for index, value in enumerate(reversed(captured)) if value)
        assert captured[first:end] == [value for value in range(1000, 1030) for _ in range(441)]
        assert not output.errors
    finally:
        library.Mix_SetPostMix(callback_type(), None)
        output.close()
        pygame.mixer.quit()


def test_explicit_stop_discards_queued_and_pending_frames(sink):
    output, mixer = sink
    for value in (1, 2, 3): append(output, value)
    playing, = mixer.channels
    output.stop('voice')
    assert playing.stop_count == 1 and playing.get_queue() is None
    assert not output._pcm_streams and not output.channels
    output.service()
    assert len(mixer.sounds) == 2


@pytest.mark.parametrize('service_first', [False, True])
def test_recycled_sdl_slot_does_not_stop_a_foreign_sound(sink, service_first):
    output, mixer = sink
    append(output, 1)
    playing, = mixer.channels
    playing.current = object()
    if service_first: output.service()
    output.stop('voice')
    assert playing.stop_count == 0
    assert not output._pcm_streams and not output.channels


def test_regular_pcm_replaces_and_cancels_an_existing_stream(sink):
    output, mixer = sink
    append(output, 1)
    append(output, 2)
    playing = mixer.channels[0]
    output.firmware_pcm(frame(9), 8000, channel='voice')
    assert playing.stop_count == 1 and not output._pcm_streams
    assert mixer.channels[-1].get_sound().data == frame(9)


def test_regular_replacement_does_not_stop_recycled_foreign_slot(sink):
    output, mixer = sink
    append(output, 1)
    playing = mixer.channels[0]
    foreign = object()
    playing.current = foreign
    output.firmware_pcm(frame(9), 8000, channel='voice')
    assert playing.stop_count == 0 and playing.current is foreign
    assert not output._pcm_streams


@pytest.mark.parametrize('replace', [False, True])
def test_stop_and_replacement_recognize_unpolled_queue_promotion(sink, replace):
    output, mixer = sink
    append(output, 1)
    append(output, 2)
    playing = mixer.channels[0]
    playing.advance()
    if replace:
        output.firmware_pcm(frame(9), 8000, channel='voice')
    else:
        output.stop('voice')
    assert playing.stop_count == 1 and not output._pcm_streams


def test_finish_reclaims_stream_that_initially_has_no_free_sdl_slot(sink, monkeypatch):
    output, mixer = sink
    start = output._start_sound
    monkeypatch.setattr(output, '_start_sound', lambda *args: None)
    append(output, 1)
    output.finish('voice')
    assert output.finishing == {'voice'} and not output.channels
    monkeypatch.setattr(output, '_start_sound', start)
    output.service()
    playing, = mixer.channels
    playing.advance()
    output.service()
    assert not output._pcm_streams and not output.channels and not output.finishing


@pytest.mark.parametrize('settings', [{'enabled': False}, {'volume': 0.0}, {'playback': False}])
def test_muted_or_headless_streams_create_no_host_fifo(sink, settings):
    output, mixer = sink
    output.config.update(settings)
    output.firmware_pcm_append(frame(1), 8000, channel='voice')
    assert not output._pcm_streams and not mixer.sounds
    assert output.frames_written == (160 if settings.get('playback') is False else 0)


def test_host_queue_failure_keeps_capture_and_never_raises_to_the_device(sink, monkeypatch):
    output, mixer = sink
    append(output, 1)
    playing, = mixer.channels
    def failed_queue(sound): raise OSError('unavailable queue')
    monkeypatch.setattr(playing, 'queue', failed_queue)
    append(output, 2)
    assert output.backend == 'unavailable' and output.frames_written == 320
    assert output.errors[-1]['stage'] == 'pcm_stream' and not output._pcm_streams
    append(output, 3)
    assert output.frames_written == 480 and output.counts['errors'] == 1


def test_stop_after_queue_failure_does_not_stop_a_recycled_slot(sink, monkeypatch):
    output, mixer = sink
    append(output, 1)
    playing, = mixer.channels
    def failed_queue(sound): raise OSError('unavailable queue')
    monkeypatch.setattr(playing, 'queue', failed_queue)
    append(output, 2)
    assert playing.stop_count == 1
    foreign = object()
    playing.current = foreign
    output.stop('voice')
    assert playing.stop_count == 1 and playing.current is foreign


def test_host_fifo_is_excluded_from_the_device_state_graph(sink):
    output, _ = sink
    append(output, 1)
    graph = StateGraph(SimpleNamespace(CLASSES=(), EXCLUDED={}))
    assert graph.omitted(output, '_pcm_streams', output._pcm_streams)


@pytest.mark.parametrize('pcm,rate', [(b'\0', 8000), (b'\0\0', 7999), (bytes(80002), 8000)],
                         ids=['partial-sample', 'unsupported-rate', 'over-duration'])
def test_invalid_frames_are_rejected_before_capture_or_playback(sink, pcm, rate):
    output, mixer = sink
    with pytest.raises(ValueError): output.firmware_pcm_append(pcm, rate, channel='voice')
    assert not output._pcm_streams and not mixer.sounds and output.frames_written == 0
