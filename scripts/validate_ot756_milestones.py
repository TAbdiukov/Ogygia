"""Run evidenced OT-756 reset gates; later routes never inherit early success."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ot756.cli import main as launch
from ot756.firmware import load_ot756


def native_artifact(path, limit=16*1024*1024):
    """Bounded untrusted result input, never an exception-based false pass."""
    try:
        with path.open('rb') as stream:
            raw = stream.read(limit+1)
        if len(raw) > limit:
            return {}, b'', 'Native evidence artifact exceeds its bound'
        value = json.loads(raw)
        return (value, raw, None) if type(value) is dict else ({},raw,'Native evidence is not an object')
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        return {}, b'', 'Native evidence could not be read: '+type(error).__name__


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware')
    parser.add_argument('--scenario', choices=('reset', 'startup-admission', 'lcd-startup', 'cold-off', 'cold-home', 'native-m3', 'menus', 'game',
        'persistence', 'lifecycle', 'all-supported'), default='reset')
    parser.add_argument('--config', help='Explicit OT-756 input/policy profile')
    parser.add_argument('--output', required=True)
    parser.add_argument('--max-quanta', type=int, default=10000)
    args = parser.parse_args(argv)
    output = Path(args.output)
    # Even NOT_RUN reports may not overwrite the external input through a
    # generated filename, symlink or hard link.
    image = load_ot756(args.firmware)
    target = output / 'milestone-report.json'
    protected_paths = [image.path, output / 'ot756.nv']
    if args.config is not None:
        protected_paths.append(Path(args.config))
    for protected in protected_paths:
        if protected.resolve() == target.resolve() or (
                target.exists() and protected.exists() and target.samefile(protected)):
            parser.exit(1, 'Milestone report aliases a protected input or phone storage\n')
    report = dict(scenario=args.scenario, status='NOT_RUN',
                  scope='M1 original reset through verified relocation only')
    stops = {'reset': 'RUNTIME_RELOCATION', 'all-supported': 'RUNTIME_RELOCATION',
             'startup-admission': 'STARTUP_ADMISSION', 'lcd-startup': 'LCD_STARTUP_FRAME',
             'cold-off': 'POWER_OFF', 'cold-home': None, 'native-m3': None}
    if args.scenario in stops:
        arguments = [args.firmware, '--headless', '--fresh-nvram', '--output', str(output),
                     '--max-quanta', str(args.max_quanta)]
        requested = stops[args.scenario]
        if requested is not None:
            arguments += ['--stop-at', requested]
        if args.config is not None:
            arguments += ['--config', args.config]
        if args.scenario == 'lcd-startup':
            arguments += ['--lcd-capture']
        summary_path = output / 'summary.json'
        previous_summary_time = summary_path.stat().st_mtime_ns if summary_path.is_file() else None
        native_run_id = None
        launch_error = None
        if args.scenario == 'native-m3':
            from uuid import uuid4
            from ot756.cli import validate_paths
            from ot756.validation.native_m3 import NativeM3Collector
            # Reject native report aliases before launching OR opening an old
            # report. CLI rejection must not cause the tool to parse firmware.
            try:
                validate_paths(image.path, output, output/'ot756.nv', args.config,
                               validation=True)
            except (ValueError, OSError) as error:
                parser.exit(1, 'Unsafe native-M3 artifact path: '+str(error)+'\n')
            native_run_id = uuid4().hex
            def observer_factory(machine):
                return NativeM3Collector(machine, run_id=native_run_id)
            try:
                status = launch(arguments, observer_factory=observer_factory, diagnostic_profile=True)
            except KeyboardInterrupt:
                status,launch_error = 130,'Interrupted native validation launch'
            except Exception as error:
                status,launch_error = 1,'Native validation/execution error: '+type(error).__name__+': '+str(error)
        else:
            status = launch(arguments, diagnostic_profile=True)
        if args.scenario == 'native-m3':
            summary,_,summary_error = native_artifact(summary_path) if (
                summary_path.is_file() and summary_path.stat().st_mtime_ns != previous_summary_time) else (
                {},b'','No new ordinary summary from this run')
        else:
            summary = json.loads(summary_path.read_text(encoding='utf8')) if (
                summary_path.is_file() and summary_path.stat().st_mtime_ns != previous_summary_time) else {}
        passed = status == 0 and requested is not None and summary.get('result') == requested and (
            summary.get('milestones', {}).get(requested) is True)
        report.update(status='PASS' if passed else 'BUDGET_EXHAUSTED' if status == 2
                      else 'STOPPED' if status == 130 else 'FAIL',
                      exit_status=status, requested_stop=requested, config=args.config,
                      observed=summary.get('milestones', {}))
        if args.scenario in ('startup-admission', 'cold-off'):
            report['scope'] = ('Native startup contact admission only; no Home/task-dispatch pass'
                if args.scenario == 'startup-admission' else
                'Native no-admitted-source cold shutdown only; no ordinary power-key shutdown claim')
            if not passed:
                report['reason'] = summary.get('result', 'Requested boundary not observed')
        if args.scenario == 'lcd-startup':
            captured = summary.get('lcd_capture', {}).get('status') == 'CAPTURED'
            report.update(scope='Original-reset LCD startup frame under virtual projection; no Home/task-dispatch pass',
                          status='PASS' if passed and captured else 'BUDGET_EXHAUSTED' if status == 2
                          else 'STOPPED' if status == 130 else 'FAIL',
                          capture=summary.get('lcd_capture'))
        if args.scenario == 'cold-home':
            report.update(status='BUDGET_EXHAUSTED' if status == 2 else 'STOPPED' if status == 130 else 'FAIL',
                          scope='Native startup/Home acceptance; Home is not yet validated', blocked_milestone='M4',
                          reason=summary.get('result', 'Native startup has not reached Home'))
        if args.scenario == 'native-m3':
            from hashlib import sha256
            from ot756.validation.m3_report import classify_native_m3
            detailed_path = output / 'native-m3-events.json'
            native_path = output / 'native-m3-report.json'
            native,native_bytes,native_error = native_artifact(native_path)
            detailed,detailed_bytes,detailed_error = native_artifact(detailed_path)
            native_scope = classify_native_m3(detailed)
            execution = native.get('execution') if type(native.get('execution')) is dict else {}
            same_run = (detailed.get('run_id') == native_run_id
                and native.get('detailed_sha256') == sha256(detailed_bytes).hexdigest()
                and execution.get('original_reset') is True
                and type(execution.get('code_fingerprint_before')) is str
                and len(execution['code_fingerprint_before']) == 64
                and all(c in '0123456789abcdef' for c in execution['code_fingerprint_before'])
                and execution['code_fingerprint_before'] == execution.get('code_fingerprint_after'))
            passed = (type(status) is int and status == 0 and summary.get('result') == 'native_m3_observed'
                      and not native_error and not detailed_error and not summary_error and not launch_error
                      and same_run and native.get('status') == native_scope.get('status') == 'PASS')
            actual_host_stop = (type(status) is int and status == 0
                                and summary.get('result') == 'native_m3_observed')
            report.update(status='PASS' if passed else 'FAIL' if native_error or detailed_error or summary_error or launch_error
                or native_scope.get('status') == 'FAIL' or native.get('status') == 'FAIL'
                else 'BUDGET_EXHAUSTED' if status == 2
                else 'STOPPED' if status == 130 else 'FAIL',
                requested_stop=None, complete_m3=False, native_scope=native_scope,
                run_id=native_run_id, evidence_paths=['native-m3-events.json','native-m3-report.json'],
                scope='Original fresh-NOR reset through native dispatch and owned timer0/source19 wake; focused IRQ contracts/G1 separate',
                run_result=summary.get('result'), run_exit_status=status,
                validation_host_stop=actual_host_stop,
                guest_result=None if actual_host_stop else summary.get('result'),
                guest_exit_status=None if actual_host_stop else status,
                artifact_error=native_error or detailed_error or summary_error,
                launch_error=launch_error,
                reason=None if passed else 'Required native join, run identity or diagnostic pre-instruction stop through ordinary Machine.run not established')
        if args.scenario == 'all-supported':
            report['not_run'] = ['startup-admission', 'lcd-startup', 'cold-off', 'cold-home', 'native-m3', 'menus', 'game', 'persistence', 'lifecycle']
    else:
        report['reason'] = 'Native route not implemented or validated; reset success cannot satisfy it'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'milestone-report.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps(report, indent=2))
    return (0 if report['status'] == 'PASS' else 2 if report['status'] == 'BUDGET_EXHAUSTED'
            else 130 if report['status'] == 'STOPPED' else 1)


if __name__ == '__main__':
    raise SystemExit(main())
