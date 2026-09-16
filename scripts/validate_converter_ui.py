"""Bounded original-firmware Converter regression through normal SDL keys.

The firmware is always an external runtime input. Every invocation uses fresh,
isolated NVRAM and captures the original LCD after each editor operation.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from w5200.config import load_config
from w5200.display import PygameUI
from w5200.machine import Machine
from w5200.trace import Trace
from ui_validation_probe import NativeIdleProbe
from validate_language_ui import NativeMenuProbe

# Original main menu and the seven enabled children of Fun root 0x0800B1CC.
MENU_COUNTS = {"menu": 8, "fun_7": 7}

PHONE_SCANCODES = {
    "0": "KP0", "1": "KP7", "2": "KP8", "3": "KP9", "4": "KP4",
    "5": "KP5", "6": "KP6", "7": "KP1", "8": "KP2", "9": "KP3",
}


def converter_steps():
    steps = [
        {"name": "menu", "key": "F1", "kind": "menu"},
        {"name": "fun_7", "key": "KP1", "kind": "menu"},
        {"name": "converter_5", "key": "KP5", "kind": "menu"},
    ]

    def digit(value, suffix=""):
        steps.append({"name": "digit_" + value + suffix,
                      "key": PHONE_SCANCODES[value], "kind": "digit",
                      "digit": value, "expect_change": value != "0"})

    def erase(name):
        steps.append({"name": name, "key": "BACKSPACE", "kind": "erase",
                      "expect_change": True})

    # Exercise the reported crash first. Clear single digits before trying the
    # next one, so an editor length limit cannot silently ignore later digits.
    digit("8")
    erase("erase_8")
    digit("0")  # The initial 0.00 display may remain unchanged for zero.
    for value in "12345679":
        digit(value)
        erase("erase_" + value)
    digit("8", "_repeat_first")
    digit("8", "_repeat_second")
    erase("erase_repeat_second")
    erase("erase_repeat_first")
    return steps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=75)
    args = parser.parse_args()
    config = load_config()
    config["sim"]["inserted"] = True
    config["audio"]["playback"] = False
    args.output.mkdir(parents=True, exist_ok=True)
    config["nvram"].update(path=str(args.output / "phone.nv"), fresh=True)
    trace = Trace(args.output)
    machine = Machine(args.firmware, config, trace)
    idle = NativeIdleProbe(machine)
    menu = NativeMenuProbe(machine)
    ui = PygameUI(machine.display, config["input"], config)
    sequence = converter_steps()
    started = time.monotonic()
    ready_tick = None
    idle_ready = None
    pending = None
    release = None
    steps = []
    error = None
    reason = "wall_budget"

    def capture(name):
        frame = machine.display.frames["main"]
        frame.image.save(args.output / (name + ".png"))
        (args.output / (name + ".raw")).write_bytes(frame.raw)
        return frame.digest

    try:
        while time.monotonic() - started < args.seconds:
            machine.run(1, ui=ui, realtime=True)
            if release and machine.virtual_ticks >= release[1]:
                ui.pg.event.post(ui.pg.event.Event(
                    ui.pg.KEYUP, scancode=release[0], key=ui.pg.K_z, unicode=""))
                release = None
            if ready_tick is None:
                idle_ready = idle.ready()
                if idle_ready is not None:
                    ready_tick = machine.virtual_ticks
                continue
            if machine.virtual_ticks < ready_tick or release:
                continue
            if pending is not None:
                # Preserve the original human-paced one-second pause when the
                # emulated timer frequency changes. Callback completion alone
                # does not mean the firmware menu is ready for another key.
                if (time.monotonic() < pending["posted_at"] + 1.0
                        or machine.callbacks.completed_keys < pending["callbacks_before"] + 2):
                    continue
                if pending["name"] in MENU_COUNTS:
                    rendered = menu.ready_after(pending["render_before"], MENU_COUNTS[pending["name"]])
                    if rendered is None:
                        continue
                    pending["menu_after"] = rendered
                if pending.get("expect_change", True) and (
                        machine.display.counts["main"] <= pending["frame_before"]
                        or machine.display.frames["main"].digest == pending["digest_before"]):
                    # A returned key callback need not have reached the GUI's
                    # destination render yet. Preserve the frame assertion,
                    # bounded by the existing overall wall budget.
                    continue
                pending["digest_after"] = capture(
                    f"{len(steps) + 1:02d}-" + pending["name"])
                pending["callbacks_after"] = machine.callbacks.completed_keys
                pending["changed"] = pending["digest_after"] != pending["digest_before"]
                pending["compatibility_branches_after"] = getattr(
                    machine.cpu, "thumb_bx_pc_branches", 0)
                steps.append(pending)
                print("CONVERTER_STEP", json.dumps(pending), flush=True)
                assert pending["callbacks_after"] == pending["callbacks_before"] + 2, (
                    "Original key down/up callbacks did not complete exactly once", pending)
                if pending.get("expect_change", True):
                    assert pending["changed"], ("Original LCD did not change after input", pending)
                pending = None
            if len(steps) == len(sequence):
                assert machine.callbacks.completed_keys == 2 * len(sequence)
                assert getattr(machine.cpu, "thumb_bx_pc_branches", 0) > 0, (
                    "The original mixed-state conversion thunk was not exercised")
                assert {step["digit"] for step in steps if step["kind"] == "digit"} == set("0123456789")
                by_name = {step["name"]: step for step in steps}
                initial = by_name["converter_5"]["digest_after"]
                eight = by_name["digit_8"]["digest_after"]
                assert by_name["digit_8_repeat_first"]["digest_after"] == eight
                assert by_name["erase_repeat_second"]["digest_after"] == eight
                assert by_name["erase_repeat_first"]["digest_after"] == initial
                reason = "converter_sequence_completed"
                break
            if not steps:
                capture("00-idle")
            pending = dict(sequence[len(steps)], tick=machine.virtual_ticks,
                           posted_at=time.monotonic(),
                           render_before=menu.serial, frame_before=machine.display.counts["main"],
                           digest_before=machine.display.frames["main"].digest,
                           callbacks_before=machine.callbacks.completed_keys,
                           compatibility_branches_before=getattr(machine.cpu, "thumb_bx_pc_branches", 0))
            scan = getattr(ui.pg, "KSCAN_" + pending["key"])
            # Contradictory symbols prove physical mapping is used as in normal
            # window input; this does not inject characters into the firmware.
            ui.pg.event.post(ui.pg.event.Event(
                ui.pg.KEYDOWN, scancode=scan, key=ui.pg.K_z, unicode="z"))
            release = (scan, machine.virtual_ticks + 10)
    except Exception as exc:
        error = str(exc)
        reason = "diagnostic"
    finally:
        if "main" in machine.display.frames:
            capture("final")
        machine.audio.close()
        machine.flash.save()
        machine.snapshot(reason)
        idle.close()
        menu.close()
        ui.close()
        trace.close()
        result = dict(reason=reason, error=error, steps=steps, pending=pending,
                      expected_steps=len(sequence), quanta=machine.quanta,
                      ticks=machine.virtual_ticks,
                      thumb_bx_pc_branches=getattr(machine.cpu, "thumb_bx_pc_branches", 0),
                      last_compatibility_event=machine.cpu.last_compatibility_event,
                      milestones=machine.milestones,
                      idle_ready=idle_ready,
                      callbacks=machine.callbacks.snapshot(),
                      sim=machine.sim.snapshot(), audio=machine.audio.snapshot(),
                      wall_seconds=time.monotonic() - started)
        (args.output / "validation.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8")
        print("CONVERTER_RESULT", json.dumps({key: result[key] for key in
              ("reason", "error", "quanta", "ticks", "thumb_bx_pc_branches", "wall_seconds")}), flush=True)
    return 0 if reason == "converter_sequence_completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
