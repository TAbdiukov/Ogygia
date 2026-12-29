"""Read-only Alcatel service-port validation and backup capture primitives."""

import argparse
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import reduce
import hashlib
import ipaddress
import json
import math
from operator import xor
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import time
from types import MappingProxyType
from urllib.parse import urlsplit


class ProtocolError(ValueError):
    """The device returned an unexpected or malformed response."""


@dataclass(frozen=True)
class Framing:
    marker: int
    data_type: int
    connect_type: int
    connect_ack: int
    connect_parameters: bytes
    short_lengths: tuple
    max_payload: int


@dataclass(frozen=True)
class Profile:
    uart: str
    baud: int
    line_settings: tuple
    probe: bytes
    success: bytes
    operations: MappingProxyType
    switch: bytes
    framing_ready: bytes
    framing: Framing


PROFILES = MappingProxyType({
    "ot715": Profile(
        uart="wired UART0 (0x0600A000)",
        baud=19200,
        line_settings=(8, "N", 1),
        probe=b"AT\r",
        success=b"OK",
        operations=MappingProxyType({"identify": b"AT+CGMI\r"}),
        switch=b'AT+CPROT=16,"V1.1",16\r',
        framing_ready=b"CONNECT",
        framing=Framing(
            marker=0x7E, data_type=0x02, connect_type=0x0A, connect_ack=0x0C,
            connect_parameters=bytes.fromhex("0a 04 00"),
            short_lengths=((0x06, 4), (0x0A, 6), (0x0C, 6),
                           (0x0D, 3), (0x0E, 3), (0x0F, 4), (0x15, 4)),
            max_payload=260,
        ),
    ),
})


@dataclass(frozen=True)
class Endpoint:
    kind: str
    address: str
    port: int | None = None

    @classmethod
    def parse(cls, value):
        if value.startswith("tcp://"):
            url = urlsplit(value)
            if url.path or url.query or url.fragment or url.username is not None or not url.port:
                raise ValueError("use tcp://loopback:port")
            host = "127.0.0.1" if url.hostname == "localhost" else url.hostname
            try:
                address = ipaddress.ip_address(host)
            except ValueError as error:
                raise ValueError("TCP requires localhost or a numeric loopback address") from error
            if not address.is_loopback or getattr(address, "scope_id", None) is not None:
                raise ValueError("TCP is restricted to loopback")
            return cls("tcp", str(address), url.port)
        port = value.removeprefix("serial:")
        if (re.fullmatch(r"COM[1-9][0-9]*", port, re.IGNORECASE)
                or re.fullmatch(r"/dev/tty[A-Za-z0-9_.-]*", port)):
            return cls("serial", port)
        raise ValueError("use tcp://loopback:port, serial:COMn, or /dev/ttyX")

    def open(self, profile, timeout):
        if self.kind == "tcp":
            family = socket.AF_INET6 if ":" in self.address else socket.AF_INET
            stream = socket.socket(family, socket.SOCK_STREAM)
            try:
                stream.settimeout(timeout)
                stream.connect((self.address, self.port))
                stream.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except BaseException:
                stream.close()
                raise
            return stream
        try:
            import serial
        except ImportError as error:
            raise ValueError("the optional pyserial package is required for local serial") from error
        bits, parity, stops = profile.line_settings
        return serial.Serial(self.address, baudrate=profile.baud, bytesize=bits,
                             parity=parity, stopbits=stops, timeout=timeout,
                             write_timeout=timeout)


def record(transcript, direction, data):
    for offset in range(0, len(data), 32):
        row = data[offset:offset + 32]
        stamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        ascii_text = "".join(chr(byte) if 32 <= byte < 127 else "." for byte in row)
        print(f"{stamp} {direction} {row.hex(' '):95} |{ascii_text}|",
              file=transcript, flush=True)


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError("response deadline expired")
    return seconds


class Wire:
    """Deadline-bound byte transport with an exact transcript of transferred bytes."""

    def __init__(self, stream, kind, transcript):
        self.stream = stream
        self.kind = kind
        self.transcript = transcript
        self.pending = b""

    def send(self, data, deadline):
        while data:
            timeout = remaining(deadline)
            if self.kind == "tcp":
                self.stream.settimeout(timeout)
                count = self.stream.send(data)
            else:
                self.stream.write_timeout = timeout
                count = self.stream.write(data)
            if not count:
                raise OSError("serial endpoint stopped accepting bytes")
            record(self.transcript, "TX", data[:count])
            data = data[count:]

    def read(self, size, deadline):
        while len(self.pending) < size:
            timeout = remaining(deadline)
            if self.kind == "tcp":
                self.stream.settimeout(timeout)
                data = self.stream.recv(4096)
                if not data:
                    raise EOFError("serial endpoint closed")
            else:
                self.stream.timeout = timeout
                data = self.stream.read(min(4096, max(size - len(self.pending), self.stream.in_waiting)))
                if not data:
                    raise TimeoutError("response deadline expired")
            record(self.transcript, "RX", data)
            self.pending += data
        data, self.pending = self.pending[:size], self.pending[size:]
        return data


def checksum(data):
    return reduce(xor, data, 0)


def receive_frame(wire, framing, deadline, marker=None):
    if marker is None:
        marker = wire.read(1, deadline)[0]
    if marker != framing.marker:
        raise ProtocolError(f"unexpected frame marker 0x{marker:02x}")
    kind = wire.read(1, deadline)[0]
    header = bytes((marker, kind))
    if kind == framing.data_type:
        fields = wire.read(3, deadline)
        size = int.from_bytes(fields[1:], "big")
        if size > framing.max_payload:
            raise ProtocolError("frame exceeds the profile payload limit")
        frame = header + fields + wire.read(size + 1, deadline)
    else:
        size = dict(framing.short_lengths).get(kind)
        if size is None:
            raise ProtocolError(f"unexpected frame type 0x{kind:02x}")
        frame = header + wire.read(size - 2, deadline)
    if checksum(frame):
        raise ProtocolError("frame checksum mismatch")
    return frame


def allowed_command(profile, operation):
    try:
        return profile.operations[operation]
    except KeyError as error:
        raise ProtocolError(f"operation {operation!r} is outside the read allow-list") from error


class ServiceClient:
    def __init__(self, wire, profile, timeout):
        self.wire = wire
        self.profile = profile
        self.timeout = timeout

    def _reply(self, command, *, allow_binary=False):
        deadline = time.monotonic() + self.timeout
        self.wire.send(command, deadline)
        lines = []
        line = bytearray()
        for _ in range(4096):
            byte = self.wire.read(1, deadline)[0]
            if allow_binary and not line and byte == self.profile.framing.marker:
                frame = receive_frame(self.wire, self.profile.framing, deadline, marker=byte)
                if frame[1] != self.profile.framing.connect_ack or lines:
                    raise ProtocolError("unexpected frame during text handoff")
                return lines
            if byte in (10, 13):
                if not line:
                    continue
                value = bytes(line)
                line.clear()
                if value == command.rstrip(b"\r\n"):
                    continue
                if value == self.profile.success:
                    return lines
                if value == b"ERROR" or value.startswith((b"+CME ERROR", b"+CMS ERROR")):
                    raise ProtocolError(f"device rejected command: {value.decode('ascii')}")
                lines.append(value)
            elif 32 <= byte < 127:
                line.append(byte)
                # The OT-715 can hand off after a bare result word, with no final CR.
                if allow_binary and not lines and line == self.profile.framing_ready:
                    return lines
            else:
                raise ProtocolError("unexpected byte in AT response")
        raise ProtocolError("AT response exceeded 4096 bytes")

    def probe(self):
        if self._reply(self.profile.probe):
            raise ProtocolError("unexpected content in AT probe response")

    def read(self, operation):
        command = allowed_command(self.profile, operation)
        lines = self._reply(command)
        if len(lines) != 1:
            raise ProtocolError("identification query requires one response line")
        return lines[0].decode("ascii")

    def check_framing(self):
        if self._reply(self.profile.switch, allow_binary=True):
            raise ProtocolError("unexpected text during framing handoff")
        framing = self.profile.framing
        connect = bytes((framing.marker, framing.connect_type)) + framing.connect_parameters
        # An AT reply may still have LF buffered after its terminating CR.
        deadline = time.monotonic() + self.timeout
        self.wire.send(connect + bytes((checksum(connect),)), deadline)
        for _ in range(32):
            marker = self.wire.read(1, deadline)[0]
            if marker not in (10, 13):
                break
        frame = receive_frame(self.wire, framing, deadline, marker)
        if frame[1] != framing.connect_ack:
            raise ProtocolError("expected a Connect ACK")
        return frame


def write_json_atomic(path, value):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink()
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def capture_range(read_chunk, output, *, source, start, end, chunk_size, retries, progress=print):
    """Persist a verified read callback's results. No live profile supplies that callback."""
    if not (0 <= start < end and chunk_size > 0 and retries >= 0):
        raise ValueError("invalid range, chunk size or retry count")
    output = Path(output)
    if output.suffix != ".bin":
        raise ValueError("capture output must end in .bin")
    resume = output.with_suffix(".resume.json")
    sidecar = output.with_suffix(".json")
    lock = output.with_suffix(".lock")
    identity = dict(source=source, start=start, end=end, chunk_size=chunk_size)
    began = time.monotonic()
    digest = hashlib.sha256()
    with lock.open("x") as guard:
        try:
            state = json.loads(resume.read_text(encoding="utf-8")) if resume.exists() else None
            if sidecar.exists() and state is None:
                raise FileExistsError(sidecar)
            with output.open("r+b" if state is not None else "xb") as stream:
                offset, previous_seconds = 0, 0.0
                if state is not None:
                    offset = state["offset"]
                    previous_seconds = state["seconds"]
                    if (state["capture"] != identity or type(offset) is not int
                            or not 0 <= offset <= end - start
                            or (offset != end - start and offset % chunk_size)
                            or not isinstance(previous_seconds, (int, float))
                            or not math.isfinite(previous_seconds) or previous_seconds < 0):
                        raise ValueError("resume state does not match the requested range")
                    for _ in range(0, offset, 65536):
                        prefix = stream.read(min(65536, offset - stream.tell()))
                        if not prefix:
                            break
                        digest.update(prefix)
                    if stream.tell() != offset or digest.hexdigest() != state["sha256"]:
                        raise ValueError("resume data length or SHA-256 mismatch")
                    stream.truncate()
                original_offset = offset
                while True:
                    elapsed = time.monotonic() - began
                    seconds = previous_seconds + elapsed
                    write_json_atomic(resume, dict(capture=identity, offset=offset,
                                                   sha256=digest.hexdigest(), seconds=seconds))
                    if offset == end - start:
                        break
                    size = min(chunk_size, end - start - offset)
                    for attempt in range(retries + 1):
                        try:
                            data = read_chunk(start + offset, size)
                            break
                        except TimeoutError:
                            if attempt == retries:
                                raise
                    if not isinstance(data, bytes) or len(data) != size:
                        raise ProtocolError("unexpected range reply length")
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                    digest.update(data)
                    offset += size
                    eta = (end - start - offset) * (time.monotonic() - began) / (offset - original_offset)
                    progress(f"{offset}/{end - start} bytes, ETA {eta:.1f}s")
                write_json_atomic(sidecar, dict(**identity, bytes=offset,
                                                seconds=seconds, sha256=digest.hexdigest()))
                resume.unlink()
        finally:
            guard.close()
            lock.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transport", help="tcp://127.0.0.1:port, serial:COMn or /dev/ttyX")
    parser.add_argument("--profile", choices=PROFILES, default=next(iter(PROFILES)))
    parser.add_argument("--transcript", type=Path, help="new transcript path (default: unique log in cwd)")
    parser.add_argument("--timeout", type=float, default=2.0, help="seconds per exchange")
    parser.add_argument("--slow", type=float, default=1.0, help="timeout multiplier for the emulator")
    parser.add_argument("--probe-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="record the plan without opening the endpoint")
    parser.add_argument("--check-framing", action="store_true",
                        help="after identification, check the transient binary link handshake")
    args = parser.parse_args(argv)
    timeout = args.timeout * args.slow
    if not all(math.isfinite(value) and value > 0 for value in (args.timeout, args.slow, timeout)):
        parser.error("timeout and slow factor must give a finite positive timeout")
    if args.probe_only and args.check_framing:
        parser.error("--probe-only cannot be combined with --check-framing")
    profile = PROFILES[args.profile]
    try:
        if args.transcript is None:
            transcript = tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=Path.cwd(), prefix="alcatel-serial-",
                suffix=".log", delete=False,
            )
        else:
            transcript = args.transcript.open("x", encoding="utf-8")
        with transcript:
            print(f"Transcript: {transcript.name}", flush=True)
            try:
                endpoint = Endpoint.parse(args.transport)
                if not args.probe_only:
                    allowed_command(profile, "identify")
                plan = "probe" if args.probe_only else "probe, manufacturer identification"
                if args.check_framing:
                    plan += ", binary connection handshake"
                print(f"profile={args.profile} endpoint={args.transport} timeout={timeout:g}s "
                      f"dry_run={args.dry_run} plan={plan}", file=transcript, flush=True)
                if args.dry_run:
                    print(f"Dry run: {plan}")
                    return 0
                with closing(endpoint.open(profile, timeout)) as stream:
                    client = ServiceClient(Wire(stream, endpoint.kind, transcript), profile, timeout)
                    client.probe()
                    print("AT: OK", flush=True)
                    if not args.probe_only:
                        print(f"Manufacturer (validation only): {client.read('identify')}", flush=True)
                    if args.check_framing:
                        print(f"Connect ACK: {client.check_framing().hex(' ')}", flush=True)
            except (OSError, EOFError, ValueError, OverflowError) as error:
                print(f"error: {error}", file=transcript, flush=True)
                raise
    except (OSError, EOFError, ValueError, OverflowError) as error:
        print(f"alcatel_serial_backup: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
