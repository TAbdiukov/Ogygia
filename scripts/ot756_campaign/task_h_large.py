"""Run optional L3 H3 using the actual host bridge and the Phase 6A C7 fixture."""

import argparse
from time import perf_counter
from pathlib import Path
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE

from audit_ot756_document_import import WATCH, cold_document, read_c7
from audit_ot756_provider_receive import RECLAIM, digest
from ot756 import file_transfer, state
from ot756.firmware import validate_image
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756_campaign.receive_campaign import (
    BY_ID, atomic_json, case_payload, emit, read_json, seed_durable_backing,
)
from ot756_campaign.receipts import campaign_lock
from ot756_campaign.settle_and_compare import load_bank
from ot756_guest_save_receipt import check_guest_save_receipt
from phoneemu.savestates import StateGraph, load_state, save_state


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


def run(args, firmware, case, payload, comparison, identity):
    journal_path = args.out / "checkpoint.json"
    if args.resume:
        journal = read_json(journal_path)
        if journal["identity"] != identity:
            raise ValueError("Inputs differ from the bridge journal")
        snapshot = args.out / journal["snapshot"]
        if snapshot.name not in ("bridge-0.ppst", "bridge-1.ppst") or digest(snapshot.read_bytes()) != journal["sha256"]:
            raise ValueError("Bridge checkpoint differs from its journal")
        segment = journal["segment"] + 1
    else:
        journal = dict(identity=identity, visits=dict.fromkeys(WATCH, 0), changes=[], seconds=0)
        snapshot, segment = args.snapshot, 0

    profile = OT756Profile(**read_json(args.snapshot.with_suffix(".json"))["profile"])
    if (profile.virtual_epoch_policy, profile.quantum, profile.counter_ticks_per_opportunity, profile.fast_nor) != (
            "instruction-budget", 2000, 4, False):
        raise ValueError("H3 requires the finished L3 checkpoint and its stock profile")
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
        while transfer.busy:
            result = transfer.after_run(machine.run(1))
            if result != "budget_exhausted":
                raise RuntimeError(f"Native bridge stopped with {result}")
            now = perf_counter()
            if now - heartbeat >= 60:
                emit("H3", "DURABLE", f"{transfer.progress['stage']}, "
                     f"{machine.flash.completed_operations - first} operations at {wall_before + now - started:.1f} s")
                heartbeat = now
            if transfer.busy and machine.pending is None and (now - saved_at >= 60 or now - started >= args.seconds):
                checkpoint(now)
                if now - started >= args.seconds:
                    emit("H3", "DURABLE", "CAPPED with a bridge checkpoint. Continue with --resume.")
                    return 2

        receipt = transfer.last_result
        check_guest_save_receipt(receipt, size=len(payload), sha256=digest(payload))
        cold, files = cold_document(load_bank(firmware, backing), case.destination, payload)
        if any(visits.values()) or len(receipt["native_flush_history"]) != 2:
            raise ValueError("Unexpected provider/Java visits or missing native drain")
        if (receipt["path"] != case.destination or cold["id"] != receipt["file_id"]
                or (cold["id"] ^ comparison["file_id"]) & 0x80000000
                or "/UD/INBOX/" + case.filename in files):
            raise ValueError("Cold XHTML path, ID class or Inbox differs from the expected result")
        cycles, start = [], None
        for _, phase, operations in changes:
            if phase == 1 and start is None:
                start = operations
            if phase == 5 and start is not None:
                cycles.append(operations - start)
                start = None
        total = machine.flash.completed_operations - first
        result = dict(lineage="L3", case="H3", status="MATCH", path=case.destination, file_id=cold["id"],
                      source_sha256=digest(payload), cold_sha256=cold["sha256"], cold_backing=backing.name,
                      nor_operations=total, reclaim_operations=sum(cycles), collection=cycles,
                      outside_collection=total - sum(cycles), comparison=comparison,
                      visits=visits, native_receipt=receipt, seconds=wall_before + perf_counter() - started)
        atomic_json(args.out / "results.json", result)
        emit("H3", "DURABLE", f"MATCH, {total} operations ({sum(cycles)} in collection)")
        return 0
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
    comparison = read_c7(args.c7_receipt, args.c7_backing, firmware, seed)
    identity = dict(firmware=digest(firmware), payload=digest(payload), checkpoint=seed,
                    profile=digest(args.snapshot.with_suffix(".json").read_bytes()), comparison=comparison,
                    script=digest(Path(__file__).read_bytes()),
                    bridge=digest(Path(file_transfer.__file__).read_bytes()))
    if args.plan:
        emit("H3", "PLAN", f"{case.destination}, {len(payload)} bytes, SHA-256 {digest(payload)}")
        emit("H3", "PLAN", f"C7 had {comparison['transfer_only_operations']} operations outside collection. "
             "H3 predicts about 62,000 and one or two collection passes.")
        return 0
    if not args.resume:
        args.out.mkdir(parents=True, exist_ok=False)
    with campaign_lock(args.out):
        if (args.out / "results.json").exists():
            parser.error("This case already has a terminal receipt")
        return run(args, firmware, case, payload, comparison, identity)


if __name__ == "__main__":
    raise SystemExit(main())
