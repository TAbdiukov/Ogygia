"""Resume a complete external state to one original instruction boundary.

Stops only through a host observer. No register/memory import, request adoption,
host contact, peripheral reply, assertion patch or firmware rewrite is supplied.
"""
from hashlib import sha256
import argparse
import json
from pathlib import Path
import sys

REPOSITORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY/'src'))
sys.path.insert(0, str(REPOSITORY))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('state', type=Path)
    parser.add_argument('--config', type=Path, default=REPOSITORY/'profiles/ot208-unlocked.toml')
    parser.add_argument('--set', action='append', default=[], dest='overrides')
    parser.add_argument('--target-pc', type=lambda value: int(value, 0), required=True)
    parser.add_argument('--instructions', type=int, default=20000000)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if (args.instructions <= 0 or args.instructions > 1000000000
            or not 0 <= args.target_pc <= 0xFFFFFFFE or args.target_pc & 1):
        parser.error('Use a positive bounded instruction budget and an even 32-bit target PC')
    for path in (args.firmware, args.state, args.output):
        if path.resolve().is_relative_to(REPOSITORY):
            parser.error('Firmware, states and captures must stay outside the repository')
    if args.output.exists():
        parser.error('Output must be a new external directory')
    if args.firmware.is_dir() and args.output.resolve().is_relative_to(args.firmware.resolve()):
        parser.error('Captures must stay outside the firmware directory')
    from unicorn import UC_HOOK_CODE
    from ot208.machine import OT208Machine
    from ot208.profile import load_profile
    from phoneemu.savestates import load_state, save_state
    from scripts.probe_ot208_key_transition import source_manifest
    sources = source_manifest()
    machine = load_state(OT208Machine(args.firmware, load_profile(args.config, args.overrides)), args.state)
    output = args.output.resolve()
    output.mkdir(parents=True)

    def stop(cpu, pc, width, user):
        if machine.pending is None:
            machine.pending = ('stop', 'native_probe_boundary')
            cpu.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=args.target_pc, end=args.target_pc)
    result, error = None, None
    target = machine.instruction_clock()+args.instructions
    try:
        while machine.instruction_clock() < target:
            result = machine.run(1, quantum=min(100000, target-machine.instruction_clock()))
            if result != 'budget_exhausted':
                break
    except Exception as exc:
        result, error = 'exception', str(exc)
    finally:
        machine.uc.hook_del(hook)
    if result == 'native_probe_boundary':
        try:
            save_state(machine, output/'boundary.ppst', protected_inputs=(args.state, args.config, args.firmware))
        except (ValueError, OSError) as exc:
            error = 'Boundary reached; complete archive refused: '+str(exc)
    diagnostic = machine.diagnostic(result, error)
    for field in ('virtual_wt_stop_cycle', 'opaque_audio_off_cycle', 'analog_shutdown_epoch',
                  'native_audio_programming_epoch', 'virtual_keytone_epoch', 'keytone_power_output_epoch'):
        owner = getattr(machine, field, None)
        diagnostic[field] = owner.snapshot() if owner is not None else None
    (output/'diagnostic.json').write_text(json.dumps(diagnostic, indent=2)+'\n', encoding='utf8')
    for name, address, size in (('low-ram.bin', 0, machine.profile.low_ram_size),
                                ('sram.bin', machine.profile.ram_base, machine.profile.ram_size)):
        (output/name).write_bytes(machine.diagnostic_memory_read(address, size))
    after = source_manifest()
    report = dict(result=result, error=error, target_pc=args.target_pc,
        instructions=machine.instruction_clock(), device_clock=machine.device_clock(),
        pc=machine.cpu.reg(15), seed_sha256=sha256(args.state.read_bytes()).hexdigest(),
        guest_patches=False, history_reconstruction=False, host_contacts=False,
        desktop_automation=False, sources=sources,
        source_changes=sorted(path for path in sources.keys() | after.keys() if sources.get(path) != after.get(path)))
    (output/'execution-source-manifest.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    (output/'capture-hashes.json').write_text(json.dumps({path.name: sha256(path.read_bytes()).hexdigest()
        for path in output.iterdir() if path.is_file()}, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), result=result, error=error,
        instructions=machine.instruction_clock(), pc=hex(machine.cpu.reg(15)))))
    return 0 if result == 'native_probe_boundary' and error is None else 1


if __name__ == '__main__':
    raise SystemExit(main())
