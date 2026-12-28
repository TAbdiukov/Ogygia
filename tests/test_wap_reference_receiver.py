"""Synthetic test client for the OT-756 reference receiver, not a handset trace."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.wap_reference_receiver import Receiver


ROOT = Path(__file__).resolve().parents[1]
PEER = ("127.0.0.1", 46001)
URI = b"http://origin.test/upload"
FORM = ROOT / "fixtures/openwave-receiver/SUPLOAD.XHTML"


def client_uintvar(value):
    """Independent, test-only WSP unsigned integer encoder."""
    width = max(1, (value.bit_length() + 6) // 7)
    return bytes(((value >> shift) & 127) | (128 if shift else 0)
                 for shift in range(7 * (width - 1), -1, -7))


def client_connect():
    # Client and server proposals each use four-octet capability fields.
    return bytes.fromhex("0e 00 01 22 01 13 0a 00 04 80 92 f0 00 04 81 92 f0 00")


def client_multipart(data, filename, media=b"application/java-archive\0"):
    disposition = b"\x80filename\0" + filename + b"\0name\0f\0"
    headers = media + b"\xae" + client_uintvar(len(disposition)) + disposition + b"\xae\x01\x80"
    return b"\x01" + client_uintvar(len(headers)) + client_uintvar(len(data)) + headers + data


def client_post(body, content_type=b"\xa4"):
    return b"\x60" + client_uintvar(len(URI)) + client_uintvar(len(content_type)) + URI + content_type + body


def client_segments(tid, pdu, size=1400, group_size=3):
    """Encode an Invoke followed by PSN-bearing Segmented Invokes."""
    pieces = [pdu[start:start + size] for start in range(0, len(pdu), size)]
    for index, piece in enumerate(pieces):
        final = index == len(pieces) - 1
        group_end = (index + 1) % group_size == 0
        first = 0x08 if index == 0 else 0x28
        flags = (0x02 if final else 0) | (0x04 if group_end else 0)
        yield bytes((first | flags,)) + tid.to_bytes(2, "big") + bytes((2 if index == 0 else index,)) + piece


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)
        self.receiver = Receiver(self.output)

    def connect(self):
        self.assertEqual(self.receiver.receive(PEER, client_connect()), (
            bytes.fromhex("16 80 01 02 01 09 00 04 81 92 f0 00 03 80 89 30"),
        ))
        self.assertEqual(self.receiver.receive(PEER, bytes.fromhex("18 00 01")), ())

    def receipt(self):
        directory, = self.output.glob("post-*")
        return directory, json.loads((directory / "receipt.json").read_text(encoding="utf-8"))

    def test_connect_get_and_disconnect(self):
        self.connect()
        get = bytes.fromhex("0e 00 02 02 40") + client_uintvar(len(URI)) + URI
        result, = self.receiver.receive(PEER, get)
        self.assertEqual(result[:7], bytes.fromhex("16 80 02 04 20 01 c5"))
        self.assertEqual(result[7:], FORM.read_bytes())

        # WSP Disconnect carries the ConnectReply session ID.
        self.assertEqual(self.receiver.receive(PEER, bytes.fromhex("0e 00 03 00 05 01")), ())
        self.assertEqual(self.receiver.receive(PEER, get[:2] + b"\x04" + get[3:]), ())

    def test_connect_acknowledges_openwave_header_page_when_offered(self):
        connect = client_connect()
        offer = b"\x09\x86\x10x-up-1\0"
        prefix = connect[:6] + bytes((connect[6] + len(offer),)) + connect[7:]
        reply, = self.receiver.receive(PEER, prefix + offer)
        self.assertEqual(reply, bytes.fromhex("16 80 01 02 01 0c 00 04 81 92 f0 00 03 80 89 30 02 86 10"))

        other_peer = (PEER[0], PEER[1] + 1)
        reply, = self.receiver.receive(other_peer, prefix + offer.replace(b"x-up-1", b"x-up-2"))
        self.assertEqual(reply, bytes.fromhex("16 80 01 02 02 09 00 04 81 92 f0 00 03 80 89 30"))

    def test_small_post_saves_bytes_and_duplicate_dispositions(self):
        self.connect()
        payload = (ROOT / "fixtures/openwave-forms/F0.XHTML").read_bytes()
        body = client_multipart(payload, b"../F0.XHTML", b"\x82")
        invoke = bytes.fromhex("0e 00 02 02") + client_post(body, b"application/vnd.wap.multipart.form-data\0")
        result, = self.receiver.receive(PEER, invoke)
        digest = sha256(payload).hexdigest()
        self.assertIn(f"783 bytes. SHA-256 {digest[:8]}".encode("ascii"), result)
        result[7:].decode("ascii")
        directory, receipt = self.receipt()
        part, = receipt["parts"]
        self.assertEqual(part["filename"], "../F0.XHTML")
        self.assertEqual(part["field_name"], "f")
        self.assertEqual(part["media_type"], "text/html")
        self.assertEqual(part["content_disposition"], [
            {"value": "form-data", "name": "f", "filename": "../F0.XHTML"},
            {"value": "form-data"},
        ])
        self.assertEqual(part["sha256"], digest)
        self.assertEqual((directory / "part-001.bin").read_bytes(), payload)

        replay, = self.receiver.receive(PEER, bytes((invoke[0] | 1,)) + invoke[1:])
        self.assertEqual(replay, bytes((result[0] | 1,)) + result[1:])
        self.assertEqual(self.receiver.receive(PEER, bytes.fromhex("18 00 02")), ())
        self.assertEqual(self.receiver.receive(PEER, invoke), ())
        self.assertEqual(self.receipt()[0], directory)

    def test_segmented_109046_byte_body_group_size_three(self):
        self.connect()
        # Task Q's entity is external. Use the same wire size and part offset
        # with deterministic synthetic data under the original filename.
        payload = (bytes(range(256)) * 426)[:108_981]
        body = client_multipart(payload, b"A5173381.JAR")
        self.assertEqual(len(body), 109_046)
        self.assertEqual(body[:5], bytes.fromhex("01 3c 86 d3 35"))
        packets = list(client_segments(2, client_post(body)))
        self.assertGreater(len(packets), 3)
        for index, packet in enumerate(packets[:-1]):
            replies = self.receiver.receive(PEER, packet)
            if (index + 1) % 3 == 0:
                self.assertEqual(replies, (bytes.fromhex("98 80 02 19") + bytes((index,)),))
                if index == 2:
                    self.assertEqual(self.receiver.receive(PEER, bytes((packet[0] | 1,)) + packet[1:]),
                                     (bytes.fromhex("99 80 02 19 02"),))
            else:
                self.assertEqual(replies, ())
        self.assertEqual(list(self.output.glob("post-*")), [])
        group, result = self.receiver.receive(PEER, packets[-1])
        self.assertEqual(group, bytes.fromhex("98 80 02 19") + bytes((len(packets) - 1,)))
        self.assertTrue(result.startswith(bytes.fromhex("16 80 02 04 20 01 c5")))
        self.assertIn(b"108981 bytes.", result)
        directory, receipt = self.receipt()
        self.assertEqual(receipt["entity_sha256"], sha256(body).hexdigest())
        self.assertEqual(receipt["parts"][0]["offset"], 65)
        self.assertEqual((directory / "entity.bin").read_bytes(), body)
        self.assertEqual((directory / "part-001.bin").read_bytes(), payload)

    def test_sar_survives_native_group_gaps_and_keeps_its_wsp_session(self):
        now = 0
        payload = (bytes(range(256)) * 426)[:108_981]
        body = client_multipart(payload, b"A5173381.JAR")
        packets = list(client_segments(2, client_post(body)))
        with patch("scripts.wap_reference_receiver.monotonic", lambda: now):
            self.connect()
            now = 1000  # The native form is prepared while WSP is open.
            for index, packet in enumerate(packets[:-1]):
                replies = self.receiver.receive(PEER, packet)
                if (index + 1) % 3 == 0:
                    self.assertEqual(replies, (bytes.fromhex("98 80 02 19") + bytes((index,)),))
                    now += 554  # Observed pause between successive native groups.
                else:
                    self.assertEqual(replies, ())
            self.assertGreater(now, 1800)
            _, result = self.receiver.receive(PEER, packets[-1])
        self.assertIn(b"108981 bytes.", result)
        directory, _ = self.receipt()
        self.assertEqual((directory / "entity.bin").read_bytes(), body)
        self.assertEqual((directory / "part-001.bin").read_bytes(), payload)

    def test_incomplete_sar_expires_after_its_configured_idle_interval(self):
        now = 0
        self.receiver = Receiver(self.output, sar_idle_timeout=600)
        body = client_multipart(b"x" * 300, b"sample.bin")
        packets = list(client_segments(2, client_post(body), size=70))
        with patch("scripts.wap_reference_receiver.monotonic", lambda: now):
            self.connect()
            for packet in packets[:3]:
                self.receiver.receive(PEER, packet)
            now = 600
            with self.assertLogs("wap-reference", level="INFO") as messages:
                self.assertEqual(self.receiver.receive(PEER, packets[3]), ())
        self.assertIn("expired incomplete SAR", "\n".join(messages.output))
        self.assertIn("segmented Invoke without its initial Invoke", "\n".join(messages.output))

    def test_group_trailer_waits_for_missing_segment(self):
        self.connect()
        body = client_multipart(b"x" * 300, b"small.bin")
        packets = list(client_segments(5, client_post(body), size=70))
        for index in (0, 2):
            self.assertEqual(self.receiver.receive(PEER, packets[index]), ())
        self.assertEqual(self.receiver.receive(PEER, packets[1]), (bytes.fromhex("98 80 05 19 02"),))

    def test_negotiated_sdu_and_truncated_entity_are_refused(self):
        self.receiver = Receiver(self.output, server_sdu=100)
        result, = self.receiver.receive(PEER, client_connect())
        self.assertEqual(result, bytes.fromhex("16 80 01 02 01 07 00 02 81 64 03 80 89 30"))
        large = client_multipart(b"x" * 100, b"test.bin")
        self.assertEqual(self.receiver.receive(PEER, bytes.fromhex("0e 00 02 02") + client_post(large)), ())
        # Short, incomplete binary multipart encoded with a valid WSP header.
        self.assertEqual(self.receiver.receive(PEER, bytes.fromhex("0e 00 03 02") + client_post(b"\x01\x05\x01\x83")), ())
        self.assertEqual(list(self.output.glob("post-*")), [])

    def test_nonloopback_bind_requires_explicit_flag(self):
        process = subprocess.run(
            [sys.executable, str(ROOT / "scripts/wap_reference_receiver.py"), "--bind", "0.0.0.0"],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(process.returncode, 2)
        self.assertIn("requires --allow-nonloopback", process.stderr)


if __name__ == "__main__":
    unittest.main()
