"""Measure original Home-to-menu contact input from a normal OT-756 save state.

No reset, GUI call, CPU edit, synthesized event or timer acceleration is used.
The measured endpoint is an active native menu header plus new LCD traffic and
500 further opportunities, or an explicit raw-tick interval. Inspect the native
capture; this is not a boot test or an automatic image classifier. Full CPU/device save contents support exact
before/after comparisons. Setup, save and hashing are outside the timed work.
The optional native retirement meter observes CPU.run work independently of
the device clock. Model assists applied after CPU.run and whole-function HLE
replacements are excluded. Counter-derived virtual seconds are not physical
or host seconds.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
GETTER, GETTER_SIZE = 0x03DF4E82, 0x1E
GETTER_HASH = '5ae234d29912d96b0100966b60c3a05d4833b7ec2333c8ea4343473d3d378db5'
ROUTER, INITIALIZER, PUBLISH = 0x03B4C0EC, 0x03DA4CBC, 0x03DA4C34


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('firmware', type=Path)
    result.add_argument('--archive', type=Path, required=True,
                        help='Normally saved, idle Home state; its card presence is retained')
    result.add_argument('--config', type=Path, help='Matching captured profile JSON; omitted clock fields retain their legacy meaning')
    result.add_argument('--runtime-root', type=Path, default=ROOT,
                        help='Source checkout/snapshot to measure; no code is patched')
    result.add_argument('--output', type=Path, required=True, help='A new artifact directory')
    result.add_argument('--max-quanta', type=int, default=3000)
    result.add_argument('--stable-ticks', type=int,
                        help='Require this many raw board ticks after first menu instead of 500 opportunities')
    result.add_argument('--no-work-meter', action='store_true',
                        help='Omit the native retirement meter; completed work is then unknown')
    result.add_argument('--epoch-policy', choices=('legacy-yields', 'instruction-budget'),
                        help='Explicit future work-epoch override after matching state load and warmup; clocks/grid stay saved')
    result.add_argument('--release-after-ticks', type=int,
                        help='Release Select at this positive raw-tick offset from measured start; default uses native press receipt')
    result.add_argument('--quantum', type=int,
                        help='Explicit future instruction budget after matching state load and identical saved-profile warmup')
    return result


def digest(data):
    return sha256(data).hexdigest()


def guest_time(ticks):
    """Exact counter-derived virtual time; no physical oscillator is inferred."""
    from fractions import Fraction
    seconds = Fraction(ticks, 32768)
    return dict(numerator=seconds.numerator, denominator=seconds.denominator,
                seconds=float(seconds), domain='virtual counter seconds; physical rate unknown')


def completed_work(meter):
    return None if meter is None else meter.snapshot()


def archive_profile(path):
    """Explicit archive settings retain their identity across launch defaults."""
    from ot756.profile import load_profile, load_runtime_profile
    return load_runtime_profile() if path is None else load_profile(path)


def select_epoch_policy(machine, selection):
    """Explicit diagnostic scheduling switch, never a clock-grid migration."""
    if selection is None:
        return None
    if (machine.pending is not None or machine.device_transaction is not None
            or machine.halted is not None or machine._frame_poll_run is not None):
        raise ValueError('Select a future epoch policy only at a complete safe boundary')
    before = machine.profile.snapshot()
    machine.profile = replace(machine.profile, virtual_epoch_policy=selection)
    return dict(before=before, after=machine.profile.snapshot(),
                scope='Explicit future work scheduling only; saved raw clocks, grid, deadlines and CPU unchanged')


def release_due(held, press_seen, elapsed_ticks, fixed_ticks):
    """The explicit contact schedule depends on raw ticks, never CPU work."""
    return held and (press_seen if fixed_ticks is None else elapsed_ticks >= fixed_ticks)


def select_quantum(machine, quantum):
    """Change future work allowance without retiming any existing device."""
    if quantum is None:
        return None
    if (machine.pending is not None or machine.device_transaction is not None
            or machine.halted is not None or machine._frame_poll_run is not None):
        raise ValueError('Select a future quantum only at a complete safe boundary')
    before=machine.profile.snapshot()
    machine.profile=replace(machine.profile,quantum=quantum)
    return dict(before=before,after=machine.profile.snapshot(),
                scope='Explicit future instruction allowance only; CPU, raw clocks, grid and deadlines unchanged')


def main(argv=None):
    args = parser().parse_args(argv)
    if not 500 <= args.max_quanta <= 100000:
        raise ValueError('Use a bounded 500..100000 opportunity comparison')
    if args.stable_ticks is not None and not 1 <= args.stable_ticks <= 327680:
        raise ValueError('Stable menu interval requires 1..327680 raw ticks')
    if args.release_after_ticks is not None and args.release_after_ticks <= 0:
        raise ValueError('Fixed Select release requires a positive raw-tick offset')
    if args.quantum is not None and not 1<=args.quantum<=1000000:
        raise ValueError('Future quantum requires 1..1000000 instructions')
    for path in (args.firmware, args.archive, *(tuple([args.config]) if args.config else ())):
        if not path.is_file():
            raise ValueError('Missing input: ' + str(path))
    runtime = args.runtime_root.resolve()
    if not (runtime/'src/ot756/machine.py').is_file():
        raise ValueError('Runtime root must contain the OT-756 source implementation')
    sys.path.insert(0, str(runtime/'src'))
    from unicorn import UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_CP_REG
    from ot756.machine import OT756Machine
    from ot756.cli import tree_identity
    from ot756 import state
    from phoneemu.savestates import load_state, save_state, export_context, CP15

    class QuietTrace:
        # Explicit read-only diagnostic contract, with file logging disabled.
        deferred_events = True

        def __call__(self, *args, **fields):
            pass

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    identity = tree_identity()
    report = dict(schema='ot756-native-menu-performance-v2', status='NOT_RUN',
                  started_utc=datetime.now(timezone.utc).isoformat(), runtime=str(runtime),
                  code_identity=identity, tool_sha256=digest(Path(__file__).read_bytes()),
                  firmware_sha256=digest(args.firmware.read_bytes()),
                  source_archive_sha256=digest(args.archive.read_bytes()),
                  max_opportunities=args.max_quanta, diagnostics='quiet non-mutating host trace',
                  stability_policy=(dict(raw_board_ticks=args.stable_ticks) if args.stable_ticks is not None
                                    else dict(opportunities=500)),
                  instruction_scope='CPU.run architectural completions only; post-run model assists and whole-function HLE work excluded',
                  limits='Menu-header/pixel criterion only; inspect capture. Not boot, FPS or physical clock calibration.')
    seed = machine = None
    meter = None
    hooks, routes, sites = [], [], {INITIALIZER: 0, PUBLISH: 0}
    held = False
    started = started_cpu = None
    result_status = 1

    def cpu(m):
        result = export_context(m.cpu.save())
        result['cp15'] = {name: m.uc.reg_read(UC_ARM_REG_CP_REG, key) for name, key in CP15.items()}
        return result

    def work(m):
        return dict(quanta=m.quanta, requested=m.requested_instructions,
                    entries=m.instruction_entries, irq_entries=m.irq_entries,
                    ticks=m.board.timers.elapsed_ticks, epoch=m.board.timers.epochs,
                    nor_lane_completions=m.nor_byte_tail.calls,
                    guest_time=guest_time(m.board.timers.elapsed_ticks))

    def read(address, size):
        if not any(r.base <= address < address+size <= r.base+r.size
                   and 'r' in r.permissions and 'w' in r.permissions
                   for r in machine.memory.descriptors):
            raise ValueError('Unbacked ordinary GUI extent')
        return machine.read(address, size)

    def active_gui():
        if read(0x032A6959, 1) != b'\x0c':
            raise ValueError('Native GUI pool capacity changed')
        count = read(0x032A69B0, 1)[0]
        if not 0 < count <= 12:
            return None
        ids = list(read(0x032A69A4, count))
        if any(index >= 12 for index in ids):
            raise ValueError('Native active GUI index outside pool')
        row = read(0x032A680C+24*ids[-1], 24)
        pointer = int.from_bytes(row[4:8], 'little')
        if pointer & 1:
            raise ValueError('Unaligned native GUI header')
        header = read(pointer, 8)
        return dict(active_ids=ids, header_pointer=pointer, header=header.hex(),
                    identifier=int.from_bytes(header[:2], 'little'))

    def capture(uc, address, width, data):
        if address in sites:
            sites[address] += 1
        elif machine.cpu.reg(0) == 0x12 and machine.cpu.reg(1) in (0x1680, 0x1684):
            if len(routes) >= 8:
                raise ValueError('Unexpected repeated Select routing')
            routes.append(dict(message=machine.cpu.reg(1), work=work(machine)))

    def contact(value):
        nonlocal held
        before_cpu, before_work = cpu(machine), work(machine)
        machine.board.keypad.set_host_key('select', value)
        if cpu(machine) != before_cpu or work(machine) != before_work:
            raise ValueError('Public contact changed CPU or device work')
        held = value

    try:
        profile = archive_profile(args.config)
        meter_options = {} if args.no_work_meter else dict(sparse_code_hooks=True)
        seed = OT756Machine(args.firmware, profile, output=output, fresh=True, trace=QuietTrace(),
                            **meter_options)
        machine = load_state(seed, args.archive)
        state.dispose(seed)
        seed = None
        if (machine.pending is not None or machine.device_transaction is not None or machine.halted is not None
                or machine.board.keypad.contacts or getattr(machine.board.keypad, '_host_contacts', {})):
            raise ValueError('Source is not an idle safe-boundary state with released contacts')
        report.update(profile=machine.profile.snapshot(), source_profile=machine.profile.snapshot(),
                      source_work=work(machine), source_cpu=cpu(machine))
        native = machine.cpu.native_hooks.path
        report['native_backend'] = None if native is None else dict(path=str(native), sha256=digest(Path(native).read_bytes()))
        original = machine.firmware.data[GETTER-0x03000000:GETTER-0x03000000+GETTER_SIZE]
        if digest(original) != GETTER_HASH or machine.read(GETTER, GETTER_SIZE) != original:
            raise ValueError('Original active-root getter differs')
        if not args.no_work_meter:
            from phoneemu.work_meter import WorkMeter
            meter = WorkMeter(machine.cpu)
            machine.cpu.work_meter = meter
        for _ in range(20):
            if machine.run(1) != 'budget_exhausted':
                raise ValueError('Unexpected warmup stop')
        try:
            from ot756.clock_history import status as history_status
        except ImportError:
            history_status = lambda: dict(policy='python-full-retired-history', available=False,
                                          reason='Measured source predates optional companion')
        if (active_gui() or {}).get('identifier') != 28:
            raise ValueError('Load an actual idle Home state (active identifier28)')
        before_selection = cpu(machine), work(machine)
        report['epoch_override'] = select_epoch_policy(machine, args.epoch_policy)
        report['quantum_override'] = select_quantum(machine,args.quantum)
        if (cpu(machine), work(machine)) != before_selection:
            raise ValueError('Future work-policy selection changed CPU or device work')
        report['profile'] = machine.profile.snapshot()
        for address in (ROUTER, INITIALIZER, PUBLISH):
            machine.rom_library._original(address, 2)
            # Keep these passive observations after the model's general
            # instruction-admission hook, exactly as the unmetered route.
            # Registering them in the earlier sparse group could observe a
            # router instruction once before IRQ entry and again after return.
            ordinary_add = (machine.uc.hook_add if meter is None else
                            machine.cpu.native_hooks.sparse_code._original_add)
            hooks.append(ordinary_add(UC_HOOK_CODE, capture, begin=address, end=address))
        before_pixels = machine.board.lcd.gram_pixel_writes
        report.update(before_work=work(machine), before_cpu=cpu(machine), clock_history_before=history_status(),
                      retirement_before=completed_work(meter))
        started, started_cpu = time.perf_counter(), time.process_time()
        report['input_policy'] = ('Select press at measured start; release after original native press-router receipt'
            if args.release_after_ticks is None else 'Select press at measured start; release at fixed raw-tick offset')
        report['input_schedule'] = (None if args.release_after_ticks is None else
            dict(domain='raw board ticks relative to measured start', events=[
                dict(contact='select', pressed=True, ticks=0),
                dict(contact='select', pressed=False, ticks=args.release_after_ticks)]))
        contact(True)
        first_menu = None
        for opportunity in range(1, args.max_quanta+1):
            elapsed_ticks = machine.board.timers.elapsed_ticks-report['before_work']['ticks']
            if release_due(held, any(row['message'] == 0x1680 for row in routes),
                           elapsed_ticks, args.release_after_ticks):
                contact(False)
                report['release_before_opportunity'] = opportunity
                report['release_work'] = work(machine)
                report['release_tick_offset'] = elapsed_ticks
            if held and opportunity == 2001 and args.release_after_ticks is None:
                contact(False)
                raise ValueError('Native Select press was not admitted within the hold limit')
            result = machine.run(1)
            if result != 'budget_exhausted':
                raise ValueError('Unexpected native stop: ' + str(result))
            if opportunity % 16:
                continue
            gui = active_gui()
            if (gui or {}).get('identifier') == 264 and sites[INITIALIZER] and sites[PUBLISH]:
                if first_menu is None:
                    first_menu = opportunity
                    report['first_menu'] = dict(opportunity=opportunity, gui=gui, work=work(machine),
                                                host_seconds=time.perf_counter()-started,
                                                process_seconds=time.process_time()-started_cpu,
                                                retirement=completed_work(meter))
                    first = report['first_menu']
                    ticks = first['work']['ticks']-report['before_work']['ticks']
                    first['latency'] = dict(board_ticks=ticks, guest_time=guest_time(ticks),
                        instruction_entries=first['work']['entries']-report['before_work']['entries'],
                        nor_lane_completed=(first['work']['nor_lane_completions']
                                            -report['before_work']['nor_lane_completions']),
                        completed_instructions=(None if meter is None else
                            first['retirement']['committed']-report['retirement_before']['committed']),
                        host_seconds=first['host_seconds'], process_seconds=first['process_seconds'])
                stable = (opportunity-first_menu >= 500 if args.stable_ticks is None else
                          machine.board.timers.elapsed_ticks-report['first_menu']['work']['ticks'] >= args.stable_ticks)
                if (stable and not held
                        and any(row['message'] == 0x1684 for row in routes)
                        and machine.board.lcd.gram_pixel_writes-before_pixels >= 128*160):
                    report.update(status='STOPPED', result='NATIVE_MENU_HEADER_AND_NEW_PIXELS',
                                  completed_opportunities=opportunity, final_gui=gui)
                    result_status = 0
                    break
            elif first_menu is not None:
                raise ValueError('Native main menu ceased to be active before the endpoint')
        else:
            report.update(status='BUDGET_EXHAUSTED', completed_opportunities=args.max_quanta)
            result_status = 2
        report.update(host_seconds=time.perf_counter()-started, process_seconds=time.process_time()-started_cpu,
                      final_work=work(machine), final_cpu=cpu(machine), routes=routes,
                      native_sites={hex(k): v for k, v in sites.items()},
                      new_pixel_writes=machine.board.lcd.gram_pixel_writes-before_pixels,
                      clock_history_after=history_status(), retirement_after=completed_work(meter))
        report['interval'] = dict(
            board_ticks=report['final_work']['ticks']-report['before_work']['ticks'],
            guest_time=guest_time(report['final_work']['ticks']-report['before_work']['ticks']),
            instruction_entries=report['final_work']['entries']-report['before_work']['entries'],
            nor_lane_completed=(report['final_work']['nor_lane_completions']
                                -report['before_work']['nor_lane_completions']),
            completed_instructions=(None if meter is None else
                report['retirement_after']['committed']-report['retirement_before']['committed']),
            requested_instructions=report['final_work']['requested']-report['before_work']['requested'],
            host_seconds=report['host_seconds'], process_seconds=report['process_seconds'])
        for hook in hooks:
            machine.uc.hook_del(hook)
        hooks.clear()
        if held:
            contact(False)
        target = output/'result.ppst'
        save_state(machine, target, slot=1, protected_inputs=(args.firmware, args.archive))
        with zipfile.ZipFile(target) as archive:
            if archive.testzip() is not None:
                raise ValueError('Final state ZIP integrity failure')
            manifest = json.loads(archive.read('manifest.json'))
            manifest.pop('created_utc')
            blobs = {name: digest(archive.read(name)) for name in manifest['blobs']}
            if any(blobs[name] != record['sha256'] or len(archive.read(name)) != record['bytes']
                   for name, record in manifest['blobs'].items()):
                raise ValueError('Final state blob identity failure')
            if cpu(machine) != report['final_cpu'] or work(machine) != report['final_work']:
                raise ValueError('Saving changed CPU or device work')
            report.update(canonical_save_sha256=digest(json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()),
                          blob_sha256=blobs, archive_sha256=digest(target.read_bytes()))
        projection = machine.board.lcd.projection()
        if projection['available']:
            from PIL import Image
            Image.frombytes('RGB', (128, 160), projection['rgb']).save(output/'lcd.png')
            report['lcd_sha256'] = digest((output/'lcd.png').read_bytes())
        if tree_identity()['code_fingerprint'] != identity['code_fingerprint']:
            raise ValueError('Measured source tree changed')
        if digest(Path(__file__).read_bytes()) != report['tool_sha256']:
            raise ValueError('Benchmark tool changed during the run')
    except Exception as error:
        report.update(status='FAIL', error=type(error).__name__+': '+str(error))
        result_status = 1
    finally:
        if meter is not None:
            meter.close()
        if machine is not None:
            for hook in hooks:
                machine.uc.hook_del(hook)
            if held:
                machine.board.keypad.set_host_key('select', False)
            state.dispose(machine)
        if seed is not None:
            state.dispose(seed)
        report['exit_status'] = result_status
        (output/'report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    print(json.dumps({key: report[key] for key in ('status', 'exit_status', 'host_seconds', 'process_seconds') if key in report}))
    return result_status


if __name__ == '__main__':
    raise SystemExit(main())
