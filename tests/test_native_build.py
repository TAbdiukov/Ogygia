"""A loaded native DLL may be reused only when its build hashes still match."""
import hashlib
import importlib.util
import json
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("build_native_hooks", Path(__file__).resolve().parents[1] / "scripts" / "build_native_hooks.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


@pytest.fixture
def build(tmp_path):
    source = tmp_path / "hooks.c"
    source.write_bytes(b"source fixture")
    dll = tmp_path / "w5200_native.dll"
    dll.write_bytes(b"dll fixture")
    metadata = {"abi": builder.ABI_VERSION,
                "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "dll_sha256": hashlib.sha256(dll.read_bytes()).hexdigest(),
                "dll_bytes": dll.stat().st_size}
    (tmp_path / "build.json").write_text(json.dumps(metadata))
    return source, dll, metadata


def test_verified_native_build_is_reusable(build):
    source, dll, metadata = build
    assert builder.cached_build(source, dll.parent) == metadata


@pytest.mark.parametrize("change", ["source", "dll", "abi", "size", "missing_source_hash",
                                    "missing_dll_hash", "missing_dll", "malformed_metadata", "list_metadata"])
def test_changed_or_incomplete_build_is_not_reused(build, change):
    source, dll, metadata = build
    meta = dll.parent / "build.json"
    if change == "source":
        source.write_bytes(b"changed source")
    elif change == "dll":
        dll.write_bytes(b"bad fixture")
    elif change == "abi":
        metadata["abi"] += 1
    elif change == "size":
        metadata["dll_bytes"] += 1
    elif change == "missing_source_hash":
        metadata.pop("source_sha256")
    elif change == "missing_dll_hash":
        metadata.pop("dll_sha256")
    elif change == "missing_dll":
        dll.unlink()
    if change == "malformed_metadata":
        meta.write_text("incomplete JSON {")
    elif change == "list_metadata":
        meta.write_text("[]")
    else:
        meta.write_text(json.dumps(metadata))
    assert builder.cached_build(source, dll.parent) is None


def test_optional_build_refuses_stale_dll_without_compiler(build, monkeypatch):
    source, dll, metadata = build
    source.write_bytes(b"updated source")
    monkeypatch.setattr(builder, "SOURCE", source)
    monkeypatch.setattr(builder, "OUTPUT", dll.parent)
    monkeypatch.setattr(builder, "find_msvc", lambda: None)
    with pytest.raises(SystemExit) as error:
        builder.main(["--optional"])
    assert error.value.code != 0


def test_verified_cache_needs_no_compiler(build, monkeypatch):
    source, dll, metadata = build
    monkeypatch.setattr(builder, "SOURCE", source)
    monkeypatch.setattr(builder, "OUTPUT", dll.parent)
    def unexpected():
        raise AssertionError("verified cache searched for compiler")
    monkeypatch.setattr(builder, "find_msvc", unexpected)
    assert builder.main([]) == 0
