import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts.ot756_campaign import openwave_forms as forms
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


def test_focus_waits_for_browser_before_sending_the_next_contact():
    probe = forms.FormRun.__new__(forms.FormRun)
    selected = 0
    contacts = []
    probe.document_tags = lambda: (selected, [])
    probe.press = contacts.append

    def wait_for_move(stage, ready, *, sample, epochs):
        nonlocal selected
        assert ready() is None
        assert len(contacts) == selected // 5 + 1
        selected += 5
        return ready()

    probe.wait = wait_for_move
    probe.focus_index(10)
    assert contacts == ["down", "down"]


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
