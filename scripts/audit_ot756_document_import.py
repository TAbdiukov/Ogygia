"""Compare a native HTML document import with a retained L3 provider receive."""

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
from struct import unpack_from
from time import monotonic

from unicorn import UC_HOOK_CODE

from audit_ot756_openwave_lookup import validate_handoff
from ot756.file_transfer import NativeFileTransfer, prepare_document
from ot756.firmware import validate_image
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.state import dispose
from ot756_campaign.receive_campaign import BY_ID, atomic_json, case_payload, seed_durable_backing
from ot756_campaign.settle_and_compare import digest, load_bank, volume_inventory
from ot756_campaign.storage_cost import snapshot_bank
from ot756_guest_save_receipt import check_guest_save_receipt
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


WATCH = {
    "provider_open": 0x02EF511A, "provider_body": 0x02EF54AE,
    "provider_close": 0x02EF5528, "provider_selector": 0x03C3681C,
    "java_archive": 0x03EC6FC0, "java_notification": 0x03B025BC,
}


def cold_document(image, path, expected):
    volume, inventory = volume_inventory(image)
    entry = inventory["files"].get(path)
    if entry is None or entry["size"] != len(expected):
        raise ValueError(f"The cold backing has no correctly sized document at {path}")
    record = bytes.fromhex(entry["record"])
    allocation, _ = volume.read(unpack_from("<H", record, 20)[0])
    if allocation[:entry["size"]] != expected:
        raise ValueError(f"The cold document at {path} differs from its source")
    return entry, inventory["files"]


def read_c7(receipt, backing, firmware, checkpoint_sha):
    row = json.loads(receipt.read_text(encoding="utf-8"))
    case = BY_ID["C7"]
    expected = case_payload(case, firmware, smoke=False)
    provider = row["provider"]
    if ((row["case"], row["lineage"], row["checkpoint_sha256"], row["destination"],
         row["source_sha256"], provider["completion_status"])
            != ("C7", "L3", checkpoint_sha, case.destination, digest(expected), case.status)
            or any(row["java_visits"].values())
            or row["total"]["native_queue"] or row["total"]["reclaim"] != 5
            or sum(body["accepted"] for body in provider["body"]) != len(expected)):
        raise ValueError("Use the settled L3 C7 receipt from the same starting checkpoint")
    entry, files = cold_document(load_bank(firmware, backing), case.destination, expected)
    if "/UD/INBOX/FX.XHTML" in files:
        raise ValueError("The C7 backing still contains its Inbox name")
    return dict(case="C7", path=case.destination, sha256=digest(expected), size=len(expected),
                file_id=entry["id"], record=entry["record"], nor_operations=row["total"]["nor_operations"],
                reclaim_operations=row["reclaim_operations"], transfer_only_operations=row["transfer_only_operations"])


def run_import(firmware, checkpoint, out, payload, document_name, target, provider, seconds):
    profile = OT756Profile(**json.loads(checkpoint.with_suffix(".json").read_text())["profile"])
    profile = replace(profile, fast_nor=False)
    backing = out / "direct.nv"
    shell = OT756Machine(firmware, profile, output=out, nvram=backing,
                         sim_inserted=True, audio_config={"enabled": False})
    try:
        machine = load_state(shell, checkpoint)
    finally:
        dispose(shell)

    transfer = None
    try:
        if (machine.flash.path != backing or machine.profile.virtual_epoch_policy != "instruction-budget"
                or machine.profile.quantum != 2000 or machine.profile.counter_ticks_per_opportunity != 4
                or machine.profile.fast_nor):
            raise ValueError("Direct comparison requires the stock L3 runtime profile")
        seed_durable_backing(machine.flash)
        source = out / "source.jar"
        source.write_bytes(payload)
        transfer = NativeFileTransfer(machine, document_import=True)
        visits = dict.fromkeys(WATCH, 0)
        for name, address in WATCH.items():
            def observe(_uc, _address, _size, _data, name=name):
                visits[name] += 1
            machine.uc.hook_add(UC_HOOK_CODE, observe, begin=address, end=address)
        collections = []
        first = machine.flash.completed_operations

        def observe_collection(_uc, _address, _size, _data):
            collections.append(machine.flash.completed_operations - first)

        machine.uc.hook_add(UC_HOOK_CODE, observe_collection, begin=0x03B3587A, end=0x03B3587A)
        transfer.request(source, document_name=document_name)
        started = monotonic()
        last = started
        while transfer.busy and monotonic() - started < seconds:
            result = transfer.after_run(machine.run(1))
            if result != "budget_exhausted":
                raise RuntimeError(f"Native document import stopped with {result}")
            now = monotonic()
            if now - last >= 60:
                progress = transfer.progress
                print(f"[L3] {progress['stage']} at {now - started:.1f} s, "
                      f"{machine.flash.completed_operations - first} NOR operations", flush=True)
                last = now
        receipt = transfer.last_result
        if transfer.busy or receipt is None:
            raise RuntimeError("Direct import did not complete within the wall budget")
        check_guest_save_receipt(receipt, size=len(payload), sha256=digest(payload))
        if any(visits.values()) or len(receipt["native_flush_history"]) != 2:
            raise ValueError("Unexpected provider or installer visit, or missing native drain")
        direct, files = cold_document(load_bank(machine.firmware.data, backing), target, payload)
        direct_record = bytes.fromhex(direct["record"])
        original_record = bytes.fromhex(provider["record"])
        if (receipt["path"] != target or receipt["file_id"] != direct["id"]
                or f"/UD/INBOX/{target.rsplit('/', 1)[-1]}" in files
                or (direct["id"] & 0x80000000) != (provider["file_id"] & 0x80000000)):
            raise ValueError("The direct file has an unexpected path or native ID class")
        return dict(lineage="L3", status="MATCH", path=target, sha256=direct["sha256"],
                    native_receipt=receipt, direct_file_id=f"0x{direct['id']:08x}",
                    provider_file_id=f"0x{provider['file_id']:08x}", file_id_class_matches=True,
                    direct_directory_record=direct["record"], provider_directory_record=provider["record"],
                    directory_record_equal=direct_record == original_record,
                    record_changed_offsets=[i for i, (a, b) in enumerate(zip(direct_record, original_record,
                                                                            strict=True)) if a != b],
                    nor_operations=machine.flash.completed_operations - first,
                    provider_nor_operations=provider["nor_operations"], comparison=provider,
                    collection_starts=collections, visits=visits, wall_seconds=round(monotonic() - started, 3))
    finally:
        if transfer is not None:
            transfer.close()
        dispose(machine)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path, help="Finished CTL.MID checkpoint and sibling profile")
    parser.add_argument("c2_checkpoint", type=Path, help="Durable C2 finished checkpoint")
    parser.add_argument("out", type=Path, help="New disposable output directory")
    parser.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--run", "--experimental-document-import", action="store_true",
                      help="Write a new document on the disposable state copy")
    parser.add_argument("--source", type=Path, help="Host file to store as an XHTML document rather than replaying C2")
    parser.add_argument("--c7-receipt", type=Path, help="Settled provider result to compare with --source")
    parser.add_argument("--c7-backing", type=Path, help="Final cold NOR backing for --c7-receipt")
    parser.add_argument("--seconds", type=int, default=900)
    args = parser.parse_args(argv)
    if args.firmware is None or not 1 <= args.seconds <= 3600:
        parser.error("Provide the supported firmware and a wall budget of 1–3600 seconds")
    comparison_inputs = (args.source, args.c7_receipt, args.c7_backing)
    if any(comparison_inputs) and not all(comparison_inputs):
        parser.error("Provide --source, --c7-receipt and --c7-backing together")
    image = args.firmware.read_bytes()
    validate_image(image)
    c2, payload = validate_handoff(args.c2_checkpoint, image)
    if (c2["checkpoint_sha256"] != digest(args.checkpoint.read_bytes()) or c2["lineage"] != "L3"):
        raise ValueError("Use the same finished L3 CTL.MID checkpoint as the provider comparison")
    document_name = "FX.XHTML"
    target = c2["destination"]
    provider = dict(case="C2", path=target, sha256=digest(payload), size=len(payload), file_id=c2["file_id"],
                    record=c2["directory_records"][target]["file"], nor_operations=c2["total"]["nor_operations"])
    if args.source is not None:
        document_name = args.source.stem + ".XHTML"
        request = prepare_document(args.source, document_name)
        payload, target = request["payload"], request["path"]
        provider = read_c7(args.c7_receipt, args.c7_backing, image, c2["checkpoint_sha256"])
    _, initial = volume_inventory(snapshot_bank(image, args.checkpoint))
    if target in initial["files"]:
        raise ValueError(f"The direct import requires an unoccupied destination at {target}")
    if args.plan:
        print(json.dumps(dict(lineage="L3", starting_checkpoint=c2["checkpoint_sha256"],
                              c2_checkpoint=c2["finished_snapshot_sha256"], comparison_case=provider["case"],
                              destination=target, bytes=len(payload), sha256=digest(payload)), indent=2))
        return 0
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        receipt = run_import(args.firmware, args.checkpoint, args.out, payload, document_name, target,
                             provider, args.seconds)
    except (Trap, ValueError, RuntimeError, OSError) as error:
        atomic_json(args.out / "results.json", dict(lineage="L3", status="INCOMPLETE", error=str(error)))
        raise
    atomic_json(args.out / "results.json", receipt)
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
