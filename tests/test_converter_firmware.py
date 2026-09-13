"""Converter digit entry through the original GUI and an external runtime image."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_original_converter_all_digits_and_repeated_editing(tmp_path):
    firmware = os.environ.get("W5200_FIRMWARE")
    if not firmware:
        pytest.skip("Set W5200_FIRMWARE to an external runtime firmware image")
    output = tmp_path / "converter"
    output.mkdir()
    with (output / "process.txt").open("w", encoding="utf-8") as log:
        completed = subprocess.run(
            [sys.executable, str(ROOT / "scripts/validate_converter_ui.py"), firmware,
             "--output", str(output)], cwd=ROOT, stdout=log,
            stderr=subprocess.STDOUT, timeout=90)
    result = json.loads((output / "validation.json").read_text(encoding="utf-8"))
    assert completed.returncode == 0, result
    assert result["error"] is None
    assert result["reason"] == "converter_sequence_completed"
    assert result["thumb_bx_pc_branches"] > 0
    assert result["callbacks"]["completed_key_callbacks"] == 2 * result["expected_steps"]
    digits = [step for step in result["steps"] if step["kind"] == "digit"]
    assert digits[0]["digit"] == "8" and digits[0]["key"] == "KP2"
    assert set(step["digit"] for step in digits) == set("0123456789")
    assert all(step["changed"] for step in digits if step["digit"] != "0")
    assert len([step for step in digits if step["digit"] == "8"]) == 3
    assert all(step["compatibility_branches_after"] > step["compatibility_branches_before"]
               for step in digits if step["digit"] != "0")
    by_name = {step["name"]: step for step in result["steps"]}
    assert by_name["erase_repeat_second"]["digest_after"] == by_name["digit_8"]["digest_after"]
    assert by_name["erase_repeat_first"]["digest_after"] == by_name["converter_5"]["digest_after"]
    assert all(step["changed"] for step in result["steps"] if step["kind"] == "erase")
    assert not result["audio"]["errors"]
    assert result["milestones"]["frame_after_key"]
    assert (output / "final.png").is_file()
    assert (output / "final.raw").stat().st_size == 4096
