"""Compare the ROM control and durable C2 archive through the handset's WAP UI."""

import argparse
import json
import os
from pathlib import Path
from struct import unpack
from time import perf_counter
from types import SimpleNamespace

from unicorn import UC_HOOK_CODE, UcError

from audit_ot756_openwave_lookup import CONTROL, TARGET, validate_handoff
from audit_ot756_openwave_render import Navigation, classify
from audit_ot756_provider_receive import TCB_CURRENT, TimeLimit, digest
from ot756.firmware import validate_image
from ot756.input import KEY_LOGICAL_CODES
from ot756.state import dispose
from ot756.text_input import NativeTextInput
from ot756.text_targets import (
    ACTIVE_COUNT, ACTIVE_IDS, BOUND_ROOT, BROWSER_VIEW_INDEX, BROWSER_VIEWS, CURRENT,
    ROOTS, focused_text_target,
)
from ot756_campaign.receive_campaign import atomic_json


INPUT_ROUTER = 0x03B4C0EC
ADDRESS_COMMIT = 0x03D89220  # R4 + 6 is the native submission buffer.
BROWSER_EVENT = 0x03EC2688
COMPILED_HANDLER = 0x03EC71B0
BROWSER_PAINT = 0x03E7C0E2
PENDING_VIEW, HOME, MAIN_MENU, WAP_MENU = 0x0FFF, 28, 264, 331
IR_NOTICES = {556, 558}
WAP_ITEM, ADDRESS_ROW = 148, 3


def active_view(memory):
    """Identify the bound top view from the native UI controller stack."""
    count = memory.read(ACTIVE_COUNT, 1)[0]
    if not 1 <= count <= 12:
        return None
    index = memory.read(ACTIVE_IDS + count - 1, 1)[0]
    if index >= 12 or index != memory.read(CURRENT, 1)[0]:
        return None
    state, header, context, root, view = unpack("<5I", memory.read(ROOTS + 24 * index + 4, 20))
    if (not all(0x03000000 <= ptr < 0x033CEB80 and ptr % 4 == 0
                for ptr in (state, header, context, root, view))
            or unpack("<4I", memory.read(BOUND_ROOT, 16)) != (root, view, context, header)):
        return None
    return int.from_bytes(memory.read(state, 2), "little"), view


def outcome(row, path):
    result = classify(row, path)
    if result in {"rejected", "java-path-reached"}:
        return result
    if row.get("diagnostic") or not row.get("submitted"):
        return "inconclusive"
    matched = any(event["status"] == 200 and event["matched_document"] for event in row["dispatch"])
    if matched and path in row["opens"]:
        return "rendered" if row.get("matched_browser_paint") else "compiled-display-unverified"
    return "inconclusive"


class WapNavigation(Navigation):
    def __init__(self, options, row, expected):
        super().__init__(options, row, expected)
        self.submitting = False
        self.contact_events = set()
        self.paint_calls = {}
        self.paint_returns = set()
        for site in (INPUT_ROUTER, ADDRESS_COMMIT, BROWSER_EVENT, BROWSER_PAINT):
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe_ui, begin=site, end=site)

    def ram(self, address, size):
        if any(lo <= address < address + size <= hi
               for lo, hi in ((0x1000, 0x60000), (0x03000000, 0x033CEBB8))):
            return self.m.read(address, size)
        return b""

    def word(self, address):
        return int.from_bytes(self.ram(address, 4), "little")

    def matches_input(self, handle):
        pointer = self.word(handle)
        size = self.word(pointer - 4) if pointer else 0
        return (len(self.expected) <= size <= len(self.expected) + 2
                and self.ram(pointer, size) == self.expected.ljust(size, b"\0"))

    def observe_navigation(self, uc, address, width, data):
        if not self.submitting:
            return
        super().observe_navigation(uc, address, width, data)
        cpu = self.m.cpu
        if address == COMPILED_HANDLER:
            key = self.m.u32(TCB_CURRENT), cpu.reg(13), cpu.reg(14) & ~1
            if event := self.display_frames.get(key):
                event["document_before"] = self.document_view()

    def observe_presenter_return(self, uc, address, width, data):
        event = self.display_frames.get((self.m.u32(TCB_CURRENT), self.m.cpu.reg(13), address))
        super().observe_presenter_return(uc, address, width, data)
        if event and "document_before" in event:
            document = self.document_view()
            event["document_after"] = document
            if document and document != event["document_before"]:
                self.row["installed_browser_document"] = document

    def view_id(self):
        view = active_view(self.m.memory)
        return view[0] if view else None

    def document_view(self):
        index = self.m.u32(BROWSER_VIEW_INDEX)
        if not 1 <= index <= 16:
            return None
        document = BROWSER_VIEWS + 612 * index
        if self.m.read(document - 0x6C, 1) != b"\x01":
            return None
        table = self.m.u32(document)
        return dict(index=index, tag_table=table) if table else None

    def browser_document(self):
        # Same foreground and active wrapper checks as the native browser text target.
        states = self.m.read(0x032E63A8, 81)[::20]
        foreground = next((i for i, state in enumerate(states) if state in (5, 9)), None)
        if foreground == 1 and states[1] == 5 and self.view_id() == 1:
            return self.document_view()
        return None

    def observe_ui(self, _uc, address, _width, _data):
        cpu = self.m.cpu
        r0, r1 = cpu.reg(0), cpu.reg(1)
        if address == INPUT_ROUTER:
            if r1 in (0x1680, 0x1684):
                self.contact_events.add((r0, r1))
            return
        if not self.submitting:
            return
        if address == ADDRESS_COMMIT:
            self.row["native_address_commit"] = self.read_string(cpu.reg(4) + 6)
        elif address == BROWSER_EVENT and self.ram(r0, 2) == b"\x0b\x00":
            url = self.read_string(self.word(r0 + 4))
            if url and url not in self.row["browser_urls"]:
                self.row["browser_urls"].append(url)
        elif address == BROWSER_PAINT and not self.row.get("matched_browser_paint"):
            document = self.browser_document()
            if document and self.row["presentation"]:
                target = cpu.reg(14) & ~1
                key = self.m.u32(TCB_CURRENT), cpu.reg(13), target
                matched = document == self.row.get("installed_browser_document")
                for (task, sp, _), event in self.display_frames.items():
                    if task == key[0] and 0 < sp - key[1] < 0x2000 and "document_before" in event:
                        matched |= document != event["document_before"]
                self.paint_calls[key] = document, self.frame(), matched
                if target not in self.paint_returns:
                    self.paint_returns.add(target)
                    self.m.uc.hook_add(UC_HOOK_CODE, self.observe_paint_return, begin=target, end=target)

    def observe_paint_return(self, _uc, address, _width, _data):
        key = self.m.u32(TCB_CURRENT), self.m.cpu.reg(13), address
        call = self.paint_calls.pop(key, None)
        if call is None:
            return
        document, before, matched = call
        if document != self.browser_document():
            return
        after = self.frame()
        if (not before["available"] or not after["available"] or before["sha256"] == after["sha256"]
                or before["pixel_writes"] >= after["pixel_writes"]):
            return
        field = "matched_browser_paint" if matched else "browser_paint_candidate"
        if field not in self.row:
            png = "browser-paint.png" if matched else "browser-paint-candidate.png"
            self.row[field] = dict(document=document, before=before, after=self.frame(png))

    def step(self, stage, typing=None):
        if perf_counter() - self.started >= self.args.seconds:
            raise TimeLimit(stage)
        result = self.run_quantum()
        if typing is not None:
            result = typing.after_run(result)
        if result != "budget_exhausted":
            raise RuntimeError(f"{stage} stopped with {result} at PC 0x{self.m.cpu.reg(15):08X}")

    def wait(self, stage, ready, *, typing=None, sample=1):
        for n in range(40000):
            if n % sample == 0 and (value := ready()):
                return value
            self.step(stage, typing)
        if value := ready():
            return value
        raise TimeLimit(f"{stage}, last bound view {self.view_id()}")

    def press(self, name):
        self.contact_events.clear()
        keypad = self.m.board.keypad
        logical = KEY_LOGICAL_CODES[name]
        event = dict(key=name, view=self.view_id(), press=False, release=False)
        self.row["contacts"].append(event)
        keypad.set_host_key(name, True)
        try:
            event["press"] = self.wait(f"{name} press", lambda: (logical, 0x1680) in self.contact_events)
        finally:
            keypad.set_host_key(name, False)
        event["release"] = self.wait(f"{name} release", lambda: (logical, 0x1684) in self.contact_events)
        # Route acknowledgement can precede the view update.
        for _ in range(128):
            self.step(f"{name} release settle")

    def capture(self, stage):
        self.row["lcd"][stage] = dict(self.frame(stage + ".png"), native_view=self.view_id())
        print(f"[L3 {self.row['case']}] {stage}", flush=True)

    def bound_view_except(self, *ignored):
        view = self.view_id()
        return view if view not in (None, PENDING_VIEW, *ignored) else None

    def open_wap(self):
        self.capture("restored")
        view = self.wait("infrared notification", self.bound_view_except)
        self.row["initial_view"] = view
        for _ in range(2):
            if view not in IR_NOTICES:
                break
            self.capture(f"infrared-notice-{view}")
            self.press("back")
            view = self.wait("infrared dismissal", lambda: self.bound_view_except(view))
        self.row["view_after_dismissal"] = view
        self.capture("after-infrared")
        if view in (266, 267):
            self.press("back")
            self.wait("leave Tools", lambda: self.view_id() in (HOME, MAIN_MENU))
            view = self.view_id()
        if view == HOME:
            self.press("select")
            self.wait("open icon menu", lambda: self.view_id() == MAIN_MENU)
        elif view != MAIN_MENU:
            raise ValueError(f"Unexpected view after infrared dismissal: {view}")

        for _ in range(12):
            selected, target = self.icon_selection()
            if selected == target:
                break
            row, column = divmod(selected, 3)
            want_row, want_column = divmod(target, 3)
            if column != want_column:
                self.press("right" if column < want_column else "left")
            else:
                self.press("down" if row < want_row else "up")
            self.wait("icon selection change", lambda: self.view_id() == MAIN_MENU
                      and self.icon_selection()[0] != selected)
        else:
            raise RuntimeError("WAP icon was not reached")
        self.press("select")
        self.wait("open WAP", self.wap_selection)
        self.capture("wap-menu")

    def icon_selection(self):
        count, selected, depth = self.m.read(0x032D266A, 3)
        if not 1 <= count <= 12 or selected >= count or depth != 1:
            raise ValueError("Unexpected native main menu layout")
        items = unpack(f"<{count}H", self.m.read(0x032D2642, 2 * count))
        if items.count(WAP_ITEM) != 1:
            raise ValueError("WAP is absent from the native main menu")
        return selected, items.index(WAP_ITEM)

    def wap_selection(self):
        current = active_view(self.m.memory)
        if current and current[0] == WAP_MENU:
            selected, _, _, last = unpack("<4H", self.m.read(current[1] + 44, 8))
            if 3 <= last <= 5 and selected <= last:
                return (selected, last)
        return None

    def changed_wap_row(self, previous):
        current = self.wap_selection()
        return current if current and current[0] != previous else None

    def editor(self):
        target = focused_text_target(self.m)
        if target and (target["kind"], target["view"], target["id"]) == ("native_editor", 346, 109):
            raw = self.m.read(target["buffer"], target["count"])
            return raw[1:].decode("utf-16-be") if raw.startswith(b"\x80") else raw.decode("ascii")
        return None

    def enter_address(self):
        # Native WAP331 selection 3 owns the Enter address command.
        selected, last = self.wap_selection()
        for _ in range(last):
            if selected == ADDRESS_ROW:
                break
            previous = selected
            self.press("down" if selected < ADDRESS_ROW else "up")
            selected, _ = self.wait("WAP selection change", lambda: self.changed_wap_row(previous))
        if selected != ADDRESS_ROW:
            raise ValueError("Enter address was not reached")
        self.press("select")
        self.wait("address editor", lambda: self.editor() is not None, sample=16)
        self.capture("address-editor")

        prefix = self.editor()
        if prefix not in ("http://", ""):
            raise ValueError(f"Unexpected initial address field: {prefix!r}")
        for size in range(len(prefix) - 1, -1, -1):
            self.press("back")
            self.wait("remove address prefix", lambda: self.editor() == prefix[:size], sample=16)
        url = self.row["url"]
        typing = NativeTextInput(self.m)
        try:
            typing.set_enabled(True)
            entry = typing.queue_text(url)
            if entry["rejected"]:
                raise ValueError(f"Address input refused: {entry['rejected']}")
            self.wait("type exact local URL", lambda: not typing.pending and not typing.busy
                      and self.editor() == url, typing=typing, sample=16)
        finally:
            self.row["typing"] = dict(typing.counts)
            typing.close(disposing=typing.busy)
        self.row["entered_url"] = self.editor()
        self.capture("before-submit")

    def navigate(self, settle):
        try:
            self.open_wap()
            self.enter_address()
            self.submitting = True
            self.press("select")
            self.wait("native address confirmation", lambda: "native_address_commit" in self.row
                      or self.row["url"] in self.row["browser_urls"] or self.row["presentation"])
            self.row["submitted"] = True
            for epoch in range(settle):
                self.step("browser observation")
                if epoch % 256 == 0 and "browser_foreground" not in self.row and self.row["presentation"]:
                    if document := self.browser_document():
                        self.row["browser_foreground"] = document
                        self.capture("browser-foreground")
                if "matched_browser_paint" in self.row and epoch >= 512:
                    # Retain the first confirmed paint and a final LCD projection.
                    break
        finally:
            self.capture("after")
            self.row["browser_app_state_after"] = self.m.read(0x032E63BC, 1)[0]
            self.row["nor_operations"] = self.storage_progress()["nor_operations"]
            self.row["epochs"] = self.state["quanta"]
            self.row["wall_seconds"] = round(perf_counter() - self.started, 2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Verified C2/finished.ppst beside its receipt and profile")
    parser.add_argument("out", type=Path, help="New directory for navigation-results.json and LCD captures")
    parser.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    parser.add_argument("--seconds", type=int, default=900, help="Wall budget per case (default 900)")
    parser.add_argument("--settle-epochs", type=int, default=40000, help="L3 epochs to observe after submission")
    parser.add_argument("--plan", action="store_true", help="Verify the handoff without running firmware")
    args = parser.parse_args(argv)
    if args.firmware is None or min(args.seconds, args.settle_epochs) < 1:
        parser.error("Supply firmware and positive execution budgets")
    firmware_path = args.firmware.resolve()
    firmware = firmware_path.read_bytes()
    validate_image(firmware)
    snapshot, out = args.snapshot.resolve(), args.out.resolve()
    receipt, archive = validate_handoff(snapshot, firmware)
    cases = (("rom-control", "file://a_default.XHTML", CONTROL, firmware[0xA17DEB:0xA189D3]),
             ("c2", "file:" + TARGET, TARGET, archive))
    plan = dict(lineage="L3", route="infrared dismissal / WAP / Enter address",
                firmware_sha256=digest(firmware), checkpoint_sha256=receipt["finished_snapshot_sha256"],
                seconds_per_case=args.seconds, settle_epochs=args.settle_epochs,
                cases={name: dict(url=url, path=path, body_sha256=digest(body))
                       for name, url, path, body in cases})
    if args.plan:
        print(json.dumps(plan, indent=2))
        return 0
    os.environ["OT756_FIRMWARE"] = str(firmware_path)
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for name, url, path, expected in cases:
        row = dict(lineage="L3", case=name, url=url, opens=[], dispatch=[], dispatch_rejections=[],
                   local_errors=[], presentation=[], contacts=[], lcd={}, browser_urls=[])
        options = SimpleNamespace(snapshot=snapshot, out=out / name, case="active-wap", directory="HTML",
                                  seconds=args.seconds, resume=False, omit_type=True, fast_nor=False,
                                  epoch_policy="runtime-default")
        audit = None
        try:
            audit = WapNavigation(options, row, expected)
            audit.navigate(args.settle_epochs)
        except (RuntimeError, UcError, ValueError, TimeLimit) as error:
            if not row.get("java_boundary"):
                row["diagnostic"] = str(error)
        finally:
            if audit is not None:
                dispose(audit.m)
        row["result"] = outcome(row, path)
        results.append(row)
        atomic_json(out / "navigation-results.json", dict(plan, results=results))
        print(f"[L3 {name}] {row['result']}", flush=True)
    return 0 if results[0]["result"] == "rendered" and results[1]["result"] in {
        "rendered", "rejected", "java-path-reached"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
