"""Task E. Compare non-navigating Openwave reads from the durable C2 state."""

import argparse
import json
import os
from pathlib import Path
from struct import unpack_from
from types import SimpleNamespace

from unicorn import UC_HOOK_CODE, UcError

from audit_ot756_provider_receive import Audit, OPEN, TCB_CURRENT, TimeLimit, WRITE, digest
from ot756.file_transfer import describe_native_open
from ot756.firmware import validate_image
from ot756_campaign.receive_campaign import BY_ID, atomic_json, case_payload
from ot756_campaign.settle_and_compare import load_bank, volume_inventory
from ot756_campaign.storage_cost import snapshot_bank


HTML_ROOT = 0x032F9724
STRING_HANDLE, RESOURCE_READ = 0x03ED2A10, 0x03EF0614
HANDLE_DATA, HANDLE_SIZE = 0x03ECBA74, 0x03ECBA80
HANDLE_LOCK, HANDLE_UNLOCK = 0x03ECBB44, 0x03ECBF98
TARGET = "/UD/HTML/FX.XHTML"
CONTROL = "/SDM/HTML/a_default.XHTML"
CASES = (
    ("rom-control", "file://a_default.XHTML"),
    ("relative", "file://FX.XHTML"),
    ("absolute", "file:" + TARGET),
    ("absolute-stem", "file:/UD/HTML/FX"),
)
STAGES = {
    0x03EF121C: "local-loader",
    0x03F1F2B4: "path-normalizer",
    0x03F1F4C8: "sidecar-probe",
    0x03F1F8AC: "member-resolver",
    0x0001D7C8: "directory-fallback",
    0x03EBC364: "content-read",
}
STOP_BEFORE = {
    0x03F32808: "navigation-dispatch",
    0x03EC6F04: "java-descriptor",
    0x03EC6FC0: "java-archive",
    0x03B025BC: "java-notification",
    0x03B012AC: "java-install",
    WRITE: "file-write",
}


def validate_handoff(snapshot, firmware):
    receipt = json.loads(snapshot.with_name("results.json").read_text(encoding="utf-8"))
    if (receipt.get("case"), receipt.get("status"), receipt.get("proof"), receipt.get("destination"),
            receipt.get("cold_reload_equal")) != ("C2", "MATCH", "DURABLE", TARGET, True):
        raise ValueError("Task E requires the finished C2 durable receipt")
    if digest(snapshot.read_bytes()) != receipt["finished_snapshot_sha256"] or (
            digest(snapshot.with_suffix(".json").read_bytes()) != receipt["finished_profile_sha256"]):
        raise ValueError("C2 checkpoint or profile does not match its receipt")
    backing = Path(receipt["cold_backing"])
    if backing.name != str(backing) or not (snapshot.parent / backing).is_file():
        raise ValueError("C2 cold NOR backing is missing")
    image = snapshot_bank(firmware, snapshot)
    if image != load_bank(firmware, snapshot.parent / backing):
        raise ValueError("C2 checkpoint and cold backing contain different NOR")
    _, inventory = volume_inventory(image)
    row = inventory["files"].get(TARGET, {})
    fixture = case_payload(BY_ID["C2"], firmware, smoke=False)
    if (row.get("id"), row.get("size"), row.get("sha256")) != (
            receipt["file_id"], len(fixture), digest(fixture)) or row.get("record") != (
            receipt["directory_records"][TARGET]["file"]) or "/UD/INBOX/FX.XHTML" in inventory["files"]:
        raise ValueError("C2 checkpoint does not contain the verified archive and directory record")
    return receipt, fixture


class OpenwaveLookup(Audit):
    def __init__(self, args, row):
        super().__init__(args)
        if self.policy_receipt()["lineage"] != "L3":
            raise ValueError("Task E requires the stock L3 scheduler")
        self.row = row
        for address in (*STAGES, *STOP_BEFORE, OPEN):
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe_lookup, begin=address, end=address)

    def string(self, pointer):
        text = self.m.memory.peek_c_string(pointer, 100)
        return text.decode("ascii", "replace") if text is not None else None

    def observe_lookup(self, uc, address, _width, _data):
        if address in STOP_BEFORE:
            self.row["stopped_before"] = STOP_BEFORE[address]
            self.m.pending = ("stop", "task_e_boundary")
            uc.emu_stop()
        elif self.m.u32(TCB_CURRENT) == self.state["owner"]:
            if address == OPEN:
                target = describe_native_open(self.m.memory, self.m.cpu.reg(0))
                if "path" in target:
                    self.row["opens"].append(target["path"])
                else:
                    self.row.setdefault("other_opens", []).append(target)
            else:
                self.row["stages"].append(STAGES[address])

    def read_local_resource(self):
        self.row["html_root_before"] = self.string(self.m.u32(HTML_ROOT))
        url = self.row["url"].encode("ascii") + b"\0"
        handle, _ = self.invoke("url-handle", STRING_HANDLE, self.scratch, writes=((self.scratch, url),))
        if not handle:
            raise ValueError("Openwave did not allocate the URL handle")
        response, _ = self.invoke("local-resource", RESOURCE_READ, handle, *([0] * 8))
        self.row["html_root_after"] = self.string(self.m.u32(HTML_ROOT))
        self.row["response_handle"] = f"0x{response:08X}"
        if not response:
            return
        header, _ = self.invoke("response-data", HANDLE_DATA, response)
        if not header:
            raise ValueError("Openwave returned a handle without response metadata")
        metadata = self.m.read(header, 66)
        body = unpack_from("<I", metadata, 40)[0]
        mime = unpack_from("<I", metadata, 56)[0]
        self.row.update(status=unpack_from("<H", metadata, 64)[0], mime_class=metadata[60])
        if mime:
            pointer, _ = self.invoke("mime-lock", HANDLE_LOCK, mime)
            self.row["mime"] = self.string(pointer)
            self.invoke("mime-unlock", HANDLE_UNLOCK, mime)
        if body:
            size, _ = self.invoke("body-size", HANDLE_SIZE, body)
            if not 0 < size <= 1024 * 1024:
                raise ValueError(f"Unexpected Openwave body size {size}")
            pointer, _ = self.invoke("body-lock", HANDLE_LOCK, body)
            if not pointer:
                raise ValueError("Openwave did not expose the returned body buffer")
            self.row.update(bytes=size, sha256=digest(self.m.read(pointer, size)))
            self.invoke("body-unlock", HANDLE_UNLOCK, body)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="C2/finished.ppst next to its profile and durable receipt")
    parser.add_argument("out", type=Path, help="New directory for Task E results")
    parser.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    parser.add_argument("--seconds", type=int, default=120, help="Wall seconds per lookup (default 120)")
    parser.add_argument("--plan", action="store_true", help="Verify the handoff and print the plan without guest execution")
    args = parser.parse_args(argv)
    if args.firmware is None or args.seconds < 1:
        parser.error("Supply --firmware or OT756_FIRMWARE and a positive wall budget")
    args.snapshot, args.out = args.snapshot.resolve(), args.out.resolve()
    firmware_path = args.firmware.resolve()
    firmware = firmware_path.read_bytes()
    validate_image(firmware)
    receipt, fixture = validate_handoff(args.snapshot, firmware)
    plan = dict(lineage="L3", task="E", firmware_sha256=digest(firmware),
                checkpoint_sha256=receipt["finished_snapshot_sha256"],
                expected_c2_sha256=digest(fixture), seconds_per_lookup=args.seconds, cases=dict(CASES))
    if args.plan:
        print(json.dumps(plan, indent=2))
        return 0
    os.environ["OT756_FIRMWARE"] = str(firmware_path)
    args.out.mkdir(parents=True, exist_ok=False)
    rows = []
    for case, url in CASES:
        row = dict(lineage="L3", case=case, url=url, opens=[], stages=[])
        options = SimpleNamespace(snapshot=args.snapshot, out=args.out / case, case="openwave",
                                  directory="HTML", seconds=args.seconds, resume=False, omit_type=True,
                                  fast_nor=False, epoch_policy="runtime-default")
        try:
            audit = OpenwaveLookup(options, row)
            audit.read_local_resource()
            row["nor_operations"] = audit.storage_progress()["nor_operations"]
            if row["nor_operations"]:
                raise ValueError("Local lookup performed NOR operations")
        except (ValueError, RuntimeError, TimeLimit, UcError) as error:
            row["error"] = str(error)
        path, payload = (CONTROL, firmware[0xA17DEB:0xA189D3]) if case == "rom-control" else (TARGET, fixture)
        row["expected_file_returned"] = ("error" not in row and row.get("status") == 200
                                         and path in row["opens"] and row.get("sha256") == digest(payload))
        rows.append(row)
        atomic_json(args.out / "task-e-results.json", dict(plan, results=rows))
        print(json.dumps(row), flush=True)
    return int(not rows[0]["expected_file_returned"] or any("error" in row for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
