"""Call the original OT-756 Save Items selectors on an initialized snapshot."""

import argparse
import json
import os
from pathlib import Path
from struct import pack
from time import perf_counter

from inspect_ot756_receive_tables import save_rows
from ot756.firmware import validate_image
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.savestates import load_state
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR


SAVE_CONTEXT = 0x032FA670
CREATE = 0x03C43648


def run(args):
    started = perf_counter()
    firmware = Path(os.environ["OT756_FIRMWARE"])
    image = firmware.read_bytes()
    validate_image(image)
    args.out.mkdir(parents=True, exist_ok=True)
    backing = args.out / "scratch.nv"
    profile = OT756Profile(**json.loads(args.state.with_suffix(".json").read_text())["profile"])
    machine = load_state(OT756Machine(firmware, profile, output=args.out, nvram=backing,
                                     read_only=True, sim_inserted=True,
                                     audio_config={"enabled": False}), args.state)
    if machine.flash.path.resolve() != backing.resolve():
        raise RuntimeError("Restore did not retain the disposable path")

    def log(**row):
        print(json.dumps(row), flush=True)

    log(event="restored", wall_seconds=perf_counter() - started, quanta_per_second=None)
    sp = machine.cpu.reg(13)
    scratch = sp - 0x1400
    stop, name, mime, size, destination, secondary = (scratch + offset for offset in (
        0x20, 0x100, 0x200, 0x280, 0x300, 0x380))
    machine.write(scratch, bytes(0x500))
    machine.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr | 0xE0)
    arguments = []

    def observe(uc, pc, width, _):
        if pc == CREATE:
            arguments[:] = [machine.cpu.reg(i) for i in range(4)]
        machine.pending = ("stop", "audit_return")
        uc.emu_stop()

    for pc in (stop, CREATE):
        machine.uc.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)

    quanta = 0

    def invoke(entry, *parameters):
        nonlocal quanta
        for register, value in enumerate(parameters[:4]):
            machine.cpu.set_reg(register, value)
        for index, value in enumerate(parameters[4:]):
            machine.write(sp + 4 * index, pack("<I", value))
        machine.cpu.set_reg(13, sp)
        machine.cpu.set_reg(14, stop | 1)
        machine.cpu.branch(entry | 1)
        deadline = perf_counter() + 1.0
        for _ in range(10):
            result = machine.run(1, quantum=10000, device_ticks=32)
            quanta += 1
            if result == "audit_return":
                return machine.cpu.reg(0)
            if result != "budget_exhausted" or perf_counter() >= deadline:
                break
        raise RuntimeError(f"{entry:08X} stopped at {machine.cpu.reg(15):08X}: {result}")

    def string(address):
        return machine.read(address, 100).split(b"\0", 1)[0].decode("ascii", "replace")

    before_flash = machine.flash.completed_operations
    for row in save_rows(image):
        begin, first = perf_counter(), quanta
        label = row["mime"].encode("ascii") + b"\0"
        machine.write(name, b"WAPCHK.raw\0")
        machine.write(size, pack("<I", 11))
        prepared = invoke(0x03E74A86, 2, 0, name, size)
        context = machine.u32(SAVE_CONTEXT)
        if prepared or not context:
            raise RuntimeError(f"Name callback failed at row {row['row']}")
        machine.write(mime, label)
        machine.write(size, pack("<I", len(label)))
        row["browser_class"] = invoke(0x03EB4C94, mime)
        row["header_result"] = invoke(0x03E74B54, 2, 0, mime, size)
        if row["header_result"] == 0:
            row["observed_media"] = machine.read(context + 147, 1)[0]
            arguments.clear()
            invoke(0x03E737F4, context)
            if arguments:
                basename, category, folder, media = arguments
                row["observed_category"] = category
                row["basename"] = string(basename)
                machine.write(destination, bytes(0x100))
                row["path_result"] = invoke(0x03C417DA, basename, category, folder, media,
                                            destination, secondary)
                row["path"] = string(destination)
            else:
                row["create_reached"] = False
            invoke(0x03F21818, SAVE_CONTEXT)
        elif row["header_result"] == 0xFFFFFF9A:
            row["header_result"] = -102
        elapsed = perf_counter() - begin
        work = quanta - first
        log(event="row", wall_seconds=elapsed, quanta=work, quanta_per_second=work / elapsed, **row)
    if machine.flash.completed_operations != before_flash:
        raise RuntimeError("A storage mutation occurred in the selector-only probe")
    log(event="complete", wall_seconds=perf_counter() - started, quanta=quanta,
        quanta_per_second=quanta / (perf_counter() - started), nor_operations=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("out", type=Path)
    run(parser.parse_args())
