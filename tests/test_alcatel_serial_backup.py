"""Alcatel wire fixtures and mock-only range reads. No handset is required."""

from contextlib import contextmanager
from dataclasses import replace
from functools import reduce
import hashlib
import io
import json
from operator import xor
import socket
from threading import Thread

import pytest

from scripts import alcatel_serial_backup as backup


PROFILE = backup.PROFILES["ot715"]
CONNECT = bytes.fromhex("7e 0a 0a 04 00 7a")
CONNECT_ACK = bytes.fromhex("7e 0c 01 01 04 76")


def recv_exact(stream, size):
    data = bytearray()
    while len(data) < size:
        part = stream.recv(size - len(data))
        assert part, "client closed before sending the expected request"
        data.extend(part)
    return bytes(data)


@contextmanager
def mock_endpoint(exchanges):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(3)
        errors = []

        def serve():
            try:
                stream, _ = listener.accept()
                with stream:
                    stream.settimeout(3)
                    for request, replies in exchanges:
                        assert recv_exact(stream, len(request)) == request
                        for part in replies:
                            stream.sendall(part)
                    assert stream.recv(1) == b""
            except Exception as error:
                errors.append(error)

        worker = Thread(target=serve)
        worker.start()
        try:
            yield f"tcp://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            worker.join(4)
            assert not worker.is_alive()
            if errors:
                raise errors[0]


def test_probe_then_closes_without_identification(tmp_path, capsys):
    transcript = tmp_path / "probe.log"
    with mock_endpoint([(b"AT\r", [b"AT\r\nO", b"K\r\n"])]) as endpoint:
        assert backup.main([endpoint, "--probe-only", "--transcript", str(transcript)]) == 0
    assert "AT: OK" in capsys.readouterr().out
    log = transcript.read_text()
    assert "TX 41 54 0d" in log
    assert "RX " in log
    assert "|AT.|" in log


@pytest.mark.parametrize("handoff", [b"\r\nOK\r\n", b"CONNECT", CONNECT_ACK])
def test_identification_and_binary_link(tmp_path, capsys, handoff):
    transcript = tmp_path / "identify.log"
    switch = b'AT+CPROT=16,"V1.1",16\r'
    with mock_endpoint([
        (b"AT\r", [b"\r\nOK\r\n"]),
        (b"AT+CGMI\r", [b"\r\nALCATEL\r\nOK\r\n"]),
        (switch, [switch, handoff]),
        (CONNECT, [CONNECT_ACK[:1], CONNECT_ACK[1:]]),
    ]) as endpoint:
        assert backup.main([endpoint, "--check-framing", "--transcript", str(transcript)]) == 0
    stdout = capsys.readouterr().out
    assert "Manufacturer (validation only): ALCATEL" in stdout
    assert "Connect ACK:" in stdout
    assert CONNECT.hex(" ") in transcript.read_text()


def test_unknown_operation_never_sends():
    class NoWire:
        def send(self, *args):
            pytest.fail("refused operation sent bytes")

    client = backup.ServiceClient(NoWire(), PROFILE, timeout=1)
    for operation in ("flash-read", "erase", "write", "settings", "AT+CGMI"):
        with pytest.raises(backup.ProtocolError, match="read allow-list"):
            client.read(operation)


def test_dry_run_and_tcp_validation(tmp_path, monkeypatch):
    def fail_open(*args):
        pytest.fail("dry run opened the endpoint")

    monkeypatch.setattr(backup.Endpoint, "open", fail_open)
    transcript = tmp_path / "plan.log"
    assert backup.main(["tcp://localhost:7150", "--check-framing", "--slow", "3",
                        "--dry-run", "--transcript", str(transcript)]) == 0
    assert "timeout=6s dry_run=True" in transcript.read_text()
    assert "TX " not in transcript.read_text()
    for endpoint in ("tcp://10.0.0.5:7150", "tcp://handset.example:7150",
                     "tcp://127.0.0.1:7150/name", "serial:socket://localhost:7150"):
        with pytest.raises(ValueError):
            backup.Endpoint.parse(endpoint)
    assert backup.Endpoint.parse("tcp://[::1]:7150").address == "::1"
    assert backup.Endpoint.parse("serial:COM7").address == "COM7"
    assert backup.Endpoint.parse("/dev/ttyUSB0").address == "/dev/ttyUSB0"


class FrameBytes:
    def __init__(self, frame):
        self.stream = io.BytesIO(frame)

    def read(self, size, deadline):
        data = self.stream.read(size)
        if len(data) != size:
            raise TimeoutError("mock reply dropped")
        return data


class MockRange:
    """Use Alcabus framing around fixture data, with no device operation ID."""

    def __init__(self, data, *, drop=(), corrupt=()):
        self.data = data
        self.drop = set(drop)
        self.corrupt = set(corrupt)
        self.requests = []

    def read(self, address, size):
        self.requests.append((address, size))
        data = self.data[address:address + size]
        header = bytes((0x7E, 0x02, len(self.requests))) + len(data).to_bytes(2, "big")
        body = header + data
        checksum = reduce(xor, body, 0)
        if address in self.corrupt:
            checksum ^= 1
        frame = b"" if len(self.requests) in self.drop else body + bytes((checksum,))
        return backup.receive_frame(FrameBytes(frame), PROFILE.framing, 0)[5:-1]


def test_chunked_range_retries_dropped_reply(tmp_path):
    content = b"abc\x7e\x00\xffdef"
    device = MockRange(content, drop=[2])
    output = tmp_path / "capture.bin"
    progress = []
    backup.capture_range(device.read, output, source="fixture", start=1, end=9,
                         chunk_size=3, retries=1, progress=progress.append)
    assert device.requests == [(1, 3), (4, 3), (4, 3), (7, 2)]
    assert output.read_bytes() == content[1:]
    meta = json.loads(output.with_suffix(".json").read_text())
    assert (meta["start"], meta["end"], meta["chunk_size"], meta["bytes"]) == (1, 9, 3, 8)
    assert meta["sha256"] == hashlib.sha256(content[1:]).hexdigest()
    assert meta["seconds"] >= 0
    assert progress[-1] == "8/8 bytes, ETA 0.0s"
    assert not output.with_suffix(".resume.json").exists()


def test_resume_verified_prefix_and_truncate_uncommitted_suffix(tmp_path):
    content = bytes(range(32))
    device = MockRange(content, drop=[2])
    output = tmp_path / "resume.bin"
    options = dict(source="fixture", start=4, end=15, chunk_size=5, retries=0)
    with pytest.raises(TimeoutError, match="dropped"):
        backup.capture_range(device.read, output, **options)
    state = json.loads(output.with_suffix(".resume.json").read_text())
    assert state["offset"] == 5
    assert state["sha256"] == hashlib.sha256(content[4:9]).hexdigest()
    output.write_bytes(b"bad!!")
    with pytest.raises(ValueError, match="SHA-256"):
        backup.capture_range(device.read, output, **options)
    assert device.requests == [(4, 5), (9, 5)]
    output.write_bytes(content[4:9] + b"uncommitted")
    backup.capture_range(device.read, output, **options)
    assert device.requests == [(4, 5), (9, 5), (9, 5), (14, 1)]
    assert output.read_bytes() == content[4:15]


def test_checksum_error_aborts_without_retry(tmp_path):
    device = MockRange(b"12345678", corrupt=[3])
    output = tmp_path / "checksum.bin"
    with pytest.raises(backup.ProtocolError, match="checksum"):
        backup.capture_range(device.read, output, source="fixture", start=0, end=8,
                             chunk_size=3, retries=2)
    assert device.requests == [(0, 3), (3, 3)]
    assert output.read_bytes() == b"123"
    assert not output.with_suffix(".json").exists()


def test_two_byte_data_length_and_profile_limit():
    data = bytes(range(256))
    body = b"\x7e\x02\x01\x01\x00" + data
    frame = body + bytes((reduce(xor, body, 0),))
    assert backup.receive_frame(FrameBytes(frame), PROFILE.framing, 0) == frame
    with pytest.raises(backup.ProtocolError, match="payload limit"):
        backup.receive_frame(FrameBytes(frame), replace(PROFILE.framing, max_payload=255), 0)
