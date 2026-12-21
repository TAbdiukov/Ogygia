"""Follow an XHTML link in stock Openwave from the retained L3 editor state."""

import argparse
import json
import os
from pathlib import Path
from shutil import copyfile
from struct import unpack
from time import perf_counter
from types import SimpleNamespace
from zipfile import ZipFile

from unicorn import UC_HOOK_CODE, UcError

from audit_ot756_openwave_lookup import CONTROL, TARGET, validate_handoff
from audit_ot756_openwave_render import (
    DISPATCH, JAVA_BOUNDARIES, LOCAL_ERROR, PARSER, PARSER_EXIT, PRESENTERS, Navigation,
)
from audit_ot756_openwave_wap import (
    BROWSER_COMMAND_EPOCHS, BROWSER_GO_TO_URL, BROWSER_MENU_BADGES, GO_TO_URL_EDITOR, MENU_HIGHLIGHT_EPOCHS,
    WapNavigation, active_view, address_form_selection, browser_lifecycle, browser_menu_badge, outcome,
    validate_editor_checkpoint,
)
from audit_ot756_provider_receive import TCB_CURRENT, TimeLimit, digest
from ot756.firmware import validate_image
from ot756.state import dispose
from ot756.text_input import BOUNDARY, NativeTextInput
from ot756.text_targets import BROWSER_DISPATCH_BUSY, BROWSER_VIEWS
from ot756_campaign.receive_campaign import atomic_json
from phoneemu.savestates import save_state


SOURCE_URL = "file://a_wap.xhtml"
ROM_CONTROL_URL = "file://a_default.XHTML"
# The native URI normalizer treats the two-slash filenames as authorities.
CANONICAL_URLS = {
    SOURCE_URL: "file://a_wap.xhtml/",
    ROM_CONTROL_URL: "file://a_default.xhtml/",
}
SOURCE_ROM = slice(0xA37B5F, 0xA382E1)
REQUEST_QUEUE = 0x03392BA4
REQUEST_RETRY = 0x03392B9C
BROWSER_EVENT_QUEUE = 0x03396DBC
BROWSER_GUI_PUMP = 0x03E6E424
BROWSER_GUI_PUMP_DISABLED = 0x032FC08A
BROWSER_GUI_PUMP_ENABLED = 0x032FBF10
BROWSER_GUI_CALLBACK_BUSY = 0x032FC0FD
WORKER_EVENT_PACKET = (0x52, 1, 0)
LOCAL_ENQUEUE = 0x03EF13D4
LOCAL_WORKER_EVENT = 0x03EF0C56
LOCAL_WORKER_CONTINUATION = 0x03EF0CD6
LOCAL_RESPONSE = 0x03EF1900
COMPILED_ADMISSION_RETURN = 0x03EC7500
COMPILED_PRESENTER = 0x03F329A4
PRESENTER_DISCARD = 0x03F329FC
# The form paints Cancel on the right once inline editing has ended.
FORM_CANCEL_SHA256 = "aaa183c7b4880f332738549776ac711d6afec692ad8c094796d0a63b393be19a"
# Crop of the painted Confirm label in modal 481 from the L3 v7 and link captures.
EDITOR_CONFIRM_SHA256 = "e92841f9c126c1ded0b00880cb9f7bb980fc2c93ee9283a532d478949babf1c1"
# The selected XHTML anchor branch retains the tag in R5. The action
# dispatcher takes its tag in R0 and also accepts anchors and GO actions.
ACTIVATION_REGISTERS = {0x03EB9490: 5, 0x03EC1778: 0}


def matches_browser_url(expected, observed):
    return observed is not None and observed in (expected, CANONICAL_URLS.get(expected))


def link_page(url):
    return (f'<html xmlns="http://www.w3.org/1999/xhtml">'
            f'<head><title>Local link check</title></head>'
            f'<body><p><a href="{url}">Open target</a></p></body></html>').encode("ascii")


def pad_link_page(page, original):
    if not original or len(page) > len(original):
        raise ValueError("The link page exceeds the stock source extent")
    return page.ljust(len(original), b" ")


def softkey_matches(projection, x0, x1, expected):
    if not projection["available"] or (projection["width"], projection["height"]) != (128, 160):
        return False
    rgb = projection["rgb"]
    label = b"".join(rgb[(y * 128 + x0) * 3:(y * 128 + x1) * 3] for y in range(143, 160))
    return digest(label) == expected


def editor_confirm_visible(projection):
    return softkey_matches(projection, 0, 56, EDITOR_CONFIRM_SHA256)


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
    def __init__(self, options, row, expected, original_source):
        super().__init__(options, row, expected)
        self.link_tag = None
        self.original_source = original_source
        self.fixture_request = None
        self.fixture_payload = None
        self.fixture_parser_frame = None
        self.fixture_frame_restored = False
        self.row["fixture"] = {}
        self.row["go_to_url_reentered"] = False
        for address in (LOCAL_ENQUEUE, LOCAL_WORKER_EVENT, LOCAL_WORKER_CONTINUATION, LOCAL_RESPONSE,
                        COMPILED_ADMISSION_RETURN, PRESENTER_DISCARD):
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe_navigation, begin=address, end=address)
        for address in ACTIVATION_REGISTERS:
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe_link, begin=address, end=address)

    def observe_ui(self, uc, address, width, data):
        if address == BROWSER_GO_TO_URL:
            self.row["go_to_url_reentered"] = True
            self.row["unexpected_go_to_url_query"] = self.read_string(self.m.cpu.reg(2))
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
        elif self.fixture_request is not None or self.fixture_payload is not None:
            self.observe_fixture(address)

    def fixture_enqueued(self, request):
        # The firmware has normalized request+4 by the time it calls the
        # enqueue routine. Bind the fixture before the next browser event.
        record = self.browser_allocation(request, 0x58)
        source = self.browser_allocation(self.word(record[0] + 4), 1) if record else None
        raw = self.ram(source[0], min(source[1], 100)) if source else b""
        text, terminator, _ = raw.partition(b"\0")
        url = text.decode("ascii", "replace") if terminator else None
        fixture = self.row["fixture"]
        if matches_browser_url(SOURCE_URL, url):
            self.fixture_request = request
            fixture.update(queued_epoch=self.state["quanta"], queued_url=url,
                           request_controller=self.word(record[0] + 0x54))
        else:
            fixture["other_queued_url"] = url

    def observe_fixture(self, address):
        cpu = self.m.cpu
        fixture = self.row["fixture"]
        if address == LOCAL_ENQUEUE and self.fixture_request is None:
            self.fixture_enqueued(cpu.reg(0))
        elif self.fixture_request is None:
            return
        elif address == LOCAL_WORKER_EVENT:
            fixture.setdefault("worker_event", dict(epoch=self.state["quanta"], task=self.m.u32(TCB_CURRENT)))
        elif (address == LOCAL_WORKER_CONTINUATION and "worker_event" in fixture
              and ("local_response_epoch" in fixture or "local_error" in fixture)):
            fixture.setdefault("worker_continuation_epoch", self.state["quanta"])
        elif address == LOCAL_RESPONSE and cpu.reg(0) == self.fixture_request:
            fixture["local_response_epoch"] = self.state["quanta"]
        elif address == LOCAL_ERROR and cpu.reg(0) == self.fixture_request:
            fixture["local_error"] = cpu.reg(1)
        elif address == PARSER and self.fixture_payload is not None and "local_response_epoch" in fixture:
            body = self.browser_allocation(cpu.reg(1), len(self.original_source))
            if not body or not len(self.original_source) <= body[1] <= len(self.original_source) + 2:
                return
            pointer, size = body
            if self.ram(pointer, size) != self.original_source.ljust(size, b"\0"):
                return
            # Substitute only the verified stock help buffer, once, at the
            # original compiler boundary. Native loading and dispatch continue.
            self.m.write(pointer, self.fixture_payload)
            self.fixture_payload = None
            self.fixture_parser_frame = (self.m.u32(TCB_CURRENT), cpu.reg(13) - 16, cpu.reg(2))
            fixture["parser_epoch"] = self.state["quanta"]
        elif address in PARSER_EXIT and self.fixture_parser_frame is not None:
            task, sp, out = self.fixture_parser_frame
            if (task, sp) == (self.m.u32(TCB_CURRENT), cpu.reg(13)):
                fixture["parser_return"] = cpu.reg(0)
                fixture["document_handle"] = self.word(out)
                self.fixture_parser_frame = None
        elif document := fixture.get("document_handle"):
            if address == DISPATCH:
                request = self.browser_allocation(cpu.reg(0), 0x58)
                if request and self.word(request[0] + 40) == document:
                    fixture["dispatch"] = dict(status=cpu.reg(1), mime_class=self.ram(request[0] + 60, 1)[0])
            elif address in PRESENTERS and cpu.reg(1) == document:
                event = dict(routine=PRESENTERS[address], epoch=self.state["quanta"])
                if address == COMPILED_PRESENTER:
                    control = self.browser_allocation(cpu.reg(0), 0xE4)
                    event["controller_display_gate"] = self.word(control[0] + 0xE0) if control else None
                fixture.setdefault("presentation", []).append(event)
            elif address == COMPILED_ADMISSION_RETURN and self.word(cpu.reg(13) + 0xA4) == document:
                fixture["admission_return"] = cpu.reg(0)
            elif address == PRESENTER_DISCARD and cpu.reg(4) == document:
                fixture["presenter_discarded"] = True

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
            if matches_browser_url(self.row["url"], self.anchor_url(tag)):
                return selected, index, tag
        return None

    def observe_link(self, _uc, address, _width, _data):
        if self.link_tag is None or self.submitting:
            return
        tag = self.browser_allocation(self.link_tag, 28)
        register = ACTIVATION_REGISTERS[address]
        if (tag and self.m.cpu.reg(register) == tag[0]
                and matches_browser_url(self.row["url"], self.anchor_url(self.link_tag))):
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

    def dismiss_address_form(self):
        form_document = self.row["browser_document_before_fixture"]

        def cancel_visible():
            return (self.address_form() in ("edit", "confirm")
                    and softkey_matches(self.m.board.lcd.projection(), 64, 128, FORM_CANCEL_SHA256))

        def returned_document():
            document = self.browser_document()
            return document if document and document != form_document and self.address_form() is None else None

        self.wait("Go To URL Cancel softkey", cancel_visible, sample=16, epochs=MENU_HIGHLIGHT_EPOCHS)
        self.press("right_soft")
        self.row["browser_document_before_fixture"] = self.wait(
            "Go To URL form dismissed", returned_document, sample=16, epochs=BROWSER_COMMAND_EPOCHS)
        self.row["address_form_document"] = form_document
        self.capture("address-form-dismissed")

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
        if self.ram(REQUEST_QUEUE + 4, 2) != bytes(2):
            raise ValueError("The browser already has a queued request")
        controller = self.invoke_navigation(0x03EC66E8)
        self.m.write(self.scratch + 0x500, SOURCE_URL.encode("ascii") + b"\0")
        url = self.invoke_navigation(0x03ED2A10, self.scratch + 0x500)
        if not (controller and url):
            raise ValueError("The browser could not allocate the local fixture request")
        # The native browser uses selector 6 for local navigation (03EC2FE2).
        self.fixture_payload = page
        self.invoke_navigation(0x03EFBC60, controller, 6, url)
        if self.fixture_request is None:
            observed = self.row["fixture"].get("other_queued_url")
            raise ValueError(f"No matching local fixture request was enqueued (observed {observed!r})")

    def browser_schedule(self):
        request_count = int.from_bytes(self.ram(REQUEST_QUEUE + 4, 2), "little")
        queue = self.browser_allocation(self.word(REQUEST_QUEUE), 4) if request_count else None
        request = self.word(queue[0]) if queue else None
        event_count = int.from_bytes(self.ram(BROWSER_EVENT_QUEUE, 2), "little")
        packets = self.ram(BROWSER_EVENT_QUEUE + 4, event_count * 8) if 0 < event_count <= 200 else b""
        events = [unpack("<HHI", packets[i:i + 8]) for i in range(0, len(packets), 8)]
        return dict(request_count=request_count, request_head=request,
                    request_retry=self.word(REQUEST_RETRY),
                    event_count=event_count, worker_events=events.count(WORKER_EVENT_PACKET),
                    dispatch_busy=self.word(BROWSER_DISPATCH_BUSY),
                    wrapper_callback_busy=int.from_bytes(self.ram(BROWSER_GUI_CALLBACK_BUSY, 1), "little"),
                    wrapper_disabled=int.from_bytes(self.ram(BROWSER_GUI_PUMP_DISABLED, 1), "little"),
                    wrapper_enabled=int.from_bytes(self.ram(BROWSER_GUI_PUMP_ENABLED, 1), "little"))

    def fixture_event_queued(self, schedule):
        return (schedule["request_count"] == 1 and schedule["request_head"] == self.fixture_request
                and schedule["worker_events"] == 1)

    def pump_fixture_event(self):
        fixture = self.row["fixture"]
        if "worker_event" in fixture:
            return
        schedule = self.browser_schedule()
        fixture["schedule_before_pump"] = schedule
        if not self.fixture_event_queued(schedule):
            raise RuntimeError("The browser did not retain the fixture request and its event 0x52")
        if (schedule["dispatch_busy"] or schedule["wrapper_callback_busy"]
                or schedule["wrapper_disabled"] == 1 or schedule["wrapper_enabled"] != 1):
            return  # The live GUI can process it after the input frame is restored.
        fixture["gui_pump_epoch"] = self.state["quanta"]
        self.invoke_navigation(BROWSER_GUI_PUMP)
        fixture["schedule_after_pump"] = self.browser_schedule()

    def await_fixture_event(self):
        fixture = self.row["fixture"]
        if "worker_event" not in fixture:
            schedule = self.browser_schedule()
            fixture["schedule_after_restore"] = schedule
            if (self.fixture_event_queued(schedule)
                    and self.browser_document() == self.row["browser_document_before_fixture"]
                    and browser_menu_badge(self.m.board.lcd.projection()) == BROWSER_MENU_BADGES[-1]):
                # A directional contact wakes the stock browser without selecting a row.
                self.press("up")
                fixture["browser_menu_wake"] = "up"
        self.wait("native browser request event 0x52", lambda: fixture.get("worker_event"),
                  sample=16, epochs=MENU_HIGHLIGHT_EPOCHS)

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
                try:
                    self.deliver_page(page)
                    guard._retained_owner(owner)
                    self.pump_fixture_event()
                finally:
                    if self.state["active"] is None:
                        guard._retained_owner(owner)
                        self.m.write(self.scratch, workspace)
                        self.m.cpu.restore(context)
                        self.fixture_frame_restored = True
            finally:
                self.state["sp"] = original_sp
        finally:
            guard.close()

    def foreground_fixture(self):
        fixture = self.row["fixture"]
        self.await_fixture_event()
        self.wait("stock local fixture response",
                  lambda: "local_response_epoch" in fixture or "local_error" in fixture,
                  sample=16, epochs=MENU_HIGHLIGHT_EPOCHS)
        if "local_error" in fixture:
            raise RuntimeError(f"The stock fixture request failed with status 0x{fixture['local_error']:02X}")
        self.wait("stock fixture compiler result", lambda: "parser_return" in fixture,
                  sample=16, epochs=MENU_HIGHLIGHT_EPOCHS)
        if fixture["parser_return"] != 16 or not fixture["document_handle"]:
            raise RuntimeError("Openwave did not compile the link fixture")
        dispatch = self.wait("compiled fixture dispatch", lambda: fixture.get("dispatch"),
                             sample=16, epochs=MENU_HIGHLIGHT_EPOCHS)
        if (dispatch["status"], dispatch["mime_class"]) != (200, 16):
            raise RuntimeError("Openwave did not accept the compiled link fixture")
        self.wait("native browser response continuation", lambda: "worker_continuation_epoch" in fixture,
                  sample=16, epochs=MENU_HIGHLIGHT_EPOCHS)

        def foreground_link():
            document = self.browser_document()
            if not document or document == self.row["browser_document_before_fixture"]:
                return None
            if position := self.link_position():
                fixture["foreground_document"] = document
                return position
            return None

        return self.wait("compiled fixture in the foreground", foreground_link,
                         sample=16, epochs=BROWSER_COMMAND_EPOCHS)

    def save_fixture_stall(self):
        fixture = self.row["fixture"]
        fixture["schedule_on_failure"] = self.browser_schedule()
        try:
            path = self.args.out / "fixture-stall.ppst"
            save_state(self.m, path)
            fixture["stall_snapshot"] = path.name
        except (OSError, RuntimeError, ValueError) as error:
            fixture["stall_snapshot_error"] = str(error)

    def follow(self, page, settle):
        first_nor = self.m.flash.completed_operations
        try:
            self.finish_editor()
            self.dismiss_address_form()
            try:
                self.install_page(page)
                selected, index, tag = self.foreground_fixture()
            except (RuntimeError, TimeLimit):
                if self.fixture_request is not None and self.fixture_frame_restored:
                    self.save_fixture_stall()
                raise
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
            self.row["browser_document_after"] = self.browser_document()
            self.row["nor_operations_after_resume"] = self.m.flash.completed_operations - first_nor
            self.row["wall_seconds"] = round(perf_counter() - self.started, 2)


def link_outcome(row, path):
    if row.get("java_boundary"):
        return "java-path-reached" if row.get("java_stage") == "target" else "inconclusive"
    if row.get("go_to_url_reentered") or "anchor_activation_epoch" not in row:
        return "inconclusive"
    result = outcome(row, path)
    if result == "inconclusive" and any(matches_browser_url(row["url"], error["url"])
                                        for error in row["local_errors"]):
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
    original_source = image[SOURCE_ROM]
    cases = (("rom-control", ROM_CONTROL_URL, CONTROL, image[0xA17DEB:0xA189D3]),
             ("c2", "file:" + TARGET, TARGET, archive))
    pages = {name: pad_link_page(link_page(url), original_source) for name, url, _, _ in cases}
    plan = dict(lineage="L3", route="original XHTML anchor, activated by handset Select",
                fixture_source=SOURCE_URL, fixture_delivery="native browser GUI event pump after cancelling the address form",
                fixture_canonical_url=CANONICAL_URLS[SOURCE_URL],
                fixture_original_sha256=digest(original_source),
                resume_stage=resume_stage, resume_checkpoint_sha256=resume_sha,
                checkpoint_sha256=handoff["finished_snapshot_sha256"],
                firmware_sha256=digest(image), seconds=args.seconds, settle_epochs=args.settle_epochs,
                cases={name: dict(url=url, path=path, target_sha256=digest(body),
                                  link_page_sha256=digest(pages[name])) for name, url, path, body in cases})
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
        page = pages[name]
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
            audit = LinkNavigation(options, row, expected, original_source)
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
