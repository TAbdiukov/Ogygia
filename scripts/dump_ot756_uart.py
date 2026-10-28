"""Acquire flash through OT756's native diagnostic UART, without emulator APIs.

The diagnostic service must already own the selected UART. An AT reply does
not imply diagnostic readiness. See docs/devices/alcatel-ot756/uart-dump.md.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import math
from pathlib import Path
import socket
import sys
import time

from ot756_uart_protocol import DiagnosticLink
from ot756_uart_rpc import DiagnosticReader, MAX_BLOCK
from uart_acquisition import AcquisitionConfig, acquire


class TCPTransport:
    def __init__(self, endpoint, timeout):
        host, separator, port = endpoint.rpartition(':')
        if not separator or not host or not port.isdecimal() or not 0 < int(port) < 65536:
            raise ValueError('--tcp requires HOST:PORT (use [IPv6]:PORT for IPv6)')
        self.socket = socket.create_connection((host.strip('[]'), int(port)), timeout)
        self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def read(self, size, timeout):
        self.socket.settimeout(timeout)
        try:
            data = self.socket.recv(size)
        except socket.timeout:
            return b''
        if not data:
            raise ConnectionError('UART TCP endpoint closed')
        return data

    def write(self, data):
        self.socket.sendall(data)

    def set_baudrate(self, baud):
        pass  # TCP transports decoded bytes; the guest owns UART framing.

    def close(self):
        self.socket.close()


class SerialTransport:
    def __init__(self, port, baud, timeout):
        try:
            import serial
        except ImportError as error:
            raise ValueError('Physical serial ports require: python -m pip install pyserial==3.5') from error
        self.serial = serial.Serial(port=None, baudrate=baud, timeout=timeout,
                                    write_timeout=timeout, xonxoff=False,
                                    rtscts=False, dsrdtr=False)
        self.serial.dtr = False
        self.serial.rts = False
        self.serial.port = port
        try:
            self.serial.open()
        except BaseException:
            self.serial.close()
            raise

    def read(self, size, timeout):
        self.serial.timeout = timeout
        # Wait for one byte, then consume the currently buffered remainder.
        first = self.serial.read(1)
        return first + self.serial.read(min(size - 1, self.serial.in_waiting)) if first else b''

    def write(self, data):
        if self.serial.write(data) != len(data):
            raise OSError('Incomplete serial write')

    def set_baudrate(self, baud):
        self.serial.baudrate = baud

    def close(self):
        self.serial.close()


def region(value):
    try:
        start, size = (int(part, 0) for part in value.split(':'))
    except ValueError as error:
        raise argparse.ArgumentTypeError('Expected ADDRESS:SIZE, with optional 0x prefixes') from error
    if not 0 <= start < 2**32 or size <= 0 or start + size >= 2**32:
        raise argparse.ArgumentTypeError('Region and its exclusive checksum end must fit 32 bits')
    return start, size


class RegionReader:
    """Concatenate explicit address ranges without assuming a contiguous map."""
    def __init__(self, reader, regions):
        self.reader = reader
        self.regions = regions

    def read_block(self, offset, count):
        result = bytearray()
        if offset < 0 or count <= 0 or offset + count > sum(n for _, n in self.regions):
            raise ValueError('Read lies outside the requested image')
        for base, length in self.regions:
            if offset >= length:
                offset -= length
                continue
            size = min(count, length - offset)
            result.extend(self.reader.read_block(base + offset, size))
            count -= size
            if not count:
                break
            offset = 0
        return bytes(result)


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    endpoint = result.add_mutually_exclusive_group(required=True)
    endpoint.add_argument('--tcp', help='Emulator raw UART endpoint, e.g. 127.0.0.1:9000')
    endpoint.add_argument('--port', help='Physical serial device, e.g. COM3 or /dev/ttyUSB0')
    result.add_argument('--baud', type=int, default=38400, help='Initial physical port baud (default: 38400)')
    result.add_argument('--transfer-baud', type=int, choices=(9600, 19200, 38400, 57600, 115200),
                        default=38400, help='Native handshake rate (default: 38400)')
    result.add_argument('--timeout', type=float, default=30.0, help='Per-transaction seconds; increase for slow emulation')
    result.add_argument('--handshake-settle', type=float, default=1.0,
                        help='Quiet seconds after native selector reply before ACK, 0..3600 (default: 1; slow emulation may need more)')
    result.add_argument('--region', action='append', type=region, required=True,
                        help='ADDRESS:SIZE; repeat in desired output order; no guessed flash map')
    result.add_argument('--output', type=Path, required=True, help='NEW acquisition directory under artifacts/ or outside the checkout')
    result.add_argument('--block-size', type=int, default=128,
                        help=f'Bytes per read, 1..{MAX_BLOCK} (default: 128)')
    result.add_argument('--reads', type=int, default=3, help='Valid samples before accepting a strict whole-block majority (minimum 2)')
    result.add_argument('--max-attempts', type=int, default=5, help='Maximum transactions per block including failed samples')
    result.add_argument('--integrity', choices=('checksum-repeat', 'repeat'), default='checksum-repeat',
                        help='Native XOR plus checksum and repeated blocks (default), or XOR plus repeated blocks only')
    return result


def main(argv=None):
    options = parser().parse_args(argv)
    if not math.isfinite(options.timeout) or options.timeout <= 0 or options.baud <= 0:
        parser().error('Timeout and baud must be positive and finite')
    if not math.isfinite(options.handshake_settle) or not 0 <= options.handshake_settle <= 3600:
        parser().error('Handshake settle must be finite seconds from 0 through 3600')
    if not 1 <= options.block_size <= MAX_BLOCK or not 2 <= options.reads <= options.max_attempts:
        parser().error(f'Require block size 1..{MAX_BLOCK} and 2 <= reads <= max-attempts')
    if options.output.exists():
        parser().error('Output directory must be new; existing acquisitions are never overwritten')
    selector = {9600: 0x0C, 19200: 0x0D, 38400: 0x0E, 57600: 0x1F, 115200: 0x1E}[options.transfer_baud]
    total = sum(size for _, size in options.region)
    try:
        config = AcquisitionConfig(start=0, length=total, block_size=options.block_size,
                                   reads=options.reads, max_attempts=options.max_attempts)
    except ValueError as error:
        parser().error(str(error))
    started = time.monotonic()
    last_notice = [0.0]

    def progress(block):
        # Engine progress is intentionally host-only; no unverified LCD command.
        now = time.monotonic()
        if now - last_notice[0] >= 1:
            print(f'{block["completed_bytes"]}/{total} bytes verified '
                  f'({100 * block["completed_bytes"] / total:.1f}%); '
                  f'elapsed {now - started:.0f}s', file=sys.stderr, flush=True)
            last_notice[0] = now

    try:
        transport = TCPTransport(options.tcp, options.timeout) if options.tcp else SerialTransport(options.port, options.baud, options.timeout)
        with closing(transport):
            link = DiagnosticLink(transport, timeout=options.timeout)
            print('Negotiating native diagnostics; the phone must have enabled this service on the selected UART.', file=sys.stderr, flush=True)
            link.handshake(selector=selector, settle=options.handshake_settle)
            native_checksum = options.integrity == 'checksum-repeat'
            reader = RegionReader(DiagnosticReader(link, verify_checksum=native_checksum), options.region)
            metadata = dict(protocol=('ot756-native-diagnostic-copy3-checksum41' if native_checksum
                                      else 'ot756-native-diagnostic-copy3-repeat'),
                            integrity=options.integrity, independent_native_checksum=native_checksum,
                            endpoint=options.tcp or options.port, initial_baud=options.baud,
                            transfer_baud=options.transfer_baud,
                            handshake_settle=options.handshake_settle,
                            regions=[dict(address=base, size=size) for base, size in options.region],
                            target='current readable flash bytes; historical factory state is not inferred')
            manifest = acquire(reader.read_block, options.output, config,
                               progress=progress, metadata=metadata)
        print(f'Complete: {options.output.resolve() / "firmware.bin"}')
        print(f'SHA-256: {manifest["sha256"]}')
        return 0
    except KeyboardInterrupt:
        print('Interrupted; any verified partial acquisition remains incomplete.', file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError) as error:
        print(f'Acquisition failed: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
