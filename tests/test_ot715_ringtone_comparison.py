"""Development analysis guards and unwarped event comparison mathematics."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

np = pytest.importorskip('numpy', reason='Optional acoustic analysis environment requires NumPy')
pytest.importorskip('scipy', reason='Optional acoustic analysis environment requires SciPy')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('ringtone_compare',
    ROOT / 'scripts' / 'compare_ot715_ringtone_events.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def test_partial_estimator_retains_octave_and_uses_original_rate():
    rate = 48000
    t = np.arange(7200) / rate
    # Harmonic/other-voice amplitudes deliberately exceed the matched partial.
    samples = .2 * np.sin(2 * np.pi * 830.3 * t) + .8 * np.sin(2 * np.pi * 1660.6 * t)
    result = tool.peak_frequency(samples, rate, 830, 30)
    assert result['frequency_hz'] == pytest.approx(830.3, abs=.2)
    assert result['window_seconds'] == .15
    assert tool.peak_frequency(samples, rate, 1661, 30)['frequency_hz'] == pytest.approx(1660.6, abs=.2)


def test_unwarped_interval_ratio_direction_and_local_drift():
    rows = tool.timing_ratios([.5, .9, 1.4], [2, 2.2, 2.6])
    assert [r['tempo_ratio_emu_over_ref'] for r in rows] == pytest.approx([2, 1.25])
    assert [r['unwarped_interval_error_seconds'] for r in rows] == pytest.approx([-.2, -.1])
    with pytest.raises(ValueError, match='increasing'):
        tool.timing_ratios([0, 1], [2, 2])


@pytest.mark.parametrize('state,manifest', [('failed', True), ('complete', False)])
def test_incomplete_pack_rejects_before_reading_source_or_creating_output(tmp_path, state, manifest):
    pack = tmp_path / 'pack'
    pack.mkdir()
    (pack / 'build_status.json').write_text(json.dumps({'status': state}))
    if manifest:
        (pack / 'manifest.json').write_text('{}')
    output = tmp_path / 'output'
    with pytest.raises(ValueError, match='status=complete'):
        tool.compare(pack, tmp_path / 'unused-pairs.json', output)
    assert not output.exists()


def test_frequency_search_cannot_silently_choose_boundary_or_zero_signal():
    rate = 22050
    t = np.arange(2205) / rate
    with pytest.raises(ValueError, match='AC energy'):
        tool.peak_frequency(np.zeros_like(t), rate, 900, 20)
    with pytest.raises(ValueError, match='Nyquist'):
        tool.peak_frequency(t, rate, 11000, 100)
