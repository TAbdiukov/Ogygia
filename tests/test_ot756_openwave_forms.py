import json
import subprocess
import sys
from contextlib import contextmanager
from struct import pack
from types import SimpleNamespace

import pytest

from audit_ot756_openwave_forms import CASES, main
from ot756_campaign import openwave_forms as launcher_forms
from scripts.ot756_campaign import openwave_forms as forms
from scripts.ot756_campaign.openwave_forms_trace import decoded_arguments
from scripts.ot756_campaign.openwave_hub import dispatch_idle


@pytest.fixture
def campaign(tmp_path, monkeypatch):
    args = SimpleNamespace(out=tmp_path / "output", checkpoint=tmp_path / "seed.ppst",
                           firmware=tmp_path / "firmware.bin", resume=False)
    args.out.mkdir()
    args.checkpoint.write_bytes(b"seed")
    args.checkpoint.with_suffix(".json").write_bytes(b"profile")
    args.firmware.write_bytes(b"image")
    monkeypatch.setattr(forms, "validate_image", lambda image: None)
    monkeypatch.setattr(forms, "l3_profile", lambda profile: (None, None))
    monkeypatch.setattr(forms, "prepare", lambda *args: None)
    monkeypatch.setattr(forms, "write_report", lambda out: None)
    return args


def run(campaign):
    return forms.run_campaign(campaign, (), {}, {"network": "host-only test"})


def test_hub_progress_names_the_view_without_replacing_its_native_id(monkeypatch):
    session = SimpleNamespace(view_id=lambda: 264,
        m=SimpleNamespace(u32=lambda _address: 0x1BBC, quanta=123,
                          read=object(), board=SimpleNamespace(lcd=SimpleNamespace(gram_pixel_writes=20480))),
        browser_schedule=lambda: {})
    monkeypatch.setattr(forms, 'queue_state', lambda _machine: (0, 5))
    monkeypatch.setattr(forms, 'browser_lifecycle', lambda _read: {})
    progress = forms.FormRun.hub_progress(session)
    assert progress['view'] == 264
    assert progress['view_name'] == 'Main menu (12 items)'


def test_wap_console_progress_names_the_view_and_retains_native_context(monkeypatch, capsys):
    import audit_ot756_openwave_wap as wap

    monkeypatch.setattr(wap, 'perf_counter', lambda: 61)
    monkeypatch.setattr(wap, 'browser_lifecycle', lambda _read: {})
    session = SimpleNamespace(last_progress=0, started=0, state={'quanta': 123},
        view_id=lambda: 27, row={'case': 'fixture'}, args=SimpleNamespace(seconds=None),
        m=SimpleNamespace(cpu=SimpleNamespace(reg=lambda _reg: 0x03DF4350),
                          u32=lambda _address: 0x1BBC, read=object()),
        storage_progress=lambda: {}, run_quantum=lambda: 'budget_exhausted')
    wap.WapNavigation.step(session, 'native Home')
    progress = json.loads(capsys.readouterr().out.split('] ', 1)[1])
    assert progress['view'] == 27 and progress['view_name'] == 'Home (static)'
    assert progress['pc'] == '0x03DF4350' and progress['tcb'] == '0x1BBC'


@pytest.mark.parametrize(("option_kind", "alternate", "callback", "message"), [
    ("rom", 0, 0, None),
    ("ram", 0, 0, None),
    ("rom", 0, 1, "Unexpected body callbacks"),
    ("rom", 1, 0, "Unexpected body callbacks"),
    ("other_rom", 0, None, "Cannot verify"),
    ("null", 0, None, "Cannot verify"),
])
def test_q2_checks_only_the_known_rom_option_word_or_bounded_ram(option_kind, alternate, callback, message):
    from audit_ot756_openwave_forms import FORM_REQUEST_OPTIONS
    from ot756_campaign.openwave_body_copy import direct_copy_body

    request, pointer, handle = 0x032FE7B8, 0x0332AA34, 0x032FE7A8
    options = {"rom": FORM_REQUEST_OPTIONS, "ram": 0x0315913C,
               "other_rom": FORM_REQUEST_OPTIONS + 4, "null": 0}[option_kind]
    words = {pointer + 0x4C: options, pointer + 0x10: alternate, pointer + 0x14: handle}
    reads = []

    def read(address, size):
        assert option_kind == "rom" and (address, size) == (FORM_REQUEST_OPTIONS + 0x18, 4)
        reads.append("rom")
        return pack("<I", callback)

    def ram(address, size):
        assert option_kind not in {"rom", "null"} and (address, size) == (options + 0x18, 4)
        reads.append("ram")
        return b"" if callback is None else pack("<I", callback)

    machine = SimpleNamespace(u32=words.__getitem__, read=read)
    session = SimpleNamespace(m=machine, ram=ram,
                              browser_allocation=lambda addr, minimum: (pointer, 0x64)
                              if (addr, minimum) == (request, 0x50) else None)
    receipt = {}
    if message:
        with pytest.raises(ValueError, match=message):
            direct_copy_body(session, request, receipt)
    else:
        assert direct_copy_body(session, request, receipt) == handle
    assert receipt["request_descriptor"]["alternate_body_reader"] == alternate
    assert receipt["request_descriptor"]["body_notification_callback"] == callback
    assert reads == {"rom": ["rom"], "ram": ["ram"], "other_rom": ["ram"], "null": []}[option_kind]


def test_q2_replays_an_existing_pass_and_prints_copy_evidence(tmp_path, monkeypatch, capsys):
    from ot756_campaign import openwave_body_copy as body

    payload = b"test"
    entity = b"\x01\x01\x04X" + payload
    source, destination = 0x1000, 0x2000
    firmware = tmp_path / "firmware.bin"
    firmware.write_bytes(payload)
    checkpoint = tmp_path / body.CHECKPOINT
    checkpoint.write_bytes(b"test archive")
    snapshot = dict(file=checkpoint.name, pc=body.STAGED, epoch=42, handle=1, data=source,
                    length=len(entity), sha256=body.digest(checkpoint.read_bytes()),
                    body_sha256=body.digest(entity))
    (tmp_path / "results.json").write_text(json.dumps(dict(
        lineage="L3", firmware_sha256=body.digest(payload), task_q={"checkpoint": snapshot})),
        encoding="utf-8")
    receipt = tmp_path / "body-copy.json"
    receipt.write_text('{"status":"PASS","passed":true,"final_sha256":"old"}', encoding="utf-8")
    scratch, calls = {}, []

    def read(address, count):
        return entity[:count] if address == source else scratch[address][:count]

    machine = SimpleNamespace(read=read, write=scratch.__setitem__)

    @contextmanager
    def restore(firmware_path, profile, path, output):
        assert (firmware_path, path, output) == (firmware, checkpoint, tmp_path)
        yield machine

    def copy(session, request, expected, result):
        assert (session.m, request, expected) == (machine, 9, entity)
        copies = []

        def invoke(target, offset, size):
            calls.append((target, offset, size))
            if not target:
                return len(entity)
            chunk = entity[offset:offset + size]
            if chunk:
                copies.append(dict(offset=offset, count=len(chunk), destination=target))
                scratch[target] = chunk
            return len(chunk)

        body.check_pieces(machine, destination, expected, result, invoke, copies)

    monkeypatch.setattr(body, "BODY_LENGTH", len(entity))
    monkeypatch.setattr(body, "SEND_BUFFER", 3)
    monkeypatch.setattr(body, "COPY_PROGRESS_EVERY", 2)
    monkeypatch.setattr(body, "GULOS_START", 0)
    monkeypatch.setattr(body, "GULOS_END", len(payload))
    monkeypatch.setattr(body, "audit", lambda image: None)
    monkeypatch.setattr(body, "l3_profile", lambda path: (None, None))
    monkeypatch.setattr(body, "restored", restore)
    monkeypatch.setattr(body, "FormRun", lambda machine, *args: SimpleNamespace(m=machine))
    monkeypatch.setattr(body, "binding", lambda session, handle: (source, len(entity)))
    monkeypatch.setattr(body, "native_request", lambda session, saved: 9)
    monkeypatch.setattr(body, "copy_pieces", copy)

    assert body.run_body_copy(SimpleNamespace(firmware=firmware, out=tmp_path)) == 0
    assert calls == [(0, 0, 0), *((destination, offset, 3) for offset in (0, 3, 6, 8))]
    result = json.loads(receipt.read_text(encoding="utf-8"))
    assert result["final_sha256"] == body.digest(entity)
    assert result["started_utc"] <= result["finished_utc"] and result["elapsed_seconds"] >= 0
    assert result["pieces"][-1]["returned"] == 2

    lines = capsys.readouterr().out
    assert "Starting a fresh harness replay" in lines
    assert "Read 2/3 chunks, 6/8 bytes" in lines
    assert "PASS · 3 chunks, 8 bytes" in lines
    assert "EOF returned 0" in lines
    assert body.digest(entity) in lines


@pytest.mark.parametrize(("flags", "expected"), [
    (["--optional"], CASES),
    (["--case", "F7", "--case", "F2"], ("F2", "F7")),
    (["--smoke"], ("F0", "F2")),
    (["--prepare-only"], ()),
])
def test_launcher_prints_the_plan_for_the_selected_run(flags, expected, monkeypatch, capsys):
    monkeypatch.setenv("OT756_FIRMWARE", "firmware.bin")
    received = []

    def run_campaign(args, cases, manifest, plan):
        received.append(cases)
        return 0

    monkeypatch.setattr(launcher_forms, "run_campaign", run_campaign)
    assert main(["launch", "seed.ppst", "captures", *flags]) == 0
    output = capsys.readouterr().out
    preview = json.loads(output[output.index("{"):output.rindex("}") + 1])
    assert tuple(case["id"] for case in preview["cases"]) == received[0] == expected
    if flags == ["--smoke"]:
        assert preview["cases"][1]["submission"] == "load only"


def test_pending_clean_confirmation_allows_writer_and_expires(campaign, monkeypatch):
    ledger = campaign.out / "ledger.md"
    ledger.write_text("previous result", encoding="utf-8")

    def confirm(prompt):
        subprocess.run([sys.executable, "-c", """
from pathlib import Path
import sys
from scripts.ot756_campaign.receipts import campaign_lock

directory = Path(sys.argv[1])
with campaign_lock(directory):
    (directory / 'ledger.md').write_text('updated result with progress', encoding='utf-8')
""", str(campaign.out)], check=True, timeout=10)
        return "y"

    monkeypatch.setattr("builtins.input", confirm)
    with pytest.raises(ValueError, match="Campaign output changed"):
        run(campaign)
    assert ledger.read_text(encoding="utf-8") == "updated result with progress"


def test_resume_skips_confirmation_and_keeps_output(campaign, monkeypatch):
    ledger = campaign.out / "ledger.md"
    ledger.write_text("previous result", encoding="utf-8")
    (campaign.out / ".campaign-running").write_bytes(b"\0")
    campaign.resume = True
    monkeypatch.setattr("builtins.input", lambda prompt: pytest.fail("Resume asked to clean output"))
    assert run(campaign) == 2
    assert ledger.read_text(encoding="utf-8") == "previous result"


def test_resume_continues_an_old_case_cap_from_pending_controls(campaign, monkeypatch):
    campaign.resume = True
    campaign.smoke = campaign.prepare_only = False
    directory = campaign.out / "F0"
    directory.mkdir()
    loaded = directory / "loaded.ppst"
    loaded.write_bytes(b"loaded snapshot")
    result = directory / "results.json"
    cause = f"native deferred Select timer reached the {forms.CASE_SECONDS} s limit for F0"
    forms.atomic_json(result, forms.new_row("F0") | {
        "status": "STALLED", "diagnostic": cause, "loaded_sha256": forms.digest(loaded.read_bytes()),
        "control_probe_version": forms.CONTROL_PROBE_VERSION,
        "controls": [
            {"index": 4, "kind": 0x1B, "focus": ["initial"], "interaction": {"outcome": "editor"}},
            {"index": 6, "kind": 0x1B, "focus": ["down"]},
            {"index": 8, "kind": 0x1D, "focus": ["down"]},
        ],
    })
    time_file = campaign.out / "budget.json"
    forms.atomic_json(time_file, {"F0": forms.CASE_SECONDS})
    monkeypatch.setattr(forms, "prepare", lambda *args: campaign.out / "fixtures-ready.ppst")
    started = []
    now = 0
    monkeypatch.setattr(forms, "perf_counter", lambda: now)

    @contextmanager
    def restore(firmware, profile, snapshot, output):
        assert snapshot.name in ("focus-6.ppst", "focus-8.ppst")
        yield snapshot.name

    def session(machine, work, output, row, case, budget):
        def probe(tag):
            nonlocal now
            index = tag["index"]
            assert machine == f"focus-{index}.ppst"
            started.append(index)
            if started == [6, 8]:
                now += forms.CASE_SECONDS
            budget.check_limit("native deferred Select timer", now)
            return {"outcome": "observed"}
        return SimpleNamespace(probe_control=probe)

    monkeypatch.setattr(forms, "restored", restore)
    monkeypatch.setattr(forms, "FormRun", session)

    assert forms.run_campaign(campaign, ("F0",), {}, {"network": "host-only test"}) == 2
    assert started == [6, 8]
    assert json.loads(result.read_bytes())["status"] == "CAPPED"
    assert json.loads(time_file.read_bytes())["F0"] == 2 * forms.CASE_SECONDS

    assert forms.run_campaign(campaign, ("F0",), {}, {"network": "host-only test"}) == 2
    assert started == [6, 8, 8]
    row = json.loads(result.read_bytes())
    assert row["status"] == "INCOMPLETE"  # This fixture has no submit control.
    assert [tag["interaction"]["outcome"] for tag in row["controls"]] == ["editor", "observed", "observed"]


def test_case_resume_still_counts_previous_time_against_the_campaign_cap(tmp_path, monkeypatch):
    time_file = tmp_path / "budget.json"
    forms.atomic_json(time_file, {"F0": forms.CASE_SECONDS,
                                 "preparation": forms.CAMPAIGN_SECONDS - forms.CASE_SECONDS - 1})
    monkeypatch.setattr(forms, "perf_counter", lambda: 0)
    budget = forms.Budget(time_file, "F0", forms.CASE_SECONDS, carry_case_time=False)
    budget.check_limit("native deferred Select timer", 0)
    with pytest.raises(forms.BudgetLimit, match="Campaign reached"):
        budget.check_limit("native deferred Select timer", 1)


@pytest.mark.parametrize("interrupted", ["CAPPED", "STALLED"])
def test_file_case_reuses_trace_and_resumes_after_confirming_text(tmp_path, monkeypatch, interrupted):
    directory = tmp_path / "F2"
    directory.mkdir()
    loaded = directory / "loaded.ppst"
    loaded.write_bytes(b"loaded")
    checksum = forms.digest(loaded.read_bytes())
    control = {"index": 4, "kind": 0x1B, "locator": "file", "focus": ["initial"],
               "interaction": {"outcome": "editor"}}
    button = {"index": 5, "kind": 0x1C, "locator": "file", "focus": ["down"]}
    submit = {"index": 6, "kind": 0x23, "locator": "submit", "focus": ["down"]}
    results = directory / "results.json"
    forms.atomic_json(results, forms.new_row("F2") | {
        "status": "INCOMPLETE", "loaded_sha256": checksum, "control_probe_version": forms.CONTROL_PROBE_VERSION,
        "controls": [control, button, submit],
        "submission": {"default": {"status": "NETWORK ENTRY"},
                       "typed": {"status": "VALUE NOT CONFIRMED", "input": {"status": "NO EDITOR"}}},
    })
    forms.atomic_json(tmp_path / "plan.json", {
        "identity": {"firmware_sha256": "firmware", "fixtures_sha256": {"F0.XHTML": "fixture"}},
    })
    receipt = {
        "lineage": "L3", "case": "F2", "firmware_sha256": "firmware", "loaded_sha256": checksum,
        "path_fixture": {"uri": forms.UPLOAD_URL, "sha256": "fixture"},
        "probes": {
            "picker": {"status": "OBSERVED", "tag": button, "interaction": {"key": "select"},
                       "capture_directory": "native-trace-picker", "native_trace": {"hits": {"0x03E75124": 1}}},
            "path": {"status": "NETWORK ENTRY", "tag": control, "path_probe": forms.UPLOAD_URL,
                     "input": {"status": "CHANGED", "after_text": forms.UPLOAD_URL},
                     "staged": {"body_length": 828}, "network": {"body_length": 0},
                     "capture_directory": "native-trace-path"},
        },
    }
    forms.atomic_json(directory / "native-trace.json", receipt | {"loaded_sha256": "different"})
    row = json.loads(results.read_bytes())
    forms.reuse_saved_trace(directory, row, control)
    assert "interaction" not in row["controls"][1]
    assert "path" not in row["submission"]
    forms.atomic_json(directory / "native-trace.json", receipt)
    restores = []
    edits = []

    @contextmanager
    def restore(firmware, profile, snapshot, output):
        restores.append(snapshot.name)
        yield snapshot

    def submit_form(index, trace):
        assert index == 6
        assert "pairs" not in trace
        if restores == ["focus-4.ppst"]:
            trace["pairs"] = [{"value": "partial first attempt"}]
            if interrupted == "STALLED":
                raise forms.TimeLimit("native focus change, last bound view 1")
            raise forms.BudgetLimit("test paused after confirming and starting submit")
        trace["status"] = "BUILD FAILED"

    def confirm(session, tag, value, *, path_probe):
        edits.append(value)
        return {"status": "CHANGED", "after_text": value}

    monkeypatch.setattr(forms, "restored", restore)
    monkeypatch.setattr(forms, "FormRun", lambda *a: SimpleNamespace(browser_document=lambda: True, submit=submit_form))
    monkeypatch.setattr(forms, "confirm_typed_value", confirm)
    monkeypatch.setattr(forms, "save_state", lambda machine, path: path.write_bytes(b"confirmed"))
    args = SimpleNamespace(out=tmp_path, firmware=tmp_path / "firmware.bin", smoke=False)

    assert forms.run_case(args, None, None, None, "F2", None) == interrupted
    assert forms.run_case(args, None, None, None, "F2", None) == "COMPLETE"
    assert restores == ["focus-4.ppst", "typed-confirmed.ppst"]
    assert edits == ["a"]
    row = json.loads(results.read_bytes())
    assert row["controls"][1]["interaction"]["source_receipt"] == "native-trace.json"
    assert row["submission"]["default"]["status"] == "NETWORK ENTRY"
    assert row["submission"]["typed"]["status"] == "BUILD FAILED"
    assert row["submission"]["typed"]["prior_editor_attempt"]["input"]["status"] == "NO EDITOR"
    assert row["submission"]["path"]["staged"]["body_length"] == 828
    assert row["submission"]["path"]["source_receipt"] == "native-trace.json"
    if interrupted == "STALLED":
        assert row["prior_submit_focus_stall"] == "native focus change, last bound view 1"


def test_confirmation_restarts_and_keeps_unrelated_files(campaign, monkeypatch):
    ledger = campaign.out / "ledger.md"
    notes = campaign.out / "notes.txt"
    ledger.touch()
    notes.touch()
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    assert run(campaign) == 2
    assert not ledger.exists()
    assert notes.is_file()


@pytest.mark.parametrize("pending", ["request_count", "dispatch_busy", "wrapper_callback_busy"])
def test_hub_requires_idle_dispatch(pending):
    schedule = dict(request_count=0, dispatch_busy=0, wrapper_callback_busy=0)
    assert dispatch_idle(schedule)
    schedule[pending] = 1
    assert not dispatch_idle(schedule)


@pytest.mark.parametrize("diagnostic, expected", [
    ("Openwave is already dispatching a request", "CAPPED"),
    ("The stored hub page was rejected", "STALLED"),
])
def test_prepare_resumes_only_the_legacy_dispatch_stall(tmp_path, monkeypatch, diagnostic, expected):
    snapshot = tmp_path / "hub-0.ppst"
    snapshot.write_bytes(b"foreground browser snapshot")
    journal = tmp_path / "preparation.json"
    forms.atomic_json(journal, dict(status="STALLED", diagnostic=diagnostic, imports=[],
                                    hub_checkpoint=dict(snapshot=snapshot.name, stage="browser-ready",
                                                        sha256=forms.digest(snapshot.read_bytes()), row={})))

    def reached_saved_browser(firmware, profile, source, directory, *, writable):
        assert source == snapshot
        raise forms.BudgetLimit("bounded resume check")

    monkeypatch.setattr(forms, "restored", reached_saved_browser)
    args = SimpleNamespace(out=tmp_path, checkpoint=tmp_path / "seed.ppst", firmware=tmp_path / "firmware.bin")
    budget = SimpleNamespace(check_limit=lambda *args: None)
    assert forms.prepare(args, None, None, b"", {}, budget) is None
    assert json.loads(journal.read_bytes())["status"] == expected


def test_focus_accepts_scroll_only_after_browser_dispatch_finishes():
    probe = forms.FormRun.__new__(forms.FormRun)
    position = (1, 5, (0, 224))
    moves = iter([(1, 6, (0, 224)), (1, 6, (-18, 224)), (1, 11, (-97, 224))])
    busy = False
    contacts = []
    probe.focus_position = lambda: position
    probe.settle_form_focus = lambda: None
    probe.view_id = lambda: 1
    probe.press = contacts.append
    probe.browser_schedule = lambda: dict(request_count=0, dispatch_busy=busy, wrapper_callback_busy=0)

    def wait_for_move(stage, ready, *, epochs):
        nonlocal position, busy
        assert ready() is None
        position = next(moves)
        busy = True
        assert ready() is None
        busy = False
        return ready()

    probe.wait_key_action = wait_for_move
    probe.focus_index(11)
    assert contacts == ["down", "down", "down"]


def test_focus_scan_continues_when_the_viewport_scrolls_at_the_same_tag(tmp_path, monkeypatch):
    probe = forms.FormRun.__new__(forms.FormRun)
    probe.row = {"lcd": {}}
    probe.args = SimpleNamespace(out=tmp_path)
    probe.m = None
    probe.focus_events = dict.fromkeys(forms.FOCUS_KEYS.values(), 0)
    position = (1, 4, (0, 0))
    tags = [{"index": 4}, {"index": 16}]
    moves = iter([(1, 4, (0, 10)), (1, 16, (0, 20)), (1, 16, (0, 20)),
                  (1, 4, (0, 0)), (1, 4, (0, 0))])
    probe.document_tags = lambda: (position[1], tags)
    probe.settle_form_focus = lambda: None
    probe.view_id = lambda: 1
    probe.focus_position = lambda: position
    probe.browser_schedule = lambda: dict(request_count=0, dispatch_busy=0, wrapper_callback_busy=0)
    probe.capture = lambda name: probe.row["lcd"].update({name: {}})
    probe.softkeys = lambda name: {}
    monkeypatch.setattr(forms, "save_state", lambda machine, path: None)

    def press(key):
        nonlocal position
        position = next(moves)
        probe.focus_events[forms.FOCUS_KEYS[key]] += 1

    def wait(stage, ready, *, epochs):
        assert ready()

    probe.press, probe.wait_key_action = press, wait
    assert probe.focus_scan()[1]["focus"] == ["down"]


def test_file_text_is_identified_by_the_companion_locator():
    ordinary = dict(kind=0x1B, locator="0x0001")
    file_text = dict(kind=0x1B, locator="0x0002")
    companion = dict(kind=0x1C, locator="0x0002")
    assert forms.file_text_control([ordinary, file_text, companion]) == file_text
    assert forms.file_text_control([ordinary, file_text]) is None


def test_path_trace_checks_entire_body_and_limits_exported_bytes():
    probe = forms.FormRun.__new__(forms.FormRun)
    expected = (forms.FIXTURES / "F0.XHTML").read_bytes()
    body = b"." * 300 + expected
    probe.trace = {"path_probe": forms.UPLOAD_URL}
    probe.handle_bytes = lambda handle, maximum: (len(body), body[:maximum]) if handle else (0, b"")
    trace = probe.request(1, forms.ACTION, 0, 1)
    assert trace["fixture_in_body"]["bytes_present"]
    assert trace["fixture_in_body"]["sha256"] == forms.digest(expected)
    assert trace["body_length"] == len(body)
    assert trace["body_first_256_hex"] == body[:256].hex()


@pytest.mark.parametrize(("damaged", "import_hits", "expected"), [
    (False, 0, True), (True, 0, False), (False, 1, False),
])
def test_f2_jar_verification_checks_the_full_part_and_import_monitor(damaged, import_hits, expected):
    from ot756_campaign.openwave_forms_jar import JAVA_SITES, JAR_URI, compare_jar_part, jar_verdict

    reference = b"ABCD" * 27_245 + b"!"
    prefix = b"\x01\x05\x86\xd3\x35text\0"  # One part with a three-byte payload length.
    body = prefix + (reference[:-1] + b"?" if damaged else reference)
    part = compare_jar_part(body, reference)
    assert part["part_length"] == len(reference)
    assert part["exact_match"] is not damaged
    assert not compare_jar_part(body[:-1], reference)["exact_match"]
    monitored = {f"0x{address:08X}": site for address, site in JAVA_SITES.items()}
    receipt = dict(status="NETWORK ENTRY", lookup_urls=[JAR_URI],
                   staged=dict(method="POST", url=forms.ACTION, body_length=len(body), body_verification=part,
                               headers=[dict(name="Content-Type", value="application/vnd.wap.multipart.form-data")]),
                   native_trace=dict(monitored=monitored, hits={"0x03EC6FC0": import_hits}))
    assert jar_verdict(receipt)["passed"] == expected
    monitored.clear()
    assert not jar_verdict(receipt)["passed"]


def test_multipart_file_lookup_does_not_end_submission_trace():
    probe = forms.FormRun.__new__(forms.FormRun)
    probe.handoff = None
    probe.row = forms.new_row("F2")
    probe.focus_index = lambda index: None
    probe.deferred_key_pending = lambda: False
    probe.capture = lambda stage: None
    trace = {"path_probe": forms.UPLOAD_URL}

    def press(key):
        probe.trace["lookup_urls"] = [forms.UPLOAD_URL]
        probe.row["opens"].append(forms.UPLOAD_PATH)

    def network_entry(stage):
        raise forms.SubmissionObserved

    probe.press, probe.step = press, network_entry
    probe.submit(6, trace)
    assert trace["status"] == "NETWORK ENTRY"
    assert trace["file_opens"] == [forms.UPLOAD_PATH]


@pytest.mark.parametrize("rejected", [False, True])
def test_local_get_observes_the_queued_resolver_and_local_outcome(rejected):
    probe = forms.FormRun.__new__(forms.FormRun)
    probe.handoff = None
    probe.row = forms.new_row("F7")
    probe.focus_index = lambda index: None
    probe.deferred_key_pending = lambda: False
    probe.capture = lambda stage: None
    probe.events = []
    registers = {0: 1, 6: 1, 14: 0}
    probe.m = SimpleNamespace(cpu=SimpleNamespace(reg=registers.__getitem__))
    uri = forms.UPLOAD_URL + "?f=file%3A%2FUD%2FHTML%2FF0.XHTML"
    probe.url = {1: uri, 2: "file:/UD/HTML/F2.XHTML"}.get
    error = {"url": uri, "code": 33}
    probe.row["local_errors"].append(error)  # A previous submission's error is out of scope.
    steps = []
    trace = {}

    def press(key):
        probe.observe_form(None, forms.LOCAL, None, None)
        probe.observe_form(None, forms.FILE_RESOLVER, None, None)
        assert "lookup_urls" not in trace
        registers[14] = forms.FILE_RESOLVER_RETURNS[0] | 1
        probe.observe_form(None, forms.FILE_RESOLVER, None, None)

    def step(stage):
        steps.append(stage)
        if rejected:
            probe.row["local_errors"].append(error)
        else:
            registers[6] = 2
            probe.observe_form(None, forms.FILE_RESOLVER_RETURNS[0], None, None)
            assert "local_lookup_return" not in trace
            registers[6] = 1
            probe.observe_form(None, forms.FILE_RESOLVER_RETURNS[0], None, None)

    probe.press, probe.step = press, step
    probe.submit(6, trace)
    assert steps == ["form request observation"]
    assert trace["lookup_urls"] == [uri]
    assert trace["status"] == ("LOCAL ERROR" if rejected else "LOCAL LOOKUP")
    assert trace.get("local_error") == (error if rejected else None)


def test_capped_local_error_can_be_recovered_from_the_saved_trace():
    row = forms.new_row("F7")
    uri = forms.UPLOAD_URL + "?f=file%3A%2FUD%2FHTML%2FF0.XHTML"
    trace = {"staged": {"url": uri}, "native_trace": {"events": [
        {"pc": "0x03EF12CC", "lr": "0x03EF16E3", "decoded": {"uri": uri}},
    ]}}
    row["submission"] = {"path": trace}
    row["local_errors"].append({"url": forms.UPLOAD_URL + "?f=", "code": 33})
    forms.recover_saved_local_error(row)
    assert "status" not in trace
    row["local_errors"].append({"url": uri, "code": 33})
    forms.recover_saved_local_error(row)
    assert trace["status"] == "LOCAL ERROR"
    assert trace["lookup_urls"] == [uri]


def test_key_action_waits_for_deferred_timer_before_trying_a_fallback():
    probe = forms.FormRun.__new__(forms.FormRun)
    timer = 12
    receipt = {}
    probe.deferred_key_pending = lambda: bool(timer)

    def wait(stage, ready, *, sample, epochs):
        return ready()

    def retire_timer():
        nonlocal timer
        timer = 0
        receipt["action"] = "file-picker-hook"

    probe.wait = wait
    probe.wait_deferred_key = retire_timer
    assert probe.wait_key_action("activate", lambda: receipt.get("action"), epochs=2048) == "file-picker-hook"


def test_deferred_key_waits_for_the_priority_packet_after_timer_clear():
    probe = forms.FormRun.__new__(forms.FormRun)
    probe.handoff = None
    epochs = 0
    probe.word = lambda address: 12 if epochs < 2048 else 0
    probe.ram = lambda address, size: (pack("<H2xHHI", 1, 1, 0, 0x800000D4)
                                      if epochs < 2080 else bytes(12))
    probe.browser_schedule = lambda: dict(request_count=0, dispatch_busy=True, wrapper_callback_busy=True)

    def step(stage):
        nonlocal epochs
        epochs += 1

    probe.step = step
    probe.wait_deferred_key()
    assert epochs == 2080


def test_focus_waits_for_modal_binding_after_deferred_packet_is_consumed():
    probe = forms.FormRun.__new__(forms.FormRun)
    view = 1
    probe.wait_deferred_key = lambda: None
    probe.view_id = lambda: view
    probe.editor_content = lambda: ""
    probe.browser_document = lambda: {"index": 1} if view == 1 else None
    probe.browser_schedule = lambda: dict(request_count=0, dispatch_busy=1, wrapper_callback_busy=1)

    def wait(stage, ready, *, sample, epochs):
        nonlocal view
        assert not ready()
        view = 481
        assert ready()

    probe.wait = wait
    probe.settle_form_focus()


def test_dismissed_modal_can_return_to_an_inline_text_target():
    probe = forms.FormRun.__new__(forms.FormRun)
    probe.m = SimpleNamespace(board=SimpleNamespace(lcd=SimpleNamespace(projection=lambda: {})))
    keys = []
    probe.view_id = lambda: 1 if keys else 481
    probe.editor_content = lambda: "" if keys else "80"
    probe.press = keys.append
    probe.browser_document = lambda: {"index": 1} if keys else None
    probe.browser_schedule = lambda: dict(request_count=0, dispatch_busy=0, wrapper_callback_busy=0)
    probe.wait = lambda stage, ready, **limits: ready()

    def wait_for_return(stage, ready, *, epochs):
        assert ready()

    probe.wait_key_action = wait_for_return
    probe.confirm_editor(dismiss_empty=True)
    assert keys == ["back"]


def test_typing_waits_for_a_bound_editor_after_a_transient_inline_target(monkeypatch):
    probe = forms.FormRun.__new__(forms.FormRun)
    probe.m = SimpleNamespace(quanta=0)
    view = None
    content = None
    probe.view_id = lambda: view
    probe.editor_content = lambda: content
    probe.browser_schedule = lambda: dict(request_count=0, dispatch_busy=0, wrapper_callback_busy=0)

    def wait(stage, ready, *, sample, epochs):
        nonlocal view, content
        assert not ready()
        view, content = 1, ""
        assert not ready()
        probe.m.quanta += sample
        view, content = 481, ""
        assert ready()

    def queue(value):
        nonlocal content
        assert view == 481
        content = "800041"
        return {"rejected": []}

    probe.wait = wait
    typing = SimpleNamespace(pending=False, busy=False, browser_outstanding=None, counts={"completed": 1},
                             set_enabled=lambda enabled: None, queue_text=queue, close=lambda **kw: None)
    monkeypatch.setattr(forms, "NativeTextInput", lambda machine: typing)
    assert probe.type_probe("a")["after_text"] == "A"


@pytest.mark.parametrize(("delivery", "retried"), [
    ({}, True),
    ({"completed": 1}, False),
    ({"browser_consumed": 1}, False),
])
def test_typing_retries_only_after_the_entire_batch_was_cancelled(delivery, retried):
    probe = forms.FormRun.__new__(forms.FormRun)
    discarded = dict(status="UNCHANGED", before_hex="", after_hex="",
                     counts=dict(queued=1, cancelled=1, discarded_context=1) | delivery)
    attempts = []

    def type_once(text, *, require_empty):
        attempts.append((text, require_empty))
        return discarded if len(attempts) == 1 else {"status": "CHANGED"}

    probe.type_once = type_once
    result = probe.type_probe("a", require_empty=True)
    assert attempts == [("a", True)] * (2 if retried else 1)
    assert result.get("prior_context_attempt") == (discarded if retried else None)


def test_guest_path_is_read_from_the_native_wide_editor_buffer():
    wide = b"\x80" + forms.UPLOAD_URL.encode("utf-16-be")
    assert forms.editor_text(wide.hex()) == forms.UPLOAD_URL
    assert forms.editor_text("80") == ""
    assert forms.editor_text(forms.UPLOAD_URL.encode().hex()) == forms.UPLOAD_URL


def test_native_picker_and_loader_arguments_use_their_distinct_representations():
    strings = {10: "4", 20: "image/*", 30: "default.txt"}
    session = SimpleNamespace(read_string=strings.get, url=lambda handle: {55: forms.UPLOAD_URL}[handle])

    assert decoded_arguments(session, 0x03E75124, [10, 20, 30, 0], ()) == {
        "field_identifier": "4", "accept": "image/*", "value_attribute": "default.txt",
    }
    assert decoded_arguments(session, 0x03E75124, [10, 0, 0, 0], ())["accept"] is None
    assert decoded_arguments(session, 0x03EF121C, [55, 11, 12, 13], (14,)) == {
        "uri": forms.UPLOAD_URL, "body_out": 11, "mime_out": 12, "auxiliary_out": 13, "flag_out": 14,
    }
    session.url = {10: "f", 55: forms.UPLOAD_URL}.get
    assert decoded_arguments(session, 0x03F2AD10, [10, 55, 0, 0], (1,)) == {
        "name": "f", "value": forms.UPLOAD_URL, "file_kind": True,
    }


@pytest.mark.parametrize("opened, expected", [
    (["/UD/HTML/F5.XHTML"], "reached saved hub"),
    (["/UD/HTML/F0.XHTML"], "target document paint or rejection, last bound view 1"),
])
def test_resume_recovers_only_legacy_wrong_link_receipt(tmp_path, monkeypatch, opened, expected):
    directory = tmp_path / "F0"
    directory.mkdir()
    result = directory / "results.json"
    forms.atomic_json(result, forms.new_row("F0") | {
        "status": "STALLED", "opens": opened, "navigation": {"route": "native hub link"},
        "diagnostic": "target document paint or rejection, last bound view 1",
    })
    ready = tmp_path / "fixtures-ready.ppst"

    def reached_ready_checkpoint(firmware, profile, source, directory):
        assert source == ready
        raise ValueError("reached saved hub")

    monkeypatch.setattr(forms, "restored", reached_ready_checkpoint)
    args = SimpleNamespace(out=tmp_path, firmware=tmp_path / "firmware.bin", smoke=False)
    assert forms.run_case(args, None, None, ready, "F0", None) == "STALLED"
    row = json.loads(result.read_bytes())
    assert row["diagnostic"] == expected
    if opened == ["/UD/HTML/F5.XHTML"]:
        assert row["prior_wrong_link"]["opens"] == opened
