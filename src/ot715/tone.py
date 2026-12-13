"""Original IAL interpreter output observed at the handset tone register.

The ARM interpreter owns notes, rests, repetitions, countdown and completion.
Only the missing factory tuning and host waveform are provisional. This model
never advances a guest timer, creates a completion, or writes guest memory.
"""
from fractions import Fraction
from functools import lru_cache
import math
import struct

from phoneemu.errors import Trap
from phoneemu.audio.codecs import _pcm_bytes, fade_pcm_edges
from phoneemu.audio.host import SHORT_TRANSITION_MS


TONE_CLOCK_HZ = 13_000_000  # Original literal03C2608C, not an ARM clock claim.
PRESCALERS = (2, 8, 64, 512)  # Original halfwords03C47F4A.
CONTEXT = 0x03085094
CHANNEL = 'ot715-ial-tone'
WAVEFORM_POLICY = 'ot715-ial-quarter-pulse-field-v1'
PULSE_DUTY = 0.25
MAX_HARMONIC = 31
# One family-wide calibration, independent of note, divider and output rate.
# The first three terms have the largest truncated-cycle peak (at phase zero).
# Retain the preceding oscillator's 0.8 full-scale ceiling, without fitting gain.
PULSE_SCALE = 0.8 / (math.sin(math.pi/4) + 0.5 + math.sin(3*math.pi/4)/3)


@lru_cache(maxsize=32)
def _pulse_harmonics(last_harmonic):
    """Compact field approximation, not recovered PWM duty or speaker response.

    The reference's shared weak 4n partial family constrains this quarter-duty
    pulse. Capture-dependent frequency coloration is deliberately not fitted.
    Both host output routes use these coefficients and the same phase origin.
    """
    return tuple((n, PULSE_SCALE*math.sin(math.pi*n*PULSE_DUTY)/n)
                 for n in range(1, last_harmonic+1) if n % 4)


def _register_harmonics(frequency, sample_rate):
    # Strictly exclude Nyquist, including when the frequency divides the rate.
    last = min(MAX_HARMONIC, math.ceil(sample_rate/(2*frequency))-1)
    return _pulse_harmonics(last)


def _pulse_value(phase, harmonics):
    return sum(coefficient*math.cos(n*phase) for n, coefficient in harmonics)


def register_frequency(value):
    """Invert the original03C25D7A divider conversion, retaining control bits."""
    if type(value) is not int or not 0 <= value <= 0xFFFF:
        raise ValueError('OT715 tone register must be an unsigned halfword')
    divider = (value & 0x3FFF) >> 2
    if not divider:
        raise ValueError('OT715 enabled tone has a zero divider')
    return TONE_CLOCK_HZ / (PRESCALERS[value & 3] * divider)


def render_register_tone(value, frames, sample_rate, *, start_frame=0, total_frames=None):
    """Approximate quarter-duty pulse output; pitch comes only from MMIO."""
    if type(sample_rate) is not int or not 8000 <= sample_rate <= 96000:
        raise ValueError('OT715 tone sample rate is outside the host PCM contract')
    if type(value) is not int or not 0 <= value <= 0xFFFF:
        raise ValueError('OT715 tone register must be an unsigned halfword')
    if type(frames) is not int or frames < 0 or frames > sample_rate * 60:
        raise ValueError('OT715 tone output exceeds its sixty-second bound')
    if type(start_frame) is not int or start_frame < 0:
        raise ValueError('OT715 tone phase offset must be a nonnegative sample count')
    if not value & 0x8000:
        return fade_pcm_edges(bytes(2 * frames), sample_rate,
                              start_frame=start_frame, total_frames=total_frames)
    frequency = register_frequency(value)
    return _render_pulse(frequency, frames, sample_rate, start_frame, total_frames)


def _render_pulse(frequency, frames, sample_rate, start_frame=0, total_frames=None, gain=1):
    if frequency >= sample_rate / 2:
        raise ValueError('OT715 tone exceeds the host Nyquist bound')
    # Electrical duty, analogue filtering and physical gain remain unknown.
    # This field-constrained waveform never enters guest state.
    harmonics = _register_harmonics(frequency, sample_rate)
    samples = []
    for index in range(frames):
        phase = 2 * math.pi * frequency * (index+start_frame) / sample_rate
        samples.append(round(32767 * gain * _pulse_value(phase, harmonics)))
    pcm = _pcm_bytes(samples)
    # The substitute oscillator previously jumped from a large final sample
    # straight to silence. De-click within the original native note interval;
    # this is host presentation, not recovered electrical envelope behavior.
    return fade_pcm_edges(pcm, sample_rate, start_frame=start_frame, total_frames=total_frames)


def render_ial(data):
    """Audition native IAL notation at nominal pitch with the handset pulse model."""
    from .ial import decode_ial

    score = decode_ial(data)
    rate = 22050
    pcm = bytearray(round(score.duration_us * rate / 1_000_000) * 2)
    volume = score.initial_volume
    for event in score.events:
        volume = max(0, min(15, volume + (0, 1, -1)[event.volume_change]))
        if event.kind != 'note' or not volume:
            continue
        first = round(event.start_us * rate / 1_000_000)
        end = round((event.start_us + event.duration_us) * rate / 1_000_000)
        frequency = 440 * 2 ** ((event.midi_pitch - 69) / 12)
        pcm[first * 2:end * 2] = _render_pulse(frequency, end - first, rate, gain=volume / 15)
    return bytes(pcm), rate


@lru_cache(maxsize=64)
def register_cycle(value, sample_rate):
    """One bounded unfaded cycle for the same approximate quarter-duty pulse.

    Fractional native host phase determines pitch; the table's 2048 samples
    are interpolation resolution, never a rounded audio-period clock.
    """
    frequency = register_frequency(value)
    if type(sample_rate) is not int or not 8000 <= sample_rate <= 96000:
        raise ValueError('OT715 tone sample rate is outside the host PCM contract')
    if not value & 0x8000 or frequency >= sample_rate/2:
        raise ValueError('OT715 held tone requires an enabled frequency below Nyquist')
    harmonics = _register_harmonics(frequency, sample_rate)
    values = [round(32767*_pulse_value(2*math.pi*index/2048, harmonics))
              for index in range(2048)]
    return struct.pack('<'+'h'*len(values), *values)


class IALTone:
    RANGES = ((0x03C0291C, 0x03C0296A), (0x03C02ED4, 0x03C02FA0),
              (0x03C03164, 0x03C0318E), (0x03C03B74, 0x03C03CB0),
              (0x03C03EC6, 0x03C04290), (0x03C0531C, 0x03C0552C),
              (0x03C25CD6, 0x03C26554), (0x03C47F44, 0x03C47F5A),
              (0x03F0D306, 0x03F0D346), (0x03F35F30, 0x03F35F40))

    def __init__(self, machine):
        self.machine = machine
        self.pending_descriptor = self.descriptor = None
        self.active = self.cancel_requested = False
        self.starts = self.completions = self.cancellations = 0
        self.note_writes = self.rest_writes = self.disable_writes = 0
        self.note_due = None
        self.note_origin = None
        self.last_control = 0
        self.output_error = None
        self._resources = None
        self._plans = {}
        self.hooks = [machine._code_hook(callback, pc) for callback, pc in (
            (self.observe_request, 0x03C04228), (self.started, 0x03C261D2),
            (self.register_changed, 0x03C0293C), (self.register_changed, 0x03C2653C),
            (self.register_changed, 0x03C02948), (self.completed, 0x03C263F6),
            (self.cancelled, 0x03C25D2C))]

    def resources(self):
        if self._resources is None:
            from .melody_resources import MelodyResources
            self._resources = MelodyResources(self.machine.firmware.data)
        return self._resources

    def plan(self, descriptor):
        if descriptor not in self._plans:
            from .ial import decode_ial
            if (not isinstance(descriptor, bytes) or len(descriptor) != 12
                    or descriptor[4:] != bytes.fromhex('01000002ffff0100')):
                raise ValueError('OT715 IAL supports only the native non-ramping two-pass file preview')
            resource = self.resources().resolve(int.from_bytes(descriptor[:4], 'little'))
            score = decode_ial(resource.data)
            if not score.events or score.duration_us * descriptor[7] > 60_000_000:
                raise ValueError('OT715 IAL preview exceeds its bounded native event stream')
            self._plans[descriptor] = (resource, score)
        return self._plans[descriptor]

    def admits(self, descriptor):
        try:
            self.plan(descriptor)
            return True
        except ValueError:
            return False

    def validate(self, *, register_transition=False):
        m = self.machine
        if m.factory_fallback is None or not m.factory_fallback.active:
            raise Trap('OT715 IAL requires its explicit missing-factory compatibility profile')
        for start, end in self.RANGES:
            if m.read(start, end-start) != m.factory_fallback._original(start, end-start):
                raise Trap(f'OT715 IAL original code changed at {start:#010x}')
        for descriptor in (self.pending_descriptor, self.descriptor):
            if descriptor is not None:
                resource, _ = self.plan(descriptor)
                if m.read(resource.address, len(resource.data)) != resource.data:
                    raise Trap('OT715 IAL original resource changed')
        if type(self.active) is not bool or type(self.cancel_requested) is not bool:
            raise Trap('OT715 IAL state requires boolean lifecycle flags')
        counts = (self.starts, self.completions, self.cancellations,
                  self.note_writes, self.rest_writes, self.disable_writes)
        if any(type(value) is not int or value < 0 for value in counts):
            raise Trap('OT715 IAL state requires nonnegative lifecycle counters')
        if (self.starts != self.completions+self.cancellations+int(self.active)
                or self.disable_writes < self.completions+self.cancellations
                or self.cancel_requested and not self.active):
            raise Trap('OT715 IAL state contains an inconsistent native lifecycle')
        if type(self.last_control) is not int or not 0 <= self.last_control <= 0xFFFF:
            raise Trap('OT715 IAL state contains an invalid retained tone register')
        if self.output_error is not None and not isinstance(self.output_error, str):
            raise Trap('OT715 IAL state contains an invalid host output diagnostic')
        if self.active and self.descriptor is None:
            raise Trap('OT715 IAL active state lacks its original descriptor')
        if (self.note_due is not None and (type(self.note_due) is not int or self.note_due < 0)):
            raise Trap('OT715 IAL state contains an invalid tone deadline')
        if (self.note_origin is not None and (type(self.note_origin) is not int or self.note_origin < 0)
                or (self.note_due is None) != (self.note_origin is None)
                or self.note_due is not None and self.note_due < self.note_origin):
            raise Trap('OT715 IAL state contains an invalid oscillator phase origin')
        if self.note_due is not None:
            if (not self.active or not register_transition
                    and m.audio.values.get(0x0600B000) != self.last_control):
                raise Trap('OT715 IAL retained note differs from its committed native register')
            if self.last_control & 0x8000:
                register_frequency(self.last_control)

    def observe_request(self, uc, address, size, data):
        m = self.machine
        descriptor = m.read(0x0307EBDC, 12)
        if descriptor[4:6] != b'\1\0' or not self.admits(descriptor):
            return
        self.validate()
        if (m.cpu.cpsr & 0x3F != 0x33 or m.cpu.reg(5) != 0x0307EB84
                or m.cpu.reg(6) != 0x0307EBE8 or self.pending_descriptor is not None):
            raise Trap('OT715 IAL lacks its original descriptor copy consumer')
        m.host_audio.stop_finished()
        self.pending_descriptor = descriptor
        m.trace('audio', 'ot715_ial_native_request', source=int.from_bytes(descriptor[:4], 'little'),
                descriptor_hex=descriptor.hex(), **m.context())

    def producer(self):
        """Validate the native file allocation and untouched IAL payload."""
        m = self.machine
        descriptor = self.pending_descriptor if self.pending_descriptor is not None else self.descriptor
        if descriptor is None:
            raise Trap('OT715 IAL has no admitted original request')
        resource, score = self.plan(descriptor)
        pointer = m.u32(0x0307EBBC)
        body = resource.data[10:]
        if (pointer & 3 or not 0x03000000 <= pointer <= 0x03200000-len(body)
                or m.u32(0x0307EBC8) != len(body) or m.u32(0x0307EBD0) != score.tempo_bpm
                or m.read(pointer, len(body)) != body or m.read(0x0307EBDC, 12) != descriptor):
            raise Trap('OT715 IAL lacks its original parsed file and native payload allocation')
        return descriptor, pointer, score

    def started(self, uc, address, size, data):
        if self.pending_descriptor is None:
            return
        self.validate()
        m, cpu = self.machine, self.machine.cpu
        descriptor, pointer, score = self.producer()
        if (self.active or cpu.cpsr & 0x3F != 0x33
                or m.u32(cpu.reg(13)+28) != 0x03C054C3
                or (cpu.reg(5), cpu.reg(6)) != (CONTEXT, pointer)
                or m.u32(CONTEXT+0x20) != pointer or m.read(CONTEXT+0x2C, 2) != b'\3\1'
                or m.read(CONTEXT+0x3C, 1)[0] != descriptor[7]
                or int.from_bytes(m.read(CONTEXT+0x3A, 2), 'little') != score.tempo_bpm):
            raise Trap('OT715 IAL lacks its original interpreter start continuation')
        self.descriptor, self.pending_descriptor = descriptor, None
        self.active, self.cancel_requested = True, False
        self.starts += 1
        m.trace('audio', 'ot715_ial_native_started', source=int.from_bytes(descriptor[:4], 'little'),
                payload=pointer, tempo=score.tempo_bpm, repeats=descriptor[7], **m.context())

    def _emit(self, value, ticks, *, elapsed_ticks=0):
        m = self.machine
        output = getattr(m, 'host_audio', None)
        if output is None:
            return
        try:
            total = round(Fraction((ticks + elapsed_ticks) * output.sample_rate * 3, 5200))
            offset = round(Fraction(elapsed_ticks * output.sample_rate * 3, 5200))
            # Round absolute note endpoints, not the remaining duration again:
            # the latter can differ by one frame after restoring fractional time.
            pcm = render_register_tone(value, total-offset, output.sample_rate,
                                       start_frame=offset, total_frames=total)
            if (hasattr(output, 'firmware_oscillator')
                    and getattr(output, 'config', {}).get('playback', True)):
                output.firmware_oscillator(pcm, output.sample_rate,
                    frequency=register_frequency(value) if value & 0x8000 else None,
                    table_pcm=register_cycle(value, output.sample_rate) if value & 0x8000 else b'',
                    start_frame=offset, channel=CHANNEL, transition_ms=SHORT_TRANSITION_MS)
            else:
                output.firmware_pcm_clip(pcm, output.sample_rate, channel=CHANNEL,
                                         transition_ms=SHORT_TRANSITION_MS)
            self.output_error = None
        except Exception as error:
            self.output_error = str(error)
            m.trace('audio', 'ot715_ial_output_unavailable', reason=str(error), **m.context())

    def register_changed(self, uc, address, size, data):
        if not self.active:
            return
        # This exact original STRH continuation has committed the next value;
        # the retained previous note is reconciled below before any save/load.
        self.validate(register_transition=True)
        m, cpu = self.machine, self.machine.cpu
        value = m.audio.values.get(0x0600B000)
        if cpu.cpsr & 0x3F != 0x33 or type(value) is not int:
            raise Trap('OT715 IAL register output lacks original Thumb halfword storage')
        if address == 0x03C02948:
            if value & 0x8000:
                raise Trap('OT715 IAL native disable retained its enable bit')
            self.disable_writes += 1
            self.note_due = None
            self.note_origin = None
            if getattr(m, 'host_audio', None) is not None:
                m.host_audio.stop(CHANNEL)
            if self.cancel_requested:
                self.active, self.cancel_requested = False, False
                self.cancellations += 1
            return
        if (m.read(CONTEXT+0x2C, 2) != b'\3\1'
                or int.from_bytes(m.read(CONTEXT+0x32, 2), 'little') != 0):
            raise Trap('OT715 IAL register event lacks its original expired native countdown')
        count = int.from_bytes(m.read(CONTEXT+0x34, 2), 'little')
        encoded = int.from_bytes(m.read(CONTEXT+0x36, 2), 'little') & 0x3FFF
        if address == 0x03C2653C and encoded:
            # Both the note BL return and the rest store converge here. The
            # committed03C0293C observer already emitted this native note.
            if value != self.last_control or self.note_due is None:
                raise Trap('OT715 IAL common note continuation lost its register event')
            return
        if not count or count > 6500:
            raise Trap('OT715 IAL native tone duration is outside the bounded preview')
        if address == 0x03C0293C:
            if cpu.reg(14) != 0x03C26533 or not value & 0x8000 or value & 0x3FFF != encoded:
                raise Trap('OT715 IAL note does not match its original interpreter register write')
            self.note_writes += 1
        elif value & 0x8000 or encoded:
            raise Trap('OT715 IAL rest does not match its original zero-frequency branch')
        else:
            self.rest_writes += 1
        ticks = count * 2 * m.frame_timer.frame_ticks
        self.last_control, self.note_due, self.note_origin = value, m.time + ticks, m.time
        m.trace('audio', 'ot715_ial_register_note' if value & 0x8000 else 'ot715_ial_register_rest',
                register=value, frequency_hz=(register_frequency(value) if value & 0x8000 else None),
                countdown=count, board_ticks=ticks, note_due=self.note_due,
                rendering='MODEL FIT quarter-duty pulse; original register pitch/countdown', **m.context())
        self._emit(value, ticks)

    def cancelled(self, uc, address, size, data):
        if self.active:
            self.validate()
            self.cancel_requested = True  # Original03C02948 performs the stop.

    def completed(self, uc, address, size, data):
        if not self.active:
            return
        self.validate()
        m = self.machine
        # The original seven-entry dispatch table sends IAL terminal state4
        # to03C263F6. State2 at03C263F0 belongs to a different sound path.
        if (m.cpu.cpsr & 0x3F != 0x33
                or (m.cpu.reg(0), m.cpu.reg(1), m.cpu.reg(4), m.cpu.reg(6))
                != (0, 4, CONTEXT+0x20, CONTEXT)
                or m.read(CONTEXT+0x2C, 1) != b'\4'
                or m.audio.values.get(0x0600B000, 0) & 0x8000 or self.cancel_requested):
            raise Trap('OT715 IAL completion lacks its original terminal state/disabled oscillator')
        self.active = False
        self.note_due = None
        self.note_origin = None
        self.completions += 1
        m.trace('audio', 'ot715_ial_native_completed', **m.context())

    def resume_audio(self):
        if not self.active or self.note_due is None:
            return
        self.validate()
        if self.active and self.note_due is not None and self.note_due > self.machine.time:
            self._emit(self.last_control, self.note_due-self.machine.time,
                       elapsed_ticks=self.machine.time-self.note_origin)
        elif self.last_control & 0x8000:
            # Its duration is software's expected two-frame countdown, not a
            # hardware automatic-off register. A restored enabled oscillator
            # remains on until the original interpreter commits rest/disable.
            output = getattr(self.machine, 'host_audio', None)
            if output is not None and hasattr(output, 'firmware_oscillator'):
                offset = round(Fraction((self.machine.time-self.note_origin)*output.sample_rate*3, 5200))
                try:
                    output.firmware_oscillator(b'', output.sample_rate,
                        frequency=register_frequency(self.last_control),
                        table_pcm=register_cycle(self.last_control, output.sample_rate),
                        start_frame=offset, channel=CHANNEL, transition_ms=SHORT_TRANSITION_MS)
                    self.output_error = None
                except Exception as error:
                    self.output_error = str(error)
                    self.machine.trace('audio', 'ot715_ial_output_unavailable', reason=str(error),
                                       **self.machine.context())

    def snapshot(self):
        return dict(active=self.active, starts=self.starts, completions=self.completions,
                    cancellations=self.cancellations, notes=self.note_writes, rests=self.rest_writes,
                    disables=self.disable_writes, note_due=self.note_due, note_origin=self.note_origin,
                    output_error=self.output_error,
                    descriptor_hex=self.descriptor.hex() if self.descriptor is not None else None,
                    tone_clock_hz=TONE_CLOCK_HZ, timing='original two-frame native countdown',
                    rendering='MODEL FIT quarter-duty pulse; original register-driven pitch/lifecycle',
                    waveform_policy=WAVEFORM_POLICY,
                    waveform_fit=dict(source_id='ot715-ringtones-field-001', duty=PULSE_DUTY,
                                      scope='harmonic family; no capture-response fit'),
                    host_lifetime='held while enabled; deterministic capture retains finite note plan')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
