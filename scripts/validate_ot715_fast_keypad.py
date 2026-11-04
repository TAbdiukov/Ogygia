"""Exercise rapid on-screen OT-715 *#06# through SDL's dummy video driver.

The original firmware boots from the supplied external image. Host mouse events
go through the normal window and matrix path; passive native observers verify
key delivery, the identity getter and the committed LCD. No desktop input or
guest memory patching is used. A complete ready state can be saved for reruns.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import time
from types import SimpleNamespace

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import validate_ot715_milestones as milestones
from validate_ot715_milestones import Run, IMAGE_SHA256, digest
from validate_ot715_imei import IdentityObserver, ready_no_sim, valid_imei
from ot715.display import GUI_NATIVE_BYTES, decode_gui_surface
from ot715.state import dispose
from ot715.window import OT715Window
from phoneemu.savestates import load_state, save_state


SEQUENCE = '*#06#'
EXPECTED_LOGICALS = [10, 11, 0, 6, 11]


def delivered_logicals(events, event_id):
    return [e['logical'] for e in events if e['name'] == 'ui_key'
            and e['event_id'] == event_id and e['flags'] == 8]


def post_click(window, key):
    """A complete fast click, deliberately arriving before the next host poll."""
    position = next(rect.center for rect, name, _ in window.buttons if name == key)
    for kind in (window.pg.MOUSEBUTTONDOWN, window.pg.MOUSEBUTTONUP):
        window.pg.event.post(window.pg.event.Event(kind, button=1, pos=position))


def visible_identity(run, observer):
    m = run.machine
    if not observer.completed or not valid_imei(observer.completed[-1].get('ascii', '')):
        return False
    context, descriptor = m.u32(0x030989AC), m.u32(0x030989B0)
    if not (0x03000000 <= context <= 0x031FFFDC
            and 0x03000000 <= descriptor <= 0x031FFFFC):
        return False
    text = observer.completed[-1]['ascii']
    frame, surface = m.display.frames.get('main'), m.display.gui_surface
    returned = next((row for row in reversed(observer.renders)
                     if row['name'] == 'native_ui_render_return'), None)
    return (m.read(descriptor, 4) == bytes.fromhex('47001c03')
            and m.read(context, 16) == (text[:14] + '-' + text[14:]).encode('ascii')
            and returned is not None and m.display.counts['main'] > returned['lcd_captures']
            and m.display.source == 'lcd_gram' and frame is not None and surface is not None
            and frame.raw == decode_gui_surface(m.read(surface.framebuffer, GUI_NATIVE_BYTES)))


def worker(args):
    settings = SimpleNamespace(firmware=args.firmware, config=None, sound_diagnostics=None,
        quantum=None, nvram=args.output/'phone.nv', trace='bootstrap,assertion,cpu',
        host_config=None, host_set=['timing_mode=deterministic'], max_quanta=100000,
        timeout=args.timeout)
    original = milestones.OT715Machine
    milestones.OT715Machine = lambda *a, profile, **kw: original(
        *a, profile=replace(profile, sim_inserted=args.sim), **kw)
    try:
        run = Run(settings, args.output)
    finally:
        milestones.OT715Machine = original
    observer, window, template_trace = None, None, None
    success, error, evidence = False, None, {}
    try:
        if args.load_ready is None:
            run.until(run.home_visible if args.sim else lambda: ready_no_sim(run), 'native-ready')
        else:
            clone = load_state(run.machine, args.load_ready)
            dispose(run.machine)
            # Keep a normally instrumented Run on the restored native phone.
            # Restored device sinks keep the template's trace callable. Keep
            # it live until the clone has retired; child instrumentation has
            # its own report directory without redirecting device history.
            template_trace = run.trace
            replacement_dir = args.output/'restored'
            clone.flash.path, clone.display.output_dir = replacement_dir/'phone.nv', replacement_dir
            settings.nvram = clone.flash.path
            run = Run(settings, replacement_dir, machine=clone)
        if args.save_ready is not None:
            save_state(run.machine, args.save_ready)
        observer = IdentityObserver(run)
        window = OT715Window(run.machine.display, run.machine.keypad,
                             scale=1, sim=run.machine.sim_card)
        window.pg.event.clear()
        before = len(run.events)
        first_tick = run.machine.time
        first_quanta = run.machine.quanta
        started = time.monotonic()
        next_key = 0
        for index in range(args.input_quanta):
            if next_key < len(SEQUENCE) and (args.click_gap_quanta == 0
                    or index >= next_key * args.click_gap_quanta):
                while next_key < len(SEQUENCE):
                    post_click(window, SEQUENCE[next_key])
                    next_key += 1
                    if args.click_gap_quanta:
                        break
            result = run.machine.run(1, ui=window)
            if result != 'budget_exhausted':
                raise RuntimeError(f'Original firmware stopped: {result}')
            if (visible_identity(run, observer)
                    and delivered_logicals(run.events[before:], 0x1682) == EXPECTED_LOGICALS):
                break
            if time.monotonic() - started > args.timeout:
                raise RuntimeError('Input validation host budget exhausted')
        run.capture('rapid-keypad-result')
        rows = [e for e in run.events[before:] if e['name'] == 'ui_key']
        seen = delivered_logicals(rows, 0x1680)
        released = delivered_logicals(rows, 0x1682)
        visible = visible_identity(run, observer)
        success = (seen == EXPECTED_LOGICALS and released == EXPECTED_LOGICALS and visible)
        evidence = dict(sequence=SEQUENCE, click_gap_quanta=args.click_gap_quanta,
            native_press_logicals=seen,
            native_release_logicals=released,
            all_native_input=rows, identity_visible=visible,
            identity_values=[row['ascii'] for row in observer.completed],
            identity_events=observer.events, guest_ticks=run.machine.time-first_tick,
            input_quanta=run.machine.quanta-first_quanta,
            host_seconds=time.monotonic()-started,
            load_ready=None if args.load_ready is None else str(args.load_ready.resolve()))
    except Exception as exc:
        error = str(exc)
    finally:
        if window is not None:
            window.close()
        if observer is not None:
            observer.close()
        report = run.close(success=success, extra=dict(error=error, fast_keypad=evidence))
        if template_trace is not None:
            template_trace.close()
        (args.output/'fast-keypad.json').write_text(json.dumps(dict(success=success,
            error=error, firmware_sha256=IMAGE_SHA256, **evidence), indent=2), encoding='utf8')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--sim', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--save-ready', type=Path)
    parser.add_argument('--load-ready', type=Path)
    parser.add_argument('--click-gap-quanta', type=int, default=0)
    parser.add_argument('--input-quanta', type=int, default=10000)
    parser.add_argument('--timeout', type=float, default=600)
    args = parser.parse_args(argv)
    if (not args.firmware.is_file() or digest(args.firmware.read_bytes()) != IMAGE_SHA256
            or args.output.exists() or args.timeout <= 0 or args.input_quanta <= 0
            or args.click_gap_quanta < 0):
        parser.error('Use the supported external firmware, a new output directory and positive budgets')
    report = worker(args)
    print(json.dumps(dict(success=report['success'], error=report['error'],
        fast_keypad=report['fast_keypad']), indent=2))
    return 0 if report['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
