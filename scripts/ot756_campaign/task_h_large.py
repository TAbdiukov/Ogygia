"""Compare the L3 typed GulosTale import with the retained Phase 6A C7 receive."""

import argparse
import os
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE

from audit_ot756_document_import import WATCH, cold_document, read_c7
from audit_ot756_provider_receive import RECLAIM, digest, replace_checkpoint
from ot756 import file_transfer, state
from ot756.firmware import validate_image
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756_campaign.receive_campaign import (
    BY_ID, HEARTBEAT_SECONDS, atomic_json, case_payload, emit, read_json, seed_durable_backing,
)
from ot756_campaign.receipts import campaign_lock
from ot756_campaign.settle_and_compare import load_bank, queue_state, volume_inventory
from ot756_campaign.storage_cost import snapshot_bank
from ot756_guest_save_receipt import check_guest_save_receipt
from phoneemu.errors import Trap
from phoneemu.savestates import StateGraph, load_state, save_state


OUTSIDE_PREDICTION = 62_000
COLLECTION_PREDICTION = (1, 2)
HOST_FIELDS = ("active", "requested", "_display_request", "_irq_exit", "_sequence")


class BridgeState:
    def __init__(self, transfer):
        for key in HOST_FIELDS:
            setattr(self, key, getattr(transfer, key) if transfer else None)


def bridge_graph():
    graph = StateGraph(state)
    graph.classes["audit.BridgeState"] = BridgeState
    graph.names[BridgeState] = "audit.BridgeState"
    return graph


def save_bridge(transfer, path):
    """Pair the machine archive with the normally unsaved host transfer state."""
    machine = transfer.machine
    if transfer._handoff is not None or machine.pending is not None:
        raise ValueError("Wait for the bridge to leave its native handoff")
    graph = bridge_graph()
    graph.cpu = machine.cpu
    root = graph.encode(BridgeState(transfer))
    # The desktop guard protects plain .ppst files with no host continuation.
    # This audit saves both halves and restores ownership before the next epoch.
    owner = file_transfer._owners.pop(machine)
    borrowed = file_transfer._borrowed.pop(machine, None)
    try:
        save_state(machine, path)
    finally:
        file_transfer._owners[machine] = owner
        if borrowed:
            file_transfer._borrowed[machine] = borrowed
    return dict(root=root, nodes=graph.nodes, blobs={key: buf.hex() for key, buf in graph.blobs.items()})


def restore_bridge(transfer, host_state, payload):
    machine = transfer.machine
    root, *children = host_state["nodes"]
    if (host_state["root"] != {"ref": 0} or root["cls"] != "audit.BridgeState"
            or root["attrs"].keys() != set(HOST_FIELDS)
            or any(node["kind"] not in ("dict", "list", "tuple") for node in children)):
        raise ValueError("Unexpected object in the bridge journal")
    holder = BridgeState(None)
    holder.cpu = machine.cpu
    blobs = {key: bytes.fromhex(buf) for key, buf in host_state["blobs"].items()}
    saved = bridge_graph().restore(holder, host_state, blobs)
    if not saved.requested or saved.requested["payload"] != payload or saved.requested["media"] != 37:
        raise ValueError("Bridge journal does not describe the selected XHTML request")
    for key in HOST_FIELDS:
        setattr(transfer, key, getattr(saved, key))
    transfer._code()
    transfer.hook = machine.uc.hook_add(UC_HOOK_CODE, transfer._boundary,
                                        begin=file_transfer.BOUNDARY, end=file_transfer.BOUNDARY)
    if transfer.active is not None:
        file_transfer._borrowed[machine] = True
        transfer.guard_hook = machine.uc.hook_add(UC_HOOK_CODE, transfer._guard)


def collection_windows(changes, total):
    """Count completed collector passes on the same phase 1-to-5 basis as C7."""
    windows, start, copied, position, phase = [], None, False, 0, 5
    for before, after, operations in changes:
        if before != phase or not position <= operations <= total:
            raise ValueError("Incomplete or out-of-order reclaim observations")
        phase, position = after, operations
        if after == 1:
            start, copied = operations, False
        elif after == 3:
            if start is None:
                raise ValueError("Missing collector start before phase 3")
            copied = True
        elif after == 5:
            if copied:
                windows.append(dict(start=start, idle=operations, operations=operations - start))
            start, copied = None, False
    if phase != 5:
        raise ValueError("Collector was still active at the final drain")
    return windows


def c7_reference(args, firmware, seed):
    comparison = read_c7(args.c7_receipt, args.c7_backing, firmware, seed)
    row = read_json(args.c7_receipt)
    policy = row["policy"]
    if (policy["epoch_selection"], policy["epoch_policy"], policy["instructions_per_epoch"],
            policy["ticks_per_epoch"]) != ("runtime-default", "instruction-budget", 2000, 4):
        raise ValueError("C7 must use the stock L3 scheduler")
    total = comparison["nor_operations"]
    changes = [(r["before"], r["after"], r["nor_operations"]) for r in row["reclaim_changes"]]
    windows = collection_windows(changes, total)
    reclaim = sum(window["operations"] for window in windows)
    if (reclaim != comparison["reclaim_operations"] or total - reclaim != comparison["transfer_only_operations"]):
        raise ValueError("C7 operation totals disagree with its collector trace")
    return dict(**comparison, collection_windows=windows, seconds=row["total"]["wall_seconds"],
                receipt_sha256=digest(args.c7_receipt.read_bytes()), backing_sha256=digest(args.c7_backing.read_bytes()))


def publish_comparison(out, finished, firmware, case, payload, comparison, identity):
    """Verify the two cold files and calculate the comparison without guest execution."""
    if finished["identity"] != identity:
        raise ValueError("Completed H3 evidence belongs to different inputs")
    backing = out / finished["cold_backing"]
    if backing.parent != out or backing.resolve().parent != out.resolve():
        raise ValueError("The H3 backing must be inside the case output")
    if digest(backing.read_bytes()) != finished["cold_backing_sha256"]:
        raise ValueError("The final H3 backing differs from its completion receipt")
    receipt = finished["native_receipt"]
    if receipt is None:
        raise ValueError("The bridge stopped without a native transfer receipt")
    check_guest_save_receipt(receipt, size=len(payload), sha256=digest(payload))
    drains = receipt["native_flush_history"]
    if (len(drains) != 2 or any("finished" not in row or not row["busy"].get("0", row["busy"].get(0, 0))
                                for row in drains)
            or any(finished["visits"].values()) or finished["storage"] != [0, 5]):
        raise ValueError("Expected two idle drains, a settled queue and zero provider or Java visits")
    cold, files = cold_document(load_bank(firmware, backing), case.destination, payload)
    same_class = not bool((cold["id"] ^ comparison["file_id"]) & 0x80000000)
    if (receipt["path"] != case.destination or cold["id"] != receipt["file_id"] or not same_class
            or cold["sha256"] != comparison["sha256"] or "/UD/INBOX/" + case.filename in files):
        raise ValueError("Cold XHTML bytes, path, ID class or Inbox differs from the expected result")

    total = finished["nor_operations"]
    windows = collection_windows(finished["changes"], total)
    cycles = [window["operations"] for window in windows]
    reclaimed = sum(cycles)
    outside = total - reclaimed
    c7_outside = comparison["transfer_only_operations"]
    delta = dict(total=total - comparison["nor_operations"], collection=reclaimed - comparison["reclaim_operations"],
                 outside_collection=outside - c7_outside)
    forecast = dict(outside_collection=OUTSIDE_PREDICTION, collection_passes=COLLECTION_PREDICTION,
                    outside_delta=outside - OUTSIDE_PREDICTION,
                    collection_passes_match=len(cycles) in COLLECTION_PREDICTION)
    direct_record, provider_record = (bytes.fromhex(row["record"]) for row in (cold, comparison))
    differences = [i for i, (left, right) in enumerate(zip(direct_record, provider_record, strict=True))
                   if left != right]
    result = dict(lineage="L3", case="H3", status="MATCH", path=case.destination, bytes=len(payload),
                  file_id=cold["id"], file_id_class_matches=same_class,
                  file_id_equal=cold["id"] == comparison["file_id"],
                  source_sha256=digest(payload), cold_sha256=cold["sha256"], cold_backing=backing.name,
                  direct_directory_record=cold["record"], record_changed_offsets=differences,
                  nor_operations=total, reclaim_operations=reclaimed, collection=cycles,
                  collection_windows=windows, outside_collection=outside, comparison=comparison,
                  delta_h3_minus_c7=delta, prediction=forecast, visits=finished["visits"],
                  native_receipt=receipt, seconds=finished["seconds"],
                  starting_checkpoint=identity["checkpoint"], cold_backing_sha256=finished["cold_backing_sha256"])
    c7_cycles = [row["operations"] for row in comparison["collection_windows"]]
    markdown = "\n".join([
        "# L3 GulosTale receive comparison", "",
        f"Both cold files contain all {len(payload):,} bytes at `{case.destination}`.",
        f"SHA-256 `{cold['sha256']}`.", "",
        "| L3 route | Total NOR operations | In collection | Outside collection | Collection passes | File ID | Wall s |",
        "| --- | ---: | ---: | ---: | --- | --- | ---: |",
        f"| C7 named PUT | {comparison['nor_operations']:,} | {comparison['reclaim_operations']:,} | "
        f"{c7_outside:,} | {', '.join(f'{n:,}' for n in c7_cycles) or 'none'} | "
        f"`0x{comparison['file_id']:08X}` | {comparison['seconds']:.3f} |",
        f"| H3 direct bridge | {total:,} | {reclaimed:,} | {outside:,} | "
        f"{', '.join(f'{n:,}' for n in cycles) or 'none'} | `0x{cold['id']:08X}` | {finished['seconds']:.3f} |",
        f"| H3 minus C7 | {delta['total']:+,} | {delta['collection']:+,} | {delta['outside_collection']:+,} | | | |",
        "", f"H3 finished {forecast['outside_delta']:+,} operations from the 62,000 estimate outside collection.",
        f"The bridge completed {len(cycles)} collection passes. The forecast was one or two.",
        "The two files share the native file-ID class. H3 passed both native drains and EOF verification.",
        "H3 recorded zero monitored provider and Java visits.", "",
    ])
    staged = out / "comparison.next.md"
    staged.write_text(markdown, encoding="utf-8")
    replace_checkpoint(staged, out / "comparison.md")
    atomic_json(out / "results.json", result)
    emit("H3", "DURABLE", f"MATCH, {total:,} NOR operations, {outside:,} outside collection "
         f"({delta['outside_collection']:+,} versus C7). See {out / 'comparison.md'}.")
    return 0


def run(args, firmware, case, payload, identity, profile):
    journal_path = args.out / "checkpoint.json"
    if args.resume:
        journal = read_json(journal_path)
        if journal["identity"] != identity:
            raise ValueError("Inputs differ from the bridge journal")
        snapshot = args.out / journal["snapshot"]
        if (journal["snapshot"] not in ("bridge-0.ppst", "bridge-1.ppst")
                or snapshot.resolve().parent != args.out.resolve()
                or digest(snapshot.read_bytes()) != journal["sha256"]):
            raise ValueError("Bridge checkpoint differs from its journal")
        segment = journal["segment"] + 1
    else:
        journal = dict(identity=identity, visits=dict.fromkeys(WATCH, 0), changes=[], seconds=0)
        snapshot, segment = args.snapshot, 0

    backing = args.out / f"bridge-{segment}.nv"
    # Use a fresh backing even after a host stop between two journal writes.
    while backing.exists():
        segment += 1
        backing = args.out / f"bridge-{segment}.nv"
    shell = OT756Machine(args.firmware, profile, output=args.out, nvram=backing,
                         sim_inserted=True, audio_config={"enabled": False})
    try:
        machine = load_state(shell, snapshot)
    finally:
        state.dispose(shell)

    transfer = None
    try:
        if not args.resume and (queue_state(machine) != (0, 5) or machine.flash.pending is not None):
            raise ValueError("H3 requires a settled checkpoint with an empty native queue")
        seed_durable_backing(machine.flash)
        journal.setdefault("first_nor", machine.flash.completed_operations)
        first = journal["first_nor"]
        transfer = file_transfer.NativeFileTransfer(machine)
        if args.resume:
            restore_bridge(transfer, journal.pop("host"), payload)
        else:
            source = args.out / "source.jar"
            source.write_bytes(payload)
            transfer.request(source, document_name=case.filename)
        visits, changes = journal["visits"], journal["changes"]
        for name, address in WATCH.items():
            def observe(_uc, _address, _width, _data, name=name):
                visits[name] += 1
            machine.uc.hook_add(UC_HOOK_CODE, observe, begin=address, end=address)

        def observe_collection(_uc, _access, address, width, value, _data):
            previous = int.from_bytes(machine.read(address, width), "little")
            if previous != value:
                changes.append((previous, value, machine.flash.completed_operations - first))

        machine.uc.hook_add(UC_HOOK_MEM_WRITE, observe_collection, begin=RECLAIM, end=RECLAIM)
        started = heartbeat = saved_at = perf_counter()
        wall_before = journal["seconds"]
        slot = 0 if snapshot.name != "bridge-0.ppst" else 1

        def checkpoint(now):
            nonlocal slot, saved_at
            target = args.out / f"bridge-{slot}.ppst"
            host = save_bridge(transfer, target)
            journal.update(snapshot=target.name, segment=segment, sha256=digest(target.read_bytes()),
                           host=host, seconds=wall_before + now - started)
            atomic_json(journal_path, journal)
            slot ^= 1
            saved_at = perf_counter()

        emit("H3", "DURABLE", "Resuming bridge" if args.resume else "Starting the typed bridge")
        if not args.resume:
            checkpoint(started)
        while transfer.busy:
            result = transfer.after_run(machine.run(1))
            if result != "budget_exhausted":
                raise RuntimeError(f"Native bridge stopped with {result}")
            now = perf_counter()
            if now - heartbeat >= HEARTBEAT_SECONDS:
                progress = transfer.progress
                queue, reclaim = queue_state(machine)
                emit("H3", "DURABLE", f"{progress['stage']}, {progress['accepted']:,}/{len(payload):,} accepted, "
                     f"{progress['verified']:,} verified, {machine.flash.completed_operations - first:,} NOR operations, "
                     f"queue {queue}, reclaim {reclaim}, {wall_before + now - started:.1f} s")
                heartbeat = now
            capped = now - started >= args.seconds
            if transfer.busy and machine.pending is None and (now - saved_at >= HEARTBEAT_SECONDS or capped):
                checkpoint(now)
                if capped:
                    emit("H3", "DURABLE", "CAPPED with a bridge checkpoint. Continue with --resume.")
                    return 2
            if transfer.busy and now - started >= args.seconds + 5:
                raise RuntimeError("Wall cap expired during a native handoff. Resume from the last saved checkpoint.")

        # Store the native endpoint first so report generation can be retried
        # without replaying the final bridge segment.
        total = machine.flash.completed_operations - first
        if machine.flash.pending is not None:
            raise ValueError("The bridge finished with a pending NOR operation")
        completed = dict(identity=identity, native_receipt=transfer.last_result, visits=visits,
                         cold_backing=backing.name, cold_backing_sha256=digest(backing.read_bytes()),
                         storage=list(queue_state(machine)), changes=changes, nor_operations=total,
                         seconds=wall_before + perf_counter() - started)
        atomic_json(args.out / "completed.json", completed)
        return None
    finally:
        if transfer is not None:
            transfer.close()
        state.dispose(machine)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Finished L3 CTL.MID checkpoint and sibling profile")
    parser.add_argument("c7_receipt", type=Path)
    parser.add_argument("c7_backing", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    parser.add_argument("--seconds", type=int, default=7200)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--plan", action="store_true")
    modes.add_argument("--run", action="store_true")
    modes.add_argument("--resume", action="store_true")
    modes.add_argument("--compare", action="store_true", help="Rebuild the comparison offline after H3 completes")
    args = parser.parse_args()
    if args.firmware is None or args.seconds < 1:
        parser.error("Provide OT756_FIRMWARE and a positive wall budget")
    inputs = (args.firmware, args.snapshot, args.snapshot.with_suffix(".json"), args.c7_receipt, args.c7_backing)
    if any(path.resolve().is_relative_to(args.out.resolve()) for path in inputs):
        parser.error("Keep external inputs outside the case output")
    firmware = args.firmware.read_bytes()
    validate_image(firmware)
    case = BY_ID["C7"]
    payload = case_payload(case, firmware, smoke=False)
    seed = digest(args.snapshot.read_bytes())
    profile = OT756Profile(**read_json(args.snapshot.with_suffix(".json"))["profile"])
    if (profile.virtual_epoch_policy, profile.quantum, profile.counter_ticks_per_opportunity, profile.fast_nor) != (
            "instruction-budget", 2000, 4, False):
        parser.error("H3 requires the finished L3 checkpoint and its stock profile")
    _, starting = volume_inventory(snapshot_bank(firmware, args.snapshot))
    if any(path in starting["files"] for path in (case.destination, "/UD/INBOX/" + case.filename)):
        parser.error("The H3 starting checkpoint already has an XHTML entry at the chosen destination or Inbox")
    comparison = c7_reference(args, firmware, seed)
    identity = dict(firmware=digest(firmware), payload=digest(payload), checkpoint=seed,
                    profile=digest(args.snapshot.with_suffix(".json").read_bytes()), comparison=comparison,
                    script=digest(Path(__file__).read_bytes()),
                    bridge=digest(Path(file_transfer.__file__).read_bytes()))
    if args.plan:
        emit("H3", "PLAN", f"{case.destination}, {len(payload):,} bytes, SHA-256 {digest(payload)}")
        emit("H3", "PLAN", f"C7 cold file matched. C7 used {comparison['nor_operations']:,} NOR operations, "
             f"{comparison['reclaim_operations']:,} in collection and "
             f"{comparison['transfer_only_operations']:,} outside collection.")
        emit("H3", "PLAN", f"Checkpoint {seed}. H3 predicts {OUTSIDE_PREDICTION:,} outside collection "
             f"and one or two collection passes. Wall budget {args.seconds:,} s per segment.")
        return 0
    if args.run:
        args.out.mkdir(parents=True, exist_ok=False)
    elif not args.out.is_dir():
        parser.error("Resume and offline comparison require the existing H3 output directory")
    with campaign_lock(args.out):
        finished = args.out / "completed.json"
        try:
            if not finished.is_file():
                if args.compare:
                    raise ValueError("H3 has no completed native receipt. Finish the bridge run first.")
                status = run(args, firmware, case, payload, identity, profile)
                if status is not None:
                    return status
            return publish_comparison(args.out, read_json(finished), firmware, case, payload, comparison, identity)
        except (OSError, RuntimeError, Trap, ValueError) as error:
            emit("H3", "FAILED", str(error))
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
