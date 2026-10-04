"""Measure actual firmware presentation through the default CLI window path.

SDL events carry physical scancodes. The script uses SDL's dummy video driver;
this validates the host event/render path, not a person pressing a hardware key.
The firmware image always remains a required external runtime argument.
"""
import argparse
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import statistics
import sys
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from w5200 import cli


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts/devices/lg-w5200/performance-window"))
    parser.add_argument("--deadline", type=float, default=45)
    parser.add_argument("--deterministic", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    cpu_started = time.process_time()
    observed = {"frames_presented": [], "lcd_flushes": [], "key_transitions": [],
                "gui_receives": [], "poll_times": [], "driver": "dummy",
                "event_source": "Injected SDL physical Numpad7 scancode, not a human keyboard action"}
    machine_ref = []
    RealMachine, RealTrace, RealUI = cli.Machine, cli.Trace, cli.PygameUI

    def seconds():
        return time.perf_counter() - started

    def create_machine(*positional, **keywords):
        machine = RealMachine(*positional, **keywords)
        machine_ref.append(machine)
        return machine

    class TimedTrace(RealTrace):
        def __call__(self, category, event, **fields):
            if category == "lcd" and event == "frame":
                observed["lcd_flushes"].append({"seconds": seconds(), **fields})
            elif category == "key" and event == "host_transition":
                observed["key_transitions"].append({"seconds": seconds(), **fields})
            elif category == "key" and event == "gui_received_key":
                observed["gui_receives"].append({"seconds": seconds(), **fields})
            return super().__call__(category, event, **fields)

    class MeasuredUI(RealUI):
        def __init__(self, *positional, **keywords):
            self.last_main_digest = None
            self.posted_down = False
            self.posted_up = False
            self.stop_posted = False
            super().__init__(*positional, **keywords)

        def poll(self):
            now = seconds()
            observed["poll_times"].append(now)
            machine = machine_ref[0]
            if "first_nonblank_presented_s" in observed and not self.posted_down:
                self.pg.event.post(self.pg.event.Event(self.pg.KEYDOWN,
                    scancode=self.pg.KSCAN_KP7, key=self.pg.K_z, unicode="9", repeat=False))
                observed["key_down_posted_s"] = seconds()
                self.posted_down = True
            if machine.milestones.get("key_received") and not self.posted_up:
                self.pg.event.post(self.pg.event.Event(self.pg.KEYUP,
                    scancode=self.pg.KSCAN_KP7, key=self.pg.K_z))
                observed["key_up_posted_s"] = seconds()
                self.posted_up = True
            complete = ("response_presented_s" in observed and machine.callbacks.completed_keys >= 2
                        and now - observed["key_down_posted_s"] >= 1.0)
            if (complete or now >= args.deadline) and not self.stop_posted:
                observed["stop_reason"] = "key response presented and both callbacks completed" if complete else "wall deadline"
                observed["window_closed_s"] = seconds()
                self.pg.image.save(self.screen, str(args.output / "host-settled.png"))
                observed["settled_digest"] = self.display.frames.get("main").digest if self.display.frames.get("main") else None
                self.pg.event.post(self.pg.event.Event(self.pg.QUIT))
                self.stop_posted = True
            return super().poll()

        def present(self):
            super().present()
            frame = self.display.frames.get("main")
            if frame is None or frame.digest == self.last_main_digest:
                return
            self.last_main_digest = frame.digest
            now = seconds()
            observed["frames_presented"].append({"seconds": now, "digest": frame.digest,
                                                 "number": frame.number})
            if any(frame.raw) and "first_nonblank_presented_s" not in observed:
                observed["first_nonblank_presented_s"] = now
                observed["before_key_digest"] = frame.digest
                self.pg.image.save(self.screen, str(args.output / "host-before-key.png"))
            if (machine_ref[0].milestones.get("frame_after_key")
                    and frame.digest != observed.get("before_key_digest")
                    and "response_presented_s" not in observed):
                observed["response_presented_s"] = now
                self.pg.image.save(self.screen, str(args.output / "host-after-key.png"))

    cli.Machine, cli.Trace, cli.PygameUI = create_machine, TimedTrace, MeasuredUI
    # Deliberately omit --headless and --realtime: verify the real window default.
    arguments = [str(args.firmware), "--fresh-nvram", "--nvram", str(args.output / "phone.nv"),
                 "--max-quanta", "5000", "--output", str(args.output)]
    if args.deterministic:
        arguments.append("--deterministic")
    observed["cli_arguments"] = arguments
    try:
        with (args.output / "console.log").open("w", encoding="utf8") as console, redirect_stdout(console):
            observed["cli_status"] = cli.main(arguments)
    finally:
        cli.Machine, cli.Trace, cli.PygameUI = RealMachine, RealTrace, RealUI
    observed["total_wall_seconds"] = seconds()
    observed["total_process_cpu_seconds"] = time.process_time() - cpu_started
    if machine_ref:
        machine = machine_ref[0]
        observed["timing_mode"] = machine.timing_mode
        observed["host_clock"] = machine.host_clock.snapshot() if machine.host_clock else None
        observed["native_hooks"] = machine.cpu.native_hooks.snapshot()
        observed["milestones"] = machine.milestones
        observed["callbacks"] = machine.callbacks.snapshot()
        observed["quanta"] = machine.quanta
        observed["virtual_ticks"] = machine.virtual_ticks
        observed["sim_inserted"] = machine.sim.card.inserted
    if "response_presented_s" in observed:
        observed["key_to_presented_frame_seconds"] = observed["response_presented_s"] - observed["key_down_posted_s"]
    if observed["gui_receives"]:
        observed["key_to_gui_received_seconds"] = observed["gui_receives"][0]["seconds"] - observed["key_down_posted_s"]
    if observed.get("settled_digest") and observed.get("key_down_posted_s") is not None:
        final_frame = next(row for row in reversed(observed["frames_presented"])
                           if row["digest"] == observed["settled_digest"])
        observed["settled_frame_presented_s"] = final_frame["seconds"]
        observed["key_to_settled_frame_seconds"] = final_frame["seconds"] - observed["key_down_posted_s"]
    polls = observed.pop("poll_times")
    gaps = [b - a for a, b in zip(polls, polls[1:])]
    observed["poll_gaps"] = {"count": len(gaps), "maximum_seconds": max(gaps, default=0),
                              "median_seconds": statistics.median(gaps) if gaps else 0,
                              "p95_seconds": statistics.quantiles(gaps, n=20)[18] if len(gaps) >= 2 else 0}
    capture_delays = []
    for frame in observed["frames_presented"]:
        flush = next(row for row in observed["lcd_flushes"]
                     if row["display"] == "main" and row["digest"] == frame["digest"] and row["changed"])
        capture_delays.append(frame["seconds"] - flush["seconds"])
    observed["flush_to_presentation_seconds"] = capture_delays
    expected_mode = "deterministic" if args.deterministic else "realtime"
    observed["validation_passed"] = bool(observed.get("timing_mode") == expected_mode
        and not observed.get("sim_inserted") and observed.get("response_presented_s") is not None
        and observed.get("callbacks", {}).get("completed_key_callbacks", 0) == 2
        and observed.get("milestones", {}).get("frame_after_key")
        and observed.get("cli_status") == 0)
    (args.output / "window-benchmark.json").write_text(json.dumps(observed, indent=2), encoding="utf8")
    print(json.dumps({key: value for key, value in observed.items()
                      if key not in {"milestones", "callbacks", "lcd_flushes"}}, indent=2))
    return 0 if observed["validation_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
