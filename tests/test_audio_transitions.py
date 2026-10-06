"""Opt-in host fades preserve ownership, native completion and legacy playback."""
from array import array
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest

from phoneemu.audio import HostAudio


RATE = 8000
PCM = bytes(RATE * 2)


class Channel:
    def __init__(self):
        self.current = None
        self.fading = False
        self.stops = 0
        self.fades = []
        self.volume = 1.0

    def get_sound(self):
        return self.current

    def get_busy(self):
        return self.current is not None

    def get_volume(self):
        return self.volume

    def stop(self):
        self.stops += 1
        self.current, self.fading = None, False

    def fadeout(self, milliseconds):
        self.fades.append(milliseconds)
        self.fading = True


class Sound:
    def __init__(self, mixer):
        self.mixer = mixer
        self.play_options = []

    def play(self, **options):
        self.play_options.append(options)
        channel = next((row for row in self.mixer.slots if not row.get_busy()), None)
        if channel is not None:
            channel.current, channel.fading = self, False
            channel.volume = 1.0
        return channel


class Mixer:
    """Actual fixed-slot ownership, with asynchronous fade completion controlled."""
    def __init__(self, slots=4):
        self.slots = [Channel() for _ in range(slots)]
        self.sounds = []
        self.initialized = (RATE, -16, 1)
        self.initializations = []
        self.quits = 0

    def get_init(self):
        return self.initialized

    def get_driver(self):
        return 'fixture'

    def init(self, **options):
        self.initializations.append(options)
        self.initialized = (options['frequency'], options['size'], options['channels'])

    def get_num_channels(self):
        return len(self.slots)

    def Sound(self, *, file):
        sound = Sound(self)
        self.sounds.append(sound)
        return sound

    def complete_fades(self):
        for channel in self.slots:
            if channel.fading:
                channel.current, channel.fading = None, False

    def quit(self):
        self.quits += 1
        self.initialized = None


@pytest.fixture
def output(tmp_path):
    sink = HostAudio(dict(sample_rate=RATE, volume=1.0, wav_dump=False,
                          keyclick_fallback=False), lambda *args, **kwargs: None, tmp_path)
    yield sink
    sink.close()


@pytest.fixture
def mixer(monkeypatch):
    value = Mixer()
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=value))
    return value


def test_opt_in_incoming_fade_and_outgoing_policy_are_independent(output, mixer):
    assert output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    first, sound = output.channels['ring']
    assert sound.play_options == [{'fade_ms': 50}]
    assert len(output.channels['ring']) == 2
    assert output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=17)
    second, replacement = output.channels['ring']
    assert first.fades == [50] and first.stops == 0 and first.get_busy()
    assert replacement.play_options == [{'fade_ms': 17}] and second is not first
    assert output._channel_transitions['ring'] == 17
    assert (first, sound) in output._fading_channels
    output.stop('ring')
    assert second.fades == [17] and second.stops == 0
    assert not output.channels and not output._channel_transitions
    assert output.counts['faded_stops'] == 2


def test_replacing_faded_clip_with_legacy_clip_fades_only_outgoing(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    previous, _ = output.channels['ring']
    output.firmware_pcm_clip(PCM, RATE, channel='ring')
    current, sound = output.channels['ring']
    assert previous.fades == [50] and previous.stops == 0
    assert sound.play_options == [{}]
    assert output._channel_transitions.get('ring', 0) == 0
    output.stop('ring')
    assert current.stops == 1 and not current.fades


def test_replacing_legacy_clip_with_faded_clip_stops_only_outgoing(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='ring')
    previous, _ = output.channels['ring']
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    current, sound = output.channels['ring']
    assert previous.stops == 1 and not previous.fades
    assert sound.play_options == [{'fade_ms': 50}]
    assert not output._fading_channels
    assert current.get_busy()


@pytest.mark.parametrize('api', ['firmware_pcm', 'firmware_pcm_clip', 'firmware_tone'])
def test_default_existing_api_keeps_immediate_replacement_and_stop(output, mixer, api):
    submit = (lambda: output.firmware_tone([440], 80, channel='old')) if api == 'firmware_tone' else (
        lambda: getattr(output, api)(PCM, RATE, channel='old'))
    assert submit()
    previous, _ = output.channels['old']
    assert submit()
    current, sound = output.channels['old']
    assert previous.stops == 1 and not previous.fades
    assert sound.play_options == [{}] and not output._fading_channels
    stops_before = current.stops  # SDL reuses the just-freed channel slot.
    output.stop('old')
    assert current.stops == stops_before + 1 and not current.fades


def test_finish_drains_and_explicit_stop_finished_uses_saved_policy(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    playing, _ = output.channels['ring']
    output.finish('ring')
    assert playing.get_busy() and not playing.fades and not playing.stops
    assert output.finishing == {'ring'}
    output.stop_finished()
    assert playing.fades == [50] and playing.get_busy()
    assert not output.finishing and not output.channels


def test_new_sound_retires_draining_channel_using_its_own_policy(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    previous, _ = output.channels['ring']
    output.finish('ring')
    output.firmware_pcm_clip(PCM, RATE, channel='next', transition_ms=17)
    current, sound = output.channels['next']
    assert previous.fades == [50] and previous.stops == 0
    assert sound.play_options == [{'fade_ms': 17}]
    assert set(output.channels) == {'next'} and not output.finishing
    output.stop('next')
    assert current.fades == [17]


def test_fade_policy_is_local_to_the_selected_logical_channel(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='faded', transition_ms=50)
    faded, _ = output.channels['faded']
    output.firmware_pcm_clip(PCM, RATE, channel='legacy')
    legacy, _ = output.channels['legacy']
    output.stop('legacy')
    assert legacy.stops == 1 and not legacy.fades
    assert faded.get_busy() and not faded.fades
    output.stop('faded')
    assert faded.fades == [50]


@pytest.mark.parametrize('transition', [-1, 1001, True, False, 1.5, None, '50', float('inf')])
@pytest.mark.parametrize('muted', [False, True])
def test_invalid_transition_is_rejected_before_output_even_when_muted(output, transition, muted):
    output.config['enabled'] = not muted
    with pytest.raises(ValueError, match='transition'):
        output.firmware_pcm_clip(PCM, RATE, transition_ms=transition)
    assert output.frames_written == 0 and not output.counts
    assert output._mixer is None and not output.channels
    assert not output._channel_transitions and not output._fading_channels


@pytest.mark.parametrize('muted', [{'enabled': False}, {'volume': 0.0}])
def test_valid_fade_does_not_open_output_or_retain_handles_when_muted(output, muted):
    output.config.update(muted)
    assert not output.firmware_pcm_clip(PCM, RATE, transition_ms=50)
    assert output.counts == {'muted': 1} and output._mixer is None
    assert not output.channels and not output._channel_transitions and not output._fading_channels


@pytest.mark.parametrize('transition', [0, 50, 1000])
def test_transition_does_not_change_headless_pcm_or_sample_extent(output, transition):
    output.config['playback'] = False
    output.config['wav_dump'] = True
    values = array('h', [-1234, 0, 5678] * 100)
    if sys.byteorder != 'little':
        values.byteswap()
    assert output.firmware_pcm_clip(values.tobytes(), RATE, transition_ms=transition)
    output.close()
    import wave
    with wave.open(str(output.wav_path), 'rb') as wav:
        assert wav.getnframes() == 300 and wav.readframes(300) == values.tobytes()
    assert not output.channels and not output._channel_transitions and not output._fading_channels


def test_expired_fader_reused_by_another_owner_is_never_stopped(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    old_channel, old_sound = output.channels['ring']
    output.stop('ring')
    assert (old_channel, old_sound) in output._fading_channels
    # SDL channel objects identify a reusable slot; the old Sound no longer owns it.
    foreign = Sound(mixer)
    old_channel.current, old_channel.fading = foreign, False
    output.firmware_pcm_clip(PCM, RATE, channel='new', transition_ms=50)
    assert (old_channel, old_sound) not in output._fading_channels
    output.close()
    assert old_channel.current is foreign and old_channel.stops == 0
    assert not output._fading_channels and not output._channel_transitions
    assert mixer.quits == 0  # An externally initialized mixer is still external.


def test_saturated_mixer_has_bounded_faders_and_recovers_after_completion(output, monkeypatch):
    fixed = Mixer(slots=2)
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=fixed))
    for _ in range(40):
        assert output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
        assert len(output._fading_channels) <= len(fixed.slots)
        assert len(output._channel_transitions) <= len(output.channels)
    assert output.counts['played'] == 40 and output.counts['transition_capacity_cuts'] == 38
    assert not output.counts['device_busy']
    assert len(output._fading_channels) == 1 and set(output.channels) == {'ring'}
    old_faders = list(output._fading_channels)
    fixed.complete_fades()
    assert output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    assert not any(owner in output._fading_channels for owner in old_faders)
    assert len(output._fading_channels) == 1 and output.counts['played'] == 41
    output.close()
    assert not output.channels and not output._fading_channels and not output._channel_transitions
    assert not any(slot.get_busy() for slot in fixed.slots)


def test_capacity_recovery_cuts_only_a_retiring_owned_sound(output, monkeypatch):
    fixed = Mixer(slots=2)
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=fixed))
    foreign = Sound(fixed)
    fixed.slots[0].current = foreign
    output.firmware_pcm_clip(PCM, RATE, channel='old', transition_ms=50)
    previous, _ = output.channels['old']
    output.stop('old')
    output.firmware_pcm_clip(PCM, RATE, channel='new', transition_ms=50)
    assert previous.stops == 1 and output.counts['transition_capacity_cuts'] == 1
    assert output.channels['new'][0] is previous
    output.close()
    assert fixed.slots[0].current is foreign and fixed.slots[0].stops == 0


def test_full_foreign_mixer_returns_host_busy_without_stealing_a_channel(output, monkeypatch):
    fixed = Mixer(slots=2)
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=fixed))
    for channel in fixed.slots:
        channel.current = Sound(fixed)
    assert output.firmware_pcm_clip(PCM, RATE, transition_ms=50)
    assert output.counts['device_busy'] == 1 and not output.errors
    assert not output.channels and not output._fading_channels and not output._channel_transitions
    output.close()
    assert all(channel.get_busy() and not channel.stops for channel in fixed.slots)


def test_zero_volume_incoming_owner_is_stopped_instead_of_unfinishable_fade(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    playing, _ = output.channels['ring']
    # SDL skips fadeout at volume zero; retaining this incoming ramp could
    # otherwise make an already-cancelled sound become audible later.
    playing.volume = 0.0
    output.stop('ring')
    assert playing.stops == 1 and not playing.fades and not playing.get_busy()
    assert not output.counts['faded_stops']
    assert not output.channels and not output._fading_channels and not output._channel_transitions


def test_failed_fade_releases_owned_sound_without_raising_into_device(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    playing, _ = output.channels['ring']
    def unavailable(milliseconds):
        raise RuntimeError('Fixture transition failure')
    playing.fadeout = unavailable
    output.stop('ring')
    assert playing.stops == 1 and not playing.get_busy()
    assert output.errors[-1]['stage'] == 'stop'
    assert not output.channels and not output._fading_channels and not output._channel_transitions


def test_close_immediately_retires_active_and_fading_owned_handles_once(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    previous, _ = output.channels['ring']
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    current, _ = output.channels['ring']
    output.finish('ring')
    output.close()
    assert previous.fades == [50] and current.fades == []
    assert previous.stops == current.stops == 1
    assert not output.channels and not output.finishing
    assert not output._fading_channels and not output._channel_transitions
    output.close()
    assert previous.stops == current.stops == 1


def test_close_does_not_stop_recycled_active_opt_in_channel(output, mixer):
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    playing, _ = output.channels['ring']
    foreign = Sound(mixer)
    playing.current = foreign
    output.close()
    assert playing.current is foreign and playing.stops == 0
    assert not output.channels and not output._channel_transitions and not output._fading_channels


@pytest.mark.parametrize('buffer_frames', [-1, 0, 16, 33, 255, 16384,
                                         True, False, 512.0, None, '256'])
def test_audio_constructor_rejects_invalid_callback_size_before_output(tmp_path, buffer_frames):
    with pytest.raises(ValueError, match='buffer_frames'):
        HostAudio(dict(buffer_frames=buffer_frames), lambda *args, **kwargs: None, tmp_path)
    assert not (tmp_path/'audio.wav').exists()


@pytest.mark.parametrize('host_class', ['HostAudio', 'W5200Audio'])
@pytest.mark.parametrize('options,expected', [({}, 512), ({'buffer_frames': 256}, 256),
                                            ({'buffer_frames': 8192}, 8192)])
def test_owned_mixer_receives_valid_callback_size_without_changing_defaults(
        tmp_path, monkeypatch, host_class, options, expected):
    from w5200.sound import W5200Audio
    cls = HostAudio if host_class == 'HostAudio' else W5200Audio
    owned = Mixer()
    owned.initialized = None
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=owned))
    sink = cls(dict(sample_rate=RATE, wav_dump=False, **options),
               lambda *args, **kwargs: None, tmp_path)
    try:
        assert sink.firmware_pcm_clip(PCM, RATE)
        assert len(owned.initializations) == 1
        assert owned.initializations[0]['buffer'] == expected
        assert owned.initializations[0]['allowedchanges'] == 0
        assert owned.initialized == (RATE, -16, 1)
    finally:
        sink.close()
    assert owned.quits == 1


def test_selected_callback_size_does_not_reinitialize_or_close_foreign_mixer(tmp_path, mixer):
    mixer.initialized = (44100, -16, 2)
    sink = HostAudio(dict(sample_rate=RATE, buffer_frames=256, wav_dump=False),
                     lambda *args, **kwargs: None, tmp_path)
    try:
        assert sink.firmware_pcm_clip(PCM, RATE, transition_ms=50)
        assert not mixer.initializations and mixer.initialized == (44100, -16, 2)
    finally:
        sink.close()
    assert mixer.quits == 0 and mixer.initialized == (44100, -16, 2)


@pytest.fixture(scope='module')
def ot_image():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the supported external raw image')
    return Path(filename)


@pytest.mark.parametrize('options,expected', [({}, 256), ({'buffer_frames': 512}, 512)])
def test_ot_phone_selects_shorter_default_but_retains_host_override(ot_image, tmp_path, options, expected):
    from ot715.machine import OT715Machine
    from ot715.state import dispose
    machine = OT715Machine(ot_image, output_dir=tmp_path, nvram=tmp_path/'phone.nv',
                           fresh_nvram=True, audio_config=dict(playback=False, **options))
    try:
        assert machine.host_audio.config['buffer_frames'] == expected
        assert machine.time == 0 and machine.cpu.reg(15) == 0
        assert machine.host_audio.frames_written == 0 and machine.host_audio._mixer is None
    finally:
        dispose(machine)


@pytest.mark.parametrize('host_class', ['HostAudio', 'W5200Audio'])
def test_state_graph_omits_active_and_retiring_host_handles(tmp_path, mixer, host_class):
    from phoneemu.savestates import StateGraph
    from w5200.sound import W5200Audio
    cls = HostAudio if host_class == 'HostAudio' else W5200Audio
    sink = cls(dict(sample_rate=RATE, wav_dump=False), lambda *args, **kwargs: None, tmp_path)
    try:
        sink.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
        sink.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
        assert sink.channels and sink._channel_transitions and sink._fading_channels
        adapter = SimpleNamespace(CLASSES=('phoneemu.audio.host.HostAudio',
                                          'w5200.sound.W5200Audio'), EXCLUDED={})
        graph = StateGraph(adapter)
        root = graph.encode(sink)
        attributes = graph.nodes[root['ref']]['attrs']
        assert not {'channels', '_channel_transitions', '_fading_channels'} & attributes.keys()
        assert len(sink.channels) == len(sink._fading_channels) == 1
        assert all(not channel.stops for channel in mixer.slots)
    finally:
        sink.close()


def test_actual_sdl_fades_asynchronously_then_close_is_immediate(output, monkeypatch):
    import pygame
    pygame.mixer.quit()
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    pygame.mixer.init(frequency=RATE, size=-16, channels=1, buffer=64, allowedchanges=0)
    pygame.mixer.set_num_channels(2)
    try:
        assert output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
        previous, previous_sound = output.channels['ring']
        # Allow a real callback to move the incoming ramp beyond volume zero.
        time.sleep(0.03)
        assert output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
        current, _ = output.channels['ring']
        assert current.get_busy() and current.get_sound() is not previous_sound
        assert output.counts['played'] == 2 and len(output._fading_channels) == 1
        deadline = time.monotonic() + 0.5
        while previous.get_sound() is previous_sound and time.monotonic() < deadline:
            time.sleep(0.005)
        assert previous.get_sound() is not previous_sound
        output.close()
        assert not pygame.mixer.get_busy() and not output.channels
        assert not output._fading_channels and not output._channel_transitions
        assert pygame.mixer.get_init() == (RATE, -16, 1)
        assert not output.errors
    finally:
        output.close()
        pygame.mixer.quit()
