"""Verify built distributions and their external-firmware validation artifacts."""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import wave
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SUPPORT_DIRECTORIES = ('docs', 'examples', 'profiles', 'devices')
AT_COMMANDS = ('AT', 'ATI', 'AT+CSQ', 'AT+COPS?', 'AT+THISCOMMANDDOESNOTEXIST')


def sha256(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def default_package_locations(mode: str) -> tuple[Path, Path]:
    """Audit installed files using TOCs from their matching completed build."""
    package = ROOT / 'dist' / f'w5200emu-{mode}'
    manifest = ROOT / 'build' / 'package-staging' / f'latest-{mode}.json'
    if not manifest.exists():
        return package, ROOT / 'build' / f'w5200emu-{mode}'
    try:
        value = json.loads(manifest.read_text(encoding='utf-8-sig'))
        if not isinstance(value, dict) or value.get('mode') != mode:
            raise ValueError('mode does not match')
        paths = {}
        for name in ('package_dir', 'build_dir', 'spec_dir', 'installed_dir'):
            if not isinstance(value.get(name), str) or not Path(value[name]).is_absolute():
                raise ValueError(f'{name} must be an absolute path')
            paths[name] = Path(value[name]).resolve()
        stage = paths['package_dir'].parent.parent
        expected = {
            'package_dir': stage / 'dist' / f'w5200emu-{mode}',
            'build_dir': stage / 'work' / f'w5200emu-{mode}',
            'spec_dir': stage / 'spec',
            'installed_dir': package.resolve(),
        }
        if (stage.parent != manifest.parent.resolve() or not stage.name.startswith(mode + '-') or
                paths != expected or not all(path.is_dir() for path in paths.values())):
            raise ValueError('package, work, spec or installed directory does not match this staged build')
        executable = f'w5200emu-{mode}.exe'
        if sha256(package / executable) != sha256(paths['package_dir'] / executable):
            raise ValueError('installed executable differs from the completed staged build')
        return package, paths['build_dir']
    except (OSError, ValueError, TypeError) as error:
        raise ValueError(f'Invalid completed-build manifest {manifest}: {error}') from error


def is_runtime_diagnostic(path: Path, package: Path) -> bool:
    name = path.name.lower()
    return (path.suffix.lower() == '.nv' or name in {
        'main-latest.png', 'main-latest.raw', 'secondary-latest.png', 'secondary-latest.raw',
        'snapshot.json', 'trace.jsonl', 'at-transcript.jsonl', 'at-summary.json',
        'audio.wav', 'audio-summary.json'} or
        (name.startswith('audio-') and path.suffix.lower() in {'.wav', '.json', '.jsonl'}) or
        'artifacts' in path.relative_to(package).parts)


def verify_at_artifacts(output: Path) -> dict:
    """Check independently captured original-parser responses, never host text."""
    report = {'output': str(output), 'passed': False, 'errors': [], 'responses': {}}
    try:
        summary = json.loads((output / 'summary.json').read_text(encoding='utf-8'))
        records = [json.loads(line) for line in (output / 'at-transcript.jsonl').read_text(
            encoding='utf-8').splitlines() if line.strip()]
        state = summary['at']
        report['state'] = state
        if summary['result'] != 'budget_exhausted':
            report['errors'].append('AT run did not finish its bounded execution budget')
        if (state['completed'] != 5 or state['active'] is not None or state['waiting'] is not None
                or state['queued'] or not state['session_open']):
            report['errors'].append('Five original commands did not complete with restored transport context')
        queued = [row for row in records if row.get('origin') == 'host' and row.get('direction') == 'queued']
        if tuple(row['text'] for row in queued) != AT_COMMANDS:
            report['errors'].append('AT run did not use the five commands from examples/at-basic.txt')
        if any(row.get('origin') == 'emulator' and row.get('direction') in {'timeout', 'error'} for row in records):
            report['errors'].append('AT run contains emulator timeout or error records')
        # A local cell scan without a SIM can produce the original empty-name
        # COPS form. Accept it only when the recorded state is explicitly local,
        # unregistered, card absent and not ready; it is not a provider result.
        cops = {'+COPS: 0'}
        network, sim = summary.get('network', {}), summary.get('sim', {})
        if (network.get('enabled') is True and network.get('registered') is False
                and sim.get('firmware_ready') is False
                and sim.get('card', {}).get('inserted') is False):
            cops.add('+COPS: 0,0,""')
        expected = {
            'AT': ('OK',),
            'ATI': ('LG Electronics Inc.', 'LG-G5200 GSM Mobile Station', 'OK'),
            'AT+CSQ': ('+CSQ: 0,0', 'OK'),
            'AT+COPS?': ('OK',),
            'AT+THISCOMMANDDOESNOTEXIST': ('ERROR',),
        }
        for command in queued:
            chunks = [row for row in records if row.get('origin') == 'firmware'
                      and row.get('direction') == 'tx' and row.get('command_id') == command['command_id']]
            raw = b''.join(bytes.fromhex(row['raw_hex']) for row in chunks)
            if any(bytes.fromhex(row['raw_hex']).decode('ascii', errors='replace') != row['text'] for row in chunks):
                report['errors'].append('TX text and raw bytes differ for ' + command['text'])
            lines = [line.strip() for line in raw.decode('ascii', errors='replace').splitlines()]
            report['responses'][command['text']] = lines
            if command['text'] in expected and not all(line in lines for line in expected[command['text']]):
                report['errors'].append('Missing original TX response for ' + command['text'])
            if command['text'] == 'AT+COPS?' and not cops.intersection(lines):
                report['errors'].append('Missing state-matched original operator response')
            if command['text'] == AT_COMMANDS[-1] and 'OK' in lines:
                report['errors'].append('Unknown AT command incorrectly received OK')
        report['transcript_sha256'] = sha256(output / 'at-transcript.jsonl')
        report['passed'] = not report['errors']
    except (OSError, ValueError, KeyError, TypeError) as error:
        report['errors'].append(str(error))
    return report


def verify_audio_artifacts(summary: dict, output: Path) -> dict:
    report = {'passed': False, 'errors': []}
    try:
        state = summary['audio']
        counts = state['counts']
        report['counts'] = counts
        if counts.get('smaf_waves', 0) < 1 or counts.get('host_keyclick', 0) < 1:
            report['errors'].append('Expected original SMAF wave and explicit host keyclick were not recorded')
        path = output / 'audio.wav'
        with wave.open(str(path), 'rb') as recording:
            report['wav'] = dict(channels=recording.getnchannels(), sample_width=recording.getsampwidth(),
                                 sample_rate=recording.getframerate(), frames=recording.getnframes(),
                                 sha256=sha256(path))
        wav = report['wav']
        if (wav['frames'] <= 0 or wav['frames'] != state['frames_written']
                or wav['channels'] != 1 or wav['sample_width'] != 2
                or wav['sample_rate'] != state['sample_rate']):
            report['errors'].append('Audio WAV does not match the recorded PCM output')
        report['passed'] = not report['errors']
    except (OSError, ValueError, KeyError, TypeError, wave.Error, EOFError) as error:
        report['errors'].append(str(error))
    return report


def verify(mode: str, inputs: list[Path], refresh_docs: bool, features: bool = False, *,
           package_dir: Path | None = None, build_dir: Path | None = None) -> dict:
    if (package_dir is None) != (build_dir is None):
        raise ValueError('Supply package_dir and its matching build_dir together')
    if package_dir is None:
        package, build = default_package_locations(mode)
    else:
        package, build = Path(package_dir).resolve(), Path(build_dir).resolve()
    output = ROOT / 'artifacts' / 'devices' / 'lg-w5200' / f'{mode}-interactive'
    assert package.is_dir(), package
    assert build.is_dir(), build
    assert output.is_dir(), output
    if refresh_docs:
        shutil.copy2(ROOT / 'README.md', package / 'README.md')
        shutil.copy2(ROOT / 'OT715_STATUS.md', package / 'OT715_STATUS.md')
        for directory in SUPPORT_DIRECTORIES:
            shutil.copytree(ROOT / directory, package / directory, dirs_exist_ok=True)
    files = sorted(path for path in package.rglob('*') if path.is_file())
    input_names = {path.name.lower() for path in inputs}
    input_hashes = {sha256(path): path.name for path in inputs}
    input_sizes = {path.stat().st_size for path in inputs}
    names = [str(path.relative_to(package)) for path in files
             if path.name.lower() in input_names or path.suffix.lower() in {'.bif', '.bik'}]
    identical = [str(path.relative_to(package)) for path in files
                 if path.stat().st_size in input_sizes and sha256(path) in input_hashes]
    generated = [str(path.relative_to(package)) for path in files if is_runtime_diagnostic(path, package)]
    toc_hits = []
    for path in build.glob('*.toc'):
        content = path.read_text(encoding='utf-8').lower()
        if any(name in content for name in input_names):
            toc_hits.append(str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path))
    support_files = [ROOT / 'README.md', ROOT / 'OT715_STATUS.md', *sorted(path for directory in SUPPORT_DIRECTORIES
                    for path in (ROOT / directory).rglob('*') if path.is_file())]
    stale_docs = [str(path.relative_to(ROOT)) for path in support_files
                  if not (package / path.relative_to(ROOT)).is_file() or
                  sha256(path) != sha256(package / path.relative_to(ROOT))]
    executable = package / f'w5200emu-{mode}.exe'
    launcher = json.loads((package / 'launcher-compatibility.json').read_text(encoding='utf-8'))
    summary = json.loads((output / 'summary.json').read_text(encoding='utf-8'))
    raw = output / 'main-latest.raw'
    png = output / 'main-latest.png'
    with Image.open(png) as picture:
        frame = {'dimensions': list(picture.size), 'color_count': len(picture.getcolors(maxcolors=65536) or []),
                 'raw_bytes': raw.stat().st_size, 'raw_sha256': sha256(raw), 'png_sha256': sha256(png)}
    required = ['scatterload', 'vectors', 'reset_vector', 'stateful_rtos', 'task64_created',
                'gui_entry', 'gui_loop', 'first_frame', 'nonblank_frame', 'timer_callback',
                'key_event', 'key_received', 'frame_after_key']
    status = summary['milestone_status']
    runtime_ok = (summary['result'] == 'budget_exhausted' and summary['quanta'] == 400
                  and all(status.get(name) == 'PASS' for name in required)
                  and summary['callbacks']['completed_key_callbacks'] >= 2
                  and summary['callbacks']['active'] is None
                  and frame['dimensions'] == [128, 128] and frame['raw_bytes'] == 4096
                  and frame['color_count'] > 1)
    feature_report = None
    if features:
        at = verify_at_artifacts(ROOT / 'artifacts' / 'devices' / 'lg-w5200' / f'{mode}-at')
        audio = verify_audio_artifacts(summary, output)
        feature_report = {'at': at, 'audio': audio, 'passed': at['passed'] and audio['passed']}
    exe_hash = sha256(executable)
    report = {'mode': mode, 'package_directory': str(package), 'build_directory': str(build),
              'dist_files_checked': len(files),
              'firmware_or_reference_filenames': names, 'files_identical_to_supplied_inputs': identical,
              'firmware_derived_artifacts_in_distribution': generated,
              'build_input_references': toc_hits, 'stale_packaged_documentation': stale_docs,
              'support_directories_checked': list(SUPPORT_DIRECTORIES), 'features': feature_report,
              'executable_sha256': exe_hash, 'launcher_compatibility': launcher,
              'launcher_hash_matches': exe_hash == launcher['sha256_after'],
              'frame': frame, 'runtime': {'result': summary['result'], 'quanta': summary['quanta'],
              'virtual_ticks': summary['virtual_ticks'], 'milestone_status': status,
              'completed_key_callbacks': summary['callbacks']['completed_key_callbacks'],
              'active_callback': summary['callbacks']['active'], 'passed': runtime_ok},
              'package_checks_passed': not (names or identical or generated or toc_hits or stale_docs)
              and exe_hash == launcher['sha256_after']}
    (output / 'package-verification.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'mode': mode, 'package_checks_passed': report['package_checks_passed'],
                      'runtime_passed': runtime_ok, 'features_passed': feature_report['passed'] if features else None,
                      'result': summary['result'], 'executable_sha256': exe_hash, 'frame': frame}, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('modes', nargs='+', choices=['debug', 'release'])
    parser.add_argument('--input', type=Path, action='append', required=True)
    parser.add_argument('--refresh-docs', action='store_true', help='Refresh README, docs, examples and profiles')
    parser.add_argument('--require-runtime-pass', action='store_true')
    parser.add_argument('--features', action='store_true',
                        help='Require separate artifacts/devices/lg-w5200/MODE-at original AT replies and interactive audio WAV evidence')
    parser.add_argument('--package-dir', type=Path,
                        help='Audit this complete clean package instead of canonical dist (one mode only)')
    parser.add_argument('--build-dir', type=Path,
                        help='Matching PyInstaller work directory containing the package TOC files')
    args = parser.parse_args()
    if (args.package_dir is None) != (args.build_dir is None):
        parser.error('--package-dir and --build-dir must be supplied together')
    if args.package_dir is not None and len(args.modes) != 1:
        parser.error('Explicit package/build directories require exactly one mode')
    reports = [verify(mode, args.input, args.refresh_docs, args.features,
                      package_dir=args.package_dir, build_dir=args.build_dir) for mode in args.modes]
    raise SystemExit(0 if all(report['package_checks_passed'] and
                            (report['runtime']['passed'] or not args.require_runtime_pass) and
                            (not args.features or report['features']['passed'])
                            for report in reports) else 1)
