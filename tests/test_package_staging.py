"""A staged audit remains strict while an installed directory keeps user data."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image
import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'verify_packages.py'
spec = importlib.util.spec_from_file_location('staged_package_verifier', SCRIPT)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


@pytest.fixture
def staged_package(tmp_path, monkeypatch):
    monkeypatch.setattr(verifier, 'ROOT', tmp_path)
    stage = tmp_path / 'build' / 'package-staging' / 'release-fixture'
    package = stage / 'dist' / 'ogygia-release'
    work = stage / 'work' / 'ogygia-release'
    package.mkdir(parents=True)
    work.mkdir(parents=True)
    (stage / 'spec').mkdir()
    (work / 'Analysis-00.toc').write_text('synthetic package build inputs', encoding='utf8')
    for name in verifier.SUPPORT_DIRECTORIES:
        (tmp_path / name).mkdir()
        (package / name).mkdir()
    for name in ('README.md', 'docs/devices/alcatel-ot715/OT715_STATUS.md',
                 'docs/devices/alcatel-ot756/OT756_STATUS.md'):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (package / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text('Synthetic support document', encoding='utf8')
        shutil.copy2(tmp_path / name, package / name)
    executable = package / 'ogygia-release.exe'
    executable.write_bytes(b'Synthetic package identity; never executed')
    (package / 'launcher-compatibility.json').write_text(json.dumps({
        'sha256_after': verifier.sha256(executable),
    }), encoding='utf8')
    output = tmp_path / 'artifacts' / 'devices' / 'lg-w5200' / 'release-interactive'
    output.mkdir(parents=True)
    milestones = ('scatterload', 'vectors', 'reset_vector', 'stateful_rtos', 'task64_created',
                  'gui_entry', 'gui_loop', 'first_frame', 'nonblank_frame', 'timer_callback',
                  'key_event', 'key_received', 'frame_after_key')
    (output / 'summary.json').write_text(json.dumps({
        'result': 'budget_exhausted', 'quanta': 400, 'virtual_ticks': 400,
        'milestone_status': {name: 'PASS' for name in milestones},
        'callbacks': {'completed_key_callbacks': 2, 'active': None},
    }), encoding='utf8')
    frame = Image.new('L', (128, 128), 255)
    frame.putpixel((0, 0), 0)
    frame.save(output / 'main-latest.png')
    (output / 'main-latest.raw').write_bytes(bytes(4096))
    reference = tmp_path / 'external-input.dat'
    reference.write_bytes(b'External-input fixture, not firmware')
    return package, work, reference


def audit(staged_package):
    package, work, reference = staged_package
    return verifier.verify('release', [reference], False, package_dir=package, build_dir=work)


def test_clean_stage_audits_independently_of_user_files_in_installed_directory(staged_package):
    package, work, reference = staged_package
    installed = verifier.ROOT / 'dist' / 'ogygia-release'
    shutil.copytree(package, installed)
    shutil.copy2(reference, installed / reference.name)
    (installed / 'w5200.nv').write_bytes(b'User persistent state')
    (installed / 'trace.jsonl').write_text('User runtime capture', encoding='utf8')
    before = {path.name: path.read_bytes() for path in installed.iterdir() if path.is_file()}
    report = audit(staged_package)
    assert report['package_checks_passed']
    assert report['package_directory'] == str(package.resolve())
    assert report['build_directory'] == str(work.resolve())
    assert {path.name: path.read_bytes() for path in installed.iterdir() if path.is_file()} == before
    # Auditing the installed directory itself must still report these files;
    # choosing a clean stage is not an exception to the package-content rules.
    installed_report = verifier.verify('release', [reference], False,
                                       package_dir=installed, build_dir=work)
    assert not installed_report['package_checks_passed']
    assert reference.name in installed_report['firmware_or_reference_filenames']
    assert {'w5200.nv', 'trace.jsonl'} <= set(installed_report['firmware_derived_artifacts_in_distribution'])


@pytest.mark.parametrize('offense', ['input-name', 'renamed-input', 'nvram', 'capture', 'build-input'])
def test_staging_does_not_hide_forbidden_files_or_build_references(staged_package, offense):
    package, work, reference = staged_package
    if offense == 'input-name':
        shutil.copy2(reference, package / reference.name)
    elif offense == 'renamed-input':
        shutil.copy2(reference, package / 'innocent.bin')
    elif offense == 'nvram':
        (package / 'w5200.nv').write_bytes(b'Persistent state')
    elif offense == 'capture':
        (package / 'trace.jsonl').write_text('Runtime data', encoding='utf8')
    else:
        (work / 'Analysis-00.toc').write_text(reference.name, encoding='utf8')
    assert not audit(staged_package)['package_checks_passed']


@pytest.mark.parametrize('only', ['package_dir', 'build_dir'])
def test_explicit_package_requires_matching_build_directory(tmp_path, only):
    with pytest.raises(ValueError, match='together'):
        verifier.verify('release', [], False, **{only: tmp_path})


def test_explicit_package_cli_rejects_ambiguous_multiple_modes(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), 'debug', 'release',
                             '--input', str(tmp_path / 'external.dat'),
                             '--package-dir', str(tmp_path), '--build-dir', str(tmp_path)],
                            capture_output=True, text=True)
    assert result.returncode == 2
    assert 'exactly one mode' in result.stderr


@pytest.fixture
def completed_manifest(staged_package):
    package, work, reference = staged_package
    installed = verifier.ROOT / 'dist' / 'ogygia-release'
    shutil.copytree(package, installed)
    stage = package.parent.parent
    manifest = stage.parent / 'latest-ogygia-release.json'
    value = dict(mode='release', package_dir=str(package), build_dir=str(work),
                 spec_dir=str(stage / 'spec'), installed_dir=str(installed))
    manifest.write_text(json.dumps(value), encoding='utf-8-sig')
    return manifest, value, installed


def test_ogygia_package_locations_ignore_the_old_build_manifest(staged_package):
    package, _, _ = staged_package
    old_manifest = package.parent.parent.parent / 'latest-release.json'
    old_manifest.write_bytes(b'Prior launcher manifest')
    assert verifier.default_package_locations('release') == (
        verifier.ROOT / 'dist' / 'ogygia-release', verifier.ROOT / 'build' / 'ogygia-release')
    assert old_manifest.read_bytes() == b'Prior launcher manifest'


def test_default_audit_uses_matching_staged_tocs_but_still_checks_installed_files(
        staged_package, completed_manifest):
    package, work, reference = staged_package
    manifest, value, installed = completed_manifest
    legacy = verifier.ROOT / 'build' / 'ogygia-release'
    legacy.mkdir()
    (legacy / 'Analysis-00.toc').write_text(reference.name, encoding='utf8')
    report = verifier.verify('release', [reference], False)
    assert report['package_checks_passed']
    assert report['package_directory'] == str(installed)
    assert report['build_directory'] == str(work.resolve())
    shutil.copy2(reference, installed / reference.name)
    assert not verifier.verify('release', [reference], False)['package_checks_passed']


@pytest.mark.parametrize('mutation', ['json', 'mode', 'relative-path', 'other-work',
                                     'other-installed', 'missing-stage', 'changed-executable'])
def test_bad_completed_build_manifest_never_silently_uses_legacy_tocs(
        staged_package, completed_manifest, mutation):
    package, work, reference = staged_package
    manifest, value, installed = completed_manifest
    legacy = verifier.ROOT / 'build' / 'ogygia-release'
    legacy.mkdir()
    if mutation == 'json':
        manifest.write_text('{ incomplete JSON', encoding='utf8')
    elif mutation == 'changed-executable':
        (installed / 'ogygia-release.exe').write_bytes(b'Different installed executable')
    else:
        if mutation == 'mode':
            value['mode'] = 'debug'
        elif mutation == 'relative-path':
            value['build_dir'] = 'work/ogygia-release'
        elif mutation == 'other-work':
            value['build_dir'] = str(legacy)
        elif mutation == 'other-installed':
            value['installed_dir'] = str(package)
        elif mutation == 'missing-stage':
            value['package_dir'] = str(package.parent.parent.parent / 'release-missing' /
                                       'dist' / 'ogygia-release')
        manifest.write_text(json.dumps(value), encoding='utf8')
    with pytest.raises(ValueError, match='Invalid completed-build manifest'):
        verifier.verify('release', [reference], False)


@pytest.mark.parametrize('channels', ['absent', 'empty', 'declared'])
def test_frozen_device_modules_include_dynamic_at_adapters(tmp_path, channels):
    powershell = shutil.which('powershell') or shutil.which('pwsh')
    if powershell is None:
        pytest.skip('PowerShell is required to exercise the Windows builder discovery helper')
    definitions = tmp_path / 'devices'
    definitions.mkdir()
    contract = {'entrypoints': {'machine': 'third_party.driver:Machine',
                               'cli': 'third_party.driver:main'}}
    if channels != 'absent':
        contract['at_channels'] = [] if channels == 'empty' else [
            {'adapter': 'external_at.transport:Port'},
            {'adapter': 'external_at.transport:SecondPort'},
            {'adapter': 'third_party.driver:NativePort'},
        ]
    for name in ('first', 'nested/second'):
        directory = definitions / name
        directory.mkdir(parents=True)
        (directory / 'definition.json').write_text(json.dumps(contract), encoding='utf8')
    # Load only the discovery helper's AST; never execute the build, import
    # synthetic drivers or launch PyInstaller.
    command = r'''
$tokens=$null; $errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($env:TEST_BUILD_SCRIPT,[ref]$tokens,[ref]$errors)
if ($errors.Count) { throw ($errors | Out-String) }
$helper=$ast.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Get-BundledDeviceModules'},$true)
if ($null -eq $helper) { throw 'Missing bundled-device discovery helper' }
. ([scriptblock]::Create($helper.Extent.Text))
@(Get-BundledDeviceModules -Directory $env:TEST_DEFINITIONS) | ConvertTo-Json -Compress
'''
    result = subprocess.run([powershell, '-NoProfile', '-NonInteractive', '-Command', command],
                            capture_output=True, text=True, env={**os.environ,
                                'TEST_BUILD_SCRIPT': str(SCRIPT.with_name('build.ps1')),
                                'TEST_DEFINITIONS': str(definitions)})
    assert result.returncode == 0, result.stdout + result.stderr
    modules = json.loads(result.stdout)
    # Windows PowerShell unwraps a one-element pipeline passed to ConvertTo-Json.
    modules = [modules] if isinstance(modules, str) else modules
    expected = ['external_at.transport', 'third_party.driver'] if channels == 'declared' else ['third_party.driver']
    assert modules == expected


@pytest.mark.parametrize('new_native', [False, True])
@pytest.mark.parametrize('old_native', [False, True])
def test_only_obsolete_generated_native_dll_is_moved_to_backup(tmp_path, new_native, old_native):
    powershell = shutil.which('powershell') or shutil.which('pwsh')
    if powershell is None:
        pytest.skip('PowerShell is required to exercise the Windows installer helper')
    package, installed, backup = (tmp_path / name for name in ('stage', 'installed', 'backup'))
    relative = Path('_internal/w5200/native/w5200_native.dll')
    for directory in (package, installed):
        (directory / relative).parent.mkdir(parents=True)
    if new_native:
        (package / relative).write_bytes(b'New generated DLL fixture')
    if old_native:
        (installed / relative).write_bytes(b'Old generated DLL fixture')
    user_files = {'w5200.bif': b'User firmware fixture', 'w5200.nv': b'User settings',
                  'phone.nv': b'Legacy LG settings',
                  'trace.jsonl': b'User capture'}
    for name, contents in user_files.items():
        (installed / name).write_bytes(contents)
    # Load only the helper's AST, never execute build.ps1 or launch PyInstaller.
    command = r'''
$tokens=$null; $errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($env:TEST_BUILD_SCRIPT,[ref]$tokens,[ref]$errors)
if ($errors.Count) { throw ($errors | Out-String) }
$helper=$ast.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Move-ObsoleteNativeHook'},$true)
if ($null -eq $helper) { throw 'Missing generated-DLL backup helper' }
. ([scriptblock]::Create($helper.Extent.Text))
Move-ObsoleteNativeHook -Package $env:TEST_PACKAGE -Installed $env:TEST_INSTALLED -Backup $env:TEST_BACKUP
'''
    result = subprocess.run([powershell, '-NoProfile', '-NonInteractive', '-Command', command],
                            capture_output=True, text=True, env={**os.environ,
                                'TEST_BUILD_SCRIPT': str(SCRIPT.with_name('build.ps1')),
                                'TEST_PACKAGE': str(package), 'TEST_INSTALLED': str(installed),
                                'TEST_BACKUP': str(backup)})
    assert result.returncode == 0, result.stdout + result.stderr
    moved = old_native and not new_native
    assert (backup / 'w5200_native.dll').exists() is moved
    assert (installed / relative).exists() is (old_native and not moved)
    if moved:
        assert (backup / 'w5200_native.dll').read_bytes() == b'Old generated DLL fixture'
    assert {name: (installed / name).read_bytes() for name in user_files} == user_files
