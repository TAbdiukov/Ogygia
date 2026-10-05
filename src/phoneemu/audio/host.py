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
        self.pressed = set()
        self.counts = Counter()
        self.errors = deque(maxlen=16)
        self.recent = deque(maxlen=32)
        self.channels = {}
        self.finishing = set()
        self.closed = False
        self.backend = 'unopened' if self.config['playback'] else 'headless'
        self.driver = None
        self._mixer = None
        self._owns_mixer = False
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

    def _play(self, pcm, channel):
        if not self.config['playback'] or self.backend == 'unavailable':
            return
        try:
            if self._mixer is None:
                import pygame
                self._mixer = pygame.mixer
                if self._mixer.get_init() is None:
                    self._mixer.init(frequency=self.sample_rate, size=-16, channels=1,
                                     buffer=512, allowedchanges=0)
                    self._owns_mixer = True
                self.driver = self._mixer.get_driver()
                self.backend = 'pygame.mixer'
                self.trace('audio', 'device_open', driver=self.driver, format=self._mixer.get_init())
            previous = self.channels.pop(channel, None)
            if previous:
                previous[0].stop()
            # WAV loading lets SDL convert to a mixer already initialized by the UI.
            sound = self._mixer.Sound(file=io.BytesIO(_wav_bytes(pcm, self.sample_rate)))
            playing = sound.play()
            if playing is None:
                self.counts['device_busy'] += 1
                self.trace('audio', 'device_busy', channel=channel)
                return
            self.channels[channel] = (playing, sound)
            self.counts['played'] += 1
        except Exception as error:
            # Audio device/library failure must never interrupt guest execution.
            self.backend = 'unavailable'
            self._error('playback', error)

    def _emit(self, pcm, *, source, channel, **details):
        if self.closed or not self.config['enabled'] or self.config['volume'] == 0:
            self.counts['muted'] += 1
            return False
        if not pcm:
            return False
        if source != 'host_keyclick':
            self.stop_finished()
        row = dict(source=source, channel=channel, frames=len(pcm) // 2,
                   sample_rate=self.sample_rate, wav_start_frame=self.frames_written, **details)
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
        self._play(pcm, channel)
        return True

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

    def firmware_pcm_clip(self, pcm, sample_rate, *, channel=0, level=1.0):
        """Submit one complete decoded clip, bounded to sixty seconds.

        A complete score is one asynchronous mixer Sound. Splitting it into
        immediate calls to firmware_pcm would replace its channel repeatedly
        and leave only the last chunk audible. Devices retain ownership of
        start, stop, completion and save-state phase; this host-only sink never
        derives an emulated deadline or hardware response from playback.
        """
        return self._firmware_pcm(pcm, sample_rate, channel=channel, level=level,
                                  max_seconds=60)

    def _firmware_pcm(self, pcm, sample_rate, *, channel, level, max_seconds):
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
        length = max(1, round(len(source) * self.sample_rate / sample_rate))
        gain = self.config['volume'] * level
        values = []
        for index in range(length):
            position = index * sample_rate / self.sample_rate
            left = min(int(position), len(source) - 1)
            right = min(left + 1, len(source) - 1)
            fraction = position - left
            values.append(round((source[left] * (1 - fraction) + source[right] * fraction) * gain))
        return self._emit(_pcm_bytes(values), source='firmware_pcm', channel=channel,
                          input_sample_rate=sample_rate, level=level)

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

    def stop(self, channel):
        self.finishing.discard(channel)
        previous = self.channels.pop(channel, None)
        if previous:
            try:
                previous[0].stop()
            except Exception as error:
                self._error('stop', error)
        self.trace('audio', 'stop', channel=channel)

    def finish(self, channel):
        """Drain already queued PCM after native synthesis completes.

        Guest completion can precede SDL's wall-clock playback when a device
        catches up overdue guest time. This retains the channel for explicit
        cancellation, replacement and close; it never changes a guest deadline.
        """
        if channel in self.channels:
            self.finishing.add(channel)
        self.trace('audio', 'finish', channel=channel, policy='drain queued host PCM')

    def stop_finished(self):
        """A new firmware sound supersedes any completed, draining sound."""
        for channel in tuple(self.finishing):
            self.stop(channel)

    def firmware_smaf(self, data, *, channel=0, level=1.0):
        pcm, rate, metadata = decode_smaf_wave(data)
        self.trace('audio', 'smaf_wave_decoded', channel=channel, sample_rate=rate, **metadata)
        self.counts['smaf_waves'] += 1
        return self.firmware_pcm(pcm, rate, channel=channel, level=level)

    def snapshot(self):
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
        for channel in list(self.channels):
            self.stop(channel)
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
