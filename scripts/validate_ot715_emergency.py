"""Native no-SIM SOS,112 and hands-free validation; offline radio only."""
from __future__ import annotations

import argparse
from pathlib import Path
from types import SimpleNamespace

from validate_ot715_milestones import Run, IMAGE_SHA256, PROTECTED_OFFSET, digest, source_hashes, write_json
from validate_ot715_imei import ready_no_sim
from ot715.profile import OT715Profile
from phoneemu.savestates import load_state, save_state


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timeout', type=float, default=180)
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error('Timeout must be positive')
    if args.output.exists() or not args.firmware.is_file() or digest(args.firmware.read_bytes()) != IMAGE_SHA256:
        parser.error('Use a new output directory and the supported external firmware')
    args.output.mkdir(parents=True)
    def settings(directory):
        return SimpleNamespace(firmware=args.firmware, config=None, sound_diagnostics=None,
            quantum=None, nvram=directory/'phone.nv', trace='bootstrap,assertion,cpu,hle,dsp',
            host_config=None, host_set=['timing_mode=deterministic'],
            max_quanta=150000, timeout=args.timeout)
    def sources():
        return source_hashes() | {'scripts/validate_ot715_emergency.py': digest(Path(__file__).read_bytes())}
    source_before = sources()
    run = Run(settings(args.output/'boot'), args.output/'boot', profile=OT715Profile(sim_inserted=False))
    success, failure, cases = False, None, []
    try:
        run.until(lambda: ready_no_sim(run), 'native-missing-sim-warning')
        baseline = args.output/'missing-sim.ppst'
        save_state(run.machine, baseline)
        for name, keys in (('sos', ('right', 'select')), ('dial112', ('1', '1', '2', 'phone')),
                           ('handsfree', ('right', 'select', 'select', 'select', 'select', 'select'))):
            directory = args.output/name
            machine = load_state(run.machine, baseline)
            child = Run(settings(directory), directory, machine=machine)
            case_success, case_failure = False, None
            before = machine.factory_fallback.sound_resources.voice_calibration_loads
            replies, calibration, routes = [], [], []
            def selector_consumer(uc, address, size, data):
                replies.append(dict(pc=address, time=machine.time,
                                    bytes=machine.read(machine.cpu.reg(0), 4).hex()))
            def calibration_consumer(uc, address, size, data):
                mode = machine.cpu.reg(4)
                index = machine.cpu.reg(6) if address == 0x03C051D4 else machine.cpu.reg(1) if address == 0x03C051F4 else 0
                calibration.append(dict(pc=address, time=machine.time, mode=mode, index=index))
            observers = [machine._code_hook(selector_consumer, 0x03C1A0C8)]
            observers.extend(machine._code_hook(calibration_consumer, pc)
                             for pc in (0x03C051D4, 0x03C051F4, 0x03C0520A))
            try:
                for key in keys:
                    child.contact(key, name + '-' + key)
                    if name == 'handsfree':
                        deadline = machine.time + 250
                        while machine.time < deadline:
                            child.advance()
                        routes.append(dict(key=key, time=machine.time,
                                           mode=machine.read(0x0307EB98, 1)[0]))
                if name == 'handsfree':
                    if [row['mode'] for row in routes][1:] != [0, 0, 2, 2, 0]:
                        raise RuntimeError('Native side-menu contacts did not activate then deactivate hands-free')
                    mode2 = [(row['pc'], row['index']) for row in calibration if row['mode'] == 2]
                    if mode2 != [(0x03C051F4, 1), (0x03C0520A, 0)]:
                        raise RuntimeError('Hands-free did not execute original1705[1]/1703 with1704 skipped')
                for _ in range(4000):
                    child.advance()
                child.capture('native-emergency-offline')
                child.contact('back', 'native-cancel-C')
                for _ in range(1000):
                    child.advance()
                child.capture('native-after-cancel')
                if (machine.read(machine.u32(0x030989B0), 4) != bytes.fromhex('1d000f00')
                        or machine.dsp_mailbox.selector != 6
                        or machine.dsp_mailbox.guard.voice_selector_inflight is not None):
                    raise RuntimeError('C did not return to the native emergency-entry view with selector6 retained')
                loads = machine.factory_fallback.sound_resources.voice_calibration_loads - before
                expected_loads = 8 if name == 'handsfree' else 3
                if loads != expected_loads:
                    raise RuntimeError(f'Expected {expected_loads} original voice calibration loads; got {loads}')
                if not any(reply['bytes'] == 'a8020701' for reply in replies):
                    raise RuntimeError('Original selector parser did not consume the offline voice failure')
                if (machine.sim_card.inserted
                        or machine.read(0x03A00000 + PROTECTED_OFFSET,
                                        len(machine.firmware.data) - PROTECTED_OFFSET)
                           != machine.firmware.data[PROTECTED_OFFSET:]):
                    raise RuntimeError('Emergency attempt changed SIM policy or protected code')
                case_success = True
            except Exception as error:
                case_failure = str(error)
            finally:
                row = dict(name=name, inputs=keys, success=case_success, failure=case_failure,
                    time=machine.time, quanta=machine.quanta,
                    selector_consumers=replies,
                    calibration_consumers=calibration, routing_modes=routes,
                    sound=machine.factory_fallback.sound_resources.snapshot(),
                    view_descriptor=machine.read(machine.u32(0x030989B0), 4).hex())
                cases.append(row)
                for observer in observers:
                    machine.uc.hook_del(observer)
                child.close(success=case_success, extra=dict(failure=case_failure))
            if not case_success:
                raise RuntimeError(f'{name}: {case_failure}')
        if sources() != source_before:
            raise RuntimeError('Source changed during native validation')
        success = True
    except Exception as error:
        failure = str(error)
    finally:
        run.close(success=success, extra=dict(failure=failure))
        write_json(args.output/'emergency-summary.json', dict(success=success, failure=failure,
            cases=cases, firmware_sha256=IMAGE_SHA256, source=source_before,
            limitation='Original call UI and sound setup only; no GSM calls or network transport'))
    print('Native no-SIM emergency validation:', 'passed' if success else failure)
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
