"""Polled command-line AT bytes; no input threads, parser or native replies.

Windows console input uses already available input events. Redirected pipe
input uses PeekNamedPipe; pipe output uses/restores PIPE_NOWAIT. POSIX uses
nonblocking descriptors. Owned duplicates are closed without closing stdio.
"""
from __future__ import annotations

import os
import sys
from contextlib import contextmanager


_cli_streams = None
_stdout_reservations = 0


class _OutputReservation:
    """Share one original stdout capture across CLI and live UI ownership."""
    def __init__(self):
        global _cli_streams, _stdout_reservations
        self.closed = False
        if _stdout_reservations == 0:
            _cli_streams = (sys.stdin, sys.stdout)
            sys.stdout = sys.stderr
        _stdout_reservations += 1

    def close(self):
        global _cli_streams, _stdout_reservations
        if self.closed:
            return
        self.closed = True
        _stdout_reservations -= 1
        if _stdout_reservations == 0:
            sys.stdout = _cli_streams[1]
            _cli_streams = None


def stdio_streams():
    """Native byte streams, before a CLI's diagnostic redirection."""
    return _cli_streams if _cli_streams is not None else (sys.stdin, sys.stdout)


@contextmanager
def stdio_output(argv=None):
    """Reserve stdout for native AT bytes when --at-stdio is requested.

    Wrap the entire command-line entry point, before detection or UI imports.
    Nested launchers retain the outer entry point's original streams.
    """
    arguments = sys.argv[1:] if argv is None else argv
    # argparse accepts these unique prefixes; shorter --at-s is ambiguous
    # with --at-socket (and --at-script on the LG entry point).
    requested = False
    for value in arguments:
        if value == '--':
            break
        option = value.split('=', 1)[0]
        if (option.startswith('--at-st') and '--at-stdio'.startswith(option)
                or option.startswith('--serial-st') and '--serial-stdio'.startswith(option)):
            requested = True
            break
    if not requested:
        yield
        return
    reservation = _OutputReservation()
    try:
        yield
    finally:
        reservation.close()


def _descriptor(stream, label):
    try:
        descriptor = stream.fileno()
        if type(descriptor) is not int or descriptor < 0:
            raise ValueError
        os.fstat(descriptor)
        return descriptor
    except (AttributeError, OSError, ValueError, TypeError) as error:
        raise ValueError(f'AT Command line needs available {label}; start from a terminal or use an AT socket') from error


class _PosixIO:
    line_editor = False  # Canonical terminals already own their local editor.

    def __init__(self, stdin, stdout):
        import fcntl
        import stat
        self._fcntl, self._fds = fcntl, []
        try:
            for stream, label in ((stdin, 'stdin'), (stdout, 'stdout')):
                fd = _descriptor(stream, label)
                mode = os.fstat(fd).st_mode
                if not (stat.S_ISREG(mode) or stat.S_ISFIFO(mode) or os.isatty(fd)):
                    raise ValueError(f'AT Command line cannot poll this {label}; use a terminal, pipe or file')
                duplicate = os.dup(fd)
                self._fds.append((duplicate, None))
                flags = fcntl.fcntl(duplicate, fcntl.F_GETFL)
                self._fds[-1] = (duplicate, flags)
                fcntl.fcntl(duplicate, fcntl.F_SETFL, flags | os.O_NONBLOCK)
        except BaseException:
            self.close()
            raise

    def read(self, limit):
        try:
            return os.read(self._fds[0][0], limit)
        except BlockingIOError:
            return None

    def write(self, data):
        try:
            return os.write(self._fds[1][0], data)
        except BlockingIOError:
            return 0

    def close(self):
        failure = None
        for fd, flags in reversed(self._fds):
            try:
                if flags is not None:
                    self._fcntl.fcntl(fd, self._fcntl.F_SETFL, flags)
            except OSError as error:
                failure = failure or error
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
        self._fds.clear()
        if failure is not None:
            raise failure


class _WindowsIO:
    def __init__(self, stdin, stdout):
        import ctypes
        import msvcrt
        from ctypes import wintypes
        self._ctypes, self._types = ctypes, wintypes
        self._api = ctypes.WinDLL('kernel32', use_last_error=True)
        self._fds, self._output_mode = [], None
        self._output_pipe = False
        self._echo_handle = None
        self._input_pending = bytearray()

        class KeyEvent(ctypes.Structure):
            _fields_ = [('down', wintypes.BOOL), ('repeat', wintypes.WORD),
                        ('key', wintypes.WORD), ('scan', wintypes.WORD),
                        ('character', wintypes.WCHAR), ('control', wintypes.DWORD)]
        class EventUnion(ctypes.Union):
            _fields_ = [('key', KeyEvent), ('padding', wintypes.BYTE * 16)]
        class InputRecord(ctypes.Structure):
            _fields_ = [('type', wintypes.WORD), ('event', EventUnion)]
        self._record = InputRecord
        handle, dword = wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)
        signatures = {
            'GetFileType': ([handle], wintypes.DWORD),
            'GetConsoleMode': ([handle, dword], wintypes.BOOL),
            'PeekConsoleInputW': ([handle, ctypes.POINTER(InputRecord), wintypes.DWORD, dword], wintypes.BOOL),
            'ReadConsoleInputW': ([handle, ctypes.POINTER(InputRecord), wintypes.DWORD, dword], wintypes.BOOL),
            'PeekNamedPipe': ([handle, ctypes.c_void_p, wintypes.DWORD, dword, dword, dword], wintypes.BOOL),
            'GetNamedPipeHandleStateW': ([handle, dword, dword, dword, dword, ctypes.c_void_p, wintypes.DWORD], wintypes.BOOL),
            'SetNamedPipeHandleState': ([handle, dword, dword, dword], wintypes.BOOL),
            'ReadFile': ([handle, ctypes.c_void_p, wintypes.DWORD, dword, ctypes.c_void_p], wintypes.BOOL),
            'WriteFile': ([handle, ctypes.c_void_p, wintypes.DWORD, dword, ctypes.c_void_p], wintypes.BOOL),
            'WriteConsoleW': ([handle, ctypes.c_wchar_p, wintypes.DWORD, dword, ctypes.c_void_p], wintypes.BOOL),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self._api, name)
            function.argtypes, function.restype = args, result
        try:
            for stream, label in ((stdin, 'stdin'), (stdout, 'stdout')):
                duplicate = os.dup(_descriptor(stream, label))
                self._fds.append(duplicate)
                native = msvcrt.get_osfhandle(duplicate)
                kind = self._api.GetFileType(native)
                console_mode = wintypes.DWORD()
                console = bool(self._api.GetConsoleMode(native, ctypes.byref(console_mode)))
                if not console and kind not in (1, 3):  # FILE_TYPE_DISK/PIPE
                    raise ValueError(f'AT Command line cannot poll this {label}; use a terminal, pipe or file')
                if label == 'stdin':
                    self._input, self._input_kind, self.line_editor = native, kind, console
                else:
                    self._output = native
                    if kind == 3:
                        self._output_pipe = True
                        mode = wintypes.DWORD()
                        if not self._api.GetNamedPipeHandleStateW(native, ctypes.byref(mode), None, None, None, None, 0):
                            raise ValueError('AT Command line cannot query stdout pipe mode; use an AT socket')
                        self._output_mode = mode.value
                        mode.value |= 1  # PIPE_NOWAIT: WriteFile must return immediately.
                        if not self._api.SetNamedPipeHandleState(native, ctypes.byref(mode), None, None):
                            raise ValueError('AT Command line cannot make stdout nonblocking; use an AT socket')
            # Local editing feedback never contaminates native stdout bytes.
            if self.line_editor and sys.stderr is not None:
                try:
                    native = msvcrt.get_osfhandle(sys.stderr.fileno())
                    mode = wintypes.DWORD()
                    if self._api.GetConsoleMode(native, ctypes.byref(mode)):
                        self._echo_handle = native
                except (AttributeError, OSError, ValueError):
                    pass
        except BaseException:
            self.close()
            raise

    def _error(self, action):
        return OSError(f'AT Command line {action} failed: {self._ctypes.WinError()}')

    def read(self, limit):
        c, types, api = self._ctypes, self._types, self._api
        count = types.DWORD()
        if self.line_editor:
            if self._input_pending:
                data = bytes(self._input_pending[:limit])
                del self._input_pending[:limit]
                return data
            record = self._record()
            if not api.PeekConsoleInputW(self._input, c.byref(record), 1, c.byref(count)):
                raise self._error('console input')
            if not count.value:
                return None
            if not api.ReadConsoleInputW(self._input, c.byref(record), 1, c.byref(count)):
                raise self._error('console input')
            key = record.event.key
            if record.type != 1 or not key.down or not key.character or key.character == '\0':
                return None
            try:
                character = key.character.encode('latin1')
            except UnicodeEncodeError as error:
                raise ValueError('AT Command line input accepts byte characters (Latin-1)') from error
            # WORD repeat counts are bounded. Keep the remainder of one event
            # before reading another so a small staging budget preserves order.
            data = character * max(1, key.repeat)
            self._input_pending.extend(data[limit:])
            return data[:limit]
        if self._input_kind == 3:
            available = types.DWORD()
            if not api.PeekNamedPipe(self._input, None, 0, None, c.byref(available), None):
                if c.get_last_error() in (109, 233):  # Broken/disconnected pipe is EOF.
                    return b''
                raise self._error('stdin pipe')
            if not available.value:
                return None
            limit = min(limit, available.value)
        buffer = c.create_string_buffer(limit)
        if not api.ReadFile(self._input, buffer, limit, c.byref(count), None):
            if c.get_last_error() in (109, 233, 38):
                return b''
            raise self._error('stdin')
        return buffer.raw[:count.value]

    def write(self, data):
        count = self._types.DWORD()
        buffer = self._ctypes.create_string_buffer(data)
        requested = min(len(data), 4096) if self._output_pipe else len(data)
        while requested:
            count.value = 0
            if not self._api.WriteFile(self._output, buffer, requested, self._ctypes.byref(count), None):
                if not self._output_pipe or self._ctypes.get_last_error() not in (232, 536):
                    raise self._error('stdout')
            if count.value or not self._output_pipe:
                return count.value
            # Anonymous PIPE_NOWAIT handles may accept only a write fitting
            # the remaining capacity. Bounded halving (at most 13 calls)
            # permits progress without waiting or losing a partial write.
            requested //= 2
        return 0

    def echo(self, text):
        if self._echo_handle is not None and text:
            count = self._types.DWORD()
            self._api.WriteConsoleW(self._echo_handle, text, len(text), self._ctypes.byref(count), None)

    def close(self):
        failure = None
        if self._output_mode is not None:
            mode = self._types.DWORD(self._output_mode)
            if not self._api.SetNamedPipeHandleState(self._output, self._ctypes.byref(mode), None, None):
                failure = self._error('stdout mode restoration')
            self._output_mode = None
        for fd in reversed(self._fds):
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
        self._fds.clear()
        self._input_pending.clear()
        if failure is not None:
            raise failure


def open_stdio(stdin=None, stdout=None):
    original_stdin, original_stdout = stdio_streams()
    stdin = original_stdin if stdin is None else stdin
    stdout = original_stdout if stdout is None else stdout
    return (_WindowsIO if os.name == 'nt' else _PosixIO)(stdin, stdout)


class ATStdio:
    """One process-wide stdin owner with bounded, ordered native-byte staging."""
    _owner = None

    @classmethod
    def owner_reason(cls):
        return 'AT Command line already owns stdin; turn it Off before selecting another channel' if cls._owner else None

    def __init__(self, *, io=None, max_buffer=65536, io_quantum=16384, line_limit=4096):
        if self.owner_reason():
            raise ValueError(self.owner_reason())
        if type(max_buffer) is not int or not 2 <= max_buffer <= 1048576:
            raise ValueError('AT Command line buffer must be from 2 to 1048576 bytes')
        if type(io_quantum) is not int or not 1 <= io_quantum <= max_buffer:
            raise ValueError('AT Command line quantum must fit its buffer')
        if type(line_limit) is not int or not 1 <= line_limit <= 65536:
            raise ValueError('AT Command line length must be from 1 to 65536 bytes')
        self.max_buffer, self.io_quantum = max_buffer, io_quantum
        self.line_limit = min(line_limit, max_buffer - 1)
        self._io = open_stdio() if io is None else io
        # UI selection also reserves stdout for native TX. Capture/open the
        # backend first so an unavailable terminal cannot change diagnostics.
        self._output_reservation = _OutputReservation()
        self._rx, self._tx, self._line = bytearray(), bytearray(), bytearray()
        self._after_cr = self.input_eof = self.closed = False
        self.last_error = None
        self.host_rx_bytes = self.uart_rx_bytes = self.uart_tx_bytes = self.host_tx_bytes = 0
        self.discarded_rx_bytes = self.discarded_tx_bytes = 0
        ATStdio._owner = self

    @property
    def connected(self):
        return not self.closed

    def _input(self, data):
        editor = getattr(self._io, 'line_editor', False)
        echo = getattr(self._io, 'echo', lambda text: None)
        for byte in data:
            if byte == 10 and self._after_cr:
                self._after_cr = False
                continue
            self._after_cr = byte == 13
            if byte in (10, 13):
                if editor:
                    self._rx.extend(self._line)
                    self._line.clear()
                    echo('\r\n')
                self._rx.append(13)
            elif editor and byte in (8, 127):
                if self._line:
                    self._line.pop()
                    echo('\b \b')
            elif editor:
                if byte < 32:
                    continue
                if len(self._line) >= self.line_limit:
                    raise ValueError(f'AT Command line limit is {self.line_limit} bytes; endpoint disabled')
                self._line.append(byte)
                echo(bytes((byte,)).decode('latin1'))
            else:
                self._rx.append(byte)

    def _send(self):
        if self._tx:
            data = bytes(self._tx[:self.io_quantum])
            count = self._io.write(data)
            if type(count) is not int or not 0 <= count <= len(data):
                raise ValueError('AT Command line stdout returned an invalid byte count')
            del self._tx[:count]
            self.host_tx_bytes += count

    def poll(self, port):
        if self.closed:
            return
        self._send()
        if len(self._tx) >= self.max_buffer:
            return  # Slow stdout backpressures new commands and native TX drain.
        capacity = min(self.io_quantum, self.max_buffer - len(self._rx) - len(self._line))
        if capacity and not self.input_eof:
            data = self._io.read(capacity)
            if data is not None:
                if not isinstance(data, bytes) or len(data) > capacity:
                    raise ValueError('AT Command line stdin exceeded its byte budget')
                self.input_eof = data == b''
                self.host_rx_bytes += len(data)
                self._input(data)
        if self._rx:
            data = bytes(self._rx[:self.io_quantum])
            count = port.receive(data)
            if type(count) is not int or not 0 <= count <= len(data):
                raise ValueError('AT adapter receive returned an invalid accepted byte count')
            del self._rx[:count]
            self.uart_rx_bytes += count
        capacity = min(self.io_quantum, self.max_buffer - len(self._tx))
        if capacity:
            data = port.drain_tx(capacity)
            if not isinstance(data, bytes) or len(data) > capacity:
                raise ValueError('AT adapter transmit drain exceeded the byte budget')
            self._tx.extend(data)
            self.uart_tx_bytes += len(data)
        self._send()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.discarded_rx_bytes += len(self._rx) + len(self._line)
        self.discarded_tx_bytes += len(self._tx)
        self._rx.clear()
        self._tx.clear()
        self._line.clear()
        try:
            self._io.close()
        finally:
            if ATStdio._owner is self:
                ATStdio._owner = None
            self._output_reservation.close()

    def snapshot(self):
        return dict(connected=self.connected, input_eof=self.input_eof,
                    max_buffer=self.max_buffer, io_quantum=self.io_quantum,
                    rx_buffered=len(self._rx), tx_buffered=len(self._tx), line_bytes=len(self._line),
                    host_rx_bytes=self.host_rx_bytes, uart_rx_bytes=self.uart_rx_bytes,
                    uart_tx_bytes=self.uart_tx_bytes, host_tx_bytes=self.host_tx_bytes,
                    discarded_rx_bytes=self.discarded_rx_bytes, discarded_tx_bytes=self.discarded_tx_bytes,
                    last_error=self.last_error)
