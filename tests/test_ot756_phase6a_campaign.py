"""Phase 6A case ordering, bounded reads, and ledger evidence rules."""

import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def campaign(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from ot756_campaign import receive_campaign
    return receive_campaign


def test_modes_and_optional_case_order(campaign):
    args = SimpleNamespace(mode="quick", durable_cases=("C4b",), include_large=False,
                           include_java=False, control=False)
    cases = campaign.selected_cases(args)
    assert [case.id for case in cases] == ["C2", "C4a", "C4b", "C4c", "C3a", "C3b", "C3c", "C3d", "C5"]
    assert [case.id for case in cases if campaign.mode_for(args, case) == "DURABLE"] == ["C2", "C4b"]
    args.include_large = args.include_java = args.control = True
    cases = campaign.selected_cases(args)
    assert [case.id for case in cases[-3:]] == ["C7", "C6", "C1"]
    assert campaign.mode_for(args, campaign.BY_ID["C7"]) == "DURABLE"
    args.mode = "durable"
    assert all(campaign.mode_for(args, case) == "DURABLE" for case in cases)


@pytest.mark.parametrize("bad_eof", [False, True])
def test_large_readback_chunks_and_checks_eof_before_claiming_a_hash(campaign, bad_eof):
    payload = b"original" * 143
    position = 0
    read_sizes = []
    closed = []

    def checked(label, address, *args, **kwargs):
        nonlocal position
        if address == campaign.OPEN:
            return [b"\x00"]
        if address == campaign.CLOSE:
            closed.append(label)
            return []
        assert address == campaign.READ
        read_sizes.append(args[2])
        if label.endswith("-eof"):
            return [bytes([bad_eof, 0, 0, 0])]
        block = payload[position:position + args[2]]
        position += len(block)
        return [len(block).to_bytes(4, "little"), block]

    reader = SimpleNamespace(scratch=0x1000, lookup=lambda label, path: 0x80000677, checked=checked,
                             state={"active": None})
    if bad_eof:
        with pytest.raises(ValueError, match="bytes or EOF differ"):
            campaign.Receive.read_through_eof(reader, "early", "/UD/HTML/FX.XHTML", payload)
    else:
        assert campaign.Receive.read_through_eof(reader, "early", "/UD/HTML/FX.XHTML", payload) == (
            0x80000677, sha256(payload).hexdigest())
    assert read_sizes == [512, 512, len(payload) - 1024, 1]
    assert closed == ["early-close"]


def test_smoke_ledger_distinguishes_capped_durable_case_from_proof(campaign, tmp_path):
    case = campaign.BY_ID["C2"]
    config = dict(firmware_sha256="fw", checkpoint_sha256="checkpoint", revision="rev", smoke=True,
                  cases={"C2": {"estimate": {"transfer_only": [8891, 10745]}}})
    record = dict(status="SMOKE CAP", requested_proof="DURABLE", blocked_call="end-of-body",
                  total={"nor_operations": 64, "wall_seconds": 6.5}, moments={})
    campaign.ledger(SimpleNamespace(out=tmp_path), config, (case,), {"C2": record})
    lines = (tmp_path / "receive-ledger.md").read_text(encoding="utf-8").splitlines()
    row = next(line for line in lines if line.startswith("| L3 DURABLE C2"))
    assert "| — | — | — / 64 |" in row
    assert row.endswith("| SMOKE CAP |")
    assert len(lines) <= 120


@pytest.mark.parametrize("status, identifier, absent", [
    (0x10003462, 0xFFFFFFFF, True),
    (0x10003465, 0xFFFFFFFF, True),
    (0x10003479, 0xFFFFFFFF, False),
    (0x10003462, 0x80000677, False),
])
def test_lookup_requires_the_absence_status_and_invalid_id(campaign, status, identifier, absent):
    receiver = SimpleNamespace(scratch=0x1000,
                               invoke=lambda *args, **kwargs: (status, [identifier.to_bytes(4, "little")]))
    if absent:
        assert campaign.Receive.lookup(receiver, "absent", "/UD/INBOX/FX.XHTML") is None
    else:
        with pytest.raises(ValueError, match="native lookup"):
            campaign.Receive.lookup(receiver, "absent", "/UD/INBOX/FX.XHTML")


@pytest.mark.parametrize("value", [0, 1])
def test_observer_reads_acceptance_at_the_original_low_stack_return(campaign, value):
    sp = 0x36B10
    reads = []

    def read(address, size):
        reads.append((address, size))
        return bytes([value])

    cpu = SimpleNamespace(reg=lambda number: sp if number == 13 else 0)
    machine = SimpleNamespace(u32=lambda address: 0x1BBC, read=read, cpu=cpu)
    receiver = SimpleNamespace(m=machine, state={"owner": 0x1BBC, "active": "end-of-body"}, details={})
    campaign.Receive.observe_case(receiver, None, campaign.VALIDATION_RETURN, 2, None)
    assert reads == [(0x36B6C, 1)]
    assert receiver.details["acceptance_byte"] == value


@pytest.mark.parametrize("return_value", [0, 1])
def test_negative_close_requires_one_and_rejected_paths_to_be_clear(campaign, return_value):
    payload = b"archive"
    case = campaign.BY_ID["C4a"]
    details = dict(checks=["0x03B4DA72"], cleanup_file_ids=[0x80000677], acceptance_byte=0,
                   contended=[], fallback=None)
    receiver = SimpleNamespace(
        case=case, mode="CACHED", smoke=False, duplicate=None, details=details,
        args=SimpleNamespace(recovery=None), source_payload=lambda: payload,
        send=lambda data: dict(open_status=0x20, completion_status=0x4F, completion_return=return_value),
        lookup=lambda label, path: None, mark=lambda label: None,
        state={"native_events": [dict(event="close_validator", operand=5, file_id=0x80000677)]},
        visits={"java_archive": 0, "java_notification": 0},
    )
    errors = campaign.Receive.run_case(receiver)
    assert errors == ([] if return_value == 1 else ["End-of-Body return differs from the predicted native result"])
    assert details["absent_lookups"] == {"/UD/INBOX/FX.MID": None, case.destination: None}


def test_recovered_c2_copies_matching_journal_without_changing_old_artifacts(campaign, tmp_path):
    old = tmp_path / "old"
    old_c2 = old / "C2"
    old_c2.mkdir(parents=True)
    new = tmp_path / "new"
    new.mkdir()
    args = SimpleNamespace(c2_c5=True, mode="quick", durable_cases=())
    cases = campaign.selected_cases(args)
    assert [case.id for case in cases] == ["C2", "C5"]
    assert all(campaign.mode_for(args, case) == "DURABLE" for case in cases)
    config = dict(firmware_sha256="fw", checkpoint_sha256="input", profile_sha256="profile",
                  epoch_policy="runtime-default", smoke=False)
    manifest = dict(config, revision="old-revision", code_sha256="old-code",
                    cases={"C2": {"spec": campaign.asdict(cases[0]), "mode": "DURABLE"}})
    (old / "campaign.json").write_text(json.dumps(manifest), encoding="utf-8")
    (old / "receive-ledger.md").write_text("completed", encoding="utf-8")
    snapshot = b"saved checkpoint"
    (old_c2 / "checkpoint.ppst").write_bytes(snapshot)
    events = [dict(event="close_validator", operand=43, file_id=1), dict(event="move", operand=30, file_id=1)]
    (old_c2 / "results.json").write_text(json.dumps(dict(
        status="MISMATCH", native_events=events,
        errors=["idle-reader-absent-0: native lookup 0x10003462 ID 0xffffffff at /UD/INBOX/FX.XHTML"],
    )), encoding="utf-8")
    journal = dict(checkpoint_sha=sha256(snapshot).hexdigest(), active="post-provider-drain-sleep-0",
                   inputs=dict(snapshot="input", phase_6a=dict(case="C2", mode="DURABLE", smoke=False,
                                                               revision="old-revision", duplicate_id=None)),
                   calls=[dict(name="end-of-body", address="02EF5528", **{"return": 0}, read=["20"])],
                   native_events=events, receive={"checks": ["0x03C3681C"]})
    (old_c2 / "checkpoint.json").write_text(json.dumps(journal), encoding="utf-8")
    recovery = campaign.retained_c2(old, config)
    originals = {path.name: path.read_bytes() for path in old_c2.iterdir()}
    campaign.stage_retained_c2(new / "C2", recovery)
    assert {path.name: path.read_bytes() for path in old_c2.iterdir()} == originals
    assert {path.name: path.read_bytes() for path in (new / "C2").iterdir()} == {
        "checkpoint.json": originals["checkpoint.json"], "checkpoint.ppst": snapshot,
    }
    (new / "C2" / "checkpoint.ppst").write_bytes(b"new progress")
    campaign.stage_retained_c2(new / "C2", recovery)
    assert (new / "C2" / "checkpoint.ppst").read_bytes() == b"new progress"


@pytest.mark.parametrize("case_id, changed_record", [("C2", False), ("C5", False), ("C5", True)])
def test_handoff_publishes_only_a_passing_durable_case(campaign, tmp_path, monkeypatch, case_id, changed_record):
    payload = b"archive"
    case = campaign.BY_ID[case_id]
    file_id = 0x80000677
    record = (bytes(8) + file_id.to_bytes(4, "little") + bytes(64)).hex()
    upstream = record[:-2] + "01" if changed_record else record
    backing = tmp_path / "scratch.nv"
    backing.touch()
    copied = []

    def save(machine, path):
        copied.append(path)
        path.write_bytes(b"finished")

    duplicate_payload = b"different archive"
    monkeypatch.setattr(campaign, "case_payload", lambda *args, duplicate: duplicate_payload)
    monkeypatch.setattr(campaign, "committed_files", lambda *args, **kwargs: ("nor", {case.destination: {"file": record}}))
    monkeypatch.setattr(campaign, "NorFlash", lambda data, path, read_only: SimpleNamespace(path=path))
    monkeypatch.setattr(campaign, "save_state", save)
    monkeypatch.setattr(campaign, "import_context", lambda cpu, context: context)
    machine = SimpleNamespace(firmware=SimpleNamespace(data=b""), flash=SimpleNamespace(path=backing),
                              write=lambda *args: None, cpu=SimpleNamespace(restore=lambda context: None),
                              profile=SimpleNamespace(snapshot=lambda: {}))
    duplicate = case_id == "C5"
    details = dict(checks=["0x03C3681C"], cleanup_file_ids=[], fallback=None)
    events = [] if duplicate else [
        dict(event="close_validator", operand=43, file_id=file_id),
        dict(event="move", operand=30, file_id=file_id),
    ]
    result = dict(open_status=0x43, open_handle=0, body=[], completion_status=None) if duplicate else dict(
        open_status=0x20, completion_status=0x20, completion_return=0)
    receiver = SimpleNamespace(
        case=case, mode="DURABLE", smoke=False, duplicate=file_id if duplicate else None,
        details=details, args=SimpleNamespace(recovery=None if duplicate else {"revision": "old"},
                                              out=tmp_path, duplicate_record=upstream),
        m=machine, source_payload=lambda: payload, send=lambda data: result,
        read_through_eof=lambda *args: (file_id, sha256(payload).hexdigest()),
        lookup=lambda label, path: None, drain_and_mark=lambda: None, drain=lambda label: None,
        state=dict(native_events=events, original_directory=0, original={}),
        visits={"java_archive": 0, "java_notification": 0},
    )
    errors = campaign.Receive.run_case(receiver)
    assert errors == (["Occupied-name rejection changed the committed file record"] if changed_record else [])
    assert (tmp_path / "finished.ppst").is_file() == (not changed_record)
    assert bool(copied) == (not changed_record)
    assert details["cold_reload_equal"] is True
    assert details["wire_sha256"] == sha256(duplicate_payload if duplicate else payload).hexdigest()
    if not duplicate:
        assert details["inferred_acceptance_byte"] == 1 and "acceptance_byte" not in details



def test_durable_backing_is_seeded_with_restored_sectors_without_guest_writes(campaign, tmp_path, monkeypatch):
    from ot756 import flash

    # Use the real NOR delta serializer with a synthetic image. No guest is constructed.
    monkeypatch.setattr(flash, "validate_image", lambda data: None)
    image = bytes(flash.BANK_SIZE)
    path = tmp_path / "scratch.nv"
    live = flash.NorFlash(image, path, fresh=True)
    live.sectors[0] = b"X" + bytes(flash.SECTOR_SIZE - 1)
    assert not path.exists()
    assert not flash.NorFlash(image, path, read_only=True).sectors
    campaign.seed_durable_backing(live)
    cold = flash.NorFlash(image, path, read_only=True)
    assert cold.sectors == live.sectors
    assert live.completed_operations == 0
    with pytest.raises(ValueError, match="fresh disposable"):
        campaign.seed_durable_backing(live)


def test_native_open_trace_bounds_path_reads_to_declared_memory():
    from ot756.file_transfer import describe_native_open
    from phoneemu.memory import AddressSpace, MemoryRegion

    reads = []
    storage = b"xx/A\0no"
    region = MemoryRegion(0x1000, len(storage), "path fixture", "r")

    def read(address, size):
        reads.append((address, size))
        assert region.base <= address < address + size <= region.base + region.size
        return storage[address - region.base:address - region.base + size]

    memory = SimpleNamespace(descriptors=[region], read=read)
    memory.peek_c_string = lambda address, limit: AddressSpace.peek_c_string(memory, address, limit)
    assert describe_native_open(memory, 0x80000677) == {"file_id": "0x80000677"}
    assert describe_native_open(memory, 0x90000012) == {"file_id": "0x90000012"}
    assert describe_native_open(memory, 0x06000000) == {"path_pointer": "0x06000000"}
    assert reads == []
    assert describe_native_open(memory, 0x1002) == {"path": "/A"}
    assert describe_native_open(memory, 0x1005) == {"path_pointer": "0x00001005"}
    assert reads == [(0x1002, 5), (0x1005, 2)]


def test_navigation_records_open_file_id_without_touching_memory(campaign):
    from audit_ot756_openwave_render import Navigation

    def unexpected_read(*args):
        pytest.fail("The native file ID should never be dereferenced by the trace")

    cpu = SimpleNamespace(reg={0: 0x80000677, 1: 0, 13: 0x0315BED4, 14: 0x03C4397B}.__getitem__)
    machine = SimpleNamespace(cpu=cpu, u32=lambda address: 0x1CBC,
                              memory=SimpleNamespace(peek_c_string=unexpected_read), pending=None)
    observer = SimpleNamespace(m=machine, row={"opens": []})
    Navigation.observe_navigation(observer, None, campaign.OPEN, 2, None)
    assert machine.pending is None and observer.row["opens"] == []
    assert observer.row["other_opens"] == [{"file_id": "0x80000677", "lr": "0x03C4397B", "task": "0x1CBC"}]


def test_wap_needs_a_matched_browser_paint_to_claim_rendering(campaign):
    from audit_ot756_openwave_wap import TARGET, outcome

    before = dict(available=True, sha256="tools", pixel_writes=20)
    after = dict(available=True, sha256="alert", pixel_writes=40)
    row = dict(url="file:" + TARGET, submitted=True, opens=[TARGET], parser={"return": 16},
               dispatch=[dict(request=1, status=200, matched_document=True, matched_input=False)],
               dispatch_rejections=[], local_errors=[], presentation=[dict(before=before, after=after)],
               after=after)
    assert outcome(row, TARGET) == "compiled-display-unverified"
    row["browser_paint_candidate"] = {"after": after}
    assert outcome(row, TARGET) == "compiled-display-unverified"
    row["matched_browser_paint"] = {"after": after}
    assert outcome(row, TARGET) == "rendered"
    row["diagnostic"] = "CPU stopped"
    assert outcome(row, TARGET) == "inconclusive"
    row["java_boundary"] = {"routine": "java-archive"}
    assert outcome(row, TARGET) == "java-path-reached"


def test_wap_editor_wait_uses_epochs_unless_wall_limit_is_set(campaign, monkeypatch):
    import audit_ot756_openwave_wap as wap

    probe = wap.WapNavigation.__new__(wap.WapNavigation)
    probe.started = 0
    probe.last_progress = 3601
    probe.view_id = lambda: 1
    probe.state = {"quanta": 0}
    probe.args = SimpleNamespace(seconds=None)
    monkeypatch.setattr(wap, "perf_counter", lambda: 3601)

    def run_quantum():
        probe.state["quanta"] += 1
        return "budget_exhausted"

    probe.run_quantum = run_quantum
    assert probe.wait("edit ready", lambda: probe.state["quanta"] == 200, epochs=300)
    with pytest.raises(wap.TimeLimit, match="edit stalled, last bound view 1"):
        probe.wait("edit stalled", lambda: False, epochs=10)
    assert probe.state["quanta"] == 210

    probe.args.seconds = 3600
    with pytest.raises(wap.TimeLimit, match="edit ready: 3600 s wall limit"):
        probe.wait("edit ready", lambda: False, epochs=300)
    assert probe.state["quanta"] == 210


def test_wap_numbers_lcd_and_paint_screenshots_in_capture_order(campaign):
    from audit_ot756_openwave_wap import MAX_SCREENSHOT_STEPS, WapNavigation

    probe = WapNavigation.__new__(WapNavigation)
    probe.row = {"lcd": {}, "case": "c2"}
    probe.state = {"quanta": 0}
    probe.screenshot_step = 0
    probe.view_id = lambda: 1
    probe.frame = lambda filename: {"png": filename} if "unavailable" not in filename else {"available": False}

    probe.capture("restored")
    probe.capture("unavailable")
    paint = probe.saved_frame("browser-paint")
    probe.capture("after")

    limit = f"{MAX_SCREENSHOT_STEPS:02d}"
    assert probe.row["lcd"]["restored"]["png"] == f"01-of-{limit}-restored.png"
    assert "png" not in probe.row["lcd"]["unavailable"]
    assert paint == {"png": f"02-of-{limit}-browser-paint.png", "step": 2, "max_steps": MAX_SCREENSHOT_STEPS}
    assert probe.row["lcd"]["after"]["png"] == f"03-of-{limit}-after.png"


def test_wap_keeps_partial_case_receipt_on_interrupt(campaign, monkeypatch, tmp_path):
    import audit_ot756_openwave_wap as wap

    class InterruptedNavigation:
        def __init__(self, options, row, expected):
            self.m = object()
            row["lcd"]["after"] = {"epoch": 5}

        def navigate(self, settle):
            raise KeyboardInterrupt

    firmware = tmp_path / "firmware.bin"
    firmware.write_bytes(b"")
    monkeypatch.setenv("OT756_FIRMWARE", str(firmware))
    out = tmp_path / "run"
    monkeypatch.setattr(wap, "validate_image", lambda image: None)
    monkeypatch.setattr(wap, "validate_handoff", lambda snapshot, image: ({"finished_snapshot_sha256": "test"}, b""))
    monkeypatch.setattr(wap, "saved_browser_lifecycle", lambda snapshot: {})
    monkeypatch.setattr(wap, "WapNavigation", InterruptedNavigation)
    monkeypatch.setattr(wap, "dispose", lambda machine: None)

    assert wap.main([str(tmp_path / "finished.ppst"), str(out), "--firmware", str(firmware)]) == 130
    result, = json.loads((out / "navigation-results.json").read_text())["results"]
    assert result["diagnostic"] == "Interrupted by Ctrl+C"
    assert result["result"] == "inconclusive"
    assert result["lcd"]["after"] == {"epoch": 5}


@pytest.mark.parametrize("explicit_resume", [False, True])
def test_wap_reuses_the_verified_editor_checkpoint(campaign, monkeypatch, tmp_path, explicit_resume):
    import audit_ot756_openwave_wap as wap

    source = tmp_path / "editor"
    source.mkdir()
    snapshot = b"editor-archive"
    archive = b"c2"
    identity = wap.digest(snapshot)
    (source / "checkpoint.ppst").write_bytes(snapshot)
    handoff = {"finished_snapshot_sha256": "c2-snapshot", "file_id": "0x80000678"}
    editor = dict(address_editor_kind="native_editor", address_editor_view=481,
                  selected_browser_option=wap.GO_TO_URL, address_form_seen=True,
                  go_to_url_handler_reached=True, browser_edit_events=[{"active": True}])
    state = dict(inputs={"snapshot": "c2-snapshot"}, checkpoint_sha=identity, openwave_editor=editor)
    (source / "checkpoint.json").write_text(json.dumps(state), encoding="utf-8")
    files = {wap.TARGET: dict(id=handoff["file_id"], size=len(archive), sha256=wap.digest(archive))}
    monkeypatch.setattr(wap, "snapshot_bank", lambda _firmware, _saved: b"bank")
    monkeypatch.setattr(wap, "volume_inventory", lambda _bank: (None, {"files": files}))
    assert wap.validate_editor_checkpoint(source, b"", handoff, archive) == identity

    calls = []

    class ResumedNavigation:
        def __init__(self, options, row, _expected):
            self.m = object()
            self.row = row
            calls.append((row["case"], options.resume))
            if options.resume:
                assert (options.out / "checkpoint.ppst").read_bytes() == snapshot
                assert json.loads((options.out / "checkpoint.json").read_text()) == state
            else:
                options.out.mkdir()
                (options.out / "checkpoint.ppst").write_bytes(snapshot)
                (options.out / "checkpoint.json").write_text(json.dumps(state), encoding="utf-8")

        def navigate(self, _settle):
            if explicit_resume:
                self.row["address_scheme_rejection"] = {"url": self.row["url"]}

    firmware = tmp_path / "firmware.bin"
    firmware.write_bytes(b"")
    monkeypatch.setenv("OT756_FIRMWARE", str(firmware))
    monkeypatch.setattr(wap, "validate_image", lambda _image: None)
    monkeypatch.setattr(wap, "validate_handoff", lambda _snapshot, _image: (handoff, archive))
    monkeypatch.setattr(wap, "saved_browser_lifecycle", lambda _snapshot: {})
    monkeypatch.setattr(wap, "WapNavigation", ResumedNavigation)
    monkeypatch.setattr(wap, "dispose", lambda _machine: None)
    monkeypatch.setattr(wap, "outcome", lambda row, _path: "rejected" if row.get("address_scheme_rejection")
                        else "rendered")

    out = tmp_path / "run"
    args = [str(tmp_path / "finished.ppst"), str(out), "--firmware", str(firmware)]
    if explicit_resume:
        args.extend(["--resume-editor", str(source)])
    assert wap.main(args) == 0
    assert calls == [("rom-control", explicit_resume), ("c2", True)]
    ledger = json.loads((out / "navigation-results.json").read_text())
    receipt = ledger if explicit_resume else ledger["results"][0]
    assert receipt["editor_checkpoint_sha256"] == identity

    files.clear()
    with pytest.raises(ValueError, match="does not contain the exact durable C2 archive"):
        wap.validate_editor_checkpoint(source, b"", handoff, archive)


def test_wap_waits_for_native_init_reply_before_opening_wap(campaign):
    from audit_ot756_openwave_wap import WapNavigation

    route = [
        (556, "back", 266),
        (266, "back", 264),
        (264, "left", 264),
        (264, "down", 264),
        (264, "select", 331),
    ]
    probe = WapNavigation.__new__(WapNavigation)
    probe.view_id = lambda: state
    captures = []
    probe.capture = captures.append
    probe.row = {}
    state, selected = 556, 8
    metadata = {
        0x032E63BC: bytes((6, 2)),
        0x032D2D40: bytes((0,)),
        0x032FC0FA: bytes((2,)),
        0x03398878: (1).to_bytes(4, "little"),
    }
    probe.m = SimpleNamespace(read=lambda address, _: metadata[address])

    def wait(stage, ready, **_):
        if stage == "native Openwave initialization before WAP":
            assert state == 266 and len(route) == 4
            assert ready() is None  # The toolkit has finished, but EA is pending.
            metadata[0x032E63BC] = bytes((3, 6))
            assert ready() is None  # The app transition can precede the GUI signal.
            metadata[0x032D2D40] = bytes((1,))
        return ready()

    probe.wait = wait

    def press(key):
        nonlocal state, selected
        before, expected, after = route.pop(0)
        assert (state, key) == (before, expected)
        if state == 264 and key == "select":
            assert probe.row["browser_ready_before_wap"]["gui_ready"] == 1
        state = after
        selected += {"left": -1, "down": 3}.get(key, 0)

    probe.press = press
    probe.icon_selection = lambda: (selected, 10)
    probe.wap_selection = lambda: (0, 4) if state == 331 else None
    probe.open_wap()
    assert not route
    assert captures == ["restored", "infrared-notice-556", "after-infrared", "browser-ready", "wap-menu"]
    assert probe.row["view_after_dismissal"] == 266
    assert probe.row["browser_at_restore"]["app_state"] == 6
    assert probe.row["browser_ready_before_wap"]["app_state"] == 3


def test_wap_address_entry_opens_homepage_and_uses_browser_options(campaign):
    from audit_ot756_openwave_wap import GO_TO_URL, WapNavigation

    probe = WapNavigation.__new__(WapNavigation)
    events = []
    route = iter([(2, 4), (1, 4), (0, 4)])
    positions = iter([(0, 2, False), (2, 2, False)])
    probe.wap_selection = lambda: next(route)
    probe.go_to_url_position = lambda: next(positions)
    probe.gprs_menu_selection = lambda: None
    probe.browser_document = lambda: {"index": 1}
    probe.editor = lambda: ("", 0, 0)
    def press(key):
        if key == "select" and events[-1] == "go-to-url-selected":
            probe.row["go_to_url_handler_reached"] = True
        events.append(key)

    probe.press = press
    probe.capture = events.append
    probe.wait = lambda _stage, ready, **_: ready()
    probe.row = {}

    probe.open_homepage()
    probe.open_browser_editor()

    assert events == ["up", "up", "select", "homepage", "right_soft", "browser-options",
                      "down", "go-to-url-selected", "select", "address-editor"]
    assert probe.row["selected_browser_option"] == GO_TO_URL


@pytest.mark.parametrize("initial", [None, "exit", "browser-menu"])
def test_wap_selects_gprs_browser_menu_before_go_to_url(campaign, initial):
    from audit_ot756_openwave_wap import BROWSER_MENU_BADGES, GO_TO_URL, WapNavigation

    probe = WapNavigation.__new__(WapNavigation)
    probe.row = {}
    probe.state = {"quanta": 0}
    events = []
    selection = initial
    menu_row = -1
    menu_due = None
    form_shown = False
    editing = False
    probe.gprs_menu_selection = lambda: selection
    probe.go_to_url_position = lambda: None  # Reproduce the v3 resolver miss.
    probe.editor = lambda: ("http://", 7, 7) if editing else None
    probe.address_form = lambda: "edit" if form_shown else None
    probe.capture = events.append

    def badge(*, at_start=False):
        if menu_due is None or probe.state["quanta"] < menu_due or (at_start and menu_row != 0):
            return None
        return BROWSER_MENU_BADGES[menu_row]

    def press(key):
        nonlocal selection, menu_due, menu_row, form_shown, editing
        events.append(key)
        if key == "right_soft":
            selection = "exit"
        elif key == "down":
            if selection == "exit":
                selection = "browser-menu"
            else:
                assert selection is None
                menu_row += 1
        elif key == "left_soft" and selection == "browser-menu":
            selection = None
            menu_row = 0
            # v4 stopped after 8,192 epochs. v3 demonstrated the transition
            # within 40,000. Simulate a late menu to catch the shorter cap.
            menu_due = probe.state["quanta"] + 39_000
        elif key == "left_soft":
            assert menu_row == 6
            if form_shown:
                editing = True
            else:
                probe.row["go_to_url_handler_reached"] = True
                form_shown = True

    def step(_stage, _typing):
        probe.state["quanta"] += 1

    probe.press = press
    probe.step = step
    probe.view_id = lambda: 1
    probe.numbered_menu_badge = badge
    probe.open_browser_editor()

    expected = ["right_soft"] if initial is None else []
    expected.append("gprs-unavailable")
    if initial != "browser-menu":
        expected.append("down")
    assert events == (expected + ["gprs-browser-menu-selected", "left_soft", "browser-options"]
                      + ["down"] * 6 + ["go-to-url-selected", "left_soft", "address-form",
                                        "left_soft", "address-editor"])
    assert probe.row["selected_gprs_menu_option"] == "browser-menu"
    assert probe.row["browser_menu_verified_rows"] == [1, 2, 3, 4, 5, 6, 7]
    assert probe.row["selected_browser_option"] == GO_TO_URL
    assert probe.row["address_form_seen"]


@pytest.mark.parametrize("form_seen, active", [(False, True), (True, False), (True, True)])
def test_wap_recognizes_native_go_to_url_field_after_browser_edit(campaign, monkeypatch, form_seen, active):
    import audit_ot756_openwave_wap as wap

    probe = wap.WapNavigation.__new__(wap.WapNavigation)
    probe.row = {"address_form_seen": form_seen, "browser_edit_events": [{"active": active}]}
    data = b"\x80" + "http://".encode("utf-16-be")
    probe.m = SimpleNamespace(read=lambda address, size: data[:size])
    target = dict(kind="native_editor", view=481, id=109, cursor=7, count=len(data), buffer=0x03005000)
    monkeypatch.setattr(wap, "focused_text_target", lambda machine: target)

    if form_seen and active:
        assert probe.editor() == ("http://", 7, 7)
        assert probe.row["address_editor_kind"] == "native_editor"
        assert probe.row["address_editor_view"] == 481
        target["id"] = 110
    assert probe.editor() is None


def test_wap_selects_lowercase_through_the_original_editor_contact(campaign, monkeypatch):
    import audit_ot756_openwave_wap as wap

    probe = wap.WapNavigation.__new__(wap.WapNavigation)
    probe.row = {}
    mode = 1
    contacts = []

    def read(address, size):
        assert (address, size) == (0x03005011, 1)
        return bytes((mode,))

    def press(key):
        nonlocal mode
        contacts.append(key)
        mode += 1

    probe.m = SimpleNamespace(read=read)
    probe.press = press
    probe.wait = lambda stage, ready, **options: ready()
    target = dict(kind="native_editor", view=481, id=109, view_state=0x03005000)
    monkeypatch.setattr(wap, "focused_text_target", lambda _machine: target)
    probe.select_literal_case()
    assert contacts == ["#", "#"]
    assert probe.row["address_case_mode"] == 3


def test_wap_waits_for_the_last_native_character_and_reports_a_changed_url(campaign, monkeypatch):
    import audit_ot756_openwave_wap as wap

    probe = wap.WapNavigation.__new__(wap.WapNavigation)
    url = "file:" + wap.TARGET
    probe.row = {"url": url}
    probe.m = object()
    probe.editor = lambda: ("", 0, 0)
    redraw = iter([None, url[:-1]])
    probe.editor_text = lambda: next(redraw)
    typing = SimpleNamespace(pending=[], busy=False, browser_outstanding=True, counts={"native_rejected": 1})
    typing.set_enabled = lambda enabled: None
    typing.close = lambda disposing: None

    def queue_text(text):
        assert text == url
        return {"rejected": []}

    def wait(_stage, ready, **_):
        assert not ready()
        typing.browser_outstanding = None
        assert not ready()
        return ready()

    typing.queue_text = queue_text
    probe.wait = wait
    monkeypatch.setattr(wap, "NativeTextInput", lambda machine: typing)
    with pytest.raises(RuntimeError, match="did not retain the exact typed URL"):
        probe.enter_address()
    assert probe.row["address_text_after_typing"] == url[:-1]
    assert probe.row["typing"] == {"native_rejected": 1}


@pytest.mark.parametrize("after_edit", ["edit", "confirm", "submitted"])
@pytest.mark.parametrize("editor_kind, editor_view", [("native_browser", 1), ("native_editor", 481)])
def test_wap_accepts_exact_submission_and_confirms_form_if_needed(campaign, after_edit, editor_kind, editor_view):
    from audit_ot756_openwave_wap import TARGET, WapNavigation

    probe = WapNavigation.__new__(WapNavigation)
    url = "file:" + TARGET
    probe.row = dict(url=url, address_form_seen=True, address_editor_kind=editor_kind, address_editor_view=editor_view)
    events = []
    form = None
    editing = True
    probe.capture = events.append
    probe.address_form = lambda: form
    probe.editor = lambda: (url, len(url), len(url)) if editing else None

    def press(key):
        nonlocal form, editing
        events.append(key)
        if editing:
            assert key == "left_soft"
            editing = False
            if after_edit == "submitted":
                probe.row["go_to_url_query"] = url
            else:
                form = after_edit
                probe.row["native_address_commit"] = url  # Text saved into form only.
        elif key == "down" and form == "edit":
            form = "confirm"
        elif key == "left_soft" and form == "confirm":
            probe.row["go_to_url_query"] = url

    def wait(_stage, ready, **_):
        value = ready()
        assert value
        return value

    probe.press = press
    probe.wait = wait
    probe.submit_address()

    expected = ["left_soft"]
    if after_edit != "submitted":
        expected.append("address-form-after-edit")
        if after_edit == "edit":
            expected.append("down")
        expected += ["address-confirm-selected", "left_soft"]
    assert events == expected
    assert probe.row["submitted"]


def test_wap_ends_inline_edit_after_the_native_modal_copies_the_url(campaign, monkeypatch):
    import audit_ot756_openwave_wap as wap

    probe = wap.WapNavigation.__new__(wap.WapNavigation)
    url = "file:" + wap.TARGET
    probe.row = dict(url=url, address_editor_kind="native_editor", address_editor_view=481,
                     address_form_seen=True)
    probe.m = object()
    actions = []

    def press(key):
        actions.append(key)
        if len(actions) == 3:
            probe.row["go_to_url_query"] = url

    probe.press = press
    probe.capture = lambda _stage: None
    probe.address_form = lambda: {1: "inline-edit", 2: "confirm"}.get(len(actions))
    probe.wait = lambda stage, ready, **options: ready()
    target = dict(kind="native_browser", insert_mode=True, content=url.encode("ascii"))
    monkeypatch.setattr(wap, "focused_text_target", lambda _machine: target)

    probe.submit_address()

    assert actions == ["left_soft", "left_soft", "left_soft"]
    assert probe.row["address_inline_edit_seen"]
    assert probe.row["submitted"]


def test_wap_records_go_to_url_scheme_rejection_without_file_open(campaign):
    from audit_ot756_openwave_wap import BROWSER_ADDRESS_REJECT, BROWSER_GO_TO_URL, TARGET, WapNavigation, outcome

    probe = WapNavigation.__new__(WapNavigation)
    url = "file:" + TARGET
    probe.row = dict(url=url, opens=[], dispatch=[], dispatch_rejections=[], local_errors=[], presentation=[])
    probe.state = {"quanta": 17}
    probe.m = SimpleNamespace(cpu=SimpleNamespace(reg=lambda register: register))
    probe.submitting = True
    probe.read_string = {2: "?ok?" + url, 4: url}.get
    probe.observe_ui(None, BROWSER_ADDRESS_REJECT, 2, None)
    assert outcome(probe.row, TARGET) == "inconclusive"
    probe.observe_ui(None, BROWSER_GO_TO_URL, 2, None)
    probe.observe_ui(None, BROWSER_ADDRESS_REJECT, 2, None)
    assert probe.row["address_scheme_rejection"] == dict(url=url, epoch=17)
    assert outcome(probe.row, TARGET) == "rejected"


def test_wap_does_not_activate_gprs_exit_if_highlight_stays_put(campaign):
    from audit_ot756_openwave_wap import TimeLimit, WapNavigation

    probe = WapNavigation.__new__(WapNavigation)
    probe.row = {}
    events = []
    probe.capture = events.append
    probe.press = events.append
    probe.gprs_menu_selection = lambda: "exit"

    def wait(stage, ready, **_):
        if value := ready():
            return value
        raise TimeLimit(stage)

    probe.wait = wait
    with pytest.raises(TimeLimit, match="GPRS Browser menu highlight"):
        probe.open_browser_editor()

    assert events == ["gprs-unavailable", "down"]
    assert probe.row == {}


def test_wap_stops_if_numbered_menu_skips_the_expected_row(campaign):
    from audit_ot756_openwave_wap import BROWSER_MENU_BADGES, TimeLimit, WapNavigation

    probe = WapNavigation.__new__(WapNavigation)
    probe.row = {}
    events = []
    probe.press = events.append
    probe.numbered_menu_badge = lambda: BROWSER_MENU_BADGES[2]

    def wait(stage, ready, **_):
        if value := ready():
            return value
        raise TimeLimit(stage)

    probe.wait = wait
    with pytest.raises(TimeLimit, match="Browser menu row 2"):
        probe.select_numbered_address_row()

    assert events == ["down"]
    assert probe.row["browser_menu_verified_rows"] == [1]


def test_browser_options_match_action_and_use_nested_selection(campaign):
    from struct import pack
    from audit_ot756_openwave_wap import GO_TO_URL, WapNavigation

    probe = WapNavigation.__new__(WapNavigation)
    memory = {
        (100, 8): pack("<Ihh", 1, 1, 0),
        (200, 4): pack("<I", 2),
        (300, 1): b"\x45",
        (400, 8): pack("<Ihh", 4, 2, 0),
        (400 + 0x1D1, 1): b"\x0b",
        (400 + 0x1D0, 1): b"\0",
        (500, 8): pack("<2I", 5, 6),
        (600, 1): b"\x0a",
        (700, 1): b"\x0a",
        (612, 1): b"\x01",
        (712, 1): b"\x01",
    }
    words = {324: 3, 624: 7, 724: 8, 800: 9, 900: 10}
    allocations = {i: (100 * (i + 1), 512) for i in range(1, 11)}
    urls = {1000: "device:home", 1100: GO_TO_URL}
    probe.ram = lambda address, size: memory.get((address, size), b"")
    probe.word = words.get
    probe.browser_allocation = lambda handle, _: allocations.get(handle)
    probe.read_string = urls.get

    assert probe.option_position(100) == (0, 0, True)
    memory[400 + 0x1D0, 1] = b"\x01"
    assert probe.option_position(100) == (0, 1, False)
    urls[1100] = "internal:show-url"
    assert probe.option_position(100) is None


@pytest.mark.parametrize(("site", "register"), [(0x03EB9490, 5), (0x03EC1778, 0), (0x03EB772A, 0)])
def test_local_link_action_lookup_is_not_target_submission(campaign, site, register):
    from audit_ot756_openwave_link import LOCAL_ENQUEUE, LinkNavigation

    probe = LinkNavigation.__new__(LinkNavigation)
    address, tag = 0x03008000, 0x03004000
    probe.row = {"url": "file:/UD/HTML/FX.XHTML"}
    probe.state = {"quanta": 24}
    probe.link_tag = tag
    probe.link_view = 0x03392D10
    probe.submitting = False
    registers = {}
    probe.m = SimpleNamespace(cpu=SimpleNamespace(reg=registers.get))
    probe.browser_allocation = lambda handle, _: (address, 28) if handle == tag else None

    registers[5 if register == 0 else 0] = address
    probe.observe_link(None, site, 2, None)
    assert "observed_anchor_sites" not in probe.row

    registers.clear()
    registers[register] = address
    probe.observe_link(None, site, 2, None)
    assert probe.row["observed_anchor_sites"] == {f"0x{site:08X}": 24}
    assert not probe.submitting

    probe.request_url = lambda _: "file://a_wap.xhtml/"
    probe.observe_target_request(LOCAL_ENQUEUE, 12)
    assert not probe.submitting
    probe.request_url = lambda _: probe.row["url"]
    probe.observe_target_request(LOCAL_ENQUEUE, 13)
    assert probe.submitting and probe.row["submitted"]
    assert probe.row["anchor_request"] == {"url": probe.row["url"], "handle": 13}
    assert probe.row["anchor_activation_site"] == f"0x{LOCAL_ENQUEUE:08X}"


@pytest.mark.parametrize("url", ["file://a_default.XHTML", "file:/UD/HTML/FX.XHTML"])
def test_local_link_resolves_compact_anchor_from_wbxml(campaign, url):
    from audit_ot756_openwave_link import compact_xhtml_href

    # The compiler's known string-table layout with each case's exact URL.
    prefix = b"xmlns\0http://www.w3.org/1999/xhtml\0title\0Local link check\0"
    href = url.encode("ascii")
    table = prefix + href + b"\0Open target\0"
    header = bytes((3, 1, 0, len(table)))
    preceding_nodes = bytes.fromhex("ff 04 00 83 06 01 6c 44 23 83 29 01 01 5b 60")
    anchor = bytes((0xDC, 0x4A, 0x83, len(prefix), 1))
    compiled = header + table + preceding_nodes + anchor
    body = len(header) + len(table)
    locator = 0xDC0000 | len(preceding_nodes)
    assert compact_xhtml_href(compiled, body, locator) == url
    assert compact_xhtml_href(compiled, body, locator + 1) is None
    assert compact_xhtml_href(compiled, body + 1, locator) is None
    assert compact_xhtml_href(compiled[:-2], body, locator) is None
    assert compact_xhtml_href(compiled[:-2] + b"\x7f\x01", body, locator) is None
    assert compact_xhtml_href(compiled, body, 0xDC8000) is None


@pytest.mark.parametrize("winning_key", ["select", "left_soft", None])
def test_local_link_contact_and_safe_fallback(campaign, winning_key):
    from audit_ot756_openwave_link import LinkNavigation, TimeLimit

    probe = LinkNavigation.__new__(LinkNavigation)
    probe.row = {}
    probe.submitting = False
    contacts = []
    position = (4, 4, 12345)
    probe.link_position = lambda: position
    probe.anchor_url = lambda *_: "file:/UD/HTML/FX.XHTML"
    probe.browser_document = lambda: {"index": 1, "tag_table": 22}
    probe.capture = lambda _: None
    # An outstanding native event must prevent a second key action.
    probe.browser_schedule = lambda: dict(request_count=0, event_count=int(winning_key is None), dispatch_busy=0)

    def press(key):
        contacts.append(key)
        probe.submitting = key == winning_key

    def wait(stage, ready, **kwargs):
        if not ready():
            raise TimeLimit(stage)

    probe.press, probe.wait = press, wait
    if winning_key is None:
        with pytest.raises(TimeLimit, match="native anchor request"):
            probe.activate_link(position)
    else:
        probe.activate_link(position)
    assert contacts == (["select", "left_soft"] if winning_key == "left_soft" else ["select"])
    assert probe.row["selected_link"]["href"] == "file:/UD/HTML/FX.XHTML"


def test_local_link_run_publishes_each_case_and_reuses_the_verified_fixture(campaign, monkeypatch, tmp_path):
    import audit_ot756_openwave_link as link

    source = tmp_path / "form"
    source.mkdir()
    (source / "checkpoint.ppst").write_bytes(b"original form")
    (source / "checkpoint.json").write_text(json.dumps(dict(quanta=1, calls=[{}])), encoding="utf-8")
    firmware = tmp_path / "firmware.bin"
    firmware.write_bytes(b" " * 256)
    archive = b"C2 archive"
    handoff = {"finished_snapshot_sha256": "durable c2", "file_id": "0x80000678"}
    stored = dict(id=handoff["file_id"], size=len(archive), sha256=link.digest(archive))
    monkeypatch.setenv("OT756_FIRMWARE", str(firmware))
    monkeypatch.setattr(link, "SOURCE_ROM", slice(None))
    monkeypatch.setattr(link, "validate_image", lambda _: None)
    monkeypatch.setattr(link, "validate_handoff", lambda *_: (handoff, archive))
    monkeypatch.setattr(link, "validate_link_checkpoint", lambda *_: "verified form")
    monkeypatch.setattr(link, "snapshot_bank", lambda *_: b"stored bank")
    monkeypatch.setattr(link, "volume_inventory", lambda _: (None, {"files": {link.TARGET: stored}}))
    calls = []
    document = {"index": 1, "tag_table": 314}

    class Navigation:
        def __init__(self, options, row, *_):
            self.m, self.row, self.out = object(), row, options.out
            self.saved = (self.out / "checkpoint.ppst").read_bytes()

        def follow(self, _page, _settle, recovered):
            ledger = json.loads((self.out.parent / "navigation-results.json").read_text())
            name = self.row["case"]
            calls.append((name, self.saved, recovered, len(ledger["results"])))
            if not recovered and name == "rom-control":
                (self.out / "fixture-stall.ppst").write_bytes(b"installed ROM fixture")
                self.row.update(browser_document_after=document, lcd={"after": {"epoch": 42}},
                                fixture=dict(stall_snapshot="fixture-stall.ppst",
                                             dispatch=dict(status=200, mime_class=16)))
                raise link.TimeLimit("open fixture")
            if recovered:
                state = json.loads((self.out / "checkpoint.json").read_text())
                assert state == {"quanta": 42, "calls": [], "active": None,
                                 "checkpoint_sha": link.digest(self.saved)}
            self.row.update(submitted=True, anchor_activation_epoch=43,
                            local_errors=[{"url": self.row["url"]}])

    monkeypatch.setattr(link, "inspect_fixture_snapshot", lambda *_: (document, (4, 4, 42)))
    monkeypatch.setattr(link, "LinkNavigation", Navigation)
    monkeypatch.setattr(link, "dispose", lambda _: None)
    args = ["--resume-form", str(source), "--firmware", str(firmware)]
    checkpoint = str(tmp_path / "finished.ppst")
    prior = tmp_path / "prior"
    assert link.main([checkpoint, str(prior), *args]) == 2
    assert [(name, count) for name, _, _, count in calls] == [("rom-control", 0), ("c2", 1)]
    calls.clear()
    out = tmp_path / "retry"
    assert link.main([checkpoint, str(out), *args, "--resume-fixtures", str(prior)]) == 0
    assert calls[0][0:2] == ("rom-control", b"installed ROM fixture")
    assert calls[0][2]["link_index"] == 4
    assert calls[1] == ("c2", b"original form", None, 1)
    ledger = json.loads((out / "navigation-results.json").read_text())
    assert [row["result"] for row in ledger["results"]] == ["rejected", "rejected"]


@pytest.mark.parametrize("url", ["file://a_default.XHTML", "file:/UD/HTML/FX.XHTML"])
def test_local_link_fixture_keeps_the_exact_href(campaign, url):
    from xml.etree.ElementTree import fromstring

    from audit_ot756_openwave_link import link_page

    root = fromstring(link_page(url))
    links = root.findall(".//{http://www.w3.org/1999/xhtml}a")
    assert [anchor.attrib for anchor in links] == [{"href": url}]


def test_local_link_outcome_requires_native_activation_and_matching_target(campaign):
    from audit_ot756_openwave_link import TARGET, link_outcome

    row = dict(url="file:" + TARGET, opens=[TARGET], dispatch_rejections=[], local_errors=[],
               presentation=[], submitted=True, matched_browser_paint=True,
               parser={"return": 16, "document_handle": 2}, anchor_request={"handle": 1},
               dispatch=[dict(request=1, status=200, mime_class=16, body_handle=2,
                              matched_document=True, matched_input=False)])
    assert link_outcome(row, TARGET) == "inconclusive"
    row["anchor_activation_epoch"] = 1
    assert link_outcome(row, TARGET) == "inconclusive"
    row["target_body_matches"] = True
    assert link_outcome(row, TARGET) == "rendered"
    row.update(diagnostic="emulator stopped in the page's image decoder", matched_browser_paint=False)
    assert link_outcome(row, TARGET) == "compiled-display-unverified"
    row["dispatch"][0]["request"] = 3
    assert link_outcome(row, TARGET) == "inconclusive"
    row["go_to_url_reentered"] = True
    assert link_outcome(row, TARGET) == "inconclusive"
    row.update(go_to_url_reentered=False, opens=[], dispatch=[], local_errors=[{"url": row["url"]}])
    assert link_outcome(row, TARGET) == "rejected"
    row["java_boundary"] = {"routine": "java-archive"}
    row["java_stage"] = "setup"
    assert link_outcome(row, TARGET) == "inconclusive"
    row["java_stage"] = "target"
    assert link_outcome(row, TARGET) == "java-path-reached"


def test_local_link_matches_late_paint_to_the_target_body(campaign):
    from audit_ot756_openwave_link import BROWSER_VIEWS, COMPILED_BODY_HANDLE_OFFSET, LinkNavigation

    probe = LinkNavigation.__new__(LinkNavigation)
    probe.row = dict(target_body_matches=True, parser={"return": 16, "document_handle": 70},
                     anchor_request={"handle": 8},
                     dispatch=[dict(request=8, body_handle=70, matched_document=True, status=200, mime_class=16)])
    active_body = 69

    def read_body(address):
        assert address == BROWSER_VIEWS + 612 + COMPILED_BODY_HANDLE_OFFSET
        return active_body

    probe.word = read_body
    assert not probe.paint_matches_document({"index": 1}, (0, 0, 0))
    active_body = 70  # The native worker installed the body after presenter return.
    assert probe.paint_matches_document({"index": 1}, (0, 0, 0))
    probe.row["dispatch"][0]["request"] = 9
    assert not probe.paint_matches_document({"index": 1}, (0, 0, 0))


def test_local_link_rejection_matches_the_canonical_rom_control(campaign):
    from audit_ot756_openwave_link import CONTROL, ROM_CONTROL_URL, link_outcome

    row = dict(url=ROM_CONTROL_URL, opens=[], dispatch_rejections=[], dispatch=[], presentation=[],
               submitted=True, anchor_activation_epoch=1, local_errors=[{"url": "file://a_wap.xhtml/"}])
    assert link_outcome(row, CONTROL) == "inconclusive"
    row["local_errors"] = [{"url": "file://a_default.xhtml/"}]
    assert link_outcome(row, CONTROL) == "rejected"


@pytest.mark.parametrize(("raw_url", "accepted"), [
    (b"file://a_wap.xhtml/\0", True),
    (b"file://a_wap.xhtml\0", True),
    (b"file://a_default.xhtml/\0", False),
    (b"file://a_wap.xhtml//\0", False),
    (b"file://a_wap.xhtml/", False),
])
def test_local_link_arms_the_exact_fixture_at_native_enqueue(campaign, raw_url, accepted):
    from audit_ot756_openwave_link import LOCAL_ENQUEUE, REQUEST_QUEUE, SOURCE_URL, LinkNavigation

    probe = LinkNavigation.__new__(LinkNavigation)
    probe.row = {"fixture": {}}
    probe.state = {"quanta": 50}
    probe.scratch = 0x1000
    probe.fixture_request = None
    probe.fixture_payload = None
    calls = []
    writes = []
    probe.m = SimpleNamespace(cpu=SimpleNamespace(reg={0: 2}.get),
                              write=lambda address, data: writes.append((address, data)))
    probe.ram = lambda address, size: b"\0\0" if address == REQUEST_QUEUE + 4 else raw_url[:size]
    probe.word = {2004: 3, 2084: 100}.get
    probe.browser_allocation = lambda handle, _: {2: (2000, 100), 3: (3000, len(raw_url))}[handle]

    def invoke(address, *args):
        calls.append((address, args))
        if address == 0x03EFBC60:
            assert probe.fixture_payload == b"fixture"
            probe.observe_fixture(LOCAL_ENQUEUE)
        return {0x03EC66E8: 100, 0x03ED2A10: 101}.get(address)

    probe.invoke_navigation = invoke
    if accepted:
        probe.deliver_page(b"fixture")
        assert probe.fixture_request == 2
        assert probe.fixture_payload == b"fixture"
        assert probe.row["fixture"]["request_controller"] == 100
    else:
        with pytest.raises(ValueError, match="No matching local fixture request"):
            probe.deliver_page(b"fixture")
        assert probe.fixture_request is None
    assert calls == [(0x03EC66E8, ()), (0x03ED2A10, (0x1500,)), (0x03EFBC60, (100, 6, 101))]
    assert writes == [(0x1500, SOURCE_URL.encode("ascii") + b"\0")]
    field = "queued_url" if accepted else "other_queued_url"
    assert probe.row["fixture"][field] == (raw_url[:-1].decode() if raw_url.endswith(b"\0") else None)


def test_local_link_reads_only_live_native_event_packets(campaign):
    from struct import pack

    from audit_ot756_openwave_link import BROWSER_EVENT_QUEUE, REQUEST_QUEUE, LinkNavigation

    probe = LinkNavigation.__new__(LinkNavigation)
    count = 1
    events = pack("<HHIHHI", 0x46, 1, 0, 0x52, 1, 0)
    probe.word = lambda address: {REQUEST_QUEUE: 11, 1000: 22}.get(address, 0)
    probe.browser_allocation = lambda handle, size: (1000, size) if handle == 11 else None

    def ram(address, size):
        return {
            REQUEST_QUEUE + 4: b"\x01\0",
            BROWSER_EVENT_QUEUE: pack("<H", count),
            BROWSER_EVENT_QUEUE + 4: events[:size],
        }.get(address, bytes(size))

    probe.ram = ram
    assert probe.browser_schedule()["request_head"] == 22
    assert probe.browser_schedule()["worker_events"] == 0
    count = 2
    assert probe.browser_schedule()["worker_events"] == 1


@pytest.mark.parametrize(("overrides", "action"), [
    ({}, "pump"),
    ({"dispatch_busy": 1}, "defer"),
    ({"wrapper_callback_busy": 1}, "defer"),
    ({"wrapper_disabled": 1}, "defer"),
    ({"wrapper_enabled": 0}, "defer"),
    ({"worker_events": 0}, "reject"),
    ({"worker_events": 2}, "reject"),
    ({"request_head": 99}, "reject"),
])
def test_local_link_pumps_only_its_verified_native_event(campaign, overrides, action):
    from audit_ot756_openwave_link import BROWSER_GUI_PUMP, LinkNavigation

    probe = LinkNavigation.__new__(LinkNavigation)
    probe.row = {"fixture": {}}
    probe.state = {"quanta": 60}
    probe.fixture_request = 22
    calls = []
    schedule = dict(request_count=1, request_head=22, worker_events=1, dispatch_busy=0,
                    wrapper_callback_busy=0, wrapper_disabled=0, wrapper_enabled=1)
    schedule.update(overrides)
    probe.browser_schedule = lambda: schedule
    probe.invoke_navigation = calls.append

    if action == "reject":
        with pytest.raises(RuntimeError, match="did not retain the fixture request"):
            probe.pump_fixture_event()
    else:
        probe.pump_fixture_event()
    assert probe.row["fixture"]["schedule_before_pump"] == schedule
    assert calls == ([BROWSER_GUI_PUMP] if action == "pump" else [])


def test_local_link_replaces_only_the_original_source_parser_buffer(campaign):
    from audit_ot756_openwave_link import (
        DISPATCH, LOCAL_RESPONSE, LOCAL_WORKER_CONTINUATION, LOCAL_WORKER_EVENT, PARSER, LinkNavigation, pad_link_page,
    )

    probe = LinkNavigation.__new__(LinkNavigation)
    probe.row = {"fixture": {}}
    probe.state = {"quanta": 123}
    probe.original_source = b"original XHTML"
    page = pad_link_page(b"<a>go</a>", probe.original_source)
    probe.fixture_payload = page
    probe.fixture_parser_frame = None
    probe.fixture_request = 50
    registers = {0: 49, 1: 75, 2: 111, 13: 200}
    written = []
    probe.m = SimpleNamespace(cpu=SimpleNamespace(reg=registers.get), u32=lambda _: 0x1BBC,
                              write=lambda pointer, data: written.append((pointer, data)))
    probe.browser_allocation = lambda handle, _: {75: (1000, len(page) + 1), 50: (2000, 100)}.get(handle)
    original = b"different XHTML"
    probe.ram = lambda address, _: original if address == 1000 else b"\x10"
    probe.word = {111: 3000, 2040: 3000}.get

    probe.observe_fixture(LOCAL_RESPONSE)
    probe.observe_fixture(PARSER)
    assert not written
    probe.observe_fixture(LOCAL_WORKER_EVENT)
    registers[0] = 50
    probe.observe_fixture(LOCAL_RESPONSE)
    probe.observe_fixture(PARSER)
    assert not written
    original = probe.original_source + b"\0"
    probe.observe_fixture(PARSER)
    probe.observe_fixture(PARSER)
    assert written == [(1000, page)]

    registers.update({0: 16, 13: 184})
    probe.observe_fixture(0x03EB4B6E)
    registers.update({0: 50, 1: 200})
    probe.observe_fixture(DISPATCH)
    probe.observe_fixture(LOCAL_WORKER_CONTINUATION)
    assert probe.row["fixture"] == dict(worker_event={"epoch": 123, "task": 0x1BBC}, local_response_epoch=123,
                                        parser_epoch=123, parser_return=16, document_handle=3000,
                                        dispatch={"status": 200, "mime_class": 16}, worker_continuation_epoch=123)


@pytest.mark.parametrize(("start", "expected_contacts", "first_capture"), [
    ("stale-editor", 3, "retained-editor"),
    ("modal-confirm", 2, "retained-editor"),
    ("inline-edit", 1, "retained-browser-form"),
    ("confirm", 0, "retained-browser-form"),
])
def test_local_link_finishes_editing_without_following_form_ok(campaign, monkeypatch, start,
                                                               expected_contacts, first_capture):
    import audit_ot756_openwave_link as link

    probe = link.LinkNavigation.__new__(link.LinkNavigation)
    phase = start
    contacts = []
    captures = []
    probe.m = SimpleNamespace(board=SimpleNamespace(lcd=SimpleNamespace(projection=lambda: phase)))
    probe.row = {}
    probe.state = {"openwave_editor": {"browser_edit_events": [{"active": True}]}}
    probe.capture = captures.append
    probe.view_id = lambda: 481 if phase in ("stale-editor", "modal-confirm") else 1
    probe.editor = lambda: ("http://", 0, 7)
    probe.address_form = lambda: None if probe.view_id() == 481 else phase
    document = {"index": 1, "tag_table": 0x03000000}
    probe.browser_document = lambda: document if phase == "confirm" else None
    monkeypatch.setattr(link, "address_form_selection", lambda pixels: "edit" if pixels == "stale-editor" else None)
    monkeypatch.setattr(link, "editor_confirm_visible", lambda pixels: pixels == "modal-confirm")

    def press(key):
        nonlocal phase
        contacts.append(key)
        assert phase != "confirm"
        phase = {"stale-editor": "modal-confirm", "modal-confirm": "inline-edit", "inline-edit": "confirm"}[phase]
        if phase == "confirm":
            probe.row["browser_edit_events"].append({"active": False})

    def wait(stage, ready, **_):
        if state := ready():
            return state
        raise AssertionError(stage)

    probe.press = press
    probe.wait = wait
    probe.finish_editor()

    assert contacts == ["left_soft"] * expected_contacts
    assert captures[0] == first_capture
    assert captures[-1] == "browser-ready"
    assert probe.row["browser_document_before_fixture"] == document


def test_local_link_waits_for_cancel_and_another_foreground_document(campaign, monkeypatch):
    import audit_ot756_openwave_link as link

    probe = link.LinkNavigation.__new__(link.LinkNavigation)
    form = {"index": 1, "tag_table": 100}
    previous = {"index": 1, "tag_table": 200}
    probe.row = {"browser_document_before_fixture": form}
    probe.m = SimpleNamespace(board=SimpleNamespace(lcd=SimpleNamespace(projection=lambda: {})))
    probe.address_form = lambda: "confirm"
    probe.browser_document = lambda: form
    contacts, captures = [], []
    probe.press = contacts.append
    probe.capture = captures.append

    monkeypatch.setattr(link, "softkey_matches", lambda *_: False)

    def wait_for_cancel(stage, ready, **_):
        assert stage == "Go To URL Cancel softkey" and not ready()
        raise link.TimeLimit(stage)

    probe.wait = wait_for_cancel
    with pytest.raises(link.TimeLimit, match="Cancel softkey"):
        probe.dismiss_address_form()
    assert not contacts

    def wait(stage, ready, **_):
        if stage == "Go To URL Cancel softkey":
            return ready()
        assert contacts == ["right_soft"]
        assert ready() is None
        probe.address_form = lambda: None
        assert ready() is None
        probe.browser_document = lambda: previous
        return ready()

    monkeypatch.setattr(link, "softkey_matches", lambda *_: True)
    probe.wait = wait
    probe.dismiss_address_form()
    assert probe.row == {"address_form_document": form, "browser_document_before_fixture": previous}
    assert captures == ["address-form-dismissed"]
