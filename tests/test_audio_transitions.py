"""Opt-in host fades preserve ownership, native completion and legacy playback."""
from array import array
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import wave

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
        self.volume_sets = []
        self.fade_target = None
        self.fade_in = False

    def get_sound(self):
        return self.current

    def get_busy(self):
        return self.current is not None

    def get_volume(self):
        return self.volume

    def set_volume(self, value):
        self.volume_sets.append(value)
        self.volume = value

    def _start(self, sound, options):
        self.current, self.fading = sound, False
        sound.started_volumes.append(sound.volume)
        self.fade_in = bool(options.get('fade_ms'))
        # SDL snapshots the existing slot gain before an incoming fade.
        self.fade_target = self.volume if self.fade_in else None

    def play(self, sound, **options):
        sound.play_options.append(options)
        sound.play_routes.append('channel')
        self._start(sound, options)

    def stop(self):
        self.stops += 1
        self.current, self.fading = None, False
        self.fade_in = False

    def fadeout(self, milliseconds):
        self.fades.append(milliseconds)
        self.fading = True


class Sound:
    def __init__(self, mixer):
        self.mixer = mixer
        self.play_options = []
        self.play_routes = []
        self.data = None
        self.volume = 1.0
        self.volume_sets = []
        self.started_volumes = []

    def set_volume(self, value):
        self.volume_sets.append(value)
        self.volume = value

    def play(self, **options):
        self.play_options.append(options)
        self.play_routes.append('sound')
        channel = next((row for row in self.mixer.slots[self.mixer.reserved:]
                        if not row.get_busy()), None)
        if channel is not None:
            channel._start(self, options)
            # pygame Sound.play resets volume after SDL has captured its target.
            channel.volume = 1.0
        return channel


class Mixer:
    """Actual fixed-slot ownership, with asynchronous fade completion controlled."""
    def __init__(self, slots=4):
        self.slots = [Channel() for _ in range(slots)]
        self.sounds = []
        self.initialized = None
        self.initializations = []
        self.quits = 0
        self.reserved = 0

    def get_init(self):
        return self.initialized

    def get_driver(self):
        return 'fixture'

    def init(self, **options):
        self.initializations.append(options)
        self.initialized = (options['frequency'], options['size'], options['channels'])

    def get_num_channels(self):
        return len(self.slots)

    def find_channel(self, force=False):
        assert not force  # Free-only allocation must not steal another owner.
        return next((row for row in self.slots if not row.get_busy()), None)

    def Sound(self, *, file):
        sound = Sound(self)
        with wave.open(file, 'rb') as wav:
            sound.data = wav.readframes(wav.getnframes())
        self.sounds.append(sound)
        return sound

    def complete_attacks(self):
        for channel in self.slots:
            if channel.current is not None and channel.fade_in and not channel.fading:
                channel.volume, channel.fade_in = channel.fade_target, False

    def complete_fades(self):
        for channel in self.slots:
            if channel.fading:
                channel.current, channel.fading = None, False
                channel.volume, channel.fade_in = 0.0, False

    def natural_end(self, channel):
        channel.current, channel.fading, channel.fade_in = None, False, False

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


@pytest.mark.parametrize('stale_volume', [0.0, 0.25, 0.0625])
def test_opt_in_attack_targets_full_gain_before_reusing_attenuated_slot(output, mixer, stale_volume):
    free = mixer.slots[0]
    free.volume = stale_volume
    assert output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    playing, sound = output.channels['ring']
    assert playing is free and sound.play_routes == ['channel']
    assert playing.fade_target == 1.0 and playing.volume_sets == [1.0]
    mixer.complete_attacks()
    assert playing.get_volume() == 1.0


def test_fixture_captures_sound_play_reset_occurring_after_fade_target_snapshot():
    mixer = Mixer(slots=1)
    mixer.slots[0].volume = 0.25
    sound = Sound(mixer)
    channel = sound.play(fade_ms=50)
    assert channel.get_volume() == 1.0  # The temporary reset hides the stale target.
    mixer.complete_attacks()
    assert channel.get_volume() == 0.25


def test_opt_in_repeated_natural_end_and_cancel_reuse_keep_gain_and_pcm_level(output, monkeypatch):
    fixed = Mixer(slots=1)
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=fixed))
    output.config['volume'] = 0.3
    source = array('h', [10000] * 80)
    if sys.byteorder != 'little':
        source.byteswap()
    for index in range(8):
        assert output.firmware_pcm_clip(source.tobytes(), RATE, channel='ring', transition_ms=50)
        playing, sound = output.channels['ring']
        fixed.complete_attacks()
        assert playing.get_volume() == 1.0 and playing.fade_target == 1.0
        values = array('h')
        values.frombytes(sound.data)
        if sys.byteorder != 'little':
            values.byteswap()
        assert list(values) == [3000] * 80 and output.config['volume'] == 0.3
        # Emulate a residual partial gain, left either by natural early ending
        # or by cancellation during an attack. The following clip must recover.
        playing.volume *= 0.25
        if index % 2:
            output.stop('ring')
            fixed.complete_fades()
        else:
            output.finish('ring')
            fixed.natural_end(playing)
    assert output.counts['played'] == 8 and not output.errors


def test_gain_reset_touches_only_a_free_slot_and_default_route_stays_legacy(output, mixer):
    foreign = Sound(mixer)
    mixer.slots[0].current, mixer.slots[0].volume = foreign, 0.4
    mixer.slots[1].volume = 0.25
    output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    assert output.channels['ring'][0] is mixer.slots[1]
    assert mixer.slots[0].volume == 0.4 and not mixer.slots[0].volume_sets
    output.stop('ring')
    mixer.complete_fades()
    output.firmware_pcm_clip(PCM, RATE, channel='legacy')
    playing, sound = output.channels['legacy']
    assert sound.play_routes == ['sound'] and sound.play_options == [{}]
    assert playing.get_volume() == 1.0


def test_foreign_mixer_silent_allocation_preserves_reservations_and_gain(output, mixer):
    mixer.initialized = (RATE, -16, 1)
    mixer.reserved = 1
    reserved, free = mixer.slots[:2]
    reserved.volume, free.volume = 0.375, 0.25
    assert output.firmware_pcm_clip(PCM, RATE, channel='ring', transition_ms=50)
    playing, sound = output.channels['ring']
    assert playing is free and not output._owns_mixer
    assert sound.play_routes == ['sound', 'channel']
    assert sound.play_options == [{}, {'fade_ms': 50}]
    assert sound.started_volumes == [0.0, 0.0]  # Neither primer can escape unmuted.
    assert sound.volume_sets == [0.0, 1.0] and sound.volume == 1.0
    assert free.volume_sets == [1.0] and free.fade_target == 1.0
    mixer.complete_attacks()
    assert free.get_volume() == 1.0
    assert reserved.volume == 0.375 and not reserved.get_busy()
    assert not reserved.volume_sets and mixer.reserved == 1
    output.close()
    assert mixer.quits == 0 and mixer.initialized == (RATE, -16, 1)


def test_foreign_mixer_with_only_reserved_free_slots_reports_busy(output, mixer):
    mixer.initialized = (RATE, -16, 1)
    mixer.reserved = len(mixer.slots)
    assert output.firmware_pcm_clip(PCM, RATE, transition_ms=50)
    assert output.counts['device_busy'] == 1 and not output.errors
    assert not output.channels and not output._fading_channels
    assert not any(slot.get_busy() or slot.volume_sets for slot in mixer.slots)
    sound = mixer.sounds[-1]
    assert sound.play_options == [{}] and sound.volume_sets == [0.0, 1.0]
    assert sound.volume == 1.0 and mixer.reserved == len(mixer.slots)


def test_foreign_mixer_failed_restart_stops_muted_primer_before_restoring_sound_gain(output, mixer):
    mixer.initialized = (RATE, -16, 1)
    playing = mixer.slots[0]
    original_stop, original_play = playing.stop, playing.play
    stop_levels = []

    def failed_restart(sound, **options):
        original_play(sound, **options)
        raise RuntimeError('Fixture incoming fade failure')

    def observe_stop():
        stop_levels.append(playing.current.volume)
        original_stop()

    playing.play, playing.stop = failed_restart, observe_stop
    assert output.firmware_pcm_clip(PCM, RATE, transition_ms=50)
    sound = mixer.sounds[-1]
    assert stop_levels == [0.0] and not playing.get_busy()
    assert sound.volume == 1.0 and sound.volume_sets == [0.0, 1.0]
    assert not output.channels and not output._fading_channels
    assert output.errors[-1] == dict(stage='playback', reason='Fixture incoming fade failure')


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
    mixer.initialized = (RATE, -16, 1)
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
    fixed.initialized = (RATE, -16, 1)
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
        assert not {'channels', '_channel_transitions', '_fading_channels',
                    '_sample_transitions', '_sample_transitions_checked'} & attributes.keys()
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
            output.service()  # SDL effects cannot halt a channel inside its audio lock.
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


@pytest.mark.parametrize('stale_volume', [0.0, 0.25])
@pytest.mark.parametrize('mixer_owner', [False, True])
def test_actual_sdl_reused_fade_target_recovers_without_changing_pcm_gain(
        tmp_path, monkeypatch, stale_volume, mixer_owner):
    import pygame
    pygame.mixer.quit()
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    if not mixer_owner:
        pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=256, allowedchanges=0)
    sink = HostAudio(dict(sample_rate=22050, buffer_frames=256, volume=0.3, wav_dump=False),
                     lambda *args, **kwargs: None, tmp_path)
    values = array('h', [10000] * 11025)
    if sys.byteorder != 'little':
        values.byteswap()
    try:
        if mixer_owner:
            assert sink.firmware_pcm_clip(values.tobytes(), 22050, channel='prime')
            sink.stop('prime')
        pygame.mixer.set_num_channels(1)
        pygame.mixer.Channel(0).set_volume(stale_volume)
        assert sink.firmware_pcm_clip(values.tobytes(), 22050, channel='ring',
                                      level=0.5, transition_ms=24)
        playing, sound = sink.channels['ring']
        assert sink._owns_mixer is mixer_owner
        # Sound.play's temporary post-start reset can report one immediately,
        # even though SDL will later return to a stale fade target. Observe
        # steady gain after several actual mixer callbacks, not that first read.
        time.sleep(0.08)
        assert playing.get_busy() and playing.get_sound() is sound
        assert playing.get_volume() == pytest.approx(1.0, abs=1/128)
        raw = array('h')
        raw.frombytes(sound.get_raw())
        if sys.byteorder != 'little':
            raw.byteswap()
        assert list(raw) == [1500] * 11025
        assert sink.config['volume'] == 0.3
        sink.finish('ring')
        assert playing.get_busy() and sink.finishing == {'ring'}
        sink.close()
        if mixer_owner:
            assert pygame.mixer.get_init() is None
        else:
            assert not playing.get_busy() and not pygame.mixer.get_busy()
        assert not sink.errors
    finally:
        sink.close()
        pygame.mixer.quit()


def test_actual_sdl_foreign_mixer_reserved_slot_remains_available_to_its_owner(tmp_path, monkeypatch):
    import pygame
    pygame.mixer.quit()
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=256, allowedchanges=0)
    pygame.mixer.set_num_channels(2)
    pygame.mixer.set_reserved(1)
    sink = HostAudio(dict(sample_rate=22050, buffer_frames=256, volume=0.3, wav_dump=False),
                     lambda *args, **kwargs: None, tmp_path)
    values = array('h', [10000] * 11025)
    if sys.byteorder != 'little':
        values.byteswap()
    try:
        reserved, available = pygame.mixer.Channel(0), pygame.mixer.Channel(1)
        reserved.set_volume(0.375)
        available.set_volume(0.25)
        assert sink.firmware_pcm_clip(values.tobytes(), 22050, channel='ring', transition_ms=24)
        playing, sound = sink.channels['ring']
        time.sleep(0.08)
        assert available.get_sound() is sound and playing.get_sound() is sound
        assert playing.get_volume() == pytest.approx(1.0, abs=1/128)
        assert not reserved.get_busy() and reserved.get_volume() == 0.375
        assert not sink._owns_mixer and not sink.errors
        sink.close()
        assert not pygame.mixer.get_busy() and pygame.mixer.get_init() == (22050, -16, 1)
        assert reserved.get_volume() == 0.375
        # Automatic allocation still skips the reservation after host close.
        probe = pygame.mixer.Sound(buffer=values.tobytes())
        assert probe.play() is not None
        assert available.get_sound() is probe and not reserved.get_busy()
    finally:
        sink.close()
        pygame.mixer.set_reserved(0)  # SDL retains reservations across mixer quit/init.
        pygame.mixer.quit()


def test_actual_sdl_short_prefades_natural_end_and_cancel_reuse_do_not_accumulate_loss(tmp_path, monkeypatch):
    import pygame
    pygame.mixer.quit()
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=256, allowedchanges=0)
    pygame.mixer.set_num_channels(1)
    sink = HostAudio(dict(sample_rate=22050, buffer_frames=256, volume=0.3, wav_dump=False),
                     lambda *args, **kwargs: None, tmp_path)
    short, steady = array('h', [10000] * 44), array('h', [10000] * 4410)
    if sys.byteorder != 'little':
        short.byteswap()
        steady.byteswap()
    residuals = []

    def wait_idle(playing):
        deadline = time.monotonic() + 0.5
        while playing.get_busy() and time.monotonic() < deadline:
            sink.service()
            time.sleep(0.003)
        assert not playing.get_busy()

    try:
        for index in range(4):
            # Ending before a 24ms attack completes leaves an attenuated free
            # slot. The next clip must not inherit that attack's residual gain.
            assert sink.firmware_pcm_clip(short.tobytes(), 22050, channel='ring', transition_ms=24)
            playing, _ = sink.channels['ring']
            wait_idle(playing)
            residuals.append(playing.get_volume())
            assert sink.firmware_pcm_clip(steady.tobytes(), 22050, channel='ring', transition_ms=24)
            playing, sound = sink.channels['ring']
            time.sleep(0.08)
            assert playing.get_busy() and playing.get_sound() is sound
            assert playing.get_volume() == pytest.approx(1.0, abs=1/128)
            if index % 2:
                sink.stop('ring')
            else:
                sink.finish('ring')
                assert playing.get_busy() and sink.finishing == {'ring'}
            wait_idle(playing)
        if sink._sample_transitions is not None:
            assert residuals == [1.0] * 4  # Envelope gain lives in the sample effect.
        else:
            assert any(value < 0.99 for value in residuals)
        assert sink.config['volume'] == 0.3 and sink.counts['played'] == 8
        assert sink.counts['faded_stops'] == 2 and not sink.errors
        sink.close()
        assert not pygame.mixer.get_busy() and not sink.channels
    finally:
        sink.close()
        pygame.mixer.quit()
