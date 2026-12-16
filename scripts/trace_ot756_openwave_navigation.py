"""Trace native WMLBrowser.go on an initialized TH42V-3EALRU1 browser state."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

from ot756.file_transfer import OPEN, describe_native_open
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.savestates import load_state
from unicorn import UC_HOOK_CODE, UcError
from unicorn.arm_const import UC_ARM_REG_CPSR


FIRMWARE_SHA256 = "fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880"
WATCH = {
    0x03EF5AC0: "record-go", 0x03EFBC60: "navigate",
    0x03EF0614: "synchronous-resource", 0x03EF121C: "local-loader",
    0x03EF12CC: "queued-local-loader", 0x03EBC364: "read-resource-content",
    0x03EF15A4: "worker", 0x03EF1900: "local-response", 0x03E73498: "generic-fallback",
    OPEN: "open", 0x03B2E80C: "write",
    0x03F32808: "dispatch", 0x03EC71B0: "media", 0x03F32CFC: "render",
    0x03EC6F04: "jad", 0x03EC6FC0: "jar", 0x03EC7048: "jar-epilogue",
    0x03F46F84: "java-status", 0x03F4708C: "java-context-cleanup",
    0x03F47738: "java-stage", 0x03F47B68: "java-validate",
    0x03F4778E: "java-stage-create-return", 0x03F477B4: "java-stage-write-return",
    0x03F46C94: "java-suite-check", 0x03E7293C: "java-install-interface",
    0x03F47A38: "java-confirmation-callback", 0x03EBBF64: "resource-create",
    0x03EBC5E8: "resource-write", 0x03EBBCC8: "resource-delete",
    0x03C43648: "media-create", 0x03C444FE: "media-write",
    0x03C43D84: "completed-move", 0x03B025BC: "completed-file-notification",
    0x03CEEFB2: "module-send", 0x03B012AC: "java-install",
    0x03E74B54: "saveas-content", 0x03E74C04: "saveas-data",
}


def queue_navigation(m, scratch, url, invoke):
    def string_handle(value):
        m.write(scratch + 0x500, value + b"\0")
        return invoke(0x03ED2A10, scratch + 0x500)

    # Compiled WMLScript f() calls only WMLBrowser.go(url). The native
    # script completion runs the original navigation and local worker.
    raw_url = url.encode("ascii")
    functions = bytes.fromhex("00 01 01 00 01 66 00 00 05 50 0a 02 04 3a")
    body = bytes((1, 106, 4, len(raw_url))) + raw_url + functions
    if len(body) >= 128:
        raise ValueError("URL too long for the compiled fixture")
    program_bytes = bytes((1, len(body))) + body
    controller = invoke(0x03EC66E8)
    owner = invoke(0x03ECBA74, controller)
    base = string_handle(b"http://example.test/probe.wmlsc")
    function = string_handle(b"f()")
    program = invoke(0x03ECBDA8, len(program_bytes), 0)
    m.write(invoke(0x03ECBA74, program), program_bytes)
    invoke(0x03EF5C80, controller, program, base, function)
    if not (m.u32(owner + 552) and m.u32(owner + 564)):
        raise RuntimeError("Native VM did not accept WMLBrowser.go fixture")
    if m.u32(0x0339879C):
        invoke(0x03EF5E9C)
    else:
        invoke(0x03F0C048, controller)
        invoke(0x03F4EB58)
        invoke(0x03F4EAB8, controller, 0)


def trace_navigation(firmware, state, profile, directory, url, quanta, scheduled):
    # Disposable writable backing admits original staging/cleanup writes.
    m = load_state(OT756Machine(firmware, profile, output=directory,
                               nvram=directory / "scratch.nv", sim_inserted=True,
                               audio_config={"enabled": False}), state)
    if m.flash.path.resolve() != (directory / "scratch.nv").resolve():
        raise RuntimeError("Restore did not keep the disposable backing path")
    context = m.cpu.save()
    sp = m.cpu.reg(13)
    scratch = sp - 0x1000
    stop = scratch + 0xE00
    m.write(scratch, bytes(0xF00))
    # Controlled native call frame, as in the earlier WMLScript probe.
    m.uc.reg_write(UC_ARM_REG_CPSR, m.cpu.cpsr | 0xE0)
    events = []

    def c_string(address):
        text = m.memory.peek_c_string(address, 100)
        return text.decode("ascii", "replace") if text is not None else None

    def observe(uc, pc, width, _):
        if pc == stop:
            m.pending = ("stop", "trace_return")
            uc.emu_stop()
            return
        event = {"pc": f"{pc:08X}", "event": WATCH[pc], "lr": f"{m.cpu.reg(14):08X}"}
        r0, r1, r2, r3 = (m.cpu.reg(reg) for reg in range(4))
        if pc in (0x03EBBF64, 0x03EBC5E8, 0x03EBBCC8, 0x03EBC364):
            event["path"] = c_string(r0)
        if pc == OPEN:
            event.update(describe_native_open(m.memory, r0), mode=f"{r2:08X}")
        if pc == 0x03EBBF64:
            event["mime"] = c_string(r2)
        if pc == 0x03F32808:
            request = m.u32(r0)
            mime = m.u32(request + 56)
            body = m.u32(request + 40)
            event.update(status=r1, mime=c_string(m.u32(mime)) if mime else None,
                         mime_class=m.read(request + 60, 1)[0],
                         length=m.u32(m.u32(body) - 4) if body else 0)
        if pc == 0x03F46F84:
            event["status"] = r1
        if pc in (0x03F4778E, 0x03F477B4):
            event["result"] = f"{r0:08X}"
        if pc == 0x03CEEFB2:
            event.update(channels=f"{r0:08X}", message=f"{r1:04X}")
        if pc in (0x03EBC5E8, 0x03B2E80C):
            event["length"] = r3 if pc == 0x03EBC5E8 else r2
        events.append(event)

    for pc in (*WATCH, stop):
        m.uc.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)

    registry = []
    for index in range(m.read(0x032FA68C, 1)[0]):
        row = m.u32(0x032FA690 + index * 4)
        registry.append({"candidate_class": index + 30, "rom_row": f"{row - 4:08X}",
                         "mime": c_string(m.u32(row)), "flags": f"{m.u32(row + 4):04X}"})
    trace = {"url": url, "registered_mime": registry, "events": events}

    def invoke(entry, *args):
        if len(args) > 4:
            raise ValueError("Only register arguments are supported")
        for reg, arg in enumerate(args):
            m.cpu.set_reg(reg, arg)
        m.cpu.set_reg(13, sp)
        m.cpu.set_reg(14, stop | 1)
        m.cpu.branch(entry | 1)
        for _ in range(quanta):
            result = m.run(1, quantum=10000, device_ticks=32)
            if result == "trace_return":
                return m.cpu.reg(0)
            if result != "budget_exhausted":
                break
        raise RuntimeError(f"{entry:08X} stopped with {result} at PC {m.cpu.reg(15):08X}")

    try:
        queue_navigation(m, scratch, url, invoke)
        if scheduled:
            m.cpu.restore(context)
            result = m.run(quanta, quantum=10000, device_ticks=32)
            trace.update(stop=result, pc=f"{m.cpu.reg(15):08X}")
        else:
            invoke(0x03EF15A4)
    except (RuntimeError, UcError, ValueError) as error:
        trace["error"] = str(error)
    return trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path, help="Initialized browser .ppst with profile JSON beside it")
    parser.add_argument("urls", nargs="+", help="Local file: URLs, each on a fresh restored instance")
    parser.add_argument("--quanta", type=int, default=3600, help="Maximum quanta per native call")
    parser.add_argument("--scheduled", action="store_true",
                        help="Resume the snapshot CPU after queueing navigation")
    args = parser.parse_args()
    if args.quanta < 1 or any(not url.startswith("file:") for url in args.urls):
        parser.error("Supply positive quanta and local file: URLs")
    if not os.environ.get("OT756_FIRMWARE"):
        parser.error("Set OT756_FIRMWARE to the external firmware image")
    firmware = Path(os.environ["OT756_FIRMWARE"])
    if hashlib.sha256(firmware.read_bytes()).hexdigest() != FIRMWARE_SHA256:
        parser.error("Expected TH42V-3EALRU1 with the documented SHA-256")
    profile = OT756Profile(**json.loads(args.state.with_suffix(".json").read_text())["profile"])
    print(json.dumps({"firmware_sha256": FIRMWARE_SHA256,
                      "state_sha256": hashlib.sha256(args.state.read_bytes()).hexdigest()}), flush=True)
    failed = False
    for url in args.urls:
        with tempfile.TemporaryDirectory(prefix="ot756-openwave-") as directory:
            result = trace_navigation(firmware, args.state, profile, Path(directory), url,
                                      args.quanta, args.scheduled)
        print(json.dumps(result), flush=True)
        failed |= "error" in result
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
