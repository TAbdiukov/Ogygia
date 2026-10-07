"""Fresh native full-battery and physical hash-key regression; external image only.

Observe original service/UI state and captures, then exercise normal and held
contacts. No RAM/MMIO writes, high-level keys or timer replacements are used.
Diagnostic callbacks/captures cost host work; this is not a speed benchmark.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from types import SimpleNamespace

from measure_ot715_boot import source_identity
from validate_ot715_milestones import (IMAGE_SHA256, Run, digest,
                                      native_contact_admission, release_consumed)
from ot715.state import dispose
from phoneemu.savestates import load_state, save_state


def battery_state(machine):
    provider = machine.virtual_battery
    pointer = provider.last_output
    if pointer is None or not 0x0300000C <= pointer <= 0x031FFFF4:
        raise RuntimeError('Original battery reporting did not produce its service record')
    record = machine.read(pointer - 12, 24)
    return dict(percentage=record[12], flags=record[18], fault_state=record[20],
                ui_timer_mode=machine.read(0x030AABAE, 1)[0],
                ui_indicator=machine.read(0x030E25F1, 1)[0],
                factory_validity=machine.read(provider.VALIDITY, 1)[0],
                analog_state=machine.read(provider.ANALOG_STATE, 1)[0],
                voltage_status=machine.read(provider.STATE, 1)[0])


def require_full(machine):
    value = battery_state(machine)
    # Original calibrated presence/summary handlers produce 0x42; the old
    # substituted presence report used 0x0A and is no longer this board state.
    expected = dict(percentage=100, flags=0x42, fault_state=0, ui_timer_mode=0,
                    ui_indicator=3, factory_validity=1, analog_state=7,
                    voltage_status=0)
    if value != expected:
        raise RuntimeError(f'Original full/nonblinking battery state differs: {value}')
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timeout', type=float, default=600)
    args = parser.parse_args(argv)
    if (not args.firmware.is_file() or digest(args.firmware.read_bytes()) != IMAGE_SHA256
            or args.timeout <= 0 or args.output.exists()):
        parser.error('Use the supported external image, positive timeout and a new output directory')
    source = source_identity()
    settings = SimpleNamespace(firmware=args.firmware, config=None, sound_diagnostics=None,
        quantum=None, nvram=args.output/'phone.nv', trace='bootstrap,assertion,cpu',
        host_config=None, host_set=['timing_mode=deterministic'],
        max_quanta=100000, timeout=args.timeout)
    run = Run(settings, args.output)
    checks, clone = [], None
    success, error = False, None
    try:
        run.until(run.home_visible, 'native-home-full-battery')
        icon = None
        for seconds in range(5):
            if seconds:
                start = run.machine.time
                while run.machine.time - start < 1734:  # >=1 second of 5200/3 board ticks.
                    run.advance()
            checks.append(dict(seconds_after_home=seconds, stamp=run.boot._stamp(),
                               state=require_full(run.machine)))
            run.capture(f'full-battery-{seconds}s')
            frame = run.machine.display.frames['main']
            if run.machine.display.source != 'lcd_gram' or frame.image.size != (100, 150):
                raise RuntimeError('Battery icon check requires the original 100x150 LCD output')
            current = frame.image.crop((0, 138, 17, 150)).tobytes()
            if icon is not None and current != icon:
                raise RuntimeError('Native Home battery icon changed during the bounded idle check')
            icon = current
        for index in range(3):
            run.contact('#', f'home-hash-{index}')
        # Also exercise carousel and dial-entry/return. The display state-one
        # path is reached by original input code, never written by this tool.
        for index, key in enumerate(('select', '#', 'down', '#', 'back', '1', '#', 'back')):
            run.contact(key, f'contact-{index}-' + ('hash' if key == '#' else key))
        while not native_contact_admission(run.machine)['ready']:
            run.advance()
        held_events = len(run.events)
        guard = run.machine.factory_fallback.display_timer_resources
        held_requests = guard.timer_requests
        if not run.machine.keypad.press('#'):
            raise RuntimeError('Physical held hash contact failed')
        try:
            start = run.machine.time
            while run.machine.time - start < 1734:
                run.advance()
        finally:
            run.machine.keypad.release('#')
        start = run.machine.time
        while run.machine.time - start < 1734:
            run.advance()
        run.capture('held-hash-released')
        if (guard.loads != guard.timer_requests or guard.timer_requests <= held_requests
                or guard.snapshot()['active']):
            raise RuntimeError(f'Original display130C route was not completed: {guard.snapshot()}')
        events = run.events[held_events:]
        if (not any(e['name'] == 'ui_key' and e['logical'] == 11 and e['event_id'] == 0x1680
                    and e['flags'] == 8 for e in events)
                or not release_consumed(events, 11, ui=True)):
            raise RuntimeError('Original UI did not consume the held hash press and release')
        require_full(run.machine)
        path = args.output/'native-battery-hash.ppst'
        save_state(run.machine, path)
        clone = load_state(run.machine, path)
        if (clone.virtual_battery.snapshot() != run.machine.virtual_battery.snapshot()
                or clone.factory_fallback.display_timer_resources.snapshot() != guard.snapshot()):
            raise RuntimeError('Native archive did not retain battery/display ownership')
        if clone.run(20) != 'budget_exhausted':
            raise RuntimeError('Restored native phone did not continue')
        require_full(clone)
        if source_identity() != source:
            raise RuntimeError('Source changed during validation')
        success = True
    except Exception as exc:
        error = str(exc)
    finally:
        if clone is not None:
            dispose(clone)
        run.close(success=success, extra=dict(error=error, source=source, battery_checks=checks,
            virtual_battery=run.machine.virtual_battery.snapshot(),
            display_timer_resource=run.machine.factory_fallback.display_timer_resources.snapshot()))
    if not success:
        raise RuntimeError(error)
    print('Native full battery, physical/held hash, display timer and archive continuation passed')


if __name__ == '__main__':
    main()
