"""Measure the native dial-editor caret after a physical Star contact.

Supply external firmware, optionally with a compatible complete Home checkpoint.
No guest timer, callback, text, instruction or pixel is written by this tool.
The measurement window excludes boot/key handling and reports host throughput
separately from the compatibility clock's frame/second conversion.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
from pathlib import Path
import time

from PIL import ImageChops

import validate_ot715_milestones as native
from ot715.display_timer_resources import DISPLAY_FLAG, DISPLAY_STATE
from ot715.display import GUI_TOP_PADDING
from ot715.text_targets import focused_text_target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path)
    parser.add_argument('--timing-mode', choices=('deterministic', 'realtime'), default='deterministic')
    parser.add_argument('--sample-phases', type=int, default=5200)
    parser.add_argument('--timeout', type=float, default=600)
    args = parser.parse_args(argv)
    if args.sample_phases < 3000 or args.timeout <= 0:
        parser.error('Use at least 3000 sample phases and a positive timeout')
    run_args = argparse.Namespace(firmware=args.firmware, config=None,
        sound_diagnostics=None, quantum=None, nvram=args.output/'phone.nv',
        trace='assertion', host_config=None, host_set=[f'timing_mode={args.timing_mode}'],
        max_quanta=250000, timeout=args.timeout)
    machine = None
    if args.checkpoint:
        template = native.OT715Machine(args.firmware,
            profile=native.replace(native.load_profile(), sim_inserted=True),
            output_dir=args.output.parent/(args.output.name+'-loader'),
            audio_config={'enabled': True, 'playback': False})
        try:
            machine = native.load_state(template, args.checkpoint)
        finally:
            native.dispose(template)
        machine.flash.path = run_args.nvram
        machine.display.output_dir = args.output
        machine.host_audio.wav_path = args.output/'audio.wav'
        machine.host_audio.transcript_path = args.output/'audio.jsonl'
        if machine.sound_diagnostics is not None:
            machine.sound_diagnostics.log_path = args.output/'sound-errors.jsonl'
    run = native.Run(run_args, args.output, machine=machine)
    m = run.machine
    rows, frames, hooks, phase_images = [], [], [], {}
    pending_rectangle = None
    success, error, result = False, None, {}
    try:
        if machine is None:
            run.until(run.home_visible, 'native-home')
            native.save_state(m, args.output/'home.ppst')
        elif not native.home_fields(m):
            raise RuntimeError('Checkpoint must contain native Home')
        run.contact('*', 'physical-star')

        def editor():
            target = focused_text_target(m)
            return (target is not None and target['encoding_is_numeric']
                    and m.read(target['buffer'], target['count']) == b'*'
                    and m.read(DISPLAY_STATE, 1) == b'\1')

        run.until(editor, 'native-star-editor')
        # The release consumer can precede the remaining native view binding
        # and queued startup/service work. Exclude that transition from timing.
        warmup = m.time
        while m.time - warmup < 3000:
            run.advance()
        if not editor():
            raise RuntimeError('Native Star editor did not remain active')
        target = focused_text_target(m)
        offset = 0x03C31E78-native.IMAGE_BASE
        signature = m.firmware.data[offset:offset+0x56]

        def prepare(uc, pc, size, data):
            nonlocal pending_rectangle
            if m.cpu.reg(14) not in (0x03C31EAD, 0x03C31EB9):
                return
            if pending_rectangle is not None:
                raise RuntimeError('Native caret composition overlapped')
            pending_rectangle = list(m.read(0x03092B3C, 4))

        def committed(uc, pc, size, data):
            nonlocal pending_rectangle
            # This is the original POP after phase selection, native timer
            # publication, compositor and LCD submission. Observers only read.
            if m.read(DISPLAY_STATE, 1) != b'\1':
                return
            if m.read(0x03C31E78, len(signature)) != signature:
                raise RuntimeError('Original caret producer instructions changed')
            if m.read(0x03092B20, 1) != b'\0':
                raise RuntimeError('Native caret LCD submission was suppressed')
            if pending_rectangle is None:
                raise RuntimeError('Native caret composition was not observed')
            rows.append(dict(time=m.time, frame=m.frame_timer.ticks//m.frame_timer.frame_ticks,
                             phase=m.read(DISPLAY_FLAG, 1)[0],
                             host_elapsed_seconds=time.perf_counter()-started,
                             rectangle=pending_rectangle,
                             lcd_writes=m.display.lcd_writes))
            pending_rectangle = None

        hooks.append(m._code_hook(prepare, 0x03C35DE0))
        hooks.append(m._code_hook(committed, 0x03C31ECC))
        start, started, cpu_started = m.time, time.perf_counter(), time.process_time()
        while m.time - start < args.sample_phases:
            count = len(rows)
            run.advance()
            if len(rows) != count:
                m.display.capture_if_dirty(m.read)
                frame = m.display.frames.get('main')
                if frame is not None:
                    packed = frame.raw
                    frames.append(dict(time=m.time, phase=rows[-1]['phase'],
                                       sha256=native.digest(packed)))
                    phase_images.setdefault(rows[-1]['phase'], frame.image.copy())
                    if len(frames) <= 2:
                        frame.image.save(args.output/f'caret-phase-{rows[-1]["phase"]}.png')
        wall, cpu = time.perf_counter()-started, time.process_time()-cpu_started
        if not editor():
            raise RuntimeError('Native Star editor was replaced')
        if len(rows) < 3 or any(a['phase'] == b['phase'] for a, b in zip(rows, rows[1:])):
            raise RuntimeError('Expected at least three alternating native caret phases')
        if len({row['sha256'] for row in frames}) < 2:
            raise RuntimeError('Native caret phases did not produce different pixels')
        if any(b['lcd_writes'] <= a['lcd_writes'] for a, b in zip(rows, rows[1:])):
            raise RuntimeError('Native caret phases did not submit new LCD writes')
        # Native geometry is width/height/x/y, with two hidden panel rows.
        width, height, x, raw_y = rows[0]['rectangle']
        y = raw_y-GUI_TOP_PADDING
        if any(row['rectangle'] != rows[0]['rectangle'] for row in rows):
            raise RuntimeError('Native caret rectangle changed during measurement')
        changed = ImageChops.difference(phase_images[0].convert('RGB'),
                                       phase_images[1].convert('RGB')).getbbox()
        if changed != (x, y, x+width, y+height):
            raise RuntimeError('Rendered phase difference is not the native caret rectangle')
        phase_rate = Fraction('5200/3')
        deltas = [b['time']-a['time'] for a, b in zip(rows, rows[1:])]
        result = dict(phase_rows=rows, frames=frames, phase_intervals=deltas,
                      interval_seconds=[float(value/phase_rate) for value in deltas],
                      host_interval_seconds=[b['host_elapsed_seconds']-a['host_elapsed_seconds']
                                             for a, b in zip(rows, rows[1:])],
                      native_target=target, measured_phases=m.time-start,
                      guest_seconds=float((m.time-start)/phase_rate),
                      host_seconds=wall, process_cpu_seconds=cpu,
                      caret_rectangle=list(changed),
                      phases_per_host_second=(m.time-start)/wall,
                      timing_mode=args.timing_mode,
                      physical_period='UNKNOWN; compatibility timing measured here',
                      timer=m.factory_fallback.display_timer_resources.snapshot(),
                      protected_nor_unchanged=True)
        success = True
    except Exception as exc:
        error = repr(exc)
        raise
    finally:
        if not result:
            result = dict(phase_rows=rows, frames=frames)
        for hook in hooks:
            m.uc.hook_del(hook)
        run.close(success=success, extra={'cursor_timing': result, 'error': error})
        (args.output/'cursor-timing.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
