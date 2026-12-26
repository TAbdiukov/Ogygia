"""Serve the OT-756 WAP lab forms, save HTTP evidence, and verify payloads."""

from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
import json
from pathlib import Path
import re
import socket
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

from form_parts import WAP_FORM, http_parts, wap_parts


ORIGIN_AUTHORITY = "wap-origin.test:8080"
ORIGIN = f"http://{ORIGIN_AUTHORITY}"
MAX_BODY = 2 * 1024 * 1024
XHTML = "application/vnd.wap.xhtml+xml; charset=utf-8"
XHTML_OPEN = b'<html xmlns="http://www.w3.org/1999/xhtml">'
FIXTURE_MENU = "/FHUB.XHTML"
UPLOAD_PAGE = "/upload.xhtml"
PAGES = {
    "/F0.XHTML": ("F0.XHTML", "f0"),
    "/F2-small.XHTML": ("F2.XHTML", "f2-small"),
    "/F2.XHTML": ("F2.XHTML", "f2"),
    "/F3.XHTML": ("F3.XHTML", "f3"),
    "/F4.XHTML": ("F4.XHTML", "f4"),
    "/F5.XHTML": ("F5.XHTML", "f5"),
    "/F6.XHTML": ("F6.XHTML", "f6"),
    "/F7.XHTML": ("F7.XHTML", None),
    "/FHUB.XHTML": ("FHUB.XHTML", None),
}
ATTACHMENTS = {
    "f2-small": ("part.xhtml", 783, "f954441891946b906926b02ba107b3e9c90070f706fc27d4c171b15744b145bd"),
    "f2": ("part.jar", 108981, "b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa"),
}
UPLOADS = {f"/upload/{case}": case for _, case in PAGES.values() if case}
UPLOADS["/upload"] = "upload"
FORM_PAGES = {case: route for route, (_, case) in PAGES.items() if case} | {"upload": UPLOAD_PAGE}


def with_back(page, target):
    page, closing, tail = page.rpartition(b"</body>")
    if not closing:
        raise ValueError("XHTML page is missing its closing body tag")
    return page + f'<p><a href="{ORIGIN}{target}">Back</a></p>'.encode("ascii") + closing + tail


def message_page(title, message, back):
    page = XHTML_OPEN + (
        f"<head><title>{escape(title)}</title></head><body><p>{escape(message)}</p></body></html>"
    ).encode("utf-8")
    return with_back(page, back)


def inspect(case, content_type, body):
    media_type = content_type.split(";", 1)[0].strip().lower()
    fields, parts = {}, []
    if media_type == "application/x-www-form-urlencoded":
        fields = parse_qs(body.decode("ascii"), keep_blank_values=True, strict_parsing=True, max_num_fields=64)
    elif media_type == WAP_FORM:
        parts = wap_parts(body)
    elif media_type == "multipart/form-data":
        parts = http_parts(content_type, body)
    else:
        raise ValueError(f"Unsupported form media type {media_type!r}")

    files, payloads = [], {}
    expected = ATTACHMENTS.get(case)
    for number, (part, data) in enumerate(parts, 1):
        field = part.get("field_name")
        media = part.get("media_type")
        if part.get("filename") or (data and (not field or media not in {None, "text/plain"})):
            name = expected[0] if expected and not files else f"file-{number:03d}.bin"
            files.append(part | dict(file=name, bytes=len(data), sha256=sha256(data).hexdigest()))
            payloads[name] = data
        elif field:
            charset = part.get("charset") or "utf-8"
            try:
                text = data.decode(charset, "replace")
            except LookupError:
                text = data.decode("utf-8", "replace")
            fields.setdefault(field, []).append(text)

    checks = dict(passed=True, fields=fields, files=files)
    if case == "f0":
        checks["passed"] = fields.get("marker") == ["F0"] and fields.get("note") == ["probe"]
    elif expected:
        _, expected_bytes, expected_hash = expected
        checks["passed"] = len(files) == 1 and (files[0]["bytes"], files[0]["sha256"]) == (expected_bytes, expected_hash)
        if files:
            checks["part"] = files[0] | dict(expected_bytes=expected_bytes, expected_sha256=expected_hash)
    return checks, payloads


def normalized_ip(value):
    address = ip_address(value)
    return str(getattr(address, "ipv4_mapped", None) or address)


def client_identity(peer, headers, trusted_proxy):
    peer_ip = normalized_ip(peer[0])
    client_ip, source = peer_ip, "peer"
    if trusted_proxy:
        try:
            proxies = {normalized_ip(addr[4][0]) for addr in socket.getaddrinfo(trusted_proxy, None)}
        except socket.gaierror:
            proxies = set()
        forwarded = headers.get_all("X-WAP-Network-Client-IP", [])
        if peer_ip in proxies and forwarded:
            try:
                # Kannel appends its datagram peer after any client values.
                client_ip = normalized_ip(forwarded[-1].rsplit(",", 1)[-1].strip())
                source = "Kannel"
            except ValueError:
                pass
    agent = headers.get("User-Agent", "").strip()
    profile = (headers.get("X-WAP-Profile") or headers.get("Profile") or "").strip()
    key = json.dumps([client_ip, agent, profile], ensure_ascii=True).encode("ascii")
    return dict(id=sha256(key).hexdigest(), ip=client_ip, ip_source=source,
                peer_ip=peer_ip, peer_port=peer[1], user_agent=agent, profile=profile)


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

    def reply(self, status, content, media_type="text/plain; charset=utf-8", *, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    def reply_xhtml(self, status, body, *, headers=()):
        media = XHTML
        if self.path.startswith("/"):
            # A browser on the loopback HTTP port can navigate locally.
            # Kannel's absolute-form fetch gets absolute handset links.
            body = body.replace(ORIGIN.encode("ascii"), b"")
            media = "application/xhtml+xml; charset=utf-8"
        self.reply(status, body, media, headers=headers)

    def do_GET(self):
        path = self.route()
        if path == "/healthz":
            self.reply(200, b"OK\n")
        elif path in self.server.pages:
            self.reply_xhtml(200, self.server.pages[path])
        else:
            self.reply_xhtml(404, message_page("Page unavailable", "Unknown lab URL.", FIXTURE_MENU))

    def read_form(self, case, content_type):
        lengths = self.headers.get_all("Content-Length", [])
        if (self.headers.get("Transfer-Encoding") or len(lengths) != 1
                or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 10):
            return 411, None, None, dict(diagnostic="Expected one Content-Length and a fixed-length body"), {}
        size = int(lengths[0])
        if not 0 < size <= MAX_BODY:
            return 413, size, None, dict(diagnostic="Body size outside lab limit"), {}

        self.connection.settimeout(20)
        try:
            body = self.rfile.read(size)
        except TimeoutError:
            return 408, size, None, dict(diagnostic="Timed out waiting for request body"), {}
        try:
            if len(body) != size:
                raise ValueError(f"Truncated HTTP body, read {len(body)} of {size} bytes")
            checks, files = inspect(case, content_type, body)
        except ValueError as error:
            return 422, size, body, dict(diagnostic=str(error)), {}
        return 200, size, body, checks, files

    def do_POST(self):
        case = UPLOADS.get(self.route())
        if case is None:
            self.reply_xhtml(404, message_page("Page unavailable", "Unknown lab URL.", FIXTURE_MENU))
            return
        when = datetime.now(timezone.utc)
        content_type = self.headers.get("Content-Type", "")
        code, size, body, checks, files = self.read_form(case, content_type)
        capture = self.server.uploads / f"{case}-{when:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}"
        capture.mkdir()
        if body is not None:
            (capture / "body.bin").write_bytes(body)
        for name, data in files.items():
            (capture / name).write_bytes(data)
        verdict = "STORED" if files else "RECORDED" if code == 200 else "REJECTED"
        receipt = dict(schema=2, id=capture.name, case=case, received_utc=when.isoformat(),
                       target=self.path, method=self.command, http_version=self.request_version,
                       request_headers=list(self.headers.raw_items()),
                       client=client_identity(self.client_address, self.headers, self.server.trusted_proxy),
                       content_type=content_type, declared_bytes=size,
                       body_bytes=len(body) if body is not None else None,
                       body_sha256=sha256(body).hexdigest() if body is not None else None,
                       wap_gateway=self.headers.get("X-WAP-Gateway"),
                       wap_session_id=self.headers.get("X-WAP-Session-ID"),
                       status=verdict, http_status=code, passed=False, files=[]) | checks
        pending = capture / "receipt.json.tmp"
        pending.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        pending.replace(capture / "receipt.json")
        print(f"{verdict} {capture.name} {len(files)} files, HTTP {code}", flush=True)
        title = verdict.title()
        headers = (("X-Ogygia-Upload-Status", verdict), ("X-Ogygia-Upload-Id", capture.name))
        self.reply_xhtml(code, message_page(title, f"{title}. Receipt {capture.name}", FORM_PAGES[case]), headers=headers)


def handset_pages(fixtures):
    pages = {}
    for route, (fixture, case) in PAGES.items():
        page = (fixtures / fixture).read_bytes()
        if case:
            old_action = b"http://example.invalid/upload/"
            if page.count(old_action) != 1:
                raise ValueError(f"{fixture} is missing the single lab form action")
            page = page.replace(old_action, f"{ORIGIN}/upload/{case}".encode("ascii"))
        if fixture == "FHUB.XHTML":
            page = page.replace(b'href="file:/UD/HTML/', b'href="/')
            page = page.replace(b"</p>", b'<br /><a href="/upload.xhtml">Upload a file</a></p>')
        elif fixture == "F5.XHTML":
            # Serve a well-formed XHTML copy of the older HTML fixture.
            page = page.replace(b"<html>", XHTML_OPEN)
            page = page.replace(b'<meta http-equiv="Content-Type" content="text/html; charset=windows-1251">', b"")
            page = page.replace(b'<script type="text/javascript" src="/forms-probe.js"></script>', b"")
            page = page.replace(b' onsubmit="return formProbe()"', b"")
            page = re.sub(rb"(<input\b[^>]*?)(?<!/)>", rb"\1 />", page)
        pages[route] = with_back(page, UPLOAD_PAGE if route == FIXTURE_MENU else FIXTURE_MENU)
    main_form = XHTML_OPEN + (
        '<head><title>Upload file</title></head>'
        f'<body><form action="{ORIGIN}/upload" method="post" enctype="multipart/form-data"><p>'
        '<label for="file">File</label> <input id="file" name="f" type="file" /><br />'
        '<input type="submit" value="Upload" /></p></form></body></html>'
    ).encode("ascii")
    pages[UPLOAD_PAGE] = with_back(main_form, FIXTURE_MENU)
    pages["/"] = pages[FIXTURE_MENU]
    return pages


def serve(args):
    pages = handset_pages(args.fixtures)
    uploads = args.evidence / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer((args.bind, args.port), UploadHandler) as server:
        server.pages, server.uploads = pages, uploads
        server.trusted_proxy = args.trusted_proxy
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
    checks, files = inspect(case, receipt["content_type"], body)
    for name, data in files.items():
        if (capture / name).read_bytes() != data:
            raise ValueError(f"{name} differs from the part decoded from the HTTP body")
    print(json.dumps(dict(case=case, http_body_sha256=receipt["body_sha256"]) | checks, indent=2))
    return 0 if checks["passed"] else 2


def seed_fixtures(origin, fixtures, names):
    known = tuple(dict.fromkeys(fixture for fixture, _ in PAGES.values()))
    names = names or known
    unknown = [name for name in names if name not in known]
    if unknown:
        raise ValueError(f"Unknown XHTML fixture names: {', '.join(unknown)}")

    url = origin.rstrip("/") + "/upload"
    for name in dict.fromkeys(names):
        boundary = uuid4().hex
        media = "text/html" if name == "F5.XHTML" else "application/xhtml+xml"
        preamble = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="f"; filename="{name}"\r\n'
            f"Content-Type: {media}\r\n\r\n"
        ).encode("ascii")
        body = preamble + (fixtures / name).read_bytes() + f"\r\n--{boundary}--\r\n".encode("ascii")
        request = Request(url, body, {
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "Ogygia-Fixture-Seed/1.0",
            "X-Ogygia-Fixture": name,
        })
        with urlopen(request, timeout=10) as reply:
            status = reply.headers.get("X-Ogygia-Upload-Status")
            capture = reply.headers.get("X-Ogygia-Upload-Id")
            # Older development servers returned the receipt as plain text.
            result = f"{status} {capture}" if status and capture else reply.read(256).decode("ascii").strip()
        if not result.startswith("STORED "):
            raise ValueError(f"{name} was not stored: {result}")
        print(f"{name} {result}", flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    origin = commands.add_parser("serve")
    origin.add_argument("--bind", default="127.0.0.1")
    origin.add_argument("--port", type=int, default=8080)
    origin.add_argument("--fixtures", type=Path, required=True)
    origin.add_argument("--evidence", type=Path, required=True)
    origin.add_argument("--trusted-proxy", help="Only trust Kannel client IP headers from this host or address")
    verifier = commands.add_parser("verify")
    verifier.add_argument("capture", type=Path)
    seeder = commands.add_parser("seed", help="POST the original XHTML fixtures as attachments")
    seeder.add_argument("--origin", default="http://127.0.0.1:8080")
    seeder.add_argument("--fixtures", type=Path, required=True)
    seeder.add_argument("names", nargs="*", metavar="FIXTURE")
    args = parser.parse_args()
    if args.command == "serve":
        serve(args)
        return 0
    try:
        if args.command == "verify":
            return verify(args.capture)
        seed_fixtures(args.origin, args.fixtures, args.names)
        return 0
    except (OSError, ValueError, KeyError) as error:
        operation = "Verification" if args.command == "verify" else "Fixture upload"
        parser.exit(2, f"{operation} failed. {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
