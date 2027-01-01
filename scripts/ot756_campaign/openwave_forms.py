"""Drive the original Openwave UI and observe form requests in a headless L3 run."""

from contextlib import contextmanager, nullcontext
from copy import deepcopy
from dataclasses import replace
from itertools import count
import json
from os.path import normcase
import re
from struct import iter_unpack, unpack, unpack_from
from time import perf_counter
from types import SimpleNamespace
from uuid import uuid4

from PIL import Image
from unicorn import UC_HOOK_CODE, UcError

from audit_ot756_openwave_forms import (
    ACTION, CAMPAIGN_SECONDS, CASES, CASE_SECONDS, FIXTURES, HUB, PREP_SECONDS, ROOT,
)
from audit_ot756_openwave_link import (
    COMPILED_BODY_HANDLE_OFFSET, LOCAL_ENQUEUE, LinkNavigation, editor_confirm_visible, softkey_matches,
)
from audit_ot756_openwave_render import classify
from audit_ot756_openwave_wap import (
    ADDRESS_EDIT_SOFTKEY_SHA256, ADDRESS_END_SOFTKEY_SHA256, ADDRESS_SELECT_SOFTKEY_SHA256,
    BROWSER_EVENT, WapNavigation, browser_lifecycle,
)
from audit_ot756_provider_receive import TCB_CURRENT, TimeLimit, digest
from ot756 import file_transfer, state
from ot756.firmware import validate_image
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.text_input import NativeTextInput
from ot756.view_names import view_name
from ot756.text_targets import BROWSER_PRIORITY_QUEUE, BROWSER_VIEWS, focused_text_target
from ot756_campaign.epoch_policy import lineage, select_epoch_policy
from ot756_campaign.openwave_forms_report import read_object, write_report
from ot756_campaign.openwave_forms_trace import DEFERRED_KEY_TIMER, record_native
from ot756_campaign.openwave_hub import dispatch_idle, request_hub
from ot756_campaign.receipts import campaign_lock
from ot756_campaign.receive_campaign import atomic_json, seed_durable_backing
from ot756_campaign.settle_and_compare import queue_state, volume_inventory
from ot756_campaign.storage_cost import snapshot_bank
from ot756_campaign.task_h_large import restore_bridge, save_bridge
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state


STAGED, NETWORK, LOCAL = 0x03F57946, 0x03F11044, 0x03EF121C
FILE_RESOLVER = 0x03EF12CC
# The queued request keeps its URI handle in R6 across both lookup calls.
FILE_RESOLVER_RETURNS = (0x03EF16E2, 0x03EF1702)
FORM_ACTION, BUILD_FAILED = 0x03EFC1A8, 0x03EEC370
COLLECT_PAIR = 0x03F2AD10
ACTIVATIONS = {
    0x03EC1800: "text", 0x03EC184A: "toggle", 0x03EC17CA: "browser-popup",
    0x03EFEAC4: "compact-select", 0x03EB959A: "file-picker-hook",
}
CONTROL_KINDS = {
    0x1B: "text-element", 0x1C: "companion-button", 0x1D: "checkbox", 0x1E: "hidden",
    0x21: "radio", 0x22: "reset", 0x23: "submit-kind", 0x45: "select",
}
HEADER_NAMES = {
    0x0A: "Cache-Control", 0x0E: "Content-Disposition", 0x17: "Content-Type", 0x38: "Referer",
    0x7F: "charset", 0x80: "boundary", 0x88: "filename", 0x89: "name",
}
OBSERVED_ERRORS = (TimeLimit, RuntimeError, OSError, ValueError, UcError, Trap)
FOCUS_STEPS = 16
CONTROL_PROBE_VERSION = 3
EDITOR_PROBE_VERSION = 2
FOCUS_KEYS = {"up": 0xD2, "down": 0xD3}
UPLOAD_PATH = ROOT + "F0.XHTML"
UPLOAD_URL = "file:" + UPLOAD_PATH
FILE_CASES = {"F2", "F4", "F5", "F6", "F7"}
CAMPAIGN_FILES = {"plan.json", "budget.json", "preparation.json", "hub-results.json", "ledger.md",
                  "fixtures-ready.json", "fixtures-ready.ppst", "imports-0.ppst", "imports-1.ppst",
                  "hub-0.ppst", "hub-1.ppst"}
HUB_CHECKPOINTS = ("hub-0.ppst", "hub-1.ppst")
CAPTURE_FILE = re.compile(r"(?:(?:frame-(\d+)|(\d+)-of-\d+)-[a-z0-9-]+|focus-\d+-softkeys)\.png")
NOR_FILE = re.compile(r"run-[a-f0-9]{32}\.nv")
CASE_SNAPSHOT = re.compile(r"(?:loaded|focus-\d+|(?:typed|path)-confirmed)\.ppst")


class BudgetLimit(TimeLimit):
    """A wall cap that can be extended without retrying a native stall."""


class Budget:
    def __init__(self, path, case, limit, *, carry_case_time=True):
        self.path, self.case, self.limit = path, case, limit
        self.saved = read_object(path, {}) if path is not None else {}
        self.carried_case_time = self.saved.get(case, 0) if carry_case_time else 0
        self.started = self.heartbeat = perf_counter()

    def save(self):
        if self.path is None:
            return
        elapsed = perf_counter() - self.started
        atomic_json(self.path, self.saved | {self.case: self.saved.get(self.case, 0) + elapsed})

    def check_limit(self, phase, now):
        elapsed = now - self.started
        if elapsed + sum(self.saved.values()) >= CAMPAIGN_SECONDS:
            raise BudgetLimit(f"Campaign reached the {CAMPAIGN_SECONDS} s limit during {phase}")
        if elapsed + self.carried_case_time >= self.limit:
            raise BudgetLimit(f"{phase} reached the {self.limit} s limit for {self.case}")

    def check(self, phase, machine, checkpoint=None, detail=None):
        now = perf_counter()
        self.check_limit(phase, now)
        if now - self.heartbeat >= 60:
            elapsed = now - self.started
            status = f"PC {machine.cpu.reg(15):08X}, NOR {machine.flash.completed_operations:,}"
            if detail is not None:
                status += ", " + json.dumps(detail(), separators=(",", ":"))
            print(f"[L3 {self.case}] {phase}, {elapsed:.0f} s this segment, {status}", flush=True)
            self.save()
            if checkpoint is not None:
                checkpoint()
            self.heartbeat = now


def l3_profile(path):
    profile = OT756Profile(**json.loads(path.read_text(encoding="utf-8"))["profile"])
    if profile.fast_nor:
        raise ValueError("The input profile uses shortened NOR timing")
    profile, work = select_epoch_policy(profile, "runtime-default")
    if lineage(profile.virtual_epoch_policy, work, False) != "L3":
        raise ValueError("Campaign requires runtime-default L3 scheduling")
    return replace(profile, fast_nor=False), work


@contextmanager
def restored(firmware, profile, snapshot, directory, *, writable=False):
    directory.mkdir(parents=True, exist_ok=True)
    backing = directory / f"run-{uuid4().hex}.nv"
    shell = OT756Machine(firmware, profile, output=directory, nvram=backing,
                         sim_inserted=True, audio_config={"enabled": False}, fresh=True)
    try:
        machine = load_state(shell, snapshot)
    finally:
        state.dispose(shell)
    try:
        if machine.flash.path != backing or machine.profile.fast_nor:
            raise ValueError("Checkpoint changed stock timing or disposable backing")
        machine.profile = profile
        if writable:
            seed_durable_backing(machine.flash)
        yield machine
    finally:
        state.dispose(machine)


def new_row(case):
    return dict(lineage="L3", case=case, url="file:" + ROOT + case + ".XHTML", opens=[],
                dispatch=[], dispatch_rejections=[], local_errors=[], presentation=[], contacts=[],
                lcd={}, browser_urls=[])


def editor_text(raw_hex):
    if raw_hex is None:
        return None
    raw = bytes.fromhex(raw_hex)
    try:
        return raw[1:].decode("utf-16-be") if raw.startswith(b"\x80") else raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


class SubmissionObserved(Exception):
    pass


class FormRun(WapNavigation):
    # Use the proved keypad and renderer observers, with our own bounded machine session.
    text_input_class = None
    compact_link = LinkNavigation.compact_link
    anchor_url = LinkNavigation.anchor_url
    link_position = LinkNavigation.link_position
    browser_schedule = LinkNavigation.browser_schedule

    def __init__(self, machine, work, directory, row, case, budget, *, inspect_staged_body=None, handoff=None):
        self.m, self.work, self.budget = machine, work, budget
        self.inspect_staged_body = inspect_staged_body
        self.handoff = handoff
        self.args = SimpleNamespace(out=directory)
        self.state = {"quanta": 0}
        self.trace = None
        self.events = []
        self.focus_events = dict.fromkeys(FOCUS_KEYS.values(), 0)
        self.hub_checkpoint = None
        self.bind_navigation(row, (FIXTURES / f"{case}.XHTML").read_bytes())
        self.bind_ui()
        for path in directory.glob("*.png"):
            if match := CAPTURE_FILE.fullmatch(path.name):
                self.screenshot_step = max(self.screenshot_step, int(match[1] or match[2] or 0))
        for address in (*ACTIVATIONS, STAGED, NETWORK, LOCAL, FILE_RESOLVER, *FILE_RESOLVER_RETURNS, LOCAL_ENQUEUE,
                        FORM_ACTION, BUILD_FAILED, COLLECT_PAIR):
            machine.uc.hook_add(UC_HOOK_CODE, self.observe_form, begin=address, end=address)

    def saved_frame(self, stage):
        # A resumed form case can take any number of captures. Keep the next
        # number even when an interrupted attempt left an unlisted PNG.
        step = self.screenshot_step + 1
        frame = self.frame(f"frame-{step:02d}-{stage}.png")
        if "png" in frame:
            self.screenshot_step = step
            frame["step"] = step
        return frame

    def hub_progress(self):
        queue, reclaim = queue_state(self.m)
        view = self.view_id()
        return dict(view=view, view_name=view_name(view), task=f"0x{self.m.u32(TCB_CURRENT):04X}", epoch=self.m.quanta,
                    queue=queue, reclaim=reclaim, lcd_writes=self.m.board.lcd.gram_pixel_writes,
                    browser=browser_lifecycle(self.m.read), **self.browser_schedule())

    def run_epoch(self, stage):
        navigating = self.submitting and self.trace is None and "hub_link" in self.row
        if stage == "native deferred Select timer":
            detail = self.deferred_key_progress
        else:
            detail = self.hub_progress if self.row["case"] == HUB or navigating else None
        self.budget.check(stage, self.m, checkpoint=self.hub_checkpoint, detail=detail)
        stop = self.m.run(1, quantum=self.work[0], device_ticks=self.work[1])
        self.state["quanta"] += 1
        return stop

    def step(self, stage, typing=None):
        stop = self.run_epoch(stage)
        if typing is not None:
            stop = typing.after_run(stop)
        if stop == "forms-submitted":
            raise SubmissionObserved
        if stop == "forms-staging-failed":
            raise SubmissionObserved("BUILD FAILED")
        if stop != "budget_exhausted":
            raise RuntimeError(f"{stage} stopped with {stop} at PC {self.m.cpu.reg(15):08X}")

    def wait_loaded(self):
        target = ROOT + self.row["case"] + ".XHTML"

        def outcome():
            result = classify(self.row, target)
            if result == "rejected" or self.row.get("matched_browser_paint"):
                return result
            return None

        result = self.wait("target document paint or rejection", outcome, sample=32)
        self.capture("loaded")
        return result

    def deferred_key_progress(self):
        timer = self.m.board.queued_timer.active or {}
        return dict(timer_id=self.word(DEFERRED_KEY_TIMER), active_due_ticks=timer.get("due_ticks"),
                    raw_ticks=self.m.board.timers.elapsed_ticks, **self.hub_progress())

    def deferred_key_pending(self):
        if self.word(DEFERRED_KEY_TIMER):
            return True
        count, kind, _, value = unpack("<H2xHHI", self.ram(BROWSER_PRIORITY_QUEUE, 12))
        return bool(count and kind == 1 and value in (0x800000D4, 0x800000D5))

    def wait_deferred_key(self):
        # L3 advances four raw ticks per epoch. Let the guest timer and its
        # queued Select finish under the existing wall budget before another key.
        # Openwave can hold dispatch while a delivered Select has its editor
        # open. The consumed priority packet, rather than that flag, is proof.
        while self.deferred_key_pending():
            if self.handoff is not None and self.handoff.started is not None:
                return
            for _ in range(16):
                self.step("native deferred Select timer")

    def wait_key_action(self, stage, ready, *, epochs):
        # A Select can reach the priority queue and arm a native timer without
        # immediately entering the focused control. Keep the fallback separate.
        def action_or_timer():
            if value := ready():
                return (value,)
            if self.deferred_key_pending():
                return (None,)
            return None

        observed, = self.wait(stage, action_or_timer, sample=16, epochs=epochs)
        self.wait_deferred_key()
        if observed:
            return observed
        return self.wait(stage, ready, sample=16, epochs=epochs)

    def settle_form_focus(self):
        self.wait_deferred_key()
        # The deferred packet can leave the queue before its handler binds
        # the modal editor or returns control to the form.
        self.wait("form or editor after deferred Select", lambda: self.editor_ready()
                  if self.view_id() != 1 else self.browser_document() and dispatch_idle(self.browser_schedule()),
                  sample=16, epochs=8192)

    def paint_matches_document(self, document, _key):
        # The active view must be backed by the exact matched compiler input.
        view = BROWSER_VIEWS + 612 * document["index"]
        handle = self.row.get("parser", {}).get("document_handle")
        return bool(handle and self.word(view + COMPILED_BODY_HANDLE_OFFSET) == handle)

    def load_hub(self, stage, checkpoint):
        if stage == "imports":
            if self.browser_document():
                stage = "browser-ready"
                checkpoint(stage)
            else:
                self.start_wap()
                stage = "wap-opening"
                checkpoint(stage)
        if stage == "wap-opening":
            self.hub_checkpoint = lambda: checkpoint("wap-opening")
            try:
                self.await_wap()
            finally:
                self.hub_checkpoint = None
            self.start_homepage()
            stage = "homepage-opening"
            checkpoint(stage)
        if stage == "homepage-opening":
            self.hub_checkpoint = lambda: checkpoint("homepage-opening")
            try:
                self.await_homepage()
            finally:
                self.hub_checkpoint = None
            checkpoint("browser-ready")
        if not self.browser_document():
            raise ValueError("The hub checkpoint has no foreground browser document")
        self.row["hub_route"] = "harness URL through native local request queue"
        self.submitting = True
        request_hub(self)
        if self.wait_loaded() == "rejected":
            raise ValueError("The stored hub page was rejected")

    def document_tags(self):
        doc = self.browser_document()
        if doc is None:
            return None, []
        pointer = BROWSER_VIEWS + 612 * doc["index"]
        table, count, selected = unpack("<Ihh", self.ram(pointer, 8))
        extent = self.browser_allocation(table, count * 4) if 0 < count <= 1024 else None
        if extent is None:
            return None, []
        tags = []
        for index, (handle,) in enumerate(iter_unpack("<I", self.ram(extent[0], count * 4))):
            if tag := self.browser_allocation(handle, 32):
                data = self.ram(tag[0], 32)
                if data[0] in CONTROL_KINDS:
                    tags.append(dict(index=index, kind=data[0], control=CONTROL_KINDS[data[0]],
                                     locator=f"0x{unpack_from('<I', data, 28)[0]:08X}",
                                     focusable_flag=bool(data[12] & 1)))
        return selected, tags

    def focus_index(self, wanted):
        self.settle_form_focus()
        if self.view_id() != 1 and self.editor_content() is not None:
            self.confirm_editor(dismiss_empty=True)
        position = self.focus_position()
        for _ in range(FOCUS_STEPS):
            if position is None:
                break
            table, selected, _ = position
            if selected == wanted:
                return
            self.press("down" if selected < wanted else "up")
            # A contact can scroll without changing the selected tag. Wait
            # for that native move and let dispatch finish before another key.
            def moved():
                current = self.focus_position()
                if (current and current[0] == table and current != position
                        and dispatch_idle(self.browser_schedule())):
                    return current
                return None

            position = self.wait_key_action("native focus or viewport scroll", moved, epochs=8192)
        if position and position[1] == wanted:
            return
        raise TimeLimit(f"Native focus did not reach element {wanted}")

    def follow_hub(self):
        self.capture("from-hub")
        self.wait_deferred_key()
        self.wait("hub dispatch idle before link selection", lambda: dispatch_idle(self.browser_schedule()),
                  sample=16, epochs=8192)
        position = self.link_position()
        if position is None:
            raise ValueError("The ready document does not have the requested native hub link")
        _, index, tag = position
        self.focus_index(index)
        document = self.browser_document()
        if self.link_position() != (index, index, tag):
            raise ValueError(f"The native hub link for {self.row['url']} did not retain focus")
        self.capture("hub-link-selected")
        self.row["hub_link"] = dict(index=index, tag=tag, href=self.row["url"])

        def queued_anchor():
            if wrong := self.row.get("unexpected_anchor_request"):
                raise ValueError(f"The native hub link queued {wrong['url']} while opening {self.row['url']}")
            return self.row.get("anchor_request")

        self.submitting = True
        self.press("select")
        try:
            self.wait_key_action("native hub link request", queued_anchor, epochs=8192)
        except BudgetLimit:
            raise
        except TimeLimit:
            schedule = self.browser_schedule()
            if (self.events or self.row["browser_urls"] or not dispatch_idle(schedule) or schedule["event_count"]
                    or int.from_bytes(self.ram(BROWSER_PRIORITY_QUEUE, 2), "little")
                    or self.browser_document() != document or self.link_position() != (index, index, tag)):
                raise
            self.press("left_soft")
            self.wait_key_action("native hub link request from Select softkey", queued_anchor, epochs=8192)
        return self.wait_loaded()

    def softkeys(self, stem):
        lcd = self.m.board.lcd.projection()
        if not lcd["available"] or (lcd["width"], lcd["height"]) != (128, 160):
            return {"available": False}
        name = f"{stem}-softkeys.png"
        Image.frombytes("RGB", (128, 160), lcd["rgb"]).crop((0, 143, 128, 160)).save(self.args.out / name)
        label = "Confirm" if editor_confirm_visible(lcd) else None
        for candidate, checksum in (("Edit", ADDRESS_EDIT_SOFTKEY_SHA256),
                                    ("End", ADDRESS_END_SOFTKEY_SHA256),
                                    ("Select", ADDRESS_SELECT_SOFTKEY_SHA256)):
            if softkey_matches(lcd, 0, 56, checksum):
                label = candidate
                break
        return dict(available=True, left_label=label, right_label=None, image=name)

    def focus_scan(self):
        self.settle_form_focus()
        if self.view_id() != 1 and self.editor_content() is not None:
            self.confirm_editor(dismiss_empty=True)
        initial, tags = self.document_tags()
        if initial is None:
            raise ValueError("No foreground document tag table after load")
        indexed = {tag["index"]: tag | {"focus": []} for tag in tags}
        self.row["focus_scan"] = scan = {"passes": {}, "scroll": []}
        for key in ("initial", "down", "up"):
            visited = set()
            for _ in range(1 if key == "initial" else FOCUS_STEPS):
                if key != "initial":
                    before = self.focus_position()
                    expected = FOCUS_KEYS[key]
                    count = self.focus_events[expected]
                    self.press(key)
                    try:
                        self.wait_key_action(f"Openwave {key} focus or scroll", lambda: (
                            self.focus_position() != before or self.focus_events[expected] > count
                        ) and dispatch_idle(self.browser_schedule()),
                                             epochs=2048)
                    except BudgetLimit:
                        raise
                    except TimeLimit:
                        timer = self.word(DEFERRED_KEY_TIMER)
                        if timer:
                            queue = self.ram(BROWSER_PRIORITY_QUEUE, 12)
                            count, kind, flags, action = unpack("<H2xHHI", queue)
                            scan["deferred_key"] = dict(timer=timer, queued=count, head_kind=kind,
                                                        head_flags=flags, head_action=f"0x{action:08X}")
                        scan["passes"][key] = "BROWSER KEY DEFERRED" if timer else "BROWSER KEY NOT OBSERVED"
                        break
                selected, _ = self.document_tags()
                position = self.focus_position()
                if selected is None or position in visited:
                    break
                if key != "initial" and before and position and position[2] != before[2]:
                    step = f"scroll-{key}-{len(visited)}"
                    self.capture(step)
                    scan["scroll"].append(dict(key=key, before=before[2], after=position[2],
                                               frame=self.row["lcd"][step]))
                visited.add(position)
                if selected in indexed:
                    tag = indexed[selected]
                    if key not in tag["focus"]:
                        tag["focus"].append(key)
                    if "frame" not in tag:
                        self.capture(f"focus-{selected}")
                        tag["frame"] = self.row["lcd"][f"focus-{selected}"]
                        tag["softkeys"] = self.softkeys(f"focus-{selected}")
                        save_state(self.m, self.args.out / f"focus-{selected}.ppst")
            scan["passes"].setdefault(key, "OBSERVED")
            if "deferred_key" in scan:
                break
        return list(indexed.values())

    def focus_position(self):
        document = self.browser_document()
        if document is None:
            return None
        view = BROWSER_VIEWS + 612 * document["index"]
        return (document["tag_table"], unpack("<h", self.ram(view + 6, 2))[0],
                unpack("<hh", self.ram(view + 0x1E, 4)))

    def observe_ui(self, uc, address, width, data):
        if address == BROWSER_EVENT:
            packet = self.ram(self.m.cpu.reg(0), 8)
            if len(packet) == 8:
                kind, action = unpack("<II", packet)
                if kind == 1 and action in self.focus_events:
                    self.focus_events[action] += 1
        super().observe_ui(uc, address, width, data)

    def editor_content(self):
        target = focused_text_target(self.m)
        if target is None or target.get("read_only"):
            return None
        if target["kind"] == "native_browser":
            return bytes(target["content"]).hex()
        return self.ram(target["buffer"], target["count"]).hex()

    def editor_ready(self):
        # A browser text field may become readable before its modal editor
        # binds. The modal owns input while the browser callback stays busy.
        view = self.bound_view_except()
        return (view is not None and self.editor_content() is not None
                and (view != 1 or dispatch_idle(self.browser_schedule())))

    def confirm_editor(self, activation_key=None, *, dismiss_empty=False):
        self.wait("editor binding before confirmation", self.editor_ready, sample=16, epochs=2048)
        modal = self.view_id() != 1
        lcd = self.m.board.lcd.projection()
        if dismiss_empty and modal and editor_text(self.editor_content()) == "":
            key = "back"
        else:
            key = "left_soft" if modal or editor_confirm_visible(lcd) else activation_key or "select"
        self.press(key)
        self.wait_key_action("return to the form after editing", lambda: (
            self.browser_document() and (modal or self.editor_content() is None)
            and dispatch_idle(self.browser_schedule())
        ), epochs=8192)

    def type_probe(self, text="a", *, require_empty=False):
        first = self.type_once(text, require_empty=require_empty)
        counts = first.get("counts", {})
        queued = counts.get("queued", 0)
        # The native editor can take over after admission but before the
        # adapter's first safe dispatch boundary. Retry only a fully cancelled
        # batch so a character already consumed by the guest stays unique.
        if (first["status"] == "UNCHANGED" and first["before_hex"] == first["after_hex"]
                and queued and queued == counts.get("cancelled") == counts.get("discarded_context")
                and not (counts.get("completed") or counts.get("browser_consumed"))):
            second = self.type_once(text, require_empty=require_empty)
            second["prior_context_attempt"] = first
            return second
        return first

    def type_once(self, text, *, require_empty):
        inline_since = None

        def bound_editor():
            # The inline target can briefly resolve while a queued text
            # activation is handing off to the handset editor.
            nonlocal inline_since
            if not self.editor_ready():
                inline_since = None
                return False
            if self.view_id() != 1:
                return True
            if inline_since is None:
                inline_since = self.m.quanta
            return self.m.quanta - inline_since >= 256

        try:
            self.wait("editor binding before typing", bound_editor, sample=16, epochs=2048)
        except BudgetLimit:
            raise
        except TimeLimit:
            return {"status": "NO EDITOR"}
        before = self.editor_content()
        if require_empty and editor_text(before) != "":
            return dict(status="FIELD NOT EMPTY", before_hex=before)
        if require_empty and self.editor_case() is not None:
            self.select_literal_case()
        typing = (self.text_input_class or NativeTextInput)(self.m)
        try:
            typing.set_enabled(True)
            admission = typing.queue_text(text)
            for _ in count() if getattr(self, "wall_only", False) else range(max(1024, 512 * len(text))):
                if not (typing.pending or typing.busy or typing.browser_outstanding is not None):
                    break
                self.step("native text input", typing)
            else:
                if typing.busy:
                    raise TimeLimit("Native text input did not return to its owner")
                return dict(status="PENDING", input=text, counts=dict(typing.counts))
            after = self.editor_content()
            after_text = editor_text(after)
            changed = after_text == text if require_empty else after is not None and after != before
            return dict(status="CHANGED" if changed else "UNCHANGED",
                        input=text, before_hex=before, after_hex=after, after_text=after_text,
                        rejected=admission["rejected"], counts=dict(typing.counts))
        except (Trap, BudgetLimit, KeyboardInterrupt):
            self.row["typing_interruption"] = typing.snapshot()
            raise
        finally:
            typing.close(disposing=typing.busy)

    def activate_control(self, tag):
        index = tag["index"]
        self.wait_deferred_key()
        if self.document_tags()[0] != index:
            raise ValueError(f"Element {index} lost focus before activation")
        view = self.view_id()
        editor = self.editor_content()
        self.events.clear()

        def activated():
            return (self.editor_content() != editor or self.bound_view_except(view) is not None
                    or any(event != "compact-select" for event in self.events))

        def settled():
            if tag["kind"] == 0x1B:
                return self.editor_ready()
            return (self.bound_view_except(view) is not None
                    or (self.view_id() == view and dispatch_idle(self.browser_schedule())))

        first = "left_soft" if tag["kind"] == 0x1B else "select"
        second = "select" if first == "left_soft" else "left_soft"
        for key in (first, second):
            self.press(key)
            try:
                self.wait_key_action(f"native {tag['control']} activation", activated, epochs=2048)
                self.wait("control activation settled", settled, sample=16, epochs=2048)
                return key
            except BudgetLimit:
                raise
            except TimeLimit:
                if activated():
                    return key
                if (not dispatch_idle(self.browser_schedule()) or self.document_tags()[0] != index
                        or int.from_bytes(self.ram(BROWSER_PRIORITY_QUEUE, 2), "little")):
                    break
        return None

    def probe_control(self, tag):
        index = tag["index"]
        before, view, editor = self.frame(), self.view_id(), self.editor_content()
        key = self.activate_control(tag)
        self.capture(f"select-{index}")
        after = self.row["lcd"][f"select-{index}"]
        changed_view = self.view_id() != view
        changed_frame = before.get("sha256") != after.get("sha256")
        events = list(self.events)
        if self.editor_content() is not None and ("text" in events or editor != self.editor_content()):
            outcome = "editor"
        elif "toggle" in events:
            outcome = "toggle"
        elif "browser-popup" in events and changed_frame:
            outcome = "browser popup"
        elif changed_view or (key and changed_frame):
            outcome = "changed view" if changed_view else "changed frame"
        elif key and "file-picker-hook" in events:
            outcome = "picker hook returned without a chooser"
        else:
            outcome = "nothing visible" if key else "activation not observed"
        entries = []
        if tag["kind"] == 0x1C and changed_view and outcome != "editor":
            # Preserve projected labels and categories when an unexpected
            # selector appears. Raw frames allow transcription of unknown labels.
            seen = set()
            for number in range(12):
                frame = self.saved_frame(f"selector-{index}-{number}")
                if frame.get("sha256") in seen or self.view_id() == view:
                    break
                seen.add(frame.get("sha256"))
                entries.append(frame)
                self.press("down")
        typed = self.type_probe() if outcome == "editor" else {"status": "NO EDITOR"}
        if outcome == "editor":
            self.capture(f"typed-{index}")
        back = None
        if key or changed_view:
            self.press("back")
            self.capture(f"back-{index}")
            back = self.row["lcd"][f"back-{index}"]
        return dict(outcome=outcome, key=key, native_events=events, select_frame=after, typing=typed,
                    selector_frames=entries, selector_entries_status="READ FRAME LABELS" if entries else None,
                    back_frame=back)

    def handle_bytes(self, handle, maximum):
        if extent := self.browser_allocation(handle, 0):
            pointer, size = extent
            return size, self.ram(pointer, min(size, maximum)) if size else b""
        return (None if handle else 0), b""

    def url(self, handle):
        _, value = self.handle_bytes(handle, 2048)
        return value.split(b"\0", 1)[0].decode("ascii", "replace")

    def request(self, code, url, headers, body):
        size, raw = self.handle_bytes(body, 256)
        header_size, entries = self.handle_bytes(headers, 8192)
        fields = []
        if len(entries) >= 8:
            count = unpack_from("<I", entries)[0]
            for offset in range(8, min(8 + 12 * count, len(entries) - 11), 12):
                field_code, handle = entries[offset], unpack_from("<I", entries, offset + 8)[0]
                _, value = self.handle_bytes(handle, 512)
                fields.append(dict(code=f"0x{field_code:02X}", name=HEADER_NAMES.get(field_code),
                                   value=value.rstrip(b"\0").decode("latin-1")))
        request = dict(method={0: "GET", 1: "POST"}.get(code), method_code=code, url=url,
                       headers=fields, headers_length=header_size, body_length=size,
                       body_first_256_hex=raw.hex(), header_table_first_256_hex=entries[:256].hex())
        if self.trace and self.trace.get("path_probe") == UPLOAD_URL:
            expected = (FIXTURES / "F0.XHTML").read_bytes()
            _, content = self.handle_bytes(body, size or 0)
            request["fixture_in_body"] = dict(path=UPLOAD_PATH, sha256=digest(expected),
                                              bytes_present=expected in content)
        return request

    def observe_form(self, uc, address, _width, _data):
        if address == LOCAL_ENQUEUE and self.submitting and self.trace is None:
            handle = self.m.cpu.reg(0)
            extent = self.browser_allocation(handle, 8)
            url = self.url(self.word(extent[0] + 4)) if extent else None
            if url == self.row["url"]:
                field = "hub_request" if self.row["case"] == HUB else "anchor_request"
                self.row[field] = dict(handle=handle, url=url, epoch=self.m.quanta)
            elif url and "hub_link" in self.row and url.startswith("file:" + ROOT):
                self.row["unexpected_anchor_request"] = dict(handle=handle, url=url, epoch=self.m.quanta)
            return
        if address in ACTIVATIONS:
            self.events.append(ACTIVATIONS[address])
        if self.trace is None:
            return
        cpu = self.m.cpu
        destination = "file:" + ROOT + "F0.XHTML" if self.row["case"] == "F7" else ACTION
        if address in (FORM_ACTION, BUILD_FAILED):
            self.trace.setdefault("action_sites", []).append(f"0x{address:08X}")
            return
        if address == COLLECT_PAIR:
            size, value = self.handle_bytes(cpu.reg(1), 256)
            self.trace.setdefault("pairs", []).append(dict(
                name=self.url(cpu.reg(0)), value_length=size, value_first_256_hex=value.hex(),
                file_kind=bool(self.word(cpu.reg(13)))))
        elif address == STAGED:
            descriptor = cpu.reg(2)
            url = self.url(self.word(descriptor + 4))
            if (url.split("?", 1)[0].casefold() == destination.casefold()
                    and (self.handoff is None or "staged" not in self.trace)):
                method = self.ram(descriptor + 0x18, 1)[0]
                body_handle = self.word(descriptor + 0x14)
                staged = self.request(method, url, self.word(descriptor + 8), body_handle)
                self.trace["staged"] = staged
                if self.inspect_staged_body is not None:
                    _, body = self.handle_bytes(body_handle, staged["body_length"] or 0)
                    staged["body_verification"] = self.inspect_staged_body(body)
                if self.handoff is not None:
                    self.handoff.stage(body_handle)
        elif ((address == FILE_RESOLVER and self.row["case"] == "F7"
               and cpu.reg(14) == (FILE_RESOLVER_RETURNS[0] | 1))
              or (address == LOCAL and self.row["case"] != "F7" and self.trace.get("path_probe"))):
            url = self.url(cpu.reg(0))
            lookup = self.trace.get("path_probe", UPLOAD_URL)
            if url.split("?", 1)[0].casefold() == lookup.casefold():
                self.trace.setdefault("lookup_urls", []).append(url)
        elif (address in FILE_RESOLVER_RETURNS and (self.row["case"] == "F7" or getattr(self, "wall_only", False))
              and self.url(cpu.reg(6)) in self.trace.get("lookup_urls", [])):
            if self.row["case"] == "F7" and cpu.reg(0):
                self.trace["local_lookup_return"] = f"0x{address:08X}"
            if getattr(self, "wall_only", False):
                self.trace.setdefault("loader_returns", []).append(
                    dict(address=f"0x{address:08X}", r0=f"0x{cpu.reg(0):08X}"))
        elif address == NETWORK and self.url(cpu.reg(2)).split("?", 1)[0].casefold() == destination.casefold():
            if self.handoff is not None and "network" in self.trace:
                return
            if self.handoff is not None and not self.handoff.matches_post():
                return
            self.trace["network"] = self.request(cpu.reg(1), self.url(cpu.reg(2)), cpu.reg(3),
                                                  self.word(cpu.reg(13)))
            if self.handoff is None:
                self.m.pending = ("stop", "forms-submitted")
                uc.emu_stop()
            else:
                self.handoff.network()

    def submit(self, index, trace):
        self.focus_index(index)
        opened = len(self.row["opens"])
        errors = len(self.row["local_errors"])
        self.trace = trace
        self.submitting = True
        try:
            self.press("select")
            for epoch in count() if getattr(self, "wall_only", False) else range(8192):
                if self.deferred_key_pending():
                    self.wait_deferred_key()
                if self.handoff is not None and "network" in trace:
                    trace["status"] = "NETWORK ENTRY"
                    break
                if self.row["case"] == "F7":
                    status = local_submission_status(trace, self.row["local_errors"][errors:])
                    if status:
                        trace["status"] = status
                        break
                if "0x03EEC370" in trace.get("action_sites", []):
                    trace["status"] = "BUILD FAILED"
                    break
                started = any(trace.get(field) for field in ("action_sites", "lookup_urls", "staged", "pairs"))
                if (epoch == 512 and not started and self.document_tags()[0] == index
                        and dispatch_idle(self.browser_schedule())
                        and not int.from_bytes(self.ram(BROWSER_PRIORITY_QUEUE, 2), "little")):
                    self.press("left_soft")
                self.step("form request observation")
            else:
                trace["status"] = "STAGED ONLY" if "staged" in trace else "NO TRACE"
        except SubmissionObserved as observed:
            trace["status"] = str(observed) or "NETWORK ENTRY"
        finally:
            self.trace = None
            if self.row["case"] == "F7" or trace.get("path_probe"):
                trace["file_opens"] = self.row["opens"][opened:]
            self.capture(f"after-submit-{len(self.row['lcd'])}")


def import_state(machine, transfer, directory, receipt, active, completed=None, *, snapshot_notice=None):
    # Alternate files so an interrupted state write cannot replace the state
    # named by the last complete journal. A bridge snapshot also needs its host half.
    current = receipt.get("snapshot")
    name = "imports-1.ppst" if current == "imports-0.ppst" else "imports-0.ppst"
    path = directory / name
    if transfer.busy:
        if transfer._handoff is not None or machine.pending is not None:
            return
        host = save_bridge(transfer, path)
    else:
        save_state(machine, path)
        host = None
    if snapshot_notice:
        snapshot_notice(path)
    imports = receipt["imports"] if completed is None else [*receipt["imports"], completed]
    updated = receipt | dict(snapshot=name, snapshot_sha256=digest(path.read_bytes()),
                             active=active, host=host, imports=imports)
    atomic_json(directory / "preparation.json", updated)
    receipt.update(updated)


def import_fixtures(machine, work, directory, manifest, receipt, budget, *,
                    snapshot_notice=None, storage_idle=None, transfer_factory=file_transfer.NativeFileTransfer):
    imported = {item["path"] for item in receipt["imports"]}
    inputs = [name for name in manifest if ROOT + name not in imported]
    if not inputs:
        return
    if not receipt.get("active"):
        if storage_idle is None:
            if queue_state(machine) != (0, 5) or machine.flash.pending:
                raise ValueError("Start with a settled Home checkpoint with queue 0 and reclaim state 5")
        elif not storage_idle(machine):
            raise ValueError("Native storage was busy when the fixture import was queued")
    transfer = transfer_factory(machine)
    def checkpoint(active, completed=None):
        import_state(machine, transfer, directory, receipt, active, completed, snapshot_notice=snapshot_notice)

    try:
        for name in inputs:
            path = FIXTURES / name
            if receipt.get("active"):
                if receipt["active"] != name:
                    raise ValueError("Interrupted bridge fixture does not match the import order")
                restore_bridge(transfer, receipt["host"], path.read_bytes())
                first_nor = receipt["active_first_nor"]
            else:
                first_nor = machine.flash.completed_operations
                receipt["active_first_nor"] = first_nor
                transfer.request(path)
                checkpoint(name)
            print(f"[L3 preparation] Importing {name}", flush=True)
            try:
                while transfer.busy:
                    budget.check(f"import {name}", machine, lambda: checkpoint(name))
                    stop = transfer.after_run(machine.run(1, quantum=work[0], device_ticks=work[1]))
                    if stop != "budget_exhausted":
                        raise RuntimeError(f"Typed bridge stopped while importing {name}: {stop}")
            except (TimeLimit, KeyboardInterrupt):
                checkpoint(name)
                raise
            result = transfer.last_result
            if (not result or result["status"] != "PASS" or result["path"] != ROOT + name
                    or result["sha256"] != manifest[name] or result["verified"] != result["size"]
                    or not result["durable"] or machine.flash.pending is not None):
                raise ValueError(f"Typed bridge did not verify {name}: {result}")
            completed = result | {"nor_operations": machine.flash.completed_operations - first_nor}
            checkpoint(None, completed)
    finally:
        transfer.close()


def stored_fixtures(firmware_bytes, snapshot, manifest):
    _, inventory = volume_inventory(snapshot_bank(firmware_bytes, snapshot))
    verified = []
    for name, checksum in manifest.items():
        path = ROOT + name
        if path in inventory["files"]:
            row = inventory["files"][path]
            if row.get("sha256") != checksum:
                raise ValueError(f"The checkpoint contains different bytes for {path}")
            verified.append(dict(path=path, sha256=checksum, status="REUSED", durable=True))
    return verified


def save_hub_checkpoint(machine, directory, journal_path, receipt, stage, hub, *, snapshot_notice=None):
    previous = receipt.get("hub_checkpoint", {}).get("snapshot")
    name = HUB_CHECKPOINTS[1] if previous == HUB_CHECKPOINTS[0] else HUB_CHECKPOINTS[0]
    path = directory / name
    save_state(machine, path)
    if snapshot_notice:
        snapshot_notice(path)
    updated = receipt | {"hub_checkpoint": dict(snapshot=name, sha256=digest(path.read_bytes()),
                                                stage=stage, row=deepcopy(hub))}
    atomic_json(journal_path, updated)
    receipt.update(updated)


def prepare(args, profile, work, firmware_bytes, manifest, budget, *, session_factory=FormRun,
            before_import=None, snapshot_notice=None, storage_idle=None,
            transfer_factory=file_transfer.NativeFileTransfer):
    directory = args.out
    journal_path = directory / "preparation.json"
    receipt = read_object(journal_path, dict(status="PREPARING", imports=[]))
    ready = directory / "fixtures-ready.ppst"
    if receipt["status"] == "READY":
        if digest(ready.read_bytes()) != receipt["ready_sha256"]:
            raise ValueError("The fixtures-ready checkpoint differs from its receipt")
        return ready
    # Earlier receipts used STALLED for deadline exits as well as native failures.
    diagnostic = receipt.get("diagnostic", "")
    legacy_budget_stop = (re.fullmatch(r".+ reached the \d+ s limit for preparation", diagnostic)
                          or diagnostic.startswith("Campaign reached 90 minutes during "))
    saved = receipt.get("hub_checkpoint")
    # Old runs with all imports complete were stopped before this hub route existed.
    old_hub_stall = len(receipt["imports"]) == len(manifest) and not saved and not receipt.get("hub_route")
    # Older runners tried the local request as soon as the homepage appeared.
    early_hub_request = (diagnostic == "Openwave is already dispatching a request"
                         and saved and saved.get("stage") == "browser-ready")
    if receipt["status"] == "STALLED" and not (old_hub_stall or legacy_budget_stop or early_hub_request):
        return None
    source = args.checkpoint
    stage = "imports"
    hub = new_row(HUB)
    if saved:
        if (saved["snapshot"] not in HUB_CHECKPOINTS
                or saved["stage"] not in ("wap-opening", "homepage-opening", "browser-ready")):
            raise ValueError("Unexpected browser preparation checkpoint")
        source = directory / saved["snapshot"]
        if digest(source.read_bytes()) != saved["sha256"]:
            raise ValueError("The browser preparation checkpoint differs from its receipt")
        stage, hub = saved["stage"], saved["row"]
        hub["resumed_from"] = stage
    elif name := receipt.get("snapshot"):
        if name not in ("imports-0.ppst", "imports-1.ppst"):
            raise ValueError("Unexpected import checkpoint name")
        source = directory / name
        if digest(source.read_bytes()) != receipt["snapshot_sha256"]:
            raise ValueError("The import checkpoint differs from its receipt")
    else:
        receipt["imports"] = stored_fixtures(firmware_bytes, source, manifest)
        if receipt["imports"]:
            print(f"[L3 preparation] Seed contains {len(receipt['imports'])}/{len(manifest)} exact fixtures",
                  flush=True)
    try:
        budget.check_limit("preparation", perf_counter())
        receipt["status"] = "PREPARING"
        receipt.pop("diagnostic", None)
        if source != args.checkpoint:
            print(f"[L3 preparation] Resuming {source.name}, {len(receipt['imports'])}/{len(manifest)} verified",
                  flush=True)
        with restored(args.firmware, profile, source, directory, writable=True) as machine:
            session = None
            if (before_import is not None and stage == "imports" and not receipt.get("active")
                    and len(receipt["imports"]) < len(manifest)):
                session = session_factory(machine, work, directory, hub, HUB, budget)
                before_import(session)
            import_fixtures(machine, work, directory, manifest, receipt, budget, snapshot_notice=snapshot_notice,
                            storage_idle=storage_idle, transfer_factory=transfer_factory)
            baseline = machine.flash.completed_operations
            previous_ops = hub.get("nor_operations", 0)
            receipt["hub_route"] = "native local request"
            if session is None:
                session = session_factory(machine, work, directory, hub, HUB, budget)

            def checkpoint(next_stage):
                hub["nor_operations"] = previous_ops + machine.flash.completed_operations - baseline
                hub["progress"] = session.hub_progress()
                try:
                    save_hub_checkpoint(machine, directory, journal_path, receipt, next_stage, hub,
                                        snapshot_notice=snapshot_notice)
                except (ValueError, Trap) as error:
                    # A snapshot validator can veto a live epoch. Keep the previous
                    # checkpoint and continue the native wait until a safe sample.
                    hub["checkpoint_deferred"] = dict(stage=next_stage, diagnostic=str(error))
                    print(f"[L3 preparation] Checkpoint deferred at {next_stage} · {error}", flush=True)

            try:
                session.load_hub(stage, checkpoint)
            finally:
                hub["nor_operations"] = previous_ops + machine.flash.completed_operations - baseline
                hub["progress"] = session.hub_progress()
                session.capture("hub-final")
                atomic_json(directory / "hub-results.json", hub)
            save_state(machine, ready)
            if snapshot_notice:
                snapshot_notice(ready)
            if len(stored_fixtures(firmware_bytes, ready, manifest)) != len(manifest):
                raise ValueError("The ready checkpoint did not retain all fixtures")
            atomic_json(ready.with_suffix(".json"), dict(profile=profile.snapshot()))
            receipt.update(status="READY", ready_sha256=digest(ready.read_bytes()))
    except KeyboardInterrupt:
        receipt.update(status="PAUSED", diagnostic="Interrupted at the last saved import or hub stage")
        raise
    except BudgetLimit as error:
        receipt.update(status="CAPPED", diagnostic=str(error))
        print(f"[L3 preparation] CAPPED · {error}", flush=True)
    except OBSERVED_ERRORS as error:
        receipt.update(status="STALLED", diagnostic=str(error))
        print(f"[L3 preparation] STALLED · {error}", flush=True)
    finally:
        atomic_json(journal_path, receipt)
    return ready if receipt["status"] == "READY" else None


def confirm_typed_value(session, control, value, *, path_probe=False):
    session.settle_form_focus()
    open_modal = session.view_id() != 1 and session.editor_content() is not None
    key = None if open_modal else session.activate_control(control)
    typed = session.type_probe(value, require_empty=path_probe)
    typed["activation_key"] = key
    session.capture("before-typed-submit")
    if typed["status"] == "CHANGED":
        try:
            session.confirm_editor(key)
        except BudgetLimit:
            raise
        except TimeLimit:
            typed["status"] = "EDITOR EXIT NOT OBSERVED"
    return typed


def file_text_control(controls):
    companion_locators = {tag["locator"] for tag in controls if tag["kind"] == 0x1C}
    return next((tag for tag in controls if tag["kind"] == 0x1B and tag["locator"] in companion_locators), None)


def legacy_wrong_link(row):
    opened = row.get("opens", [])
    expected = row.get("url", "").removeprefix("file:")
    return (row.get("status") == "STALLED" and "loaded_sha256" not in row and "hub_link" not in row
            and row.get("navigation", {}).get("route") == "native hub link"
            and row.get("diagnostic", "").startswith("target document paint or rejection")
            and expected not in opened and any(ROOT + case + ".XHTML" in opened for case in CASES))


def legacy_case_cap(row, case):
    if row.get("status") != "STALLED":
        return False
    diagnostic = row.get("diagnostic", "")
    return bool(re.fullmatch(rf".+ reached the \d+ s limit for {case}", diagnostic)
                or re.fullmatch(r"Campaign reached the \d+ s limit during .+", diagnostic))


def legacy_submit_focus_stall(row):
    return (row.get("status") == "STALLED"
            and row.get("diagnostic") == "native focus change, last bound view 1"
            and any(trace.get("confirmed_sha256") and not trace.get("status")
                    for trace in row.get("submission", {}).values()))


def local_submission_status(trace, errors):
    for error in errors:
        if error["url"] in trace.get("lookup_urls", []):
            trace["local_error"] = error
            return "LOCAL ERROR"
    if trace.get("local_lookup_return"):
        return "LOCAL LOOKUP"
    return None


def recover_saved_local_error(row):
    for trace in row.get("submission", {}).values():
        if trace.get("status"):
            continue
        staged_url = trace.get("staged", {}).get("url", "")
        if staged_url.split("?", 1)[0].casefold() != UPLOAD_URL.casefold():
            continue
        events = trace.get("native_trace", {}).get("events", [])
        saw_resolver = any(
            event.get("pc") == f"0x{FILE_RESOLVER:08X}"
            and event.get("lr") == f"0x{FILE_RESOLVER_RETURNS[0] | 1:08X}"
            and event.get("decoded", {}).get("uri") == staged_url
            for event in events
        )
        if staged_url not in trace.get("lookup_urls", []) and not saw_resolver:
            continue
        for error in row.get("local_errors", []):
            if error["url"] == staged_url:
                trace.update(status="LOCAL ERROR", lookup_urls=[staged_url], local_error=error)
                print("[L3 F7] Reused the saved local request error", flush=True)
                break


def retry_editor_failure(trace):
    typed = trace.get("input", {})
    return (trace.get("editor_probe_version") != EDITOR_PROBE_VERSION
            and trace.get("status") == "VALUE NOT CONFIRMED"
            and (typed.get("status") == "NO EDITOR" or bool(typed.get("counts", {}).get("discarded_context"))))


def reuse_saved_trace(directory, row, control):
    filename = "native-trace.json"
    if not (directory / filename).is_file():
        return
    try:
        trace = read_object(directory / filename, {})
    except json.JSONDecodeError:
        return
    identity = read_object(directory.parent / "plan.json", {}).get("identity", {})
    if (trace.get("lineage") != "L3" or trace.get("case") != row["case"]
            or trace.get("loaded_sha256") != row["loaded_sha256"]
            or not identity.get("firmware_sha256")
            or trace.get("firmware_sha256") != identity["firmware_sha256"]):
        return

    def matches_tag(probe, tag):
        saved_tag = probe.get("tag") or {}
        return all(saved_tag.get(key) == tag[key] for key in ("index", "kind", "locator"))

    picker = trace.get("probes", {}).get("picker", {})
    for tag in row["controls"]:
        if (tag["kind"] == 0x1C and picker.get("status") == "OBSERVED" and matches_tag(picker, tag)
                and picker.get("interaction", {}).get("key") and not tag.get("interaction", {}).get("key")):
            tag["interaction"] = picker["interaction"] | {
                "source_receipt": filename, "capture_directory": picker["capture_directory"],
            }
            tag["native_trace"] = picker["native_trace"]
            print(f"[L3 {row['case']}] Reused the saved companion-button observation", flush=True)
            break

    fixture_hash = identity.get("fixtures_sha256", {}).get("F0.XHTML")
    path = trace.get("probes", {}).get("path", {})
    submissions = row.setdefault("submission", {})
    if (control and fixture_hash and trace.get("path_fixture") == dict(uri=UPLOAD_URL, sha256=fixture_hash)
            and matches_tag(path, control) and path.get("path_probe") == UPLOAD_URL
            and path.get("input", {}).get("status") == "CHANGED"
            and path["input"].get("after_text") == UPLOAD_URL
            and path.get("status") in ("NETWORK ENTRY", "STAGED ONLY", "LOCAL LOOKUP", "LOCAL ERROR", "BUILD FAILED")
            and submissions.get("path", {}).get("status") in (None, "SKIPPED", "NO TRACE", "VALUE NOT CONFIRMED")):
        submissions["path"] = path | {"source_receipt": filename}
        print(f"[L3 {row['case']}] Reused the saved guest-path submission observation", flush=True)


def run_case(args, profile, work, source, case, budget):
    directory = args.out / case
    result_path = directory / "results.json"
    row = read_object(result_path, new_row(case))
    wrong_link = legacy_wrong_link(row)
    focus_stall = legacy_submit_focus_stall(row)
    status = row.get("status")
    retry_edit = status == "INCOMPLETE" and any(retry_editor_failure(trace)
                                                for trace in row.get("submission", {}).values())
    refresh = (status in ("COMPLETE", "PAUSED", "CAPPED", "RUNNING", "LOADED", "INCOMPLETE", "STALLED")
               and "loaded_sha256" in row and (status == "STALLED" or "controls" in row or "submission" in row)
               and row.get("control_probe_version") != CONTROL_PROBE_VERSION)
    if status in ("COMPLETE", "INCOMPLETE", "REJECTED", "STALLED") and not (
            wrong_link or refresh or retry_edit or focus_stall or legacy_case_cap(row, case)):
        return status
    loaded = directory / "loaded.ppst"
    try:
        if "loaded_sha256" not in row:
            # An interrupted navigation starts again from the same hub. Its
            # partial trace cannot prove the new run reached the document.
            prior = row.get("prior_wrong_link")
            if wrong_link:
                prior = dict(diagnostic=row["diagnostic"], opens=row["opens"], navigation=row["navigation"])
            row = new_row(case) | {"status": "RUNNING"}
            if prior:
                row["prior_wrong_link"] = prior
            with restored(args.firmware, profile, source, directory) as machine:
                start_ops, start_epoch = machine.flash.completed_operations, machine.quanta
                try:
                    outcome = FormRun(machine, work, directory, row, case, budget).follow_hub()
                finally:
                    row["navigation"] = dict(route="native hub link", url=row["url"],
                                             nor_operations=machine.flash.completed_operations - start_ops,
                                             epochs=machine.quanta - start_epoch)
                if outcome == "rejected":
                    row["status"] = "REJECTED"
                    return row["status"]
                save_state(machine, loaded)
                row["loaded_sha256"] = digest(loaded.read_bytes())
                atomic_json(result_path, row)
        if digest(loaded.read_bytes()) != row["loaded_sha256"]:
            raise ValueError("The loaded form checkpoint differs from its receipt")
        if refresh:
            name = "control-results-v2.json" if row.get("control_probe_version") == 2 else "legacy-control-results.json"
            atomic_json(directory / name, row)
            row.pop("controls", None)
            row.pop("submission", None)
        if focus_stall:
            row["prior_submit_focus_stall"] = row["diagnostic"]
        row["status"] = "RUNNING"
        row.pop("diagnostic", None)
        if args.smoke and case == "F2":
            row["status"] = "LOADED"
            return row["status"]
        row["control_probe_version"] = CONTROL_PROBE_VERSION
        if "controls" not in row:
            with restored(args.firmware, profile, loaded, directory) as machine:
                row["controls"] = FormRun(machine, work, directory, row, case, budget).focus_scan()
            atomic_json(result_path, row)
        control = file_text_control(row["controls"]) if case in FILE_CASES else None
        if case == "F3":
            control = next((tag for tag in row["controls"] if tag["kind"] == 0x1B), None)
        reuse_saved_trace(directory, row, control)
        if case == "F7":
            recover_saved_local_error(row)
        scan = row.get("focus_scan", {})
        for tag in row["controls"]:
            if (scan.get("deferred_key") or not tag["focus"]
                    or tag["kind"] == 0x23 or "interaction" in tag):
                continue
            with restored(args.firmware, profile, directory / f"focus-{tag['index']}.ppst", directory) as machine:
                session = FormRun(machine, work, directory, row, case, budget)
                if tag["kind"] == 0x1C:
                    with record_native(session, "picker", tag.setdefault("native_trace", {})):
                        tag["interaction"] = session.probe_control(tag)
                else:
                    tag["interaction"] = session.probe_control(tag)
            atomic_json(result_path, row)
        submissions = row.setdefault("submission", {})
        submit = next((tag for tag in row["controls"] if tag["kind"] == 0x23 and tag["focus"]), None)
        if submit is None:
            submissions["default"] = {"status": "SUBMIT NOT OBSERVED"}
        elif not submissions.get("default", {}).get("status"):
            with restored(args.firmware, profile, directory / f"focus-{submit['index']}.ppst", directory) as machine:
                session = FormRun(machine, work, directory, row, case, budget)
                session.capture("before-default-submit")
                session.submit(submit["index"], submissions.setdefault("default", {}))
            atomic_json(result_path, row)
        probes = [("typed", "a")]
        if case in FILE_CASES or case == "F3":
            probes.append(("path", UPLOAD_URL))
        for label, value in probes:
            trace = submissions.setdefault(label, {})
            retry_edit = retry_editor_failure(trace)
            if trace.get("status") and not retry_edit:
                continue
            if not (submit and control and control["focus"]):
                trace["status"] = "SKIPPED"
            else:
                confirmed = directory / f"{label}-confirmed.ppst"
                checksum = trace.get("confirmed_sha256")
                if checksum and digest(confirmed.read_bytes()) != checksum:
                    raise ValueError(f"The {label} submission checkpoint differs from its receipt")
                # Retain the edited value across caps. A restarted submission
                # must collect fresh pairs and request events from that state.
                previous = trace
                trace = {key: previous[key] for key in ("input", "confirmed_sha256")} if checksum else {}
                trace["editor_probe_version"] = EDITOR_PROBE_VERSION
                if retry_edit:
                    trace["prior_editor_attempt"] = previous
                elif "prior_editor_attempt" in previous:
                    trace["prior_editor_attempt"] = previous["prior_editor_attempt"]
                submissions[label] = trace
                path_probe = label == "path"
                if path_probe:
                    trace["path_probe"] = value
                snapshot = confirmed if checksum else directory / f"focus-{control['index']}.ppst"
                print(f"[L3 {case}] {label} submission from {snapshot.name}", flush=True)
                with restored(args.firmware, profile, snapshot, directory) as machine:
                    session = FormRun(machine, work, directory, row, case, budget)
                    recording = (record_native(session, "path", trace.setdefault("native_trace", {}))
                                 if path_probe else nullcontext())
                    with recording:
                        if not checksum:
                            trace["input"] = confirm_typed_value(session, control, value, path_probe=path_probe)
                        if trace["input"]["status"] == "CHANGED" and session.browser_document():
                            if not checksum:
                                save_state(machine, confirmed)
                                trace["confirmed_sha256"] = digest(confirmed.read_bytes())
                                atomic_json(result_path, row)
                            session.submit(submit["index"], trace)
                        else:
                            trace["status"] = "VALUE NOT CONFIRMED"
            atomic_json(result_path, row)
        if submit is None:
            diagnostic = ("The native deferred-key timer held the browser focus queue"
                          if scan.get("deferred_key") else "Submit focus was not observed")
            row.update(status="INCOMPLETE", diagnostic=diagnostic)
        elif any(trace.get("status") in ("NO TRACE", "VALUE NOT CONFIRMED") for trace in submissions.values()):
            row.update(status="INCOMPLETE", diagnostic="A submission or typed value was not observed")
        elif case in FILE_CASES and not any(tag["kind"] == 0x1C and tag.get("interaction", {}).get("key")
                                            for tag in row["controls"]):
            row.update(status="INCOMPLETE", diagnostic="File companion button activation was not observed")
        else:
            row["status"] = "COMPLETE"
    except KeyboardInterrupt:
        row.update(status="PAUSED", diagnostic="Interrupted at the last completed case stage")
        raise
    except BudgetLimit as error:
        row.update(status="CAPPED", diagnostic=str(error))
    except OBSERVED_ERRORS as error:
        row.update(status="STALLED", diagnostic=str(error))
    finally:
        atomic_json(result_path, row)
    return row["status"]


def campaign_output_files(directory, names, *, case=False):
    """Find generated files in one known output directory, without recursing."""
    names = names | {name.removesuffix(".json") + ".next.json" for name in names if name.endswith(".json")}
    for path in sorted(directory.iterdir()):
        name = normcase(path.name)
        # Atomic snapshot and NOR writes can leave a named temp file after a crash.
        base, _, suffix = name.rpartition(".tmp")
        if base and not suffix:
            name = base.rpartition(".")[0]
            if not name.endswith((".ppst", ".nv")):
                continue
        if (name in names or CAPTURE_FILE.fullmatch(name) or NOR_FILE.fullmatch(name)
                or (case and CASE_SNAPSHOT.fullmatch(name))):
            if path.is_symlink() or path.resolve() != path or not path.is_file():
                raise ValueError(f"Expected a regular campaign output file at {path}")
            yield path


def campaign_output_snapshot(directory):
    files = list(campaign_output_files(directory, CAMPAIGN_FILES))
    case_names = {normcase(case) for case in CASES}
    for path in directory.iterdir():
        if normcase(path.name) in case_names:
            if path.is_symlink() or path.resolve() != path or not path.is_dir():
                raise ValueError(f"Expected an ordinary case output directory at {path}")
            names = {"results.json", "legacy-control-results.json", "control-results-v2.json", "native-trace.json"}
            files.extend(campaign_output_files(path, names, case=True))
            for phase in ("picker", "path"):
                trace_output = path / f"native-trace-{phase}"
                if trace_output.exists() or trace_output.is_symlink():
                    if trace_output.is_symlink() or trace_output.resolve() != trace_output or not trace_output.is_dir():
                        raise ValueError(f"Expected an ordinary trace output directory at {trace_output}")
                    files.extend(campaign_output_files(trace_output, set()))
    snapshot = {}
    for path in files:
        info = path.stat(follow_symlinks=False)
        snapshot[path] = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    return snapshot


def confirm_clean_run(directory, count):
    print(f"[L3] Found {count} generated campaign files in {directory}.", flush=True)
    while True:
        try:
            answer = input("Delete these campaign files and restart from the seed? [y/N] ").strip().lower()
        except EOFError:
            return False
        if answer in ("", "n", "no"):
            return False
        if answer in ("y", "yes"):
            return True


def trace_saved_cases(directory, firmware, cases, manifest, seconds):
    """Replay observations from already loaded cases with separate bounded receipts."""
    directory, firmware = directory.resolve(), firmware.resolve()
    image = firmware.read_bytes()
    validate_image(image)
    lock_path = directory / ".campaign-running"
    if lock_path.is_symlink() or lock_path.resolve() != lock_path:
        raise ValueError(f"Expected a local campaign lock file at {lock_path}")
    with campaign_lock(directory):
        campaign_output_snapshot(directory)
        identity = read_object(directory / "plan.json", {}).get("identity", {})
        if (identity.get("firmware_sha256") != digest(image) or identity.get("fixtures_sha256") != manifest):
            raise ValueError("The firmware or fixtures differ from the saved campaign")
        profile, work = l3_profile(directory / "fixtures-ready.json")
        for case in cases:
            target = directory / case
            previous = read_object(target / "results.json", {})
            loaded = target / "loaded.ppst"
            checksum = previous.get("loaded_sha256")
            if previous.get("case") != case or not checksum or not loaded.is_file() or digest(loaded.read_bytes()) != checksum:
                raise ValueError(f"{case} needs a loaded checkpoint that matches its receipt")
            if not stored_fixtures(image, loaded, {"F0.XHTML": manifest["F0.XHTML"]}):
                raise ValueError(f"{case} checkpoint lacks the fixture at {UPLOAD_PATH}")
            result = dict(lineage="L3", case=case, firmware_sha256=identity["firmware_sha256"],
                          loaded_sha256=checksum, path_fixture=dict(uri=UPLOAD_URL, sha256=manifest["F0.XHTML"]),
                          seconds_per_probe=seconds, probes={})
            path = target / "native-trace.json"
            for phase in ("picker", "path"):
                probe_dir = target / f"native-trace-{phase}"
                probe = result["probes"].setdefault(phase, {})
                row = new_row(case)
                try:
                    with restored(firmware, profile, loaded, probe_dir) as machine:
                        session = FormRun(machine, work, probe_dir, row, case, Budget(None, f"{case} {phase}", seconds))
                        initial_focus, tags = session.document_tags()
                        text_control = file_text_control(tags)
                        control = text_control
                        if phase == "picker":
                            control = next((tag for tag in tags if tag["kind"] == 0x1C and text_control
                                            and tag["locator"] == text_control["locator"]), None)
                        elif case == "F3":
                            control = next((tag for tag in tags if tag["kind"] == 0x1B), None)
                        probe["tag"] = control
                        if control is None:
                            probe["status"] = "CONTROL NOT PRESENT"
                            continue
                        with record_native(session, phase, probe.setdefault("native_trace", {})):
                            probe["stage"] = "focus"
                            session.settle_form_focus()
                            editor_is_open = (phase == "path" and initial_focus == control["index"]
                                              and session.view_id() != 1 and session.editor_content() is not None)
                            if not editor_is_open:
                                session.focus_index(control["index"])
                            if phase == "picker":
                                probe["stage"] = "activate button"
                                probe["interaction"] = session.probe_control(control)
                                probe["status"] = ("OBSERVED" if probe["interaction"]["key"]
                                                   else "ACTIVATION NOT OBSERVED")
                            else:
                                probe["stage"] = "enter path"
                                probe["path_probe"] = UPLOAD_URL
                                probe["input"] = confirm_typed_value(session, control, UPLOAD_URL, path_probe=True)
                                submit = next((tag for tag in tags if tag["kind"] == 0x23), None)
                                if probe["input"]["status"] == "CHANGED" and submit:
                                    probe["stage"] = "submit path"
                                    session.submit(submit["index"], probe)
                                else:
                                    probe["status"] = "VALUE OR SUBMIT CONTROL NOT CONFIRMED"
                except OBSERVED_ERRORS as error:
                    probe.update(status="INCOMPLETE", diagnostic=str(error))
                except KeyboardInterrupt:
                    probe["status"] = "PAUSED"
                    raise
                finally:
                    probe.update(contacts=row["contacts"], lcd=row["lcd"], native_opens=row["opens"],
                                 capture_directory=probe_dir.name)
                    atomic_json(path, result)
                print(f"[L3 {case} {phase}] {probe['status']} · {path}", flush=True)
    return 0


def run_campaign(args, cases, manifest, plan):
    args.out, args.checkpoint, args.firmware = (args.out.resolve(), args.checkpoint.resolve(), args.firmware.resolve())
    if args.checkpoint.suffix.lower() != ".ppst":
        raise ValueError("The seed must be a .ppst checkpoint")
    if args.out == args.checkpoint.parent or args.out in args.checkpoint.parents:
        raise ValueError("Use a disposable output directory outside the seed checkpoint tree")
    if args.firmware.is_relative_to(args.out):
        raise ValueError("The firmware image must be outside the disposable output directory")
    firmware_bytes = args.firmware.read_bytes()
    validate_image(firmware_bytes)
    profile_path = args.checkpoint.with_suffix(".json")
    profile, work = l3_profile(profile_path)
    identity = dict(firmware_sha256=digest(firmware_bytes), seed_sha256=digest(args.checkpoint.read_bytes()),
                    seed_profile_sha256=digest(profile_path.read_bytes()), fixtures_sha256=manifest)
    args.out.mkdir(parents=True, exist_ok=True)
    lock_path = args.out / ".campaign-running"
    if lock_path.is_symlink() or lock_path.resolve() != lock_path:
        raise ValueError(f"Expected a local campaign lock file at {lock_path}")
    clean_files = {}
    if not args.resume:
        with campaign_lock(args.out):
            files = campaign_output_snapshot(args.out)
        # Let another invocation resume while this one awaits a human decision.
        try:
            if files and confirm_clean_run(args.out, len(files)):
                clean_files = files
        except KeyboardInterrupt:
            return 130
    with campaign_lock(args.out):
        files = campaign_output_snapshot(args.out)
        if clean_files:
            if files != clean_files:
                raise ValueError("Campaign output changed while awaiting confirmation. Retry to review the current files")
            for path in clean_files:
                path.unlink()
            print("[L3] Cleared previous campaign output. Starting from the seed checkpoint.", flush=True)
        recorded = read_object(args.out / "plan.json", {})
        if recorded and recorded["identity"] != identity:
            raise ValueError("The firmware, seed checkpoint, profile or fixtures differ from the saved campaign")
        atomic_json(args.out / "plan.json", plan | dict(identity=identity, case_order=CASES))
        print(f"[L3] {plan['network']}", flush=True)
        try:
            budget = Budget(args.out / "budget.json", "preparation", PREP_SECONDS)
            try:
                ready = prepare(args, profile, work, firmware_bytes, manifest, budget)
            finally:
                budget.save()
            if ready is None:
                return 2
            if args.prepare_only:
                return 0
            incomplete = False
            for case in cases:
                budget = Budget(args.out / "budget.json", case, CASE_SECONDS, carry_case_time=False)
                result_path = args.out / case / "results.json"
                previous = read_object(result_path, {})
                try:
                    status = run_case(args, profile, work, ready, case, budget)
                finally:
                    budget.save()
                if status in ("CAPPED", "STALLED"):
                    result = read_object(result_path, {})
                    print(f"[L3 {case}] {status} · {result['diagnostic']}", flush=True)
                    if status == "CAPPED" or result != previous:
                        return 2
                else:
                    print(f"[L3 {case}] {status}", flush=True)
                incomplete |= status in ("INCOMPLETE", "STALLED")
            return 2 if incomplete else 0
        except KeyboardInterrupt:
            return 130
        finally:
            write_report(args.out)
