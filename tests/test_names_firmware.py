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
    ready = result['idle_ready']
    assert ready and ready['frame'] > ready['frame_before']
    assert ready['tick'] <= ready['observed_tick'] <= result['steps'][0]['tick']
    assert result['steps'][0]['digest_before'] == ready['digest']
    for step in result['steps']:
        opening = step['name'].startswith(('names_', 'reopen_'))
        assert step['menus_after'] - step['menus_before'] == int(opening)
        assert step['right_semantic_before'] == (0x218F if opening else 0x2186)
        assert step['right_semantic_after'] == (0x218F if step['name'].startswith('close_') else 0x2186)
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
