"""Run the L3 same-archive receive controls on disposable checkpoint copies."""

import argparse
import json
import os
from pathlib import Path
import sys
from struct import pack
from time import perf_counter
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unicorn import UC_HOOK_CODE

from audit_ot756_provider_receive import PROVIDER, TCB_CURRENT, TimeLimit, digest
from ot756.firmware import validate_image
from ot756.state import dispose
from ot756_campaign.receipts import campaign_lock
from ot756_campaign.receive_campaign import VALIDATION_RETURN, Case, Receive, emit
from ot756_campaign.settle_and_compare import load_bank, volume_inventory
from ot756_campaign.storage_cost import snapshot_bank
from phoneemu.savestates import import_context


HELLO_SHA = "4b5377b46e1cfd0638dbf758cc972bf8108efb4f8fa7695aa51a38cf6f299678"
H1 = Case("H1", "Hello.XHTML", "HTML", 644, 0x20, 43, 0x03C3681C)
H2 = Case("H2", "Hello.jar", "Java", 644, 0x20, 40, 0x03CF0B00)
CTL_SHA = "97c7d02866f2c7cac7ce327c404aa4b39b8b170237adcbda5da42cf96fa700a0"
C2_SHA = "71aacd868b2574d8e13d7390b5c5594a6d5524429e78f8e1e3c8281c0f38b376"


class HelloReceive(Receive):
    def source_payload(self):
        return self.args.payload


# Return sites identify the controlling calls even when the parser uses ARM veneers.
JAVA_SITES = {
    0x03C43864: "create_published", 0x03C44234: "move_published",
    0x03C366B6: "selector_40_result", VALIDATION_RETURN: "close_validator_result",
    0x03B026D2: "inbox_open_result", 0x03B02746: "archive_parse_result",
    0x03B0278E: "name_lookup", 0x03B02796: "name_length",
    0x03B027CA: "vendor_lookup", 0x03B027D2: "vendor_length",
    0x03B02978: "suite_check_status", 0x03B02B0C: "java_check_acceptance",
    0x03B02ACC: "suite_rename", 0x03B02AD0: "suite_rename_result",
    0x03B025EC: "notification_send", 0x03B025F0: "notification_return",
    0x03B012AC: "installer_entry", 0x03B018C6: "registry_write",
    0x03B01920: "installer_event", 0x03B0196A: "installer_return",
    0x03F46F84: "openwave_status",
}
POST_SECONDS = 120
# Original standalone property-check errors from 0x02F2CB48.
PROPERTY_ERRORS = {
    -3: "invalid archive/manifest object",
    -4: "empty required property; consult the recorded branch",
    -9: "missing MIDlet-1",
    -10: "missing MicroEdition-Profile",
    -11: "missing MicroEdition-Configuration",
    -23: "unsupported MicroEdition-Configuration",
    -24: "unsupported MicroEdition-Profile",
}
PROPERTY_FAILURE_SITES = {
    0x02F2CCAE: "empty MicroEdition-Configuration",
    0x02F2CD02: "empty MicroEdition-Profile",
}


class JavaReceive(HelloReceive):
    def __init__(self, args, case, mode, smoke, duplicate):
        super().__init__(args, case, mode, smoke, duplicate)
        self.mode = "BOUNDED"
        self.java = self.details.setdefault("java_observation", {"events": []})
        for address in (JAVA_SITES.keys() | PROPERTY_FAILURE_SITES.keys()) - {VALIDATION_RETURN}:
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe_java, begin=address, end=address)

    def provider_target(self):
        directory, path = super().provider_target()
        if directory != 16:
            raise ValueError(f"Java provider index is {directory}, expected 16")
        return directory, path

    def observe_case(self, uc, address, width, data):
        super().observe_case(uc, address, width, data)
        if address == VALIDATION_RETURN:
            self.observe_java(uc, address, width, data)

    def observe_java(self, uc, address, width, data):
        m = self.m
        name = JAVA_SITES.get(address, "empty_property")
        cpu = m.cpu
        owner = m.u32(TCB_CURRENT) == self.state["owner"]
        active = self.state["active"]
        r0, r1 = cpu.reg(0), cpu.reg(1)
        extra = {}
        if name in ("create_published", "move_published"):
            if not owner or active != ("named-put" if name == "create_published" else "end-of-body"):
                return
            source = m.memory.peek_c_string(r0, 0x68)
            target = m.memory.peek_c_string(r1, 0x68) if name == "move_published" else None
            extra = dict(path=source.decode("ascii", "replace") if source is not None else None,
                         destination=target.decode("ascii", "replace") if target is not None else None)
        elif name in ("notification_send", "notification_return"):
            if not owner or active != "end-of-body":
                return
            if name == "notification_send":
                packet = m.read(cpu.reg(3) + 16, 6)
                extra = dict(message=cpu.reg(2), file_id=int.from_bytes(packet[:4], "little"),
                             category=packet[4], media=packet[5], source_channel=r0, destination_channel=r1)
            else:
                extra = dict(message=r1, packed_channels=r0)
        elif name == "installer_entry":
            sent = self.java.get("notification_send")
            if sent is None:
                return
            packet = m.read(r1 + 16, 6)
            if int.from_bytes(packet[:4], "little") != sent["file_id"]:
                return
            extra = dict(file_id=sent["file_id"], category=packet[4], media=packet[5])
        elif name in ("registry_write", "installer_event", "installer_return"):
            entry = self.java.get("installer_entry")
            if entry is None or entry["tcb"] != f"{m.u32(TCB_CURRENT):04X}" or "installer_return" in self.java:
                return
            if name == "registry_write":
                extra = dict(app_id=r1, jar_id=m.u32(cpu.reg(2) + 4))
            if name == "installer_event":
                packet = m.read(cpu.reg(3) + 19, 3)
                extra = dict(code=packet[0], app_id=packet[1] if packet[0] == 0x86 else None,
                             reason=packet[1] if packet[0] == 0x87 else None)
        elif name == "openwave_status":
            extra = dict(status=r1)
        elif not owner or active != "end-of-body":
            return
        elif name == "suite_rename":
            target = m.memory.peek_c_string(r1, 0x68)
            extra = dict(file_id=r0, destination=target.decode("ascii", "replace") if target else None)
        elif name in ("name_lookup", "vendor_lookup"):
            extra = dict(property_id=cpu.reg(3))
        elif name == "empty_property":
            extra = dict(property_failure=PROPERTY_FAILURE_SITES[address])
        elif name == "suite_check_status":
            status = r0 if r0 < 0x80000000 else r0 - (1 << 32)
            failure = self.java.get("empty_property", {}).get("property_failure", PROPERTY_ERRORS.get(status))
            extra = dict(status=status, property_failure=failure)
        row = dict(event=name, pc=f"0x{address:08X}", r0=r0, **self.point(), **extra)
        self.java["events"].append(row)
        self.java.setdefault(name, row)
        if name == "notification_return" and r1 == 0x5318:
            emit("H2", "BOUNDED", f"Native 0x5318 sender returned at {row['wall_seconds']} s")

    def post_limit(self):
        sent = self.java.get("notification_send")
        elapsed = self.wall_before + perf_counter() - self.started
        if sent and elapsed >= sent["wall_seconds"] + POST_SECONDS:
            return "notification-plus-120s"
        return None

    def wait_after_quantum(self, name):
        if self.post_limit():
            raise TimeLimit("notification-plus-120s")
        super().wait_after_quantum(name)

    def run_case(self):
        self.details.pop("blocked_call", None)
        self.details.update(source_sha256=HELLO_SHA, destination=self.case.destination)
        try:
            provider = self.send(self.source_payload())
            self.details["native_status"] = (provider["open_status"] if provider["completion_status"] is None
                                             else provider["completion_status"])
            if provider["completion_status"] != 0x20:
                outcome = "refused"
            elif "notification_send" not in self.java:
                outcome = "accepted-without-observed-notification"
            else:
                # Release the borrowed GUI before waiting for the original Java service.
                # This restoration has no effect on the queued Java message.
                if not self.java.get("gui_restored"):
                    self.m.write(PROVIDER, pack("<I", self.state["original_directory"]))
                    self.m.cpu.restore(import_context(self.m.cpu, self.state["original"]))
                    self.java["gui_restored"] = True
                while "installer_return" not in self.java and not self.post_limit():
                    result = self.run_quantum()
                    if result != "budget_exhausted":
                        raise RuntimeError(f"Java service stopped at {self.m.cpu.reg(15):#x}: {result}")
                    if "installer_return" not in self.java and not self.post_limit():
                        self.wait_after_quantum("installer-observation")
                outcome = self.post_limit() or "installer-returned"
        except TimeLimit as error:
            outcome = self.post_limit()
            if outcome is None:
                raise
            self.details["blocked_call"] = str(error)
        self.java["outcome"] = outcome
        self.java["inbox_id"] = next((row["file_id"] for row in self.state["native_events"]
                                      if row["event"] == "close_validator"), None)
        self.java["cleanup_file_ids"] = self.details["cleanup_file_ids"]
        self.details["proof"] = "BOUNDED"
        # Inspect completed sectors at the cutoff. Reading the backing never
        # runs queued storage work or invokes the installer again.
        try:
            _, inventory = volume_inventory(load_bank(self.m.firmware.data, self.m.flash.path))
        except ValueError as error:
            self.java["cold_at_cutoff_error"] = str(error)
        else:
            self.java["cold_at_cutoff"] = {path: dict(size=row["size"], sha256=row["sha256"], file_id=row["id"])
                                           for path, row in inventory["files"].items()
                                           if row["id"] == self.java["inbox_id"]}
        if outcome == "refused":
            failure = self.java.get("suite_check_status", {})
            emit("H2", "BOUNDED", f"Provider refused with {self.details['native_status']:#x}, "
                 f"suite status {failure.get('status')}, property {failure.get('property_failure')}")
        if (outcome == "accepted-without-observed-notification"
                or ("notification_send" in self.java and self.java["notification_send"]["message"] != 0x5318)):
            return ["Accepted Java move lacks the expected 0x5318 send"]
        return []


def run_provider(args, case, payload, identity):
    options = SimpleNamespace(snapshot=args.snapshot, out=args.out, case="provider",
                              directory=case.directory, fast_nor=False, omit_type=True,
                              epoch_policy="runtime-default", filename=case.filename, seconds=args.seconds,
                              resume=args.resume, prediction=None, recovery=None, payload=payload,
                              identity={"task_h": identity})
    mode = "BOUNDED" if case == H2 else "DURABLE"
    emit(case.id, mode, "Resuming checkpoint" if args.resume else "Starting from committed checkpoint")
    runner = JavaReceive if case == H2 else HelloReceive
    run = runner(options, case, "DURABLE", False, None)
    try:
        return run.receipt()
    finally:
        dispose(run.m)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("H1", "H2"))
    parser.add_argument("snapshot", type=Path, help="Finished CTL.MID or C2 checkpoint and sibling profile JSON")
    parser.add_argument("out", type=Path, help="Disposable case output directory")
    parser.add_argument("--hello", required=True, type=Path, help="Exact 644-byte Phase 7 archive")
    parser.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    parser.add_argument("--seconds", type=int, default=600, help="Per-segment wall budget")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--plan", action="store_true", help="Check inputs offline and print the case plan")
    modes.add_argument("--run", action="store_true")
    modes.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)
    if args.firmware is None or args.seconds < 1:
        parser.error("Provide OT756_FIRMWARE and a positive wall budget")
    inputs = (args.snapshot, args.snapshot.with_suffix(".json"), args.firmware, args.hello)
    if any(path.resolve().is_relative_to(args.out.resolve()) for path in inputs):
        parser.error("Keep the inputs outside the disposable output directory")
    case = H1 if args.case == "H1" else H2
    firmware = args.firmware.read_bytes()
    payload = args.hello.read_bytes()
    validate_image(firmware)
    if digest(payload) != HELLO_SHA:
        parser.error("The Hello archive differs from the exact Phase 7 input")
    checkpoint_sha = digest(args.snapshot.read_bytes())
    if checkpoint_sha not in (CTL_SHA, C2_SHA):
        parser.error("Use the retained finished L3 CTL.MID or C2 checkpoint")
    _, initial = volume_inventory(snapshot_bank(firmware, args.snapshot))
    if any(path.casefold() == case.destination.casefold() for path in initial["files"]):
        parser.error(f"Destination already occupied at {case.destination}")
    identity = dict(case=case.id, payload_sha256=digest(payload), firmware_sha256=digest(firmware),
                    profile_sha256=digest(args.snapshot.with_suffix(".json").read_bytes()))
    if args.plan:
        print(json.dumps(dict(lineage="L3", **identity, checkpoint_sha256=checkpoint_sha,
                              requested_path=case.destination, bytes=len(payload), seconds=args.seconds,
                              direct_operations=1498 if case == H1 else None,
                              post_notification_seconds=POST_SECONDS if case == H2 else None,
                              same_checkpoint=checkpoint_sha == CTL_SHA), indent=2))
        return 0
    os.environ["OT756_FIRMWARE"] = str(args.firmware.resolve())
    if args.resume and not args.out.is_dir():
        parser.error("Resume requires an existing case directory")
    if not args.resume:
        args.out.mkdir(parents=True, exist_ok=False)
    with campaign_lock(args.out):
        if args.resume and (args.out / "results.json").is_file():
            previous = json.loads((args.out / "results.json").read_text(encoding="utf-8"))
            if previous["status"] != "CAPPED":
                parser.error("The case already has a terminal receipt")
        return run_provider(args, case, payload, identity)


if __name__ == "__main__":
    raise SystemExit(main())
