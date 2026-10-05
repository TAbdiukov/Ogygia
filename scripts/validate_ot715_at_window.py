"""Exercise the shared OT AT menu, native cable reset and interactive SDL console.

Only original firmware supplies LCD pixels and AT output. Captures use SDL's
dummy driver; this proves SDL event routing, not manual desktop keyboard use.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.session import restart_with_serial_cable
from ot715.state import dispose
from ot715.window import OT715Window
from phoneemu.at_interfaces import ATInterfaceManager
from phoneemu.trace import Trace
from validate_ot715_serial import SerialProbe
from validate_ot715_milestones import home_fields


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timeout', type=float, default=600)
    parser.add_argument('--max-quanta', type=int, default=150000)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    trace = Trace(args.output, 'bootstrap,assertion,async_serial')
    machine = OT715Machine(args.firmware, profile=OT715Profile(sim_inserted=True),
                           trace=trace, output_dir=args.output, nvram=args.output / 'phone.nv',
                           fresh_nvram=True, audio_config={'enabled': True, 'playback': False})
    machine.configure_host({'timing_mode': 'deterministic'})
    machine.display.dump_frames = False
    manager = ATInterfaceManager(machine)
    ui = OT715Window(machine.display, machine.keypad, scale=2, sim=machine.sim_card)
    ui.set_at_interfaces(manager)
    pg = ui.pg
    started = time.monotonic()
    probe = None
    captures, responses = [], []

    def capture(name, terminal=None):
        ui.present()
        path = args.output / (name + '.png')
        pg.image.save(terminal.window.get_surface() if terminal else ui.screen, str(path))
        captures.append(dict(name=name, window=list((terminal.window.get_surface() if terminal else ui.screen).get_size()),
                             original_frame=(machine.display.frames['main'].digest
                                             if 'main' in machine.display.frames else None),
                             endpoints=manager.snapshot()))

    def click(rect):
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            pg.event.post(pg.event.Event(kind, button=1, pos=rect.center))
        return machine.run(1, ui=ui)

    def advance_until(predicate):
        while not predicate():
            if machine.quanta > args.max_quanta or time.monotonic() - started > args.timeout:
                raise RuntimeError('Native UI validation budget exhausted')
            result = machine.run(32, ui=ui)
            if result != 'budget_exhausted':
                raise RuntimeError(f'Original firmware stopped: {result}')

    try:
        advance_until(lambda: home_fields(machine) and machine.display.frames)
        assert click(ui.menu_tabs['interfaces']) == 'budget_exhausted'
        assert manager.availability('wired') and manager.state('wired')['endpoint'] == 'off'
        capture('wired-unavailable')
        result = click(ui.interface_items['wired', 'prepare'])
        assert result == 'attach_at_cable_requested'
        machine = restart_with_serial_cable(machine)
        machine.configure_host({'timing_mode': 'deterministic'})
        machine.display.dump_frames = False
        ui.rebind(machine.display, machine.keypad, sim=machine.sim_card)
        ui.set_at_interfaces(manager)
        assert manager.state('wired')['endpoint'] == 'off' and manager.availability('wired') is None
        probe = SerialProbe(machine)
        advance_until(lambda: machine.wired_serial.enabled and probe.counts['at_ready'] and home_fields(machine))
        assert click(ui.menu_tabs['interfaces']) == 'budget_exhausted'
        capture('wired-available')
        assert click(ui.interface_items['wired', 'console']) == 'budget_exhausted'
        terminal = manager._endpoints['wired'][1]
        first_window = terminal.window_id
        manager.enable_console('wired')
        assert manager._endpoints['wired'][1].window_id == first_window
        for command in ('AT', 'AT+CGMI'):
            before = dict(probe.counts)
            start = len(terminal.output)
            pg.event.post(pg.event.Event(pg.TEXTINPUT, text=command, window=terminal.window))
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, window=terminal.window))
            advance_until(lambda: b'\r\nOK\r\n' in terminal.output[start:])
            response = bytes(terminal.output[start:])
            calls = {name: probe.counts[name] - before.get(name, 0)
                     for name in ('at_rx', 'at_line', 'at_parser', 'at_tx')}
            assert all(calls.values())
            responses.append(dict(command=command, response=response.decode('latin1'), native_calls=calls))
        assert b'ALCATEL' in terminal.output
        assert not machine.keypad.held_keys and not ui.keymap.pressed
        capture('wired-at-console', terminal)
        click(ui.menu_tabs['interfaces'])
        capture('wired-console-active')
        pg.event.post(pg.event.Event(pg.WINDOWCLOSE, window=terminal.window))
        assert machine.run(1, ui=ui) == 'budget_exhausted'
        assert not ui.closed and manager.state('wired')['endpoint'] == 'off'
        assert machine.run(1, ui=ui) == 'budget_exhausted'
        if not ui.menu_open:
            click(ui.menu_tabs['interfaces'])
        capture('wired-console-closed')
        occupied = socket.socket()
        occupied.bind(('127.0.0.1', 0))
        occupied.listen(1)
        try:
            manager.set_socket_settings('wired', '127.0.0.1', occupied.getsockname()[1])
            click(ui.interface_items['wired', 'socket'])
            assert manager.state('wired')['endpoint'] == 'off' and ui.interface_error
            capture('wired-socket-error')
        finally:
            occupied.close()
        click(ui.interface_items['wired', 'settings'])
        capture('wired-socket-settings')
        click(ui.socket_cancel_rect)
        manager.set_socket_settings('wired', '127.0.0.1', 0)
        click(ui.interface_items['wired', 'socket'])
        assert manager.state('wired')['endpoint'] == 'socket'
        capture('wired-socket-listening')
        result = dict(passed=True, firmware_sha256=machine.firmware.sha256,
                      wall_seconds=time.monotonic() - started, captures=captures, responses=responses,
                      policy='Hidden SDL events; original firmware LCD and UART RX/parser/TX observations')
        (args.output / 'validation.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        print('OT715_AT_WINDOW_PASS', json.dumps(responses), flush=True)
    finally:
        if probe is not None:
            probe.close()
        ui.close()
        dispose(machine)
        trace.close()


if __name__ == '__main__':
    main()
