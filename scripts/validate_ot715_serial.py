"""Fresh native Infrared lifecycle and wired AT proof; external firmware only.

The socket carries bytes, and every response must traverse original RX, parser
and TX functions. No guest calls, buffers, instructions or GUI bits are injected.
"""
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import socket
import time

from ot715.profile import load_profile
from ot715.state import dispose
from phoneemu.savestates import load_state, save_state
from phoneemu.at_interfaces import ATInterfaceManager
from validate_ot715_milestones import Run, digest, PROTECTED_OFFSET, IMAGE_SHA256
from ot715_infrared_expiry import shorten_infrared_expiry, MANAGER


PROBES = {
    0x03C20FDA: 'cable_detect', 0x03C2034E: 'adc9_request',
    0x03C20442: 'adc9_reply', 0x03DF1ABC: 'wired_attach',
    0x03E25CA6: 'wired_open', 0x03C4C1E0: 'at_rx',
    0x03C4D57C: 'at_line', 0x03C4C0A4: 'at_parser',
    0x03C4B938: 'at_tx', 0x03C1F208: 'infrared_open',
    0x03C1F26E: 'infrared_close',
    0x03C64888: 'at_ready', 0x03DED3C8: 'timer_arm',
    0x03DB0F76: 'infrared_expiry', 0x03DF1944: 'infrared_close_request',
    0x03DD0EBE: 'popup8', 0x03DD1008: 'popup9',
    0x03DB2668: 'popup8_show_return', 0x03DB2A50: 'popup9_show_return',
}


class SerialProbe:
    def __init__(self, machine):
        self.machine, self.counts, self.events = machine, Counter(), []
        self.hooks = []
        for pc, name in PROBES.items():
            expected = machine.firmware.data[pc - 0x03A00000:pc - 0x03A00000 + 8]
            def observe(uc, address, size, data, name=name, expected=expected):
                if machine.read(address, 8) != expected or not machine.cpu.cpsr & 0x20:
                    raise RuntimeError('Native serial probe code/state changed')
                self.counts[name] += 1
                if len(self.events) < 4096:
                    event = dict(name=name, **machine.context(),
                                 args=[machine.cpu.reg(i) for i in range(4)])
                    if name == 'timer_arm':
                        event['event_id'] = machine.u32(machine.cpu.reg(13))
                    if name == 'at_ready':
                        pointer = machine.cpu.reg(4)
                        if not 0x03000000 <= pointer <= 0x031FFFF4:
                            raise RuntimeError('Native AT ready helper lies outside RAM')
                        event['helper'] = pointer
                        event['helper_bytes'] = machine.read(pointer, 12).hex()
                    if name in ('popup8', 'popup9'):
                        event['lcd_before'] = machine.display.lcd_writes
                        frame = machine.display.frames.get('main')
                        event['frame_before'] = digest(frame.raw) if frame else None
                    if name.endswith('_show_return'):
                        view = machine.u32(0x030989AC)
                        if not 0x03000000 <= view <= 0x031FFF90:
                            raise RuntimeError('Native popup context lies outside RAM')
                        event['view'] = view
                        event['resource'] = int.from_bytes(machine.read(view + 8, 2), 'little')
                    self.events.append(event)
            self.hooks.append(machine._code_hook(observe, pc))

    def close(self):
        for hook in self.hooks: self.machine.uc.hook_del(hook)


def exchange(run, probe, client, command):
    before = dict(probe.counts)
    port = run.machine.wired_serial
    rx, tx = port.rx_consumed, port.tx_completed
    client.sendall(command.encode('ascii') + b'\r')
    client.setblocking(False)
    response = bytearray()
    deadline = run.machine.time + 5200  # Three modeled seconds; not an ARM rate.
    while run.machine.time < deadline:
        run.advance()
        try: data = client.recv(4096)
        except BlockingIOError: data = None
        if data == b'': raise RuntimeError('Native serial client disconnected')
        if data: response.extend(data)
        if b'\r\nOK\r\n' in response or b'\r\nERROR\r\n' in response:
            break
    result = dict(command=command, response=response.decode('ascii', errors='backslashreplace'),
                  time=run.machine.time, rx_consumed=port.rx_consumed-rx,
                  tx_completed=port.tx_completed-tx,
                  native_calls={name: probe.counts[name]-before.get(name, 0)
                                for name in ('at_rx', 'at_line', 'at_parser', 'at_tx')})
    complete = b'\r\nOK\r\n' in response or b'\r\nERROR\r\n' in response
    if (not complete or result['rx_consumed'] != len(command) + 1
            or result['tx_completed'] < len(response)
            or any(not result['native_calls'][name]
                   for name in ('at_rx', 'at_line', 'at_parser', 'at_tx'))):
        raise RuntimeError(f'No complete original AT route for {command}: {result}')
    if b'\r\nOK\r\n' not in response:
        raise RuntimeError(f'Original supported AT query did not return OK: {result}')
    return result


def popup_visible(run, probe, *, name, state, resource, source):
    """Match original popup request, live view and a subsequent native draw."""
    m = run.machine
    requested = next((event for event in reversed(probe.events)
                      if event['name'] == name and event['args'][:3] == [504, 886, resource]), None)
    if requested is None:
        return False
    returned = next((event for event in reversed(probe.events)
                     if event['name'] == name + '_show_return'
                     and event['resource'] == resource
                     and event['emulated_time'] >= requested['emulated_time']), None)
    if returned is None:
        return False
    pointer = m.u32(0x030989B0)
    if not 0x03000000 <= pointer <= 0x031FFFFC:
        return False
    frame = m.display.frames.get('main')
    # This descriptor stores the rendered state followed by its initializer
    # state (159/160), not a popup class byte. Match the original show return
    # and its live resource context rather than inventing a descriptor layout.
    return (m.read(pointer, 2) == state.to_bytes(2, 'little')
            and int.from_bytes(m.read(source, 2), 'little') == resource
            and m.u32(0x030989AC) == returned['view']
            and m.read(returned['view'] + 4, 1) == b'\1'
            and int.from_bytes(m.read(returned['view'] + 8, 2), 'little') == resource
            and m.display.lcd_writes > requested['lcd_before']
            # Repeated notices can draw exactly the same pixels. Original
            # show completion and subsequent LCD writes prove the draw;
            # requiring a different frame would reject a legitimate repeat.
            and frame is not None)


def restored_exchange(run, checkpoint, profile):
    """Reconnect the host and prove native parsing after a complete state load."""
    clone = load_state(run.machine, checkpoint)
    child, probe, success = None, None, False
    try:
        manager = run.machine.at_interfaces
        manager.rebind(clone)
        address = manager.enable_socket('wired', port=0)
        directory = run.output / 'restored-at'
        args = argparse.Namespace(**vars(run.args))
        args.nvram = directory / 'phone.nv'
        clone.flash.path, clone.display.output_dir = args.nvram, directory
        child = Run(args, directory, machine=clone, profile=profile)
        probe = SerialProbe(clone)
        with socket.create_connection(address) as client:
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            result = exchange(child, probe, client, 'AT')
        success = True
        return result
    finally:
        if probe is not None: probe.close()
        if child is not None:
            child.close(success=success)
        else:
            dispose(clone)


def restored_infrared_expiry(run, checkpoint, profile, native_delay):
    """An armed native timeout must still close the saved port after load."""
    clone = load_state(run.machine, checkpoint)
    child, probe, success = None, None, False
    try:
        directory = run.output / 'restored-infrared'
        args = argparse.Namespace(**vars(run.args))
        args.nvram = directory / 'phone.nv'
        clone.flash.path, clone.display.output_dir = args.nvram, directory
        child = Run(args, directory, machine=clone, profile=profile)
        probe = SerialProbe(clone)
        while clone.read(MANAGER, 4) != b'\0' * 4 or clone.u32(MANAGER + 20) <= 1:
            child.advance()
        result = shorten_infrared_expiry(clone, native_delay=native_delay)
        child.until(lambda: not clone.async_serial.infrared
                    and probe.counts['infrared_expiry'] and probe.counts['infrared_close']
                    and clone.u32(0x030AAE2C) == 0, 'restored-native-deactivation')
        child.until(lambda: popup_visible(child, probe, name='popup9', state=399,
                    resource=1600, source=0x030AA058), 'restored-deactivation-notice')
        result['native_counts'] = dict(probe.counts)
        success = True
        return result
    finally:
        if probe is not None: probe.close()
        if child is not None:
            child.close(success=success)
        else:
            dispose(clone)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True, help='New private evidence directory')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--no-cable', action='store_true', help='Infrared-only run')
    parser.add_argument('--no-sim', action='store_true')
    parser.add_argument('--cycles', type=int, default=3, help='Native Infrared expiry/reactivation cycles')
    parser.add_argument('--timeout', type=float, default=600)
    parser.add_argument('--max-quanta', type=int, default=150000)
    parser.add_argument('--trace', default='bootstrap,assertion,cpu,async_serial')
    args = parser.parse_args()
    if args.cycles <= 0 or args.timeout <= 0 or args.max_quanta <= 0:
        parser.error('Budgets must be positive')
    if not args.firmware.is_file() or digest(args.firmware.read_bytes()) != IMAGE_SHA256:
        parser.error('Provide the supported external KK188451 raw firmware image')
    if args.output.exists():
        parser.error('Output must be a new directory; existing captures are preserved')
    args.nvram = args.output/'phone.nv'
    args.sound_diagnostics, args.quantum, args.host_config = None, None, None
    args.host_set = ['timing_mode=deterministic']
    profile = replace(load_profile(args.config), sim_inserted=not args.no_sim,
                      serial_cable=not args.no_cable)
    run = Run(args, args.output, profile=profile)
    probe = SerialProbe(run.machine)
    responses, cycles, success = [], [], False
    restored_response = None
    restored_expiry = None
    protected_before = digest(bytes(run.machine.flash.data[PROTECTED_OFFSET:]))
    image_before = digest(args.firmware.read_bytes())
    started = time.monotonic()
    try:
        # No-SIM warning UI need not be dismissed to test the independent
        # wired AT task; do not inject UI state merely to manufacture Home.
        if not args.no_sim or args.no_cable:
            run.until(run.home_visible, 'native-home')
        if not args.no_cable:
            run.until(lambda: run.machine.wired_serial.enabled and probe.counts['at_ready'],
                      'native-wired-ready')
            save_state(run.machine, args.output/'wired-ready.ppst')
            manager = ATInterfaceManager(run.machine)
            address = manager.enable_socket('wired', port=0)
            with socket.create_connection(address) as client:
                client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                for command in ('AT', 'AT+CGMI', 'AT+CGMM', 'AT+CGMR', 'AT+CGSN'):
                    responses.append(exchange(run, probe, client, command))
            run.capture('native-at-queries')
            checkpoint = args.output/'wired-at.ppst'
            save_state(run.machine, checkpoint)
            restored_response = restored_exchange(run, checkpoint, profile)
        else:
            run.contact('select', 'carousel')
            for index in range(4): run.contact('down', f'tools-{index+1}')
            run.contact('select', 'tools')
        for index in range(args.cycles if args.no_cable else 0):
            before = probe.counts['infrared_open']
            run.choose_menu_entry(109, f'infrared-{index+1}')
            run.until(lambda: run.machine.async_serial.infrared
                      and probe.counts['infrared_open'] > before, f'infrared-{index+1}-enabled')
            for _ in range(500): run.advance()
            run.until(lambda: popup_visible(run, probe, name='popup8', state=398,
                      resource=1599, source=0x030A9E9C),
                      f'infrared-{index+1}-activation-notice')
            if index == 0: save_state(run.machine, args.output/'infrared-enabled.ppst')
            enabled = run.machine.async_serial.snapshot()
            # C dismisses the notice. Tools109 is activation, not a toggle.
            run.contact('back', f'infrared-{index+1}-notice-back')
            before = probe.counts['infrared_open']
            run.choose_menu_entry(109, f'infrared-{index+1}-already-active')
            for _ in range(100): run.advance()
            if not run.machine.async_serial.infrared or probe.counts['infrared_open'] != before:
                raise RuntimeError('Native already-active selection restarted/disabled Infrared')
            run.until(lambda: popup_visible(run, probe, name='popup8', state=398,
                      resource=2056, source=0x030A9E9C),
                      f'infrared-{index+1}-already-active-notice')
            cycles.append(dict(enabled=enabled, repeated=run.machine.async_serial.snapshot()))
            run.contact('back', f'infrared-{index+1}-already-active-back')
            arm = next(event for event in reversed(probe.events)
                       if event['name'] == 'timer_arm' and event['event_id'] == 62
                       and event['args'][1:] == [4, 0, 0])
            while (run.machine.read(MANAGER, 4) != b'\0' * 4
                   or run.machine.u32(MANAGER + 20) <= 1):
                run.advance()
            cycles[-1]['forced_expiry'] = shorten_infrared_expiry(
                run.machine, native_delay=arm['args'][0])
            before = probe.counts['infrared_close']
            run.until(lambda: not run.machine.async_serial.infrared
                      and probe.counts['infrared_close'] > before
                      and run.machine.u32(0x030AAE2C) == 0,
                      f'infrared-{index+1}-deactivated')
            cycles[-1]['disabled'] = run.machine.async_serial.snapshot()
            for _ in range(100): run.advance()
            run.until(lambda: popup_visible(run, probe, name='popup9', state=399,
                      resource=1600, source=0x030AA058),
                      f'infrared-{index+1}-deactivation-notice')
            run.contact('back', f'infrared-{index+1}-deactivated-notice-back')
        if cycles:
            restored_expiry = restored_infrared_expiry(
                run, args.output/'infrared-enabled.ppst', profile,
                cycles[0]['forced_expiry']['native_delay'])
        if (digest(bytes(run.machine.flash.data[PROTECTED_OFFSET:])) != protected_before
                or digest(args.firmware.read_bytes()) != image_before):
            raise RuntimeError('Serial validation modified protected code/resources or external image')
        success = True
    finally:
        if not success:
            try:
                save_state(run.machine, args.output/'serial-failure.ppst')
            except Exception as error:
                (args.output/'checkpoint-error.txt').write_text(str(error), encoding='utf8')
        report = dict(success=success, firmware_sha256=run.machine.firmware.sha256,
                      validation_tool_sha256={path.name: digest(path.read_bytes()) for path in
                          (Path(__file__), Path(__file__).with_name('ot715_infrared_expiry.py'))},
                      profile=profile.snapshot(), responses=responses, cycles=cycles,
                      restored_response=restored_response,
                      restored_expiry=restored_expiry,
                      protected_before=protected_before,
                      protected_after=digest(bytes(run.machine.flash.data[PROTECTED_OFFSET:])),
                      image_before=image_before, image_after=digest(args.firmware.read_bytes()),
                      native_counts=dict(probe.counts), native_events=probe.events,
                      wall_seconds=time.monotonic()-started)
        (args.output/'serial-report.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        probe.close()
        run.close(success=success, extra={'serial_validation': report})
    print(json.dumps(dict(success=success, responses=responses, cycles=len(cycles)), indent=2))


if __name__ == '__main__': main()
