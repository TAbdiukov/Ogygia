"""Verify the external firmware set and run the full headless Ogygia test suite."""

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import file_digest
from importlib import metadata
from pathlib import Path
import json
import os
import signal
import subprocess
import sys
import tempfile
from time import perf_counter


ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class FirmwareInput:
    variable: str
    name: str
    size: int
    sha256: str


# Exact regression fixtures. ALNL1 also accepts the verified scatter directory.
INPUTS = (
    FirmwareInput("W5200_FIRMWARE", "LG W5200 V309", 4896900,
                  "a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed"),
    FirmwareInput("OT715_FIRMWARE", "Alcatel OT-715 KK188451", 6291456,
                  "00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462"),
    FirmwareInput("OT756_FIRMWARE", "Alcatel OT-756 TH42V-3EALRU1", 16777216,
                  "fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880"),
    FirmwareInput("OT208_FIRMWARE", "Alcatel OT-208 original", 4194304,
                  "899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0"),
    FirmwareInput("OT208_UNLOCKED_FIRMWARE", "Alcatel OT-208 ALNL1", 2044838,
                  "6ea75ffe3791f793e8bdb266511de2036b1972e92b1575cfec309d43f03b3d05"),
    FirmwareInput("OT311_FIRMWARE", "Alcatel OT-311 KJ155000", 1703936,
                  "3289063dcb3a5ff87413c07dec833d5e7164d1b3d145befb3c8f9213e0d49579"),
    FirmwareInput("OT311_ARCHIVE", "Alcatel OT-311 KJ155000 archive", 977561,
                  "5254dbd159a0ab0dd061a33e29857abf3900698b892c52edd7990d0d6ba22320"),
)
UNLOCKED = "OT208_UNLOCKED_FIRMWARE"


def firmware_roots(folder):
    candidates = [folder] if folder else [Path.cwd() / "firmware"]
    if folder is None and os.name == "nt":
        candidates.append(Path("C:/firmware"))
    return list(dict.fromkeys(path.expanduser().resolve() for path in candidates))


def unlocked_digest(path):
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from ot208.variant import load_unlocked
        image, _ = load_unlocked(path)
        return image.sha256
    finally:
        sys.path.pop(0)


def discover(roots):
    by_size = {}
    for item in INPUTS:
        by_size.setdefault(item.size, {})[item.sha256] = item
    verified, rejected, visited = {}, [], set()

    def accept_unlocked(path, digest=None):
        try:
            image_sha256 = unlocked_digest(path)
        except (OSError, ValueError, ImportError) as error:
            failure = {"variable": UNLOCKED, "path": str(path), "reason": str(error)}
            if digest:
                failure["sha256"] = digest
            rejected.append(failure)
        else:
            verified[UNLOCKED] = {"path": str(path), "sha256": digest or image_sha256,
                                  "image_sha256": image_sha256}

    def walk_error(error):
        rejected.append({"path": str(error.filename), "reason": str(error)})

    for root in roots:
        if not root.is_dir():
            rejected.append({"path": str(root), "reason": "firmware directory unavailable"})
            continue
        for directory, children, files in os.walk(root, onerror=walk_error):
            here = Path(directory)
            try:
                resolved = here.resolve()
            except (OSError, RuntimeError) as error:
                rejected.append({"path": str(here), "reason": str(error)})
                children.clear()
                continue
            if resolved in visited:
                children.clear()
                continue
            visited.add(resolved)
            children.sort(key=str.casefold)
            if UNLOCKED not in verified and "scat.sca" in files:
                accept_unlocked(here)
            for name in sorted(files, key=str.casefold):
                path = here / name
                try:
                    sizes = by_size.get(path.stat().st_size)
                    if not sizes or not path.is_file() or all(
                            item.variable in verified for item in sizes.values()):
                        continue
                    with path.open("rb") as stream:
                        digest = file_digest(stream, "sha256").hexdigest()
                except OSError as error:
                    walk_error(error)
                    continue
                item = sizes.get(digest)
                if item is None:
                    rejected.append({"path": str(path), "sha256": digest,
                                     "reason": "no supported firmware matches this SHA-256"})
                elif item.variable == UNLOCKED:
                    accept_unlocked(path, digest)
                else:
                    verified[item.variable] = {"path": str(path), "sha256": digest}
            if len(verified) == len(INPUTS):
                return verified, rejected
    return verified, rejected


class Journal:
    """Record pytest controller events as they arrive, including with xdist."""

    def __init__(self, stream):
        self.stream = stream

    def record(self, event, **fields):
        self.stream.write(json.dumps({"event": event, **fields}) + "\n")
        self.stream.flush()

    def pytest_runtest_logstart(self, nodeid, location):
        self.record("started", nodeid=nodeid, location=location)

    def pytest_runtest_logreport(self, report):
        if report.when != "call" and report.passed:
            return
        detail = {}
        if report.longrepr:
            detail["trace"] = report.longreprtext
        if report.failed:
            detail["captured"] = report.sections
        self.record("test", nodeid=report.nodeid, location=report.location,
                    phase=report.when, outcome=report.outcome, seconds=report.duration,
                    expected_failure=getattr(report, "wasxfail", None), **detail)

    def pytest_collectreport(self, report):
        if not report.passed:
            self.record("collection", nodeid=report.nodeid, outcome=report.outcome,
                        trace=report.longreprtext)

    def pytest_collection_finish(self, session):
        self.record("progress_total", count=len(session.items))
        if session.config.option.collectonly:
            self.record("collected", count=len(session.items))

    def pytest_internalerror(self, excrepr):
        self.record("internal_error", trace=str(excrepr))

    def pytest_keyboard_interrupt(self, excinfo):
        # Pytest also routes its own collection-error stop through this hook.
        event = "interrupted" if type(excinfo.value) is KeyboardInterrupt else "stopped"
        self.record(event, trace=str(excinfo.value))

    def pytest_sessionfinish(self, exitstatus):
        self.record("finished", exit_code=int(exitstatus))


def pytest_child(log, args):
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    import pytest

    class ChildJournal(Journal):
        @pytest.hookimpl(optionalhook=True)
        def pytest_xdist_node_collection_finished(self, node, ids):
            # Every worker collects the same suite. This is the suite total,
            # rather than the sum of all worker inventories.
            self.record("progress_total", count=len(ids))

    with Path(log).open("w", encoding="utf-8") as stream:
        return int(pytest.main(args, plugins=[ChildJournal(stream)]))


class Progress:
    """Tail complete journal records and replace one console line per percent."""

    def __init__(self, journal, stream):
        self.journal, self.stream = journal, stream
        self.offset = 0
        self.total = None
        self.completed = set()
        self.finished = False
        self.collected_only = False
        self.previous = None
        self.width = 0
        self.update()

    def update(self):
        if self.journal.is_file():
            with self.journal.open("rb") as events:
                events.seek(self.offset)
                for line in events:
                    if not line.endswith(b"\n"):
                        break  # The child may still be writing this record.
                    self.offset += len(line)
                    event = json.loads(line)
                    if event["event"] == "progress_total":
                        self.total = event["count"]
                    elif event["event"] == "test":
                        self.completed.add(event["nodeid"])
                    elif event["event"] == "collected":
                        self.collected_only = True
                    elif event["event"] == "finished":
                        self.finished = event["exit_code"] in (0, 1)
        count = len(self.completed)
        if self.total is None:
            percent, detail = 0, "collecting tests"
        else:
            percent = min(99, 100 * count // self.total) if self.total else 0
            if self.finished and (count >= self.total or self.collected_only):
                percent = 100
            detail = f"{count}/{self.total} tests"
        key = percent, self.total
        if key != self.previous:
            line = f"Pytest progress: {percent:3d}% ({detail})"
            self.stream.write("\r" + line.ljust(self.width))
            self.stream.flush()
            self.previous, self.width = key, len(line)

    def close(self):
        self.update()
        self.stream.write("\n")
        self.stream.flush()


def run_pytest(command, env, log, *, progress=True):
    windows = os.name == "nt"
    group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if windows
             else {"start_new_session": True})
    with log.open("wb") as stream:
        with subprocess.Popen(command, cwd=ROOT, env=env, stdout=stream,
                              stderr=subprocess.STDOUT, **group) as child:
            display = Progress(log.with_name("events.jsonl"), sys.stdout) if progress else None
            try:
                while True:
                    if display is not None:
                        display.update()
                    try:
                        code = child.wait(timeout=0.2)
                        break
                    except subprocess.TimeoutExpired:
                        continue
                return 130 if code in (-signal.SIGINT, 0xC000013A) else code
            except KeyboardInterrupt:
                if child.poll() is None:
                    try:
                        if windows:
                            child.send_signal(signal.CTRL_BREAK_EVENT)
                        else:
                            os.killpg(child.pid, signal.SIGINT)
                        child.wait(timeout=15)
                    except (OSError, KeyboardInterrupt, subprocess.TimeoutExpired):
                        child.terminate()
                return 130
            finally:
                if display is not None:
                    display.close()


def summarize_events(path):
    tests, started, issues = {}, set(), []
    interrupted = False
    collected = None
    priority = {"passed": 0, "xpassed": 0, "skipped": 1, "xfailed": 1, "failed": 2, "error": 3}
    if path.is_file():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except ValueError:
                    issues.append({"event": "unreadable_journal_line"})
                    continue
                kind = event["event"]
                if kind == "started":
                    started.add(event["nodeid"])
                elif kind == "test":
                    node = event["nodeid"]
                    outcome = event["outcome"]
                    if outcome == "failed":
                        issues.append(event)
                        outcome = "failed" if event["phase"] == "call" else "error"
                    elif event["expected_failure"] is not None:
                        outcome = "xpassed" if outcome == "passed" else "xfailed"
                    if node not in tests or priority[outcome] > priority[tests[node]]:
                        tests[node] = outcome
                elif kind == "internal_error" or kind == "collection" and event["outcome"] == "failed":
                    issues.append(event)
                elif kind == "interrupted":
                    interrupted = True
                elif kind == "collected":
                    collected = event["count"]
    return dict(counts=dict(Counter(tests.values())), issues=issues,
                started_without_result=sorted(started.difference(tests)), interrupted=interrupted,
                collected=collected)


def git_value(*args):
    try:
        result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def package_version(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def automatic_workers():
    # Leave CPU capacity for the controller and host. Each worker collects the
    # entire suite and can hold several emulator instances during state tests.
    cpu_budget = max(1, (os.process_cpu_count() or 1) * 3 // 4)
    try:
        from psutil import virtual_memory
        memory_budget = max(1, virtual_memory().available // (2 * 1024**3))
    except (ImportError, OSError):
        return cpu_budget
    return min(cpu_budget, memory_budget)


def write_report(path, report):
    (path / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    lines = ["# Firmware regression", "", f"Status **{report['status']}**", "",
             f"Revision `{report['revision'] or 'unknown'}`", "", "## Firmware", ""]
    for row in report["firmware"]:
        status = f"`{row['path']}`" if "path" in row else "**Missing**"
        lines.append(f"- `{row['variable']}` {status}")
    if "results" in report:
        results = report["results"]
        lines.extend(["", "## Results", ""])
        lines.append(f"- Elapsed time `{timedelta(seconds=round(report['elapsed_seconds']))}`")
        if results["collected"] is not None:
            lines.append(f"- Collected {results['collected']}")
        lines.extend(f"- {outcome} {count}" for outcome, count in sorted(results["counts"].items()))
        lines.append(f"- Started without a result {len(results['started_without_result'])}")
        lines.extend(["", "## Failures and errors", ""])
        lines.extend(f"- `{issue.get('nodeid', issue['event'])}` {issue.get('phase', '')}"
                     for issue in results["issues"])
        if not results["issues"]:
            lines.append("None recorded.")
        reports = {"report.json": "Exact test IDs and traces", "events.jsonl": "Live event journal",
                   "console.log": "Pytest console log", "junit.xml": "JUnit results"}
        links = [f"[{title}]({name})" for name, title in reports.items() if (path / name).is_file()]
        lines.extend(["", " · ".join(links)])
    (path / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    started = perf_counter()
    argv = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if "--" in argv:
        at = argv.index("--")
        argv, extra = argv[:at], argv[at + 1:]
    parser = argparse.ArgumentParser(description=__doc__, epilog="Pass pytest selectors after -- to rerun individual cases.")
    parser.add_argument("firmware_directory", type=Path, nargs="?",
                        help="Search here recursively. Defaults to ./firmware and C:/firmware")
    parser.add_argument("--output", type=Path, help="New directory for results")
    parser.add_argument("--allow-missing", action="store_true", help="Continue with verified inputs without a prompt")
    parser.add_argument("--verify-only", action="store_true", help="Verify firmware and save the inventory without running tests")
    parser.add_argument("--workers", type=int,
                        help="Set the pytest worker count. Defaults to automatic selection.")
    parser.add_argument("--no-progress", action="store_true",
                        help="Hide the single-line pytest percentage display")
    args = parser.parse_args(argv)
    if sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 15):
        parser.error("Use the repository's CPython 3.15 development environment")
    packages = {name: package_version(name) for name in
                ("pytest", "pytest-xdist", "psutil", "unicorn", "pygame-ce", "pillow", "py7zr")}
    xdist = packages["pytest-xdist"]
    workers = args.workers
    if workers is None:
        workers = automatic_workers() if xdist else 1
    if workers < 1 or workers > 1 and not xdist:
        parser.error("Use one worker or install pytest-xdist for parallel execution")
    if args.output:
        output = args.output.resolve()
        try:
            output.mkdir(parents=True)
        except OSError as error:
            parser.error(str(error))
    else:
        parent = ROOT / "artifacts" / "firmware-regression"
        parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        output = Path(tempfile.mkdtemp(prefix=f"{stamp}-", dir=parent))
    print(f"Results directory {output}", flush=True)

    roots = firmware_roots(args.firmware_directory)
    verified, rejected = discover(roots)
    report = dict(status="verified", revision=git_value("rev-parse", "HEAD"),
                  worktree_status=git_value("status", "--porcelain"),
                  python=sys.version, executable=sys.executable, packages=packages,
                  working_directory=str(ROOT), invocation_directory=str(Path.cwd()),
                  scan_roots=list(map(str, roots)),
                  rejected=rejected, firmware=[dict(variable=item.variable, name=item.name,
                      expected_file_sha256=item.sha256, **verified.get(item.variable, {})) for item in INPUTS])
    missing = [item.variable for item in INPUTS if item.variable not in verified]
    report["missing"] = missing
    for item in report["firmware"]:
        failures = [row for row in rejected if row.get("variable") == item["variable"]]
        status = "REJECTED" if failures else "MISSING"
        print(f"{item['variable']}  {item.get('sha256', status)}  {item.get('path', item['name'])}")
        if "path" not in item:
            for failure in failures:
                print(f"  {failure['path']}: {failure['reason']}", flush=True)
    if missing and not args.allow_missing:
        try:
            answer = input("Continue with the verified firmware only? [y/N] ") if sys.stdin.isatty() else ""
        except EOFError:
            answer = ""
        proceed = answer.strip().lower() in {"y", "yes"}
        if not proceed:
            report["status"] = "missing firmware"
            write_report(output, report)
            return 3
    if args.verify_only:
        if missing:
            report["status"] = "verified firmware subset"
        write_report(output, report)
        return 0

    env = os.environ.copy()
    env.setdefault("PYTHON_JIT", "1")
    for key in (*[item.variable for item in INPUTS], "OT208_UNLOCKED_DIR", "OT208_UNLOCKED_ARCHIVE"):
        env.pop(key, None)
    env.update({key: row["path"] for key, row in verified.items()})
    if UNLOCKED in verified:
        alnl1 = Path(verified[UNLOCKED]["path"])
        env["OT208_UNLOCKED_DIR" if alnl1.is_dir() else "OT208_UNLOCKED_ARCHIVE"] = str(alnl1)
    # Match `python -m pytest` from the checkout, including inside xdist workers.
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ROOT), env.get("PYTHONPATH"))))
    env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", PYTHONIOENCODING="utf-8")
    # Some firmware tests reject storage in the checkout. Isolate the pytest
    # workers from other runs without moving their temporary files into it.
    with tempfile.TemporaryDirectory(prefix="ogygia-regression-") as temporary:
        command = [sys.executable, "-u", str(Path(__file__).resolve()), "--_pytest_child",
                   str(output / "events.jsonl"), "-v", "--tb=short", "-rfEs", "-p", "no:faulthandler",
                   "--basetemp", str(Path(temporary) / "pytest"), "-o", "tmp_path_retention_policy=failed",
                   "--color=no", f"--junitxml={output / 'junit.xml'}"]
        if workers > 1:
            command.extend(["-n", str(workers), "--dist", "loadfile"])
        command.extend(extra or ["tests"])
        report.update(status="running", command=command, workers=workers)
        write_report(output, report)
        if args.workers is None and not xdist:
            print("Install the project's [dev] dependencies to enable parallel firmware tests.", flush=True)
        print(f"Running pytest with {workers} worker(s). Follow {output / 'console.log'}", flush=True)
        pytest_code = run_pytest(command, env, output / "console.log", progress=not args.no_progress)
    results = summarize_events(output / "events.jsonl")
    exit_code = 130 if results["interrupted"] and pytest_code == 2 else pytest_code
    status = {0: "collected" if results["collected"] is not None else "passed",
              1: "failed", 130: "interrupted"}.get(exit_code, "pytest error")
    report.update(status=status,
                  exit_code=exit_code, pytest_exit_code=pytest_code, results=results,
                  elapsed_seconds=perf_counter() - started)
    write_report(output, report)
    elapsed = timedelta(seconds=round(report["elapsed_seconds"]))
    print(f"{status} in {elapsed}  {results['counts']}  {output / 'summary.md'}")
    return exit_code


if __name__ == "__main__":
    if sys.argv[1:2] == ["--_pytest_child"]:
        sys.exit(pytest_child(sys.argv[2], sys.argv[3:]))
    sys.exit(main())
