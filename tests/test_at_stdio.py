"""Bounded native-byte transport, stream reservation and polled host handles."""
from collections import deque
import io
import os
import sys
import time

import pytest

from phoneemu import at_stdio
from phoneemu.at_stdio import ATStdio, open_stdio, stdio_output, stdio_streams


class FakeIO:
    def __init__(self, inputs=(), *, line_editor=False, write_limit=65536):
        self.inputs = deque(inputs)
        self.line_editor, self.write_limit = line_editor, write_limit
        self.output = bytearray()
        self.echoes = []
        self.reads = self.writes = self.closes = 0

    def read(self, limit):
        self.reads += 1
        if not self.inputs:
            return None
        data = self.inputs.popleft()
        if isinstance(data, bytes) and len(data) > limit:
            self.inputs.appendleft(data[limit:])
            return data[:limit]
        return data

    def write(self, data):
        self.writes += 1
        count = min(len(data), self.write_limit)
        self.output.extend(data[:count])
        return count

    def echo(self, text):
        self.echoes.append(text)

    def close(self):
        self.closes += 1


class Port:
    def __init__(self, output=b'', accepted=65536):
        self.output, self.received = bytearray(output), bytearray()
        self.accepted = accepted
        self.receives = self.drains = 0

    def receive(self, data):
        self.receives += 1
        count = min(len(data), self.accepted)
        self.received.extend(data[:count])
        return count

    def drain_tx(self, limit):
        self.drains += 1
        data = bytes(self.output[:limit])
        del self.output[:limit]
        return data


@pytest.fixture(autouse=True)
def release_owner(monkeypatch):
    assert ATStdio._owner is None
    yield
    if ATStdio._owner is not None:
        ATStdio._owner.close()
    assert at_stdio._cli_streams is None and at_stdio._stdout_reservations == 0


def test_fragmented_input_enter_normalization_and_exact_native_output():
    native = b'\r\nOK\r\n\x00\xff'
    host = FakeIO([b'A', b'T\r', b'\nA\n', b'T\r\n\x00\xff', b''])
    port = Port(native)
    endpoint = ATStdio(io=host, io_quantum=4)
    for _ in range(12):
        endpoint.poll(port)
    assert port.received == b'AT\rA\rT\r\x00\xff'
    assert host.output == native
    assert endpoint.input_eof and endpoint.connected
    # Pipe EOF must not discard a reply produced later by native firmware.
    reads = host.reads
    port.output.extend(b'LATE\r\n')
    for _ in range(3):
        endpoint.poll(port)
    assert host.output == native + b'LATE\r\n' and host.reads == reads


def test_console_editor_buffers_until_enter_and_handles_backspace():
    host = FakeIO([b'AT+X', b'\x08I', b'\r', b'\n'], line_editor=True)
    port = Port()
    endpoint = ATStdio(io=host)
    endpoint.poll(port)
    endpoint.poll(port)
    assert not port.received and endpoint.snapshot()['line_bytes'] == 4
    endpoint.poll(port)
    endpoint.poll(port)
    assert port.received == b'AT+I\r'
    assert ''.join(host.echoes) == 'AT+X\b \bI\r\n'
    assert not host.output  # Local editor feedback uses its separate echo path.


def test_console_line_limit_is_bounded_and_reports_error():
    endpoint = ATStdio(io=FakeIO([b'ABCDE'], line_editor=True), line_limit=4)
    with pytest.raises(ValueError, match='limit is 4 bytes'):
        endpoint.poll(Port())
    assert endpoint.snapshot()['line_bytes'] == 4


def test_partial_guest_receive_and_host_write_preserve_byte_order():
    host = FakeIO([b'FIRST\nSECOND\n'], write_limit=1)
    endpoint = ATStdio(io=host, max_buffer=8, io_quantum=3)
    port = Port(b'1234567890', accepted=1)
    for _ in range(30):
        endpoint.poll(port)
        assert len(endpoint._rx) + len(endpoint._line) <= endpoint.max_buffer
        assert len(endpoint._tx) <= endpoint.max_buffer
    assert port.received == b'FIRST\rSECOND\r'
    assert host.output == b'1234567890'


def test_slow_stdout_backpressures_commands_and_native_tx_without_discard():
    host = FakeIO([None, b'AT\n'], write_limit=0)
    endpoint = ATStdio(io=host, max_buffer=4, io_quantum=4)
    port = Port(b'ABCDEFGH')
    endpoint.poll(port)
    assert endpoint._tx == b'ABCD' and port.output == b'EFGH'
    before = host.reads, port.receives, port.drains
    for _ in range(8):
        endpoint.poll(port)
    assert (host.reads, port.receives, port.drains) == before
    assert endpoint.snapshot()['discarded_tx_bytes'] == 0
    host.write_limit = 4
    endpoint.poll(port)
    assert host.output == b'ABCDEFGH' and port.received == b'AT\r'


def test_full_guest_input_queue_does_not_read_more_stdin():
    host = FakeIO([b'ABCDEFGH', b'REMAINDER'])
    endpoint = ATStdio(io=host, max_buffer=4, io_quantum=4)
    port = Port(accepted=0)
    endpoint.poll(port)
    for _ in range(4):
        endpoint.poll(port)
    assert host.reads == 1 and endpoint._rx == b'ABCD'
    port.accepted = 4
    for _ in range(8):
        endpoint.poll(port)
    assert port.received == b'ABCDEFGHREMAINDER'


@pytest.mark.parametrize('operation,value,match', [
    ('read', 'text', 'stdin'), ('read', b'X' * 5, 'stdin'),
    ('write', -1, 'stdout'), ('write', True, 'stdout'), ('write', 5, 'stdout'),
    ('receive', -1, 'receive'), ('receive', True, 'receive'), ('receive', 5, 'receive'),
    ('drain_tx', 'text', 'transmit'), ('drain_tx', b'X' * 5, 'transmit'),
])
def test_invalid_io_and_adapter_contracts_are_rejected(operation, value, match):
    host, port = FakeIO([b'AT\n']), Port(b'REPL')
    target = host if operation in ('read', 'write') else port
    setattr(target, operation, lambda *args: value)
    endpoint = ATStdio(io=host, max_buffer=4, io_quantum=4)
    with pytest.raises(ValueError, match=match):
        endpoint.poll(port)


def test_close_discards_staging_is_idempotent_and_releases_global_owner():
    host = FakeIO([b'AT'], line_editor=True, write_limit=0)
    endpoint = ATStdio(io=host)
    endpoint.poll(Port(b'REPLY'))
    with pytest.raises(ValueError, match='already owns stdin'):
        ATStdio(io=FakeIO())
    endpoint.close()
    endpoint.close()
    assert not endpoint.connected and host.closes == 1
    assert endpoint.snapshot()['discarded_rx_bytes'] == 2
    assert endpoint.snapshot()['discarded_tx_bytes'] == 5
    assert ATStdio.owner_reason() is None
    replacement = ATStdio(io=FakeIO())
    replacement.close()


def test_close_failure_still_releases_process_stdin():
    host = FakeIO()
    host.close = lambda: (_ for _ in ()).throw(OSError('restore failed'))
    endpoint = ATStdio(io=host)
    with pytest.raises(OSError, match='restore failed'):
        endpoint.close()
    assert endpoint.closed and ATStdio.owner_reason() is None


@pytest.mark.parametrize('argv', [['--at-stdio', 'native'], ['--at-stdio=native'],
                                 ['--at-std', 'native'], ['--at-st=native']])
def test_cli_reserves_original_streams_before_any_diagnostics(monkeypatch, argv):
    stdin, native_stdout, stderr = io.StringIO('AT\n'), io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, 'stdin', stdin)
    monkeypatch.setattr(sys, 'stdout', native_stdout)
    monkeypatch.setattr(sys, 'stderr', stderr)
    seen = []
    monkeypatch.setattr(at_stdio, '_WindowsIO' if os.name == 'nt' else '_PosixIO',
                        lambda first, second: seen.append((first, second)))
    with stdio_output(argv):
        print('detecting')
        assert stdio_streams() == (stdin, native_stdout)
        with stdio_output(['--at-stdio', 'wired']):
            print('nested boot')
            open_stdio()
        assert sys.stdout is stderr
    assert seen == [(stdin, native_stdout)]
    assert stderr.getvalue() == 'detecting\nnested boot\n'
    assert native_stdout.getvalue() == '' and sys.stdout is native_stdout
    assert at_stdio._cli_streams is None


def test_context_without_stdio_preserves_stdout_and_exception_restores_it(monkeypatch):
    output, errors = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, 'stdout', output)
    monkeypatch.setattr(sys, 'stderr', errors)
    with stdio_output(['--at-socket', 'native']):
        print('normal')
    with pytest.raises(RuntimeError):
        with stdio_output(['--at-stdio', 'native']):
            print('diagnostic')
            raise RuntimeError('shutdown')
    assert output.getvalue() == 'normal\n' and errors.getvalue() == 'diagnostic\n'
    assert sys.stdout is output and at_stdio._cli_streams is None


def test_literal_stdio_firmware_after_separator_does_not_reserve_stdout(monkeypatch):
    output, errors = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, 'stdout', output)
    monkeypatch.setattr(sys, 'stderr', errors)
    with stdio_output(['--headless', '--', '--at-stdio']):
        print('firmware detection')
    assert output.getvalue() == 'firmware detection\n' and not errors.getvalue()


def test_ui_activation_reserves_native_stdout_until_off(monkeypatch):
    output, errors = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, 'stdout', output)
    monkeypatch.setattr(sys, 'stderr', errors)
    host = FakeIO()
    endpoint = ATStdio(io=host)
    assert stdio_streams()[1] is output and sys.stdout is errors
    print('live diagnostic')
    endpoint.poll(Port(b'\r\nOK\r\n'))
    assert host.output == b'\r\nOK\r\n' and not output.getvalue()
    endpoint.close()
    assert sys.stdout is output and errors.getvalue() == 'live diagnostic\n'
    print('after Off')
    assert output.getvalue() == 'after Off\n'


def test_endpoint_close_within_cli_keeps_full_launch_stdout_reserved(monkeypatch):
    output, errors = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, 'stdout', output)
    monkeypatch.setattr(sys, 'stderr', errors)
    with stdio_output(['--at-stdio', 'native']):
        endpoint = ATStdio(io=FakeIO())
        endpoint.close()
        assert sys.stdout is errors and stdio_streams()[1] is output
        print('shutdown diagnostic')
    assert sys.stdout is output and not output.getvalue()
    assert errors.getvalue() == 'shutdown diagnostic\n'


@pytest.mark.parametrize('stream', [None, io.StringIO(), object()])
def test_missing_or_incompatible_stdio_has_actionable_error(stream):
    with pytest.raises(ValueError, match='available stdin'):
        open_stdio(stream, stream)


def test_real_redirected_pipes_poll_without_waiting_and_restore_owned_flags():
    input_read, input_write = os.pipe()
    output_read, output_write = os.pipe()
    stdin = os.fdopen(input_read, 'rb', buffering=0)
    stdout = os.fdopen(output_write, 'wb', buffering=0)
    backend = None
    try:
        backend = open_stdio(stdin, stdout)
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            mode = wintypes.DWORD()
            query = lambda: backend._api.GetNamedPipeHandleStateW(
                backend._output, ctypes.byref(mode), None, None, None, None, 0)
            assert query() and mode.value & 1
            original_mode = backend._output_mode
        else:
            import fcntl
            original_input_flags = backend._fds[0][1]
            original_output_flags = backend._fds[1][1]
            assert os.get_blocking(stdin.fileno()) is False
            assert os.get_blocking(stdout.fileno()) is False
        started = time.monotonic()
        assert backend.read(100) is None
        os.write(input_write, b'AT\r\n\x00\xff')
        assert backend.read(2) == b'AT'
        assert backend.read(100) == b'\r\n\x00\xff'
        os.close(input_write)
        input_write = None
        assert backend.read(100) == b''
        total = 0
        for _ in range(64):
            count = backend.write(b'X' * 16384)
            assert 0 <= count <= 16384
            total += count
            if count == 0:
                break
        else:
            pytest.fail('Output pipe never backpressured its bounded writes')
        assert total and time.monotonic() - started < 2
        received = bytearray()
        while len(received) < total:
            received.extend(os.read(output_read, total - len(received)))
        assert received == b'X' * total
        assert backend.write(b'\r\nOK\r\n') == 6
        assert os.read(output_read, 6) == b'\r\nOK\r\n'
        if os.name == 'nt':
            # Duplicate closure must preserve and restore the caller's handle.
            import msvcrt
            native = msvcrt.get_osfhandle(stdout.fileno())
            backend.close()
            backend = None
            api = ctypes.WinDLL('kernel32', use_last_error=True)
            function = api.GetNamedPipeHandleStateW
            function.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD),
                                 ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                 ctypes.c_void_p, wintypes.DWORD]
            assert function(native, ctypes.byref(mode), None, None, None, None, 0)
            assert mode.value == original_mode
        else:
            backend.close()
            backend = None
            assert fcntl.fcntl(stdin.fileno(), fcntl.F_GETFL) == original_input_flags
            assert fcntl.fcntl(stdout.fileno(), fcntl.F_GETFL) == original_output_flags
        os.fstat(stdin.fileno())
        os.fstat(stdout.fileno())
    finally:
        if backend is not None:
            backend.close()
        stdin.close()
        stdout.close()
        if input_write is not None:
            os.close(input_write)
        os.close(output_read)


@pytest.mark.skipif(os.name != 'nt', reason='Windows console event ABI')
def test_windows_console_peeks_before_reading_and_retains_key_repeat_order():
    """Use the real ctypes record ABI with a deterministic console queue."""
    import ctypes
    from ctypes import wintypes
    from types import SimpleNamespace

    input_read, input_write = os.pipe()
    output_read, output_write = os.pipe()
    stdin = os.fdopen(input_read, 'rb', buffering=0)
    stdout = os.fdopen(output_write, 'wb', buffering=0)
    backend = open_stdio(stdin, stdout)
    original_api = backend._api
    events, calls = deque(), []
    record_type = backend._record

    def key(character, repeat=1, down=True, event_type=1):
        record = record_type()
        record.type, record.event.key.down = event_type, down
        record.event.key.character, record.event.key.repeat = character, repeat
        return record

    def peek(handle, record, count, available):
        calls.append('peek')
        assert count == 1
        ctypes.cast(available, ctypes.POINTER(wintypes.DWORD))[0] = min(len(events), count)
        return True

    def read(handle, record, count, available):
        calls.append('read')
        assert events  # Reading an empty queue could block in the real API.
        value = events.popleft()
        ctypes.memmove(record, ctypes.byref(value), ctypes.sizeof(value))
        ctypes.cast(available, ctypes.POINTER(wintypes.DWORD))[0] = 1
        return True

    try:
        assert ctypes.sizeof(record_type) == 20
        assert record_type.event.offset == 4
        backend._api = SimpleNamespace(PeekConsoleInputW=peek, ReadConsoleInputW=read)
        backend.line_editor = True
        assert backend.read(2) is None and calls == ['peek']
        events.extend([key('A', 5), key('B'), key('B', down=False), key('\0'),
                       key('X', event_type=2), key('\r')])
        assert backend.read(2) == b'AA'
        calls_after_event = calls[:]
        assert backend.read(2) == b'AA' and backend.read(2) == b'A'
        assert calls == calls_after_event  # Pending repeats precede all later events.
        assert backend.read(2) == b'B'
        assert backend.read(2) is None  # Key-up, special and mouse events.
        assert backend.read(2) is None
        assert backend.read(2) is None
        assert backend.read(2) == b'\r'
        assert backend.read(2) is None
        events.append(key('\u4e2d'))
        with pytest.raises(ValueError, match='Latin-1'):
            backend.read(2)
    finally:
        backend._api = original_api
        backend.close()
        stdin.close()
        stdout.close()
        os.close(input_write)
        os.close(output_read)
