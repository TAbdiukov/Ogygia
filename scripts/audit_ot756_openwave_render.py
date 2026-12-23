"""Navigate to the durable C2 resource and observe Openwave document handling."""

import argparse
import json
import os
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from PIL import Image
from unicorn import UC_HOOK_CODE, UcError

from audit_ot756_openwave_lookup import CONTROL, TARGET, validate_handoff
from audit_ot756_provider_receive import Audit, OPEN, TCB_CURRENT, TimeLimit, digest
from ot756.file_transfer import describe_native_open
from ot756.firmware import validate_image
from ot756_campaign.receive_campaign import atomic_json
from trace_ot756_openwave_navigation import queue_navigation


PARSER = 0x03EB4B50
PARSER_RESULT = 0x03EB4B66
PARSER_EXIT = {0x03EB4B5C, 0x03EB4B6E}
DISPATCH, DISPATCH_REJECT = 0x03F32808, 0x03F32964
LOCAL_ERROR = 0x03EF1868
PRESENTERS = {
    0x03EC71B0: "compiled-document-handler",
    0x03F32CFC: "render-dispatch",
    0x03F329A4: "document-presenter",
}
JAVA_BOUNDARIES = {
    0x03EC6F04: "java-descriptor",
    0x03EC6FC0: "java-archive",
    0x03F47738: "java-staging",
    0x03E7293C: "java-install-interface",
    0x03B025BC: "java-notification",
    0x03B012AC: "java-install",
}


class Navigation(Audit):
    def __init__(self, options, row, expected):
        super().__init__(options)
        if self.policy_receipt()["lineage"] != "L3":
            raise ValueError("Navigation requires the stock L3 scheduler")
        self.bind_navigation(row, expected)

    def bind_navigation(self, row, expected):
        """Bind read-only navigation tracing to the already-restored machine."""
        self.row = row
        self.expected = expected
        self.parser_frames = {}
        self.display_frames = {}
        self.return_sites = set()
        for address in (PARSER, PARSER_RESULT, *PARSER_EXIT, DISPATCH, DISPATCH_REJECT,
                        LOCAL_ERROR, *PRESENTERS, *JAVA_BOUNDARIES, OPEN):
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe_navigation, begin=address, end=address)

    def invoke_navigation(self, address, *args):
        label = f"navigation-{self.cursor}-{address:08X}"
        return self.invoke(label, address, *args)[0]

    def read_string(self, pointer):
        text = self.m.memory.peek_c_string(pointer, 100)
        return text.decode("ascii", "replace") if text is not None else None

    def matches_input(self, handle):
        pointer = self.m.u32(handle) if handle else 0
        if not pointer:
            return False
        size = self.m.u32(pointer - 4)
        return (len(self.expected) <= size <= len(self.expected) + 2
                and self.m.read(pointer, size) == self.expected.ljust(size, b"\0"))

    def frame(self, filename=None):
        lcd = self.m.board.lcd
        projection = lcd.projection()
        row = {"pixel_writes": lcd.gram_pixel_writes, "available": projection["available"]}
        if projection["available"]:
            pixels = projection["rgb"]
            row["sha256"] = digest(pixels)
            if filename:
                Image.frombytes("RGB", (projection["width"], projection["height"]), pixels).save(
                    self.args.out / filename)
                row["png"] = filename
        return row

    def observe_navigation(self, uc, address, _width, _data):
        cpu = self.m.cpu
        r0, r1 = cpu.reg(0), cpu.reg(1)
        task, sp = self.m.u32(TCB_CURRENT), cpu.reg(13)
        if address in JAVA_BOUNDARIES:
            self.row["java_boundary"] = {"routine": JAVA_BOUNDARIES[address], "address": f"0x{address:08X}"}
            self.m.pending = ("stop", "navigation_java_boundary")
            uc.emu_stop()
        elif address == OPEN:
            target = describe_native_open(self.m.memory, r0)
            if "path" in target:
                self.row["opens"].append(target["path"])
            else:
                self.row.setdefault("other_opens", []).append(
                    dict(target, lr=f"0x{cpu.reg(14):08X}", task=f"0x{task:04X}"))
        elif address == PARSER and self.matches_input(r1):
            self.parser_frames[task, sp - 16] = cpu.reg(2)
        elif address == PARSER_RESULT and (task, sp) in self.parser_frames:
            self.row["compiler_result"] = r0
        elif address in PARSER_EXIT and (task, sp) in self.parser_frames:
            out = self.parser_frames.pop((task, sp))
            self.row["parser"] = {"return": r0, "document_handle": self.m.u32(out)}
        elif address == DISPATCH:
            request = self.m.u32(r0)
            body = self.m.u32(request + 40)
            compiled = self.row.get("parser", {}).get("document_handle")
            self.row["dispatch"].append(
                dict(request=r0, status=r1, mime_class=self.m.read(request + 60, 1)[0], body_handle=body,
                     matched_document=bool(body and body == compiled),
                     matched_input=self.matches_input(body)))
        elif address == DISPATCH_REJECT:
            request = cpu.reg(6)
            self.row["dispatch_rejections"].append(request)
        elif address == LOCAL_ERROR:
            request = self.m.u32(r0)
            url_handle = self.m.u32(request + 4)
            url = self.read_string(self.m.u32(url_handle)) if url_handle else None
            self.row["local_errors"].append(dict(url=url, code=r1))
        elif address in PRESENTERS and r1 and r1 == self.row.get("parser", {}).get("document_handle"):
            target = cpu.reg(14) & ~1
            event = {"routine": PRESENTERS[address], "before": self.frame()}
            self.row["presentation"].append(event)
            self.display_frames[task, sp, target] = event
            if target not in self.return_sites:
                self.return_sites.add(target)
                self.m.uc.hook_add(UC_HOOK_CODE, self.observe_presenter_return, begin=target, end=target)

    def observe_presenter_return(self, _uc, address, _width, _data):
        event = self.display_frames.pop((self.m.u32(TCB_CURRENT), self.m.cpu.reg(13), address), None)
        if event is not None:
            event["after"] = self.frame()

    def navigate(self, settle):
        context = self.m.cpu.save()
        self.row["before"] = self.frame("before.png")
        try:
            queue_navigation(self.m, self.scratch, self.row["url"], self.invoke_navigation)
            self.invoke_navigation(0x03EF15A4)
            self.m.cpu.restore(context)
            for _ in range(settle):
                if perf_counter() - self.started >= self.args.seconds:
                    raise TimeLimit("display settle")
                stop = self.run_quantum()
                if stop != "budget_exhausted":
                    raise RuntimeError(f"Display settle stopped with {stop} at PC {self.m.cpu.reg(15):08X}")
        finally:
            self.row["after"] = self.frame("after.png")
            self.row["nor_operations"] = self.storage_progress()["nor_operations"]


def classify(row, path):
    if row.get("java_boundary"):
        return "java-path-reached"
    parser = row.get("parser", {})
    rejected = any(item["request"] in row["dispatch_rejections"]
                   and (item["matched_input"] or item["matched_document"]) for item in row["dispatch"])
    rejected |= any(item["url"] == row["url"] for item in row["local_errors"])
    if (parser.get("return") == 0 or rejected) and path in row["opens"]:
        return "rejected"
    if path in row["opens"] and parser.get("return") == 16 and row["presentation"]:
        for event in row["presentation"]:
            before, after = event["before"], event.get("after", {})
            if (before["available"] and after.get("available")
                    and before["sha256"] != after["sha256"] and before["pixel_writes"] < after["pixel_writes"]):
                return "rendered"
        return "render-path-reached"
    return "inconclusive"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="C2/finished.ppst beside its receipt and profile")
    parser.add_argument("out", type=Path, help="New output directory for traces and LCD PNGs")
    parser.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    parser.add_argument("--seconds", type=int, default=180, help="Wall seconds per navigation")
    parser.add_argument("--settle-epochs", type=int, default=1000, help="L3 scheduler epochs after the worker returns")
    parser.add_argument("--plan", action="store_true", help="Verify inputs without running firmware")
    args = parser.parse_args(argv)
    if args.firmware is None or min(args.seconds, args.settle_epochs) < 1:
        parser.error("Supply firmware and positive wall and epoch limits")
    args.snapshot, args.out = args.snapshot.resolve(), args.out.resolve()
    firmware_path = args.firmware.resolve()
    firmware = firmware_path.read_bytes()
    validate_image(firmware)
    receipt, archive = validate_handoff(args.snapshot, firmware)
    cases = (("rom-control", "file://a_default.XHTML", CONTROL, firmware[0xA17DEB:0xA189D3]),
             ("c2", "file:" + TARGET, TARGET, archive))
    plan = dict(lineage="L3", firmware_sha256=digest(firmware), checkpoint_sha256=receipt["finished_snapshot_sha256"],
                seconds_per_case=args.seconds, settle_epochs=args.settle_epochs,
                cases={name: dict(url=url, body_sha256=digest(body)) for name, url, _, body in cases})
    if args.plan:
        print(json.dumps(plan, indent=2))
        return 0
    os.environ["OT756_FIRMWARE"] = str(firmware_path)
    args.out.mkdir(parents=True, exist_ok=False)
    results = []
    for name, url, path, expected in cases:
        row = dict(case=name, url=url, opens=[], dispatch=[], dispatch_rejections=[],
                   local_errors=[], presentation=[])
        options = SimpleNamespace(snapshot=args.snapshot, out=args.out / name, case="navigation",
                                  directory="HTML", seconds=args.seconds, resume=False, omit_type=True,
                                  fast_nor=False, epoch_policy="runtime-default")
        try:
            Navigation(options, row, expected).navigate(args.settle_epochs)
        except (RuntimeError, UcError, ValueError, TimeLimit) as error:
            if not row.get("java_boundary"):
                row["diagnostic"] = str(error)
        row["result"] = classify(row, path)
        results.append(row)
        atomic_json(args.out / "navigation-results.json", dict(plan, results=results))
        print(json.dumps(row), flush=True)
    return 0 if results[-1]["result"] in {"rendered", "rejected", "java-path-reached"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
