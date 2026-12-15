"""Settle the OT-756 storage queue, measure host persistence, and compare warm receives.

Supply the original firmware in OT756_FIRMWARE and the retained IrDA re-enable
save state (with its sibling profile JSON) via --checkpoint or OT756_CHECKPOINT.
--plan runs no guest instructions. --smoke exercises the wiring with short
segments. --run is the unattended campaign, with one independent backing per case.
"""

from argparse import ArgumentParser, Namespace, SUPPRESS
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
from struct import unpack_from
import subprocess
import sys
import tempfile
from time import perf_counter, sleep
from types import SimpleNamespace
from zipfile import ZipFile

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[2]
ENTRY = "scripts/ot756_campaign/settle_and_compare.py"
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts")]

import unicorn
from audit_ot756_provider_receive import Audit, PROVIDER, committed_files, digest
from ot756_campaign.epoch_policy import EPOCH_POLICIES
from ot756 import flash
from ot756.firmware import validate_image
from ot756.sound_inspection import DIRECTORY_BLOCK, _Volume, _factory_sounds
from phoneemu.savestates import import_context, save_state

# Native storage status query and RTOS sleep used by provider End-of-Body.
FLUSH_QUERY, SLEEP = 0x03B35174, 0x03B7C0E8
NATIVE_STORAGE_WAIT = 0x03B30D42  # Provider's synchronous wait before the close validator.
# Queue object pointer, outstanding-job halfword offset, and reclaim state byte.
QUEUE_POINTER, QUEUE_COUNT_OFFSET, RECLAIM_STATE = 0x03161594, 0x1C, 0x031615B8
WORKER_TCB = 0x1DFC  # Native storage worker's task control block.
WORKER_HOOKS = {
    0x03B6EFBC: "worker-entry",       # Storage task entry.
    0x03B6EFCE: "event40-wait",       # Initial wait on storage event mask 0x40.
    0x03B6EFD2: "queue-loop-entry",   # First entry or branch back after servicing a job.
    0x03B6EFDC: "queue-receive",      # Receive/peek the next storage job.
    0x03B6EFE0: "queue-return",       # Receive has returned to the worker.
    0x03B6F146: "free-space-return",  # Worker resumes after its free-space summation.
    0x03B71CD8: "publish",            # Copy and publish a new native storage job.
    0x03B71F14: "acknowledge",        # Acknowledge a completed write.
}
FILE_TIME = slice(4, 8)  # 0x03B2D9CE–0x03B2DA40 packs the clock into file-row +4.
DESTINATION = "/UD/SOUND/MELO/CTL.MID"
FACTORY_SHA = "b0be6943c5f517784959eb2eb0fe8ffa42e97e4e070451c9c20a44fc2acf0a9c"
MIB = 1024 * 1024
SMOKE_SECONDS, SEGMENT_SECONDS, PROFILE_SECONDS = 180, 900, 600
PROOF_OPERATIONS, REQUIRED_IDLE_QUERIES = 128, 5
CHECKPOINT_SECONDS, HEARTBEAT_SECONDS = 45, 60
DEFAULT_CHECKPOINT = REPO / "artifacts/devices/alcatel-ot756/native-infrared-reenable-236-continuation/progress-0009.ppst"
DEFAULT_OUT = Path(tempfile.gettempdir()) / "ot756-settle-and-compare"
INTERRUPTED = False


@dataclass(frozen=True)
class Case:
    name: str
    step: str
    fast: bool = False
    lazy: bool = False
    dependencies: tuple[str, ...] = ()
    prediction: str = ""
    confidence: str = ""
    reason: str = ""
    minutes: str = ""
    segments: int = 1
    native_wait: bool = False


def campaign(flags):
    """Declare both reference and experimental cases, in launch order."""
    f, l = flags.fast_nor, flags.lazy_persist
    return (
        Case("profile-host", "profile", prediction="Measured original durable operations",
             confidence="medium", reason="Cold MIDI reaches the flash writer after background work", minutes="10"),
        Case("proof-eager", "proof", f, prediction="Complete controlled write prefix", confidence="high",
             reason="Same cold MIDI prefix as proof-lazy", minutes="4–12"),
        Case("proof-lazy", "proof", f, True, prediction="Complete controlled write prefix", confidence="high",
             reason="Only host backing writes are deferred", minutes="4–12"),
        Case("compare-persistence", "persistence", f, True, ("proof-eager", "proof-lazy"),
             "Exact native journal and full bank match", "high", "Same operation fence and guest schedule", "<1"),
        Case("warm-stock", "settle", lazy=l, prediction="Reach five idle queries", confidence="medium",
             reason="Native scheduler can consume the queue, with original NOR latency", minutes="20–240", segments=16,
             native_wait=flags.kick_native_wait),
        Case("warm-fast", "settle", True, l, prediction="Reach five idle queries", confidence="medium",
             reason="The copied writer can finish operations at its first poll", minutes="10–90", segments=6,
             native_wait=flags.kick_native_wait),
        Case("compare-warm", "warm", True, l, ("warm-stock", "warm-fast"),
             "Same named payloads with possible layout changes", "medium", "GC and timer cadence can differ", "<2"),
        Case("receive-stock", "receive", dependencies=("warm-stock",), prediction="Exact factory MIDI",
             confidence="medium", reason="Warm input removes the inherited queue but new writes can reclaim",
             minutes="15–180", segments=12),
        Case("receive-stock-lazy", "receive", lazy=True, dependencies=("warm-stock",), prediction="Exact factory MIDI",
             confidence="medium", reason="Same stock guest schedule as receive-stock", minutes="10–150", segments=10),
        Case("receive-fast", "receive", True, dependencies=("warm-fast",), prediction="Exact factory MIDI",
             confidence="high", reason="The same MIDI already passed from the cold snapshot with fast NOR",
             minutes="8–75", segments=5),
        Case("receive-fast-lazy", "receive", True, True, ("warm-fast",), "Exact factory MIDI", "high",
             "Only host persistence differs from receive-fast", "5–60", 4),
    )


def handle_interrupt(_signal, _frame):
    global INTERRUPTED
    INTERRUPTED = True


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def atomic_text(path, contents):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf8", newline="\n", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        flash.replace_storage_file(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def write_json(path, data):
    atomic_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def file_hash(path):
    return digest(path.read_bytes())


def flag_label(case):
    label = f"timing={'modified' if case.fast else 'stock'} persist={'lazy' if case.lazy else 'per-operation'}"
    return label + (" kick=native-wait" if case.native_wait else "")


def log(case, message):
    for line in str(message).splitlines():
        print(f"[{case.name} {flag_label(case)}] {line}", flush=True)


def queue_state(machine):
    count_at = machine.u32(QUEUE_POINTER) + QUEUE_COUNT_OFFSET
    return int.from_bytes(machine.read(count_at, 2), "little"), machine.read(RECLAIM_STATE, 1)[0]


class SliceFinished(Exception):
    """A scheduled measurement reached its exact observation boundary."""


class PauseCase(Exception):
    """The case can continue from its next checkpoint."""


class TimedStream:
    """Time the original buffered flush while forwarding file operations."""

    def __init__(self, file, measure):
        self.file, self.measure = file, measure

    def __enter__(self):
        self.file.__enter__()
        return self

    def __exit__(self, *args):
        return self.file.__exit__(*args)

    def flush(self):
        return self.measure("flush", self.file.flush)

    def __getattr__(self, name):
        return getattr(self.file, name)


class PersistenceProfile:
    """Instrument only original host persistence calls in the isolated worker."""

    def __init__(self, nor):
        self.nor = nor
        self.seconds = Counter()
        self.writes = 0

    def measure(self, name, function, *args, **kwargs):
        before = perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            self.seconds[name] += perf_counter() - before

    def persist(self, sectors):
        nor = self.nor
        document = nor._document
        host_os, host_tempfiles, replace = flash.os, flash.tempfile, flash.replace_storage_file
        self.writes += 1
        # Scope proxies to this one host call. No guest instruction or state save
        # executes with the proxies or instance methods installed.
        nor._document = lambda *a, **kw: self.measure("delta", document, *a, **kw)
        flash.os = SimpleNamespace(fsync=lambda fd: self.measure("fsync", host_os.fsync, fd), replace=host_os.replace)
        flash.tempfile = SimpleNamespace(NamedTemporaryFile=lambda *a, **kw:
                                        TimedStream(host_tempfiles.NamedTemporaryFile(*a, **kw), self.measure))
        flash.replace_storage_file = lambda *a: self.measure("replace", replace, *a)
        try:
            self.measure("persist", flash.NorFlash._persist, nor, sectors)
        finally:
            del nor._document
            flash.os, flash.tempfile, flash.replace_storage_file = host_os, host_tempfiles, replace

    @contextmanager
    def quantum(self):
        self.nor._persist = self.persist
        try:
            yield
        finally:
            del self.nor._persist


class CampaignAudit(Audit):
    """Reuse the existing native calls while owning campaign checkpoints and evidence."""

    def __init__(self, args, case, source, allow_fallback):
        self.case, self.mode = case, args.mode
        self.output = args.out / case.name
        self.output.mkdir(exist_ok=True)
        self.resume_command = resume_command(args)
        self.stop_marker = args.out / "STOP"
        self.source = source
        self.fallback = allow_fallback
        journal = self.output / "checkpoint.json"
        resume = journal.is_file()
        existing = read_json(journal) if resume else {}
        identity = {"case": case.name, "lazy": case.lazy}
        if case.native_wait:
            identity["native_wait"] = True
        if existing.get("campaign", {}) != (identity if resume else {}):
            raise ValueError("Checkpoint belongs to a different campaign case")
        last_name = existing.get("snapshot_name", "last-1.ppst")
        if last_name not in ("last-0.ppst", "last-1.ppst"):
            raise ValueError("Unexpected checkpoint filename")
        base_args = Namespace(snapshot=source, out=self.output, resume=resume, case="provider",
                              directory="Melody", fast_nor=case.fast, omit_type=False,
                              epoch_policy="checkpoint" if case.fast else args.epoch_policy,
                              seconds=SMOKE_SECONDS if args.mode == "smoke" else args.segment_seconds)
        # Restoring replaces guest NOR from the archive even when an interrupted
        # segment previously used this disposable backing slot.
        backing_name = f"backing-{existing.get('segments', 0) % 2}.nv"
        super().__init__(base_args, checkpoint_name=last_name, existing_out=True, backing_name=backing_name)
        self.state["campaign"] = identity
        self.pcs = Counter(self.state.get("pcs", {}))
        self.worker_events = Counter(self.state.get("worker_events", {}))
        self.backing = self.m.flash.path
        self.profile_cost = PersistenceProfile(self.m.flash)
        self.profile_cost.seconds.update(self.state.get("persist_seconds", {}))
        self.profile_cost.writes = self.state.get("persist_writes", 0)
        if case.lazy:
            # Advance still publishes identical sectors/status/observers. A
            # pathless NorFlash has the existing host-only no-write behavior.
            self.m.flash.path = None
        for address in WORKER_HOOKS:
            self.m.uc.hook_add(unicorn.UC_HOOK_CODE, self.observe_worker, begin=address, end=address)
        self.checkpoint_now()

    def observe_worker(self, _uc, address, _width, _data):
        self.worker_events[WORKER_HOOKS[address]] += 1

    def run_quantum(self):
        before = perf_counter()
        operations = self.nor_operations
        machine_time = self.state["scheduler_seconds"]
        if self.case.step == "profile":
            with self.profile_cost.quantum():
                result = super().run_quantum()
        else:
            result = super().run_quantum()
        if operations == 0 < self.nor_operations:
            self.state["nor_window_start"] = [self.wall_before + before - self.started, machine_time]
        self.pcs[f"0x{self.m.cpu.reg(15):08X}"] += 1
        return result

    def progress(self, outcome, **detail):
        queue, reclaim = queue_state(self.m)
        return dict(case=self.case.name, timing_modified=self.case.fast, lazy_persist=self.case.lazy,
                    status=outcome, prediction=self.case.prediction, source=self.source.name,
                    native_wait=self.case.native_wait, native_wait_entered=self.state.get("native_wait_entered", False),
                    source_sha256=self.state["inputs"]["snapshot"], fixture_sha256=FACTORY_SHA
                    if self.case.step in {"profile", "proof", "receive"} else None,
                    fixture_bytes=192 if self.case.step in {"profile", "proof", "receive"} else None,
                    filename="CTL.MID" if self.case.step in {"profile", "proof", "receive"} else None,
                    directory="Melody" if self.case.step in {"profile", "proof", "receive"} else None,
                    smoke_fallback=self.fallback, segments=self.state["segments"], active=self.state["active"],
                    wall_seconds=self.wall_before + perf_counter() - self.started, quanta=self.state["quanta"],
                    scheduler_seconds=self.state["scheduler_seconds"], nor_operations=self.nor_operations,
                    shortened_operations=dict(self.shortened), native_queue=queue, reclaim=reclaim,
                    top_pcs=self.pcs.most_common(3), worker_events=dict(self.worker_events),
                    calls=self.state["calls"], native_events=self.state["native_events"],
                    call_count=len(self.state["calls"]), visits=dict(self.visits),
                    persist_seconds=dict(self.profile_cost.seconds), persist_writes=self.profile_cost.writes,
                    **self.policy_receipt(), **detail)

    @property
    def nor_operations(self):
        return self.m.flash.completed_operations - self.state["first_nor"]

    def flush_backing(self):
        nor = self.m.flash
        try:
            nor.path = self.backing
            nor._persist(nor.sectors)
        finally:
            if self.case.lazy:
                nor.path = None

    def checkpoint_now(self):
        self.flush_backing()
        alternate = "last-1.ppst" if self.checkpoint.name == "last-0.ppst" else "last-0.ppst"
        snapshot = self.output / alternate
        save_state(self.m, snapshot, protected_inputs=(self.source, Path(os.environ["OT756_FIRMWARE"])))
        self.state.update(snapshot_name=alternate, checkpoint_sha=file_hash(snapshot),
                          saved_wall_seconds=self.wall_before + perf_counter() - self.started,
                          visits=dict(self.visits), samples=dict(self.samples), time=dict(self.times),
                          shortened=dict(self.shortened), pcs=dict(self.pcs), worker_events=dict(self.worker_events),
                          nor_yield_owners=dict(self.yields),
                          persist_seconds=dict(self.profile_cost.seconds), persist_writes=self.profile_cost.writes)
        write_json(self.state_file, self.state)
        self.checkpoint = snapshot
        self.last_checkpoint = perf_counter()
        write_json(self.output / "case.json", self.progress("RUNNING", snapshot=alternate,
                   snapshot_sha256=self.state["checkpoint_sha"], resume=self.resume_command))

    def check_boundary(self):
        now = perf_counter()
        if INTERRUPTED or self.stop_marker.exists():
            raise PauseCase("interrupted")
        if self.case.step == "proof" and self.nor_operations >= PROOF_OPERATIONS:
            raise SliceFinished("fixed native NOR operation fence")
        if self.case.step == "profile" and self.mode != "smoke":
            if self.wall_before + now - self.started >= PROFILE_SECONDS:
                raise SliceFinished("fixed 600-second host slice")
        if now - self.started >= self.args.seconds:
            raise PauseCase("wall-clock cap")
        if now - self.last_progress >= HEARTBEAT_SECONDS:
            row = self.progress("RUNNING")
            log(self.case, f"HEARTBEAT {row['wall_seconds']:.1f}s, {row['quanta']} quanta, "
                f"{row['nor_operations']} NOR operations, {row['nor_yields']} FT17 yields, queue {row['native_queue']}, "
                f"reclaim {row['reclaim']}, top PCs {row['top_pcs']}")
            self.last_progress = now
        if now - self.last_checkpoint >= CHECKPOINT_SECONDS:
            self.checkpoint_now()

    def wait_after_quantum(self, _name):
        if self.m.pending is None:
            self.check_boundary()

    def invoke(self, name, address, *args, **kwargs):
        if self.cursor == len(self.state["calls"]):
            self.check_boundary()
            if self.state["active"] is None:
                if name == "settle-native-wait":
                    self.state["native_wait_entered"] = True
                self.banner(name, address)
        return super().invoke(name, address, *args, **kwargs)

    def banner(self, name, address):
        if name.startswith("body-"):
            chunk = int(name.split("-")[1]) // 64 + 1
            step, name = 3, f"delivering Body chunk {chunk} of 3 (64 bytes)"
        elif name.startswith("settle-"):
            if name != "settle-query-0":
                return
            step, name = 2, "observing native storage without creating a file"
        elif name == "named-put":
            step, name = 2, "opening CTL.MID in the native provider"
        elif name == "end-of-body":
            step, name = 4, "completing and validating the receive"
        elif name == "provider-drain-query-0":
            step, name = 5, "draining storage after the move"
        elif name == "provider-readback-open":
            step, name = 6, "opening the result with the original reader"
        else:
            return
        log(self.case, f"STEP {step}/7: {name} at 0x{address:08X}")

    def settle(self):
        status = self.scratch + 0xA0
        queue_count = self.m.u32(QUEUE_POINTER) + QUEUE_COUNT_OFFSET
        consecutive, consecutive_busy, attempt = 0, 0, 0
        tried_wait = False
        while consecutive < REQUIRED_IDLE_QUERIES:
            [busy, queued, reclaim] = self.checked(f"settle-query-{attempt}", FLUSH_QUERY, status, 0, 0, 0,
                writes=((status, b"\xFF"),), reads=((status, 1), (queue_count, 2), (RECLAIM_STATE, 1)))
            if (busy, queued) == (b"\0", b"\0\0") and reclaim != b"\x03":
                consecutive += 1
                consecutive_busy = 0
            else:
                consecutive = 0
                consecutive_busy += 1
                if self.case.native_wait and consecutive_busy >= 3 and not tried_wait:
                    tried_wait = True
                    if self.cursor == len(self.state["calls"]) and not self.state["active"]:
                        log(self.case, "STEP 2/7: entering one native storage wait at 0x03B30D42")
                    self.checked("settle-native-wait", NATIVE_STORAGE_WAIT)
            if consecutive < REQUIRED_IDLE_QUERIES:
                self.checked(f"settle-sleep-{attempt}", SLEEP, 100)
            attempt += 1
        if self.m.flash.pending is not None or queue_state(self.m)[0] != 0:
            raise ValueError("Live storage disagrees with the final idle sample")
        self.restore_gui()
        self.flush_backing()
        target = self.output / f"{self.case.name}.ppst"
        save_state(self.m, target, protected_inputs=(self.source, Path(os.environ["OT756_FIRMWARE"])))
        write_json(target.with_suffix(".json"), {"profile": self.m.profile.snapshot()})
        return {"warm_snapshot": target.name, "warm_sha256": file_hash(target), "idle_queries": consecutive}

    def restore_gui(self):
        self.m.cpu.restore(import_context(self.m.cpu, self.state["original"]))

    def receive(self):
        fixture = next(row["payload"] for row in _factory_sounds(self.m.firmware.data)
                       if row["name"].lower() == "tada.mid")
        if len(fixture) != 192 or digest(fixture) != FACTORY_SHA:
            raise ValueError("Unexpected factory MIDI fixture")
        received = self.provider(fixture)
        if self.visits["java_archive"] or self.visits["java_notification"]:
            raise ValueError("The MIDI reached a native Java handler")
        nor_sha, records = committed_files(self.m, [DESTINATION], fixture)
        received.update(sha256=FACTORY_SHA, committed_nor_sha256=nor_sha, directory_records=records)
        self.m.write(PROVIDER, self.state["original_directory"].to_bytes(4, "little"))
        self.restore_gui()
        return received

    def execute(self):
        log(self.case, f"STEP 1/7: {'resuming '+str(self.state['active']) if self.args.resume else 'restored ' + self.source.name}")
        detail = {}
        try:
            detail = self.settle() if self.case.step == "settle" else self.receive()
            if self.case.step == "profile":
                raise ValueError("The receive finished before the fixed wall-time slice")
            status = "PASS"
        except SliceFinished as reason:
            status = "PASS"
            detail["measurement"] = str(reason)
            if self.case.step == "profile" and not self.profile_cost.writes:
                status, detail = "FAIL", {"error": "No durable operations in the fixed profile slice"}
        except PauseCase as reason:
            status, detail = "INCOMPLETE", {"reason": str(reason), "resume": self.resume_command}
        except (RuntimeError, ValueError, OSError) as error:
            status, detail = "FAIL", {"error": str(error)}
        self.checkpoint_now()
        if self.case.step == "profile":
            cost = self.profile_cost.seconds
            detail["emulation_seconds"] = max(0, self.state["scheduler_seconds"] - cost["persist"])
            detail["other_persist_seconds"] = max(0, cost["persist"] - sum(cost[k] for k in
                        ("delta", "flush", "fsync", "replace")))
        if "committed_nor_sha256" not in detail:
            detail["committed_nor_sha256"] = committed_files(self.m, ())[0]
        observed, verdict = observed_result(status, self.fallback, **detail)
        row = self.progress(status, observed=observed, verdict=verdict, snapshot=self.checkpoint.name,
                            snapshot_sha256=self.state["checkpoint_sha"], backing=self.backing.name, **detail)
        if "nor_window_start" in self.state:
            start_wall, start_run = self.state["nor_window_start"]
            row.update(nor_window_wall_seconds=row["wall_seconds"] - start_wall,
                       nor_window_run_seconds=row["scheduler_seconds"] - start_run)
        write_json(self.output / "case.json", row)
        log(self.case, f"STEP 7/7: {observed} | predicted {self.case.prediction} | {verdict}")
        if status == "INCOMPLETE":
            log(self.case, f"Resume with {self.resume_command}")
        return row


def observed_result(status, fallback=False, **detail):
    if status == "INCOMPLETE":
        return "INCOMPLETE " + detail["reason"], "INCOMPLETE"
    if status == "FAIL":
        return detail["error"], "MISMATCH"
    if fallback:
        return "Completed on the cold smoke substitute", "INCOMPLETE"
    return detail.get("outcome", detail.get("measurement", "Completed and verified")), "MATCH"


def load_bank(firmware, backing):
    nor = flash.NorFlash(firmware, backing, read_only=True)
    image = bytearray(firmware)
    for sector, contents in nor.sectors.items():
        start = sector * flash.SECTOR_SIZE
        image[start:start + flash.SECTOR_SIZE] = contents
    return bytes(image)


def volume_inventory(image):
    """Read each native directory table and prove each named payload where possible."""
    volume = _Volume(image)
    root, _ = volume.read(DIRECTORY_BLOCK)
    directories, files, slots, unresolved = {}, {}, {}, []
    for start in range(0, len(root) - 91, 92):
        parent = root[start:start + 92]
        label = parent[30:].split(b"\0", 1)[0].decode("utf8", "backslashreplace")
        if not label and parent == bytes(92):
            continue
        logical, count = unpack_from("<H", parent)[0], unpack_from("<H", parent, 26)[0]
        children = volume.read(logical)[0] if count else b""
        if label in directories or count * 76 > len(children):
            raise ValueError(f"Ambiguous or short committed directory {label!r}")
        directories[label] = {"record": parent.hex(), "table_sha256": digest(children)}
        for index in range(count):
            row = children[index * 76:(index + 1) * 76]
            name = row[30:].split(b"\0", 1)[0].decode("utf8", "backslashreplace")
            path = f"{label.rstrip('/')}/{name}"
            size, file_id = unpack_from("<I", row)[0], unpack_from("<I", row, 8)[0]
            data_ref = unpack_from("<H", row, 20)[0]
            checksum = None
            try:
                if size:
                    payload, _ = volume.read(data_ref)
                    if not size <= len(payload) < size + 32:
                        raise ValueError("Declared size differs from the native allocation")
                    checksum = digest(payload[:size])
            except ValueError:
                unresolved.append(path)
            if path in files:
                raise ValueError(f"Duplicate file path {path!r}")
            files[path] = dict(record=row.hex(), id=file_id, size=size, sha256=checksum)
            slots[path] = logical, index * 76
    return volume, {"root_sha256": digest(root), "directories": directories, "files": files,
                    "unresolved_payloads": unresolved, "slots": slots}


def map_differences(left, right):
    return {key: [left.get(key), right.get(key)] for key in sorted(left.keys() | right.keys())
            if left.get(key) != right.get(key)}


def timestamp_only(old, new):
    a, b = (bytes.fromhex(row["record"]) for row in (old, new))
    return a[:FILE_TIME.start] == b[:FILE_TIME.start] and a[FILE_TIME.stop:] == b[FILE_TIME.stop:]


def logical_hashes(volume, time_slots):
    hashes = {}
    for key in volume.headers:
        payload = bytearray(volume.read(key)[0])
        for offset in time_slots.get(key, ()):
            payload[offset + FILE_TIME.start:offset + FILE_TIME.stop] = bytes(4)
        hashes[key] = digest(payload)
    return hashes


def compare_warm_banks(left, right):
    """Classify proven live payload, identity, metadata, and physical changes."""
    bank_a, bank_b = (image[:flash.BANK_SIZE] for image in (left, right))
    sector_bytes = flash.SECTOR_SIZE
    sectors = {str(offset // sector_bytes): [digest(bank_a[offset:offset + sector_bytes]),
               digest(bank_b[offset:offset + sector_bytes])]
               for offset in range(0, flash.BANK_SIZE, sector_bytes)
               if bank_a[offset:offset + sector_bytes] != bank_b[offset:offset + sector_bytes]}
    result = {"bank_sha256s": [digest(bank_a), digest(bank_b)], "changed_sectors": sectors, "safe": False}
    if bank_a == bank_b:
        result.update(safe=True, classification="identical")
    try:
        a, inv_a = volume_inventory(left)
        b, inv_b = volume_inventory(right)
    except ValueError as error:
        result["inventory_error"] = str(error)
        if sectors:
            result["classification"] = "unclassified"
        return result
    directories = map_differences(inv_a["directories"], inv_b["directories"])
    files = map_differences(inv_a["files"], inv_b["files"])
    content, ids, metadata, timestamps, time_slots = {}, {}, {}, {}, {}
    unproved = set(inv_a["unresolved_payloads"] + inv_b["unresolved_payloads"])
    for path, (old, new) in files.items():
        if old is None or new is None:
            content[path] = "path added or removed"
            continue
        if old["id"] != new["id"]:
            ids[path] = "guest-visible file ID changed"
        if old["size"] != new["size"]:
            content[path] = "path or length changed"
        elif path not in unproved and old["sha256"] != new["sha256"]:
            content[path] = "declared payload SHA-256 changed"
        elif (path not in unproved and timestamp_only(old, new)
              and inv_a["slots"][path] == inv_b["slots"][path]):
            logical, offset = inv_a["slots"][path]
            time_slots.setdefault(logical, []).append(offset)
            timestamps[path] = "Only the packed clock word at file-row +4 differs, from 0x03B2D9CE–0x03B2DA40"
        elif path not in ids:
            metadata[path] = "record changed without a proved timing source"
    result.update(directory_differences=directories, file_differences=files, content_differences=content,
                  file_id_differences=ids, unclassified_metadata=metadata, unresolved_payloads=sorted(unproved),
                  timing_derived_file_records=timestamps,
                  inventory_counts=[{k: len(inv[k]) for k in ("directories", "files")} for inv in (inv_a, inv_b)])
    if not sectors:
        return result
    if content:
        result["classification"] = "content"
    else:
        result["classification"] = "unclassified"
    # Relocation is only proved when all live logical records (including files
    # outside the directory inventory) can be read and are exact matches.
    if content or ids or metadata or unproved:
        return result
    if inv_a["root_sha256"] != inv_b["root_sha256"]:
        return result
    if any(int(index) >= flash.SECTOR_COUNT for index in sectors):
        return result
    try:
        logical_a, logical_b = (logical_hashes(volume, time_slots) for volume in (a, b))
    except ValueError as error:
        result["logical_inventory_error"] = str(error)
        return result
    if logical_a == logical_b and (timestamps or a.groups != b.groups):
        result.update(safe=True, classification="timing-derived clock or physical layout",
                      group_relocation=map_differences(a.groups, b.groups),
                      evidence="Same live logical bytes after masking only verified packed clock words. "
                               "Exact root directory rows, file IDs and payloads.")
    else:
        result["unclassified_live_records"] = map_differences(logical_a, logical_b)
    return result


def guest_signature(path):
    """Compare archived CPU, memory and NOR device state without the host clock."""
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    nodes = manifest["graph"]["nodes"]
    nor = nodes[nodes[0]["attrs"]["flash"]["ref"]]["attrs"]
    pending = nor["pending"]
    if pending is not None:
        pending = dict(nodes[pending["ref"]]["items"])
    return {
        "cpu": manifest["cpu"],
        "cpu_adapter": manifest["cpu_adapter"],
        "memory": {region["blob"]: manifest["blobs"][region["blob"]]["sha256"] for region in manifest["memory"]},
        "nor": {key: nor[key] for key in ("mode", "phase", "phase_address", "status",
                                        "status_address", "elapsed_ticks", "completed_operations")},
        "pending_nor": pending,
    }


def compare_cases(args, case, inputs):
    started = perf_counter()
    left, right = inputs
    outcome = "INCOMPLETE"
    detail = {"reason": "Both prerequisite runs must reach their planned boundary",
              "prerequisites": [row.get("status", "MISSING") for row in inputs]}
    if all(row.get("status") == "PASS" and not row.get("smoke_fallback") for row in inputs):
        bank_a, bank_b = (load_bank(args.firmware.read_bytes(),
                                  args.out / row["case"] / row["backing"]) for row in inputs)
        if case.step == "persistence":
            bank_hashes = [digest(image[:flash.BANK_SIZE]) for image in (bank_a, bank_b)]
            state_a, state_b = (guest_signature(args.out / row["case"] / row["snapshot"]) for row in inputs)
            equal_guest = state_a == state_b
            exact = (bank_hashes == [row["committed_nor_sha256"] for row in inputs]
                     and bank_a[:flash.BANK_SIZE] == bank_b[:flash.BANK_SIZE]
                     and left["calls"] == right["calls"] and left["native_events"] == right["native_events"]
                     and equal_guest
                     and left["quanta"] == right["quanta"] and left["nor_operations"] == right["nor_operations"]
                     and left["nor_operations"] >= PROOF_OPERATIONS)
            outcome = "PASS" if exact else "FAIL"
            detail = {"exact": exact, "same_cpu_memory_nor_state": equal_guest,
                      "compared_calls": [row["call_count"] for row in inputs],
                      "bank_sha256s": bank_hashes,
                      "wall_speedup": left["wall_seconds"] / max(right["wall_seconds"], 1e-9),
                      "emulation_speedup": left["scheduler_seconds"] / max(right["scheduler_seconds"], 1e-9)}
            if left.get("nor_window_run_seconds") and right.get("nor_window_run_seconds"):
                detail["nor_window_speedup"] = left["nor_window_run_seconds"] / right["nor_window_run_seconds"]
            if not exact:
                detail["error"] = "Native journal, operation fence or committed NOR differs"
        else:
            detail = compare_warm_banks(bank_a, bank_b)
            outcome = "PASS" if detail["safe"] else "FAIL"
            detail["outcome" if detail["safe"] else "error"] = detail["classification"]
    observed, verdict = observed_result(outcome, **detail)
    row = dict(case=case.name, status=outcome, prediction=case.prediction, observed=observed, verdict=verdict,
               wall_seconds=perf_counter() - started, timing_modified=case.fast, lazy_persist=case.lazy, **detail)
    if outcome == "INCOMPLETE":
        row["resume"] = resume_command(args)
    return row


def case_row(args, name):
    path = args.out / name / "case.json"
    return read_json(path) if path.is_file() else {}


def format_command(parts):
    if os.name == "nt":
        # Quote for PowerShell, including paths with spaces or apostrophes.
        return " ".join("'" + p.replace("'", "''") + "'" if any(c in p for c in " '`$&()") else p
                        for p in parts)
    return shlex.join(parts)


def public_command(args, mode, cases=(), resume=False):
    parts = ["python", ENTRY, f"--{mode}", "--out", str(args.out), "--checkpoint", str(args.checkpoint),
             "--jobs", str(args.jobs)]
    if args.epoch_policy != "checkpoint":
        parts.extend(("--epoch-policy", args.epoch_policy))
    if args.fast_nor:
        parts.append("--fast-nor")
    if args.lazy_persist:
        parts.append("--lazy-persist")
    if args.kick_native_wait:
        parts.append("--kick-native-wait")
    if args.segments is not None:
        parts.extend(("--segments", str(args.segments)))
    if args.segment_seconds != SEGMENT_SECONDS:
        parts.extend(("--segment-seconds", str(args.segment_seconds)))
    if resume:
        parts.append("--resume")
    for name in cases:
        parts.extend(("--case", name))
    return parts


def resume_command(args):
    return format_command(public_command(args, args.mode, args.case, resume=True))


def source_description(case):
    if case.step == "persistence":
        return "proof-eager + proof-lazy"
    if case.step == "warm":
        return "warm-stock + warm-fast"
    if case.dependencies:
        return case.dependencies[0] + ".ppst"
    return "IrDA re-enable input checkpoint"


def print_plan(args, cases):
    print(f"Input checkpoint {args.checkpoint}")
    print(f"Firmware {os.environ.get('OT756_FIRMWARE', 'set OT756_FIRMWARE to the external image')}")
    print(f"Stock epoch policy {args.epoch_policy}. Fast NOR references use the checkpoint schedule.")
    print(f"Allow 384 MiB per case and approximately 512 MiB RAM per active worker ({args.jobs} requested).")
    print("Times are estimates from Phase 5 and depend on native reclamation. Stock can take several hours.")
    for case in cases:
        fixture = ("factory tada.MID (192 bytes), CTL.MID, Melody"
                   if case.step in {"profile", "proof", "receive"} else "no file fixture")
        print(f"[{case.name} {flag_label(case)}] {source_description(case)}, {fixture}")
        budget = (f"{PROFILE_SECONDS}s fixed profile" if case.step == "profile" else
                  f"{min(case.segments, args.segments or case.segments)} segment(s) of up to {args.segment_seconds}s")
        print(f"  {case.prediction}. Confidence {case.confidence}. {case.reason}. {case.minutes} min. Budget {budget}.")
        print("  " + format_command(public_command(args, "run", (case.name,), resume=True)))
    print("Start a new campaign with " + format_command(public_command(args, "run", args.case)))
    print("Smoke all cases with " + format_command(public_command(args, "smoke")))


def write_predictions(args, cases):
    path = args.out / "predictions.md"
    lines = ["# OT-756 campaign predictions", ""]
    for case in cases:
        lines.append(f"- {case.name} [{flag_label(case)}] — {case.prediction} "
                     f"(confidence {case.confidence}). {case.reason}.")
    if not path.exists():
        atomic_text(path, "\n".join(lines) + "\n")


def gate_result(rows):
    stock = rows["receive-stock"]
    warm = rows["warm-stock"]
    comparison = rows["compare-warm"]
    if (warm.get("status") == stock.get("status") == "PASS" and warm.get("warm_snapshot")
            and not stock.get("smoke_fallback") and stock.get("sha256") == FACTORY_SHA):
        return "STOCK-OK", "Phase 6A can run with original NOR timing."
    if comparison.get("status") == "PASS" and comparison.get("safe"):
        return "FAST-OK", "Phase 6A may use timing-modified NOR with labels."
    return "STOP", "Stock receipt and warm equivalence need completed evidence. Phase 5 points to native NOR busy polling and reclamation."


def paste_summary(args, cases, metadata):
    rows = {case.name: case_row(args, case.name) for case in cases}
    gate, message = gate_result(rows)
    lines = ["# OT-756 settle and compare", "",
             f"Repo commit `{metadata['commit']}`", f"Python `{metadata['python']}`, Unicorn `{metadata['unicorn']}`",
             f"Campaign script SHA-256 `{metadata['campaign_script_sha256']}`",
             f"Firmware SHA-256 `{metadata['firmware_sha256']}`",
             f"Input checkpoint SHA-256 `{metadata['checkpoint_sha256']}`",
             f"Mode `{args.mode}`, jobs `{args.jobs}`, "
             f"`--fast-nor={args.fast_nor}`, `--lazy-persist={args.lazy_persist}`", "",
             f"Gate **{gate}**. {message}", "",
             "| Case and mode | Prediction | Outcome | Match | Wall seconds |",
             "| --- | --- | --- | --- | ---: |"]
    for case in cases:
        row = rows[case.name]
        # Errors may originate from Python with absolute host paths. Keep those
        # verbatim only in case.json and case.log.
        outcome = (row.get("observed", row["status"]) if row.get("status") in {"PASS", "INCOMPLETE"}
                   else ("See case.json" if row.get("status") == "FAIL" else row.get("status", "PENDING")))
        seconds = f"{row['wall_seconds']:.2f}" if "wall_seconds" in row else "—"
        lines.append(f"| {case.name} ({flag_label(case)}) | {case.prediction} | "
                     f"{outcome.replace('|', '/')} | {row.get('verdict','—')} | {seconds} |")
    lines.extend(("", "## Hashes and host cost", "", f"- Factory MIDI SHA-256 `{FACTORY_SHA}`."))
    for case in cases:
        row = rows[case.name]
        hashes = [f"{key} `{row[key]}`" for key in ("committed_nor_sha256", "warm_sha256", "sha256") if key in row]
        if hashes:
            lines.append(f"- {case.name} ({flag_label(case)}) " + ", ".join(hashes) + ".")
    profile = rows["profile-host"]
    if profile.get("persist_writes"):
        cost = profile["persist_seconds"]
        costs = ", ".join(f"{key} {cost.get(key, 0):.2f}s" for key in ("delta", "flush", "fsync", "replace", "persist"))
        lines.append(f"- profile-host measured {profile['persist_writes']} durable operations. {costs}. "
                     f"Run calls {profile['scheduler_seconds']:.2f}s. "
                     f"Emulation outside persistence {profile.get('emulation_seconds', 0):.2f}s.")
    proof = rows["compare-persistence"]
    if "wall_speedup" in proof:
        lines.append(f"- compare-persistence wall ratio eager/lazy {proof['wall_speedup']:.2f}x, "
                     f"run-call ratio {proof['emulation_speedup']:.2f}x.")
        if "nor_window_speedup" in proof:
            lines.append(f"- compare-persistence ratio after the first NOR operation "
                         f"{proof['nor_window_speedup']:.2f}x within run calls.")
    lines.extend(("", "## Scope and evidence", "",
                  "- Storage worker TCB 0x1DFC peeks the native queue and acknowledges only after a write. "
                  "The initial event 0x40 wait is distinct from queue receive. Settle adds only original query and sleep calls.",
                  "- Check the worker event counts and reclaim state in each case receipt. "
                  "A bounded idle sample cannot establish permanent quiescence.",
                  "- A warm receive starts after five idle queries. The earlier Phase 5 receive started with 23 queued jobs. "
                  "New writes can still trigger reclamation.",
                  "- Optional kick: after the third busy poll, enter the provider's single native storage wait at 0x03B30D42 "
                  "instead of creating a file. Label and compare it separately from the default idle path.",
                  "- Preserve predictions.md, PASTE_ME.md, campaign.json, each case.json and case.log, and the named last "
                  "snapshot plus checkpoint.json and backing. Preserve the warm snapshot and sibling JSON when present.",
                  "- Lazy mode writes backing only at checkpoint or exit. Restart from the last journal after an abrupt host stop."))
    if args.mode == "smoke":
        lines.append("- Smoke receives can fall back to the cold input for wiring. These results provide no warm or timing verdict.")
    lines.append("- Cap, dependency and interruption details are in the case receipts. Use the printed resume command to continue.")
    atomic_text(args.out / "PASTE_ME.md", "\n".join(lines) + "\n")
    settle_summary(args, cases, metadata, rows, gate, message)
    return gate


def settle_summary(args, cases, metadata, rows, gate, message):
    profile = rows["profile-host"]
    cost = profile.get("persist_seconds", {})
    proof = rows["compare-persistence"]
    comparison = rows["compare-warm"]
    kicked = [name for name in ("warm-stock", "warm-fast")
              if rows[name].get("native_wait_entered") or rows[name].get("active") == "settle-native-wait"]
    lines = ["# OT-756 storage settling evidence", "",
             f"Firmware SHA-256 `{metadata['firmware_sha256']}`",
             f"Checkpoint SHA-256 `{metadata['checkpoint_sha256']}`",
             f"Repo commit `{metadata['commit']}`", "",
             "## Host cost", "",
             "| Slice component | Seconds |",
             "| --- | ---: |"]
    for key, label in (("delta", "Delta encoding"), ("flush", "Buffered flush"), ("fsync", "fsync"),
                       ("replace", "Atomic replace"), ("persist", "Total per-operation persistence")):
        seconds = f"{cost.get(key, 0):.2f}" if profile.get("persist_writes") else "—"
        lines.append(f"| {label} | {seconds} |")
    for key, label in (("other_persist_seconds", "Other persistence"), ("emulation_seconds", "Emulation outside persistence"),
                       ("scheduler_seconds", "Total run calls"), ("wall_seconds", "Entire slice")):
        lines.append(f"| {label} | {profile.get(key, '—')} |")
    lines += ["", f"Lazy proof {proof.get('status', 'PENDING')}."]
    if "wall_speedup" in proof:
        lines.append(f"Wall ratio eager/lazy {proof['wall_speedup']:.2f}x and run-call ratio {proof['emulation_speedup']:.2f}x.")
    lines += ["", "## Queue and idle", "",
              "The worker at TCB `0x1DFC` peeks the queue and acknowledges the job after the writer returns.",
              "The initial event `0x40` wait is separate. The settle case uses native status queries and sleeps.",
              ("Native wait entered by " + ", ".join(kicked) + "." if kicked else
               "Native wait selected but entry was not observed." if args.kick_native_wait else "No kick was used."),
              "Read the worker-event counts in the case receipts to distinguish scheduled progress from waiting.",
              "Idle requires five consecutive observations with queue zero, busy zero, and reclaim state other than 3.", "",
              "| Lineage | Outcome | Wall seconds | Quanta | NOR operations | Queue | Reclaim |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for case in cases:
        if case.step == "settle":
            row = rows[case.name]
            data = [row.get(key, "—") for key in
                    ("status", "wall_seconds", "quanta", "nor_operations", "native_queue", "reclaim")]
            lines.append(f"| {case.name} ({flag_label(case)}) | " + " | ".join(map(str, data)) + " |")
    lines += ["", "## Warm equivalence", "", "| Evidence | Result |", "| --- | --- |"]
    hashes = comparison.get("bank_sha256s", [])
    if hashes:
        lines.extend(f"| {name} NOR | `{value}` |" for name, value in zip(("Stock", "Timing-modified"), hashes))
    lines.append(f"| Classification | {comparison.get('classification', 'Requires both idle lineages')} |")
    for key, label in (("directory_differences", "Directory rows or tables"), ("file_differences", "File records"),
                       ("content_differences", "Proved content differences"), ("file_id_differences", "File ID differences"),
                       ("unclassified_metadata", "Unclassified metadata")):
        count = len(comparison[key]) if key in comparison else "—"
        lines.append(f"| {label} | {count} |")
    lines += ["", "Exact per-path records and classifications are in compare-warm/case.json.", "",
              "## MIDI receive", "",
              "| Lineage | Outcome | Wall seconds | Quanta | NOR operations | SHA-256 | File ID | Destination |",
              "| --- | --- | ---: | ---: | ---: | --- | --- | --- |"]
    for case in cases:
        if case.step == "receive":
            row = rows[case.name]
            outcome = row.get("status", "—") + (" (cold smoke substitute)" if row.get("smoke_fallback") else "")
            file_id = f"0x{row['file_id']:08X}" if "file_id" in row else "—"
            data = [row.get(key, "—") for key in ("wall_seconds", "quanta", "nor_operations", "sha256")]
            lines.append(f"| {case.name} ({flag_label(case)}) | {outcome} | " + " | ".join(map(str, data))
                         + f" | {file_id} | {row.get('destination', '—')} |")
    lines += ["", f"Verdict **{gate}**. {message}"]
    atomic_text(args.out / "settle-summary.md", "\n".join(lines) + "\n")


def check_output_location(out):
    # Walk existing ancestors so the campaign also rejects other Git worktrees.
    if any((p / ".git").exists() for p in (out, *out.parents)):
        raise ValueError("Campaign output must be outside Git checkouts")
    existing = next(p for p in (out, *out.parents) if p.exists())
    if shutil.disk_usage(existing).free < 384 * MIB * 11:
        raise ValueError("Campaign needs at least 4,224 MiB free for disposable backings and snapshots")


def prepare_campaign(args, cases):
    check_output_location(args.out)
    if any(path.is_relative_to(args.out) for path in (args.checkpoint, args.firmware)):
        raise ValueError("Keep the external input checkpoint and firmware outside the output directory")
    if args.out.exists() and not args.resume:
        raise ValueError("Output already exists. Pick a new directory or use --resume")
    firmware = args.firmware.read_bytes()
    validate_image(firmware)
    metadata = dict(commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
                    python=sys.version.split()[0], unicorn=unicorn.__version__,
                    campaign_script_sha256=file_hash(REPO / ENTRY),
                    provider_script_sha256=file_hash(REPO / "scripts/audit_ot756_provider_receive.py"),
                    firmware_sha256=digest(firmware), checkpoint_sha256=file_hash(args.checkpoint),
                    profile_sha256=file_hash(args.checkpoint.with_suffix(".json")), mode=args.mode,
                    fast_nor=args.fast_nor, lazy_persist=args.lazy_persist, kick_native_wait=args.kick_native_wait,
                    epoch_policy=args.epoch_policy)
    args.out.mkdir(parents=True, exist_ok=args.resume)
    return metadata


def publish_campaign(args, cases, metadata):
    manifest = args.out / "campaign.json"
    if manifest.exists():
        previous = read_json(manifest)
        for key in ("firmware_sha256", "checkpoint_sha256", "profile_sha256", "mode", "fast_nor", "lazy_persist",
                    "kick_native_wait", "epoch_policy"):
            default = "checkpoint" if key == "epoch_policy" else False
            if previous.get(key, default) != metadata[key]:
                raise ValueError(f"Resume settings differ for {key}")
    write_json(manifest, metadata)
    write_predictions(args, cases)


def worker(args, case):
    inputs = [case_row(args, name) for name in case.dependencies]
    if case.step in {"persistence", "warm"}:
        row = compare_cases(args, case, inputs)
        write_json(args.out / case.name / "case.json", row)
        log(case, f"{row['observed']} | predicted {case.prediction} | {row['verdict']}")
        if "resume" in row:
            log(case, f"Resume with {row['resume']}")
        return
    source, fallback = args.checkpoint, False
    if inputs:
        if inputs[0].get("warm_snapshot") and inputs[0].get("status") == "PASS":
            source = args.out / case.dependencies[0] / inputs[0]["warm_snapshot"]
            if file_hash(source) != inputs[0]["warm_sha256"]:
                raise ValueError("The warm checkpoint does not match its published hash")
        elif args.mode == "smoke":
            fallback = True
            log(case, "SMOKE uses the original cold checkpoint while the warm case is incomplete")
        else:
            row = dict(case=case.name, status="INCOMPLETE", verdict="INCOMPLETE",
                       observed="INCOMPLETE waiting for warm checkpoint", resume=resume_command(args))
            write_json(args.out / case.name / "case.json", row)
            log(case, f"{row['observed']}. Resume with {row['resume']}")
            return
    CampaignAudit(args, case, source, fallback).execute()


def launch_worker(args, case):
    directory = args.out / case.name
    directory.mkdir(exist_ok=True)
    if any(path.resolve() != path or path.is_symlink()
           for path in (directory, *directory.iterdir())):
        raise ValueError(f"Unexpected linked path in disposable case {case.name}")
    command = public_command(args, args.mode, args.case, resume=True)
    command[0], command[1] = sys.executable, str(REPO / ENTRY)
    return subprocess.Popen(command + ["--worker", case.name], cwd=REPO)


@contextmanager
def campaign_lock(directory):
    """Release the host lock on process exit, including an abandoned campaign."""
    with (directory / ".campaign-running").open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError("Another process owns this campaign output") from error
        yield


def schedule(args, cases, metadata):
    chosen = {case.name for case in cases if not args.case or case.name in args.case}
    todo, running, launched = list(c for c in cases if c.name in chosen), {}, Counter()
    last_reports = None
    # Preserve the printed launch order while allowing independent cases in a
    # wave to execute concurrently. Do not overtake an unmet dependency.
    while todo or running:
        if INTERRUPTED and not (args.out / "STOP").exists():
            (args.out / "STOP").touch()
        while todo and len(running) < args.jobs and not INTERRUPTED:
            case = todo[0]
            if any(dependency in running or any(pending.name == dependency for pending in todo)
                   for dependency in case.dependencies):
                break
            todo.pop(0)
            prior = case_row(args, case.name)
            if prior.get("status") == "PASS" and not prior.get("smoke_fallback"):
                continue
            running[case.name] = (case, launch_worker(args, case))
            launched[case.name] += 1
        for name, (case, process) in list(running.items()):
            if process.poll() is None:
                continue
            del running[name]
            row = case_row(args, name)
            # Finish all permitted segments in this invocation. An additional
            # explicit --resume can continue past this invocation's budget.
            segments = min(case.segments, args.segments) if args.segments else case.segments
            if (not INTERRUPTED and args.mode == "run" and process.returncode == 0
                    and launched[name] < segments and row.get("status") == "INCOMPLETE"
                    and row.get("reason") == "wall-clock cap"):
                todo.insert(0, case)
        reports = tuple(path.stat().st_mtime_ns for path in sorted(args.out.glob("*/case.json")))
        if reports != last_reports:
            paste_summary(args, cases, metadata)
            last_reports = reports
        if INTERRUPTED and not running:
            print(f"INCOMPLETE interrupted. Resume with {resume_command(args)}", flush=True)
            return 130
        if todo or running:
            sleep(1)
    gate = paste_summary(args, cases, metadata)
    selected = [case_row(args, name) for name in chosen]
    if any(row.get("status") != "PASS" for row in selected):
        return 2
    return int(not args.case and gate == "STOP")


class CaseOutput:
    """Prefix each worker line and keep the same text in its case log."""

    def __init__(self, stream, terminal, case):
        self.stream, self.terminal = stream, terminal
        self.prefix = f"[{case.name} {flag_label(case)}] "
        self.line_start = True

    def write(self, data):
        for line in data.splitlines(keepends=True):
            if self.line_start and not line.startswith(self.prefix):
                line = self.prefix + line
            self.terminal.write(line)
            self.stream.write(line)
            self.line_start = line.endswith("\n")
        return len(data)

    def flush(self):
        self.terminal.flush()
        self.stream.flush()


def parse_args():
    parser = ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    for mode in ("plan", "smoke", "run"):
        modes.add_argument(f"--{mode}", dest="mode", action="store_const", const=mode)
    parser.set_defaults(mode="plan")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--segments", type=int, help="Limit segments per case for this invocation")
    parser.add_argument("--segment-seconds", type=int, default=SEGMENT_SECONDS,
                        help="Limit each --run segment to this many wall seconds")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--checkpoint", type=Path, default=Path(os.environ.get("OT756_CHECKPOINT", DEFAULT_CHECKPOINT)))
    parser.add_argument("--epoch-policy", choices=EPOCH_POLICIES, default="checkpoint",
                        help="Apply the runtime-default scheduler to restored stock cases")
    parser.add_argument("--fast-nor", action="store_true", help="Use fast NOR in the paired persistence proof as well")
    parser.add_argument("--lazy-persist", action="store_true", help="Defer backing writes in both warm-up cases as well")
    parser.add_argument("--kick-native-wait", action="store_true",
                        help="After the third busy settle query, try one labelled provider wait without creating a file")
    parser.add_argument("--case", action="append", default=[], help="Limit dispatch to this case (repeatable)")
    parser.add_argument("subcommand", nargs="?", choices=("settle", "provider"),
                        help="Settle both lineages and compare them, or receive from existing warm checkpoints")
    parser.add_argument("--worker", help=SUPPRESS)
    args = parser.parse_args()
    if not 1 <= args.jobs <= 16:
        parser.error("--jobs must be 1 through 16")
    if args.segments is not None and not 1 <= args.segments <= 16:
        parser.error("--segments must be 1 through 16")
    if not 10 <= args.segment_seconds <= SEGMENT_SECONDS:
        parser.error(f"--segment-seconds must be 10 through {SEGMENT_SECONDS}")
    args.out = args.out.resolve()
    args.checkpoint = args.checkpoint.resolve()
    args.firmware = Path(os.environ.get("OT756_FIRMWARE", "")).resolve()
    cases = campaign(args)
    if args.subcommand:
        if args.case:
            parser.error("Use either a subcommand or --case")
        steps = {"settle", "warm"} if args.subcommand == "settle" else {"receive"}
        args.case = [case.name for case in cases if case.step in steps]
    names = {case.name for case in cases}
    if not names.issuperset(args.case) or args.worker and args.worker not in names:
        parser.error("Unknown case. Use --plan to list all cases")
    return args, cases


def main():
    args, cases = parse_args()
    if args.mode == "plan":
        print_plan(args, [c for c in cases if not args.case or c.name in args.case])
        return 0
    signal.signal(signal.SIGINT, handle_interrupt)
    if args.worker:
        case = next(c for c in cases if c.name == args.worker)
        directory = args.out / case.name
        terminal, errors = sys.stdout, sys.stderr
        with (directory / "case.log").open("a", encoding="utf8") as stream:
            sys.stdout = CaseOutput(stream, terminal, case)
            sys.stderr = CaseOutput(stream, errors, case)
            try:
                worker(args, case)
            except Exception as error:
                reason = f"{type(error).__name__}: {error}"
                log(case, f"MISMATCH {reason}")
                write_json(directory / "case.json", {"case": case.name, "status": "FAIL",
                           "verdict": "MISMATCH", "error": reason, "resume": resume_command(args)})
                return 2
            finally:
                sys.stdout, sys.stderr = terminal, errors
        return 0
    if not os.environ.get("OT756_FIRMWARE"):
        raise ValueError("Set OT756_FIRMWARE to the external firmware image")
    metadata = prepare_campaign(args, cases)
    with campaign_lock(args.out):
        publish_campaign(args, cases, metadata)
        (args.out / "STOP").unlink(missing_ok=True)
        return schedule(args, cases, metadata)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as error:
        print(f"Campaign failed: {error}", file=sys.stderr)
        raise SystemExit(2)
