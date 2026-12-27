"""Independent fixture decode and host-only checks for the WML receiver profile."""

from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

from scripts.wap_reference_receiver import Receiver, load_profile
from scripts.wap_wml import compile_wml


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures/openwave-receiver"
OT715_PROFILE = ROOT / "profiles/ot715.json"
PEER = ("127.0.0.1", 46001)
OFFER = bytes.fromhex("03 80 be 40 03 81 be 40 02 82 b0 02 83 03 02 84 01")


def decode_fixture(data):
    """Decode the checked page-zero vocabulary with an independent token map."""
    tags = {28: "a", 32: "p", 33: "postfield", 34: "anchor", 39: "card", 43: "go", 47: "input", 63: "wml"}
    attrs = {26: ("maxlength", ""), 28: ("method", "post"), 33: ("name", ""), 54: ("title", ""),
             72: ("type", "text"), 74: ("href", ""), 77: ("value", ""), 85: ("id", ""),
             96: ("enctype", "application/x-www-form-urlencoded")}
    stream = BytesIO(data)
    assert stream.read(3) == b"\x01\x04\x03"
    strings = stream.read(stream.read(1)[0])

    def inline_string():
        text = bytearray()
        while (octet := stream.read(1)) != b"\0":
            assert octet
            text.extend(octet)
        return text.decode("ascii")

    def element(token):
        result = ElementTree.Element(tags[token & 63])
        if token & 128:
            attribute = stream.read(1)[0]
            while attribute != 1:
                name, value = attrs[attribute]
                attribute = stream.read(1)[0]
                if attribute == 3:
                    value += inline_string()
                    attribute = stream.read(1)[0]
                elif attribute == 130:
                    offset = stream.read(1)[0]
                    name_end = strings.index(b"\0", offset)
                    variable = strings[offset:name_end].decode("ascii")
                    value += f"$({variable}:noesc)"
                    attribute = stream.read(1)[0]
                result.set(name, value)
        if token & 64:
            while (content := stream.read(1)[0]) != 1:
                if content == 3:
                    if len(result):
                        result[-1].tail = inline_string()
                    else:
                        result.text = inline_string()
                else:
                    result.append(element(content))
        return result

    root = element(stream.read(1)[0])
    assert not stream.read()
    return root


def invoke(tid, request, *, flags=0x0E):
    return bytes((flags, 0, tid, 2)) + request


def get(tid, uri):
    return invoke(tid, bytes((0x40, len(uri))) + uri)


def post(tid, body, media=b"\x92", uri=b"http://origin.test/submit"):
    return invoke(tid, bytes((0x60, len(uri), len(media))) + uri + media + body)


class WmlReceiverTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)

    def receiver(self, content_type=None):
        profile = OT715_PROFILE
        if content_type is not None:
            settings = json.loads(profile.read_text(encoding="utf-8"))
            settings["default_content_type"] = content_type
            profile = self.output / "receiver.json"
            profile.write_text(json.dumps(settings), encoding="utf-8")
        return Receiver(self.output, profile=load_profile(profile))

    def connect(self, receiver):
        request = bytes((1, 0x10, len(OFFER), 0)) + OFFER
        result, = receiver.receive(PEER, invoke(1, request))
        self.assertEqual(result, bytes.fromhex("16 80 01 02 01 08 00 03 81 be 40 03 80 89 30"))
        self.assertEqual(receiver.receive(PEER, bytes.fromhex("18 00 01")), ())

    def test_ascii_wml_decks_round_trip_as_wbxml(self):
        for name in ("cards", "form", "ack"):
            with self.subTest(name=name):
                source = (FIXTURES / f"{name}.wml").read_bytes()
                self.assertTrue(source.isascii())
                expected = ElementTree.fromstring(source)
                for node in expected.iter():
                    node.text = node.text if node.text and node.text.strip() else None
                    node.tail = node.tail if node.tail and node.tail.strip() else None
                compiled = compile_wml(source)
                decoded = ElementTree.tostring(decode_fixture(compiled))
                self.assertEqual(decoded, ElementTree.tostring(expected))
                self.assertEqual(compile_wml(decoded), compiled)
        form = compile_wml((FIXTURES / "form.wml").read_bytes())
        self.assertIn(bytes.fromhex("a1 21 03") + b"message\0\x4d\x82\x00\x01", form)

    def test_profile_loader_uses_both_device_defaults(self):
        older = load_profile(OT715_PROFILE)
        newer = load_profile(ROOT / "profiles/ot756.json")
        self.assertEqual((older.wsp_version, older.port, older.sar, older.group_size), ("1.0", 9201, False, 1))
        self.assertEqual((older.client_sdu, older.server_sdu, older.default_content_type),
                         (8000, 8000, "application/vnd.wap.wmlc"))
        self.assertEqual(older.peer_offer, {"protocol_options": 176, "method_mor": 3, "push_mor": 1})
        self.assertEqual((newer.wsp_version, newer.port, newer.sar, newer.group_size), ("1.x", 9201, True, 3))
        self.assertEqual((newer.client_sdu, newer.server_sdu, newer.default_content_type),
                         (1200, 309248, "application/vnd.wap.xhtml+xml"))

    def test_profile_loader_rejects_invalid_fields(self):
        path = self.output / "bad.json"
        profile = json.loads(OT715_PROFILE.read_text(encoding="utf-8"))
        for key, value in (("sar", 1), ("port", True), ("wsp_version", "1.16"), ("group_size", 0),
                           ("default_content_type", []), ("capabilities", {}),
                           ("capabilities", {"client_sdu": 8000, "server_sdu": 8000, "peer_offer": {"bad": 1}})):
            with self.subTest(key=key, value=value):
                path.write_text(json.dumps({**profile, key: value}), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_profile(path)

    def test_get_and_form_post_in_both_wire_encodings(self):
        for profile_override, media_code in ((None, 0x94), ("text/vnd.wap.wml", 0x88)):
            with self.subTest(profile_override=profile_override):
                receiver = self.receiver(profile_override)
                self.connect(receiver)
                for tid, uri, name in ((2, b"http://origin.test/", "cards"),
                                       (3, b"http://origin.test/form", "form")):
                    result, = receiver.receive(PEER, get(tid, uri))
                    self.check_page(result, tid, media_code, name)
                media_header = b"\x92" if media_code == 0x88 else b"application/x-www-form-urlencoded\0"
                request = post(4, b"message=A+B%2BC%26D%3D1", media_header)
                with self.assertLogs("wap-reference", "INFO") as logs:
                    receipt, = receiver.receive(PEER, request)
                    replay, = receiver.receive(PEER, bytes((request[0] | 1,)) + request[1:])
                self.check_page(receipt, 4, media_code, "ack")
                self.assertEqual(replay, bytes((receipt[0] | 1,)) + receipt[1:])
                entries = [entry for entry in logs.output if "WSP Post" in entry]
                entry, = entries
                self.assertIn('fields=[["message", "A B+C&D=1"]]', entry)
                self.assertEqual(list(self.output.glob("post-*")), [])

    def check_page(self, result, tid, media_code, name):
        self.assertEqual(result[:7], bytes((0x16, 0x80, tid, 0x04, 0x20, 1, media_code)))
        source = (FIXTURES / f"{name}.wml").read_bytes()
        self.assertEqual(result[7:], source if media_code == 0x88 else compile_wml(source))

    def test_bad_post_and_segmented_requests_are_dropped(self):
        receiver = self.receiver()
        wrong_version = bytes((1, 0x13, 0, 0))
        self.assertEqual(receiver.receive(PEER, invoke(7, wrong_version)), ())
        self.connect(receiver)
        requests = (post(2, b"message=%ZZ"), post(3, b"message=%FF"),
                    post(4, b"message=" + b"a" * 1024), post(5, b"message=abc", uri=b"http://origin.test/"),
                    invoke(6, b"\x40", flags=0x0C), b"\x2A\x00\x06\x01a")
        with self.assertLogs("wap-reference", "INFO") as logs:
            for request in requests:
                self.assertEqual(receiver.receive(PEER, request), ())
        self.assertFalse(any("WSP Post" in entry for entry in logs.output))
        self.assertNotIn((PEER, 6), receiver.transactions)


if __name__ == "__main__":
    unittest.main()
