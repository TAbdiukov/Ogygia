"""Host PCM output/capture independent of a handset or firmware protocol.

Sound devices submit decoded PCM, tones or scores. Output failure is diagnostic
only; it never supplies success/failure responses to an emulated sound device.
"""
from __future__ import annotations

from array import array
from collections import Counter, deque
import io
import math
from pathlib import Path
import sys
import wave

from .codecs import _pcm_bytes, _wav_bytes, decode_smaf_wave, synthesize_tone

DEFAULT_AUDIO = dict(enabled=True, volume=0.25, playback=True, keyclick_fallback=True,
                     sample_rate=22050, click_frequency=1000, click_duration_ms=45,
                     wav_dump=True)

# A short host presentation ramp for interruptions and restored playback.
# The optional native effect applies it per sample, independent of callback size.
# Device adapters explicitly select this host policy; it is not guest latency.
SHORT_TRANSITION_MS = 24


class HostAudio:
    def __init__(self, config, trace, output):
        source = config.get('audio', config)
        self.config = {**DEFAULT_AUDIO, **source}
        self.trace = trace
        self.output = Path(output)
        self.sample_rate = self.config['sample_rate']
        # Reuse synthesis validation without opening a host device.
        synthesize_tone([self.config['click_frequency']], self.config['click_duration_ms'],
                        self.sample_rate, self.config['volume'])
        buffer_frames = self.config.get('buffer_frames', 512)
        if (type(buffer_frames) is not int or not 32 <= buffer_frames <= 8192
                or buffer_frames & (buffer_frames - 1)):
            raise ValueError('Audio buffer_frames must be a power of two from 32 through 8192')
        self.pressed = set()
        self.counts = Counter()
        self.errors = deque(maxlen=16)
        self.recent = deque(maxlen=32)
        self.channels = {}
        self.finishing = set()
        self._channel_transitions = {}
        self._fading_channels = []
        self._pcm_streams = {}  # Host presentation only; device owns saved PCM/time.
        self._pcm_output = None
        self._pcm_output_checked = False
        self.closed = False
        self.backend = 'unopened' if self.config['playback'] else 'headless'
        self.driver = None
        self._mixer = None
        self._owns_mixer = False
        self._sample_transitions = None
        self._sample_transitions_checked = False
        self._oscillators = None
        self._oscillators_checked = False
        self._writer = None
        self._dump_failed = False
        self.wav_path = self.output / 'audio.wav'
        self.frames_written = 0
        self.trace('audio', 'configuration', **self.config,
                   fallback_description='Configured host key click; not a decoded handset tone')

    def _error(self, stage, error):
        row = dict(stage=stage, reason=str(error))
        self.errors.append(row)
        self.counts['errors'] += 1
        self.trace('audio', 'output_unavailable', **row)

    def _prune_fading(self):
        if self._sample_transitions is not None:
            self._sample_transitions.reap()
        if self._oscillators is not None:
            self._oscillators.reap()
        # SDL channel indices are recyclable. A retained wrapper must never
        # stop a newer sound that has since acquired the same mixer slot.
        self._fading_channels[:] = [(playing, sound) for playing, sound in self._fading_channels
            if playing.get_busy() and playing.get_sound() is sound]

    def _retire(self, previous, transition_ms, *, immediate=False):
        playing, sound = previous
        if not playing.get_busy() or playing.get_sound() is not sound:
            return
        if not transition_ms:
            playing.stop()
            return
        # SDL_mixer cannot schedule fadeout at zero channel volume. Stop that
        # inaudible owner immediately, or it could later resume its fade-in.
        if immediate or playing.get_volume() <= 0:
            playing.stop()
            return
        try:
            if not ((self._oscillators is not None
                    and self._oscillators.release(playing, sound, transition_ms))
                    or (self._sample_transitions is not None
                    and self._sample_transitions.release(playing, sound, transition_ms))):
                playing.fadeout(transition_ms)
        except Exception:
            playing.stop()
            raise
        self._fading_channels.append(previous)
        self.counts['faded_stops'] += 1

    def _sample_transition_manager(self):
        if not self._sample_transitions_checked:
            from .transitions import create, TransitionUnavailable
            self._sample_transitions_checked = True
            try:
                self._sample_transitions = create(self._mixer)
                self.trace('audio', 'sample_transitions_enabled',
                           format=self._mixer.get_init(), policy='per-sample host smoothstep')
            except TransitionUnavailable as error:
                # Source runs without the optional helper/compatible device
                # retain SDL's coarse transitions, with an explicit diagnostic.
                self.counts['transition_fallbacks'] += 1
                self.trace('audio', 'sample_transitions_unavailable', reason=str(error),
                           fallback='SDL callback-quantized fades')
        return self._sample_transitions

    def _start_sound(self, sound, transition_ms):
        if not transition_ms:
            return sound.play()
        manager = self._sample_transition_manager()
        if manager is not None:
            return manager.start(sound, transition_ms)
        # Automatic Sound allocation respects reserved slots, unlike
        # find_channel. For a foreign mixer, prime only this new/unshared Sound
        # silently, then restart it with the corrected fade target. Never reset
        # another owner's reservations, gain or busy channel.
        if not self._owns_mixer:
            sound.set_volume(0.0)
            playing = None
            try:
                playing = sound.play()
                if playing is not None:
                    playing.set_volume(1.0)
                    playing.play(sound, fade_ms=transition_ms)
                return playing
            except Exception:
                if playing is not None and playing.get_sound() is sound:
                    playing.stop()
                raise
            finally:
                sound.set_volume(1.0)
        playing = self._mixer.find_channel()
        if playing is None:
            return None
        # SDL captures the slot's current gain as its fade-in target. Pygame's
        # Sound.play resets gain only AFTER starting the fade, so a reused slot
        # can inherit attenuation from the preceding partial fade indefinitely.
        # Reset this free slot before Channel.play captures the target. Firmware
        # and host master levels are already applied to PCM, not to slot gain.
        playing.set_volume(1.0)
        playing.play(sound, fade_ms=transition_ms)
        return playing

    def _open_mixer(self):
        if self._mixer is None:
            import pygame
            self._mixer = pygame.mixer
            if self._mixer.get_init() is None:
                self._mixer.init(frequency=self.sample_rate, size=-16, channels=1,
                                 buffer=self.config.get('buffer_frames', 512), allowedchanges=0)
                self._owns_mixer = True
            self.driver = self._mixer.get_driver()
            self.backend = 'pygame.mixer'
            self.trace('audio', 'device_open', driver=self.driver, format=self._mixer.get_init())

    def _play(self, pcm, channel, *, transition_ms=0):
        if not self.config['playback'] or self.backend == 'unavailable':
            return
        try:
            self._open_mixer()
            self._prune_fading()
            previous = self._detach_pcm_channel(channel)
            previous_transition = self._channel_transitions.pop(channel, 0)
            if previous:
                self._retire(previous, previous_transition)
            # WAV loading lets SDL convert to a mixer already initialized by the UI.
            sound = self._mixer.Sound(file=io.BytesIO(_wav_bytes(pcm, self.sample_rate)))
            playing = self._start_sound(sound, transition_ms)
            if playing is None and self._fading_channels:
                # Rapid catch-up can fill every SDL slot with retiring clips.
                # Preserve the newest request instead of leaking obsolete audio.
                self._prune_fading()
                if self._fading_channels:
                    old = self._fading_channels.pop(0)
                    if old[0].get_sound() is old[1]:
                        old[0].stop()
                        self.counts['transition_capacity_cuts'] += 1
                        self.trace('audio', 'transition_capacity_cut', channel=channel)
                    playing = self._start_sound(sound, transition_ms)
            if playing is None:
                self.counts['device_busy'] += 1
                self.trace('audio', 'device_busy', channel=channel)
                return
            self.channels[channel] = (playing, sound)
            if transition_ms:
                self._channel_transitions[channel] = transition_ms
            self._prune_fading()
            self.counts['played'] += 1
        except Exception as error:
            # Audio device/library failure must never interrupt guest execution.
            self.backend = 'unavailable'
            self._error('playback', error)

    def _emit(self, pcm, *, source, channel, transition_ms=0, play=True, append=False, **details):
        if self.closed or not self.config['enabled'] or self.config['volume'] == 0:
            self.counts['muted'] += 1
            return False
        if not pcm:
            return False
        if source != 'host_keyclick':
            self.stop_finished()
        row = dict(source=source, channel=channel, frames=len(pcm) // 2,
                   sample_rate=self.sample_rate, wav_start_frame=self.frames_written, **details)
        if transition_ms:
            row['host_transition_ms'] = transition_ms
        self.recent.append(row)
        self.counts[source] += 1
        self.trace('audio', 'pcm', **row)
        if self.config['wav_dump'] and not self._dump_failed:
            try:
                if self._writer is None:
                    self.output.mkdir(parents=True, exist_ok=True)
                    self._writer = wave.open(str(self.wav_path), 'wb')
                    self._writer.setnchannels(1)
                    self._writer.setsampwidth(2)
                    self._writer.setframerate(self.sample_rate)
                self._writer.writeframes(pcm)
                self.frames_written += len(pcm) // 2
            except (OSError, wave.Error) as error:
                self._dump_failed = True
                self._error('wav_dump', error)
        if play:
            if append:
                self._append_pcm(pcm, channel, transition_ms)
            elif transition_ms:
                self._play(pcm, channel, transition_ms=transition_ms)
            else:
                self._play(pcm, channel)
        return True

    @property
    def monitor_available(self):
        return (not self.closed and self.config['enabled'] and self.config['playback']
                and self.config['volume'] > 0 and self.backend != 'unavailable')

    def play_monitor_pcm(self, pcm, *, channel):
        """Play host-only PCM at the configured rate, outside guest audio captures."""
        if pcm and self.monitor_available:
            self._play(pcm, channel)

    def key(self, code, action):
        """Emit at most one fallback click per logical down/up transition."""
        if not isinstance(code, int) or not 0 <= code <= 65535 or action not in (0, 1):
            raise ValueError('Audio key requires a u16 code and a zero/one action')
        if not action:
            self.pressed.discard(code)
            return False
        if code in self.pressed:
            self.counts['repeat_ignored'] += 1
            return False
        self.pressed.add(code)
        if self.closed or not self.config['keyclick_fallback']:
            return False
        pcm = synthesize_tone([self.config['click_frequency']], self.config['click_duration_ms'],
                              self.sample_rate, self.config['volume'])
        return self._emit(pcm, source='host_keyclick', channel='host-key', code=code,
                          frequencies=[self.config['click_frequency']],
                          duration_ms=self.config['click_duration_ms'],
                          provenance='explicit host fallback; firmware tone format undecoded')

    def firmware_tone(self, frequencies, duration_ms, *, channel=0, level=1.0):
        """Render frequencies/duration supplied by an evidence-backed decoder."""
        if not math.isfinite(level) or not 0 <= level <= 1:
            raise ValueError('Firmware tone level must be between zero and one')
        frequencies = tuple(frequencies)
        pcm = synthesize_tone(frequencies, duration_ms, self.sample_rate,
                              self.config['volume'] * level)
        return self._emit(pcm, source='firmware_tone', channel=channel,
                          frequencies=list(frequencies), duration_ms=duration_ms, level=level)

    def firmware_pcm(self, pcm, sample_rate, *, channel=0, level=1.0):
        """Render decoded mono signed-16-bit little-endian guest PCM."""
        return self._firmware_pcm(pcm, sample_rate, channel=channel, level=level,
                                  max_seconds=5)

    def firmware_pcm_clip(self, pcm, sample_rate, *, channel=0, level=1.0, transition_ms=0):
        """Submit one complete decoded clip, bounded to sixty seconds.

        A complete score is one asynchronous mixer Sound. Splitting it into
        immediate calls to firmware_pcm would replace its channel repeatedly
        and leave only the last chunk audible. Devices retain ownership of
        start, stop, completion and save-state phase; this host-only sink never
        derives an emulated deadline or hardware response from playback.

        Optional host transitions soften replacement/cancellation and playback
        of a restored suffix. Supported mixers use sample-level native ramps;
        unavailable helpers/formats retain logged SDL callback-quantized fades.
        Captured PCM and guest time are untouched; other callers retain
        immediate stops.
        """
        if type(transition_ms) is not int or not 0 <= transition_ms <= 1000:
            raise ValueError('PCM transition_ms must be an integer from zero through 1000')
        return self._firmware_pcm(pcm, sample_rate, channel=channel, level=level,
                                  max_seconds=60, transition_ms=transition_ms)

    def firmware_pcm_append(self, pcm, sample_rate, *, channel=0, level=1.0, transition_ms=0):
        """Append validated device PCM without replacing earlier stream frames.

        SDL permits one queued Sound per channel. Keep later chunks in a bounded
        host FIFO and merge its backlog when that queue becomes free. Playback,
        underruns and output failure never determine device time or completion.
        """
        if type(transition_ms) is not int or not 0 <= transition_ms <= 1000:
            raise ValueError('PCM transition_ms must be an integer from zero through 1000')
        return self._firmware_pcm(pcm, sample_rate, channel=channel, level=level,
                                  max_seconds=5, transition_ms=transition_ms, append=True)

    def _append_pcm(self, pcm, channel, transition_ms):
        if not self.config['playback'] or self.backend == 'unavailable':
            return
        try:
            self._open_mixer()
            state = self._pcm_streams.get(channel)
            if state is None:
                self.stop(channel)
                state = dict(pending=deque(), bytes=0, playing=None, current=None,
                             queued=None, transition_ms=transition_ms,
                             transport=self._pcm_stream_manager(), native=None)
                self._pcm_streams[channel] = state
            if state['bytes'] + len(pcm) > 60 * self.sample_rate * 2:
                raise ValueError('Host PCM stream backlog exceeds sixty seconds')
            state['pending'].append(bytes(pcm))
            state['bytes'] += len(pcm)
            self._pump_pcm_stream(channel, state)
        except Exception as error:
            self.stop(channel)
            self.backend = 'unavailable'
            self._error('pcm_stream', error)

    def _pcm_stream_manager(self):
        if not self._pcm_output_checked:
            from .pcm_stream import create, TransitionUnavailable
            self._pcm_output_checked = True
            try:
                self._pcm_output = create(self._mixer, self.sample_rate)
            except TransitionUnavailable:
                # Older helpers and mismatched/unsupported mixers retain SDL's
                # ordinary queued-Sound path and its existing format conversion.
                pass
        return self._pcm_output

    def _pump_native_pcm(self, channel, state):
        manager, owner = state['transport'], state['native']
        if owner is not None and not manager._owns(owner):
            self._pcm_streams.pop(channel, None)
            self.channels.pop(channel, None)
            self.finishing.discard(channel)
            self.counts['pcm_stream_owner_lost'] += 1
            manager.reap()
            return
        if state['pending']:
            pcm = b''.join(state['pending'])
            if owner is None:
                owner = manager.start(pcm, state['transition_ms'])
                if owner is None:
                    self.counts['device_busy'] += 1
                    return
                state['native'] = owner
                state['playing'], state['current'] = owner.channel, owner.sound
                state['transition_ms'] = 0
                self.channels[channel] = (owner.channel, owner.sound)
            else:
                manager.append(owner, pcm)
            state['pending'].clear()
            state['bytes'] = 0
            self.counts['played'] += 1
        if owner is not None and channel in self.finishing:
            manager.finish(owner)
        if owner is not None and channel in self.finishing and manager.pending(owner) == 0:
            # stop() serializes with SDL's current callback. The final bytes
            # whose cursor was published inside the effect have mixed before
            # their owned Sound/context can be detached.
            owner.channel.stop()
            manager._detach(owner)
            self._pcm_streams.pop(channel, None)
            self.channels.pop(channel, None)
            self.finishing.discard(channel)

    def _pump_pcm_stream(self, channel, state):
        if state.get('transport') is not None:
            return self._pump_native_pcm(channel, state)
        playing = state['playing']
        busy = playing is not None and playing.get_busy()
        if playing is not None and not busy and playing.get_sound() is not None:
            # Pygame's finished callback promotes a queued Sound under the
            # GIL, then releases it before restarting the SDL channel. During
            # that interval Mix_Playing is false even though the old channel
            # still owns current/queued PCM. Starting another channel here
            # overlaps both chunks. A completed callback clears get_sound().
            return
        if busy:
            current = playing.get_sound()
            if current is state['queued']:
                state['current'], state['queued'] = current, None
                self.channels[channel] = (playing, current)
            elif current is not state['current']:
                # SDL slots can be reused by another owner between host polls.
                self._pcm_streams.pop(channel, None)
                self.channels.pop(channel, None)
                self.finishing.discard(channel)
                self.counts['pcm_stream_owner_lost'] += 1
                return
            if playing.get_queue() is not None:
                return
        if not state['pending']:
            if not busy and channel in self.finishing:
                self._pcm_streams.pop(channel, None)
                self.channels.pop(channel, None)
                self.finishing.discard(channel)
            return
        pcm = b''.join(state['pending'])
        sound = self._mixer.Sound(file=io.BytesIO(_wav_bytes(pcm, self.sample_rate)))
        if busy:
            playing.queue(sound)
            state['queued'] = sound
        else:
            playing = self._start_sound(sound, state['transition_ms'])
            if playing is None:
                self.counts['device_busy'] += 1
                return
            state['playing'], state['current'], state['queued'] = playing, sound, None
            state['transition_ms'] = 0
            self.channels[channel] = (playing, sound)
        state['pending'].clear()
        state['bytes'] = 0
        self.counts['played'] += 1

    def _firmware_pcm(self, pcm, sample_rate, *, channel, level, max_seconds, transition_ms=0,
                      play=True, host_playback=None, append=False):
        if not isinstance(pcm, (bytes, bytearray)) or len(pcm) % 2:
            raise ValueError('Firmware PCM must contain complete signed-16-bit little-endian samples')
        if not isinstance(sample_rate, int) or not 8000 <= sample_rate <= 96000:
            raise ValueError('Firmware sample rate must be from 8000 through 96000')
        if len(pcm) > sample_rate * 2 * max_seconds:
            limit = 'five' if max_seconds == 5 else 'sixty'
            raise ValueError(f'Submit firmware PCM in chunks of at most {limit} seconds')
        if not math.isfinite(level) or not 0 <= level <= 1:
            raise ValueError('Firmware PCM level must be between zero and one')
        source = array('h')
        source.frombytes(pcm)
        if sys.byteorder != 'little':
            source.byteswap()
        if not source:
            return False
        gain = self.config['volume'] * level
        if sample_rate == self.sample_rate:
            # No interpolation is needed at the mixer's own rate. Preserve
            # signed sample gain and Python's existing tie-to-even rounding.
            values = [round(value * gain) for value in source]
        else:
            length = max(1, round(len(source) * self.sample_rate / sample_rate))
            values = []
            for index in range(length):
                position = index * sample_rate / self.sample_rate
                left = min(int(position), len(source) - 1)
                right = min(left + 1, len(source) - 1)
                fraction = position - left
                values.append(round((source[left] * (1 - fraction) + source[right] * fraction) * gain))
        details = {'host_playback': host_playback} if host_playback is not None else {}
        if append:
            details['append'] = True
        if not play:
            details['play'] = False
        return self._emit(_pcm_bytes(values), source='firmware_pcm', channel=channel,
                          input_sample_rate=sample_rate, level=level, transition_ms=transition_ms,
                          **details)

    def firmware_oscillator(self, pcm, sample_rate, *, frequency, table_pcm=b'',
                            start_frame=0, channel=0, level=1.0,
                            transition_ms=SHORT_TRANSITION_MS):
        """Capture a finite native note; present enabled hardware until stopped.

        The supplied PCM retains deterministic capture/save suffix semantics.
        Only realtime SDL output uses a held oscillator. Its lifetime belongs
        to original device enable/rest/disable writes, never predicted PCM EOF.
        Frequency None is an original rest. Missing native support is explicit
        and retains finite playback without altering device state.
        """
        if type(transition_ms) is not int or not 1 <= transition_ms <= 1000:
            raise ValueError('Oscillator transition_ms must be from one through 1000')
        if type(start_frame) is not int or start_frame < 0:
            raise ValueError('Oscillator start_frame must be a nonnegative integer')
        if frequency is not None:
            if not math.isfinite(frequency) or not 0 < frequency < sample_rate/2:
                raise ValueError('Oscillator frequency exceeds the host Nyquist contract')
            if (not isinstance(table_pcm, bytes) or len(table_pcm) % 2
                    or not 64 <= len(table_pcm)//2 <= 8192):
                raise ValueError('Oscillator cycle table must contain 64 through 8192 signed16 samples')
        accepted = self._firmware_pcm(pcm, sample_rate, channel=channel, level=level,
                                      max_seconds=60, transition_ms=transition_ms, play=False,
                                      host_playback=('original_rest' if frequency is None else
                                          'headless_capture' if not self.config['playback'] else
                                          'unavailable' if self.backend == 'unavailable' else
                                          'pending_held_oscillator'))
        # An enabled oscillator can outlive its predicted interval after load.
        # There may then be no remaining capture samples, but hardware is on.
        if frequency is None:
            self.stop(channel)
            return accepted
        if self.closed or not self.config['enabled'] or self.config['volume'] == 0:
            self.stop(channel)
            return False
        if not self.config['playback'] or self.backend == 'unavailable':
            return accepted
        try:
            self._open_mixer()
            downsampled = self._mixer.get_init()[0] < sample_rate
            if downsampled:
                # Its cycle's harmonics were limited at the source rate. The
                # ordinary SDL PCM converter can downsample safely; blindly
                # replaying this table at a lower rate would alias harmonics.
                self.counts['oscillator_rate_fallbacks'] += 1
                self.trace('audio', 'held_oscillators_unavailable',
                           reason='cycle-table bandlimit exceeds the foreign mixer rate',
                           source_rate=sample_rate, mixer_rate=self._mixer.get_init()[0],
                           fallback='finite resampled PCM; no guest lifecycle change')
            elif not self._oscillators_checked:
                from .oscillator import create, TransitionUnavailable
                self._oscillators_checked = True
                try:
                    self._oscillators = create(self._mixer)
                    self.trace('audio', 'held_oscillators_enabled', format=self._mixer.get_init(),
                               policy='original device enable/rest/disable lifecycle')
                except TransitionUnavailable as error:
                    self.counts['oscillator_fallbacks'] += 1
                    self.trace('audio', 'held_oscillators_unavailable', reason=str(error),
                               fallback='finite PCM; no guest lifecycle change')
            manager = None if downsampled else self._oscillators
            if manager is None:
                if accepted:
                    self.recent[-1]['host_playback'] = 'finite_helper_fallback'
                if pcm:
                    # Scaling and capture already happened; fallback playback
                    # uses the same gain without duplicating WAV/history rows.
                    source = array('h')
                    source.frombytes(pcm)
                    if sys.byteorder != 'little':
                        source.byteswap()
                    gain = self.config['volume'] * level
                    if sample_rate != self.sample_rate:
                        # The ordinary PCM converter also resamples; no held
                        # callback is available to reinterpret this rate.
                        length = max(1, round(len(source)*self.sample_rate/sample_rate))
                        values = []
                        for index in range(length):
                            position = index*sample_rate/self.sample_rate
                            left = min(int(position), len(source)-1)
                            right = min(left+1, len(source)-1)
                            fraction = position-left
                            values.append(round((source[left]*(1-fraction)+source[right]*fraction)*gain))
                    else:
                        values = [round(value*gain) for value in source]
                    self._play(_pcm_bytes(values), channel, transition_ms=transition_ms)
                return accepted
            self._prune_fading()
            previous = self._detach_pcm_channel(channel)
            prior_transition = self._channel_transitions.pop(channel, 0)
            if previous:
                self._retire(previous, prior_transition)
            playing = manager.start(table_pcm, frequency, transition_ms,
                level=self.config['volume']*level,
                phase_cycles=frequency*start_frame/sample_rate)
            if playing is None and self._fading_channels:
                self._prune_fading()
                if self._fading_channels:
                    old = self._fading_channels.pop(0)
                    if old[0].get_sound() is old[1]:
                        old[0].stop()
                        self.counts['transition_capacity_cuts'] += 1
                    playing = manager.start(table_pcm, frequency, transition_ms,
                        level=self.config['volume']*level,
                        phase_cycles=frequency*start_frame/sample_rate)
            if playing is None:
                self.counts['device_busy'] += 1
                self.trace('audio', 'device_busy', channel=channel)
                return accepted
            self.channels[channel] = playing
            self._channel_transitions[channel] = transition_ms
            self.counts['played'] += 1
            self.counts['held_oscillators'] += 1
            if accepted:
                self.recent[-1]['host_playback'] = 'held_oscillator'
            self.trace('audio', 'held_oscillator', channel=channel, frequency_hz=frequency,
                       start_frame=start_frame, level=level,
                       lifetime='until original rest/disable/replacement/cancel')
            return True
        except Exception as error:
            if accepted:
                self.recent[-1]['host_playback'] = 'unavailable'
            self._error('oscillator_playback', error)
            return accepted

    def firmware_score(self, score, *, channel=0, level=1.0):
        """Render the original decoded note timeline with approximate voices.

        Output/mute failures cannot alter the native sequencer's lifecycle.
        """
        from .smaf_score import render_smaf_score
        try:
            if not math.isfinite(level) or not 0 <= level <= 1:
                raise ValueError('Firmware score level must be between zero and one')
            self.counts['smaf_scores'] += 1
            self.trace('audio', 'smaf_score_decoded', channel=channel, **score.metadata())
            if self.closed or not self.config['enabled'] or self.config['volume'] == 0:
                self.counts['muted'] += 1
                return False
            pcm = render_smaf_score(score, self.sample_rate, self.config['volume'] * level)
            return self._emit(pcm, source='firmware_score', channel=channel,
                              duration_ms=score.duration_ms, notes=len(score.notes),
                              tracks=len(score.tracks), level=level,
                              rendering=score.metadata()['rendering'])
        except Exception as error:
            self._error('score_output', error)
            return False

    def _detach_pcm_channel(self, channel):
        """Retain ownership when SDL promotes a queued chunk between polls."""
        stream = self._pcm_streams.pop(channel, None)
        self.finishing.discard(channel)
        previous = self.channels.pop(channel, None)
        if stream is not None and stream['playing'] is not None:
            playing = stream['playing']
            try:
                current = playing.get_sound()
            except Exception:
                return previous
            if current is not None and (current is stream['current'] or current is stream['queued']):
                previous = (playing, current)
                if not playing.get_busy():
                    # A queued Sound can still be owned while pygame's finish
                    # callback is between marking SDL idle and restarting it.
                    # stop() takes SDL's audio lock and retires that promotion;
                    # the ordinary idle check in _retire would orphan it.
                    try:
                        playing.stop()
                    except Exception as error:
                        self._error('stop', error)
                    return None
        return previous

    def stop(self, channel):
        previous = self._detach_pcm_channel(channel)
        transition_ms = self._channel_transitions.pop(channel, 0)
        if previous:
            try:
                self._prune_fading()
                self._retire(previous, transition_ms, immediate=self.closed)
            except Exception as error:
                self._error('stop', error)
        if self._pcm_output is not None:
            try:
                self._pcm_output.reap()
            except Exception as error:
                self._error('pcm_stream_reap', error)
        self.trace('audio', 'stop', channel=channel)

    def finish(self, channel):
        """Drain already queued PCM after native synthesis completes.

        Guest completion can precede SDL's wall-clock playback when a device
        catches up overdue guest time. This retains the channel for explicit
        cancellation, replacement and close; it never changes a guest deadline.
        """
        if channel in self.channels or channel in self._pcm_streams:
            self.finishing.add(channel)
            stream = self._pcm_streams.get(channel)
            if stream is not None and stream.get('native') is not None:
                stream['transport'].finish(stream['native'])
        self.trace('audio', 'finish', channel=channel, policy='drain queued host PCM')

    def stop_finished(self):
        """A new firmware sound supersedes any completed, draining sound."""
        for channel in tuple(self.finishing):
            self.stop(channel)

    def service(self):
        """Reclaim silent host tails from the main loop, never the audio callback.

        Native effects cannot halt SDL channels while its audio lock is held.
        They reach silence independently; this poll only releases owned slots.
        """
        for channel, state in tuple(self._pcm_streams.items()):
            try:
                self._pump_pcm_stream(channel, state)
            except Exception as error:
                self.stop(channel)
                self.backend = 'unavailable'
                self._error('pcm_stream', error)
        if self._sample_transitions is not None or self._oscillators is not None:
            try:
                self._prune_fading()
            except Exception as error:
                self._error('transition_service', error)

    def firmware_smaf(self, data, *, channel=0, level=1.0):
        pcm, rate, metadata = decode_smaf_wave(data)
        self.trace('audio', 'smaf_wave_decoded', channel=channel, sample_rate=rate, **metadata)
        self.counts['smaf_waves'] += 1
        return self.firmware_pcm(pcm, rate, channel=channel, level=level)

    def snapshot(self):
        self._prune_fading()
        return dict(enabled=self.config['enabled'], volume=self.config['volume'],
                    keyclick_fallback=self.config['keyclick_fallback'], backend=self.backend,
                    driver=self.driver, closed=self.closed, counts=dict(self.counts),
                    pressed=sorted(self.pressed), sample_rate=self.sample_rate,
                    wav_path=str(self.wav_path) if self.frames_written else None,
                    frames_written=self.frames_written, recent=list(self.recent), errors=list(self.errors),
                    finishing_channels=sorted(self.finishing, key=str),
                    firmware_decoder='device-decoded PCM/tones; SMAF waves and HPS score helper')

    def close(self):
        if self.closed:
            return
        self.closed = True
        for channel in list(self.channels):
            self.stop(channel)
        self._pcm_streams.clear()
        for playing, sound in self._fading_channels:
            try:
                if playing.get_sound() is sound:
                    playing.stop()
            except Exception as error:
                self._error('stop', error)
        self._fading_channels.clear()
        self._channel_transitions.clear()
        if self._sample_transitions is not None:
            try:
                self._sample_transitions.close()
            except Exception as error:
                self._error('transition_close', error)
        if self._oscillators is not None:
            try:
                self._oscillators.close()
            except Exception as error:
                self._error('oscillator_close', error)
        if self._pcm_output is not None:
            try:
                self._pcm_output.close()
            except Exception as error:
                self._error('pcm_stream_close', error)
        if self._writer is not None:
            try:
                self._writer.close()
            except (OSError, wave.Error) as error:
                self._error('wav_close', error)
        if self._mixer is not None and self._owns_mixer:
            try:
                self._mixer.quit()
            except Exception as error:
                self._error('device_close', error)
        self.closed = True
