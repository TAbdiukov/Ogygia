"""Normal virtual wire and native UART/AT acceptance from external states."""
import json
import os
from pathlib import Path
import re
import socket

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.uart import RX_IDLE_TICKS, UART_BASES, UARTChannel
from ot208.uart_interface import WiredATInterface
from phoneemu.at_interfaces import ATInterfaceManager
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state


def test_wire_causes_follow_fifo_gap_and_transmitter_state():
    port = UARTChannel(UART_BASES[0])
    base = port.base
    port.write(base + 0xC, 2, 3)
    port.write(base + 8, 2, 0x47)
    port.write(base + 4, 2, 0xF)
    assert port.accept_wire(b'AT\r', line=6, tick=100) == 3
    assert port.wire_deadline(100) == 100 + RX_IDLE_TICKS
    assert port.read_wire_iir(base + 8, 2, 100) == 2
    assert port.read_wire_iir(base + 8, 2, 100 + RX_IDLE_TICKS - 1) == 1
    with pytest.raises(Trap, match='width=1'):
        port.read_wire_iir(base + 8, 1, 100 + RX_IDLE_TICKS)
    assert port.read_wire_iir(base + 8, 2, 100 + RX_IDLE_TICKS) == 12
    assert bytes(port.read(base, 2) for _ in range(3)) == b'AT\r'
    assert port.wire['rx_deadline'] is None

    port.write(base, 2, 65)
    assert port.accept_wire(b'0123456789abcdefg', line=6, tick=20000) == 16
    assert port.wire_deadline(20000) is None
    assert port.read_wire_iir(base + 8, 2, 20000) == 4
    assert bytes(port.read(base, 2) for _ in range(16)) == b'0123456789abcdef'
    assert port.read_wire_iir(base + 8, 2, 20000) == 2
    assert port.read_wire_iir(base + 8, 2, 20000) == 1


def _phone(inserted):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    source = os.environ.get('OT208_NTS_STANDBY_RUN' if inserted else 'OT208_HOME_RETURN_RUN')
    if not firmware or not source:
        pytest.skip('external unlocked firmware and genuine idle state required')
    root = Path(source)
    diagnostic = root / ('diagnostic.json' if inserted else 'home-diagnostic.json')
    archive = root / ('state.ppst' if inserted else 'home-return.ppst')
    profile = OT208Profile(**json.loads(diagnostic.read_text())['settings'])
    return load_state(OT208Machine(firmware, profile), archive)


def _exchange(machine, manager, host, data, terminator):
    host.sendall(data)
    result = bytearray()
    for _ in range(200):
        manager.poll()
        assert machine.run(1, quantum=4096) == 'budget_exhausted'
        manager.poll()
        while True:
            try:
                chunk = host.recv(4096)
            except BlockingIOError:
                break
            assert chunk
            result += chunk
        if terminator in result:
            return bytes(result)
    pytest.fail(f'Native UART did not return {terminator!r}: {result!r}')


@pytest.mark.parametrize('inserted', [False, True])
def test_native_wired_at_and_raw_port_from_standby(inserted):
    machine = _phone(inserted)
    manager = ATInterfaceManager(machine)
    ok, error = b'\r\nOK\r\n', b'\r\nERROR\r\n'
    try:
        address = manager.enable_socket('wired', '127.0.0.1', 0)
        with pytest.raises(ValueError, match='UART 0|Wired AT|hardware'):
            manager.enable_socket('uart0', '127.0.0.1', 0)
        with socket.create_connection(address, timeout=3) as host:
            host.setblocking(False)
            assert b'AT\r' + ok in _exchange(machine, manager, host, b'AT\r', ok)
            assert b'+CGMI: Alcatel' in _exchange(machine, manager, host, b'AT+CGMI\r', ok)
            assert b'OT-208' in _exchange(machine, manager, host, b'ATI\r', ok)
            assert re.search(rb'\r\n\d{15}\r\n', _exchange(machine, manager, host, b'AT+CGSN\r', ok))
            assert error in _exchange(machine, manager, host, b'AT+ZZNOTACOMMAND\r', error)
            if inserted:
                assert b'+CPIN:' in _exchange(machine, manager, host, b'AT+CPIN?\r', ok)
            else:
                assert error in _exchange(machine, manager, host, b'AT+CPIN?\r', error)
        if not inserted:
            raw = manager.enable_socket('uart1', '127.0.0.1', 0)
            with socket.create_connection(raw, timeout=3) as host:
                host.sendall(b'\x01\x80\xff123')
                for _ in range(100):
                    manager.poll()
                    assert machine.run(1, quantum=4096) == 'budget_exhausted'
                    if machine.read(0x41FC8, 6) == b'\x01\x80\xff123':
                        break
                assert machine.read(0x41FC8, 6) == b'\x01\x80\xff123'
                assert not machine.uarts.channels[1].rx
    finally:
        manager.close()


def test_partial_native_wire_state_can_resume_with_a_new_endpoint(tmp_path):
    machine = _phone(False)
    adapter = WiredATInterface(machine)
    assert adapter.receive(b'A') == 1
    assert machine.run(1, quantum=32) == 'budget_exhausted'
    port = machine.uarts.channels[0]
    assert bytes(port.rx) == b'A' and port.wire['rx_deadline'] > machine.device_clock()
    path = tmp_path / 'pending-at.ppst'
    save_state(machine, path)
    restored = load_state(OT208Machine(machine.firmware.path, machine.profile), path)
    assert restored.uarts.snapshot() == machine.uarts.snapshot()
    manager = ATInterfaceManager(restored)
    try:
        address = manager.enable_socket('wired', '127.0.0.1', 0)
        with socket.create_connection(address, timeout=3) as host:
            host.setblocking(False)
            ok = b'\r\nOK\r\n'
            assert b'AT\r' + ok in _exchange(restored, manager, host, b'T\r', ok)
    finally:
        manager.close()


def test_wired_input_waits_at_the_native_startup_logo():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    state = os.environ.get('OT208_NTS_SIM_NATIVE_STATE')
    if not firmware or not state:
        pytest.skip('external unlocked firmware and NTS startup capture required')
    archive = Path(state)
    profile = OT208Profile(**json.loads(archive.with_name('diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, profile), archive)
    assert machine.lcd.transfer_count == 1
    assert machine.read(0xF763, 1) == b'\x04'
    assert machine.u32(0x6BDB4) == 0x6BDB8
    port = machine.uarts.channels[0]
    assert port.native_wire_configured
    assert WiredATInterface(machine).receive(b'AT+CGMI\r') == 0
    assert port.wire is None and not port.rx
