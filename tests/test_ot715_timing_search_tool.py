"""The sweep tool must not discard later failed grid/candidate repeats."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('failed_phase', ['grid', 'bisection'])
def test_sweep_uses_all_repeats_before_classifying_or_refining(tmp_path, monkeypatch, failed_phase):
    script = Path(__file__).resolve().parents[1] / 'scripts/sweep_ot715_work.py'
    spec = importlib.util.spec_from_file_location('sweep_tool_under_test', script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    counts = {}
    def measured_trial(command, **kwargs):
        directory = Path(command[command.index('--output') + 1])
        scale = command[command.index('--work-scale') + 1]
        phase = directory.name.split('-')[0]
        repeat = counts.get((phase, scale), 0)
        counts[phase, scale] = repeat + 1
        failed = phase == failed_phase and repeat == 1 and (phase == 'bisection' or scale == '2')
        seconds = {'1': 8, '2': 7, '4': 6}.get(scale, 7.5)
        report = dict(result='failed' if failed else 'native_boot_complete', source_changed_during_run=False,
            stages={'events': {} if failed else {name: {'guest_seconds': seconds} for name in (
                'first_nonblank', 'startup_audio_begin', 'animation_end', 'home_visible')}})
        directory.mkdir()
        (directory / 'measurement.json').write_text(json.dumps(report), encoding='utf8')
        return SimpleNamespace(returncode=1 if failed else 0, stdout='', stderr='')
    monkeypatch.setattr(module.subprocess, 'run', measured_trial)
    output = tmp_path / 'sweep'
    assert module.main(['--firmware', str(tmp_path / 'external.dat'), '--output', str(output),
                        '--scales', '1,2,4', '--repeats', '2', '--bisect-target', '7.5']) == 0
    result = json.loads((output / 'search.json').read_text(encoding='utf8'))
    assert not result['bisection']['performed']
    if failed_phase == 'grid':
        assert len(result['trials']) == 6
        assert result['analyses']['1']['home_visible']['kind'] == 'insufficient'
    else:
        assert len(result['trials']) == 8
        candidate = result['bisection']['candidates'][0]
        assert not candidate['all_trials_valid'] and candidate['repeats'][0]['trials'] == 2
        assert candidate['repeats'][0]['failed_trials'] == 1


def load_sweep():
    script = Path(__file__).resolve().parents[1] / 'scripts/sweep_ot715_work.py'
    spec = importlib.util.spec_from_file_location('sweep_review_under_test', script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_trial(directory, seconds, *, source_changed=False):
    directory.mkdir()
    report = dict(result='native_boot_complete', source_changed_during_run=source_changed,
        stages={'events': {name: {'guest_seconds': seconds} for name in (
            'first_nonblank', 'startup_audio_begin', 'animation_end', 'home_visible')}})
    (directory / 'measurement.json').write_text(json.dumps(report), encoding='utf8')
    return SimpleNamespace(returncode=0, stdout='', stderr='')


@pytest.mark.parametrize('phase', ['grid', 'bisection'])
@pytest.mark.parametrize('problem', ['child_exit_nonzero', 'source_changed_during_run',
                                    'source_identity_unverified'])
def test_success_report_does_not_hide_failed_exit_or_unverified_source(tmp_path, monkeypatch, phase, problem):
    module = load_sweep()
    def measured(command, **kwargs):
        directory = Path(command[command.index('--output') + 1])
        scale = command[command.index('--work-scale') + 1]
        result = write_trial(directory, {'1': 8, '2': 7, '4': 6}.get(scale, 7.5))
        if directory.name.startswith(phase) and (phase == 'bisection' or scale == '2'):
            if problem == 'child_exit_nonzero':
                result.returncode = 1  # e.g. cleanup failed after report submission.
            else:
                path = directory / 'measurement.json'
                report = json.loads(path.read_text(encoding='utf8'))
                if problem == 'source_changed_during_run':
                    report['source_changed_during_run'] = True
                else:
                    report.pop('source_changed_during_run')
                path.write_text(json.dumps(report), encoding='utf8')
        return result
    monkeypatch.setattr(module.subprocess, 'run', measured)
    output = tmp_path / 'sweep'
    module.main(['--firmware', str(tmp_path / 'external.dat'), '--output', str(output),
                 '--scales', '1,2,4', '--bisect-target', '7.5'])
    result = json.loads((output / 'search.json').read_text(encoding='utf8'))
    failed = [row for row in result['trials'] if not row['measurement_valid']]
    assert len(failed) == 1 and failed[0]['invalid_reasons'] == [problem]
    assert not result['bisection']['performed']
    if phase == 'grid':
        assert result['analyses']['1']['home_visible']['kind'] == 'insufficient'
    else:
        assert result['bisection']['candidates'][0]['repeats'][0]['failed_trials'] == 1


def test_failed_child_before_output_creation_is_retained(tmp_path, monkeypatch):
    module = load_sweep()
    monkeypatch.setattr(module.subprocess, 'run', lambda *args, **kwargs:
                        SimpleNamespace(returncode=2, stdout='', stderr='import failed'))
    output = tmp_path / 'sweep'
    module.main(['--firmware', str(tmp_path / 'external.dat'), '--output', str(output), '--scales', '1'])
    result = json.loads((output / 'search.json').read_text(encoding='utf8'))
    assert result['trials'][0]['exit_code'] == 2 and not result['trials'][0]['measurement_valid']
    assert (output / 'grid-000/stderr.txt').read_text(encoding='utf8') == 'import failed'


@pytest.mark.parametrize('increasing', [False, True])
def test_refinement_rejects_candidate_outside_measured_endpoint_residuals(tmp_path, monkeypatch, increasing):
    module = load_sweep()
    def measured(command, **kwargs):
        directory = Path(command[command.index('--output') + 1])
        scale = command[command.index('--work-scale') + 1]
        value = {'1': 8, '2': 7, '4': 6}.get(scale, 6)
        return write_trial(directory, 14 - value if increasing else value)
    monkeypatch.setattr(module.subprocess, 'run', measured)
    output = tmp_path / 'sweep'
    module.main(['--firmware', str(tmp_path / 'external.dat'), '--output', str(output),
                 '--scales', '1,2,4', '--bisect-target', '6.5' if increasing else '7.5'])
    result = json.loads((output / 'search.json').read_text(encoding='utf8'))
    assert len(result['trials']) == 4  # Coarse grid plus the contradictory midpoint only.
    assert result['bisection']['stopped_on_contradiction']
    assert 'endpoint bracket' in result['bisection']['reason']
    assert not result['bisection']['performed']


def test_refinement_checks_all_existing_points_not_only_adjacent_deltas(tmp_path, monkeypatch):
    module = load_sweep()
    def measured(command, **kwargs):
        directory = Path(command[command.index('--output') + 1])
        scale = command[command.index('--work-scale') + 1]
        # Adjacent plateau increases fit 2ms resolution, but their accumulated
        # drift disagrees with the new interior point by more than that bound.
        value = {'1': 8, '2': 7, '3': 7.0015, '4': 7.003, '5': 6}.get(scale, 7.0008)
        return write_trial(directory, value)
    monkeypatch.setattr(module.subprocess, 'run', measured)
    output = tmp_path / 'sweep'
    module.main(['--firmware', str(tmp_path / 'external.dat'), '--output', str(output),
                 '--scales', '1,2,3,4,5', '--bisect-target', '7.0005'])
    result = json.loads((output / 'search.json').read_text(encoding='utf8'))
    assert len(result['trials']) == 6
    assert result['bisection']['stopped_on_contradiction']
    assert 'monotonic residual' in result['bisection']['reason']


def test_consistent_midpoints_continue_to_refine_a_supported_bracket(tmp_path, monkeypatch):
    from fractions import Fraction
    module = load_sweep()
    def measured(command, **kwargs):
        directory = Path(command[command.index('--output') + 1])
        scale = Fraction(command[command.index('--work-scale') + 1])
        return write_trial(directory, 9 - float(scale))
    monkeypatch.setattr(module.subprocess, 'run', measured)
    output = tmp_path / 'sweep'
    module.main(['--firmware', str(tmp_path / 'external.dat'), '--output', str(output),
                 '--scales', '1,2,4', '--bisect-target', '7.4', '--bisect-steps', '2'])
    result = json.loads((output / 'search.json').read_text(encoding='utf8'))
    assert len(result['trials']) == 5 and result['bisection']['performed']
    assert result['bisection']['bracket'] == ['3/2', '7/4']
