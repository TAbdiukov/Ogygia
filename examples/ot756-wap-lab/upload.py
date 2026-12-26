"""Serve the OT-756 WAP lab forms, save HTTP evidence, and verify payloads."""

from argparse import ArgumentParser
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4


ORIGIN_AUTHORITY = "wap-origin.test:8080"
ORIGIN = f"http://{ORIGIN_AUTHORITY}"
WAP_FORM = "application/vnd.wap.multipart.form-data"
MAX_BODY = 2 * 1024 * 1024
PAGES = {
    "/F0.XHTML": ("F0.XHTML", "f0"),
    "/F2-small.XHTML": ("F2.XHTML", "f2-small"),
    "/F2.XHTML": ("F2.XHTML", "f2"),
}
ATTACHMENTS = {
    "f2-small": ("part.xhtml", 783, "f954441891946b906926b02ba107b3e9c90070f706fc27d4c171b15744b145bd"),
    "f2": ("part.jar", 108981, "b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa"),
}
UPLOADS = {f"/upload/{case}": case for _, case in PAGES.values()}


def read_uintvar(body, offset):
    value = 0
    for offset, byte in enumerate(body[offset:offset + 5], offset + 1):
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            if value <= 0xFFFFFFFF:
                return value, offset
            break
    raise ValueError("Invalid WAP multipart uintvar")


def wap_part(body):
    count, offset = read_uintvar(body, 0)
    if count != 1:
        raise ValueError(f"Expected one WAP multipart part, received {count}")
    header_length, offset = read_uintvar(body, offset)
    length, offset = read_uintvar(body, offset)
    start = offset + header_length
    if not header_length or start + length != len(body):
        raise ValueError("WAP multipart lengths do not cover the HTTP body")
    return body[start:], dict(format="WAP multipart", offset=start, header_hex=body[offset:start].hex())


def mime_part(content_type, body):
    # Kannel 1.4.5 writes LF boundaries and headers. BytesParser also
    # accepts CRLF and preserves binary payload bytes, including embedded CRLF.
    headers = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii")
    message = BytesParser(policy=policy.default).parsebytes(headers + body)
    if not message.is_multipart() or message.defects:
        raise ValueError(f"Invalid HTTP multipart framing ({message.defects})")
    parts = list(message.iter_parts())
    if len(parts) != 1 or parts[0].is_multipart():
        raise ValueError(f"Expected one flat HTTP multipart part, received {len(parts)}")
    part = parts[0]
    data = part.get_payload(decode=True)
    if data is None or part.defects:
        raise ValueError(f"Invalid HTTP multipart part ({part.defects})")
    return data, dict(format="HTTP multipart", headers=list(part.raw_items()))


def inspect(case, content_type, body):
    media_type = content_type.split(";", 1)[0].strip().lower()
    if case == "f0":
        if media_type != "application/x-www-form-urlencoded":
            raise ValueError(f"F0 expected URL-encoded form data, received {media_type!r}")
        fields = parse_qs(body.decode("ascii"), keep_blank_values=True, strict_parsing=True, max_num_fields=32)
        passed = fields.get("marker") == ["F0"] and fields.get("note") == ["probe"]
        return dict(passed=passed, fields=fields), None

    if media_type == WAP_FORM:
        data, part = wap_part(body)
    elif media_type == "multipart/form-data":
        data, part = mime_part(content_type, body)
    else:
        raise ValueError(f"Expected multipart form data, received {media_type!r}")

    name, expected_bytes, expected_hash = ATTACHMENTS[case]
    observed_hash = sha256(data).hexdigest()
    return dict(passed=(len(data), observed_hash) == (expected_bytes, expected_hash),
                part=part | dict(file=name, bytes=len(data), sha256=observed_hash,
                                 expected_bytes=expected_bytes, expected_sha256=expected_hash)), data


class UploadHandler(BaseHTTPRequestHandler):
    def route(self):
        # Kannel uses an absolute HTTP request target in proxy mode.
        try:
            target = urlsplit(self.path)
        except ValueError:
            return None
        if target.scheme or target.netloc:
            if target.scheme != "http" or target.netloc.lower() != ORIGIN_AUTHORITY:
                return None
        if target.query or target.fragment:
            return None
        return target.path

    def reply(self, status, content, media_type="text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        path = self.route()
        if path == "/healthz":
            self.reply(200, b"OK\n")
        elif path in PAGES:
            self.reply(200, self.server.pages[path], "application/vnd.wap.xhtml+xml; charset=utf-8")
        else:
            self.reply(404, b"Unknown lab URL\n")

    def do_POST(self):
        case = UPLOADS.get(self.route())
        if case is None:
            self.reply(404, b"Unknown lab URL\n")
            return
        lengths = self.headers.get_all("Content-Length", [])
        if (self.headers.get("Transfer-Encoding") or len(lengths) != 1
                or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 10):
            self.reply(411, b"Send one Content-Length and a fixed-length body\n")
            return
        size = int(lengths[0])
        if not 0 < size <= MAX_BODY:
            self.reply(413, b"Body size outside lab limit\n")
            return

        self.connection.settimeout(20)
        try:
            body = self.rfile.read(size)
        except TimeoutError:
            self.reply(408, b"Timed out waiting for request body\n")
            return
        content_type = self.headers.get("Content-Type", "")
        when = datetime.now(timezone.utc)
        capture = self.server.uploads / f"{case}-{when:%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
        capture.mkdir()
        (capture / "body.bin").write_bytes(body)
        data = None
        try:
            if len(body) != size:
                raise ValueError(f"Truncated HTTP body, read {len(body)} of {size} bytes")
            checks, data = inspect(case, content_type, body)
        except ValueError as error:
            checks = dict(passed=False, diagnostic=str(error))
        if data is not None:
            (capture / checks["part"]["file"]).write_bytes(data)
        receipt = dict(case=case, received_utc=when.isoformat(), target=self.path,
                       content_type=content_type, declared_bytes=size, body_bytes=len(body),
                       body_sha256=sha256(body).hexdigest(),
                       wap_gateway=self.headers.get("X-WAP-Gateway")) | checks
        pending = capture / "receipt.json.tmp"
        pending.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        pending.replace(capture / "receipt.json")
        verdict = "PASS" if checks["passed"] else "FAIL"
        print(f"{verdict} {capture.name} {len(body)} HTTP bytes", flush=True)
        self.reply(200 if checks["passed"] else 422, f"{verdict} {capture.name}\n".encode("ascii"))


def serve(args):
    pages = {}
    for route, (fixture, case) in PAGES.items():
        page = (args.fixtures / fixture).read_bytes()
        old_action = b"http://example.invalid/upload/"
        if page.count(old_action) != 1:
            raise ValueError(f"{fixture} is missing the single lab form action")
        pages[route] = page.replace(old_action, f"{ORIGIN}/upload/{case}".encode("ascii"))
    uploads = args.evidence / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer((args.bind, args.port), UploadHandler) as server:
        server.pages, server.uploads = pages, uploads
        print(f"OT-756 upload origin listening on {server.server_address}, receipts in {uploads}", flush=True)
        server.serve_forever()


def verify(capture):
    receipt = json.loads((capture / "receipt.json").read_text(encoding="utf-8"))
    body = (capture / "body.bin").read_bytes()
    if (len(body), sha256(body).hexdigest()) != (receipt["body_bytes"], receipt["body_sha256"]):
        raise ValueError("Saved HTTP body differs from receipt")
    if len(body) != receipt["declared_bytes"]:
        raise ValueError("HTTP body is shorter than the declared length")
    case = receipt["case"]
    if case not in UPLOADS.values():
        raise ValueError(f"Unknown lab case {case!r}")
    checks, data = inspect(case, receipt["content_type"], body)
    if data is not None and (capture / checks["part"]["file"]).read_bytes() != data:
        raise ValueError("Saved attachment differs from the part decoded from the HTTP body")
    print(json.dumps(dict(case=case, http_body_sha256=receipt["body_sha256"]) | checks, indent=2))
    return 0 if checks["passed"] else 2


def main():
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    origin = commands.add_parser("serve")
    origin.add_argument("--bind", default="127.0.0.1")
    origin.add_argument("--port", type=int, default=8080)
    origin.add_argument("--fixtures", type=Path, required=True)
    origin.add_argument("--evidence", type=Path, required=True)
    verifier = commands.add_parser("verify")
    verifier.add_argument("capture", type=Path)
    args = parser.parse_args()
    if args.command == "serve":
        serve(args)
        return 0
    try:
        return verify(args.capture)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"Verification failed. {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
