"""Compare an opt-in native HTML document import with the durable L3 C2 receive."""

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
from time import monotonic

from unicorn import UC_HOOK_CODE

from audit_ot756_openwave_lookup import validate_handoff
from ot756.file_transfer import NativeFileTransfer
from ot756.firmware import validate_image
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.state import dispose
from ot756_campaign.receive_campaign import atomic_json, seed_durable_backing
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


def run_import(firmware, checkpoint, out, payload, provider, seconds):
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
        first = machine.flash.completed_operations
        transfer.request(source, document_name="FX.XHTML")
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
        _, inventory = volume_inventory(load_bank(machine.firmware.data, backing))
        target = provider["destination"]
        direct = inventory["files"].get(target)
        if direct is None:
            raise ValueError("The cold backing has no direct-created document")
        original = provider["directory_records"][target]["file"]
        original_record = bytes.fromhex(original)
        direct_record = bytes.fromhex(direct["record"])
        if (receipt["path"] != target or receipt["file_id"] != direct["id"]
                or direct["sha256"] != provider["cold_nor_readback_sha256"]
                or direct["size"] != len(payload) or "/UD/INBOX/FX.XHTML" in inventory["files"]
                or (direct["id"] & 0x80000000) != (provider["file_id"] & 0x80000000)):
            raise ValueError("Committed direct file does not match the C2 path, payload or native ID class")
        return dict(lineage="L3", status="MATCH", path=target, sha256=direct["sha256"],
                    native_receipt=receipt, direct_file_id=f"0x{direct['id']:08x}",
                    provider_file_id=f"0x{provider['file_id']:08x}", file_id_class_matches=True,
                    direct_directory_record=direct["record"], provider_directory_record=original,
                    directory_record_equal=direct_record == original_record,
                    record_changed_offsets=[i for i, (a, b) in enumerate(zip(direct_record, original_record,
                                                                            strict=True)) if a != b],
                    nor_operations=machine.flash.completed_operations - first,
                    provider_nor_operations=provider["total"]["nor_operations"],
                    visits=visits, wall_seconds=round(monotonic() - started, 3))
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
    mode.add_argument("--experimental-document-import", action="store_true",
                      help="Write a new document on the disposable state copy")
    parser.add_argument("--seconds", type=int, default=900)
    args = parser.parse_args(argv)
    if args.firmware is None or not 1 <= args.seconds <= 3600:
        parser.error("Provide the supported firmware and a wall budget of 1–3600 seconds")
    image = args.firmware.read_bytes()
    validate_image(image)
    provider, payload = validate_handoff(args.c2_checkpoint, image)
    if (provider["checkpoint_sha256"] != digest(args.checkpoint.read_bytes())
            or provider["lineage"] != "L3"):
        raise ValueError("Use the same finished L3 CTL.MID checkpoint as the provider comparison")
    _, initial = volume_inventory(snapshot_bank(image, args.checkpoint))
    if provider["destination"] in initial["files"]:
        raise ValueError("The direct import requires an unoccupied C2 destination")
    if args.plan:
        print(json.dumps(dict(lineage="L3", starting_checkpoint=provider["checkpoint_sha256"],
                              c2_checkpoint=provider["finished_snapshot_sha256"],
                              destination=provider["destination"], bytes=len(payload), sha256=digest(payload)),
                         indent=2))
        return 0
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        receipt = run_import(args.firmware, args.checkpoint, args.out, payload, provider, args.seconds)
    except (Trap, ValueError, RuntimeError, OSError) as error:
        atomic_json(args.out / "results.json", dict(lineage="L3", status="INCOMPLETE", error=str(error)))
        raise
    atomic_json(args.out / "results.json", receipt)
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
