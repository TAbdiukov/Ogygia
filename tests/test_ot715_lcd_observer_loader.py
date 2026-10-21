"""An optional host observer never loads stale or incompatible native code."""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from ot715 import lcd_observer as loader


@pytest.fixture(autouse=True)
def clear_loader():
    loader.get_observer.cache_clear()
    yield
    loader.get_observer.cache_clear()


def library_fixture(tmp_path, monkeypatch):
    package = tmp_path/'ot715'
    source = package/'native'/'lcd_observer.c'
    source.parent.mkdir(parents=True)
    source.write_text('fixture source identity')
    monkeypatch.setattr(loader, '__file__', str(package/'lcd_observer.py'))
    library = tmp_path/loader.DLL_NAME
    library.write_bytes(b'fixture library identity')
    metadata = dict(abi=loader.ABI, limited_api='0x030b0000', library=loader.DLL_NAME,
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        library_sha256=hashlib.sha256(library.read_bytes()).hexdigest(), library_bytes=library.stat().st_size)
    manifest = library.with_name(loader.METADATA_NAME)
    manifest.write_text(json.dumps(metadata))
    return library, source, manifest, metadata


@pytest.mark.parametrize('change', ['library', 'source', 'metadata', 'abi'])
def test_provenance_failure_precedes_any_native_library_load(tmp_path, monkeypatch, change):
    library, source, manifest, metadata = library_fixture(tmp_path, monkeypatch)
    if change == 'library':
        library.write_bytes(b'modified bytes')
    elif change == 'source':
        source.write_text('modified source')
    else:
        metadata['abi' if change == 'abi' else 'limited_api'] = 0
        manifest.write_text(json.dumps(metadata))
    monkeypatch.setattr(loader.ctypes, 'PyDLL', lambda *args: pytest.fail('loaded unverified code'))
    with pytest.raises(ValueError, match='identity'):
        loader.Observer(library)


def test_old_native_return_abi_is_rejected_before_replay_is_bound(tmp_path, monkeypatch):
    library, *_ = library_fixture(tmp_path, monkeypatch)
    class Function:
        def __call__(self):
            return loader.ABI-1
    class Old:
        ot715_lcd_observer_abi = Function()
    monkeypatch.setattr(loader.ctypes, 'PyDLL', lambda *args: Old())
    with pytest.raises(ValueError, match='ABI'):
        loader.Observer(library)


def test_explicit_missing_override_has_no_unrelated_library_fallback(tmp_path, monkeypatch):
    path = tmp_path/'missing.dll'
    monkeypatch.setenv('OT715_LCD_OBSERVER_LIBRARY', str(path))
    assert list(loader._candidate_paths()) == [path.resolve()]
    assert loader.get_observer() is None


def test_unsupported_platform_never_attempts_native_loading(monkeypatch):
    monkeypatch.setattr(loader.sys, 'platform', 'unsupported')
    monkeypatch.setattr(loader.ctypes, 'PyDLL', lambda *args: pytest.fail('loaded on unsupported platform'))
    assert loader.get_observer() is None


@pytest.fixture
def builder(monkeypatch):
    scripts = Path(__file__).resolve().parents[1]/'scripts'
    monkeypatch.syspath_prepend(str(scripts))
    spec = importlib.util.spec_from_file_location('lcd_builder_test', scripts/'build_ot715_lcd_observer.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_optional_missing_toolchain_preserves_python_fallback(builder, tmp_path, monkeypatch):
    monkeypatch.setattr(builder, 'find_msvc', lambda: None)
    assert builder.main(['--optional', '--output', str(tmp_path)]) == 0
    assert not (tmp_path/builder.LIBRARY).exists()


def test_optional_mode_refuses_existing_stale_output(builder, tmp_path, monkeypatch):
    monkeypatch.setattr(builder, 'find_msvc', lambda: None)
    (tmp_path/builder.LIBRARY).write_bytes(b'stale generated output')
    with pytest.raises(SystemExit) as error:
        builder.main(['--optional', '--output', str(tmp_path)])
    assert error.value.code == 2


def test_explicit_invalid_compiler_is_an_error_even_in_optional_mode(builder, tmp_path):
    with pytest.raises(SystemExit) as error:
        builder.main(['--optional', '--zig', str(tmp_path/'absent.exe'), '--output', str(tmp_path)])
    assert error.value.code == 2
