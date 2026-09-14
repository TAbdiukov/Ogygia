"""PCM audio output and explicitly labeled host key-click fallback.

Sampled waves are observed at the original start boundary. A separate scoped
score device retains the native composer parser, sequence lifecycle and cleanup.
"""
from __future__ import annotations

from array import array
from collections import Counter, deque
import io
import math
from pathlib import Path
import sys
import wave


DEFAULT_AUDIO = dict(enabled=True, volume=0.25, playback=True, keyclick_fallback=True,
                     sample_rate=22050, click_frequency=1000, click_duration_ms=45,
                     wav_dump=True, smaf_scores=True)


def _pcm_bytes(samples):
    values = array('h', samples)
    if sys.byteorder != 'little':
        values.byteswap()
    return values.tobytes()


def synthesize_tone(frequencies, duration_ms, sample_rate=22050, volume=0.25):
    """Generate bounded mono signed-16-bit little-endian PCM with a 3ms fade."""
    frequencies = tuple(float(value) for value in frequencies)
    if not isinstance(sample_rate, int) or not 8000 <= sample_rate <= 96000:
        raise ValueError('Audio sample_rate must be an integer from 8000 through 96000')
    if not 1 <= len(frequencies) <= 8 or any(not math.isfinite(f) or not 0 < f < sample_rate / 2 for f in frequencies):
        raise ValueError('Use one through eight finite frequencies below Nyquist')
    if not math.isfinite(duration_ms) or not 0 < duration_ms <= 5000:
        raise ValueError('Tone duration must be positive and at most 5000 milliseconds')
    if not math.isfinite(volume) or not 0 <= volume <= 1:
        raise ValueError('Audio volume must be between zero and one')
    count = max(1, round(sample_rate * duration_ms / 1000))
    fade = max(1, min(round(sample_rate * 0.003), count // 2))
    amplitude = 32767 * volume / len(frequencies)
    values = []
    for index in range(count):
        envelope = min(1.0, index / fade, (count - 1 - index) / fade)
        value = sum(math.sin(2 * math.pi * f * index / sample_rate) for f in frequencies)
        values.append(round(value * amplitude * envelope))
    return _pcm_bytes(values)


def _wav_bytes(pcm, sample_rate):
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(pcm)
    return stream.getvalue()


def decode_yamaha_adpcm(data):
    """Decode the mono Yamaha 4-bit predictor format, low nibble first."""
    if len(data) > 240000:
        raise ValueError('ADPCM input exceeds the bounded audio chunk size')
    predictor, step = 0, 127
    scale = (230, 230, 230, 230, 307, 409, 512, 614)
    values = []
    for byte in data:
        for code in (byte & 15, byte >> 4):
            magnitude = code & 7
            difference = step * (2 * magnitude + 1) // 8
            predictor += -difference if code & 8 else difference
            predictor = min(32767, max(-32768, predictor))
            values.append(predictor)
            step = min(24576, max(127, step * scale[magnitude] // 256))
    return _pcm_bytes(values)


def _chunks(data, start, end):
    cursor = start
    while cursor < end:
        if end - cursor < 8:
            raise ValueError('Truncated SMAF chunk header')
        tag = data[cursor:cursor + 4]
        length = int.from_bytes(data[cursor + 4:cursor + 8], 'big')
        following = cursor + 8 + length
        if following > end:
            raise ValueError('SMAF chunk extends beyond its parent')
        yield tag, data[cursor + 8:following]
        cursor = following


def _smaf_variable(data, index):
    if index >= len(data):
        raise ValueError('Truncated SMAF sequence number')
    first = data[index]
    if first < 128:
        return first, index + 1
    if index + 1 >= len(data) or data[index + 1] >= 128:
        raise ValueError('Unsupported SMAF sequence number')
    return 128 + ((first & 127) << 7) + data[index + 1], index + 2


def decode_smaf_wave(data):
    """Decode one mono ATR/Awa sample; reject score tracks and complex sequences.

    The returned PCM is the selected wave itself. SMAF event delays, gates,
    repeat scheduling, and synthesis are not a complete hardware sequencer.
    """
    if len(data) < 18 or data[:4] != b'MMMD':
        raise ValueError('Expected a complete SMAF MMMD container')
    end = 8 + int.from_bytes(data[4:8], 'big')
    if end != len(data):
        raise ValueError('SMAF declared length differs from supplied asset length')
    # SMAF has a trailing two-byte CRC, preserved by the asset reader.
    tracks = []
    for tag, content in _chunks(data, 8, end - 2):
        if tag[:3] == b'ATR':
            tracks.append(content)
        elif tag not in (b'CNTI', b'OPDA'):
            raise ValueError('Unsupported SMAF top-level chunk ' + repr(tag))
    if len(tracks) != 1:
        raise ValueError('Only one SMAF audio track is supported')
    track = tracks[0]
    if len(track) < 6 or track[:2] != bytes(2) or track[2] & 0xF0 != 0x10 or track[3] != 0:
        raise ValueError('Only mono Yamaha ADPCM SMAF audio tracks are supported')
    rates = (4000, 8000, 11025, 22050, 44100)
    rate_code = track[2] & 15
    if not 1 <= rate_code < len(rates):
        raise ValueError('Unsupported SMAF audio sample rate')
    rate = rates[rate_code]
    waves, sequences = [], []
    for tag, content in _chunks(track, 6, len(track)):
        if tag[:3] == b'Awa':
            waves.append((tag[3], content))
        elif tag == b'Atsq':
            sequences.append(content)
        elif tag != b'AspI':
            raise ValueError('Unsupported SMAF audio subchunk ' + repr(tag))
    if len(waves) != 1 or len(sequences) != 1:
        raise ValueError('Only a single SMAF wave and sequence are supported')
    wave_id, encoded = waves[0]
    sequence = sequences[0]
    delay, position = _smaf_variable(sequence, 0)
    if position >= len(sequence) or sequence[position] != wave_id:
        raise ValueError('SMAF sequence does not select its single wave')
    gate, position = _smaf_variable(sequence, position + 1)
    elapsed, position = _smaf_variable(sequence, position)
    if sequence[position:] != b'\xff\x00\x00\x00\x00\x00':
        raise ValueError('Complex SMAF sequence is unsupported')
    if not encoded or len(encoded) * 2 > rate * 5:
        raise ValueError('SMAF wave must be positive and at most five seconds')
    return decode_yamaha_adpcm(encoded), rate, dict(wave_id=wave_id, encoded_bytes=len(encoded),
            sequence_delay=delay, sequence_gate=gate, sequence_elapsed=elapsed,
            time_base_duration=track[4], time_base_gate=track[5],
            rendering='selected wave PCM; event timing and repeats remain unsupported')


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
        self.closed = False
        self.backend = 'unopened' if self.config['playback'] else 'headless'
        self.driver = None
        self._mixer = None
        self._owns_mixer = False
        self._writer = None
        self._dump_failed = False
        self.wav_path = self.output / 'audio.wav'
        self.frames_written = 0
        self._machine = None
        self._hooks = []
        self.start_policy = None
        self.score_device = None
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
        if self.closed or not self.config['keyclick_fallback'] or code >= 250:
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
        if not isinstance(pcm, (bytes, bytearray)) or len(pcm) % 2:
            raise ValueError('Firmware PCM must contain complete signed-16-bit little-endian samples')
        if not isinstance(sample_rate, int) or not 8000 <= sample_rate <= 96000:
            raise ValueError('Firmware sample rate must be from 8000 through 96000')
        if len(pcm) > sample_rate * 2 * 5:
            raise ValueError('Submit firmware PCM in chunks of at most five seconds')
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

    def firmware_score(self, score, *, channel=4, level=1.0):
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
        previous = self.channels.pop(channel, None)
        if previous:
            try:
                previous[0].stop()
            except Exception as error:
                self._error('stop', error)
        self.trace('audio', 'stop', channel=channel)

    def firmware_request(self, channel, mask, *, format_id=None, data_pointer=None):
        """Observe sub_5515C/sub_48B84 commands without changing guest state."""
        row = dict(channel=channel, mask=mask, format_id=format_id, data_pointer=data_pointer)
        self.counts['firmware_requests'] += 1
        self.trace('audio', 'firmware_request', **row)
        if mask & 2:
            self.stop(channel)
        if mask & 1:
            self.counts['firmware_starts'] += 1
            self.trace('audio', 'firmware_start_pending_decode', **row)
        if mask & ~3:
            self.counts['undecoded_requests'] += 1
            self.trace('audio', 'firmware_command_unsupported', **row)
        # Deliberately no success code for an HLE caller: this is an observer.

    def firmware_smaf(self, data, *, channel=0, level=1.0):
        pcm, rate, metadata = decode_smaf_wave(data)
        self.trace('audio', 'smaf_wave_decoded', channel=channel, sample_rate=rate, **metadata)
        self.counts['smaf_waves'] += 1
        return self.firmware_pcm(pcm, rate, channel=channel, level=level)

    def attach(self, machine):
        """Attach output observers and the separate scoped device-failure policy."""
        if self._machine is not None:
            raise ValueError('Audio observer is already attached')
        from unicorn import UC_HOOK_CODE
        from .score_device import NativeScoreDevice
        self._machine = machine
        self.score_device = NativeScoreDevice(machine, self)
        def command(uc, address, size, user):
            try:
                channel = machine.cpu.reg(0)
                if not 0 <= channel < 12:
                    return
                offset = address - machine.code_base
                state = machine.read(0x080E3BF0 + channel * 616, 64)
                mask = machine.cpu.reg(1) if offset == 0x5515C else 1
                pointer = int.from_bytes(state[56:60], 'little') if offset == 0x5515C else machine.cpu.reg(1)
                self.firmware_request(channel, mask, format_id=state[1], data_pointer=pointer)
            except Exception as error:
                self._error('firmware_request_observation', error)
        def asset(uc, address, size, user):
            try:
                format_id, pointer, length, repeat = [machine.cpu.reg(index) for index in range(4)]
                channel = machine.read(0x08016DBC, 1)[0]
                level = int.from_bytes(machine.read(machine.cpu.reg(13), 4), 'little')
                self.trace('audio', 'firmware_asset', format_id=format_id, pointer=pointer,
                           length=length, channel=channel, firmware_volume=level, repeat=repeat)
                if not 0 < length <= 65535 or not 0 <= channel < 12:
                    raise ValueError('Unsupported firmware audio asset bounds')
                blob = machine.read(pointer, length)
                if blob[:4] != b'MMMD':
                    raise ValueError('Firmware audio format is not a supported SMAF wave')
                if not 0 <= level <= 100:
                    raise ValueError('Firmware channel volume is outside the observed 0..100 range')
                if self.score_device.observe_asset(format_id, pointer, length, repeat,
                                                    channel, level, blob):
                    return
                self.firmware_smaf(blob, channel=channel, level=level / 100)
            except Exception as error:
                self.counts['unsupported_assets'] += 1
                self.trace('audio', 'firmware_asset_unsupported', reason=str(error))
        for offset, callback in [(0x5515C, command), (0x48B84, command),
                                 (0x48BD0, command), (0x209D70, asset)]:
            address = machine.code_base + offset
            self._hooks.append(machine.uc.hook_add(UC_HOOK_CODE, callback, begin=address, end=address))
        from .audio_policy import AudioStartPolicy
        self.start_policy = AudioStartPolicy(machine)
        self.trace('audio', 'firmware_observer_attached',
                   file_offsets=[0x5515C, 0x48B84, 0x48BD0, 0x209D70])

    def snapshot(self):
        return dict(enabled=self.config['enabled'], volume=self.config['volume'],
                    keyclick_fallback=self.config['keyclick_fallback'], backend=self.backend,
                    driver=self.driver, closed=self.closed, counts=dict(self.counts),
                    pressed=sorted(self.pressed), sample_rate=self.sample_rate,
                    wav_path=str(self.wav_path) if self.frames_written else None,
                    frames_written=self.frames_written, recent=list(self.recent), errors=list(self.errors),
                    start_policy=self.start_policy.snapshot() if self.start_policy else None,
                    score_device=self.score_device.snapshot() if self.score_device else None,
                    firmware_decoder='SMAF/Yamaha ADPCM waves and bounded composer HPS scores with approximate voices')

    def close(self):
        if self.closed:
            return
        if self.score_device is not None:
            self.score_device.close()
        if self.start_policy is not None:
            self.start_policy.close()
        if self._machine is not None:
            for handle in self._hooks:
                self._machine.uc.hook_del(handle)
            self._hooks.clear()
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
