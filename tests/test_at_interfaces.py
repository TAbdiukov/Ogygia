"""Shared discovery, ownership and real nonblocking TCP lifecycle coverage."""
from collections import deque
from types import SimpleNamespace
import argparse
import io
import socket
import struct
import sys
import time

import pytest

from phoneemu.at_interfaces import (ATChannel, ATInterfaceManager, ATSocket, add_at_arguments,
                                    at_requests, channels_for, list_channels,
                                    socket_settings, validate_requests)


class Port:
    def __init__(self):
        self.rx = bytearray()
        self.tx = deque()
        self.reason = None
        self.resets = 0
        self.capacity = 65536

    def receive(self, data):
        count = min(len(data), self.capacity - len(self.rx))
        self.rx.extend(data[:count])
        return count

    def drain_tx(self, limit):
        return bytes(self.tx.popleft() for _ in range(min(limit, len(self.tx))))

    def unavailable_reason(self):
        return self.reason

    def reset_host_buffers(self):
        self.resets += 1


class Console:
    def __init__(self, channel, on_close):
        self.on_close = on_close
        self.connected = True
        self.last_error = None
        self.closed = False
        self.focuses = 0

    def focus(self):
        self.focuses += 1

    def close(self):
        self.closed = True
        self.connected = False

    def poll(self, port):
        pass

    def handle_event(self, event):
        if event == 'close':
            self.on_close()
            return True
        return False


def channel(name, endpoints=('console', 'stdio', 'socket'), group=None):
    return ATChannel(name, name.title(), endpoints, 'fixture:Port', group)


def manager(channels=(channel('one'), channel('two'))):
    ports = {item.id: Port() for item in channels}
    instance = ATInterfaceManager(SimpleNamespace(model_id='fixture'), channels=channels, adapters=ports)
    instance.set_console_factory(Console)
    return instance, ports


def spin(instance, predicate):
    deadline = time.monotonic() + 2
    while not predicate():
        instance.poll()
        if time.monotonic() >= deadline:
            pytest.fail('AT transport did not progress')
        time.sleep(0.001)


def test_real_contract_discovery_does_not_create_endpoints():
    assert [item.id for item in channels_for('lg-w5200')] == ['native']
    assert [item.id for item in channels_for('alcatel-ot715')] == ['wired']
    assert 'console, stdio, socket' in list_channels('lg-w5200')
    assert 'Attach cable and reboot' in list_channels('alcatel-ot715')
    assert 'infrared' not in list_channels('alcatel-ot715').lower()


def test_empty_future_device_needs_no_shared_model_branch():
    instance, _ = manager(())
    assert instance.channels == ()
    assert instance.snapshot() == {}
    instance.poll()
    instance.close()


def test_startup_rollback_closes_all_started_endpoints_and_preserves_original_error():
    instance, ports = manager((channel('one'), channel('two'), channel('three')))
    consoles = {}

    class FailingClose(Console):
        def close(self):
            super().close()
            raise OSError('First console close failed')

    def factory(capability, on_close):
        if capability.id == 'three':
            raise OSError('Third console creation failed')
        terminal = (FailingClose if capability.id == 'one' else Console)(capability, on_close)
        consoles[capability.id] = terminal
        return terminal

    instance.set_console_factory(factory)
    requests = [(name, 'console', None, None) for name in ('one', 'two', 'three')]
    with pytest.raises(OSError, match='Third console creation failed'):
        instance.start_requests(requests)
    assert consoles['one'].closed and consoles['two'].closed
    assert all(state['endpoint'] == 'off' for state in instance.snapshot().values())
    assert ports['one'].resets == ports['two'].resets == 2
    assert instance.state('one')['last_error'] == 'First console close failed'
    assert instance.state('three')['last_error'] == 'Third console creation failed'


def test_poll_failure_and_close_failure_leave_other_channel_running():
    instance, ports = manager()
    instance.enable_console('one')
    instance.enable_console('two')
    first = instance._endpoints['one'][1]
    second = instance._endpoints['two'][1]
    calls = []

    def poll_failure(port):
        raise ValueError('AT read failed')

    def close_failure():
        first.closed = True
        raise OSError('Console close failed')

    first.poll = poll_failure
    first.close = close_failure
    second.poll = lambda port: calls.append('second poll')
    instance.poll()
    assert calls == ['second poll'] and not second.closed
    assert instance.state('one')['endpoint'] == 'off'
    assert instance.state('one')['last_error'] == 'AT read failed; endpoint cleanup failed: Console close failed'
    assert instance.state('two')['endpoint'] == 'console'
    assert ports['one'].resets == 2
    instance.close()


def test_disabling_attempts_host_buffer_cleanup_when_endpoint_close_fails():
    instance, ports = manager((channel('one'),))
    instance.enable_console('one')
    terminal = instance._endpoints['one'][1]
    calls = []

    def fail_close():
        calls.append('close')
        raise OSError('Console close failed')

    def fail_reset():
        calls.append('reset')
        raise ValueError('Buffer clear failed')

    terminal.close = fail_close
    ports['one'].reset_host_buffers = fail_reset
    with pytest.raises(OSError, match='Console close failed'):
        instance.disable('one')
    assert calls == ['close', 'reset']
    assert instance.state('one')['endpoint'] == 'off'


def test_rebind_keeps_validated_guest_replacement_after_endpoint_close_failure(monkeypatch):
    instance, ports = manager((channel('one'),))
    original = instance.machine
    instance.enable_console('one')
    terminal = instance._endpoints['one'][1]
    replacement = SimpleNamespace(model_id=original.model_id)
    replacement_ports = {'one': Port()}
    monkeypatch.setattr(instance, '_make_adapters', lambda machine: replacement_ports)

    def fail_close():
        terminal.closed = True
        raise OSError('Console close failed')

    terminal.close = fail_close
    instance.rebind(replacement)
    assert instance.machine is replacement and replacement.at_interfaces is instance
    assert original.at_interfaces is None and terminal.closed
    assert instance.state('one')['endpoint'] == 'off'
    assert instance.state('one')['last_error'] == 'Console close failed'
    assert ports['one'].resets == 2 and replacement_ports['one'].resets == 1


@pytest.mark.parametrize('requests,match', [
    ([('missing', 'console', None, None)], 'Unknown'),
    ([('one', 'socket', '127.0.0.1', 1)], 'does not support'),
    ([('one', 'console', None, None)] * 2, 'Duplicate'),
    ([('one', 'console', None, None), ('two', 'console', None, None)], 'exclusive'),
])
def test_static_validation_uses_capabilities(requests, match):
    capabilities = (channel('one', ('console',), 'shared'), channel('two', group='shared'))
    with pytest.raises(ValueError, match=match):
        validate_requests(capabilities, requests)


@pytest.mark.parametrize('encoded', ['native=0', 'native=127.0.0.1:0', 'native=:0', 'native=[::1]:0'])
def test_uniform_cli_socket_request(encoded):
    args = SimpleNamespace(at_console=[], at_socket=[encoded])
    requests = at_requests(args, 'lg-w5200', headless=True)
    assert requests[0][0:2] == ('native', 'socket')
    assert requests[0][3] == 0


@pytest.mark.parametrize('encoded', ['native=', 'native=localhost:4', 'native=127.0.0.1:-1',
                                     'native=127.0.0.1:65536', 'native=127.0.0.1:x', 'native=[::1]0'])
def test_cli_reports_invalid_socket_settings(encoded):
    with pytest.raises(ValueError):
        at_requests(SimpleNamespace(at_console=[], at_socket=[encoded]), 'lg-w5200')


@pytest.mark.parametrize('value,expected', [('native', (None, None)),
                                          ('native=1234', (None, 1234)),
                                          ('native=127.0.0.1:1234', ('127.0.0.1', 1234))])
def test_cli_socket_omitted_settings_follow_shared_preferences(monkeypatch, value, expected):
    from phoneemu import at_interfaces
    requests = at_requests(SimpleNamespace(at_console=[], at_socket=[value]), 'lg-w5200')
    assert requests == [('native', 'socket', *expected)]
    instance, _ = manager((channel('native'),))
    instance.set_socket_settings('native', '192.0.2.1', 8765)
    calls = []

    def socket_factory(port, *, host):
        calls.append((host, port))
        endpoint = Console(None, None)
        endpoint.address = (host, port)
        return endpoint

    monkeypatch.setattr(at_interfaces, 'ATSocket', socket_factory)
    instance.start_requests(requests)
    assert calls == [(expected[0] or '192.0.2.1', expected[1] or 8765)]
    instance.close()


def test_cli_conflicts_and_headless_console_are_actionable():
    with pytest.raises(ValueError, match='Duplicate'):
        at_requests(SimpleNamespace(at_console=['native'], at_socket=['native=0']), 'lg-w5200')
    with pytest.raises(ValueError, match='display'):
        at_requests(SimpleNamespace(at_console=['native'], at_socket=[]), 'lg-w5200', headless=True)
    with pytest.raises(ValueError, match='owns'):
        at_requests(SimpleNamespace(at_console=[], at_socket=['native=0'], at_script='commands.txt'), 'lg-w5200')


@pytest.mark.parametrize('host,port', [('bad', 0), ('127.0.0.1', True), ('127.0.0.1', -1), ('127.0.0.1', 65536)])
def test_socket_setting_types_and_ranges(host, port):
    with pytest.raises(ValueError):
        socket_settings(host, port)


def test_default_is_loopback_non_loopback_requires_explicit_value():
    assert socket_settings('0.0.0.0', 0) == ('0.0.0.0', 0)
    with_socket, _ = manager()
    try:
        assert with_socket.enable_socket('one')[0] == '127.0.0.1'
        assert with_socket.state('one')['address'][1] > 0
    finally:
        with_socket.close()


def test_consoles_focus_and_close_releases_only_one_channel():
    instance, ports = manager()
    instance.enable_console('one')
    terminal = instance._endpoints['one'][1]
    instance.enable_console('one')
    assert terminal.focuses == 1
    instance.enable_socket('two')
    assert instance.handle_event('close')
    assert instance.state('one')['endpoint'] == 'off'
    assert instance.state('two')['endpoint'] == 'socket'
    assert terminal.closed
    instance.enable_console('one')
    instance.close()
    instance.close()
    assert all(state['endpoint'] == 'off' for state in instance.snapshot().values())
    assert ports['one'].resets >= 3


def test_runtime_unavailability_and_exclusivity_match_static_validation():
    instance, ports = manager((channel('one', group='uart'), channel('two', group='uart')))
    ports['one'].reason = 'Firmware port is closed'
    with pytest.raises(ValueError, match='closed'):
        instance.enable_console('one')
    assert instance.state('one')['endpoint'] == 'off'
    ports['one'].reason = None
    instance.enable_console('one')
    assert 'Shares hardware' in instance.availability('two')
    with pytest.raises(ValueError, match='Shares hardware'):
        instance.enable_socket('two')
    ports['one'].reason = 'Port became unavailable'
    instance.poll()
    assert instance.state('one')['endpoint'] == 'off'
    assert instance.state('one')['last_error'] == ports['one'].reason


def test_conflicting_owner_does_not_replace_live_console():
    instance, _ = manager()
    try:
        instance.enable_console('one')
        with pytest.raises(ValueError, match='already'):
            instance.enable_socket('one')
        assert instance.state('one')['endpoint'] == 'console'
    finally:
        instance.close()


def test_port_conflict_leaves_no_partial_endpoint_and_retry_works():
    instance, _ = manager()
    blocker = ATSocket(0)
    try:
        with pytest.raises(OSError):
            instance.enable_socket('one', *blocker.address)
        assert instance.state('one')['endpoint'] == 'off'
        assert instance.state('one')['last_error']
        blocker.close()
        instance.enable_socket('one', *blocker.address)
        assert instance.state('one')['last_error'] is None
    finally:
        blocker.close()
        instance.close()


def test_startup_failure_rolls_back_independent_earlier_endpoint():
    instance, _ = manager()
    blocker = ATSocket(0)
    try:
        with pytest.raises(OSError):
            instance.start_requests([('one', 'console', None, None), ('two', 'socket', *blocker.address)])
        assert all(state['endpoint'] == 'off' for state in instance.snapshot().values())
    finally:
        blocker.close()
        instance.close()


def test_preferences_never_start_listeners_rebind_closes_and_drops_host_staging(monkeypatch):
    instance, ports = manager()
    instance.set_socket_settings('one', '127.0.0.1', 0)
    assert instance.state('one')['endpoint'] == 'off'
    address = instance.enable_socket('one')
    with socket.create_connection(address, timeout=1) as client:
        spin(instance, lambda: instance.state('one')['connected'])
        monkeypatch.setattr(instance, '_make_adapters', lambda machine: {'one': Port(), 'two': Port()})
        old = instance.machine
        replacement = SimpleNamespace(model_id='fixture')
        instance.rebind(replacement)
        assert old.at_interfaces is None
        assert replacement.at_interfaces is instance
        assert instance.state('one')['endpoint'] == 'off'
        assert client.recv(1) == b''
    with pytest.raises(OSError):
        socket.create_connection(address, timeout=0.1)
    assert ports['one'].resets > 0


def test_real_socket_fragmented_binary_and_unsolicited_bytes_and_second_client():
    instance, ports = manager()
    address = instance.enable_socket('one')
    port = ports['one']
    port.tx.extend(b'unsolicited\r\n\x00\xff')
    try:
        instance.poll()
        with socket.create_connection(address, timeout=1) as client:
            client.setblocking(False)
            spin(instance, lambda: instance.state('one')['connected'])
            output = bytearray()
            def received():
                try:
                    output.extend(client.recv(100))
                except BlockingIOError:
                    pass
                return len(output) >= 15
            spin(instance, received)
            assert output == b'unsolicited\r\n\x00\xff'
            for chunk in (b'A', b'T\r', b'\n\x00', b'\xff'):
                client.sendall(chunk)
                instance.poll()
            spin(instance, lambda: len(port.rx) == 6)
            assert port.rx == b'AT\r\n\x00\xff'
            with socket.create_connection(address, timeout=1) as second:
                instance.poll()
                assert second.recv(1) == b''
            instance.disable('one')
            assert instance.state('one')['endpoint'] == 'off'
    finally:
        instance.close()


def test_full_input_queue_observes_disconnect_and_accepts_reconnection():
    instance, ports = manager((channel('one'),))
    endpoint = ATSocket(0, max_buffer=8, io_quantum=4)
    instance._endpoints['one'] = ('socket', endpoint)
    port = ports['one']
    port.capacity = 0
    try:
        with socket.create_connection(endpoint.address, timeout=1) as client:
            spin(instance, lambda: endpoint.connected)
            client.sendall(b'AT+STALE')
            spin(instance, lambda: len(endpoint._rx) == endpoint.max_buffer)
            assert endpoint._rx == b'AT+STALE'
            client.shutdown(socket.SHUT_WR)
            spin(instance, lambda: not endpoint.connected)
            assert not endpoint._rx and not port.rx
            assert endpoint.disconnects == 1 and port.resets == 1
        port.capacity = 8
        with socket.create_connection(endpoint.address, timeout=1) as client:
            spin(instance, lambda: endpoint.connected)
            client.sendall(b'NEW\r')
            spin(instance, lambda: port.rx == b'NEW\r')
            assert endpoint.connections == 2
    finally:
        instance.close()


def test_console_focus_property_reflects_only_active_console_endpoint():
    instance, _ = manager()
    assert not instance.console_focused
    instance.enable_console('one')
    terminal = instance._endpoints['one'][1]
    terminal.focused = True
    assert instance.console_focused
    terminal.focused = False
    assert not instance.console_focused
    terminal.focused = True
    instance.disable('one')
    assert not instance.console_focused


def test_error_disconnect_then_successful_reconnect_clears_socket_error():
    instance, ports = manager()
    first = second = None
    try:
        address = instance.enable_socket('one')
        first = socket.create_connection(address, timeout=1)
        spin(instance, lambda: instance.state('one')['connected'])
        # Force a real TCP reset rather than graceful EOF, which has no error.
        linger = struct.pack('HH' if sys.platform == 'win32' else 'ii', 1, 0)
        first.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
        first.close()
        first = None
        spin(instance, lambda: not instance.state('one')['connected'])
        assert instance.state('one')['last_error']
        second = socket.create_connection(address, timeout=1)
        spin(instance, lambda: instance.state('one')['connected'])
        assert instance.state('one')['last_error'] is None
        assert instance.state('one')['address'] == address
        second.sendall(b'AT\r')
        spin(instance, lambda: ports['one'].rx == b'AT\r')
    finally:
        if first is not None:
            first.close()
        if second is not None:
            second.close()
        instance.close()


def test_successful_console_refocus_clears_rejected_socket_ownership_error():
    instance, _ = manager()
    try:
        instance.enable_console('one')
        terminal = instance._endpoints['one'][1]
        with pytest.raises(ValueError, match='already has an endpoint'):
            instance.enable_socket('one')
        assert instance.state('one')['last_error']
        instance.enable_console('one')
        assert instance._endpoints['one'][1] is terminal and terminal.focuses == 1
        assert instance.state('one')['endpoint'] == 'console'
        assert instance.state('one')['last_error'] is None
    finally:
        instance.close()


@pytest.fixture
def stdio_io(monkeypatch):
    from phoneemu import at_stdio
    assert at_stdio.ATStdio._owner is None
    host = SimpleNamespace(inputs=deque(), output=bytearray(), closes=0, line_editor=False)

    def read(limit):
        if not host.inputs:
            return None
        data = host.inputs.popleft()
        host.inputs.appendleft(data[limit:]) if len(data) > limit else None
        return data[:limit]

    def write(data):
        host.output.extend(data)
        return len(data)

    def close():
        host.closes += 1

    host.read, host.write, host.close = read, write, close
    monkeypatch.setattr(at_stdio, 'open_stdio', lambda: host)
    yield host
    if at_stdio.ATStdio._owner is not None:
        at_stdio.ATStdio._owner.close()
    assert at_stdio.ATStdio.owner_reason() is None


def test_cli_stdio_is_repeatable_headless_and_old_namespace_compatible():
    parser = argparse.ArgumentParser()
    add_at_arguments(parser)
    args = parser.parse_args(['--at-stdio', 'native'])
    assert at_requests(args, 'lg-w5200', headless=True) == [('native', 'stdio', None, None)]
    assert parser.parse_args(['--at-st', 'one', '--at-std=two']).at_stdio == ['one', 'two']
    assert at_requests(SimpleNamespace(), 'lg-w5200') == []
    with pytest.raises(ValueError, match='Duplicate'):
        at_requests(parser.parse_args(['--at-stdio', 'native', '--at-stdio', 'native']), 'lg-w5200')
    with pytest.raises(ValueError, match='Duplicate'):
        at_requests(parser.parse_args(['--at-stdio', 'native', '--at-socket', 'native']), 'lg-w5200')
    with pytest.raises(ValueError, match='owns'):
        at_requests(SimpleNamespace(at_stdio=['native'], at_script='commands'), 'lg-w5200')


def test_static_stdio_validation_enforces_one_stdin_owner_and_no_socket_address():
    capabilities = (channel('one'), channel('two'))
    requests = [('one', 'stdio', None, None)]
    assert validate_requests(capabilities, requests, headless=True) is requests
    with pytest.raises(ValueError, match='Only one'):
        validate_requests(capabilities, requests + [('two', 'stdio', None, None)])
    with pytest.raises(ValueError, match='socket address'):
        validate_requests(capabilities, [('one', 'stdio', '127.0.0.1', None)])
    with pytest.raises(ValueError, match='does not support'):
        validate_requests((channel('one', ('console', 'socket')),), requests)


def test_stdio_manager_routes_original_adapter_bytes_and_off_releases_stdin(stdio_io):
    from phoneemu.at_stdio import ATStdio
    instance, ports = manager()
    try:
        instance.enable_stdio('one')
        assert instance.state('one')['endpoint'] == 'stdio'
        assert instance.state('one')['connected'] and ports['one'].resets == 1
        stdio_io.inputs.extend([b'AT\n', b''])
        ports['one'].tx.extend(b'\r\nOK\r\n\x00\xff')
        instance.poll()
        instance.poll()
        assert ports['one'].rx == b'AT\r' and stdio_io.output == b'\r\nOK\r\n\x00\xff'
        assert instance.state('one')['connected']  # Pipe EOF permits late native replies.
        assert not instance.console_focused
        instance.disable('one')
        assert stdio_io.closes == 1 and ports['one'].resets == 2
        assert instance.state('one')['endpoint'] == 'off' and ATStdio.owner_reason() is None
        instance.enable_stdio('two')
    finally:
        instance.close()
    assert stdio_io.closes == 2


def test_global_stdio_conflict_preserves_first_owner_and_both_guest_buffers(stdio_io):
    first, first_ports = manager((channel('one'),))
    second, second_ports = manager((channel('two'),))
    try:
        first.enable_stdio('one')
        first_ports['one'].rx.extend(b'FIRST')
        second_ports['two'].rx.extend(b'SECOND')
        owner = first._endpoints['one'][1]
        with pytest.raises(ValueError, match='already owns stdin'):
            second.enable_stdio('two')
        assert first._endpoints['one'][1] is owner and not owner.closed
        assert first_ports['one'].rx == b'FIRST' and second_ports['two'].rx == b'SECOND'
        assert first_ports['one'].resets == 1 and second_ports['two'].resets == 0
        assert second.state('two')['endpoint'] == 'off' and stdio_io.closes == 0
    finally:
        first.close()
        second.close()


@pytest.mark.parametrize('existing', ['console', 'socket', 'stdio'])
def test_stdio_conflict_cannot_replace_existing_channel_owner(stdio_io, existing):
    instance, ports = manager((channel('one'),))
    try:
        getattr(instance, 'enable_' + existing)('one')
        owner = instance._endpoints['one'][1]
        before = ports['one'].resets
        with pytest.raises(ValueError, match='already has an endpoint'):
            instance.enable_stdio('one')
        assert instance._endpoints['one'][1] is owner and not owner.closed
        assert ports['one'].resets == before
    finally:
        instance.close()


def test_stdio_exclusive_hardware_conflict_does_not_open_stdin(stdio_io):
    instance, ports = manager((channel('one', group='uart'), channel('two', group='uart')))
    try:
        instance.enable_console('one')
        with pytest.raises(ValueError, match='Shares hardware'):
            instance.enable_stdio('two')
        assert instance.state('one')['endpoint'] == 'console'
        assert ports['one'].resets == 1 and ports['two'].resets == 0
        assert stdio_io.closes == 0
    finally:
        instance.close()


def test_missing_stdio_does_not_mutate_guest_or_stdout(monkeypatch):
    from phoneemu import at_stdio
    output = io.StringIO()
    monkeypatch.setattr(sys, 'stdout', output)
    monkeypatch.setattr(at_stdio, 'open_stdio', lambda: (_ for _ in ()).throw(ValueError('available stdin required')))
    instance, ports = manager((channel('one'),))
    with pytest.raises(ValueError, match='available stdin'):
        instance.enable_stdio('one')
    assert instance.state('one')['endpoint'] == 'off' and ports['one'].resets == 0
    assert sys.stdout is output and at_stdio.ATStdio.owner_reason() is None


def test_failed_stdio_guest_buffer_preparation_closes_backend_and_reservation(stdio_io, monkeypatch):
    from phoneemu import at_stdio
    output = io.StringIO()
    monkeypatch.setattr(sys, 'stdout', output)
    instance, ports = manager((channel('one'),))
    ports['one'].reset_host_buffers = lambda: (_ for _ in ()).throw(ValueError('prepare failed'))
    with pytest.raises(ValueError, match='prepare failed'):
        instance.enable_stdio('one')
    assert stdio_io.closes == 1 and instance.state('one')['endpoint'] == 'off'
    assert sys.stdout is output and at_stdio.ATStdio.owner_reason() is None


def test_stdio_startup_rollback_releases_original_stdin_on_later_socket_failure(stdio_io):
    from phoneemu.at_stdio import ATStdio
    instance, ports = manager()
    blocker = ATSocket(0)
    try:
        with pytest.raises(OSError):
            instance.start_requests([('one', 'stdio', None, None), ('two', 'socket', *blocker.address)])
        assert all(row['endpoint'] == 'off' for row in instance.snapshot().values())
        assert stdio_io.closes == 1 and ports['one'].resets == 2
        assert ATStdio.owner_reason() is None
    finally:
        blocker.close()
        instance.close()


def test_stdio_rebind_closes_old_host_handles_and_discards_pending_editor_line(stdio_io, monkeypatch):
    stdio_io.line_editor = True
    stdio_io.inputs.append(b'UNSENT')
    instance, ports = manager((channel('one'),))
    old = instance.machine
    replacement = SimpleNamespace(model_id='fixture')
    replacement_ports = {'one': Port()}
    monkeypatch.setattr(instance, '_make_adapters', lambda machine: replacement_ports)
    instance.enable_stdio('one')
    instance.poll()
    endpoint = instance._endpoints['one'][1]
    assert endpoint.snapshot()['line_bytes'] == 6 and not ports['one'].rx
    instance.rebind(replacement)
    assert stdio_io.closes == 1 and endpoint.closed
    assert endpoint.snapshot()['discarded_rx_bytes'] == 6
    assert instance.state('one')['endpoint'] == 'off'
    assert old.at_interfaces is None and replacement.at_interfaces is instance
    assert not replacement_ports['one'].rx and replacement_ports['one'].resets == 1


def test_stdio_poll_failure_closes_backend_and_records_clear_error(stdio_io):
    instance, ports = manager((channel('one'),))
    instance.enable_stdio('one')
    stdio_io.read = lambda limit: (_ for _ in ()).throw(OSError('stdin pipe failed'))
    instance.poll()
    assert stdio_io.closes == 1 and ports['one'].resets == 2
    assert instance.state('one') == dict(endpoint='off', address=None, connected=False,
                                       last_error='stdin pipe failed')


def test_adapter_preparation_label_can_follow_live_guest_state():
    capability = ATChannel('one', 'One', ('stdio',), 'fixture:Port', activation_label='Attach cable')
    instance, ports = manager((capability,))
    assert instance.preparation_label('one') == 'Attach cable'
    ports['one'].preparation_label = lambda: 'Detach cable'
    assert instance.preparation_label('one') == 'Detach cable'
    ports['one'].preparation_label = lambda: None
    assert instance.preparation_label('one') == 'Attach cable'
