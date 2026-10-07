"""Bounded bandlimited reconstruction of generated wide mono samples.

This generic arithmetic knows no device, patch, clock, event or field capture.
A Kaiser 8.6 window truncates ideal source-Nyquist sinc reconstruction at 64
source samples on each side. Callers retain output rate, mixing, gain, timing,
and lifecycle ownership; downsampling requires a separate anti-alias filter.

Kernels are generated algorithmically and cached for 4096 fractional phases.
Nearest-phase quantization moves position by at most 1/8192 source sample
(15.3 ns at 8 kHz; at 3.9 kHz no more than 0.000374 rad). Coefficient normalization
preserves interior DC. It does not normalize source amplitude or each note.
Finite-support Nyquist transition remains: approximately 0.34 dB at 0.4875 of
the source rate and less than 0.05 dB through 0.4375. Integer samples are exact.
"""
from __future__ import annotations

from array import array
import ctypes
from functools import lru_cache
import math
from numbers import Real
from operator import mul


HALF_SUPPORT = 64
TAPS = 2 * HALF_SUPPORT
PHASES = 4096
BETA = 8.6
MAX_SOURCE_SAMPLES = 96_000 * 60
MAX_ABS_SAMPLE = 2 ** 31
MAX_OUTPUT_SAMPLES = 96_000 * 60
# Admit one complete supported output extent, including a long note. The
# caller's generation/voice bound separately limits aggregate reconstruction.
MAX_WORK = MAX_OUTPUT_SAMPLES * TAPS


def _i0(value):
    """Positive modified Bessel series, used only to generate fixed kernels."""
    total, term = 1.0, 1.0
    square = value * value / 4
    for order in range(1, 64):
        term *= square / (order * order)
        total += term
        if term <= total * 1e-16:
            return total
    raise ValueError('Reconstruction window series did not converge')


_WINDOW_SCALE = _i0(BETA)


@lru_cache(maxsize=PHASES)
def _phase_kernel(phase):
    if not phase:
        return array('d', (float(offset == 0) for offset in range(1 - HALF_SUPPORT, HALF_SUPPORT + 1)))
    fraction = phase / PHASES
    weights = array('d')
    for offset in range(1 - HALF_SUPPORT, HALF_SUPPORT + 1):
        distance = offset - fraction
        sinc = math.sin(math.pi * distance) / (math.pi * distance)
        window = _i0(BETA * math.sqrt(max(0., 1 - (distance / HALF_SUPPORT) ** 2))) / _WINDOW_SCALE
        weights.append(sinc * window)
    total = sum(weights)
    return array('d', (weight / total for weight in weights))


@lru_cache(maxsize=1)
def _native_kernels():
    table = array('d')
    for phase in range(PHASES):
        table.extend(_phase_kernel(phase))
    return table


@lru_cache(maxsize=1)
def _library():
    try:
        from phoneemu.native_hooks import _load_library
        library, _ = _load_library()
        library.phoneemu_audio_reconstruct.argtypes = [ctypes.POINTER(ctypes.c_double),
            ctypes.c_uint32, ctypes.POINTER(ctypes.c_double), ctypes.c_uint32,
            ctypes.c_uint32, ctypes.c_double, ctypes.c_double,
            ctypes.POINTER(ctypes.c_double), ctypes.c_uint32]
        library.phoneemu_audio_reconstruct.restype = ctypes.c_int
        return library
    except (AttributeError, OSError, ValueError):
        return None


class SincReconstructor:
    """An immutable validated source with bounded fractional-sample evaluation.

    `sample(position)` accepts an absolute source-sample position. Exterior
    source indices contribute zero; positions outside[0,len(source)) return
    zero. Near an edge the kernel is not renormalized over available samples,
    so truncation does not manufacture an artificial amplitude boost.

    The source is copied once as doubles, bounded to about 44 MiB plus 128 padding
    samples. One process-wide phase cache holds at most 4 MiB of doubles and the
    optional native bank at most another 4 MiB. A
    fractional call costs 128 taps; integer/exterior calls cost one. The per
    instance work limit rejects explicitly before evaluation; a multi-voice
    caller must also preflight its aggregate work before modifying the mix.
    """
    __slots__ = ('_samples', '_length', '_work', '_max_work')

    def __init__(self, source, *, max_work=MAX_WORK):
        if type(max_work) is not int or not 1 <= max_work <= MAX_WORK:
            raise ValueError('Reconstruction requires a bounded positive work limit')
        try:
            length = len(source)
        except TypeError as error:
            raise ValueError('Reconstruction requires a finite bounded source sequence') from error
        if isinstance(source, (str, bytes, bytearray)) or not 1 <= length <= MAX_SOURCE_SAMPLES:
            raise ValueError('Reconstruction source extent is outside supported bounds')
        samples = array('d', [0.]) * HALF_SUPPORT
        for value in source:
            if len(samples) - HALF_SUPPORT >= length:
                raise ValueError('Reconstruction source changed during validation')
            if (isinstance(value, bool) or not isinstance(value, Real)
                    or not math.isfinite(value) or abs(value) > MAX_ABS_SAMPLE):
                raise ValueError('Reconstruction source requires bounded finite real samples')
            samples.append(value)
        if len(samples) != length + HALF_SUPPORT:
            raise ValueError('Reconstruction source changed during validation')
        samples.extend(array('d', [0.]) * HALF_SUPPORT)
        self._samples, self._length = samples, length
        self._work, self._max_work = 0, max_work

    @property
    def source_samples(self):
        return self._length

    @property
    def work(self):
        return self._work

    def sample(self, position):
        if (isinstance(position, bool) or not isinstance(position, Real)
                or not math.isfinite(position)):
            raise ValueError('Reconstruction position must be finite and real')
        phase, left = self._position(position)
        cost = TAPS if phase else 1
        self._reserve(cost)
        return self._sample(left, phase)

    def _position(self, position):
        if not 0 <= position < self._length:
            phase, left = 0, None
        else:
            left = int(position)
            phase = int((position - left) * PHASES + .5)
            if phase == PHASES:
                left, phase = left + 1, 0
        return phase, left

    def _reserve(self, cost):
        if self._work + cost > self._max_work:
            raise ValueError('Reconstruction exceeds bounded sample work')
        self._work += cost

    def _sample(self, left, phase):
        if left is None or left == self._length:
            return 0.0
        if not phase:
            return self._samples[left + HALF_SUPPORT]
        # Zero padding makes edge handling the same dot product as interiors.
        return sum(map(mul, self._samples[left + 1:left + 1 + TAPS], _phase_kernel(phase)))

    def render(self, origin, step, count):
        """Return wide doubles at `origin + index * step`, without timing state.

        The complete bounded request is preflighted before output allocation.
        Work uses a conservative 128 taps per fractional frame; exactly integer
        origin/step use one. Optional native arithmetic and Python fallback use
        the same generated kernels and absolute-position phase computation.
        Neither clips, quantizes, changes amplitude or owns playback lifecycle.
        """
        if (isinstance(origin, bool) or not isinstance(origin, Real)
                or not math.isfinite(origin) or abs(origin) > MAX_SOURCE_SAMPLES or isinstance(step, bool)
                or not isinstance(step, Real) or not math.isfinite(step) or not 0 < step <= 16
                or type(count) is not int or not 0 <= count <= MAX_OUTPUT_SAMPLES
                or (count and not math.isfinite(origin + (count - 1) * step))):
            raise ValueError('Reconstruction render requires finite origin/step and bounded count')
        exact = origin == int(origin) and step == int(step)
        self._reserve(count * (1 if exact else TAPS))
        output = array('d', [0.]) * count
        if not count:
            return output
        if exact:
            for index in range(count):
                position = int(origin + index * step)
                if 0 <= position < self._length:
                    output[index] = self._samples[position + HALF_SUPPORT]
            return output
        library = _library()
        if library is not None:
            bank = _native_kernels()
            samples = (ctypes.c_double * len(self._samples)).from_buffer(self._samples)
            source = ctypes.cast(ctypes.byref(samples, HALF_SUPPORT * ctypes.sizeof(ctypes.c_double)),
                                 ctypes.POINTER(ctypes.c_double))
            kernels = (ctypes.c_double * len(bank)).from_buffer(bank)
            target = (ctypes.c_double * count).from_buffer(output)
            result = library.phoneemu_audio_reconstruct(source, self._length, kernels,
                PHASES, HALF_SUPPORT, origin, step, target, count)
            if result:
                raise ValueError(f'Native reconstruction rejected the request: {result}')
            return output
        for index in range(count):
            phase, left = self._position(origin + index * step)
            output[index] = self._sample(left, phase)
        return output
