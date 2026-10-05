"""Repeat original OT-715 *#06# retrieval with an external image and isolated NOR.

Only physical keypad contacts change input. Passive, binary-checked observers
record the native source, packed conversion and copied ASCII result. No service
code, guest buffer, clock or device response is replaced by this tool. Captures
and hooks make this a correctness run, not a host-performance benchmark.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

from measure_ot715_boot import source_identity
import validate_ot715_milestones as milestones
from validate_ot715_milestones import IMAGE_SHA256, Run, digest, home_fields
from ot715.state import dispose
from ot715.display import GUI_NATIVE_BYTES, decode_gui_surface
from phoneemu.savestates import load_state, save_state


STARTUP_CACHE = 0x0300C140
PROBES = {0x03D0C3BC: 'getter', 0x03D0C3CE: 'source_return',
          0x03D0C3EA: 'conversion_return', 0x03D0C3FC: 'copied_output',
          0x03D793DA: 'native_ui_formatter', 0x03D793E6: 'native_ui_render_entry',
          0x03D7942A: 'native_ui_render_pop'}


def require(condition, message):
    # Validation must also run with python -O, matching optimized source use.
    if not condition:
        raise RuntimeError(message)


def checked_ram(machine, pointer, length):
    require(type(pointer) is int and 0x03000000 <= pointer <= 0x03200000 - length,
            f'Original IMEI buffer is outside established RAM: {pointer:#x}/{length}')
    return machine.read(pointer, length)


def valid_imei(text):
    """Independent decimal/Luhn check on the original firmware's 15 characters."""
    if len(text) != 15 or any(char not in '0123456789' for char in text):
        return False
    total = 0
    for index, char in enumerate(text):
        value = int(char) * (2 if index % 2 else 1)
        total += value // 10 + value % 10
    return total % 10 == 0


def query_payload(machine):
    """The configured device words, in the original reader's byte order.

    CF3F20 performs a new protected/query transaction for every request;
    its startup cache at0300C140 is an observation, not this getter's source.
    """
    return b''.join(machine.flash.query_words[offset].to_bytes(2, 'big')
                    for offset in range(0x10A, 0x11A, 2))


def protected_unchanged(machine):
    machine.flash_bus.restore()
    expected = machine.firmware.data[0xF0000:]
    return (bytes(machine.flash.data[0xF0000:]) == expected
            and machine.read(0x03AF0000, len(expected)) == expected)


class IdentityObserver:
    def __init__(self, run):
        self.run, self.machine = run, run.machine
        self.events, self.calls, self.completed, self.hooks = [], {}, [], []
        self.renders = []
        self.pending_renders, self.render_returns = {}, {}
        self.code = {pc: self.machine.firmware.data[pc-0x03A00000:pc-0x03A00000+4]
                     for pc in PROBES}
        for pc in PROBES:
            self.hooks.append(self.machine._code_hook(self.observe, pc))

    def observe(self, uc, pc, size, data):
        m, cpu = self.machine, self.machine.cpu
        require(m.read(pc, 4) == self.code[pc] and cpu.cpsr & 0x3F == 0x33,
                f'IMEI observer lacks original Thumb/SVC instructions at {pc:#x}')
        task, sp = m.u32(0x25D4), cpu.reg(13)
        row = dict(name=PROBES[pc], pc=pc, time=m.time, guest_seconds=m.time*3/5200,
                   quanta=m.quanta, task=task, sp=sp, lr=cpu.reg(14),
                   args=[cpu.reg(index) for index in range(6)],
                   startup_cache_address=STARTUP_CACHE,
                   startup_cache_first16=m.read(STARTUP_CACHE, 16).hex(),
                   configured_query_payload=query_payload(m).hex())
        if pc in (0x03D793E6, 0x03D7942A):
            frame = m.display.frames.get('main')
            row.update(lcd_writes=m.display.lcd_writes,
                       lcd_captures=m.display.counts['main'],
                       frame_sha256=None if frame is None else digest(frame.raw))
            self.renders.append(row)
            self.events.append(row)
            if pc == 0x03D793E6:
                key = (task, sp, cpu.reg(14) & ~1)
                self.pending_renders[key] = dict(entry=row, popped=False)
                if key[2] not in self.render_returns:
                    self.render_returns[key[2]] = self.machine._code_hook(self.render_return, key[2])
            else:
                saved_lr = m.u32(sp+12)  # Original PUSH/POP {r3,r4,r7,lr/pc}.
                key = (task, sp+16, saved_lr & ~1)
                call = self.pending_renders.get(key)
                require(call is not None and call['entry']['lr'] == saved_lr,
                        'Original IMEI renderer POP lacks its saved caller')
                call['popped'] = True
            return
        if pc == 0x03D793DA:
            # Original initializer uses local SP+70, then its live R6 context.
            # The native formatter deliberately separates the final check digit:
            # 14-digit body, '-', check digit, then firmware-version text.
            row.update(formatter_source_address=sp+0x70,
                       formatter_source=checked_ram(m, sp+0x70, 0x24).hex(),
                       native_ui_context=cpu.reg(6),
                       native_ui_raw=checked_ram(m, cpu.reg(6), 0x24).hex())
            self.events.append(row)
            return
        if pc == 0x03D0C3BC:
            call = dict(output=cpu.reg(1), task=task, entry_sp=sp, events=[])
            checked_ram(m, call['output'], 16)
            key = (task, sp)
            require(key not in self.calls, 'Original identity getter overlapped its own stack')
            self.calls[key] = call
        else:
            # Original PUSH {r4,r5,r7,lr}; SUB SP,#0x20, verified above.
            key = (task, sp + 0x30)
            require(key in self.calls, 'IMEI continuation lacks its original getter frame')
            call = self.calls[key]
            row['source_address'] = sp + 0x14
            row['packed_source'] = checked_ram(m, sp + 0x14, 9).hex()
            row['scratch_address'] = sp + 4
            row['scratch'] = checked_ram(m, sp + 4, 16).hex()
            row['output_address'] = call['output']
            if pc == 0x03D0C3EA:
                row['conversion_result'] = cpu.reg(0)
            elif pc == 0x03D0C3FC:
                raw = checked_ram(m, call['output'] + 1, 15)
                row['ascii_hex'] = raw.hex()
                row['ascii'] = raw.decode('ascii', errors='replace')
                call['ascii'] = row['ascii']
                call['source'] = row['packed_source']
                self.completed.append(call)
                del self.calls[key]
        call['events'].append(row)
        self.events.append(row)

    def render_return(self, uc, pc, size, data):
        m, cpu = self.machine, self.machine.cpu
        key = (m.u32(0x25D4), cpu.reg(13), pc)
        call = self.pending_renders.get(key)
        if call is None or not call['popped']:
            return
        original = m.firmware.data[pc-0x03A00000:pc-0x03A00000+4]
        require(0x03C00000 <= pc <= 0x03FFFFFC and m.read(pc, 4) == original
                and cpu.cpsr & 0x3F == 0x33,
                'IMEI renderer did not commit its original Thumb return')
        row = dict(name='native_ui_render_return', pc=pc, time=m.time,
                   guest_seconds=m.time*3/5200, quanta=m.quanta, task=key[0], sp=key[1],
                   lcd_writes=m.display.lcd_writes, lcd_captures=m.display.counts['main'])
        self.renders.append(row)
        self.events.append(row)
        del self.pending_renders[key]

    def close(self):
        for hook in self.hooks + list(self.render_returns.values()):
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
        self.render_returns.clear()


def ready_no_sim(run):
    m = run.machine
    pointer = m.u32(0x030989B0)
    frame = m.display.frames.get('main')
    # Observed original no-SIM warning descriptor, after the native animation
    # and DSP score complete. Do not promote it to the SIM-present Home milestone.
    return (run.boot is not None and 'animation_end' in run.boot.events
            and 'startup_audio_end' in run.boot.events and run.sound_idle()
            and 0x03000000 <= pointer <= 0x031FFFFC
            and m.read(pointer, 4) == bytes.fromhex('08000604')
            and m.display.source == 'lcd_gram' and frame is not None)


def request(run, observer, label, expected=None):
    before = len(observer.completed)
    render_before = len(observer.renders)
    source = query_payload(run.machine)
    for index, key in enumerate(('*', '#', '0', '6', '#')):
        run.contact(key, f'{label}-{index}-' + ('star' if key == '*' else 'hash' if key == '#' else key))
    def visible():
        m = run.machine
        descriptor, context = m.u32(0x030989B0), m.u32(0x030989AC)
        renders = observer.renders[render_before:]
        entry = next((row for row in renders if row['name'] == 'native_ui_render_entry'), None)
        returned = next((row for row in renders if row['name'] == 'native_ui_render_return'), None)
        frame = m.display.frames.get('main')
        surface = m.display.gui_surface
        return (len(observer.completed) > before
                and 0x03000000 <= descriptor <= 0x031FFFFC
                and m.read(descriptor, 4) == bytes.fromhex('47001c03')
                and 0x03000000 <= context <= 0x031FFFDC
                and m.read(context, 16) == (observer.completed[-1]['ascii'][:14] + '-'
                                           + observer.completed[-1]['ascii'][14:]).encode('ascii', errors='replace')
                and entry is not None and returned is not None and m.display.source == 'lcd_gram'
                and m.display.lcd_writes > entry['lcd_writes'] and frame is not None
                and m.display.counts['main'] > returned['lcd_captures']
                and surface is not None
                and frame.raw == decode_gui_surface(m.read(surface.framebuffer, GUI_NATIVE_BYTES)))
    run.until(visible, label + '-native-imei-view')
    calls = observer.completed[before:]
    require(len(calls) == 1, f'{label}: expected one original identity conversion')
    call = calls[0]
    require(valid_imei(call['ascii']), f'{label}: original output is not decimal/Luhn IMEI: {call["ascii"]!r}')
    conversion = next(row for row in call['events'] if row['name'] == 'conversion_return')
    require(conversion['conversion_result'] != 0, f'{label}: original packed converter failed')
    require(query_payload(run.machine) == source, f'{label}: protected query identity changed')
    require(call['source'] == (b'\x08' + source[:8]).hex(),
            f'{label}: original source buffer differs from its eight device bytes')
    require(expected is None or call['ascii'] == expected, f'{label}: handset identity changed')
    context = run.machine.u32(0x030989AC)
    ui_raw = checked_ram(run.machine, context, 0x24)
    # D79312 extracts character14, D7931A reduces the body length, and D79332
    # appends '-' before D79356 appends the extracted check digit.
    require(ui_raw[:16] == (call['ascii'][:14] + '-' + call['ascii'][14:]).encode('ascii'),
            f'{label}: native UI differs from original getter')
    return dict(label=label, value=call['ascii'], query_payload=source.hex(),
                startup_cache_first16=run.machine.read(STARTUP_CACHE, 16).hex(),
                output_address=call['output'], packed_source=call['source'],
                native_ui_context=context, native_ui_raw=ui_raw.hex(),
                native_gui_framebuffer=run.machine.display.gui_surface.framebuffer,
                lcd_matches_native_gui=(run.machine.display.frames['main'].raw == decode_gui_surface(
                    run.machine.read(run.machine.display.gui_surface.framebuffer, GUI_NATIVE_BYTES))),
                time=run.machine.time, guest_seconds=run.machine.time*3/5200,
                capture=run.checkpoints[-1]['image'], getter=call)


def return_from_imei(run):
    run.contact('back', 'imei-C')
    run.until(lambda: run.sound_idle()
              and run.machine.read(run.machine.u32(0x030989B0), 4) != bytes.fromhex('47001c03'),
              'imei-native-return')


def settings_round_trip(run):
    require(home_fields(run.machine), 'Settings scenario requires original SIM-present Home')
    run.contact('select', 'settings-carousel')
    for index in range(4):
        run.contact('down', f'settings-tools-{index+1}')
    run.contact('select', 'settings-tools-list')
    run.choose_menu_entry(24, 'settings-original-list')
    for index in range(6):
        if home_fields(run.machine):
            break
        run.contact('back', f'settings-return-C-{index+1}')
    run.until(run.home_visible, 'settings-native-home')


def worker(args):
    output = args.output.resolve()
    require(not output.exists(), 'Use a new output directory')
    settings = SimpleNamespace(firmware=args.firmware, config=None, sound_diagnostics=None,
        quantum=None, nvram=output/'phone.nv', trace='bootstrap,assertion,cpu',
        host_config=None, host_set=['timing_mode=deterministic'], max_quanta=100000,
        timeout=args.timeout)
    # Run's normal milestone trials select SIM. This constructor adapter changes
    # only its explicit device profile, preserving Run's cold-reset instrumentation.
    original = milestones.OT715Machine
    def construct(*a, profile, **kw):
        if args.initial_nor is not None:
            shutil.copyfile(args.initial_nor, kw['nvram'])
            kw['fresh_nvram'] = False
        return original(*a, profile=replace(profile, sim_inserted=args.sim), **kw)
    milestones.OT715Machine = construct
    try:
        run = Run(settings, output, fresh=args.initial_nor is None)
    finally:
        milestones.OT715Machine = original
    observer = IdentityObserver(run)
    results, clone, child, error, success = [], None, None, None, False
    source_before = source_identity()
    initial_nor_sha256 = None if args.initial_nor is None else digest(args.initial_nor.read_bytes())
    try:
        require((run.machine.cpu.reg(15), run.machine.time, run.machine.quanta) == (0, 0, 0),
                'Native identity trial did not start at PC/time zero')
        run.until(run.home_visible if args.sim else lambda: ready_no_sim(run), 'native-ready')
        results.append(request(run, observer, 'immediate', args.expected))
        expected = results[0]['value']
        return_from_imei(run)
        results.append(request(run, observer, 'repeat', expected))
        return_from_imei(run)
        if args.sim and args.case != 'reload':
            settings_round_trip(run)
            results.append(request(run, observer, 'after-settings', expected))
            return_from_imei(run)
        checkpoint = output/'native-imei.ppst'
        save_state(run.machine, checkpoint)
        clone = load_state(run.machine, checkpoint)
        child_settings = SimpleNamespace(**vars(settings))
        child_settings.nvram = output/'restore'/'phone.nv'
        clone.flash.path, clone.display.output_dir = child_settings.nvram, output/'restore'
        child = Run(child_settings, output/'restore', machine=clone)
        child_observer = IdentityObserver(child)
        child_success = False
        try:
            results.append(request(child, child_observer, 'after-save-load', expected))
            child_success = True
        finally:
            child_observer.close()
            child.close(success=child_success, extra=dict(identity_results=results[-1:] if child_success else [],
                identity_events=child_observer.events))
            clone = None
        require(source_identity() == source_before, 'Source changed during native identity validation')
        require(digest(args.firmware.read_bytes()) == IMAGE_SHA256, 'External firmware changed')
        require(args.initial_nor is None or digest(args.initial_nor.read_bytes()) == initial_nor_sha256,
                'External persistent NOR input changed')
        require(len({row['query_payload'] for row in results}) == 1
                and len({row['packed_source'] for row in results}) == 1,
                'Protected query/original source changed between scenarios')
        require(protected_unchanged(run.machine), 'Protected firmware/resource bytes changed')
        success = True
    except Exception as exc:
        error = str(exc)
    finally:
        observer.close()
        if clone is not None:
            dispose(clone)
        report = run.close(success=success, extra=dict(error=error, source=source_before,
            identity_results=results, identity_events=observer.events, sim_inserted=args.sim,
            query_words=dict(run.machine.flash.query_words), initial_nor_sha256=initial_nor_sha256,
            external_nor_unchanged=(args.initial_nor is None
                or digest(args.initial_nor.read_bytes()) == initial_nor_sha256),
            protected_firmware_unchanged=protected_unchanged(run.machine)))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('all', 'no-sim', 'sim', 'reload'), default='all')
    parser.add_argument('--sim', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--initial-nor', type=Path)
    parser.add_argument('--expected')
    parser.add_argument('--timeout', type=float, default=900)
    args = parser.parse_args(argv)
    if (not args.firmware.is_file() or digest(args.firmware.read_bytes()) != IMAGE_SHA256
            or args.output.exists() or args.timeout <= 0):
        parser.error('Use the supported external image, a new output directory and positive timeout')
    if (args.case == 'reload' and args.initial_nor is None
            or args.case == 'all' and args.initial_nor is not None
            or args.initial_nor is not None and not args.initial_nor.is_file()
            or args.expected is not None and not valid_imei(args.expected)):
        parser.error('Reload requires saved NOR deltas; an expected value must be a valid 15-digit IMEI')
    if args.case == 'all':
        args.output.mkdir(parents=True)
        rows, expected = [], None
        for case, sim in (('no-sim', False), ('sim', True)):
            target = args.output/case
            command = [sys.executable, '-X', 'utf8', '-O', __file__, str(args.firmware),
                       '--output', str(target), '--case', case, '--timeout', str(args.timeout)]
            if expected is not None:
                command += ['--expected', expected]
            with (args.output/(case+'.log')).open('w', encoding='utf8') as log:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
            require(result.returncode == 0, f'Native {case} failed; see {case}.log')
            report = json.loads((target/'report.json').read_text(encoding='utf8'))
            expected = report['identity_results'][0]['value']
            rows.append(dict(case=case, success=report['success'], value=expected))
            reload_target = args.output/(case+'-fresh-nor-process')
            reload_command = [sys.executable, '-X', 'utf8', '-O', __file__, str(args.firmware),
                '--output', str(reload_target), '--case', 'reload', '--initial-nor', str(target/'phone.nv'),
                '--expected', expected, '--timeout', str(args.timeout), '--sim' if sim else '--no-sim']
            with (args.output/(case+'-reload.log')).open('w', encoding='utf8') as log:
                result = subprocess.run(reload_command, stdout=log, stderr=subprocess.STDOUT)
            require(result.returncode == 0, f'Native {case} NOR restart failed; see {case}-reload.log')
            reloaded = json.loads((reload_target/'report.json').read_text(encoding='utf8'))
            rows.append(dict(case=case+'-fresh-nor-process', success=reloaded['success'],
                             value=reloaded['identity_results'][0]['value']))
        (args.output/'summary.json').write_text(json.dumps(dict(success=True, cases=rows,
            source=source_identity()), indent=2), encoding='utf8')
        return 0
    args.sim = False if args.case == 'no-sim' else args.sim
    report = worker(args)
    print(json.dumps(dict(success=report['success'], error=report['error'],
                         values=[row['value'] for row in report['identity_results']]), indent=2))
    return 0 if report['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
