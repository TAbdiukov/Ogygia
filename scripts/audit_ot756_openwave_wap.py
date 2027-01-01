"""Compare the ROM control and durable C2 archive through the handset's WAP UI."""

import argparse
from itertools import count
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
from audit_ot756_openwave_render import Navigation, classify
from audit_ot756_provider_receive import TCB_CURRENT, TimeLimit, digest
from ot756.boot_progress import HOME_INITIALIZERS
from ot756.firmware import validate_image
from ot756.input import KEY_LOGICAL_CODES
from ot756.openwave_heap import owns_span as openwave_arena_span
from ot756.state import dispose
from ot756.text_input import NativeTextInput
from ot756.view_names import view_name
from ot756.text_targets import (
    ACTIVE_COUNT, ACTIVE_IDS, BOUND_ROOT, BROWSER_HEAP, BROWSER_HEAP_SIZE,
    BROWSER_VIEW_INDEX, BROWSER_VIEWS, CURRENT,
    ROOTS, focused_text_target,
)
from ot756_campaign.receive_campaign import atomic_json
from ot756_campaign.settle_and_compare import volume_inventory
from ot756_campaign.storage_cost import snapshot_bank


INPUT_ROUTER = 0x03B4C0EC
BROWSER_OPTIONS = 0x03F37A90     # internal:main-menu
BROWSER_GO_TO_URL = 0x03F36C1C   # internal:goto-url and its ?ok? submission
BROWSER_ADDRESS_REJECT = 0x03F36CF0  # Go To URL scheme checks fell through
BROWSER_EDIT_TOGGLE = 0x03F2A98A    # stores bit 0 of the selected WML input's mode
NATIVE_ADDRESS_COMMIT = 0x03D89220
GO_TO_URL = "internal:goto-url"
BROWSER_EVENT = 0x03EC2688
BROWSER_ACK_PRODUCER = 0x03E815A8
BROWSER_ACK_CONSUMER = 0x03E3F794
BROWSER_GUI_NOTIFICATION = 0x03DFDA18
BROWSER_LIFECYCLE_HOOKS = {
    BROWSER_ACK_PRODUCER: "init-reply-send",
    BROWSER_ACK_CONSUMER: "init-reply-receive",
    BROWSER_GUI_NOTIFICATION: "gui-ready-notification",
}
BROWSER_APP_STATE = 0x032E63BC
BROWSER_GUI_READY = 0x032D2D40
BROWSER_STARTUP_EPOCHS = 160_000
COMPILED_HANDLER = 0x03EC71B0
BROWSER_PAINT = 0x03E7C0E2
PENDING_VIEW, MAIN_MENU, WAP_MENU = 0x0FFF, 264, 331
IR_NOTICES = {556, 558}
WAP_ITEM, HOMEPAGE_ROW = 148, 0
WAP_ADDRESS_EDITOR = 346
GO_TO_URL_EDITOR = 481
ADDRESS_WIDGET = 109
EDITOR_CASE_OFFSET = 0x11
EDITOR_LOWERCASE = 3
EDITOR_EVIDENCE = (
    "go_to_url_handler_reached", "selected_browser_option", "address_form_seen",
    "browser_edit_events", "address_editor_kind", "address_editor_view",
)
# Browser menu resource 0x500A orders device:home through internal:send-link
# before internal:goto-url. The L3 v5 captures identify the seventh badge.
BROWSER_MENU_BADGES = (
    (2, 3, 2, 2, 2), (3, 4, 4, 2, 7), (3, 4, 2, 4, 3),
    (4, 6, 5, 7, 4), (7, 1, 3, 4, 3), (7, 1, 7, 5, 7), (7, 4, 2, 1, 1),
)
BROWSER_MENU_START_SHA256 = "310df26c9bbe6f8fd95e8339a3dd6fc50c1370038a3e12dd70dfdf31992d5fec"
# The heading and softkey crops exclude the URL text and the scrollbar.
ADDRESS_FORM_SHA256 = "09108cf9dfd8ee8dc89b2a1a5d733875884943144b13a6f655187ac9a6c7a1ea"
ADDRESS_EDIT_SOFTKEY_SHA256 = "07215f21076770189db7659695030df6af4e304f8846f14e73eb488f8f8d9600"
ADDRESS_END_SOFTKEY_SHA256 = "d057ec9f9a47fe507a817a75e48bd3a8a5420ed3c1c6cb3ba5fea908e3d0d3c1"
ADDRESS_SELECT_SOFTKEY_SHA256 = "e2ab169ed1135d2b35f457d01052c54ea9df40e6e82cabef9c9933f9265a837b"
# The stock error-card activation reached main-menu during the 40,000-epoch
# v3 wait. The v4 cap of 8,192 expired before the firmware called the handler.
BROWSER_COMMAND_EPOCHS = 40_000
MENU_HIGHLIGHT_EPOCHS = 8192
# The longest case can capture two infrared notices and both paint variants.
MAX_SCREENSHOT_STEPS = 20
PINK = b"\xff\x9a\x9c"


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


def browser_lifecycle(read):
    state, previous = read(BROWSER_APP_STATE, 2)
    return dict(app_state=state, previous_state=previous, gui_ready=read(BROWSER_GUI_READY, 1)[0],
                wrapper_state=read(0x032FC0FA, 1)[0],
                toolkit_initialized=int.from_bytes(read(0x03398878, 4), "little"))


def saved_browser_lifecycle(snapshot):
    with ZipFile(snapshot) as archive:
        ram = archive.read("memory/03000000.bin")
    return browser_lifecycle(lambda address, size: ram[address - 0x03000000:address - 0x03000000 + size])


def gprs_lcd_selection(projection):
    """Read the selected row on the retained C2 profile's localized GPRS error screen."""
    if not projection["available"] or (projection["width"], projection["height"]) != (128, 160):
        return None
    rgb = projection["rgb"]
    stride = 128 * 3
    # Match the title and both rows from C2_ACTIVE_WAP_L3_v2. Red and pink
    # have the same red channel, so the row fingerprint ignores the highlight.
    if digest(rgb[14 * stride:31 * stride]) != "75c9b5901e8942609156e9c3be14dad88b3b1dad4a58bd08462d0aa206abac10":
        return None
    if digest(rgb[104 * stride:143 * stride:3]) != "26b68e6a0c46ee9676998ca036115cd2255394aa869299539e3fc0f651aab97b":
        return None
    exit_pixel, menu_pixel = (y * stride + 117 * 3 for y in (114, 132))
    exit_color = rgb[exit_pixel:exit_pixel + 3]
    menu_color = rgb[menu_pixel:menu_pixel + 3]
    red = b"\xff\x00\x00"
    if (exit_color, menu_color) == (PINK, red):
        return "exit"
    if (exit_color, menu_color) == (red, PINK):
        return "browser-menu"
    return None


def browser_menu_badge(projection, *, at_start=False):
    """Read the glyph on the highlighted blue badge, even when the list scrolls."""
    if not projection["available"] or (projection["width"], projection["height"]) != (128, 160):
        return None
    rgb = projection["rgb"]
    stride = 128 * 3
    if at_start:
        # Menu heading and its six visible rows from C2_ACTIVE_WAP_L3_v3.
        # The status bar, scrollbar and softkey labels are outside this crop.
        crop = b"".join(rgb[y * stride:y * stride + 121 * 3] for y in range(14, 142))
        if digest(crop) != BROWSER_MENU_START_SHA256:
            return None
    blue, white = b"\x00\x00\xf7", b"\xff\xff\xf7"
    badges = []
    for y in range(14, 143 - 8):
        start = y * stride
        if (rgb[start + 4 * stride + 6:start + 4 * stride + 9] == PINK
                and rgb[start + 18:start + 39] == blue * 7
                and rgb[start + 8 * stride + 18:start + 8 * stride + 39] == blue * 7):
            rows = []
            for line in range(y + 2, y + 7):
                pixels = line * stride + 8 * 3
                rows.append(sum(1 << bit for bit in range(3)
                                if rgb[pixels + bit * 3:pixels + bit * 3 + 3] == white))
            if any(rows):
                badges.append(tuple(rows))
    return badges[0] if len(badges) == 1 else None


def address_form_selection(projection):
    """Recognize the Go To URL form and where it is safe to use its left softkey."""
    if not projection["available"] or (projection["width"], projection["height"]) != (128, 160):
        return None
    rgb = projection["rgb"]
    stride = 128 * 3
    heading = b"".join(rgb[y * stride:y * stride + 120 * 3] for y in range(14, 70))
    if digest(heading) != ADDRESS_FORM_SHA256:
        return None
    left_softkey = b"".join(rgb[y * stride:y * stride + 64 * 3] for y in range(143, 160))
    left = digest(left_softkey)
    if left == ADDRESS_EDIT_SOFTKEY_SHA256:
        return "edit"
    if left == ADDRESS_END_SOFTKEY_SHA256:
        return "inline-edit"
    # The form's only Select action is its OK button. The button moves when
    # the address wraps, while the Select softkey remains in the same place.
    if left == ADDRESS_SELECT_SOFTKEY_SHA256:
        return "confirm"
    return None


def outcome(row, path):
    result = classify(row, path)
    if result == "java-path-reached":
        return result
    if result == "rejected" or row.get("address_scheme_rejection"):
        return "rejected"
    if row.get("diagnostic") or not row.get("submitted"):
        return "inconclusive"
    matched = any(event["status"] == 200 and event["matched_document"] for event in row["dispatch"])
    if matched and path in row["opens"]:
        return "rendered" if row.get("matched_browser_paint") else "compiled-display-unverified"
    return "inconclusive"


def validate_editor_checkpoint(directory, firmware, handoff, archive):
    state = json.loads((directory / "checkpoint.json").read_text(encoding="utf-8"))
    snapshot = directory / "checkpoint.ppst"
    editor = state.get("openwave_editor", {})
    toggles = editor.get("browser_edit_events", [])
    if (state.get("inputs", {}).get("snapshot") != handoff["finished_snapshot_sha256"]
            or state.get("checkpoint_sha") != digest(snapshot.read_bytes())
            or (editor.get("address_editor_kind"), editor.get("address_editor_view"))
            != ("native_editor", GO_TO_URL_EDITOR)
            or editor.get("selected_browser_option") != GO_TO_URL
            or not (editor.get("go_to_url_handler_reached") and editor.get("address_form_seen")
                    and toggles and toggles[-1].get("active"))):
        raise ValueError("Editor checkpoint does not match the durable C2 run")
    _, inventory = volume_inventory(snapshot_bank(firmware, snapshot))
    stored = inventory["files"].get(TARGET, {})
    if (stored.get("id"), stored.get("size"), stored.get("sha256")) != (
            handoff["file_id"], len(archive), digest(archive)):
        raise ValueError("Editor checkpoint does not contain the exact durable C2 archive")
    return state["checkpoint_sha"]


class WapNavigation(Navigation):
    home_views = frozenset(HOME_INITIALIZERS.values())

    def __init__(self, options, row, expected):
        super().__init__(options, row, expected)
        self.bind_ui()

    def bind_ui(self):
        self.screenshot_step = 0
        self.submitting = False
        self.contact_events = set()
        self.paint_calls = {}
        self.paint_returns = set()
        for site in (INPUT_ROUTER, BROWSER_OPTIONS, BROWSER_GO_TO_URL, BROWSER_ADDRESS_REJECT,
                     BROWSER_EDIT_TOGGLE, NATIVE_ADDRESS_COMMIT,
                     BROWSER_EVENT, BROWSER_PAINT, *BROWSER_LIFECYCLE_HOOKS):
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe_ui, begin=site, end=site)

    def ram(self, address, size):
        ordinary = any(lo <= address < address + size <= hi
                       for lo, hi in ((0x1000, 0x60000), (0x03000000, 0x033CEBB8)))
        if ordinary or openwave_arena_span(self.m, address, size):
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
        index = int.from_bytes(self.m.read(BROWSER_VIEW_INDEX, 2), "little")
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
        if address in BROWSER_LIFECYCLE_HOOKS:
            if r0 == 1 and (address != BROWSER_GUI_NOTIFICATION or r1 == 3):
                events = self.row.setdefault("browser_lifecycle_events", [])
                if len(events) < 32:
                    events.append(dict(site=BROWSER_LIFECYCLE_HOOKS[address], epoch=self.state["quanta"],
                                       r1=r1, r2=cpu.reg(2), **browser_lifecycle(self.m.read)))
            return
        if address == BROWSER_OPTIONS:
            self.row["options_handler_reached"] = True
            self.row.setdefault("options_handler_epoch", self.state["quanta"])
        elif address == BROWSER_GO_TO_URL:
            query = self.read_string(cpu.reg(2))
            if self.submitting and query and query.startswith("?ok?"):
                self.row["go_to_url_query"] = query[4:]
                self.row["native_address_commit"] = query[4:]
            elif not query or not query.startswith("?"):
                self.row["go_to_url_handler_reached"] = True
                self.row.setdefault("go_to_url_handler_epoch", self.state["quanta"])
        elif address == BROWSER_EDIT_TOGGLE and self.row.get("selected_browser_option") == GO_TO_URL:
            self.row.setdefault("browser_edit_events", []).append(
                dict(active=bool(r1 & 1), epoch=self.state["quanta"]))
        if not self.submitting:
            return
        if address == BROWSER_ADDRESS_REJECT:
            url = self.read_string(cpu.reg(4))
            if url == self.row.get("go_to_url_query") == self.row["url"]:
                self.row["address_scheme_rejection"] = dict(url=url, epoch=self.state["quanta"])
        elif address == NATIVE_ADDRESS_COMMIT:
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
                matched = self.paint_matches_document(document, key)
                self.paint_calls[key] = document, self.frame(), matched
                if target not in self.paint_returns:
                    self.paint_returns.add(target)
                    self.m.uc.hook_add(UC_HOOK_CODE, self.observe_paint_return, begin=target, end=target)

    def paint_matches_document(self, document, key):
        if document == self.row.get("installed_browser_document"):
            return True
        return any(task == key[0] and 0 < sp - key[1] < 0x2000 and "document_before" in event
                   and document != event["document_before"]
                   for (task, sp, _), event in self.display_frames.items())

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
            stage = "browser-paint" if matched else "browser-paint-candidate"
            self.row[field] = dict(document=document, before=before, after=self.saved_frame(stage))

    def step(self, stage, typing=None):
        now = perf_counter()
        if now - self.last_progress >= 60:
            self.last_progress = now
            view = self.view_id()
            progress = dict(stage=stage, elapsed=round(now - self.started, 2), epochs=self.state["quanta"],
                            view=view, view_name=view_name(view), pc=f"0x{self.m.cpu.reg(15):08X}",
                            tcb=f"0x{self.m.u32(TCB_CURRENT):04X}",
                            **browser_lifecycle(self.m.read), **self.storage_progress())
            print(f"[L3 {self.row['case']}] {json.dumps(progress)}", flush=True)
        if self.args.seconds is not None and now - self.started >= self.args.seconds:
            raise TimeLimit(f"{stage}: {self.args.seconds} s wall limit")
        result = self.run_quantum()
        if typing is not None:
            result = typing.after_run(result)
        if result != "budget_exhausted":
            raise RuntimeError(f"{stage} stopped with {result} at PC 0x{self.m.cpu.reg(15):08X}")

    def wait(self, stage, ready, *, typing=None, sample=1, epochs=40_000):
        for n in count() if getattr(self, "wall_only", False) else range(epochs):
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

    def saved_frame(self, stage):
        step = self.screenshot_step + 1
        frame = self.frame(f"{step:02d}-of-{MAX_SCREENSHOT_STEPS:02d}-{stage}.png")
        if "png" in frame:
            self.screenshot_step = step
            frame.update(step=step, max_steps=MAX_SCREENSHOT_STEPS)
        return frame

    def capture(self, stage):
        frame = self.saved_frame(stage)
        self.row["lcd"][stage] = dict(frame, native_view=self.view_id(), epoch=self.state["quanta"])
        print(f"[L3 {self.row['case']}] {frame.get('png', stage)}", flush=True)

    def bound_view_except(self, *ignored):
        view = self.view_id()
        return view if view not in (None, PENDING_VIEW, *ignored) else None

    def browser_ready_to_launch(self):
        state = browser_lifecycle(self.m.read)
        # EA is accepted only in app state 6. Let the GUI consume it and
        # publish readiness before keypad input can activate app 1.
        if (state["app_state"] == 3 and state["gui_ready"] == 1
                and state["wrapper_state"] == 2 and state["toolkit_initialized"] == 1):
            return state
        return None

    def await_browser_init(self):
        self.row["browser_before_ready_wait"] = browser_lifecycle(self.m.read)
        self.row["browser_ready_before_wap"] = self.wait(
            "native Openwave initialization before WAP", self.browser_ready_to_launch,
            sample=16, epochs=BROWSER_STARTUP_EPOCHS)
        self.capture("browser-ready")

    def open_wap(self):
        self.start_wap()
        self.await_wap()

    def start_wap(self):
        self.row["browser_at_restore"] = browser_lifecycle(self.m.read)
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
        self.await_browser_init()
        view = self.wait("handset menu after browser initialization", self.bound_view_except)
        if view in (266, 267):
            self.press("back")
            self.wait("leave Tools", lambda: self.view_id() in self.home_views | {MAIN_MENU})
            view = self.view_id()
        if view in self.home_views:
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

    def await_wap(self):
        self.wait("open WAP", lambda: self.wap_selection() or self.browser_document(),
                  sample=16, epochs=BROWSER_STARTUP_EPOCHS)
        self.capture("wap-menu" if self.wap_selection() else "wap-direct")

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

    def open_homepage(self):
        self.start_homepage()
        self.await_homepage()

    def start_homepage(self):
        menu = self.wap_selection()
        if menu is not None:
            selected, last = menu
            for _ in range(last):
                if selected == HOMEPAGE_ROW:
                    break
                previous = selected
                self.press("up")
                selected, _ = self.wait("WAP selection change", lambda: self.changed_wap_row(previous))
            if selected != HOMEPAGE_ROW:
                raise ValueError("Homepage was not reached")
            self.press("select")

    def await_homepage(self):
        # WAP direct access already opens the current profile's homepage.
        self.homepage_document = self.wait("foreground browser after Homepage", self.browser_document,
                                           sample=16, epochs=BROWSER_STARTUP_EPOCHS)
        self.capture("homepage")

    def browser_allocation(self, handle, minimum):
        # ECBAD0 heap cells and their original 12-byte allocation headers.
        heap, size = self.m.u32(BROWSER_HEAP), self.m.u32(BROWSER_HEAP_SIZE)
        if not (handle % 4 == 0 and heap <= handle < heap + 0x7800
                and 0x7810 <= size and 0x03000000 <= heap < heap + size <= 0x033CEBB8):
            return None
        pointer = self.word(handle)
        header = self.ram(pointer - 12, 12)
        if not header or pointer % 4:
            return None
        flags, owner, capacity = unpack("<3I", header)
        extent = (capacity + 15) & ~3
        stock = (heap + 0x780C <= pointer < heap + size - 4
                 and pointer - 12 + extent <= heap + size - 4)
        if (flags & 3 != 1 or not flags >> 16 or owner != handle or capacity < minimum
                or not (stock or openwave_arena_span(self.m, pointer - 12, extent))):
            return None
        return pointer, capacity

    def option_position(self, document, nested=False):
        # The native tag resolver reads the heap handle array and selected tag here.
        header = self.ram(document, 8)
        if not header:
            return None
        handle, count, selected = unpack("<Ihh", header)
        table = self.browser_allocation(handle, count * 4) if 0 < count <= 256 else None
        if not table or not -1 <= selected < count:
            return None
        options = []
        for index, tag in enumerate(unpack(f"<{count}I", self.ram(table[0], count * 4))):
            tag_data = self.browser_allocation(tag, 28)
            if not tag_data:
                continue
            address = tag_data[0]
            kind = self.ram(address, 1)[0]
            payload_handle = self.word(address + 24)
            if kind == 0x45 and not nested:
                # F2A9C0 and EC1088 route key input into this embedded list.
                child = self.browser_allocation(payload_handle, 0x1D2)
                if (child and self.ram(child[0] + 0x1D1, 1) == b"\x0b"
                        and (position := self.option_position(child[0], nested=True))):
                    if selected != index:
                        return selected, index, False
                    if not self.ram(child[0] + 0x1D0, 1)[0]:
                        return index, index, True
                    return position
            if kind in (0x0A, 0x17) and self.ram(address + 12, 1)[0] & 1:
                # EBFA58/EC1778 resolve an anchor or GO action from these fields.
                offset = 0 if kind == 0x0A else 0x1C
                payload = self.browser_allocation(payload_handle, offset + 4)
                if payload:
                    action = self.browser_allocation(self.word(payload[0] + offset), len(GO_TO_URL) + 1)
                    if action and self.read_string(action[0]) == GO_TO_URL:
                        options.append(index)
        if options:
            target = min(options, key=lambda index: abs(index - selected))
            return selected, target, False
        return None

    def go_to_url_position(self):
        document = self.browser_document()
        if document and (document != self.homepage_document or self.row.get("options_handler_reached")):
            return self.option_position(BROWSER_VIEWS + 612 * document["index"])
        return None

    def gprs_menu_selection(self):
        if self.view_id() == 1 and self.m.read(BROWSER_APP_STATE, 1) == b"\x05":
            return gprs_lcd_selection(self.m.board.lcd.projection())
        return None

    def numbered_menu_badge(self, *, at_start=False):
        if self.row.get("options_handler_reached") and self.view_id() == 1:
            return browser_menu_badge(self.m.board.lcd.projection(), at_start=at_start)
        return None

    def options_menu(self):
        if self.numbered_menu_badge(at_start=True) == BROWSER_MENU_BADGES[0]:
            return "numbered", None
        if position := self.go_to_url_position():
            return "tags", position
        return None

    def browser_address_menu(self):
        if selection := self.gprs_menu_selection():
            return "gprs", selection
        return self.options_menu()

    def select_numbered_address_row(self):
        self.row["browser_menu_verified_rows"] = [1]
        for number, badge in enumerate(BROWSER_MENU_BADGES[1:], start=2):
            self.press("down")
            self.wait(f"Browser menu row {number}", lambda: self.numbered_menu_badge() == badge,
                      sample=16, epochs=MENU_HIGHLIGHT_EPOCHS)
            self.row["browser_menu_verified_rows"].append(number)

    def open_browser_editor(self):
        if self.gprs_menu_selection() is None:
            self.press("right_soft")
        source, position = self.wait("browser Options or GPRS unavailable menu", self.browser_address_menu,
                                     sample=32, epochs=BROWSER_STARTUP_EPOCHS)
        if source == "gprs":
            self.capture("gprs-unavailable")
            if position == "exit":
                self.press("down")
                self.wait("GPRS Browser menu highlight", lambda: self.gprs_menu_selection() == "browser-menu",
                          sample=16)
            self.capture("gprs-browser-menu-selected")
            self.press("left_soft")
            self.row["selected_gprs_menu_option"] = "browser-menu"
            self.row["gprs_menu_wait_start_epoch"] = self.state["quanta"]
            source, position = self.wait("Browser menu after GPRS error", self.options_menu,
                                         sample=16, epochs=BROWSER_COMMAND_EPOCHS)
        self.capture("browser-options")
        if source == "numbered":
            self.select_numbered_address_row()
        else:
            self.select_tag_address_row(position)
        self.capture("go-to-url-selected")
        self.press("left_soft" if source == "numbered" else "select")
        self.wait("native Go To URL handler", lambda: self.row.get("go_to_url_handler_reached"),
                  sample=16, epochs=BROWSER_COMMAND_EPOCHS)
        self.row["selected_browser_option"] = GO_TO_URL
        entry = self.wait("Go To URL form or editor", self.address_entry, sample=16)
        if entry == "edit":
            self.row["address_form_seen"] = True
            self.capture("address-form")
            self.press("left_soft")
            self.row["edit_wait_start_epoch"] = self.state["quanta"]
            self.wait("editable Go To URL field after Edit", self.editor, sample=16,
                      epochs=BROWSER_COMMAND_EPOCHS)
        self.capture("address-editor")

    def select_tag_address_row(self, position):
        for _ in range(20):
            selected, target, open_list = position
            if selected == target and not open_list:
                return
            self.press("select" if open_list else "down" if selected < target else "up")
            previous = position
            position = self.wait("browser option selection change",
                                 lambda: self.changed_option_position(previous), sample=8)
        raise RuntimeError("Browser Go To URL row was not reached")

    def changed_option_position(self, previous):
        current = self.go_to_url_position()
        return current if current != previous else None

    def address_form(self):
        if self.row.get("go_to_url_handler_reached") and self.view_id() == 1:
            return address_form_selection(self.m.board.lcd.projection())
        return None

    def address_entry(self):
        if self.editor() is not None:
            return "editor"
        return "edit" if self.address_form() == "edit" else None

    def editor(self):
        target = focused_text_target(self.m)
        if target is None:
            return None
        if target["kind"] == "native_browser" and self.row.get("go_to_url_handler_reached"):
            if not target["read_only"]:
                self.row["address_editor_kind"] = "native_browser"
                self.row["address_editor_view"] = target["view"]
                return target["content"].decode("utf-8"), target["cursor"], target["count"]
        if target["kind"] != "native_editor" or target["id"] != ADDRESS_WIDGET:
            return None
        view = target["view"]
        if view == GO_TO_URL_EDITOR:
            toggles = self.row.get("browser_edit_events", [])
            if not (self.row.get("address_form_seen") and toggles and toggles[-1]["active"]):
                return None
        elif view != WAP_ADDRESS_EDITOR:
            return None
        raw = self.m.read(target["buffer"], target["count"])
        self.row["address_editor_kind"] = "native_editor"
        self.row["address_editor_view"] = view
        value = raw[1:].decode("utf-16-be") if raw.startswith(b"\x80") else raw.decode("ascii")
        return value, target["cursor"], len(value)

    def editor_text(self):
        field = self.editor()
        return field[0] if field else None

    def advanced_cursor(self, text, previous):
        field = self.editor()
        return field if field and field[0] == text and field[1] > previous else None

    def editor_case(self):
        target = focused_text_target(self.m)
        if target and (target["kind"], target["view"], target["id"]) == (
                "native_editor", GO_TO_URL_EDITOR, ADDRESS_WIDGET):
            return self.m.read(target["view_state"] + EDITOR_CASE_OFFSET, 1)[0]
        return None

    def select_literal_case(self):
        # The native editor starts in automatic capitals and would turn the
        # leading f into F. The handset's # contact cycles its entry case.
        mode = self.editor_case()
        for _ in range(3):
            if mode == EDITOR_LOWERCASE:
                break
            if mode not in (1, 2, 4):
                raise ValueError("Unexpected Go To URL editor case mode")
            self.press("#")
            previous = mode
            mode = self.wait("Go To URL editor case change",
                             lambda: current if (current := self.editor_case()) != previous else None,
                             sample=16, epochs=MENU_HIGHLIGHT_EPOCHS)
        if mode != EDITOR_LOWERCASE:
            raise ValueError("The Go To URL editor did not enter lowercase mode")
        self.row["address_case_mode"] = mode

    def enter_address(self):
        prefix, cursor, length = self.editor()
        if not prefix.isascii() or len(prefix) > 245:
            raise ValueError("Unexpected in-browser address prefill")
        while cursor < length:
            previous = cursor
            self.press("right")
            _, cursor, length = self.wait("move to end of address",
                                          lambda: self.advanced_cursor(prefix, previous), sample=16)
        for size in range(len(prefix) - 1, -1, -1):
            self.press("back")
            self.wait("clear address prefill", lambda: self.editor_text() == prefix[:size], sample=16)
        if self.row.get("address_editor_view") == GO_TO_URL_EDITOR:
            self.select_literal_case()
        url = self.row["url"]
        typing = NativeTextInput(self.m)

        def entered_exact_url():
            if typing.pending or typing.busy or typing.browser_outstanding is not None:
                return False
            text = self.editor_text()
            if text is None:  # The native editor can unbind during the final redraw.
                return False
            if text != url:
                self.row["address_text_after_typing"] = text
                raise RuntimeError("The native editor did not retain the exact typed URL")
            return True

        try:
            typing.set_enabled(True)
            entry = typing.queue_text(url)
            if entry["rejected"]:
                raise ValueError(f"Address input refused: {entry['rejected']}")
            while not entered_exact_url():
                completed = typing.counts.get("completed", 0)
                self.wait("type exact local URL", lambda: entered_exact_url()
                          or typing.counts.get("completed", 0) > completed, typing=typing, sample=16)
        finally:
            self.row["typing"] = dict(typing.counts)
            typing.close(disposing=typing.busy)
        self.row["entered_url"] = self.editor_text()
        self.capture("before-submit")

    def address_submitted(self):
        url = self.row["url"]
        if self.row.get("go_to_url_query") == url:
            return True
        return not self.row.get("address_form_seen") and (
            self.row.get("native_address_commit") == url or url in self.row["browser_urls"]
            or bool(self.row["presentation"]))

    def address_after_edit(self):
        if self.address_submitted():
            return "submitted"
        form = self.address_form()
        if form != "inline-edit":
            return form
        target = focused_text_target(self.m)
        if (target and target["kind"] == "native_browser" and target["insert_mode"]
                and target["content"] == self.row["url"].encode("ascii")):
            return form
        return None

    def submit_address_form(self):
        state = self.wait("Go To URL submission or return to form", self.address_after_edit,
                          sample=16, epochs=BROWSER_COMMAND_EPOCHS)
        if state == "inline-edit":
            self.row["address_inline_edit_seen"] = True
            self.press("left_soft")  # The form labels this action End.
            state = self.wait("Go To URL form after inline edit",
                              lambda: form if (form := self.address_after_edit()) != "inline-edit" else None,
                              sample=16, epochs=BROWSER_COMMAND_EPOCHS)
        if state != "submitted":
            self.capture("address-form-after-edit")
            if state == "edit":
                self.press("down")
                self.wait("Go To URL OK button", lambda: self.address_form() == "confirm", sample=16)
            self.capture("address-confirm-selected")
            self.press("left_soft")

    def submit_address(self):
        self.submitting = True
        # The Go To URL modal shows Confirm on the left. The handset WAP
        # address editor uses the established center Select route.
        left_soft_confirm = (self.row["address_editor_kind"] == "native_browser"
                             or self.row.get("address_editor_view") == GO_TO_URL_EDITOR)
        self.press("left_soft" if left_soft_confirm else "select")
        if self.row.get("address_form_seen"):
            self.submit_address_form()
        self.wait("native address confirmation", self.address_submitted, sample=16)
        self.row["submitted"] = True

    def navigate(self, settle):
        try:
            if self.args.resume:
                self.row.update(self.state["openwave_editor"])
                if self.view_id() != GO_TO_URL_EDITOR or self.editor() is None:
                    raise ValueError("Restored checkpoint is not at the focused native Go To URL editor")
                self.row["resumed_editor_sha256"] = self.state["checkpoint_sha"]
                self.capture("address-editor")
            else:
                self.open_wap()
                self.open_homepage()
                self.open_browser_editor()
                if self.row["address_editor_view"] == GO_TO_URL_EDITOR:
                    self.state["openwave_editor"] = {key: self.row[key] for key in EDITOR_EVIDENCE}
                    self.checkpoint_now()
            self.enter_address()
            self.submit_address()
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
            self.row["browser_after"] = browser_lifecycle(self.m.read)
            self.row["browser_app_state_after"] = self.row["browser_after"]["app_state"]
            self.row["nor_operations"] = self.storage_progress()["nor_operations"]
            self.row["epochs"] = self.state["quanta"]
            self.row["wall_seconds"] = round(perf_counter() - self.started, 2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Verified C2/finished.ppst beside its receipt and profile")
    parser.add_argument("out", type=Path, help="New directory for navigation-results.json and LCD captures")
    parser.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    parser.add_argument("--seconds", type=int, help="Optional wall limit per case, in seconds")
    parser.add_argument("--settle-epochs", type=int, default=40000, help="L3 epochs to observe after submission")
    parser.add_argument("--resume-editor", type=Path,
                        help="Reuse a saved Go To URL editor case directory from this C2 checkpoint")
    parser.add_argument("--plan", action="store_true", help="Verify the handoff without running firmware")
    args = parser.parse_args(argv)
    if args.firmware is None or args.settle_epochs < 1 or (args.seconds is not None and args.seconds < 1):
        parser.error("Supply firmware and positive execution budgets")
    firmware_path = args.firmware.resolve()
    firmware = firmware_path.read_bytes()
    validate_image(firmware)
    snapshot, out = args.snapshot.resolve(), args.out.resolve()
    receipt, archive = validate_handoff(snapshot, firmware)
    editor_checkpoint = args.resume_editor.resolve() if args.resume_editor else None
    cases = (("rom-control", "file://a_default.XHTML", CONTROL, firmware[0xA17DEB:0xA189D3]),
             ("c2", "file:" + TARGET, TARGET, archive))
    plan = dict(lineage="L3",
                route=("saved Go To URL editor / direct typing / Confirm / OK if needed"
                       if editor_checkpoint else "infrared dismissal / native browser ready / WAP / Homepage / "
                       "GPRS unavailable: Browser menu (otherwise browser Options) / Go To URL / "
                       "Edit / direct typing / Confirm / OK if needed"),
                firmware_sha256=digest(firmware), checkpoint_sha256=receipt["finished_snapshot_sha256"],
                checkpoint_browser=saved_browser_lifecycle(snapshot), startup_stage_epochs=BROWSER_STARTUP_EPOCHS,
                browser_command_stage_epochs=BROWSER_COMMAND_EPOCHS,
                seconds_per_case=args.seconds, settle_epochs=args.settle_epochs,
                max_screenshot_steps=MAX_SCREENSHOT_STEPS,
                cases={name: dict(url=url, path=path, body_sha256=digest(body))
                       for name, url, path, body in cases})
    if editor_checkpoint:
        plan["editor_checkpoint_sha256"] = validate_editor_checkpoint(editor_checkpoint, firmware, receipt, archive)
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
                                  seconds=args.seconds, resume=editor_checkpoint is not None,
                                  omit_type=True, fast_nor=False,
                                  epoch_policy="runtime-default")
        audit = None
        interrupted = False
        try:
            if editor_checkpoint:
                options.out.mkdir()
                for filename in ("checkpoint.ppst", "checkpoint.json"):
                    copyfile(editor_checkpoint / filename, options.out / filename)
            audit = WapNavigation(options, row, expected)
            audit.navigate(args.settle_epochs)
        except KeyboardInterrupt:
            row["diagnostic"] = "Interrupted by Ctrl+C"
            interrupted = True
        except (RuntimeError, UcError, ValueError, TimeLimit) as error:
            if not row.get("java_boundary"):
                row["diagnostic"] = str(error)
        finally:
            if audit is not None:
                dispose(audit.m)
        if editor_checkpoint is None and (options.out / "checkpoint.json").is_file():
            try:
                row["editor_checkpoint_sha256"] = validate_editor_checkpoint(options.out, firmware, receipt, archive)
            except (OSError, ValueError) as error:
                row["editor_checkpoint_error"] = str(error)
            else:
                editor_checkpoint = options.out
        row["result"] = outcome(row, path)
        results.append(row)
        atomic_json(out / "navigation-results.json", dict(plan, results=results))
        print(f"[L3 {name}] {row['result']}", flush=True)
        if interrupted:
            return 130
    if all(row["result"] == "rejected" and row.get("address_scheme_rejection") for row in results):
        return 0  # Both exact submissions reached a conclusive firmware decision.
    return 0 if results[0]["result"] == "rendered" and results[1]["result"] in {
        "rendered", "rejected", "java-path-reached"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
