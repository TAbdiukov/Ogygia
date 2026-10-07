"""Numerical semantics for optional development acoustic comparisons."""
import importlib.util
from pathlib import Path
import sys

import pytest

np = pytest.importorskip('numpy', reason='Optional acoustic analysis requires NumPy')
pytest.importorskip('scipy', reason='Optional acoustic analysis requires SciPy')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('percussion_comparison',
    ROOT / 'scripts' / 'compare_ot715_percussion_events.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def test_separate_modal_band_powers_preserve_weak_part_and_gain_invariance():
    rate = 22050
    t = np.arange(4410) / rate
    signal = .4 * np.sin(2 * np.pi * 700 * t) + .04 * np.sin(2 * np.pi * 3000 * t)
    bands = ((300, 1000), (2000, 4000))
    profile = tool.spectral_profile(signal, rate, bands, modal_probes=((3000, 20),))
    scaled = tool.spectral_profile(signal * .25, rate, bands)
    assert profile['bands'][1]['power_fs2'] == pytest.approx(.04 ** 2 / 2, rel=.01)
    assert profile['bands'][1]['fraction_of_declared_bands'] == pytest.approx(1 / 101, rel=.01)
    assert scaled['bands'][1]['fraction_of_declared_bands'] == pytest.approx(
        profile['bands'][1]['fraction_of_declared_bands'], rel=1e-10)
    assert profile['modal_probes'][0]['local_maximum_hz'] == pytest.approx(3000, abs=1)
    assert profile['modal_probes'][0]['peak_psd_db_relative_to_window_maximum'] == pytest.approx(-20, abs=.1)


def test_silent_candidate_is_measured_zero_with_undefined_relative_power():
    profile = tool.spectral_profile(np.zeros(1600), 8000, ((300, 1000),),
                                    concentration_band=(300, 1000))
    assert profile['rms_fs'] == profile['declared_band_power_fs2'] == 0
    assert profile['bands'][0]['fraction_of_declared_bands'] is None
    assert profile['power_fraction_around_largest_peak'] is None


def test_out_of_band_or_overlapping_measurements_are_rejected():
    signal = np.ones(800)
    with pytest.raises(ValueError, match='Nyquist'):
        tool.spectral_profile(signal, 8000, ((300, 5000),), concentration_band=(300, 1000))
    with pytest.raises(ValueError, match='nonoverlapping'):
        tool.spectral_profile(signal, 8000, ((300, 1000), (900, 2000)),
                              concentration_band=(300, 1000))


def test_peak_fraction_does_not_include_energy_outside_declared_search_band():
    rate = 8000
    t = np.arange(1600) / rate
    # A peak at the search band's lower edge has part of its window response
    # outside the band; its numerator must use the same declared extent.
    signal = np.sin(2 * np.pi * 300 * t)
    profile = tool.spectral_profile(signal, rate, ((300, 1000),),
                                    concentration_band=(300, 1000))
    assert 0 <= profile['power_fraction_around_largest_peak'] <= 1
