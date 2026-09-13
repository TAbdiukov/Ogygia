"""Original Names navigation through the default Soft2 controls."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_original_names_search_back_and_reopen(tmp_path):
    firmware = os.environ.get("W5200_FIRMWARE")
    if not firmware:
        pytest.skip("Set W5200_FIRMWARE to an external runtime firmware image")
    output = tmp_path / "names"
    output.mkdir()
    with (output / "process.txt").open("w", encoding="utf-8") as log:
        process = subprocess.run([sys.executable, str(ROOT / "scripts/validate_names_ui.py"),
            firmware, "--output", str(output)], cwd=ROOT, stdout=log,
            stderr=subprocess.STDOUT, timeout=90)
    result = json.loads((output / "validation.json").read_text(encoding="utf-8"))
    assert process.returncode == 0, result
    assert result["reason"] == "names_sequence_completed" and result["error"] is None
    assert result["callbacks"]["completed_key_callbacks"] == 18
    assert not result["voice_memo_entries"]
    assert sum(row["root"] == 0x0800B35C for row in result["menu_requests"]) == 3
    assert [row["code"] for row in result["gui_keys"]].count(21) == 14
    assert [row["code"] for row in result["gui_keys"]].count(24) == 4
    assert result["source_nvram_preserved"]
    assert not result["audio"]["errors"]
    assert result["milestones"]["frame_after_key"]
    assert (output / "final.raw").stat().st_size == 4096
    assert (output / "final.png").is_file()
