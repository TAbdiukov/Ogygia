"""Follow an XHTML link in stock Openwave from the retained L3 editor state."""

import argparse
import json
import os
from pathlib import Path
from shutil import copyfile
from struct import pack, unpack
from time import perf_counter
from types import SimpleNamespace
from zipfile import ZipFile

from unicorn import UC_HOOK_CODE, UcError

from audit_ot756_openwave_lookup import CONTROL, TARGET, validate_handoff
from audit_ot756_openwave_render import JAVA_BOUNDARIES, PARSER, Navigation
from audit_ot756_openwave_wap import (
    BROWSER_COMMAND_EPOCHS, BROWSER_GO_TO_URL, GO_TO_URL_EDITOR, MENU_HIGHLIGHT_EPOCHS,
    WapNavigation, active_view, address_form_selection, browser_lifecycle, outcome,
    validate_editor_checkpoint,
)
from audit_ot756_provider_receive import TCB_CURRENT, TimeLimit, digest
from ot756.firmware import validate_image
from ot756.state import dispose
from ot756.text_input import BOUNDARY, NativeTextInput
from ot756.text_targets import BROWSER_VIEWS
from ot756_campaign.receive_campaign import atomic_json
from trace_ot756_openwave_navigation import queue_navigation


SOURCE_URL = "http://example.test/ogygia-local-link.xhtml"
REQUEST_QUEUE = 0x03392BA4
# Crop of the painted Confirm label in modal 481 from the L3 v7 and link captures.
EDITOR_CONFIRM_SHA256 = "e92841f9c126c1ded0b00880cb9f7bb980fc2c93ee9283a532d478949babf1c1"
# The selected XHTML anchor branch retains the tag in R5. The action
# dispatcher takes its tag in R0 and also accepts anchors and GO actions.
ACTIVATION_REGISTERS = {0x03EB9490: 5, 0x03EC1778: 0}


def link_page(url):
    return (f'<html xmlns="http://www.w3.org/1999/xhtml">'
            f'<head><title>Local link check</title></head>'
            f'<body><p><a href="{url}">Open target</a></p></body></html>').encode("ascii")


def editor_confirm_visible(projection):
    if not projection["available"] or (projection["width"], projection["height"]) != (128, 160):
        return False
    rgb = projection["rgb"]
    left_label = b"".join(rgb[y * 128 * 3:(y * 128 + 56) * 3] for y in range(143, 160))
    return digest(left_label) == EDITOR_CONFIRM_SHA256


def validate_link_checkpoint(directory, firmware, handoff, archive, stage):
    checkpoint_sha = validate_editor_checkpoint(directory, firmware, handoff, archive)
    with ZipFile(directory / "checkpoint.ppst") as snapshot:
        ram = snapshot.read("memory/03000000.bin")

    def read(address, size):
        offset = address - 0x03000000
        return ram[offset:offset + size]

    view = active_view(SimpleNamespace(read=read))
    expected = GO_TO_URL_EDITOR if stage == "editor" else 1
    if view is None or view[0] != expected:
        raise ValueError(f"The {stage} checkpoint must bind native view {expected}")
    if stage == "form" and browser_lifecycle(read)["app_state"] != 5:
        raise ValueError("The form checkpoint must have the browser in the foreground")
    return checkpoint_sha


class LinkNavigation(WapNavigation):
    def __init__(self, options, row, expected):
        super().__init__(options, row, expected)
        self.link_tag = None
        self.row["go_to_url_reentered"] = False
        for address in ACTIVATION_REGISTERS:
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe_link, begin=address, end=address)

    def observe_ui(self, uc, address, width, data):
        if address == BROWSER_GO_TO_URL:
            self.row["go_to_url_reentered"] = True
            self.m.pending = ("stop", "unexpected_go_to_url")
            uc.emu_stop()
            return
        super().observe_ui(uc, address, width, data)

    def observe_navigation(self, uc, address, width, data):
        if address in JAVA_BOUNDARIES:
            self.row["java_stage"] = "target" if self.submitting else "setup"
            Navigation.observe_navigation(self, uc, address, width, data)
        elif self.submitting:
            if address == PARSER and self.matches_input(self.m.cpu.reg(1)):
                self.row["target_body_matches"] = True
            super().observe_navigation(uc, address, width, data)

    def anchor_url(self, handle):
        tag = self.browser_allocation(handle, 28)
        if not tag:
            return None
        fields = self.ram(tag[0], 28)
        if not fields or not fields[12] & 1:
            return None
        kind = fields[0]
        if kind not in (0x0A, 0x17):
            return None
        offset = 0 if kind == 0x0A else 0x1C
        action = self.browser_allocation(self.word(tag[0] + 24), offset + 4)
        if action and (href := self.browser_allocation(self.word(action[0] + offset), 1)):
            return self.read_string(href[0])
        return None

    def link_position(self):
        doc = self.browser_document()
        if not doc:
            return None
        pointer = BROWSER_VIEWS + 612 * doc["index"]
        handle, count, selected = unpack("<Ihh", self.ram(pointer, 8))
        table = self.browser_allocation(handle, count * 4) if 0 < count <= 256 else None
        if not table or not -1 <= selected < count:
            return None
        tags = unpack(f"<{count}I", self.ram(table[0], count * 4))
        for index, tag in enumerate(tags):
            if self.anchor_url(tag) == self.row["url"]:
                return selected, index, tag
        return None

    def observe_link(self, _uc, address, _width, _data):
        if self.link_tag is None or self.submitting:
            return
        tag = self.browser_allocation(self.link_tag, 28)
        register = ACTIVATION_REGISTERS[address]
        if tag and self.m.cpu.reg(register) == tag[0] and self.anchor_url(self.link_tag) == self.row["url"]:
            self.row["anchor_activation_epoch"] = self.state["quanta"]
            self.row["anchor_activation_site"] = f"0x{address:08X}"
            self.row["submitted"] = self.submitting = True

    def editor_exit_state(self):
        if form := self.address_form():
            return form
        if self.view_id() == GO_TO_URL_EDITOR and editor_confirm_visible(self.m.board.lcd.projection()):
            return "modal-confirm"
        return None

    def inline_edit_ended(self):
        events = self.row["browser_edit_events"]
        return not events[-1]["active"] and self.address_form() in ("edit", "confirm")

    def finish_editor(self):
        self.row["checkpoint_opened_go_to_url"] = True
        # Preserve the known form provenance for the inherited UI readers.
        self.row.update(self.state["openwave_editor"])
        if self.view_id() == GO_TO_URL_EDITOR:
            if self.editor() is None:
                raise ValueError("Restored checkpoint lacks the native address field")
            self.capture("retained-editor")
            # The bound editor can still show the parent form's Edit key.
            # Its first contact brings up the modal; wait for the actual
            # Confirm label before sending a second left-softkey contact.
            if address_form_selection(self.m.board.lcd.projection()) == "edit":
                self.press("left_soft")
            form = self.wait("modal Confirm or returned browser form", self.editor_exit_state,
                             sample=16, epochs=MENU_HIGHLIGHT_EPOCHS)
            if form == "modal-confirm":
                self.capture("modal-confirm-ready")
                self.press("left_soft")
        elif self.view_id() == 1:
            self.capture("retained-browser-form")
        else:
            raise ValueError("Restored checkpoint does not bind the editor or browser form")

        form = self.wait("browser form after modal confirmation", self.address_form,
                         sample=16, epochs=BROWSER_COMMAND_EPOCHS)
        if form == "inline-edit":
            self.capture("inline-end-ready")
            self.press("left_soft")
            self.wait("native inline edit ended", self.inline_edit_ended,
                      sample=16, epochs=BROWSER_COMMAND_EPOCHS)
        self.row["browser_document_before_fixture"] = self.wait(
            "foreground browser document after editing", self.browser_document,
            sample=16, epochs=BROWSER_COMMAND_EPOCHS)
        self.capture("browser-ready")

    def receive_boundary(self, guard):
        owner = None
        token = object()

        def observe(uc, _address, _width, _data):
            nonlocal owner
            if self.m.pending is None and self.m.u32(TCB_CURRENT) == self.state["owner"]:
                if frame := guard._safe_boundary():
                    if frame["kind"] == "editor" and self.browser_document():
                        owner = frame
                        self.m.pending = ("stop", token)
                        uc.emu_stop()

        hook = self.m.uc.hook_add(UC_HOOK_CODE, observe, begin=BOUNDARY, end=BOUNDARY)
        try:
            for _ in range(BROWSER_COMMAND_EPOCHS):
                result = self.run_quantum()
                if result is token:
                    return owner
                if result != "budget_exhausted":
                    raise RuntimeError(f"GUI receive stopped with {result}")
                self.wait_after_quantum("safe GUI receive for link fixture")
        finally:
            self.m.uc.hook_del(hook)
        raise TimeLimit("No verified GUI receive for the link fixture")

    def deliver_page(self, page):
        # Same request and response ABI as trace_ot756_typed_response.
        # Supply the fixture in memory before scheduling the request worker.
        if self.ram(REQUEST_QUEUE + 4, 2) != bytes(2):
            raise ValueError("The browser already has a queued request")
        queue_navigation(self.m, self.scratch, SOURCE_URL, self.invoke_navigation)
        if self.ram(REQUEST_QUEUE + 4, 2) != b"\x01\x00":
            raise ValueError("The browser did not queue one fixture request")
        request = self.invoke_navigation(0x03EF1040, REQUEST_QUEUE)
        record = self.browser_allocation(request, 0x50)
        url = self.browser_allocation(self.word(record[0] + 4), 1) if record else None
        if not url or self.read_string(url[0]) != SOURCE_URL:
            raise ValueError("The pending request has a different URL")
        headers = self.invoke_navigation(0x03ED3B78)
        self.m.write(self.scratch + 0x500, b"text/html\0")
        mime = self.invoke_navigation(0x03ED2A10, self.scratch + 0x500)
        body = self.invoke_navigation(0x03ECBDA8, len(page) + 1, 0)
        data = self.browser_allocation(body, len(page) + 1)
        if not (headers and mime and data):
            raise ValueError("The browser could not allocate the fixture response")
        self.invoke_navigation(0x03ED35B4, headers, 23, mime)
        # Reacquire the movable allocations after the last heap call.
        record = self.browser_allocation(request, 0x50)
        data = self.browser_allocation(body, len(page) + 1)
        if not (record and data):
            raise ValueError("The browser response allocations changed")
        self.m.write(record[0] + 64, pack("<H", 200))
        self.m.write(data[0], page + b"\0")
        self.invoke_navigation(0x03EF1B54, request, 0, headers, body, 0)
        self.row["fixture_response_delivered"] = True

    def install_page(self, page):
        guard = NativeTextInput(self.m)
        try:
            guard._validate_code()
            owner = self.receive_boundary(guard)
            context = self.m.cpu.save()
            original_sp = self.state["sp"]
            self.state["sp"] = (owner["sp"] - 32) & ~7
            try:
                extent = 0x580
                if (not owner["base"] < self.scratch < self.scratch + extent
                        <= self.state["sp"] - owner["reserve"]
                        or self.scratch < owner["output"] + 12 and owner["output"] < self.scratch + extent):
                    raise ValueError("The GUI stack cannot hold the fixture workspace")
                workspace = self.m.read(self.scratch, extent)
                self.deliver_page(page)
                guard._retained_owner(owner)
                self.m.write(self.scratch, workspace)
                self.m.cpu.restore(context)
            finally:
                self.state["sp"] = original_sp
        finally:
            guard.close()

    def follow(self, page, settle):
        first_nor = self.m.flash.completed_operations
        try:
            self.finish_editor()
            self.install_page(page)
            selected, index, tag = self.wait("native XHTML link", self.link_position,
                                              sample=16, epochs=BROWSER_COMMAND_EPOCHS)
            if selected != index:
                self.press("down" if selected < index else "up")
                selected, index, tag = self.wait(
                    "link focused", lambda: pos if (pos := self.link_position()) and pos[0] == pos[1] else None,
                    sample=16)
            self.capture("link-selected")
            self.row["selected_link"] = dict(index=index, href=self.anchor_url(tag))
            self.link_tag = tag
            self.press("select")
            self.wait("native anchor activation", lambda: self.submitting, sample=16)
            for _ in range(settle):
                if link_outcome(self.row, self.row["path"]) in {"rendered", "rejected"}:
                    break
                self.step("observe local-link target")
        finally:
            self.capture("after")
            self.row["nor_operations_after_resume"] = self.m.flash.completed_operations - first_nor
            self.row["wall_seconds"] = round(perf_counter() - self.started, 2)


def link_outcome(row, path):
    if row.get("java_boundary"):
        return "java-path-reached"
    if row.get("go_to_url_reentered") or "anchor_activation_epoch" not in row:
        return "inconclusive"
    result = outcome(row, path)
    if result == "inconclusive" and any(error["url"] == row["url"] for error in row["local_errors"]):
        return "rejected"
    if result in ("rendered", "compiled-display-unverified") and not row.get("target_body_matches"):
        return "inconclusive"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Durable C2/finished.ppst and its original handoff files")
    parser.add_argument("out", type=Path, help="New output directory")
    resume = parser.add_mutually_exclusive_group(required=True)
    resume.add_argument("--resume-editor", type=Path, help="Retained C2 modal editor checkpoint directory")
    resume.add_argument("--resume-form", type=Path, help="Retained C2 browser form after modal confirmation")
    parser.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    parser.add_argument("--seconds", type=int, default=900, help="Wall limit per case")
    parser.add_argument("--settle-epochs", type=int, default=24000, help="L3 epochs after anchor activation")
    parser.add_argument("--plan", action="store_true", help="Verify the handoffs without guest execution")
    args = parser.parse_args(argv)
    if args.firmware is None or min(args.seconds, args.settle_epochs) < 1:
        parser.error("Supply firmware and positive execution budgets")
    firmware = args.firmware.resolve()
    resume_stage = "editor" if args.resume_editor is not None else "form"
    snapshot, retained, out = (path.resolve() for path in (args.snapshot, args.resume_editor or args.resume_form,
                                                          args.out))
    image = firmware.read_bytes()
    validate_image(image)
    handoff, archive = validate_handoff(snapshot, image)
    resume_sha = validate_link_checkpoint(retained, image, handoff, archive, resume_stage)
    cases = (("rom-control", "file://a_default.XHTML", CONTROL, image[0xA17DEB:0xA189D3]),
             ("c2", "file:" + TARGET, TARGET, archive))
    plan = dict(lineage="L3", route="original XHTML anchor, activated by handset Select",
                fixture_source=SOURCE_URL, fixture_delivery="controlled in-memory HTML response",
                resume_stage=resume_stage, resume_checkpoint_sha256=resume_sha,
                checkpoint_sha256=handoff["finished_snapshot_sha256"],
                firmware_sha256=digest(image), seconds=args.seconds, settle_epochs=args.settle_epochs,
                cases={name: dict(url=url, path=path, target_sha256=digest(body),
                                  link_page_sha256=digest(link_page(url))) for name, url, path, body in cases})
    if resume_stage == "editor":
        plan["editor_checkpoint_sha256"] = resume_sha
    if args.plan:
        print(json.dumps(plan, indent=2))
        return 0

    os.environ["OT756_FIRMWARE"] = str(firmware)
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for name, url, path, expected in cases:
        case_out = out / name
        case_out.mkdir()
        for filename in ("checkpoint.ppst", "checkpoint.json"):
            copyfile(retained / filename, case_out / filename)
        page = link_page(url)
        (case_out / "link.xhtml").write_bytes(page)
        row = dict(lineage="L3", case=name, url=url, path=path, opens=[], dispatch=[], dispatch_rejections=[],
                   local_errors=[], presentation=[], contacts=[], lcd={}, browser_urls=[],
                   submitted=False, target_body_matches=False)
        options = SimpleNamespace(snapshot=snapshot, out=case_out, case="active-wap", directory="HTML",
                                  seconds=args.seconds, resume=True, omit_type=True, fast_nor=False,
                                  epoch_policy="runtime-default")
        audit = None
        interrupted = False
        try:
            audit = LinkNavigation(options, row, expected)
            audit.follow(page, args.settle_epochs)
        except KeyboardInterrupt:
            row["diagnostic"] = "Interrupted by Ctrl+C"
            interrupted = True
        except (RuntimeError, UcError, ValueError, TimeLimit) as error:
            if not row.get("java_boundary"):
                row["diagnostic"] = str(error)
        finally:
            if audit is not None:
                dispose(audit.m)
        row["result"] = link_outcome(row, path)
        results.append(row)
        atomic_json(out / "navigation-results.json", dict(plan, results=results))
        print(f"[L3 {name}] {row['result']}", flush=True)
        if interrupted:
            return 130
    return 0 if all(row["result"] in {"rendered", "rejected", "java-path-reached"} for row in results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
