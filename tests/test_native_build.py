"""A loaded native DLL may be reused only when its build hashes still match."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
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


@pytest.fixture
def compiler_inputs(tmp_path, monkeypatch):
    source = tmp_path / "src" / "hooks.c"
    source.parent.mkdir()
    source.write_bytes(b"compiler test source")
    output = tmp_path / "build" / "native"
    zig = tmp_path / "tool chain" / "zig.exe"
    zig.parent.mkdir()
    zig.write_bytes(b"compiler path fixture; never executed")
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    monkeypatch.setattr(builder, "SOURCE", source)
    monkeypatch.setattr(builder, "OUTPUT", output)
    return source, output, zig


def test_explicit_zig_build_uses_sdk_free_compile_and_crt_free_link(compiler_inputs, monkeypatch):
    source, output, zig = compiler_inputs
    calls = []
    def unexpected():
        raise AssertionError("Explicit Zig selection must not discover MSVC")
    monkeypatch.setattr(builder, "find_msvc", unexpected)
    def run(command, **kwargs):
        assert kwargs["check"] is True
        calls.append(command)
        if command == [str(zig), "version"]:
            assert kwargs["capture_output"] is True and kwargs["text"] is True
            return SimpleNamespace(stdout="0.14.1\n")
        if command[1] == "lld-link":
            (output / "w5200_native.dll").write_bytes(b"mock compiled native DLL")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(builder.subprocess, "run", run)
    assert builder.main(["--zig", str(zig)]) == 0
    compile_command, link_command = calls[1:]
    assert compile_command == [str(zig), "cc", "-target", "x86_64-windows-msvc", "-O2",
        "-fno-stack-protector", "-nostdlib", "-nostdinc", "-c", str(source),
        "-o", str(output / "hooks.obj")]
    assert link_command == [str(zig), "lld-link", "/NOLOGO", "/DLL", "/NOENTRY",
        "/NODEFAULTLIB", "/MACHINE:X64", "/Brepro",
        "/OUT:" + str(output / "w5200_native.dll"), str(output / "hooks.obj")]
    metadata = json.loads((output / "build.json").read_text())
    assert metadata["commands"] == calls[1:]
    assert metadata["compiler"] == metadata["linker"] == str(zig)
    assert metadata["compiler_kind"] == "zig" and metadata["compiler_version"] == "0.14.1"
    assert metadata["linker_kind"] == "lld-link" and metadata["target"] == "x86_64-windows-msvc"
    assert builder.cached_build(source, output) == metadata


def test_default_build_still_discovers_msvc(compiler_inputs, monkeypatch):
    source, output, zig = compiler_inputs
    compiler, linker = zig.with_name("cl.exe"), zig.with_name("link.exe")
    monkeypatch.setattr(builder, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(builder, "find_msvc", lambda: (compiler, linker))
    calls = []
    def run(command, **kwargs):
        assert kwargs == {"check": True}
        calls.append(command)
        if command[0] == str(linker):
            (output / "w5200_native.dll").write_bytes(b"mock MSVC DLL")
    monkeypatch.setattr(builder.subprocess, "run", run)
    assert builder.main([]) == 0
    assert calls[0][0] == str(compiler) and "/Zl" in calls[0]
    assert calls[1][0] == str(linker) and "/NODEFAULTLIB" in calls[1] and "/NOENTRY" in calls[1]
    metadata = json.loads((output / "build.json").read_text())
    assert metadata["compiler_kind"] == "msvc"
    assert builder.cached_build(source, output) == metadata


@pytest.mark.parametrize("kind", ["missing", "directory"])
def test_explicit_zig_path_error_is_not_hidden_by_optional_or_cache(build, tmp_path, monkeypatch, capsys, kind):
    source, dll, metadata = build
    monkeypatch.setattr(builder, "SOURCE", source)
    monkeypatch.setattr(builder, "OUTPUT", dll.parent)
    path = tmp_path / "invalid-zig"
    if kind == "directory":
        path.mkdir()
    with pytest.raises(SystemExit) as error:
        builder.main(["--optional", "--zig", str(path)])
    assert error.value.code == 2
    assert "Zig compiler is not an existing file" in capsys.readouterr().err
    assert builder.cached_build(source, dll.parent) == metadata


def test_verified_zig_cache_does_not_execute_compiler(build, tmp_path, monkeypatch):
    source, dll, metadata = build
    zig = tmp_path / "zig.exe"
    zig.write_bytes(b"not executed")
    monkeypatch.setattr(builder, "SOURCE", source)
    monkeypatch.setattr(builder, "OUTPUT", dll.parent)
    def unexpected(*args, **kwargs):
        raise AssertionError("Verified cache must not execute a compiler")
    monkeypatch.setattr(builder.subprocess, "run", unexpected)
    monkeypatch.setattr(builder, "find_msvc", unexpected)
    assert builder.main(["--zig", str(zig)]) == 0


def test_unexecutable_zig_reports_clear_error_before_build(compiler_inputs, monkeypatch, capsys):
    source, output, zig = compiler_inputs
    def unavailable(*args, **kwargs):
        raise OSError("not a runnable compiler")
    monkeypatch.setattr(builder.subprocess, "run", unavailable)
    with pytest.raises(SystemExit) as error:
        builder.main(["--optional", "--zig", str(zig)])
    assert error.value.code == 2
    assert "Cannot execute Zig compiler" in capsys.readouterr().err
    assert not output.exists()
