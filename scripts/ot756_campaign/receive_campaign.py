"""Run the bounded Phase 6A native-provider cases in independent L3 workers."""

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import pack
import subprocess
import sys
from threading import Event
from time import perf_counter
from types import SimpleNamespace
from uuid import uuid4

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE

from audit_ot756_obex_put import archive_fixture
from audit_ot756_provider_receive import (
    Audit, DIRECTORIES, FACTORY_MIDI_SHA, FILE_MODE, PROVIDER, PUT_CLOSE, QUEUE_COUNT, QUEUE_POINTER,
    RECLAIM, TCB_CURRENT, TimeLimit, committed_files, digest, replace_checkpoint,
)
from ot756.file_transfer import CLOSE, FILESYSTEM_LOCK, FLUSH_QUERY, LOOKUP, OPEN, READ, SLEEP
from ot756.firmware import validate_image
from ot756.flash import NorFlash
from ot756.sound_inspection import _factory_sounds
from ot756_campaign.receipts import campaign_lock
from ot756_campaign.storage_cost import RECLAIM_FIT, checkpoint_estimates, refit
from phoneemu.savestates import import_context, save_state

REPO = Path(__file__).resolve().parents[2]
ENTRY = REPO / "scripts" / "audit_ot756_provider_receive.py"
SMOKE_SECONDS = 12
SMOKE_OPERATIONS = 64
RUN_SECONDS = 3600
HEARTBEAT_SECONDS = 60
LOOKUP_ABSENT = frozenset({0x10003462, 0x10003465})
GULOS_START, GULOS_END = 0x9EDFBE, 0xA08973
GULOS_SHA = "b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa"
VALIDATION_RETURN = 0x02EF55B4
DELETE = 0x03C439F8


@dataclass(frozen=True)
class Case:
    id: str
    filename: str
    directory: str
    size: int
    status: int
    selector: int | None
    check: int | None
    control: bool = False

    @property
    def destination(self):
        return DIRECTORIES[self.directory][1] + "/" + self.filename


# First matching suffix row without Type. Neither ordinary cases nor C7 execute an archive.
CASES = (
    Case("C2", "FX.XHTML", "HTML", 305, 0x20, 43, 0x03C3681C),
    Case("C4a", "FX.MID", "Melody", 305, 0x4F, 5, 0x03B4DA72),
    Case("C4b", "FX.GIF", "Image", 305, 0x4F, 24, 0x03C351B6),
    Case("C4c", "FX.AMR", "Recorded Melody", 305, 0x4F, 2, 0x03C35DC6),
    Case("C3a", "FX.WML", "HTML", 305, 0x20, 44, 0x03C3681C),
    Case("C3b", "FX.WMLC", "HTML", 305, 0x20, 45, 0x03C3681C),
    Case("C3c", "FX.WMLSC", "HTML", 305, 0x20, 46, 0x03C3681C),
    Case("C3d", "FX.JPA", "Camera", 305, 0x20, 30, 0x03C3681C),
    Case("C5", "FX.XHTML", "HTML", 305, 0x43, None, None),
    Case("C7", "FX.XHTML", "HTML", 108_981, 0x20, 43, 0x03C3681C),
    Case("C6", "FX.JAR", "Java", 305, 0x4F, 40, 0x03CF0B00),
    Case("C1", "CTL3.MID", "Melody", 192, 0x20, 5, 0x03B4DA72, True),
)
BY_ID = {case.id: case for case in CASES}
CHECKS = {case.check for case in CASES if case.check is not None} | {0x03B0264E}
FILESYSTEM_MUTEX_WAIT = 0x03B7FA82


def emit(case, mode, message):
    print(f"[L3 {mode} {case}] {message}", flush=True)


def atomic_json(path, value):
    staging = path.with_suffix(".next.json")
    staging.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    replace_checkpoint(staging, path)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def case_payload(case, firmware, smoke, duplicate=False):
    if case.control:
        payload = next(row["payload"] for row in _factory_sounds(firmware) if row["name"].lower() == "tada.mid")
        if digest(payload) != FACTORY_MIDI_SHA:
            raise ValueError("Unexpected factory MIDI control")
    elif case.id == "C7":
        payload = firmware[GULOS_START:GULOS_END]
        if digest(payload) != GULOS_SHA:
            raise ValueError("Unexpected factory GulosTale data")
    else:
        payload = archive_fixture()
    if len(payload) != case.size:
        raise ValueError("Unexpected receive fixture extent")
    if smoke:
        payload = payload[:16]
    if duplicate:
        # The named open must reject this different body before any Body call.
        payload = payload[:-1] + bytes([payload[-1] ^ 1])
    return payload


def seed_durable_backing(flash):
    # A save-state restore populates the live NOR array without writing the
    # case backing. A read-only receive or verification may never program NOR.
    if flash.path is None or flash.path.exists():
        raise ValueError("Durable receive requires a fresh disposable NOR backing")
    flash._persist(flash.sectors)


class Receive(Audit):
    def __init__(self, args, case, mode, smoke, duplicate):
        self.case, self.mode, self.smoke, self.duplicate = case, mode, smoke, duplicate
        backing = None
        if (not args.resume or args.recovery) and (args.out / "scratch.nv").exists():
            # A stopped segment can leave a backing ahead of its saved checkpoint.
            backing = f"restart-{uuid4().hex}.nv"
        super().__init__(args, existing_out=True, backing_name=backing)
        if self.policy_receipt()["lineage"] != "L3":
            raise ValueError("Phase 6A requires L3 stock timing")
        initial = self.storage_progress()
        if not args.resume and (initial["native_queue"], initial["reclaim"]) != (0, 5):
            raise ValueError("Input must be a finished checkpoint with queue 0 and reclaim state 5")
        if mode == "DURABLE":
            seed_durable_backing(self.m.flash)
        self.details = self.state.setdefault("receive", {
            "moments": {}, "queue_drains": [], "reclaim_changes": [], "calls": {}, "checks": [],
            "cleanup_file_ids": [], "contended": [], "fallback": None,
        })
        if args.recovery:
            self.details["recovered_c2"] = args.recovery
        queue = self.m.u32(QUEUE_POINTER)
        if not queue:
            raise ValueError("Missing native storage queue")
        for address, size, label in ((queue + QUEUE_COUNT, 2, "queue"), (RECLAIM, 1, "reclaim")):
            self.m.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_storage, label,
                               begin=address, end=address + size - 1)
        for address in CHECKS | {VALIDATION_RETURN, DELETE, FILESYSTEM_MUTEX_WAIT}:
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe_case, begin=address, end=address)

    def point(self, now=None):
        return dict(wall_seconds=round(self.wall_before + (perf_counter() if now is None else now) - self.started, 3),
                    tcb=f"{self.m.u32(TCB_CURRENT):04X}", **self.storage_progress())

    def mark(self, name):
        if name not in self.details["moments"]:
            self.details["moments"][name] = dict(self.point(), nor_yield_owners=dict(self.yields))
        return self.details["moments"][name]

    def observe_storage(self, uc, access, address, width, value, label):
        prev = int.from_bytes(self.m.read(address, width), "little")
        # The hook fires before the original store. Record the new queue/state alongside the current NOR count.
        if label == "queue" and value in (0, 1) and prev > value:
            self.details["queue_drains"].append(dict(self.point(), before=prev, after=value,
                                                    nor_yield_owners=dict(self.yields)))
        elif label == "reclaim" and prev != value:
            self.details["reclaim_changes"].append(dict(self.point(), before=prev, after=value,
                                                        pc=f"{self.m.cpu.reg(15):08X}",
                                                        nor_yield_owners=dict(self.yields)))

    def observe_case(self, uc, address, width, data):
        cpu = self.m.cpu
        if self.m.u32(TCB_CURRENT) != self.state["owner"] or not self.state["active"]:
            return
        if address == VALIDATION_RETURN and self.state["active"] == "end-of-body":
            # Named PUT passes SP+0x5C to the validator and tests the byte on return.
            # Use the caller's stack address, including the GUI task's low RAM stack.
            self.details["acceptance_byte"] = self.m.read(cpu.reg(13) + 0x5C, 1)[0]
        elif address in CHECKS:
            self.details["checks"].append(f"0x{address:08X}")
        elif address == DELETE:
            self.details["cleanup_file_ids"].append(cpu.reg(0))
        elif self.state["active"].startswith("early-") and cpu.reg(5) == FILESYSTEM_LOCK:
            # Original slow path links the waiter at mutex +4 before this scheduler call.
            self.details["contended"].append(dict(self.point(), call=self.state["active"]))

    def wait_after_quantum(self, name):
        now = perf_counter()
        if now - self.last_progress >= HEARTBEAT_SECONDS:
            emit(self.case.id, self.mode, json.dumps(dict(active=name, **self.point(now))))
            self.last_progress = now
        if self.smoke and self.m.pending is None and self.storage_progress()["nor_operations"] >= SMOKE_OPERATIONS:
            raise TimeLimit(name)
        super().wait_after_quantum(name)

    def invoke(self, name, address, *args, **kwargs):
        prior_count = len(self.state["calls"])
        index = self.cursor
        result = super().invoke(name, address, *args, **kwargs)
        if index >= prior_count:
            self.details["calls"][name] = self.point()
        return result

    def lookup(self, label, path):
        name, count = self.scratch, self.scratch + 0x90
        status, (raw,) = self.invoke(label, LOOKUP, name, count,
                                     writes=((name, path.encode("ascii") + b"\0"),), reads=((count, 4),))
        identifier = int.from_bytes(raw, "little")
        if status in LOOKUP_ABSENT and identifier == 0xFFFFFFFF:
            return None
        if status or identifier == 0xFFFFFFFF:
            raise ValueError(f"{label}: native lookup {status:#x} ID {identifier:#x} at {path}")
        return identifier

    def read_through_eof(self, label, path, payload):
        identifier = self.lookup(label + "-lookup", path)
        if identifier is None:
            raise ValueError(f"{label}: native lookup did not find {path}")
        name, handle_out = self.scratch, self.scratch + 0x80
        count, body = self.scratch + 0x90, self.scratch + 0x200
        (handle,) = self.checked(label + "-open", OPEN, name, handle_out, 1, FILE_MODE,
                                 reads=((handle_out, 1),))
        data = bytearray()
        try:
            for offset in range(0, len(payload), 512):
                size = min(512, len(payload) - offset)
                length, block = self.checked(f"{label}-read-{offset}", READ, handle[0], body, size, count,
                                             reads=((count, 4), (body, size)))
                if int.from_bytes(length, "little") != size:
                    break
                data.extend(block)
            (eof,) = self.checked(label + "-eof", READ, handle[0], body, 1, count, reads=((count, 4),))
        except (ValueError, RuntimeError):
            if self.state["active"] is None:
                self.checked(label + "-close-failed-read", CLOSE, handle[0])
            raise
        self.checked(label + "-close", CLOSE, handle[0])
        if eof != bytes(4) or data != payload:
            raise ValueError(f"{label}: native bytes or EOF differ for {path}")
        return identifier, digest(data)

    def send(self, wire):
        directory, _ = self.provider_target()
        handle, (status,) = self.provider_open(directory, len(wire))
        result = dict(open_status=status[0], open_handle=handle, body=[], completion_status=None)
        self.details["provider"] = result
        if status == b"\x20" and handle:
            for offset in range(0, len(wire), 64):
                chunk = wire[offset:offset + 64]
                code, (count, status) = self.provider_body(handle, offset, chunk)
                accepted = int.from_bytes(count, "little")
                result["body"].append(dict(offset=offset, offered=len(chunk), accepted=accepted,
                                           status=status[0], return_code=code))
                if code or accepted != len(chunk) or status != b"\x20":
                    result["first_refused_body"] = offset
                    break
            code, (status,) = self.invoke("end-of-body", PUT_CLOSE, PROVIDER, handle,
                                          reads=((PROVIDER + 4, 1),))
            result.update(completion_status=status[0], completion_return=code)
        self.mark("provider_returned")
        return result

    def drain_and_mark(self):
        self.drain("post-provider-drain")
        point = self.mark("idle")
        if (point["native_queue"], point["reclaim"]) != (0, 5):
            raise ValueError(f"Stock status returned idle outside queue 0 / reclaim 5: {point}")

    def source_payload(self):
        return case_payload(self.case, self.m.firmware.data, self.smoke)

    def run_case(self):
        case = self.case
        self.details.pop("blocked_call", None)
        payload = self.source_payload()
        wire = (case_payload(case, self.m.firmware.data, self.smoke, duplicate=True)
                if self.duplicate else payload)
        self.details.update(source_sha256=digest(payload), wire_sha256=digest(wire),
                            destination=case.destination)
        result = self.send(wire)
        status = result["open_status"] if result["completion_status"] is None else result["completion_status"]
        reject_duplicate = case.id == "C5"
        saved = status == 0x20 and result["completion_status"] == 0x20
        self.details["native_status"] = status
        events = self.state["native_events"]
        validator = [event for event in events if event["event"] == "close_validator"]
        moves = [event for event in events if event["event"] == "move"]
        inbox = "/UD/INBOX/" + case.filename
        absent = (inbox,) if saved or reject_duplicate else (inbox, case.destination)
        paths = (case.destination,) if saved or reject_duplicate else ()

        def verify(label):
            data = {}
            if paths:
                identifier, read_sha = self.read_through_eof(label, case.destination, payload)
                data.update(file_id=identifier, readback_sha256=read_sha)
            data["absent_lookups"] = {path: self.lookup(f"{label}-absent-{i}", path)
                                      for i, path in enumerate(absent)}
            if any(value is not None for value in data["absent_lookups"].values()):
                raise ValueError(f"{label}: unexpected surviving directory entry")
            return data

        if self.mode == "CACHED":
            try:
                self.details["early_readback"] = verify("early")
                self.mark("early_readback")
                if self.details["contended"]:
                    self.details["fallback"] = "Native filesystem mutex wait before early readback returned"
            except (ValueError, RuntimeError) as error:
                # Never jump out of a blocked native call. TimeLimit separately saves the active context.
                if self.state["active"] is not None:
                    raise
                self.details["fallback"] = str(error)
        if self.mode == "DURABLE" or self.details["fallback"]:
            self.drain_and_mark()
            final_read = verify("idle-reader")
            self.drain("post-read-drain")
        else:
            final_read = self.details["early_readback"]
        self.details.update(final_read)
        observed_mode = "CACHED"
        if self.mode == "DURABLE":
            committed_sha, records = committed_files(self.m, paths, payload, absent=absent)
            backing = self.m.flash.path
            if not backing.is_file():
                raise ValueError(f"Missing durable NOR backing {backing.name}")
            cold = NorFlash(self.m.firmware.data, backing, read_only=True)
            reopened = SimpleNamespace(firmware=self.m.firmware, flash=cold)
            if committed_files(reopened, paths, payload, absent=absent) != (committed_sha, records):
                raise ValueError("Cold NOR backing differs from the live committed directory")
            if paths and any(int.from_bytes(bytes.fromhex(row["file"])[8:12], "little")
                             != self.details["file_id"] for row in records.values()):
                raise ValueError("Cold NOR directory ID differs from the original reader")
            self.details.update(directory_records=records, committed_nor_sha256=committed_sha,
                                cold_directory_matches=True, cold_reload_equal=True if paths else None,
                                cold_backing=cold.path.name,
                                cold_nor_readback_sha256=digest(payload) if paths else None)
            observed_mode = "DURABLE"
        self.details["proof"] = observed_mode

        errors = []
        if result["open_status"] != (case.status if reject_duplicate else 0x20):
            errors.append("Named-open status differs from the predicted byte")
        if status != case.status:
            errors.append("provider status differs from the predicted byte")
        expected_close = None if reject_duplicate else int(case.status != 0x20)
        if result.get("completion_return") != expected_close:
            errors.append("End-of-Body return differs from the predicted native result")
        if result.get("first_refused_body") is not None:
            errors.append("A Body chunk was refused or short")
        if reject_duplicate:
            if result["open_handle"] or result["body"] or validator or moves or self.details["cleanup_file_ids"]:
                errors.append("Occupied-name rejection created, checked, moved, or deleted an object")
            if self.details.get("file_id") != self.duplicate:
                errors.append("Occupied-name rejection changed the original file ID")
            if self.mode == "DURABLE" and records[case.destination]["file"] != self.args.duplicate_record:
                errors.append("Occupied-name rejection changed the committed file record")
        else:
            if (len(validator) != 1 or validator[0]["operand"] != case.selector
                    or f"0x{case.check:08X}" not in self.details["checks"]):
                errors.append("Native validation selector or check differs")
            if case.id == "C6" and "0x03B0264E" not in self.details["checks"]:
                errors.append("Native Java suite check was not observed")
            if case.status == 0x20:
                category = DIRECTORIES[case.directory][0]
                if (len(moves) != 1 or moves[0]["operand"] != category
                        or moves[0]["file_id"] != self.details.get("file_id")
                        or (validator and validator[0]["file_id"] != self.details.get("file_id"))):
                    errors.append("Native Album move did not match the original-reader ID and category")
            elif moves or not validator or validator[0]["file_id"] not in self.details["cleanup_file_ids"]:
                errors.append("Native rejection did not delete the checked Inbox object")
            acceptance = self.details.get("acceptance_byte")
            if acceptance is None and self.args.recovery and saved and not errors:
                # The retained C2 passed the original byte==1 gate before moving.
                # The old observer did not capture the byte itself.
                acceptance = self.details["inferred_acceptance_byte"] = 1
            if acceptance != int(case.status == 0x20):
                errors.append("Native acceptance byte differs")
        if case.id != "C6" and (self.visits["java_archive"] or self.visits["java_notification"]):
            errors.append("An ordinary-file case entered a Java path")
        if not errors and self.mode == "DURABLE":
            self.m.write(PROVIDER, pack("<I", self.state["original_directory"]))
            self.m.cpu.restore(import_context(self.m.cpu, self.state["original"]))
            final = self.args.out / "finished.ppst"
            staging = final.with_name("finished.next.ppst")
            save_state(self.m, staging)
            replace_checkpoint(staging, final)
            atomic_json(final.with_suffix(".json"), {"profile": self.m.profile.snapshot()})
            self.details.update(finished_snapshot=final.name, finished_snapshot_sha256=digest(final.read_bytes()),
                                finished_profile_sha256=digest(final.with_suffix(".json").read_bytes()))
        return errors

    def receipt(self):
        state = "SMOKE" if self.smoke else "MATCH"
        errors = []
        try:
            errors = self.run_case()
            if errors and not self.smoke:
                state = "MISMATCH"
        except TimeLimit as error:
            state = "SMOKE CAP" if self.smoke else "CAPPED"
            self.details["blocked_call"] = str(error)
            self.checkpoint_now()
        except (ValueError, RuntimeError) as error:
            state = "MISMATCH"
            errors.append(str(error))
        provider = self.details["moments"].get("provider_returned")
        end = self.point()
        after_return = [row for row in self.details["queue_drains"]
                        if provider and row["wall_seconds"] >= provider["wall_seconds"]]
        for count in (1, 0):
            self.details["moments"][f"queue_{count}_after_provider"] = next(
                (row for row in after_return if row["after"] == count), None)
        reclaim_ranges = []
        collector_start = None
        for row in self.details["reclaim_changes"]:
            if row["after"] == 1 and row["before"] != 1:
                collector_start = row
            elif row["after"] == 3:
                reclaim_ranges.append(dict(start=row, end=None, collector_start=collector_start or row,
                                           collector_idle=None))
            elif row["before"] == 3 and reclaim_ranges:
                reclaim_ranges[-1]["end"] = row
            if row["after"] == 5:
                if reclaim_ranges and reclaim_ranges[-1]["collector_idle"] is None:
                    reclaim_ranges[-1]["collector_idle"] = row
                collector_start = None
        reclaimed = sum(item["collector_idle"]["nor_operations"] - item["collector_start"]["nor_operations"]
                        for item in reclaim_ranges if item["collector_idle"] is not None)
        complete_transfer = self.details["moments"].get("idle")
        if complete_transfer is None and provider and provider["native_queue"] == 0 and provider["reclaim"] == 5:
            complete_transfer = provider
        observed = complete_transfer["nor_operations"] - reclaimed if complete_transfer else None
        record = dict(**self.details, lineage="L3", requested_proof=self.mode, status=state, case=self.case.id,
                      smoke=self.smoke, errors=errors, checkpoint_sha256=self.state["inputs"]["snapshot"],
                      native_events=self.state["native_events"],
                      java_visits={key: self.visits[key] for key in ("java_archive", "java_notification")},
                      nor_yield_owners=dict(self.yields), reclaim_cycles=reclaim_ranges,
                      predicted_transfer_only_operations=self.args.prediction,
                      transfer_only_operations=observed, reclaim_operations=reclaimed,
                      total=end, policy=self.policy_receipt())
        atomic_json(self.args.out / "results.json", record)
        emit(self.case.id, self.mode, f"{state}, {end['nor_operations']} operations in {end['wall_seconds']} s")
        return 1 if state == "MISMATCH" else 2 if state == "CAPPED" else 0



def selected_cases(args):
    if getattr(args, "c2_c5", False):
        return BY_ID["C2"], BY_ID["C5"]
    options = {"C7": args.include_large, "C6": args.include_java, "C1": args.control}
    return tuple(case for case in CASES if options.get(case.id, True))


def mode_for(args, case):
    durable = getattr(args, "c2_c5", False) or args.mode == "durable"
    return "DURABLE" if durable or case.id in {"C2", "C7", *args.durable_cases} else "CACHED"


def case_forecast(layout, case, mode):
    if case.id == "C5":
        return dict(transfer_only=[0, 0], planned_operations=[0, 0], wall_seconds=[0, 15], reclaim_if_one=[0, 0])
    transfer = refit(layout, case.directory, case.size, cleanup=case.status != 0x20)
    if mode == "CACHED":
        # The two warm MIDI samples returned at the first queued-write handoff.
        expected = (1_200, 1_500)
        seconds = (120, 180)
    else:
        expected = tuple(value + reclaim for value, reclaim in zip(transfer, RECLAIM_FIT))
        seconds = tuple(round(value * .042) for value in expected)
    return dict(transfer_only=transfer, planned_operations=expected, wall_seconds=seconds,
                reclaim_if_one=RECLAIM_FIT)


def campaign_code_sha256():
    return digest(ENTRY.read_bytes() + Path(__file__).read_bytes()
                  + Path(__file__).with_name("storage_cost.py").read_bytes())


def retained_c2(source, config):
    with campaign_lock(source):
        if not (source / "receive-ledger.md").is_file():
            raise ValueError("C2 recovery requires a published source ledger")
        previous = read_json(source / "campaign.json")
        same_run = ("firmware_sha256", "checkpoint_sha256", "profile_sha256", "epoch_policy", "smoke")
        if any(previous[key] != config[key] for key in same_run):
            raise ValueError("Retained C2 used different firmware, checkpoint or timing")
        source_c2 = previous["cases"]["C2"]
        if source_c2["spec"] != asdict(BY_ID["C2"]) or source_c2["mode"] != "DURABLE":
            raise ValueError("Retained campaign has no full durable C2 case")

        case_dir = source / "C2"
        result = read_json(case_dir / "results.json")
        inbox = "/UD/INBOX/" + BY_ID["C2"].filename
        lookup_error = f"idle-reader-absent-0: native lookup 0x10003462 ID 0xffffffff at {inbox}"
        if result["status"] != "MISMATCH" or result["errors"] != [lookup_error]:
            raise ValueError("Retained C2 did not end at the known Inbox lookup check")
        journal_bytes = (case_dir / "checkpoint.json").read_bytes()
        journal = json.loads(journal_bytes)
        archived_sha = digest((case_dir / "checkpoint.ppst").read_bytes())
        close = next((call for call in journal["calls"] if call["name"] == "end-of-body"), None)
        phase = dict(case="C2", mode="DURABLE", smoke=False, revision=previous["revision"], duplicate_id=None)
        events = journal["native_events"]
        if (archived_sha != journal["checkpoint_sha"] or journal["inputs"]["phase_6a"] != phase
                or journal["inputs"]["snapshot"] != config["checkpoint_sha256"]
                or not close or (close["address"], close["return"], close["read"]) != (f"{PUT_CLOSE:08X}", 0, ["20"])
                or not (journal["active"] or "").startswith("post-provider-drain-")
                or events != result["native_events"]
                or [(event["event"], event["operand"]) for event in events] != [("close_validator", 43), ("move", 30)]
                or events[0]["file_id"] != events[1]["file_id"]
                or "0x03C3681C" not in journal["receive"]["checks"]):
            raise ValueError("Retained C2 checkpoint and journal do not record a completed provider move")
        return dict(source=str(source), revision=previous["revision"], code_sha256=previous["code_sha256"],
                    checkpoint_sha256=archived_sha, journal_sha256=digest(journal_bytes), active=journal["active"])


def stage_retained_c2(out, recovery):
    if out.is_symlink() or out.resolve() != out:
        raise ValueError(f"Unexpected linked case output {out}")
    if (out / "checkpoint.ppst").is_file():
        return
    source = Path(recovery["source"])
    # Publish the archive last so an incomplete copy can be staged again.
    with campaign_lock(source):
        retained = source / "C2"
        journal = (retained / "checkpoint.json").read_bytes()
        snapshot = (retained / "checkpoint.ppst").read_bytes()
        if (digest(journal), digest(snapshot)) != (recovery["journal_sha256"], recovery["checkpoint_sha256"]):
            raise ValueError("Retained C2 checkpoint changed after the recovery plan")
    out.mkdir(exist_ok=True)
    for filename, data in (("checkpoint.json", journal), ("checkpoint.ppst", snapshot)):
        target = out / filename
        staged = target.with_suffix(".seed" + target.suffix)
        staged.write_bytes(data)
        replace_checkpoint(staged, target)


def worker(args, config):
    case = BY_ID[args.worker]
    case_config = config["cases"][case.id]
    mode = case_config["mode"]
    out = args.out / case.id
    snapshot = args.snapshot
    duplicate = duplicate_record = None
    recovery = config.get("c2_recovery") if case.id == "C2" else None
    try:
        if campaign_code_sha256() != config["code_sha256"]:
            raise ValueError("The campaign scripts changed after the coordinator recorded the plan")
        if case.id == "C5":
            upstream = read_json(args.out / "C2" / "results.json")
            if (upstream["status"], upstream.get("proof"), upstream.get("cold_reload_equal")) != (
                    "MATCH", "DURABLE", True):
                raise ValueError("C5 requires the validated, durable C2 checkpoint")
            snapshot, duplicate = args.out / "C2" / "finished.ppst", upstream["file_id"]
            expected = upstream["finished_snapshot_sha256"], upstream["finished_profile_sha256"]
            duplicate_record = upstream["directory_records"][case.destination]["file"]
        else:
            expected = config["checkpoint_sha256"], config["profile_sha256"]
        actual = digest(snapshot.read_bytes()), digest(snapshot.with_suffix(".json").read_bytes())
        if expected != actual:
            raise ValueError("The case checkpoint or profile differs from its recorded SHA-256")
        options = SimpleNamespace(
            snapshot=snapshot, out=out, case="provider", directory=case.directory, fast_nor=False,
            omit_type=not case.control, epoch_policy="runtime-default", filename=case.filename,
            seconds=SMOKE_SECONDS if config["smoke"] else RUN_SECONDS, resume=args.resume,
            prediction=case_config["estimate"]["transfer_only"], recovery=recovery,
            duplicate_record=duplicate_record,
            identity={"phase_6a": {"case": case.id, "mode": mode, "smoke": config["smoke"],
                                   "revision": recovery["revision"] if recovery else config["revision"],
                                   "duplicate_id": duplicate}},
        )
        emit(case.id, mode, "Resuming checkpoint" if args.resume else "Starting from committed checkpoint")
        return Receive(options, case, mode, config["smoke"], duplicate).receipt()
    except (ValueError, OSError, RuntimeError) as error:
        atomic_json(out / "results.json", dict(lineage="L3", case=case.id, requested_proof=mode,
                                              status="MISMATCH", errors=[str(error)]))
        emit(case.id, mode, str(error))
        return 1


def existing_receipt(out):
    path = out / "results.json"
    return read_json(path) if path.is_file() else None


def dispatch(args, config, cases):
    """One coordinator owns the ledger; each case writes and closes its own receipts."""
    pending = iter(cases)
    scheduled = next(pending, None)
    active, receipts = {}, {}
    stopping = Event()

    def remember(case, record):
        receipts[case.id] = record
        emit(case.id, config["cases"][case.id]["mode"], record["status"])

    def launch(case, resume):
        out = args.out / case.id
        command = [sys.executable, "-u", str(ENTRY), "campaign", str(args.snapshot),
                   str(args.out), "--worker", case.id]
        if resume:
            command.append("--resume")
        with (out / "worker.log").open("ab") as log:
            child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
            while not stopping.is_set():
                try:
                    return child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
            child.terminate()
            return child.wait()

    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        try:
            while scheduled is not None or active:
                # C2 is submitted first. Only C5 depends on a previous result.
                while scheduled is not None and len(active) < args.jobs:
                    case = scheduled
                    out = args.out / case.id
                    if out.is_symlink() or out.resolve() != out:
                        raise ValueError(f"Unexpected linked case output {out}")
                    previous = existing_receipt(out) if args.resume else None
                    if previous and previous["status"] not in {"CAPPED", "SMOKE CAP", "BLOCKED"}:
                        remember(case, previous)
                    elif case.id == "C5" and "C2" not in receipts:
                        break
                    elif case.id == "C5" and receipts["C2"].get("status") != "MATCH":
                        out.mkdir(exist_ok=True)
                        record = dict(lineage="L3", case=case.id, requested_proof=config["cases"][case.id]["mode"],
                                      status="BLOCKED", errors=["C2 has no matching durable checkpoint"])
                        atomic_json(out / "results.json", record)
                        remember(case, record)
                    else:
                        out.mkdir(exist_ok=True)
                        seeded = case.id == "C2" and "c2_recovery" in config
                        resume = (args.resume or seeded) and (out / "checkpoint.ppst").is_file()
                        previous_path = out / "results.json"
                        previous_stamp = previous_path.stat().st_mtime_ns if previous else None
                        active[executor.submit(launch, case, resume)] = (case, previous_stamp)
                        emit(case.id, config["cases"][case.id]["mode"], f"{'Resume' if resume else 'Start'} · {out}")
                    scheduled = next(pending, None)
                if active:
                    done, _ = wait(active, timeout=HEARTBEAT_SECONDS, return_when=FIRST_COMPLETED)
                    if not done:
                        for case, _ in active.values():
                            emit(case.id, config["cases"][case.id]["mode"], "Running · see worker.log for native progress")
                    for future in done:
                        case, previous_stamp = active.pop(future)
                        code = future.result()
                        # The child has exited. Windows never has to replace a receipt this coordinator is reading.
                        out = args.out / case.id
                        record = existing_receipt(out)
                        if not record or (out / "results.json").stat().st_mtime_ns == previous_stamp:
                            if record:
                                atomic_json(out / "previous-results.json", record)
                            record = dict(lineage="L3", case=case.id, requested_proof=config["cases"][case.id]["mode"],
                                          status="MISMATCH", errors=[f"Worker exit {code} without a new result"])
                            atomic_json(out / "results.json", record)
                        remember(case, record)
        finally:
            stopping.set()
    return receipts


def hexadecimal(value):
    return f"0x{value:X}" if value is not None else "—"


def ledger(args, config, cases, records):
    modes = "CACHED / DURABLE"
    lines = [
        f"# L3 {modes} · Phase 6A receive ledger",
        "",
        f"- L3 {modes} · Firmware SHA-256 `{config['firmware_sha256']}`",
        f"- L3 {modes} · Finished CTL.MID checkpoint SHA-256 `{config['checkpoint_sha256']}`",
        f"- L3 {modes} · Revision `{config['revision']}` · stock NOR timing · 2,000 instructions / 4 ticks",
        f"- L3 {modes} · {'Smoke data and caps' if config['smoke'] else 'Full declared case data'}. "
        "Transfer estimates exclude reclamation. A dash marks an unobserved field.",
        "",
        "| Case | File · directory | Prediction · transfer ops | Open / end | Selector · check · acceptance | "
        "Move / delete | Final path · file ID | SHA-256 | Proof | Cold equals | Return / total ops | "
        "Reclaim cycles | Java archive / notice | Wall s | Result |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in cases:
        record = records[case.id]
        provider = record.get("provider", {})
        total = record.get("total", {})
        returned = record.get("moments", {}).get("provider_returned", {})
        observed = record.get("transfer_only_operations")
        low, high = config["cases"][case.id]["estimate"]["transfer_only"]
        read_sha, source_sha = record.get("readback_sha256"), record.get("source_sha256")
        matched = "match" if read_sha and read_sha == source_sha else "—"
        verified = record.get("proof", "—")
        pending_mode = record["requested_proof"]
        events = record.get("native_events", [])
        validator = next((event for event in events if event["event"] == "close_validator"), {})
        check = " / ".join(record.get("checks", [])) or "—"
        moves = "moved" if any(event["event"] == "move" for event in events) else (
            "deleted" if record.get("cleanup_file_ids") else "—")
        file_id = record.get("file_id", validator.get("file_id"))
        java = record.get("java_visits", {})
        cold = ("yes" if record.get("cold_reload_equal") else
                "absent on cold NOR" if record.get("cold_directory_matches") else "—")
        acceptance = record.get("acceptance_byte", "—")
        if "inferred_acceptance_byte" in record:
            acceptance = f"{record['inferred_acceptance_byte']} (inferred)"
        columns = (
            f"L3 {pending_mode} {case.id}", f"{case.filename} · {case.directory}",
            f"{hexadecimal(case.status)} · {low:,}–{high:,} / {observed if observed is not None else '—'}",
            f"{hexadecimal(provider.get('open_status'))} / {hexadecimal(provider.get('completion_status'))}",
            f"{validator.get('operand', '—')} · {check} · {acceptance}",
            moves, f"{case.destination if read_sha else '—'} · {hexadecimal(file_id)}", matched,
            verified, cold, f"{returned.get('nor_operations', '—')} / {total.get('nor_operations', '—')}",
            str(len(record["reclaim_cycles"])) if "reclaim_cycles" in record else "—",
            f"{java.get('java_archive', '—')} / {java.get('java_notification', '—')}",
            str(total.get("wall_seconds", "—")), record["status"],
        )
        lines.append("| " + " | ".join(columns) + " |")
    notes = []
    for case in cases:
        row = records[case.id]
        details = " ".join(str(note).replace("\n", " ") for note in row.get("errors", []))
        if row.get("fallback"):
            details += " Early readback fallback: " + row["fallback"]
        if row.get("blocked_call"):
            details += " Capped at " + row["blocked_call"]
        if details:
            notes.append(f"- L3 {row['requested_proof']} {case.id} · {details.strip()}")
    lines += ["", "## L3 CACHED / DURABLE · Unexpected or incomplete observations", "",
              *(notes or ["- L3 CACHED / DURABLE · None recorded."]), "",
              "## L3 CACHED / DURABLE · Receipts to keep", "",
              "- L3 CACHED / DURABLE · Keep campaign.json and each results.json and worker.log.",
              "- L3 CACHED / DURABLE · Keep checkpoint.ppst and checkpoint.json for resumable cases. "
              "Keep finished.ppst, its profile, and the cold NOR backing for durable cases."]
    if recovery := config.get("c2_recovery"):
        lines.insert(5, f"- L3 DURABLE · C2 resumed the retained {recovery['revision']} checkpoint "
                        f"`{recovery['checkpoint_sha256']}`.")
    target = args.out / "receive-ledger.md"
    temp = target.with_suffix(".next.md")
    temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    replace_checkpoint(temp, target)


def main(argv=None):
    parser = argparse.ArgumentParser(prog=f"{ENTRY.name} campaign", description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Finished CTL.MID checkpoint with its sibling profile JSON")
    parser.add_argument("out", type=Path, help="Separate artifact directory")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--plan", action="store_true", help="Read the checkpoint and print the plan")
    action.add_argument("--smoke", action="store_true", help="Use 16-byte Body fixtures and low caps")
    action.add_argument("--run", action="store_true", help="Use the full declared inputs")
    parser.add_argument("--mode", choices=("quick", "durable"), default="quick")
    parser.add_argument("--durable-cases", default="", type=lambda text: tuple(filter(None, text.split(","))))
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--c2-c5", action="store_true", help="Run only C2 and dependent C5, both durable")
    parser.add_argument("--recover-c2", type=Path, help="Seed C2 from the retained Phase 6A campaign directory")
    for flag in ("include-large", "include-java", "control"):
        parser.add_argument("--" + flag, action="store_true")
    parser.add_argument("--worker", choices=BY_ID, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.jobs < 1 or set(args.durable_cases) - BY_ID.keys():
        parser.error("Use a positive job count and known IDs in --durable-cases")
    if args.resume and not (args.smoke or args.run or args.worker):
        parser.error("--resume requires --smoke or --run")
    if args.c2_c5 and (args.include_large or args.include_java or args.control):
        parser.error("--c2-c5 selects only C2 and C5")
    if args.recover_c2 and (not args.c2_c5 or args.smoke):
        parser.error("--recover-c2 requires a full --c2-c5 plan or run")
    args.snapshot = args.snapshot.resolve()
    args.out = args.out.resolve()
    if args.recover_c2:
        args.recover_c2 = args.recover_c2.resolve()
        if args.out.is_relative_to(args.recover_c2) or args.recover_c2.is_relative_to(args.out):
            parser.error("Use a separate output directory for C2 recovery")
    config_path = args.out / "campaign.json"
    if args.worker:
        return worker(args, read_json(config_path))
    firmware = Path(os.environ["OT756_FIRMWARE"]).read_bytes()
    validate_image(firmware)
    profile = args.snapshot.with_suffix(".json")
    layout = checkpoint_estimates(firmware, args.snapshot)
    cases = selected_cases(args)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    source_changes = subprocess.check_output(["git", "diff", "HEAD", "--", "scripts", "src"], cwd=REPO)
    if source_changes:
        revision += " + local changes"
    config = dict(firmware_sha256=sha256(firmware).hexdigest(), checkpoint_sha256=digest(args.snapshot.read_bytes()),
                  profile_sha256=digest(profile.read_bytes()), epoch_policy="runtime-default",
                  revision=revision, code_sha256=campaign_code_sha256(),
                  smoke=args.smoke, ordered_cases=[case.id for case in cases],
                  cases={case.id: dict(spec=asdict(case), mode=mode_for(args, case),
                                       estimate=case_forecast(layout, case, mode_for(args, case))) for case in cases})
    if args.recover_c2:
        if args.resume:
            recovery = read_json(config_path).get("c2_recovery")
            if not recovery or recovery["source"] != str(args.recover_c2):
                raise ValueError("The retained C2 directory differs from the existing recovery")
        else:
            recovery = retained_c2(args.recover_c2, config)
        config["c2_recovery"] = recovery
    if not (args.smoke or args.run):
        if args.recover_c2:
            emit("C2", "DURABLE", f"Resume {recovery['checkpoint_sha256']} at {recovery['active']} "
                                  "from the retained campaign")
        emit("PLAN", mode_for(args, cases[0]), f"Checkpoint {config['checkpoint_sha256']} · {revision}")
        for case in cases:
            mode = mode_for(args, case)
            estimate = config["cases"][case.id]["estimate"]
            if case.id == "C2" and args.recover_c2:
                emit("C2", mode, "Verify the saved receive and publish its finished state")
                continue
            dependency = " · starts from durable C2" if case.id == "C5" else ""
            emit(case.id, mode, f"{case.filename} → {case.directory}{dependency} · "
                 f"{hexadecimal(case.status)} · {estimate['planned_operations']} operations "
                 f"in {estimate['wall_seconds']} s · transfer {estimate['transfer_only']} · "
                 f"one reclaim pass {estimate['reclaim_if_one']} · "
                 f"allow 384 MiB disk/case and 512 MiB RAM/job ({args.jobs} jobs)")
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    with campaign_lock(args.out):
        if args.resume:
            if json.loads(json.dumps(config)) != read_json(config_path):
                raise ValueError("The campaign source, cases, or schedules differ from the existing receipt")
        elif config_path.exists() or any((args.out / case.id).exists() for case in cases):
            raise ValueError("Use a new artifact directory or --resume")
        else:
            atomic_json(config_path, config)
        if args.recover_c2:
            stage_retained_c2(args.out / "C2", config["c2_recovery"])
        records = dispatch(args, config, cases)
        ledger(args, config, cases, records)
    if any(record["status"] == "MISMATCH" for record in records.values()):
        return 1
    return 2 if not args.smoke and any(record["status"] != "MATCH" for record in records.values()) else 0
