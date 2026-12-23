import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts.ot756_campaign import openwave_forms as forms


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
