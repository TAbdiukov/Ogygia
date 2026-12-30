"""Measure original Corsair/Stone Axe gameplay with an external W5200 image.

Headless key transitions use the production keypad mapping. Read-only hooks observe
native game state, timer requests, updates, and LCD flushes. Firmware and guest
state are never patched. --tick-hz is an explicit diagnostic clock override;
the emulator's default remains unchanged. See docs/devices/lg-w5200/game-timing.md.
"""
import argparse
import cProfile
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from unicorn import UC_HOOK_CODE
from w5200.config import load_config
from w5200.timing import normalize_tick_hz
from w5200.input import PhysicalKeyMap, scancode_names
from w5200.machine import Machine
from w5200.trace import Trace

GAMES = {
    "corsair": dict(id=3, key="Numpad9", phase_address=0x080165AA, active_phase=4,
                    stage_address=0x080165AB, speed_table=0x0142822C, confirms=3),
    "stone-axe": dict(id=1, key="Numpad4", phase_address=0x08016548, active_phase=2,
                      stage_address=0x0801654B, speed_table=0x0141A180, confirms=2),
}


def median_interval(rows):
    return (statistics.median(b["seconds"] - a["seconds"]
                             for a, b in zip(rows, rows[1:])) if len(rows) > 1 else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--game", choices=GAMES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--nvram", type=Path, help="Copy this input; otherwise start fresh")
    parser.add_argument("--seconds", type=float, default=15, help="Active gameplay sample length")
    parser.add_argument("--startup-budget", type=float, default=100)
    parser.add_argument("--tick-hz", type=normalize_tick_hz, default=None,
                        help="Diagnostic override; otherwise use the production clock")
    parser.add_argument("--quantum", type=int, help="Override both CPU slice bounds for comparison")
    parser.add_argument("--separate-code-hooks", action="store_true",
                        help="Use separate Unicorn code hooks for comparison")
    parser.add_argument("--no-dump", action="store_true", help="Disable routine numbered frame dumps")
    parser.add_argument("--profile", action="store_true", help="Profile the sample (adds overhead)")
    args = parser.parse_args()
    if min(args.seconds, args.startup_budget) <= 0 or (args.quantum is not None and args.quantum <= 0):
        parser.error("Durations, clock frequency, and quantum must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    state_path = args.output / "w5200.nv"
    if args.nvram:
        if args.nvram.resolve() == state_path.resolve():
            parser.error("--nvram must be separate from the output state file")
        shutil.copy2(args.nvram, state_path)
    config = load_config()
    config["sim"]["inserted"] = True
    config["audio"]["playback"] = False
    config["nvram"].update(path=str(state_path), fresh=not bool(args.nvram))
    if args.tick_hz is not None:
        config["timer"]["tick_hz"] = args.tick_hz
    if args.quantum is not None:
        config["scheduler"].update(quantum=args.quantum, realtime_quantum=args.quantum)
    config["display"]["dump_frames"] = not args.no_dump
    trace = Trace(args.output, "key,lcd")
    machine = Machine(args.firmware, config, trace, sparse_code_hooks=not args.separate_code_hooks)
    keymap = PhysicalKeyMap(config["input"])
    scans = scancode_names()
    game = GAMES[args.game]
    start = time.perf_counter()
    events, frames, steps, quantum_ms = [], [], [], []
    hook_handles = []
    sample_start = sample_cpu = sample_end = sample_cpu_end = None
    profile = None
    reason, error = "startup_budget", None
    release = pending = ready_at = None
    keys = ["F1", "Numpad1", "Numpad8", game["key"], "Numpad7"] + ["Enter"] * game["confirms"]

    def phase():
        return machine.read(game["phase_address"], 1)[0]

    def row(event, **fields):
        return dict(event=event, seconds=time.perf_counter() - start,
                    ticks=machine.virtual_ticks, native_ticks=machine.u32(0x08007784),
                    quanta=machine.quanta, game_id=machine.u32(0x08016154),
                    generic_state=machine.u32(0x08016158), phase=phase(), **fields)

    def observe(uc, address, size, unused):
        offset = address - machine.code_base
        registers = [machine.cpu.reg(i) for i in range(3)]
        if offset == 0x288A8:
            pointer = registers[0]
            if not 0x08152A48 <= pointer <= 0x08152A68:
                return
            events.append(row("timer_start", slot=(pointer - 0x08152A48) // 16,
                              duration_ticks=machine.u32(pointer),
                              caller=machine.cpu.reg(14)))
        elif offset == 0x1E0C8C:
            events.append(row("timer_request", slot=registers[0],
                              delay=registers[1], repeat=registers[2]))
        else:
            events.append(row("engine", kind=registers[0], argument=registers[1]))

    for offset in (0x288A8, 0x1E0C8C, 0x1E19F8):
        target = machine.code_base + offset
        hook_handles.append(machine.uc.hook_add(UC_HOOK_CODE, observe, begin=target, end=target))
    original_flush = machine.lcd_flush

    def flush(secondary, address):
        before = time.perf_counter()
        changed_before = machine.display.changed["main"]
        original_flush(secondary, address)
        if not secondary:
            frame = machine.display.frames["main"]
            frames.append(row("frame", number=machine.display.counts["main"],
                              changed=machine.display.changed["main"] != changed_before,
                              digest=frame.digest, capture_ms=(time.perf_counter() - before) * 1000))

    machine.lcd_flush = flush

    def capture(name):
        frame = machine.display.frames["main"]
        frame.image.save(args.output / (name + ".png"))
        (args.output / (name + ".raw")).write_bytes(frame.raw)
        return frame.digest

    try:
        while True:
            before = time.perf_counter()
            machine.run(1, realtime=True)
            quantum_ms.append((time.perf_counter() - before) * 1000)
            now = time.perf_counter() - start
            if sample_start is not None:
                if now - sample_start >= args.seconds:
                    reason = "sample_completed"
                    break
                if phase() != game["active_phase"]:
                    reason = "left_active_gameplay"
                    break
                continue
            if now >= args.startup_budget:
                raise RuntimeError("Original game did not reach active gameplay within the startup budget")
            if release and now >= release[1]:
                machine.queue_key(*keymap.transition(release[0], 0))
                release = None
            if ready_at is None:
                if (machine.sim.firmware_ready and machine.network.registered
                        and machine.milestones.get("nonblank_frame")
                        and machine.u32(0x08131F20) == 0):
                    ready_at = now + 2.5
                continue
            if now < ready_at or release:
                continue
            if pending:
                if now < pending["seconds"] + 1.3 or machine.callbacks.completed_keys < pending["callbacks"] + 2:
                    continue
                pending.update(after_seconds=now, digest=capture(f"{len(steps)+1:02d}-{pending['key']}"))
                steps.append(pending)
                print("GAME_STEP", json.dumps(pending), flush=True)
                pending = None
            if len(steps) == len(keys):
                if (machine.u32(0x08016154) != game["id"]
                        or machine.u32(0x08016158) != 1 or phase() != game["active_phase"]):
                    continue
                capture("gameplay-start")
                sample_start, sample_cpu = time.perf_counter() - start, time.process_time()
                if args.profile:
                    profile = cProfile.Profile()
                    profile.enable()
                print("GAME_SAMPLE", args.game, "active phase", phase(), flush=True)
                continue
            key = keys[len(steps)]
            scan = scans[key]
            code = keymap.by_scancode[scan].firmware_code
            descriptor = machine.u32(0x08141A48 + 8 * code)
            if not descriptor or machine.read(descriptor, 2) != code.to_bytes(2, "little"):
                continue
            machine.queue_key(*keymap.transition(scan, 1))
            pending = dict(key=key, seconds=now, callbacks=machine.callbacks.completed_keys)
            release = (scan, now + 0.1)
    except Exception as exc:
        reason, error = "diagnostic", str(exc)
    finally:
        sample_end, sample_cpu_end = time.perf_counter() - start, time.process_time()
        if profile:
            profile.disable()
            profile.dump_stats(str(args.output / "profile.pstats"))
        if "main" in machine.display.frames:
            capture("final")
        for handle in hook_handles:
            machine.uc.hook_del(handle)
        duration = sample_end - sample_start if sample_start is not None else 0
        sample_frames = [r for r in frames if sample_start is not None and r["seconds"] >= sample_start]
        updates = [r for r in events if sample_start is not None and r["seconds"] >= sample_start
                   and r["event"] == "engine" and r["kind"] == 1 and r["argument"] == 0]
        stage = machine.read(game["stage_address"], 1)[0]
        stage_delays = [machine.u32(game["speed_table"] + 4*i) for i in range(10)]
        metrics = dict(seconds=duration, cpu_seconds=sample_cpu_end - sample_cpu if sample_cpu is not None else None,
                       lcd_flushes=len(sample_frames), changed_frames=sum(r["changed"] for r in sample_frames),
                       updates=len(updates), fps=len(sample_frames)/duration if duration else None,
                       changed_fps=sum(r["changed"] for r in sample_frames)/duration if duration else None,
                       median_update_interval=median_interval(updates),
                       median_capture_ms=statistics.median(r["capture_ms"] for r in sample_frames) if sample_frames else None)
        result = dict(reason=reason, error=error, game=args.game, config=config,
                      firmware_sha256=hashlib.sha256(args.firmware.read_bytes()).hexdigest(),
                      nvram_input_sha256=hashlib.sha256(args.nvram.read_bytes()).hexdigest() if args.nvram else None,
                      stage=stage, stage_delays=stage_delays, metrics=metrics,
                      sample_start=sample_start, sample_end=sample_end, profiled=bool(profile),
                      steps=steps, events=events, frames=frames, quantum_ms=quantum_ms,
                      host_clock=machine.host_clock.snapshot(), callbacks=machine.callbacks.snapshot(),
                      native_hooks=machine.cpu.native_hooks.snapshot(), milestones=machine.milestones,
                      input="headless mapped key transitions; original game ID and active phase verified")
        (args.output / "benchmark.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        machine.audio.close()
        trace.close()
        print("GAME_RESULT", json.dumps(dict(reason=reason, error=error, metrics=metrics)), flush=True)
    return 0 if error is None and len(updates) >= 5 and metrics["changed_frames"] >= 5 else 1


if __name__ == "__main__":
    raise SystemExit(main())
