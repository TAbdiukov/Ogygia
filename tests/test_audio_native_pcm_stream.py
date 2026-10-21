"""FIFO transport copies final PCM exactly and retains owned SDL lifetimes."""
import ctypes
import os
from pathlib import Path
import struct
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from phoneemu.audio import HostAudio
from phoneemu.audio.pcm_stream import _PCM, create
from phoneemu.audio.transitions import TransitionUnavailable
from phoneemu.savestates import StateGraph


@pytest.fixture(autouse=True)
def candidate(monkeypatch):
    from phoneemu import native_hooks
    path = os.environ.get('PHONEEMU_TEST_NATIVE_DLL')
    if path:
        monkeypatch.setattr(native_hooks, '_candidate_paths', lambda: iter((Path(path),)))


@pytest.fixture
def native():
    from phoneemu.native_hooks import _load_library
    try:
        library, _ = _load_library()
        library.phoneemu_audio_pcm_size.argtypes = []
        library.phoneemu_audio_pcm_size.restype = ctypes.c_uint32
        assert library.phoneemu_audio_pcm_size() == ctypes.sizeof(_PCM)
    except (AttributeError, OSError, ValueError):
        pytest.skip('Build the optional native PCM FIFO helper')
    library.phoneemu_audio_pcm_append.argtypes = [ctypes.POINTER(_PCM), ctypes.c_void_p, ctypes.c_uint64]
    library.phoneemu_audio_pcm_append.restype = ctypes.c_int
    library.phoneemu_audio_pcm_pending.argtypes = [ctypes.POINTER(_PCM)]
    library.phoneemu_audio_pcm_pending.restype = ctypes.c_int64
    library.phoneemu_audio_pcm_effect.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    library.phoneemu_audio_pcm_effect.restype = None
    library.phoneemu_audio_pcm_finish.argtypes = [ctypes.POINTER(_PCM)]
    library.phoneemu_audio_pcm_finish.restype = None
    return library


def state(capacity=4096, channels=1, started=True):
    buffer = ctypes.create_string_buffer(capacity)
    return _PCM(channels=channels, data=ctypes.addressof(buffer), capacity=capacity,
                started=started), buffer


def append(native, target, pcm):
    return native.phoneemu_audio_pcm_append(ctypes.byref(target), ctypes.c_char_p(pcm), len(pcm))


def consume(native, target, length):
    data = (ctypes.c_ubyte * length)(*([0x9D] * length))
    native.phoneemu_audio_pcm_effect(0, data, length, ctypes.byref(target))
    return bytes(data)


@pytest.mark.parametrize('channels', [1, 2, 8])
def test_wraparound_full_capacity_and_overflow_preserve_each_frame(native, channels):
    width = channels * 2
    target, buffer = state(4 * width, channels)
    a = bytes((i * 17) % 256 for i in range(3 * width))
    b = bytes((i * 53 + 7) % 256 for i in range(3 * width))
    assert append(native, target, a) == 0
    assert consume(native, target, 2 * width) == a[:2 * width]
    assert append(native, target, b) == 0
    before = bytes(buffer)
    assert append(native, target, b) == -1
    assert bytes(buffer) == before
    assert native.phoneemu_audio_pcm_pending(ctypes.byref(target)) == 4 * width
    assert consume(native, target, 4 * width) == a[2 * width:] + b
    assert consume(native, target, width) == bytes(width)
    assert target.underrun_bytes == width and target.read_cursor == target.write_cursor
    assert target.position == 0 and target.gain == 0  # No implicit envelope.


@pytest.mark.parametrize('chunks', [[960], [2, 318, 512, 128], [64] * 15])
def test_sound_boundaries_and_callback_partitions_do_not_change_pcm(native, chunks):
    target, buffer = state()
    pcm = struct.pack('<480h', *([-32768, 32767, 0, 19, -23] * 96))
    for offset in range(0, len(pcm), 320):
        assert append(native, target, pcm[offset:offset + 320]) == 0
    assert b''.join(consume(native, target, length) for length in chunks) == pcm
    assert target.underrun_bytes == 0 and target.position == 0


def test_only_unavailable_suffix_is_zero_and_later_append_resumes_exactly(native):
    target, buffer = state()
    pcm = struct.pack('<4h', 17, -19, 0, 32767)
    assert append(native, target, pcm) == 0
    assert consume(native, target, 12) == pcm + bytes(4)
    assert append(native, target, pcm) == 0
    assert consume(native, target, 8) == pcm
    assert target.underrun_bytes == 4


@pytest.mark.parametrize('channels,capacity,length', [(0, 16, 4), (9, 36, 18), (2, 16, 6), (1, 15, 4)])
def test_invalid_frame_extent_leaves_state_and_output_untouched(native, channels, capacity, length):
    target, buffer = state(capacity, channels)
    assert append(native, target, bytes(length)) == -1
    assert consume(native, target, length) == bytes([0x9D]) * length
    assert target.read_cursor == target.write_cursor == target.underrun_bytes == 0


def test_foreign_chunk_and_done_cannot_copy_into_recycled_output(native):
    target, buffer = state()
    callback_type = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_int)
    callback = callback_type(lambda index: 0x2222)
    target.get_chunk = ctypes.cast(callback, ctypes.c_void_p).value
    target.expected_chunk = 0x1111
    assert append(native, target, b'\x12\x34') == 0
    assert consume(native, target, 2) == b'\x9D\x9D'
    target.get_chunk = None
    target.complete = 1
    assert append(native, target, b'\x56\x78') == -1
    assert consume(native, target, 2) == b'\x9D\x9D'
    assert target.read_cursor == 0


def test_existing_ramp_runs_only_when_explicitly_requested(native):
    target, buffer = state()
    target.attack_frames = 3
    pcm = struct.pack('<4h', 12000, 12000, 12000, 12000)
    assert append(native, target, pcm) == 0
    assert consume(native, target, 8) == struct.pack('<4h', 0, 6000, 12000, 12000)
    assert target.position == 4


def test_startup_uses_actual_callback_extent_once_and_never_rebuffers(native):
    target, buffer = state(started=False)
    a, b = struct.pack('<160h', *([1000] * 160)), struct.pack('<160h', *([2000] * 160))
    assert append(native, target, a) == 0
    assert consume(native, target, 256) == bytes(256)
    assert target.read_cursor == 0 and target.callback_bytes == 256
    assert target.startup_silence_bytes == 256 and target.underrun_bytes == 0
    assert append(native, target, b) == 0
    assert consume(native, target, 256) == a[:256]
    assert target.started == 1
    assert consume(native, target, 512) == a[256:] + b + bytes(128)
    assert target.underrun_bytes == 128
    # Later data plays immediately; persistent slow production is not hidden
    # behind repeated startup delays.
    assert append(native, target, a[:2]) == 0
    assert consume(native, target, 256) == a[:2] + bytes(254)
    assert target.started == 1 and target.startup_silence_bytes == 256
    assert target.underrun_bytes == 382


def test_finish_flushes_short_unstarted_stream_without_waiting_for_more_pcm(native):
    target, buffer = state(started=False)
    pcm = struct.pack('<4h', 1000, -2000, 0, 32767)
    assert append(native, target, pcm) == 0
    assert consume(native, target, 256) == bytes(256)
    native.phoneemu_audio_pcm_finish(ctypes.byref(target))
    assert consume(native, target, 256) == pcm + bytes(248)
    assert target.started == 1 and target.finished == 1
    assert target.read_cursor == target.write_cursor == len(pcm)


@pytest.mark.parametrize('read,write', [(-1, 0), (8, 4), (0, 18)])
def test_invalid_cursor_extent_cannot_copy_or_overwrite_memory(native, read, write):
    target, buffer = state(16)
    target.read_cursor, target.write_cursor = read, write
    assert native.phoneemu_audio_pcm_pending(ctypes.byref(target)) == -1
    assert append(native, target, b'\x12\x34') == -1
    assert consume(native, target, 4) == b'\x9D' * 4
    assert target.read_cursor == read and target.write_cursor == write


def test_concurrent_producer_consumer_publish_complete_bytes_across_wraps(native):
    target, buffer = state(128)
    chunks = [bytes((i * 37 + j) % 256 for j in range(64)) for i in range(200)]
    failures = []
    deadline = time.monotonic() + 3

    def producer():
        try:
            for pcm in chunks:
                while append(native, target, pcm):
                    assert time.monotonic() < deadline
                    time.sleep(0)
        except BaseException as error:
            failures.append(error)

    thread = threading.Thread(target=producer)
    thread.start()
    actual = []
    try:
        while len(actual) < len(chunks):
            assert time.monotonic() < deadline and not failures
            if native.phoneemu_audio_pcm_pending(ctypes.byref(target)) >= 64:
                actual.append(consume(native, target, 64))
            else:
                time.sleep(0)
    finally:
        thread.join(timeout=3)
    assert not thread.is_alive() and not failures
    assert actual == chunks and target.underrun_bytes == 0


@pytest.fixture
def mixer(monkeypatch):
    if sys.platform != 'win32':
        pytest.skip('Bundled Windows SDL_mixer adapter')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    import pygame
    pygame.mixer.quit()
    pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=256, allowedchanges=0)
    pygame.mixer.set_reserved(0)
    yield pygame
    pygame.mixer.quit()


@pytest.mark.parametrize('rate,channels', [(8000, 1), (22050, 2)])
def test_mismatched_host_format_retains_original_sdl_conversion(native, mixer, tmp_path, rate, channels):
    mixer.mixer.quit()
    mixer.mixer.init(frequency=rate, size=-16, channels=channels, buffer=256, allowedchanges=0)
    with pytest.raises(TransitionUnavailable, match='final mono mixer format'):
        create(mixer.mixer, 22050)
    output = HostAudio(dict(sample_rate=22050, playback=True, volume=1, wav_dump=False),
                       lambda *args, **kwargs: None, tmp_path)
    try:
        output.firmware_pcm_append(struct.pack('<h', 1000) * 441, 22050, channel='voice')
        assert output._pcm_output is None and output.channels
        assert not output.errors
    finally:
        output.close()


@pytest.mark.parametrize('buffer_frames', [256, 512])
def test_real_host_fifo_has_exact_pcm_no_sound_queue_and_drains_partial_callback(
        native, mixer, tmp_path, monkeypatch, buffer_frames):
    mixer.mixer.quit()
    mixer.mixer.init(frequency=22050, size=-16, channels=1, buffer=buffer_frames, allowedchanges=0)
    output = HostAudio(dict(sample_rate=22050, buffer_frames=buffer_frames, playback=True,
                            volume=1, wav_dump=False), lambda *args, **kwargs: None, tmp_path)
    library = ctypes.CDLL(str(Path(mixer.__file__).parent / 'SDL2_mixer.dll'))
    callback_type = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)
    captured = []

    @callback_type
    def postmix(userdata, stream, length):
        captured.append(ctypes.string_at(stream, length))

    library.Mix_SetPostMix.argtypes = [callback_type, ctypes.c_void_p]
    library.Mix_SetPostMix(postmix, None)
    pcm = [struct.pack('<h', 1000 + i) * 441 for i in range(12)]
    try:
        output.firmware_pcm_append(pcm[0], 22050, channel='voice')
        assert output._pcm_output is not None
        state = output._pcm_streams['voice']
        owner = state['native']
        assert owner is not None and owner.ramp.attack_frames == 0
        assert owner.channel.get_queue() is None
        # The producer can sleep inside ordinary Sound construction/queue
        # promotion; this FIFO never constructs another Sound or calls queue.
        monkeypatch.setattr(mixer.mixer, 'Sound', lambda *args, **kwargs: pytest.fail('Additional queued Sound'))
        for chunk in pcm[1:]:
            output.firmware_pcm_append(chunk, 22050, channel='voice')
        output.finish('voice')
        deadline = time.monotonic() + 2
        while output._pcm_streams:
            assert time.monotonic() < deadline
            output.service()
            time.sleep(.001)
        actual = b''.join(captured)
        expected = b''.join(pcm)
        assert expected in actual
        start = actual.index(expected)
        assert not any(actual[:start] + actual[start + len(expected):])
        assert not owner.channel.get_busy() and owner.ramp.complete
        assert not output._pcm_output._owners and not output.errors
    finally:
        library.Mix_SetPostMix(callback_type(), None)
        output.close()


def test_host_stop_and_recycled_slot_preserve_foreign_sound(native, mixer, tmp_path):
    output = HostAudio(dict(playback=True, volume=1, wav_dump=False), lambda *a, **k: None, tmp_path)
    try:
        output.firmware_pcm_append(struct.pack('<h', 1000) * 441, 22050, channel='voice')
        owner = output._pcm_streams['voice']['native']
        foreign = mixer.mixer.Sound(buffer=bytes(22050 * 2))
        owner.channel.play(foreign, loops=-1)
        output.stop('voice')
        assert owner.channel.get_sound() is foreign and owner.channel.get_busy()
        assert owner.ramp.complete and not output._pcm_output._owners
        assert not output._pcm_streams and not output.errors
    finally:
        output.close()


def test_helper_without_optional_fifo_retains_original_stream_path(native, mixer, tmp_path, monkeypatch):
    from phoneemu import native_hooks
    original, path = native_hooks._load_library()

    class OlderHelper:
        def __getattr__(self, name):
            if name.startswith('phoneemu_audio_pcm_'):
                raise AttributeError(name)
            return getattr(original, name)

    monkeypatch.setattr(native_hooks, '_load_library', lambda: (OlderHelper(), path))
    output = HostAudio(dict(playback=True, volume=1, wav_dump=False), lambda *a, **k: None, tmp_path)
    try:
        output.firmware_pcm_append(struct.pack('<h', 1000) * 441, 22050, channel='voice')
        assert output._pcm_output is None
        assert output.channels['voice'][1].get_length() == pytest.approx(.02)
        assert not output.errors
    finally:
        output.close()


def test_reserved_slots_and_busy_retry_preserve_pending_pcm(native, mixer, tmp_path):
    mixer.mixer.set_num_channels(2)
    mixer.mixer.set_reserved(2)
    output = HostAudio(dict(playback=True, volume=1, wav_dump=False), lambda *a, **k: None, tmp_path)
    try:
        output.firmware_pcm_append(struct.pack('<h', 1000) * 441, 22050, channel='voice')
        output.finish('voice')
        assert not output.channels and output._pcm_streams['voice']['bytes'] == 882
        mixer.mixer.set_reserved(1)
        reserved = mixer.mixer.Sound(buffer=bytes(22050 * 2))
        mixer.mixer.Channel(0).play(reserved, loops=-1)
        mixer.mixer.Channel(0).set_volume(.375)
        output.service()
        owner = output._pcm_streams['voice']['native']
        assert owner.index == 1 and output._pcm_streams['voice']['bytes'] == 0
        output.stop('voice')
        assert not owner.channel.get_busy() and not output._pcm_output._owners
        assert mixer.mixer.Channel(0).get_sound() is reserved
        assert mixer.mixer.Channel(0).get_volume() == .375
        assert not output.errors
    finally:
        output.close()
        mixer.mixer.set_reserved(0)


def test_effect_registration_failure_releases_only_new_owner(native, mixer, monkeypatch):
    manager = create(mixer.mixer, 22050)
    monkeypatch.setattr(manager.sdl, 'Mix_RegisterEffect', lambda *args: 0)
    with pytest.raises(RuntimeError, match='effect registration failed'):
        manager.start(struct.pack('<h', 1000) * 441)
    assert not manager._owners and not mixer.mixer.get_busy()
    manager.close()


def test_fifo_manager_is_host_state_only(tmp_path):
    output = HostAudio({}, lambda *a, **k: None, tmp_path)
    graph = StateGraph(SimpleNamespace(CLASSES=(), EXCLUDED={}))
    assert graph.omitted(output, '_pcm_output', object())
    assert graph.omitted(output, '_pcm_output_checked', True)
