"""Generated-source preservation, phase/bounds and independent native arithmetic."""
from array import array
import math

import pytest

from phoneemu.audio import reconstruction as module
from phoneemu.audio.reconstruction import SincReconstructor


def tone(frequency, *, rate=8000, seconds=.7, amplitude=1.):
    return [amplitude * math.sin(math.tau * frequency * index / rate)
            for index in range(round(rate * seconds))]


def coherent_amplitude(values, frequency, rate, start_frame):
    # 0.6s gives integer cycles at these test frequencies; the source and
    # output image frequencies are orthogonal in this complete interior span.
    sine = sum(value * math.sin(math.tau * frequency * (index + start_frame) / rate)
               for index, value in enumerate(values)) * 2 / len(values)
    cosine = sum(value * math.cos(math.tau * frequency * (index + start_frame) / rate)
                 for index, value in enumerate(values)) * 2 / len(values)
    return math.hypot(sine, cosine)


@pytest.mark.parametrize('frequency,tolerance_db', [(500, .05), (1000, .05),
    (2000, .05), (3000, .05), (3500, .05), (3900, .5)])
def test_generated_spectrum_preserved_through_source_nyquist_transition(monkeypatch, frequency, tolerance_db):
    monkeypatch.setattr(module, '_library', lambda: None)
    output_rate = 22050
    origin_frame, count = round(.05 * output_rate), round(.6 * output_rate)
    reconstructed = SincReconstructor(tone(frequency))
    values = reconstructed.render(origin_frame * 8000 / output_rate,
                                   8000 / output_rate, count)
    level = coherent_amplitude(values, frequency, output_rate, origin_frame)
    assert abs(20 * math.log10(level)) <= tolerance_db
    # The mirrored image is beyond the 8k source Nyquist and must not become
    # an extra high-frequency voice when upsampling.
    image = coherent_amplitude(values, 8000 - frequency, output_rate, origin_frame)
    assert image < .06 if frequency == 3900 else image < .002


def test_constant_gain_wide_linearity_exact_integers_and_zero_exterior():
    source = [2_000_000.] * 300
    a, b = SincReconstructor(source), SincReconstructor([-v for v in source])
    for position in (90.1, 90.5, 90.9999, 145.123456):
        assert a.sample(position) == pytest.approx(2_000_000., rel=2e-15)
        assert a.sample(position) + b.sample(position) == 0
    for index in (0, 1, 150, 299):
        assert a.sample(index) == source[index]
    for position in (-1, -.25, 300, 1000):
        assert a.sample(position) == 0
    # Zero extension is used at edges; a truncated kernel is not normalized
    # anew to conceal the boundary or manufacture extra energy there.
    edge = SincReconstructor([1.] * 300)
    assert abs(edge.sample(.5) - 1) > .01


def test_source_is_validated_and_copied_once():
    class Source:
        def __init__(self): self.reads = 0
        def __len__(self): return 200
        def __iter__(self):
            self.reads += 1
            yield from range(200)
    original = Source()
    reconstructed = SincReconstructor(original)
    for position in (80.25, 85.75, 99, 105.1): reconstructed.sample(position)
    assert original.reads == 1
    values = [float(i) for i in range(200)]
    copied = SincReconstructor(values)
    values[99] = math.nan
    assert copied.sample(99) == 99


def test_nearest_phase_quantization_has_bounded_error_without_pitch_or_drift():
    # Frequencies comfortably inside the passband have negligible kernel
    # attenuation, isolating the phase grid against an independent sine.
    frequency = 1000
    reconstructed = SincReconstructor(tone(frequency))
    positions = [1000 + phase / module.PHASES + .499 / module.PHASES
                 for phase in range(0, module.PHASES, 37)]
    errors = [abs(reconstructed.sample(p) - math.sin(math.tau * frequency * p / 8000))
              for p in positions]
    assert max(errors) < .0001
    # Rounding the last fractional phase carries to the next integer sample.
    assert reconstructed.sample(1000 + 1 - .49 / module.PHASES) == reconstructed.sample(1001)


@pytest.mark.parametrize('source', [[], b'123', [math.nan], [math.inf],
    [True], [complex(1, 0)], [module.MAX_ABS_SAMPLE + 1]])
def test_invalid_sources_reject_explicitly(source):
    with pytest.raises(ValueError, match='source'):
        SincReconstructor(source)


def test_extent_work_and_output_bounds_reject_before_read_or_allocation():
    class Oversized:
        def __len__(self): return module.MAX_SOURCE_SAMPLES + 1
        def __iter__(self): raise AssertionError('must reject before reading')
    with pytest.raises(ValueError, match='extent'): SincReconstructor(Oversized())
    source = SincReconstructor([1.] * 200, max_work=module.TAPS)
    source.sample(90.5)
    with pytest.raises(ValueError, match='work'): source.sample(91)
    source = SincReconstructor([1.] * 200, max_work=module.TAPS)
    with pytest.raises(ValueError, match='work'): source.render(90.25, .5, 2)
    assert source.work == 0
    with pytest.raises(ValueError, match='count'):
        source.render(0, 1, module.MAX_OUTPUT_SAMPLES + 1)
    assert source.work == 0


def test_inconsistent_source_iterator_rejects_at_declared_extent():
    class Growing:
        yielded = 0
        def __len__(self): return 1
        def __iter__(self):
            while True:
                self.yielded += 1
                yield 0.
    growing = Growing()
    with pytest.raises(ValueError, match='changed'):
        SincReconstructor(growing)
    assert growing.yielded == 2
    class Shrinking:
        def __len__(self): return 2
        def __iter__(self): yield 0.
    with pytest.raises(ValueError, match='changed'):
        SincReconstructor(Shrinking())


@pytest.mark.parametrize('position', [math.nan, math.inf, True, '1'])
def test_invalid_position_rejects_without_consuming_budget(position):
    source = SincReconstructor([1.] * 200)
    with pytest.raises(ValueError, match='position'): source.sample(position)
    assert source.work == 0


@pytest.mark.parametrize('origin,step,count', [(math.nan, 1, 1), (0, 0, 1),
    (0, math.inf, 1), (0, -.1, 1), (0, True, 1), (0, 1, True), (1e308, 1e308, 3)])
def test_invalid_render_arguments_reject_without_consuming_budget(origin, step, count):
    source = SincReconstructor([1.] * 200)
    with pytest.raises(ValueError, match='render'): source.render(origin, step, count)
    assert source.work == 0


def test_integer_render_returns_exact_wide_source_and_bounded_zeroes(monkeypatch):
    monkeypatch.setattr(module, '_library', lambda: (_ for _ in ()).throw(AssertionError('unneeded native lookup')))
    values = array('d', [100_000., -.25, 20., 3.5])
    source = SincReconstructor(values)
    assert source.render(-1, 1, 6) == array('d', [0., *values, 0.])
    assert source.work == 6
    assert source.render(0, 1, 0) == array('d')


def test_native_matches_complete_python_fallback_with_fractional_origin_and_edges(monkeypatch):
    library = module._library()
    if library is None:
        pytest.skip('Build the optional native reconstruction arithmetic for equivalence')
    source = tone(3100, seconds=.2, amplitude=40000)
    for origin, step, count in ((-1.25, 8000 / 22050, 4600),
                               (77.12345, 1 / 3, 200), (1598.75, .5, 20)):
        actual = SincReconstructor(source).render(origin, step, count)
        with monkeypatch.context() as context:
            context.setattr(module, '_library', lambda: None)
            expected = SincReconstructor(source).render(origin, step, count)
        assert actual == pytest.approx(expected, abs=1e-9)
