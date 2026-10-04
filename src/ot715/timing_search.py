"""Bounded work-rate experiments: establish monotonicity before bisection."""
from fractions import Fraction
from math import isfinite
from statistics import median


def classify(samples, *, tolerance=0.002):
    """Classify ordered (exact work scale, observed seconds) without smoothing.

    Tolerance is observational resolution, not a fitted device constant.
    A plateau or a failed/missing trial does not establish a searchable slope.
    """
    values = sorted((Fraction(str(scale)), value) for scale, value in samples)
    if len(values) < 3 or any(value is None or not isfinite(value) for _, value in values):
        return dict(kind='insufficient', bisection_valid=False)
    if len({scale for scale, _ in values}) != len(values):
        raise ValueError('Monotonicity trials must have distinct work scales')
    differences = [b[1] - a[1] for a, b in zip(values, values[1:])]
    negative = any(value < -tolerance for value in differences)
    positive = any(value > tolerance for value in differences)
    kind = ('nonmonotonic' if negative and positive else 'nonincreasing' if negative
            else 'nondecreasing' if positive else 'plateau')
    return dict(kind=kind, bisection_valid=kind in ('nonincreasing', 'nondecreasing'),
                resolution_seconds=tolerance, adjacent_residuals=differences)


def bracket(samples, target, *, tolerance=0.002):
    if not classify(samples, tolerance=tolerance)['bisection_valid']:
        return None
    values = sorted((Fraction(str(scale)), value) for scale, value in samples)
    for left, right in zip(values, values[1:]):
        if abs(left[1] - right[1]) > tolerance and min(left[1], right[1]) <= target <= max(left[1], right[1]):
            return left[0], right[0]
    return None


def summarize_repeats(samples, *, tolerance=0.002):
    """Retain every trial; failures and observed spread cannot disappear.

    Representative medians are suitable for slope classification only when
    all repeats succeeded and their spread fits the observational resolution.
    Missing/nonfinite measurements remain explicit failed trials.
    """
    groups = {}
    for scale, value in samples:
        groups.setdefault(Fraction(str(scale)), []).append(value)
    repeats, representatives = [], []
    for scale, observed in sorted(groups.items()):
        valid = [value for value in observed if value is not None and isfinite(value)]
        failed = len(observed) - len(valid)
        representative = None if failed or not valid else median(valid)
        spread = None if not valid else max(valid) - min(valid)
        repeats.append(dict(scale=str(scale), trials=len(observed), failed_trials=failed,
            observed_seconds=observed, minimum_seconds=min(valid) if valid else None,
            maximum_seconds=max(valid) if valid else None, spread_seconds=spread,
            median_seconds=representative))
        representatives.append((str(scale), representative))
    return dict(samples=representatives, repeats=repeats, resolution_seconds=tolerance,
                all_trials_valid=bool(repeats) and all(not row['failed_trials'] for row in repeats),
                repeat_variance_within_resolution=bool(repeats) and all(
                    row['spread_seconds'] is not None and row['spread_seconds'] <= tolerance
                    for row in repeats))


def classify_repeats(samples, *, tolerance=0.002):
    summary = summarize_repeats(samples, tolerance=tolerance)
    if not summary['all_trials_valid']:
        classification = dict(kind='insufficient', bisection_valid=False)
    elif not summary['repeat_variance_within_resolution']:
        classification = dict(kind='variable', bisection_valid=False)
    else:
        classification = classify(summary['samples'], tolerance=tolerance)
    return dict(summary, **classification)


def bracket_repeats(samples, target, *, tolerance=0.002):
    summary = classify_repeats(samples, tolerance=tolerance)
    if not summary['bisection_valid']:
        return None
    return bracket(summary['samples'], target, tolerance=tolerance)
