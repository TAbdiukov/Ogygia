"""Held hardware output has no artificial PCM EOF or callback-period pitch."""
import ctypes
import math
import struct
import time

import pytest

from phoneemu.audio import HostAudio
from phoneemu.audio.oscillator import _Oscillator, create
from test_audio_sample_ramps import real_mixer, wait_until  # noqa: F401


@pytest.fixture
def native():
    from phoneemu.native_hooks import _load_library
    try:
        library, _ = _load_library()
        size = library.phoneemu_audio_held_size
    except (AttributeError, OSError, ValueError):
        pytest.skip('Build the optional native held-oscillator helper')
    size.argtypes, size.restype = [], ctypes.c_uint32
    assert size() == ctypes.sizeof(_Oscillator), 'Native held-oscillator ABI layout mismatch'
    library.phoneemu_audio_held_effect.argtypes = [ctypes.c_int, ctypes.c_void_p,
                                                  ctypes.c_int, ctypes.c_void_p]
    library.phoneemu_audio_held_effect.restype = None
    library.phoneemu_audio_ramp_request.argtypes = [ctypes.c_void_p]
    library.phoneemu_audio_ramp_request.restype = None
    return library


def cycle(count=2048):
    return struct.pack('<'+'h'*count, *[round(24000*math.sin(2*math.pi*i/count))
                                     for i in range(count)])


def new_state(*, channels=1, rate=22050, frequency=439.991, phase=0.0):
    table = (ctypes.c_int16*2048).from_buffer_copy(cycle())
    state = _Oscillator(channels=channels, attack_frames=1, release_frames=529,
        table=table, table_frames=len(table), phase=phase,
        step=frequency/rate*len(table), level=.7)
    return state, table


def process(native, state, chunks):
    values = []
    for frames in chunks:
        data = (ctypes.c_int16*(frames*state.channels))()
        native.phoneemu_audio_held_effect(0, data, ctypes.sizeof(data), ctypes.byref(state))
        values.extend(data)
    return values


@pytest.mark.parametrize('channels', [1, 2, 8])
def test_phase_pitch_and_samples_do_not_depend_on_callback_or_loop_extent(native, channels):
    whole, table = new_state(channels=channels)
    split, table2 = new_state(channels=channels)
    count = 22050
    a = process(native, whole, [count])
    chunks = [1, 511, 7, 1024]*14 + [count-1543*14]
    b = process(native, split, chunks)
    assert a == b and whole.phase == split.phase
    assert all(a[i:i+channels] == [a[i]]*channels for i in range(0,len(a),channels))
    samples = a[::channels]
    crossings = sum(a <= 0 < b for a,b in zip(samples,samples[1:]))
    assert crossings == pytest.approx(439.991,abs=1)
    # A rounded 50-sample loop would have 441Hz pitch; a table interpolator
    # must follow requested fractional frequency over many complete cycles.
    for index in (512, 4096, 10000, 22049):
        expected = round(24000*.7*math.sin(2*math.pi*439.991*index/22050))
        assert abs(samples[index]-expected) <= 2
    assert whole.released == 0 and not whole.complete


def test_explicit_release_smoothly_stops_a_held_tone_and_is_partition_independent(native):
    a, table = new_state()
    b, table2 = new_state()
    assert process(native,a,[2000]) == process(native,b,[63,1937])
    native.phoneemu_audio_ramp_request(ctypes.byref(a))
    native.phoneemu_audio_ramp_request(ctypes.byref(b))
    expected = process(native,a,[800])
    actual = process(native,b,[1,127,512,160])
    assert actual == expected and expected[-200:] == [0]*200
    assert a.released == b.released == 2


def test_release_during_held_attack_uses_current_gain_instead_of_restart(native):
    state,table=new_state()
    state.attack_frames=529
    process(native,state,[191])
    gain=state.gain
    phase=state.phase
    native.phoneemu_audio_ramp_request(ctypes.byref(state))
    first=process(native,state,[1])[0]
    left=int(phase)
    frac=phase-left
    value=round((table[left]*(1-frac)+table[(left+1)%len(table)]*frac)*state.level)
    assert first==int(value*gain) and 0 < gain < 1
    assert state.release_gain==gain
    assert process(native,state,[600])[-32:]==[0]*32


def test_recycled_chunk_is_not_overwritten_or_advanced(native):
    state, table = new_state()
    get_chunk = ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_int)(lambda index:0x2222)
    state.expected_chunk = 0x1111
    state.get_chunk = ctypes.cast(get_chunk,ctypes.c_void_p).value
    data = (ctypes.c_int16*17)(*range(17))
    native.phoneemu_audio_held_effect(0,data,ctypes.sizeof(data),ctypes.byref(state))
    assert list(data) == list(range(17)) and state.phase == 0 and state.position == 0


@pytest.mark.parametrize('field,value', [('table_frames',63),('table_frames',8193),
    ('channels',0),('channels',9),('phase',float('nan')),('step',-1),('level',2)])
def test_invalid_callback_state_cannot_write_pcm(native, field, value):
    state, table = new_state()
    setattr(state,field,value)
    data = (ctypes.c_int16*32)(*[1234]*32)
    native.phoneemu_audio_held_effect(0,data,ctypes.sizeof(data),ctypes.byref(state))
    assert list(data) == [1234]*32 and state.position == 0


def test_real_sdl_held_tone_survives_multiple_backing_loops_until_explicit_stop(native,real_mixer):
    pygame = real_mixer
    pygame.mixer.init(frequency=22050,size=-16,channels=1,buffer=256,allowedchanges=0)
    manager = create(pygame.mixer)
    try:
        channel,sound = manager.start(cycle(),439.991,24)
        owner = manager._owners[id(sound)]
        wait_until(lambda: owner.ramp.position >= 4096)
        assert channel.get_busy() and channel.get_sound() is sound
        assert owner.ramp.position > 512 and owner.ramp.released == 0
        manager.release(channel,sound,24)
        wait_until(lambda: owner.ramp.released == 2)
        manager.reap()
        assert not channel.get_busy() and not manager._owners
    finally:
        manager.close()


def test_real_sdl_held_ownership_preserves_foreign_gain_reservations_and_recycled_sound(native,real_mixer):
    pygame = real_mixer
    pygame.mixer.init(frequency=22050,size=-16,channels=2,buffer=256,allowedchanges=0)
    pygame.mixer.set_num_channels(3)
    pygame.mixer.set_reserved(1)
    pygame.mixer.Channel(0).set_volume(.375)
    pygame.mixer.Channel(1).set_volume(.125)
    manager = create(pygame.mixer)
    try:
        channel,sound = manager.start(cycle(),439.991,24)
        assert pygame.mixer.Channel(1).get_sound() is sound
        assert pygame.mixer.Channel(0).get_volume() == .375 and channel.get_volume() == 1
        foreign = pygame.mixer.Sound(buffer=struct.pack('<hh',12345,-12345)*22050)
        channel.play(foreign)
        assert not manager.release(channel,sound,24)
        manager.reap()
        manager.close()
        assert channel.get_busy() and channel.get_sound() is foreign
        assert foreign.get_raw() == struct.pack('<hh',12345,-12345)*22050
    finally:
        manager.close()


def test_host_capture_remains_finite_while_realtime_output_is_held(native,real_mixer,tmp_path):
    sink = HostAudio(dict(volume=.5,playback=True,wav_dump=True),lambda *a,**k:None,tmp_path)
    pcm = struct.pack('<h',12000)*220  # 10ms capture does not own hardware lifetime.
    try:
        assert sink.firmware_oscillator(pcm,22050,frequency=439.991,table_pcm=cycle(),channel='hw')
        assert sink.frames_written == 220 and sink.recent[-1]['frames'] == 220
        assert sink.recent[-1]['host_playback'] == 'held_oscillator'
        channel,sound = sink.channels['hw']
        owner = sink._oscillators._owners[id(sound)]
        wait_until(lambda: owner.ramp.position >= 2048)
        assert channel.get_busy() and channel.get_sound() is sound
        sink.firmware_oscillator(bytes(100),22050,frequency=None,channel='hw')
        assert 'hw' not in sink.channels and sink.frames_written == 270
        wait_until(lambda: owner.ramp.released == 2)
        sink.service()
        assert not channel.get_busy()
    finally:
        sink.close()


def test_expired_capture_resumes_hardware_from_original_phase_without_new_capture(native,real_mixer,tmp_path):
    sink = HostAudio(dict(volume=.5,playback=True,wav_dump=True),lambda *a,**k:None,tmp_path)
    try:
        assert sink.firmware_oscillator(b'',22050,frequency=439.991,table_pcm=cycle(),
                                        start_frame=73001,channel='hw')
        channel,sound = sink.channels['hw']
        owner = sink._oscillators._owners[id(sound)]
        expected = ((439.991*73001/22050)%1)*2048
        # Position may advance on the audio thread before this main-thread read.
        actual_origin = (owner.ramp.phase-owner.ramp.position*owner.ramp.step)%2048
        assert actual_origin == pytest.approx(expected,abs=1e-7)
        assert sink.frames_written == 0 and not sink.recent
        assert channel.get_busy()
    finally:
        sink.close()


def test_headless_oscillator_keeps_finite_capture_and_never_loads_host_helper(tmp_path,monkeypatch):
    sink = HostAudio(dict(volume=.5,playback=False),lambda *a,**k:None,tmp_path)
    monkeypatch.setattr(sink,'_open_mixer',lambda:pytest.fail('Headless audio opened SDL'))
    try:
        assert sink.firmware_oscillator(struct.pack('<h',12000)*220,22050,
                                        frequency=439.991,table_pcm=cycle())
        assert sink.frames_written == 220 and not sink.channels
        assert sink.recent[-1]['host_playback'] == 'headless_capture'
        assert not sink._oscillators_checked
    finally:
        sink.close()


def test_missing_held_helper_logs_finite_fallback_without_duplicate_capture(real_mixer,tmp_path,monkeypatch):
    from phoneemu.audio import oscillator
    from phoneemu.audio.transitions import TransitionUnavailable
    monkeypatch.setattr(oscillator,'create',lambda mixer: (_ for _ in ()).throw(
        TransitionUnavailable('test unavailable held extension')))
    events=[]
    sink = HostAudio(dict(volume=.5,playback=True),lambda *a,**k:events.append((a,k)),tmp_path)
    try:
        assert sink.firmware_oscillator(struct.pack('<h',12000)*220,22050,
                                        frequency=439.991,table_pcm=cycle())
        assert sink.frames_written == 220 and len(sink.recent) == 1
        assert sink.recent[-1]['host_playback'] == 'finite_helper_fallback'
        assert sink.counts['oscillator_fallbacks'] == 1
        assert any(a[1]=='held_oscillators_unavailable' for a,k in events)
    finally:
        sink.close()


def test_foreign_lower_rate_uses_explicit_resampled_fallback_without_aliasing_table(real_mixer,tmp_path):
    pygame = real_mixer
    pygame.mixer.init(frequency=8000,size=-16,channels=1,buffer=256,allowedchanges=0)
    events=[]
    sink = HostAudio(dict(volume=.5,playback=True),lambda *a,**k:events.append((a,k)),tmp_path)
    try:
        assert sink.firmware_oscillator(struct.pack('<h',12000)*2205,22050,
                                        frequency=439.991,table_pcm=cycle())
        assert sink.frames_written == 2205
        assert sink.counts['oscillator_rate_fallbacks'] == 1
        assert sink.recent[-1]['host_playback'] == 'finite_helper_fallback'
        assert sink._oscillators is None and not sink._oscillators_checked
        assert any(k.get('reason')=='cycle-table bandlimit exceeds the foreign mixer rate'
                   for a,k in events)
    finally:
        sink.close()
    assert pygame.mixer.get_init() == (8000,-16,1)


def test_foreign_higher_rate_preserves_source_phase_and_actual_output_pitch(native,real_mixer,tmp_path):
    pygame = real_mixer
    pygame.mixer.init(frequency=48000,size=-16,channels=2,buffer=256,allowedchanges=0)
    sink = HostAudio(dict(volume=.5,playback=True),lambda *a,**k:None,tmp_path)
    try:
        assert sink.firmware_oscillator(struct.pack('<h',12000)*220,22050,
                                        frequency=439.991,table_pcm=cycle(),start_frame=7001)
        channel,sound = sink.channels[0]
        state = sink._oscillators._owners[id(sound)].ramp
        assert state.step == pytest.approx(439.991/48000*2048)
        origin = (state.phase-state.position*state.step)%2048
        assert origin == pytest.approx(((439.991*7001/22050)%1)*2048,abs=1e-7)
    finally:
        sink.close()


@pytest.mark.parametrize('host_class', ['shared','lg'])
def test_complete_states_exclude_active_held_host_manager_and_callback_buffer(
        native,real_mixer,tmp_path,host_class):
    from types import SimpleNamespace
    from phoneemu.savestates import StateGraph
    from w5200.sound import W5200Audio
    cls=HostAudio if host_class=='shared' else W5200Audio
    sink=cls(dict(volume=.5,playback=True,wav_dump=False),lambda *a,**k:None,tmp_path)
    try:
        sink.firmware_oscillator(struct.pack('<h',12000)*220,22050,
                                 frequency=439.991,table_pcm=cycle())
        assert sink._oscillators is not None and sink._oscillators_checked
        assert sink._oscillators._owners and sink.channels
        adapter=SimpleNamespace(CLASSES=('phoneemu.audio.host.HostAudio',
            'w5200.sound.W5200Audio'),EXCLUDED={})
        graph=StateGraph(adapter)
        root=graph.encode(sink)
        fields=graph.nodes[root['ref']]['attrs']
        assert not {'_oscillators','_oscillators_checked','channels'} & fields.keys()
        # Encoding cannot retire the original installed phone's active output.
        channel,sound=sink.channels[0]
        assert channel.get_busy() and channel.get_sound() is sound
    finally:
        sink.close()
