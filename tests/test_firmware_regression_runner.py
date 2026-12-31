from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts import run_firmware_regression as runner


@pytest.mark.parametrize("cpus, available_gib, expected", [
    (8, 32, 6),
    (16, 32, 12),
    (32, 7, 3),
    (8, 1, 1),
    (None, 32, 1),
    (8, None, 6),
])
def test_automatic_workers_respects_cpu_and_available_memory(monkeypatch, cpus, available_gib, expected):
    monkeypatch.setattr(runner.os, "process_cpu_count", lambda: cpus)
    psutil = None if available_gib is None else SimpleNamespace(
        virtual_memory=lambda: SimpleNamespace(available=available_gib * 1024**3))
    monkeypatch.setitem(sys.modules, "psutil", psutil)

    assert runner.automatic_workers() == expected


def test_discovery_checks_hashes_across_folders_and_accepts_renamed_files(tmp_path, monkeypatch):
    first = tmp_path / "first"
    nested = tmp_path / "second" / "nested"
    first.mkdir()
    nested.mkdir(parents=True)
    expected = {"FIRMWARE_A": b"image A", "FIRMWARE_B": b"image B"}
    monkeypatch.setattr(runner, "INPUTS", tuple(
        runner.FirmwareInput(key, key, len(data), sha256(data).hexdigest())
        for key, data in expected.items()
    ))
    (first / "bad.bin").write_bytes(b"image C")
    (first / "renamed-A").write_bytes(expected["FIRMWARE_A"])
    (nested / "renamed-B").write_bytes(expected["FIRMWARE_B"])

    matches, rejected = runner.discover([first, nested.parent])
    assert matches == {
        "FIRMWARE_A": {"path": str(first / "renamed-A"), "sha256": sha256(expected["FIRMWARE_A"]).hexdigest()},
        "FIRMWARE_B": {"path": str(nested / "renamed-B"), "sha256": sha256(expected["FIRMWARE_B"]).hexdigest()},
    }
    assert [Path(row["path"]).name for row in rejected] == ["bad.bin"]


@pytest.mark.parametrize("allow_missing", [False, True])
def test_present_archive_reports_missing_decoder_instead_of_missing_file(
        tmp_path, monkeypatch, capsys, allow_missing):
    from ot208 import variant

    firmware = tmp_path / "firmware"
    firmware.mkdir()
    archive = firmware / "renamed-package.7z"
    payload = b"independent archive identity sample"
    archive.write_bytes(payload)
    digest = sha256(payload).hexdigest()
    monkeypatch.setattr(variant, "ARCHIVE_SIZE", len(payload))
    monkeypatch.setattr(variant, "ARCHIVE_SHA256", digest)
    monkeypatch.setattr(runner, "INPUTS", (
        runner.FirmwareInput(runner.UNLOCKED, "Alcatel OT-208 ALNL1", len(payload), digest),
    ))
    monkeypatch.setitem(sys.modules, "py7zr", None)
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: False))
    output = tmp_path / "results"
    args = [str(firmware), "--output", str(output), "--verify-only", "--workers", "1"]
    if allow_missing:
        args.append("--allow-missing")

    assert runner.main(args) == (0 if allow_missing else 3)
    console = capsys.readouterr().out
    assert f"{runner.UNLOCKED}  REJECTED" in console
    assert f"{archive}: OT-208 7z support requires py7zr." in console
    assert "MISSING" not in console
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["missing"] == [runner.UNLOCKED]
    assert "path" not in report["firmware"][0]
    failure, = report["rejected"]
    assert failure["variable"] == runner.UNLOCKED
    assert failure["path"] == str(archive)
    assert failure["sha256"] == digest
    assert "requires py7zr" in failure["reason"]


def invoke(folder, output, *args):
    command = [sys.executable, str(Path(runner.__file__)), str(folder), "--output", str(output),
               "--workers", "1", *args]
    completed = subprocess.run(command, cwd=runner.ROOT, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=50)
    return completed, json.loads((output / "report.json").read_text(encoding="utf-8"))


def test_missing_input_requires_opt_in_and_preserves_the_inventory(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    refused, report = invoke(empty, tmp_path / "refused", "--verify-only")
    assert refused.returncode == 3, refused.stderr
    assert report["status"] == "missing firmware"
    assert set(report["missing"]) == {item.variable for item in runner.INPUTS}

    allowed, report = invoke(empty, tmp_path / "allowed", "--allow-missing", "--verify-only")
    assert allowed.returncode == 0, allowed.stderr
    assert report["status"] == "verified firmware subset"


def test_failure_and_interruption_retain_exact_test_ids_and_traces(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    tests = tmp_path / "test_probe.py"
    tests.write_text(
        "def test_complete(tmp_path):\n    from importlib.util import find_spec\n"
        "    assert find_spec('tests.test_ot208_launch_policy') is not None\n\n"
        "def test_failure(tmp_path):\n"
        "    assert False, f'retained assertion detail at {tmp_path}'\n\n"
        "def test_interrupted():\n    raise KeyboardInterrupt\n",
        encoding="utf-8",
    )

    complete = f"{tests}::test_complete"
    failed, report = invoke(empty, tmp_path / "failure", "--allow-missing", "--",
                            complete, f"{tests}::test_failure")
    assert failed.returncode == 1, failed.stderr
    assert report["workers"] == 1
    assert "-n" not in report["command"]
    assert report["results"]["counts"] == {"passed": 1, "failed": 1}
    assert report["elapsed_seconds"] > 0
    elapsed = str(timedelta(seconds=round(report["elapsed_seconds"])))
    assert f"failed in {elapsed}" in failed.stdout
    summary = (tmp_path / "failure" / "summary.md").read_text(encoding="utf-8")
    assert f"Elapsed time `{elapsed}`" in summary
    issue, = report["results"]["issues"]
    assert issue["nodeid"].endswith("test_probe.py::test_failure")
    assert "retained assertion detail" in issue["trace"]
    assert (tmp_path / "failure" / "junit.xml").is_file()
    base = Path(report["command"][report["command"].index("--basetemp") + 1])
    assert str(base) in issue["trace"]
    assert not base.is_relative_to(runner.ROOT)
    assert not base.exists()

    interrupted, report = invoke(empty, tmp_path / "interrupted", "--allow-missing", "--",
                                 complete, f"{tests}::test_interrupted")
    assert interrupted.returncode == 130, interrupted.stderr
    assert report["status"] == "interrupted"
    assert "interrupted in " in interrupted.stdout
    assert report["results"]["counts"] == {"passed": 1}
    pending, = report["results"]["started_without_result"]
    assert pending.endswith("test_probe.py::test_interrupted")


def test_collection_failure_retains_diagnostics_as_an_error(tmp_path):
    tests = tmp_path / "test_invalid.py"
    tests.write_text("raise ValueError('collection detail')\n", encoding="utf-8")
    failed, report = invoke(tmp_path, tmp_path / "error", "--allow-missing", "--", str(tests))
    assert failed.returncode == 2, failed.stderr
    assert report["status"] == "pytest error"
    issue, = report["results"]["issues"]
    assert issue["event"] == "collection"
    assert "collection detail" in issue["trace"]


def test_collection_inventory_stays_distinct_from_a_test_pass(tmp_path):
    tests = tmp_path / "test_inventory.py"
    tests.write_text("def test_collected_only():\n    raise AssertionError('must not run')\n", encoding="utf-8")
    completed, report = invoke(tmp_path, tmp_path / "collection", "--allow-missing", "--",
                               "--collect-only", str(tests))
    assert completed.returncode == 0, completed.stderr
    assert report["status"] == "collected"
    assert report["results"]["collected"] == 1
    assert report["results"]["counts"] == {}
