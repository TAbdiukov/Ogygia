"""Bounded host-display benchmark using synthetic pixels, never guest UI claims."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from w5200.display import Display, PygameUI, decode_framebuffer


def measure(function, iterations):
    wall_start, cpu_start = time.perf_counter(), time.process_time()
    for index in range(iterations):
        function(index)
    wall = time.perf_counter() - wall_start
    return {"iterations": iterations, "wall_seconds": wall,
            "cpu_seconds": time.process_time() - cpu_start,
            "us_per_call": wall * 1e6 / iterations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts/devices/lg-w5200/performance-ui"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    raw = bytes(4096)
    display = Display({"scale": 4, "dump_frames": False}, args.output)
    display.capture(lambda address, size: raw)
    ui = PygameUI(display)
    ui.pg.event.clear()
    try:
        results = {
            "unchanged_poll_present": measure(lambda i: (ui.poll(), ui.present()), 50000),
            "unchanged_capture": measure(lambda i: display.capture(lambda a, n: raw), 20000),
            "forced_repaint": measure(lambda i: (setattr(ui, "dirty", True), ui.present()), 1000),
            "decode": measure(lambda i: decode_framebuffer(raw), 200),
        }
    finally:
        ui.close()
    startup = Display({"scale": 4, "dump_frames": False}, args.output)
    ui = PygameUI(startup)
    try:
        results["startup_frames"] = measure(
            lambda i: (setattr(ui.splash, "frame_index", lambda: i), ui.present()), 500)
    finally:
        ui.close()
    # Alternation forces decode and the actual PNG/raw/metadata persistence path.
    # These are synthetic benchmark buffers, not rendered firmware screens.
    dump = Display({"dump_frames": True}, args.output / "synthetic-dumps")
    alternate = [bytes(4096), bytes([255]) * 4096]
    results["changed_capture_with_dump"] = measure(
        lambda i: dump.capture(lambda a, n: alternate[i % 2]), 100)
    results["video_driver"] = "dummy"
    results["source"] = "Synthetic uniform bitplanes; no firmware executed"
    text = json.dumps(results, indent=2)
    (args.output / "ui-benchmark.json").write_text(text, encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
