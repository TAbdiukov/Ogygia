"""Device-local UART clocks, IRQ wiring and live serial state restoration."""
from contextlib import nullcontext
import json
import socket
import zipfile

import pytest

from ot715.machine import OT715Machine
from ot715.pacing import bounded_board_ticks
from ot715.profile import OT715Profile
from ot715.session import restart_phone
from ot715.state import configuration, dispose
from phoneemu.savestates import load_state, save_state
from phoneemu.at_interfaces import ATInterfaceManager
from test_ot715_sim_integration import firmware  # noqa: F401


def configure(port, control=0x79):
    port.write(port.DIVISOR_LOW, 1, 0x29)
    port.write(port.DIVISOR_HIGH, 1, 0)
    port.write(port.LINE_CONTROL, 1, 0x70)
    port.write(port.CONTROL, 1, control)


@pytest.mark.parametrize('port_name,tx,rx', [('wired_serial', 25, 24), ('async_serial', 27, 26)])
def test_original_split_irq_sources_remain_masked_until_native_controller_unmasks(
        firmware, tmp_path, port_name, tx, rx):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python')
    try:
        port = getattr(machine, port_name)
        configure(port)
        assert machine.irq.pending & (1 << tx)
        assert not machine.irq.irq_asserted
        machine.irq.write(0x06002894, 2, (1 << tx) >> 16)
        assert machine.irq.irq_asserted
        port.write(port.CONTROL, 1, 0x51)  # Disable TIE; keep RX and timeout.
        assert not machine.irq.pending & (1 << tx)
        assert port.receive(b'AT\r') == 3
        port.advance(20)
        assert machine.irq.pending & (1 << rx)
        assert not machine.irq.irq_asserted
        machine.irq.write(0x06002894, 2, (1 << rx) >> 16)
        assert machine.irq.irq_asserted
        assert bytes(port.read(port.DATA, 1) for _ in range(3)) == b'AT\r'
        assert not machine.irq.pending & (1 << rx)
    finally:
        dispose(machine)


def test_uart_deadlines_bound_elapsed_catchup_and_reads_never_move_time(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python')
    try:
        port = machine.wired_serial
        configure(port)
        port.write(port.DATA, 1, 0x41)
        due = port.tx_due
        assert 0 < bounded_board_ticks(machine, 100) <= due - port.ticks
        before = machine.time, port.ticks, port.tx_due
        for _ in range(5):
            port.read(port.FLAGS, 1)
            port.read(port.INTERRUPT_STATE, 1)
        assert (machine.time, port.ticks, port.tx_due) == before
        port.advance(due - port.ticks)
        assert port.drain_tx() == b'A'
    finally:
        dispose(machine)


def assert_cable_state(machine, enabled):
    assert machine.profile.serial_cable is enabled
    assert machine.wired_serial.modem_inputs == (3 if enabled else 0)
    assert machine.serial.endpoint.board_status0 == (0x40 if enabled else 0)
    assert (machine.serial_accessory_pins is not None) is enabled
    assert (machine.factory_fallback.serial_accessory is not None) is enabled
    if enabled:
        assert machine.serial.endpoint.adc_samples[7] == 1023
        machine.serial_accessory_pins.validate_state()
        machine.factory_fallback.serial_accessory.validate()
    else:
        assert 7 not in machine.serial.endpoint.adc_samples


@pytest.mark.parametrize('cable', [False, True], ids=['no-cable', 'virtual-cable'])
def test_serial_inflight_state_roundtrip_retains_guest_not_socket(firmware, tmp_path, cable):
    original = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                           profile=OT715Profile(serial_cable=cable))
    restored = None
    try:
        assert_cable_state(original, cable)
        if cable:
            original.serial_accessory_pins.write(0x06008084, 2, 0x8003)
            original.serial_accessory_pins.write(0x06008090, 2, 2)
        configure(original.wired_serial)
        configure(original.async_serial, 0x7B)
        original.wired_serial.write(original.wired_serial.DATA, 1, ord('X'))
        assert original.wired_serial.receive(b'AT\r') == 3
        interfaces = ATInterfaceManager(original)
        address = interfaces.enable_socket('wired', port=0) if cable else None
        connection = socket.create_connection(address) if cable else nullcontext()
        with connection:
            if cable:
                interfaces.poll()
                assert interfaces.state('wired')['connected']
            path = tmp_path / 'uart.ppst'
            save_state(original, path)
            with zipfile.ZipFile(path) as archive:
                manifest = json.loads(archive.read('manifest.json'))
                assert 'ATInterfaceManager' not in json.dumps(manifest)
                assert 'ATSocket' not in json.dumps(manifest)
            restored = load_state(original, path)
            assert restored.at_interfaces is None
            assert_cable_state(restored, cable)
            assert restored.wired_serial.snapshot() == original.wired_serial.snapshot()
            assert restored.async_serial.snapshot() == original.async_serial.snapshot()
            assert restored.irq.snapshot() == original.irq.snapshot()
            if cable:
                assert restored.serial_accessory_pins.snapshot() == original.serial_accessory_pins.snapshot()
                assert restored.factory_fallback.serial_accessory.snapshot() == original.factory_fallback.serial_accessory.snapshot()
            interfaces.rebind(restored)
            assert original.at_interfaces is None
            assert restored.at_interfaces is interfaces
            assert interfaces.state('wired')['endpoint'] == 'off'
            assert not interfaces.state('wired')['connected']
            for port_name in ('wired_serial', 'async_serial'):
                a, b = getattr(original, port_name), getattr(restored, port_name)
                a.advance(20); b.advance(20)
                assert a.snapshot() == b.snapshot()
                assert a.drain_tx() == b.drain_tx()
            assert bytes(restored.wired_serial.read(restored.wired_serial.DATA, 1)
                         for _ in range(3)) == b'AT\r'
    finally:
        if restored is not None: dispose(restored)
        dispose(original)


@pytest.mark.parametrize('cable', [False, True], ids=['no-cable', 'virtual-cable'])
def test_reset_closes_endpoint_and_starts_fresh_uart_and_client(firmware, tmp_path, cable):
    original = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                           profile=OT715Profile(serial_cable=cable))
    current = original
    try:
        configure(original.wired_serial)
        original.wired_serial.receive(b'old')
        interfaces = ATInterfaceManager(original)
        address = interfaces.enable_socket('wired', port=0) if cable else None
        connection = socket.create_connection(address) if cable else nullcontext()
        with connection:
            if cable:
                interfaces.poll()
                assert interfaces.state('wired')['connected']
            current = restart_phone(original)
            assert original.at_interfaces is None
            assert current.at_interfaces is interfaces
            assert interfaces.state('wired')['endpoint'] == 'off'
            assert not interfaces.state('wired')['connected']
            if cable:
                with pytest.raises(OSError):
                    socket.create_connection(address, timeout=0.2)
            assert current.wired_serial.ticks == 0
            assert current.wired_serial.read(current.wired_serial.FLAGS, 1) == 0x90 | (3 if cable else 0)
            assert current.time == 0 and current.cpu.reg(15) == 0
            assert_cable_state(current, cable)
            if cable:
                assert current.serial_accessory_pins.registers == {}
                assert current.factory_fallback.serial_accessory.classifications == 0
    finally:
        dispose(current)


def test_old_idle_only_uart_states_have_explicit_incompatible_policy(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python')
    try:
        assert configuration(machine)['asynchronous_serial_model'] == 'dual-pl010-byte-v1'
    finally:
        dispose(machine)


def test_cable_guard_pending_data_records_survive_state_graph(firmware, tmp_path):
    """Data-graph fixture; this does not claim a completed native AT transaction."""
    original = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                           profile=OT715Profile(serial_cable=True))
    restored = None
    try:
        guard = original.factory_fallback.serial_accessory
        # Represent the allowed record shape of an acquired, not-yet-consumed
        # ADC result; validation checks its range/generation rather than HLE
        # converting it into a completed classification or UART session.
        guard._acquired = dict(packet=0x0300B168, generation=b'\x01\0')
        guard.validate()
        path = tmp_path / 'acquired-cable.ppst'
        save_state(original, path)
        restored = load_state(original, path)
        assert_cable_state(restored, True)
        clone = restored.factory_fallback.serial_accessory
        assert clone._acquired == guard._acquired
        assert clone._acquired is not guard._acquired
        assert clone._call is None and clone.classifications == 0
        assert clone.machine is restored and clone.fallback is restored.factory_fallback
        clone.validate()
    finally:
        if restored is not None: dispose(restored)
        dispose(original)


@pytest.mark.parametrize('kind', ['uart-base', 'uart-inputs', 'gpio-mode', 'gpio-enabled', 'guard-counter'])
def test_invalid_cable_uart_and_accessory_archives_leave_running_phone_unchanged(
        firmware, tmp_path, kind):
    from hashlib import sha256
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                          profile=OT715Profile(serial_cable=True))
    try:
        configure(machine.wired_serial)
        machine.wired_serial.receive(b'AT\r')
        machine.serial_accessory_pins.write(0x06008084, 2, 3)
        before = (machine.cpu.snapshot(), machine.irq.snapshot(), machine.wired_serial.snapshot(),
                  machine.serial_accessory_pins.snapshot(),
                  machine.factory_fallback.serial_accessory.snapshot(), sha256(machine.flash.data).hexdigest())
        path = tmp_path / 'invalid-cable.ppst'
        save_state(machine, path)
        with zipfile.ZipFile(path) as archive:
            files = {entry.filename: archive.read(entry.filename) for entry in archive.infolist()}
        manifest = json.loads(files['manifest.json'])
        cls = ('ot715.async_serial.AsyncSerialPort' if kind.startswith('uart') else
               'ot715.serial_accessory.SerialAccessoryGuard' if kind == 'guard-counter' else
               'ot715.serial_accessory.SerialAccessoryPins')
        nodes = [node for node in manifest['graph']['nodes'] if node.get('cls') == cls]
        if kind.startswith('uart'):
            node = next(node for node in nodes if node['attrs']['BASE'] == 0x0600A000)
            node['attrs']['BASE' if kind == 'uart-base' else 'modem_inputs'] = (
                0x0600A800 if kind == 'uart-base' else 8)
        elif kind == 'gpio-enabled':
            nodes[0]['attrs']['enabled'] = False
        elif kind == 'guard-counter':
            nodes[0]['attrs']['classifications'] = -1
        else:
            index = nodes[0]['attrs']['registers']['ref']
            register_dict = manifest['graph']['nodes'][index]
            register_dict['items'][0][1] = 0x8000
        files['manifest.json'] = json.dumps(manifest).encode('utf8')
        with zipfile.ZipFile(path, 'w') as archive:
            for name, data in files.items(): archive.writestr(name, data)
        with pytest.raises(ValueError, match='Saved OT715 UART|saved OT715 serial|virtual cable|Invalid saved guest state'):
            load_state(machine, path)
        after = (machine.cpu.snapshot(), machine.irq.snapshot(), machine.wired_serial.snapshot(),
                 machine.serial_accessory_pins.snapshot(),
                 machine.factory_fallback.serial_accessory.snapshot(), sha256(machine.flash.data).hexdigest())
        assert after == before
    finally:
        dispose(machine)
