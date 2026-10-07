"""Optional generic native additive-voice arithmetic, with no device timing.

Python computes exact segment origins and envelope transitions. The CRT-free
helper iterates oscillators over at most 2048 samples, then starts again from
absolute time to bound recurrence drift. Missing helpers return None so the
device retains its original complete Python renderer. This is host computation,
never a source of IRQs, completion deadlines or physical clock conclusions.
"""
import ctypes
from array import array
from dataclasses import dataclass
from functools import lru_cache
import math


SEGMENT_FRAMES = 2048
MAX_WORK = 50_000_000


@dataclass(frozen=True)
class Partial:
    frequency: float
    amplitude: float
    decay: float
    hold: float = 0.0
    sustain: float = 0.0


@dataclass(frozen=True)
class Voice:
    start: float
    gate: float
    attack: float
    release: float
    gain: float
    partials: tuple[Partial, ...]


class _Oscillator(ctypes.Structure):
    _fields_ = [(name, ctypes.c_double) for name in
               ('sine', 'cosine', 'sine_step', 'cosine_step',
                'decay', 'decay_step', 'sustain', 'amplitude')]


@lru_cache(maxsize=1)
def _library():
    try:
        from phoneemu.native_hooks import _load_library
        library, _ = _load_library()
        library.phoneemu_audio_oscillator_size.argtypes = []
        library.phoneemu_audio_oscillator_size.restype = ctypes.c_uint32
        if library.phoneemu_audio_oscillator_size() != ctypes.sizeof(_Oscillator):
            return None
        library.phoneemu_audio_mix_segment.argtypes = [ctypes.POINTER(ctypes.c_double),
            ctypes.c_uint32, ctypes.POINTER(_Oscillator), ctypes.c_uint32,
            *([ctypes.c_double] * 5)]
        library.phoneemu_audio_mix_segment.restype = ctypes.c_int
        library.phoneemu_audio_quantize.argtypes = [ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_short), ctypes.c_uint32]
        library.phoneemu_audio_quantize.restype = ctypes.c_int
        return library
    except (AttributeError, OSError, ValueError):
        return None


def backend():
    return 'native segmented oscillators' if _library() is not None else 'python fallback'


def _extent(voice, rate, frames):
    first = round(voice.start * rate)
    while first < frames and first / rate < voice.start:
        first += 1
    return first, min(frames, round((voice.start + voice.gate + voice.release * 8) * rate))


def render_additive(voices, sample_rate, duration_us, *, initial_mix=None):
    """Return bounded signed16 LE PCM, or None when the optional DLL is absent.

    Each partial's amplitude is multiplied by sustain plus an exponential decay
    that begins after hold. Every voice has a linear capped attack and an
    exponential release after its gate. Overlapping voices accumulate in double
    precision; only the final output saturates. An optional wide initial_mix
    supplies other generated voices before that same final quantization.
    The model/values belong to the
    caller, not this generic arithmetic layer.
    """
    if (type(sample_rate) is not int or not 8000 <= sample_rate <= 96000
            or type(duration_us) is not int or not 0 < duration_us <= 60_000_000):
        raise ValueError('Additive rendering requires a bounded rate and duration')
    if not isinstance(voices, (tuple, list)) or len(voices) > 4096:
        raise ValueError('Additive rendering requires at most 4096 voices')
    frames = round(duration_us * sample_rate / 1_000_000)
    if initial_mix is not None and (not isinstance(initial_mix, array)
            or initial_mix.typecode != 'd' or len(initial_mix) != frames
            or any(not math.isfinite(v) or abs(v) > 2**31 for v in initial_mix)):
        raise ValueError('Additive initial mix requires bounded finite double samples')
    work, plans = 0, []
    for voice in voices:
        if not isinstance(voice, Voice):
            raise ValueError('Additive rendering requires Voice records')
        values = (voice.start, voice.gate, voice.attack, voice.release, voice.gain)
        if (any(type(x) not in (int, float) or not math.isfinite(x) for x in values)
                or voice.start < 0 or voice.start * 1_000_000 > duration_us
                or min(voice.gate, voice.attack, voice.release) <= 0
                or abs(voice.gain) > 32768
                or not isinstance(voice.partials, tuple) or not 1 <= len(voice.partials) <= 16):
            raise ValueError('Additive voice fields are outside supported bounds')
        for partial in voice.partials:
            if not isinstance(partial, Partial):
                raise ValueError('Additive voice requires Partial records')
            values = (partial.frequency, partial.amplitude, partial.decay, partial.hold, partial.sustain)
            if (any(type(x) not in (int, float) or not math.isfinite(x) for x in values)
                    or not 0 < partial.frequency < sample_rate / 2
                    or abs(partial.amplitude) > 16 or partial.decay <= 0
                    or partial.hold < 0 or not 0 <= partial.sustain <= 1):
                raise ValueError('Additive partial fields are outside supported bounds')
        first, last = _extent(voice, sample_rate, frames)
        work += max(0, last-first) * len(voice.partials)
        if work > MAX_WORK:
            raise ValueError('Additive rendering exceeds bounded oscillator work')
        plans.append((voice, first, last))
    library = _library()
    if library is None:
        return None
    mixed = ((ctypes.c_double * frames)() if initial_mix is None else
             (ctypes.c_double * frames).from_buffer_copy(initial_mix))
    step = 1 / sample_rate
    for voice, first, last in plans:
        # Rounded clip length can precede a fractional onset by one sample.
        # Such a voice has no output samples; sorting reversed extents would
        # otherwise construct a segment beyond the allocated mix buffer.
        if last <= first:
            continue
        # Split every branch boundary as well as periodically resetting phase.
        cuts = {first, last}
        for event in (voice.attack, voice.gate, *(p.hold for p in voice.partials)):
            boundary = math.ceil((voice.start + event) * sample_rate)
            # Absolute division can put an exact transition fractionally below
            # its relative time. Never carry that old branch through a segment.
            while boundary < last and boundary / sample_rate - voice.start < event:
                boundary += 1
            if first < boundary < last:
                cuts.add(boundary)
        cuts = sorted(cuts)
        for left, right in zip(cuts, cuts[1:]):
            for origin in range(left, right, SEGMENT_FRAMES):
                count = min(SEGMENT_FRAMES, right-origin)
                time = origin / sample_rate - voice.start
                oscillators = []
                for p in voice.partials:
                    angle, rotation = math.tau*p.frequency*time, math.tau*p.frequency*step
                    oscillators.append(_Oscillator(math.sin(angle), math.cos(angle),
                        math.sin(rotation), math.cos(rotation),
                        math.exp(-max(0.0, time-p.hold)/p.decay),
                        math.exp(-step/p.decay) if time >= p.hold else 1,
                        p.sustain, p.amplitude))
                records = (_Oscillator * len(oscillators))(*oscillators)
                envelope = min(1.0, time/voice.attack)
                envelope_step = step/voice.attack if time < voice.attack else 0
                release = math.exp(-(time-voice.gate)/voice.release) if time > voice.gate else 1
                # At the exact gate sample the release is1; the next sample decays.
                release_step = math.exp(-step/voice.release) if time >= voice.gate else 1
                pointer = ctypes.cast(ctypes.byref(mixed, origin*ctypes.sizeof(ctypes.c_double)),
                                      ctypes.POINTER(ctypes.c_double))
                result = library.phoneemu_audio_mix_segment(pointer, count, records,
                    len(records), voice.gain, envelope, envelope_step, release, release_step)
                if result:
                    raise ValueError(f'Native additive segment rejected the request: {result}')
    output = (ctypes.c_short * frames)()
    result = library.phoneemu_audio_quantize(mixed, output, frames)
    if result:
        raise ValueError(f'Native additive quantizer rejected the request: {result}')
    return bytes(output)
