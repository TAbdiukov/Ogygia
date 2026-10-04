"""Search must reject plateaus, discontinuities and missing native boot trials."""
from ot715.timing_search import bracket, classify, bracket_repeats, classify_repeats, summarize_repeats


def test_monotonic_threshold_is_bracketed_in_exact_work_units():
    samples = [('1/4', 12), ('1/2', 8), ('1', 6), ('2', 5)]
    assert classify(samples)['kind'] == 'nonincreasing'
    assert tuple(map(str, bracket(samples, 7))) == ('1/2', '1')


def test_plateau_is_feasible_range_not_a_physical_clock_estimate():
    samples = [('1', 6), ('2', 6.001), ('4', 6)]
    assert classify(samples)['kind'] == 'plateau'
    assert bracket(samples, 6) is None


def test_nonmonotonic_native_scheduling_requires_grid_instead_of_bisection():
    samples = [('1', 6), ('2', 5), ('4', 7)]
    assert classify(samples)['kind'] == 'nonmonotonic'
    assert bracket(samples, 6) is None


def test_failed_or_under_sampled_sweep_cannot_establish_monotonicity():
    assert classify([('1', 6), ('2', None), ('4', 5)])['kind'] == 'insufficient'
    assert classify([('1', 6), ('2', 5)])['kind'] == 'insufficient'


def test_out_of_range_target_does_not_create_an_extrapolated_bracket():
    assert bracket([('1', 8), ('2', 7), ('4', 6)], 5) is None


def test_local_plateau_below_resolution_does_not_create_a_bisection_bracket():
    assert bracket([('1', 8), ('2', 6.001), ('4', 6)], 6.0005) is None


def test_nonfinite_measurement_is_missing_evidence():
    for value in (float('nan'), float('inf')):
        assert classify([('1', 8), ('2', value), ('4', 6)])['kind'] == 'insufficient'


def test_later_repeat_failure_invalidates_an_otherwise_monotonic_bracket():
    samples = [('1', 8), ('1', 8), ('2', 7), ('2', None), ('4', 6), ('4', 6)]
    summary = classify_repeats(samples)
    assert summary['kind'] == 'insufficient' and not summary['bisection_valid']
    assert summary['repeats'][1]['failed_trials'] == 1
    assert bracket_repeats(samples, 7.5) is None


def test_repeat_variation_is_recorded_without_smoothing_into_a_slope():
    samples = [('1', 8), ('1', 9), ('2', 7), ('2', 7), ('4', 6), ('4', 6)]
    summary = classify_repeats(samples)
    assert summary['kind'] == 'variable' and not summary['bisection_valid']
    assert summary['repeats'][0]['spread_seconds'] == 1
    assert summary['repeats'][0]['median_seconds'] == 8.5
    assert bracket_repeats(samples, 7.5) is None


def test_consistent_repeats_establish_a_bracket_using_every_trial():
    samples = [('1', 8.001), ('1', 8), ('2', 7), ('2', 7.001), ('4', 6), ('4', 6.001)]
    summary = classify_repeats(samples)
    assert summary['kind'] == 'nonincreasing' and summary['bisection_valid']
    assert all(row['trials'] == 2 for row in summary['repeats'])
    assert tuple(map(str, bracket_repeats(samples, 7.5))) == ('1', '2')


def test_single_bisection_candidate_summary_rejects_failed_or_nonfinite_repeats():
    for value in (None, float('nan'), float('inf')):
        summary = summarize_repeats([('3/2', 7), ('3/2', value)])
        assert not summary['all_trials_valid']
        assert summary['repeats'][0]['failed_trials'] == 1
