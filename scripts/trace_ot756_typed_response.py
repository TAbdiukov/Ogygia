"""Deliver a bounded response at the native OT-756 browser input boundary."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import pack
from time import perf_counter

from audit_ot756_obex_put import archive_fixture
from ot756.file_transfer import OPEN, describe_native_open
from ot756.firmware import validate_image
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.sound_inspection import _factory_sounds
from phoneemu.savestates import export_context, import_context, load_state, save_state
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR


TYPES = {"midi": "audio/midi", "gif": "image/gif", "3gp": "video/3gpp",
         "midi-control": "audio/midi", "truncated-java": "application/java-archive"}
WATCH = {
    0x03EF1B54: "response-input", 0x03F32808: "document-dispatch",
    0x03F0C4B8: "vm-value",
    0x03EC71B0: "media-handler", 0x03F5EDA8: "save-items",
    0x03E74B54: "saveas-content", 0x03E74C04: "saveas-data",
    0x03EC6FC0: "java-handler", 0x03EC7048: "java-handler-return",
    0x03F47738: "stage", 0x03F4778E: "stage-create-return", 0x03F477B4: "stage-write-return",
    0x03F47B68: "stage-validation", 0x03F46F84: "java-status",
    0x03F47A38: "java-continuation", 0x03EBBF64: "resource-create",
    0x03EBC5E8: "resource-write", 0x03EBBCC8: "resource-remove",
    0x03EBBEC0: "resource-move", OPEN: "file-open",
    0x03B2E80C: "file-write", 0x03B025BC: "java-notification",
}
INTERESTING_PATHS = ("/FILO", "/UD/JAVA", "/UD/INBOX", "/UD/PHO", "/UD/VID", "/UD/SOUND")


def response_body(case, image):
    if case == "midi-control":
        return next(row["payload"] for row in _factory_sounds(image) if row["name"].lower() == "tada.mid")
    payload = archive_fixture()
    if case == "truncated-java":
        return payload[:-22]  # Remove the ZIP end-of-central-directory record.
    return payload


def wml_input():
    url = b"http://example.test/WAPCHK.JAR"
    constants = bytes((1, 106, 4, len(url))) + url
    functions = bytes.fromhex("00 01 01 00 01 66 00 00 05 50 0a 02 04 3a")
    body = constants + functions
    return bytes((1, len(body))) + body


def run(args):
    started = perf_counter()
    firmware = Path(os.environ["OT756_FIRMWARE"])
    image = firmware.read_bytes()
    validate_image(image)
    args.out.mkdir(parents=True, exist_ok=True)
    checkpoint = args.out / "checkpoint.ppst"
    checkpoint_state = args.out / "checkpoint.json"
    snapshot = checkpoint if args.resume else args.state
    profile = OT756Profile(**json.loads(args.state.with_suffix(".json").read_text())["profile"])
    machine = load_state(OT756Machine(firmware, profile, output=args.out,
                                     nvram=args.out / "scratch.nv", sim_inserted=True,
                                     audio_config={"enabled": False}), snapshot)
    if machine.flash.path.resolve() != (args.out / "scratch.nv").resolve():
        raise RuntimeError("Restore did not retain disposable backing")
    case = args.case
    payload = response_body(case, image)
    program = wml_input()
    case_info = dict(case=case, body_bytes=len(payload), body_sha256=sha256(payload).hexdigest())
    if args.resume:
        state = json.loads(checkpoint_state.read_text())
        if state["input"] != case_info:
            raise ValueError("Checkpoint belongs to another response input")
        if state["sha256"] != sha256(checkpoint.read_bytes()).hexdigest():
            raise ValueError("Checkpoint and host cursor are from different boundaries")
    else:
        if checkpoint.exists():
            raise ValueError("Checkpoint already exists. Use --resume or a new output directory")
        sp = machine.cpu.reg(13)
        state = dict(input=case_info, sp=sp, cursor=0, entered=False, values={},
                     initial_cpu=export_context(machine.cpu.save(), machine.cpu),
                     scheduled=False, scheduled_seconds=0.0)
        machine.write(sp - 0x1000, bytes(0xF00))
        # The direct calls use the saved stack and the same interrupt mask as
        # the established response fixture. Stock scheduling is a separate run.
        machine.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr | 0xE0)
    sp = state["sp"]
    scratch = sp - 0x1000
    stop = scratch + 0xE00

    def log(**record):
        print(json.dumps(record), flush=True)

    def c_string(address, maximum=96):
        text = machine.memory.peek_c_string(address, maximum)
        return text.decode("ascii", "replace") if text is not None else None

    counts = Counter()
    quanta = 0
    run_started = perf_counter()
    log(event="start", **case_info, state=str(snapshot), restore_seconds=run_started - started,
        instruction_slice=10000, device_ticks=32, wall_cap_seconds=args.seconds, accelerated=False)

    def observe(uc, pc, size, _):
        if pc == stop:
            machine.pending = ("stop", "audit_return")
            uc.emu_stop()
            return
        event = WATCH[pc]
        r0, r1, r2, r3 = (machine.cpu.reg(index) for index in range(4))
        row = {}
        if pc == OPEN:
            row = describe_native_open(machine.memory, r0)
            if "path" in row and not row["path"].startswith(INTERESTING_PATHS):
                return
        elif event in ("resource-create", "resource-write", "resource-remove", "resource-move"):
            row["path"] = c_string(r0)
        if event == "document-dispatch":
            request = machine.u32(r0)
            mime, body = machine.u32(request + 56), machine.u32(request + 40)
            row.update(status=r1, mime=c_string(machine.u32(mime)) if mime else None,
                       mime_class=machine.read(request + 60, 1)[0],
                       length=machine.u32(machine.u32(body) - 4) if body else 0)
        if event == "vm-value":
            row.update(tag=machine.read(r1 + 3, 1)[0], value=machine.u32(r1 + 4))
        if event in ("stage-create-return", "stage-write-return"):
            row["result"] = r0
        if event == "java-status":
            row["code"] = r1
        if event == "resource-write":
            row["length"] = r3
        log(event=event, pc=f"{pc:08X}", lr=f"{machine.cpu.reg(14):08X}", **row)

    for pc in (*WATCH, stop):
        machine.uc.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)

    values = state["values"]
    # Each stage begins once. The saved cursor identifies an in-flight call.
    def string(data):
        machine.write(scratch + 0x500, data + b"\0")
        return (scratch + 0x500,)

    def fill(handle, data):
        address = values[handle + "_ptr"]
        machine.write(address, data)

    def deliver():
        machine.write(values["request_ptr"] + 64, pack("<H", 200))
        return (values["request"], 0, values["headers"], values["body"], 0)

    calls = [
        ("controller", 0x03EC66E8, lambda: ()),
        ("base", 0x03ED2A10, lambda: string(b"http://example.test/a.wmlsc")),
        ("function", 0x03ED2A10, lambda: string(b"f()")),
        ("program", 0x03ECBDA8, lambda: (len(program), 0)),
        ("program_ptr", 0x03ECBA74, lambda: (values["program"],)),
        ("vm_start", 0x03EF5C80, lambda: (fill("program", program) or values["controller"],
                                         values["program"], values["base"], values["function"])),
        ("vm_step", 0x03F0C048, lambda: (values["controller"],)),
        ("vm_free", 0x03F4EB58, lambda: ()),
        ("vm_finish", 0x03F4EAB8, lambda: (values["controller"], 0)),
        ("request", 0x03EF1040, lambda: (0x03392BA4,)),
        ("request_ptr", 0x03ECBA74, lambda: (values["request"],)),
        ("headers", 0x03ED3B78, lambda: ()),
        ("mime", 0x03ED2A10, lambda: string(TYPES[case].encode("ascii"))),
        ("header_added", 0x03ED35B4, lambda: (values["headers"], 23, values["mime"])),
        ("body", 0x03ECBDA8, lambda: (len(payload), 0)),
        ("body_ptr", 0x03ECBA74, lambda: (values["body"],)),
        ("delivered", 0x03EF1B54, lambda: fill("body", payload) or deliver()),
    ]

    def persist():
        candidate = checkpoint.with_name("next.ppst")
        save_state(machine, candidate)
        state["sha256"] = sha256(candidate.read_bytes()).hexdigest()
        candidate.replace(checkpoint)
        candidate_meta = checkpoint_state.with_name("next.json")
        candidate_meta.write_text(json.dumps(state), encoding="utf-8")
        candidate_meta.replace(checkpoint_state)

    def progress(event):
        elapsed = perf_counter() - run_started
        log(event=event, wall_seconds=elapsed, total_wall_seconds=perf_counter() - started,
            quanta=quanta, quanta_per_second=quanta / elapsed, cursor=state["cursor"],
            pc=f"{machine.cpu.reg(15):08X}", sample_histogram=counts.most_common(8))

    last_snapshot = run_started
    while state["cursor"] < len(calls):
        name, entry, parameters = calls[state["cursor"]]
        if not state["entered"]:
            if name == "request_ptr" and not values["request"]:
                log(event="no-native-request", **case_info)
                progress("incomplete")
                return 1
            argv = parameters()
            for register, value in enumerate(argv[:4]):
                machine.cpu.set_reg(register, value)
            for index, value in enumerate(argv[4:]):
                machine.write(sp + 4 * index, pack("<I", value))
            machine.cpu.set_reg(13, sp)
            machine.cpu.set_reg(14, stop | 1)
            machine.cpu.branch(entry | 1)
            state["entered"] = True
        result = machine.run(1, quantum=10000, device_ticks=32)
        quanta += 1
        counts[f"{machine.cpu.reg(15):08X}"] += 1
        if result == "audit_return":
            values[name] = machine.cpu.reg(0)
            state.update(cursor=state["cursor"] + 1, entered=False)
            log(event="call-return", name=name, value=values[name])
        elif result != "budget_exhausted":
            log(event="diagnostic", stop=result, call=name)
            progress("incomplete")
            return 1
        now = perf_counter()
        if now - run_started >= args.seconds:
            persist()
            progress("cap")
            return 2
        if now - last_snapshot >= args.interval:
            persist()
            progress("checkpoint")
            last_snapshot = perf_counter()
    if not state["scheduled"]:
        machine.cpu.restore(import_context(machine.cpu, state["initial_cpu"]))
        state["scheduled"] = True
        log(event="scheduler-resumed", pc=f"{machine.cpu.reg(15):08X}")
    while state["scheduled_seconds"] < 4.0:
        before = perf_counter()
        result = machine.run(1, quantum=10000, device_ticks=32)
        quanta += 1
        counts[f"{machine.cpu.reg(15):08X}"] += 1
        state["scheduled_seconds"] += perf_counter() - before
        if result != "budget_exhausted":
            log(event="diagnostic", stop=result, call="scheduler")
            progress("incomplete")
            return 1
        if perf_counter() - run_started >= args.seconds:
            persist()
            progress("cap")
            return 2
        if perf_counter() - last_snapshot >= args.interval:
            persist()
            progress("checkpoint")
            last_snapshot = perf_counter()
    persist()
    progress("complete")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("case", choices=TYPES)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--seconds", type=float, default=20)
    parser.add_argument("--interval", type=float, default=8)
    args = parser.parse_args()
    if not (0 < args.interval <= args.seconds < float("inf")):
        parser.error("Use a positive checkpoint interval within the finite wall-clock cap")
    raise SystemExit(run(args))


if __name__ == "__main__":
    main()
