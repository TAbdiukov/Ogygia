"""Sample-domain host transitions remain smooth across arbitrary callbacks.

The generic native arithmetic is tested separately from the SDL adapter. Real
dummy-driver postmix output catches gain staircases that a submitted WAV cannot
observe. These tests do not supply guest completions or alter device clocks.
"""
import ctypes
import math
from pathlib import Path
import struct
import time
from types import SimpleNamespace
import weakref

import pytest


class Ramp(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint32) for name in (
        'channels', 'attack_frames', 'release_frames', 'release_requested',
        'position', 'release_position', 'released', 'complete')]
    _fields_ += [('gain', ctypes.c_double), ('release_gain', ctypes.c_double),
                ('expected_chunk', ctypes.c_void_p), ('get_chunk', ctypes.c_void_p)]


@pytest.fixture
def native():
    from phoneemu.native_hooks import _load_library
    try:
        library, _ = _load_library()
        size = library.phoneemu_audio_ramp_size
    except (AttributeError, OSError, ValueError):
        pytest.skip('Build the optional native sample-ramp helper')
    size.argtypes, size.restype = [], ctypes.c_uint32
    assert size() == ctypes.sizeof(Ramp), 'Native sample-ramp ABI layout mismatch'
    library.phoneemu_audio_ramp_effect.argtypes = [ctypes.c_int, ctypes.c_void_p,
                                                  ctypes.c_int, ctypes.c_void_p]
    library.phoneemu_audio_ramp_effect.restype = None
    library.phoneemu_audio_ramp_done.argtypes = [ctypes.c_int, ctypes.c_void_p]
    library.phoneemu_audio_ramp_done.restype = None
    library.phoneemu_audio_ramp_request.argtypes = [ctypes.c_void_p]
    library.phoneemu_audio_ramp_request.restype = None
    return library


def process(library, state, values, chunks):
    output = []
    offset = 0
    for frames in chunks:
        amount = frames * state.channels
        buffer = (ctypes.c_short * amount)(*values[offset:offset+amount])
        library.phoneemu_audio_ramp_effect(0, buffer, ctypes.sizeof(buffer), ctypes.byref(state))
        output.extend(buffer)
        offset += amount
    assert offset == len(values)
    return output


def new_state(channels=1, frames=529):
    return Ramp(channels=channels, attack_frames=frames, release_frames=frames)


def wait_until(predicate, timeout=1.0):
    deadline=time.monotonic()+timeout
    while not predicate():
        assert time.monotonic()<deadline, 'SDL callback did not reach the expected state'
        time.sleep(.005)


@pytest.mark.parametrize('channels', [1, 2, 8])
def test_attack_is_identical_for_whole_or_partitioned_callbacks(native, channels):
    values = [round(30000 * math.sin(i*.037)) for i in range(700*channels)]
    whole = new_state(channels)
    split = new_state(channels)
    expected = process(native, whole, values, [700])
    actual = process(native, split, values, [1, 7, 64, 256, 11, 256, 105])
    assert actual == expected
    assert actual[:channels] == [0]*channels
    assert actual[528*channels:] == values[528*channels:]
    assert whole.gain == split.gain == 1
    assert whole.position == split.position


@pytest.mark.parametrize('frames', [2, 3, 17, 529])
def test_sample_ramp_has_exact_endpoints_and_bounded_smooth_slope(native, frames):
    state = new_state(frames=frames)
    values = process(native, state, [12000]*(frames+8), [frames+8])
    assert values[0] == 0 and values[frames-1:] == [12000]*9
    assert all(a <= b for a, b in zip(values, values[1:]))
    if frames > 17:
        assert max(abs(b-a) for a,b in zip(values,values[1:])) <= 36
    native.phoneemu_audio_ramp_request(ctypes.byref(state))
    release = process(native,state,[12000]*(frames+8),[frames+8])
    assert release[0] == 12000 and release[frames-1:] == [0]*9
    assert all(a >= b for a,b in zip(release,release[1:]))
    assert state.released == 2 and state.gain == 0


def test_release_during_attack_continues_from_last_applied_gain(native):
    state = new_state(frames=529)
    attack = process(native,state,[12000]*191,[127,64])
    assert 0 < state.gain < 1
    native.phoneemu_audio_ramp_request(ctypes.byref(state))
    first = process(native,state,[12000]*33,[1,32])
    assert first[0] == attack[-1]
    assert all(a >= b for a,b in zip(first,first[1:]))
    remainder = process(native,state,[12000]*600,[256,344])
    assert remainder[-1] == 0 and state.released == 2


def test_release_is_independent_of_callback_partition_and_request_is_idempotent(native):
    whole,split = new_state(),new_state()
    process(native,whole,[32767]*200,[200])
    process(native,split,[32767]*200,[200])
    native.phoneemu_audio_ramp_request(ctypes.byref(whole))
    native.phoneemu_audio_ramp_request(ctypes.byref(split))
    native.phoneemu_audio_ramp_request(ctypes.byref(split))
    expected=process(native,whole,[-32768]*800,[800])
    actual=process(native,split,[-32768]*800,[5,256,64,475])
    assert actual==expected and actual[-20:]==[0]*20
    assert whole.released==split.released==2


def test_stereo_uses_one_gain_per_frame_and_preserves_signed_limits(native):
    state=new_state(channels=2,frames=64)
    output=process(native,state,[32767,-32768]*100,[17,83])
    assert output[:2]==[0,0] and output[126:]==[32767,-32768]*37
    assert all(0 <= left <= 32767 and -32768 <= right <= 0
               and abs(left+right)<=1 for left,right in zip(output[::2],output[1::2]))


def test_stale_chunk_callback_cannot_fade_a_recycled_channel(native):
    callback_type=ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_int)
    callback=callback_type(lambda channel: 0x2222)
    state=new_state()
    state.expected_chunk=0x1111
    state.get_chunk=ctypes.cast(callback,ctypes.c_void_p).value
    values=[12345,-23456]*20
    assert process(native,state,values,[40])==values
    assert state.position==0 and state.gain==0


def test_native_done_reports_completion_without_releasing_python_userdata(native):
    state=new_state()
    native.phoneemu_audio_ramp_done(0,ctypes.byref(state))
    assert state.complete==1
    # The owner can still safely inspect this record until adapter cleanup.
    assert state.channels==1 and state.attack_frames==529


@pytest.mark.parametrize('channels,length',[(0,8),(9,18),(2,6),(1,3)])
def test_invalid_native_frame_extent_leaves_audio_and_state_untouched(native,channels,length):
    state=new_state(channels=channels)
    buffer=(ctypes.c_ubyte*32)(*[17]*32)
    native.phoneemu_audio_ramp_effect(0,buffer,length,ctypes.byref(state))
    assert list(buffer)==[17]*32 and state.position==0 and state.gain==0


def test_detached_native_effect_cannot_modify_later_pcm(native):
    state=new_state()
    native.phoneemu_audio_ramp_done(0,ctypes.byref(state))
    values=[12345,-23456]*20
    assert process(native,state,values,[40])==values
    assert state.complete==1 and state.position==0


@pytest.fixture
def real_mixer(monkeypatch):
    monkeypatch.setenv('SDL_AUDIODRIVER','dummy')
    import pygame
    pygame.mixer.quit()
    # SDL retains reservations across quit/init. Clear earlier test ownership
    # on an empty dummy device, then let each test open its required format.
    def clear_reservations():
        if pygame.mixer.get_init() is None:
            pygame.mixer.init(frequency=22050,size=-16,channels=1,buffer=256,allowedchanges=0)
        pygame.mixer.set_reserved(0)

    clear_reservations()
    pygame.mixer.quit()
    try:
        yield pygame
    finally:
        clear_reservations()
        pygame.mixer.quit()


@pytest.mark.parametrize('buffer_frames',[256,1024])
def test_real_sdl_postmix_attack_and_cancellation_are_smooth_between_callbacks(
        native,real_mixer,buffer_frames):
    from phoneemu.audio.transitions import create
    pygame=real_mixer
    pygame.mixer.init(frequency=22050,size=-16,channels=1,
                      buffer=buffer_frames,allowedchanges=0)
    transitions=create(pygame.mixer)
    library=ctypes.CDLL(str(Path(pygame.__file__).parent/'SDL2_mixer.dll'))
    callback_type=ctypes.CFUNCTYPE(None,ctypes.c_void_p,
                                  ctypes.POINTER(ctypes.c_ubyte),ctypes.c_int)
    captured=[]
    def postmix(userdata,stream,length):
        captured.extend(struct.unpack('<'+'h'*(length//2),ctypes.string_at(stream,length)))
    callback=callback_type(postmix)
    library.Mix_SetPostMix.argtypes=[callback_type,ctypes.c_void_p]
    library.Mix_SetPostMix.restype=None
    library.Mix_SetPostMix(callback,None)
    try:
        sound=pygame.mixer.Sound(buffer=struct.pack('<h',12000)*22050)
        channel=transitions.start(sound,24)
        assert channel is not None
        wait_until(lambda: captured and max(captured)==12000)
        transitions.release(channel,sound,24)
        wait_until(lambda: len(captured)>=20 and captured[-20:]==[0]*20)
        transitions.reap()
        assert captured and max(captured)==12000
        assert captured[0]==0 and captured[-20:]==[0]*20
        # A 256/1024-frame SDL fade can jump by thousands of signed16 units.
        # A 529-frame cubic sample ramp changes this constant by at most35.
        assert max(abs(b-a) for a,b in zip(captured,captured[1:])) <= 36
        assert not channel.get_busy()
    finally:
        library.Mix_SetPostMix(callback_type(),None)
        transitions.close()


def test_real_manager_preserves_reserved_slot_and_resets_only_its_new_slot(native,real_mixer):
    from phoneemu.audio.transitions import create
    pygame=real_mixer
    pygame.mixer.init(frequency=22050,size=-16,channels=1,buffer=256,allowedchanges=0)
    pygame.mixer.set_num_channels(3)
    pygame.mixer.set_reserved(1)
    pygame.mixer.Channel(0).set_volume(.375)
    pygame.mixer.Channel(1).set_volume(.125)
    manager=create(pygame.mixer)
    try:
        pcm=struct.pack('<h',12000)*22050
        sound=pygame.mixer.Sound(buffer=pcm)
        channel=manager.start(sound,24)
        assert channel is not None and pygame.mixer.Channel(1).get_sound() is sound
        assert not pygame.mixer.Channel(0).get_busy()
        assert pygame.mixer.Channel(0).get_volume()==.375
        assert channel.get_volume()==1 and sound.get_raw()==pcm
        assert sound.get_volume()==1
    finally:
        manager.close()
    # Closing this host adapter is not closing a shared/foreign SDL device.
    assert pygame.mixer.get_init()==(22050,-16,1)


def test_real_manager_holds_native_userdata_until_eof_done_and_reap(native,real_mixer):
    from phoneemu.audio.transitions import create
    pygame=real_mixer
    pygame.mixer.init(frequency=22050,size=-16,channels=1,buffer=256,allowedchanges=0)
    manager=create(pygame.mixer)
    try:
        sound=pygame.mixer.Sound(buffer=struct.pack('<h',12000)*1024)
        channel=manager.start(sound,24)
        owner=manager._owners[id(sound)]
        reference=weakref.ref(owner.ramp)
        del owner
        assert reference() is not None
        # SDL publishes channel idle before its effects' Done callbacks run.
        # Wait for actual native detachment without forcing it through reap.
        wait_until(lambda: not channel.get_busy() and reference().complete==1)
        assert not channel.get_busy() and reference().complete==1
        # SDL detached the native pointer; only then may its Python owner go.
        manager.reap()
        assert reference() is None and id(sound) not in manager._owners
    finally:
        manager.close()


def test_recycled_real_slot_never_stops_or_modifies_unrelated_sound(native,real_mixer):
    from phoneemu.audio.transitions import create
    pygame=real_mixer
    pygame.mixer.init(frequency=22050,size=-16,channels=1,buffer=256,allowedchanges=0)
    manager=create(pygame.mixer)
    try:
        old=pygame.mixer.Sound(buffer=struct.pack('<h',12000)*22050)
        channel=manager.start(old,24)
        unrelated=pygame.mixer.Sound(buffer=struct.pack('<h',6789)*22050)
        channel.play(unrelated)
        assert not manager.release(channel,old,24)
        manager.reap()
        assert channel.get_busy() and channel.get_sound() is unrelated
        manager.close()
        assert channel.get_busy() and channel.get_sound() is unrelated
        assert unrelated.get_raw()==struct.pack('<h',6789)*22050
    finally:
        manager.close()


@pytest.mark.parametrize('size',[8,-8])
def test_wrong_real_mixer_format_is_explicitly_rejected(native,real_mixer,size):
    from phoneemu.audio.transitions import TransitionUnavailable,create
    pygame=real_mixer
    pygame.mixer.init(frequency=22050,size=size,channels=1,buffer=256,allowedchanges=0)
    with pytest.raises(TransitionUnavailable,match='signed16'):
        create(pygame.mixer)
    assert pygame.mixer.get_init()==(22050,size,1)


def test_missing_native_extension_has_explicit_fallback_diagnostic(monkeypatch):
    from phoneemu import native_hooks
    from phoneemu.audio.transitions import TransitionUnavailable,create
    monkeypatch.setattr(native_hooks,'_load_library',lambda:(object(),None))
    with pytest.raises(TransitionUnavailable):
        create(object())


def test_already_playing_sound_cannot_replace_its_live_native_context(native,real_mixer):
    from phoneemu.audio.transitions import create
    pygame=real_mixer
    pygame.mixer.init(frequency=22050,size=-16,channels=1,buffer=256,allowedchanges=0)
    manager=create(pygame.mixer)
    try:
        sound=pygame.mixer.Sound(buffer=struct.pack('<h',12000)*22050)
        channel=manager.start(sound,24)
        owner=manager._owners[id(sound)]
        with pytest.raises(ValueError,match='Sound'):
            manager.start(sound,24)
        assert manager._owners[id(sound)] is owner
        assert channel.get_sound() is sound and channel.get_busy()
        assert sound.get_volume()==1 and not owner.ramp.complete
    finally:
        manager.close()


def test_changed_mixer_format_is_rejected_before_new_sound_or_old_owner_mutation(
        native,real_mixer):
    from phoneemu.audio.transitions import TransitionUnavailable,create
    pygame=real_mixer
    pygame.mixer.init(frequency=22050,size=-16,channels=1,buffer=256,allowedchanges=0)
    manager=create(pygame.mixer)
    try:
        old=pygame.mixer.Sound(buffer=struct.pack('<h',12000)*22050)
        channel=manager.start(old,24)
        owner=manager._owners[id(old)]
        new=pygame.mixer.Sound(buffer=struct.pack('<h',6789)*22050)
        new.set_volume(.5)
        manager.mixer=SimpleNamespace(get_init=lambda:(48000,-16,2))
        with pytest.raises(TransitionUnavailable,match='format'):
            manager.start(new,24)
        assert manager._owners[id(old)] is owner
        assert channel.get_sound() is old and channel.get_busy()
        assert new.get_volume()==.5
    finally:
        manager.close()
