"""Original Names/Search/back regression through default SDL controls."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from unicorn import UC_HOOK_CODE
from w5200.config import load_config
from w5200.display import PygameUI
from w5200.machine import Machine
from w5200.trace import Trace


class InputTrace(Trace):
    def __init__(self, output):
        super().__init__(output)
        self.gui_keys = []

    def __call__(self, category, event, **fields):
        message = fields.get("message", {})
        if (category == "queue" and event == "native_receive_complete"
                and fields.get("task") == 64 and message.get("event") == 0x1A01):
            payload = bytes.fromhex(message["payload_prefix"])
            self.gui_keys.append(dict(code=int.from_bytes(payload[:2], "little"),
                                      action=payload[2], payload=payload[:3].hex()))
        super().__call__(category, event, **fields)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--nvram", type=Path)
    parser.add_argument("--open-delay", type=int, default=50, help="Idle ticks before opening Names")
    parser.add_argument("--hot-insert", action="store_true", help="Insert SIM using host F9 after boot")
    parser.add_argument("--seconds", type=float, default=75)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    config = load_config()
    config["sim"]["inserted"] = not args.hot_insert
    config["audio"]["playback"] = False
    state = args.output / "w5200.nv"
    source_hash = None
    if args.nvram:
        if args.nvram.resolve() == state.resolve():
            raise ValueError("The source NVRAM must differ from the isolated output")
        source_hash = sha256(args.nvram.read_bytes()).hexdigest()
        shutil.copy2(args.nvram, state)
    config["nvram"].update(path=str(state), fresh=not bool(args.nvram))
    trace = InputTrace(args.output)
    machine = Machine(args.firmware, config, trace)
    ui = PygameUI(machine.display, config["input"], config)
    # F11 is the physical LG right softkey; F3 cycles the host save-state slot.
    sequence = [("names_virtual", "Soft2"), ("search", "RETURN"),
                ("back_search", "F11"), ("close_names", "Soft2"),
                ("names_physical", "F11"), ("search_again", "RETURN"),
                ("back_search_virtual", "Soft2"), ("close_names_physical", "F11"),
                ("reopen_virtual", "Soft2")]
    steps = []
    pending = release = ready = None
    idle_ready = None
    inserted = not args.hot_insert
    memo_entries = []
    menu_requests = []
    idle_renders = []
    started = time.monotonic()
    error = None
    reason = "wall_budget"

    def graph_call(uc, address, size, user):
        target, parent, length, data = (machine.cpu.reg(i) for i in range(4))
        if target == 0x011DD18D and length == 20:
            menu_requests.append(dict(target=target, root=machine.u32(data), tick=machine.virtual_ticks))

    def voice_memo(uc, address, size, user):
        memo_entries.append(address)

    def idle_render(uc, address, size, user):
        # Original sub_1330D8 prepares the home screen then calls
        # sub_1342C0(1). Its key map can already exist during WELCOME.
        if machine.cpu.reg(0) == 1:
            idle_renders.append(dict(tick=machine.virtual_ticks,
                                     frame_before=machine.display.counts['main']))

    def right_semantic():
        descriptor = machine.u32(0x08141A48 + 8 * 21)
        if not descriptor or machine.read(descriptor, 2) != b'\x15\x00':
            return None
        return int.from_bytes(machine.read(descriptor + 2, 2), 'little')

    hooks = [machine.uc.hook_add(UC_HOOK_CODE, graph_call, begin=0x01142E54, end=0x01142E54),
             machine.uc.hook_add(UC_HOOK_CODE, voice_memo, begin=0x011F3D58, end=0x011F3D58),
             machine.uc.hook_add(UC_HOOK_CODE, idle_render,
                                 begin=machine.code_base + 0x1342C0,
                                 end=machine.code_base + 0x1342C0)]

    def capture(name):
        frame = machine.display.frames["main"]
        frame.image.save(args.output / (name + ".png"))
        (args.output / (name + ".raw")).write_bytes(frame.raw)
        return frame.digest

    def post(key, down):
        if key == "Soft2":
            rect = next(rect for rect, name, label in ui.buttons if name == "Soft2")
            ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONDOWN if down else ui.pg.MOUSEBUTTONUP,
                                             button=1, pos=rect.center))
        else:
            ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN if down else ui.pg.KEYUP,
                scancode=getattr(ui.pg, "KSCAN_" + key), key=ui.pg.K_z, unicode="z" if down else ""))

    try:
        while time.monotonic() - started < args.seconds:
            machine.run(1, ui=ui, realtime=True)
            if release and machine.virtual_ticks >= release[1]:
                post(release[0], False)
                release = None
            if not inserted:
                if machine.milestones.get("nonblank_frame") and machine.u32(0x08131F20) == 0:
                    post("F9", True)
                    release = ("F9", machine.virtual_ticks + 10)
                    inserted = True
                continue
            if ready is None:
                rendered = [row for row in idle_renders if 'main' in machine.display.frames
                            and machine.display.frames['main'].number > row['frame_before']]
                if (machine.sim.firmware_ready and machine.network.registered
                        and machine.u32(0x08131F20) == 0 and rendered
                        and machine.read(0x081320E4, 1) == b'\x01'
                        and right_semantic() == 0x218F):
                    idle_ready = dict(rendered[-1], observed_tick=machine.virtual_ticks,
                                      frame=machine.display.frames['main'].number,
                                      digest=machine.display.frames['main'].digest)
                    ready = machine.virtual_ticks + args.open_delay
                continue
            if machine.virtual_ticks < ready or release:
                continue
            if pending:
                if (machine.virtual_ticks < pending["tick"] + 100
                        or machine.callbacks.completed_keys < pending["callbacks_before"] + 2
                        or machine.display.frames["main"].digest == pending["digest_before"]):
                    continue
                expected_semantic = 0x218F if pending['name'].startswith('close_') else 0x2186
                if right_semantic() != expected_semantic:
                    continue
                new_menus = menu_requests[pending['menus_before']:]
                if pending['name'].startswith(('names_', 'reopen_')):
                    if not new_menus:
                        continue
                    assert len(new_menus) == 1 and new_menus[0]['root'] == 0x0800B35C, new_menus
                else:
                    assert not new_menus, ('Unexpected Names menu creation', pending, new_menus)
                pending['right_semantic_after'] = right_semantic()
                pending['menus_after'] = len(menu_requests)
                pending["digest_after"] = capture(f"{len(steps)+1:02d}-" + pending["name"])
                pending["callbacks_after"] = machine.callbacks.completed_keys
                steps.append(pending)
                print("NAMES_STEP", json.dumps(pending), flush=True)
                assert pending["callbacks_after"] == pending["callbacks_before"] + 2
                assert pending["digest_after"] != pending["digest_before"], pending
                pending = None
            if len(steps) == len(sequence):
                names = {row["name"]: row["digest_after"] for row in steps}
                assert names["names_virtual"] == names["names_physical"] == names["reopen_virtual"]
                assert names["back_search"] == names["back_search_virtual"] == names["names_virtual"]
                assert names["search"] == names["search_again"]
                expected = [dict(code=24 if key == "RETURN" else 21, action=action)
                            for name, key in sequence for action in (1, 0)]
                actual = [dict(code=row["code"], action=row["action"]) for row in trace.gui_keys]
                assert actual == expected, actual
                assert not memo_entries, "The Names path entered VoiceMemo"
                assert sum(row["root"] == 0x0800B35C for row in menu_requests) >= 3, menu_requests
                reason = "names_sequence_completed"
                break
            name, key = sequence[len(steps)]
            expected_semantic = 0x218F if name.startswith(('names_', 'reopen_')) else 0x2186
            if right_semantic() != expected_semantic:
                continue
            code = 24 if key == "RETURN" else 21
            descriptor = machine.u32(0x08141A48 + 8 * code)
            # A graph can flush its frame before installing its input map.
            # Wait for the original mapping, especially after hot SIM startup.
            if not descriptor or machine.read(descriptor, 2) != code.to_bytes(2, "little"):
                continue
            if not steps:
                if machine.read(descriptor + 2, 2) != bytes.fromhex("8f21"):
                    continue
                capture("00-idle")
            pending = dict(name=name, key=key, tick=machine.virtual_ticks,
                           menus_before=len(menu_requests), right_semantic_before=right_semantic(),
                           callbacks_before=machine.callbacks.completed_keys,
                           digest_before=machine.display.frames["main"].digest)
            post(key, True)
            release = (key, machine.virtual_ticks + 10)
    except Exception as exc:
        error = str(exc)
        reason = "diagnostic"
    finally:
        if "main" in machine.display.frames:
            capture("final")
        ui.pg.image.save(ui.screen, str(args.output / "window.png"))
        machine.audio.close()
        machine.flash.save()
        machine.snapshot(reason)
        for hook in hooks:
            machine.uc.hook_del(hook)
        ui.close()
        trace.close()
        source_preserved = args.nvram is None or sha256(args.nvram.read_bytes()).hexdigest() == source_hash
        if not source_preserved:
            error = "Source NVRAM changed"
            reason = "diagnostic"
        result = dict(reason=reason, error=error, steps=steps, pending=pending,
                      expected_steps=len(sequence), gui_keys=trace.gui_keys,
                      voice_memo_entries=memo_entries, menu_requests=menu_requests,
                      idle_ready=idle_ready, idle_renders=idle_renders,
                      callbacks=machine.callbacks.snapshot(), sim=machine.sim.snapshot(),
                      milestones=machine.milestones, audio=machine.audio.snapshot(),
                      source_nvram_preserved=source_preserved, hot_insert=args.hot_insert,
                      open_delay=args.open_delay, quanta=machine.quanta, ticks=machine.virtual_ticks,
                      wall_seconds=time.monotonic()-started)
        (args.output / "validation.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print("NAMES_RESULT", json.dumps({key: result[key] for key in
              ("reason", "error", "quanta", "ticks", "wall_seconds")}), flush=True)
    return 0 if reason == "names_sequence_completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
