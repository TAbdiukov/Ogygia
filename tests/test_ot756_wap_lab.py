from contextlib import contextmanager
from email.message import Message
from hashlib import sha256
from http.client import HTTPConnection
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from threading import Thread
from xml.etree.ElementTree import fromstring

import pytest


ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "examples" / "ot756-wap-lab"


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(LAB))
    modules = []
    for name in ("upload", "library"):
        spec = spec_from_file_location(f"test_wap_{name}", LAB / f"{name}.py")
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        modules.append(module)
    return modules


@pytest.fixture
def lab_origin(lab, tmp_path):
    upload, _ = lab
    origin = upload.ThreadingHTTPServer(("127.0.0.1", 0), upload.UploadHandler)
    origin.pages = upload.handset_pages(ROOT / "fixtures" / "openwave-forms")
    origin.uploads = tmp_path / "uploads"
    origin.uploads.mkdir()
    origin.trusted_proxy = "127.0.0.1"
    return origin


@contextmanager
def running(server):
    with server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def request(port, method, url, body=None, headers=()):
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.putrequest(method, url)
        for name, value in headers:
            conn.putheader(name, value)
        if body is not None:
            conn.putheader("Content-Length", str(len(body)))
        conn.endheaders(body)
        reply = conn.getresponse()
        return reply.status, reply.headers, reply.read()
    finally:
        conn.close()


def assert_back(page, href):
    body = fromstring(page).find("{http://www.w3.org/1999/xhtml}body")
    link = body[-1].find("{http://www.w3.org/1999/xhtml}a")
    assert link.text == "Back"
    assert link.get("href") == href


def test_wap_multipart_keeps_files_and_text_fields(lab):
    upload, _ = lab
    # Openwave emits both parameterized and bare Content-Disposition.
    disposition = b"\x80filename\0test.jar\0name\0f\0"
    file_headers = b"application/java-archive\0\xae" + bytes([len(disposition)]) + disposition + b"\xae\x01\x80"
    field_disposition = b"\x80name\0desc\0"
    field_headers = b"\x83\xae" + bytes([len(field_disposition)]) + field_disposition
    data = b"PK\x03\x04\r\n\x00\xff"
    body = b"\x02" + bytes([len(file_headers), len(data)]) + file_headers + data
    body += bytes([len(field_headers), 2]) + field_headers + b"ok"
    report, payloads = upload.inspect("f4", upload.WAP_FORM, body)
    assert payloads == {"file-001.bin": data}
    assert report["fields"] == {"desc": ["ok"]}
    assert report["files"][0]["filename"] == "test.jar"
    assert report["files"][0]["sha256"] == sha256(data).hexdigest()
    with pytest.raises(ValueError):
        upload.inspect("f4", upload.WAP_FORM, body[:-1])


def test_direct_client_ignores_forwarded_addresses(lab):
    upload, _ = lab
    headers = Message()
    headers["User-Agent"] = "Openwave test"
    headers["X-Forwarded-For"] = "192.0.2.26"
    headers["X-WAP-Network-Client-IP"] = "192.0.2.27"
    client = upload.client_identity(("192.0.2.25", 12345), headers, "127.0.0.1")
    assert client["ip"] == "192.0.2.25"
    assert client["ip_source"] == "peer"
    headers["X-WAP-Profile"] = "different profile"
    assert upload.client_identity(("192.0.2.25", 12345), headers, None)["id"] != client["id"]


def test_uploads_and_client_groups_in_read_only_library(lab, lab_origin):
    _, library = lab
    origin = lab_origin
    payload = b"\x00\r\n\xff\r\n"
    mime = (
        b'--kannel_boundary\nContent-Type: text/plain\nContent-Disposition: form-data; name="desc"\n\nnote\n'
        b'--kannel_boundary\nContent-Type: application/octet-stream\nContent-Disposition: form-data; name="f"\n'
        b'Content-Disposition: form-data; filename="<safe>.bin"\n\n' + payload + b"\n--kannel_boundary--\n"
    )
    headers = [
        ("Content-Type", "multipart/form-data; boundary=kannel_boundary"), ("User-Agent", "Openwave test"),
        ("X-Test", "dup one"), ("X-Test", "dup two"), ("Profile", "test-profile"),
    ]
    with running(origin) as port:
        status, received, page = request(port, "GET", "/FHUB.XHTML")
        assert status == 200 and received.get("Set-Cookie") is None
        assert b'href="/F4.XHTML"' in page and b'href="/upload.xhtml"' in page
        assert_back(page, "/upload.xhtml")
        for fixture in ("F0", "F2", "F2-small", "F3", "F4", "F5", "F6", "F7"):
            status, received, page = request(port, "GET", f"/{fixture}.XHTML")
            assert status == 200 and received.get_content_type() == "application/xhtml+xml"
            assert_back(page, "/FHUB.XHTML")
        _, direct_headers, direct_form = request(port, "GET", "/upload.xhtml")
        assert direct_headers.get_content_type() == "application/xhtml+xml"
        assert b'action="/upload"' in direct_form
        assert_back(direct_form, "/FHUB.XHTML")
        _, wap_headers, wap_form = request(port, "GET", "http://wap-origin.test:8080/upload.xhtml")
        assert wap_headers.get_content_type() == "application/vnd.wap.xhtml+xml"
        assert b'action="http://wap-origin.test:8080/upload"' in wap_form
        assert_back(wap_form, "http://wap-origin.test:8080/FHUB.XHTML")

        for address, session in (("192.0.2.25", "1"), ("192.0.2.25", "2"), ("192.0.2.26", "3")):
            wap_headers = [
                ("X-WAP-Network-Client-IP", f"192.0.2.254, {address}"), ("X-WAP-Session-ID", session),
            ]
            status, response_headers, text = request(port, "POST", "/upload/f2", mime, headers + wap_headers)
            assert status == 200 and response_headers.get("X-Ogygia-Upload-Status") == "STORED"
            assert b"Stored." in text and response_headers.get("Set-Cookie") is None
            assert_back(text, "/F2.XHTML")

    records = [json.loads(path.read_text(encoding="utf-8")) for path in origin.uploads.glob("*/receipt.json")]
    assert len(records) == 3
    first = next(record for record in records if record["wap_session_id"] == "1")
    assert first["client"]["ip"] == "192.0.2.25" and first["client"]["peer_ip"] == "127.0.0.1"
    assert first["client"]["user_agent"] == "Openwave test"
    assert first["passed"] is False and first["files"][0]["filename"] == "<safe>.bin"
    assert [value for name, value in first["request_headers"] if name == "X-Test"] == ["dup one", "dup two"]
    assert len({record["client"]["id"] for record in records}) == 2
    assert (origin.uploads / first["id"] / "part.jar").read_bytes() == payload

    reader = library.ThreadingHTTPServer(("127.0.0.1", 0), library.LibraryHandler)
    reader.uploads = origin.uploads
    reader.css = (LAB / "library.css").read_bytes()
    with running(reader) as port:
        query = f"/?customer={first['client']['id']}"
        status, _, html = request(port, "GET", query)
        assert status == 200 and html.count(b"&lt;safe&gt;.bin") == 2
        assert b"Customer details" in html and b"test-profile" in html
        assert b"dup two" in html and b"<safe>.bin" not in html
        route = f"/download/{first['id']}/"
        status, response_headers, body = request(port, "GET", route + "part.jar")
        assert status == 200 and body == payload
        assert response_headers["Content-Disposition"].startswith("attachment;")
        assert response_headers["X-Content-Type-Options"] == "nosniff"
        assert request(port, "GET", route + "body.bin")[0] == 404


def test_xhtml_receipts_keep_return_links_and_fixture_seeding(lab, lab_origin, capsys):
    upload, _ = lab
    fixtures = ROOT / "fixtures" / "openwave-forms"
    with running(lab_origin) as port:
        upload.seed_fixtures(f"http://127.0.0.1:{port}", fixtures, ["F0.XHTML"])
        assert "F0.XHTML STORED upload-" in capsys.readouterr().out
        case, = lab_origin.uploads.iterdir()
        assert (case / "file-001.bin").read_bytes() == (fixtures / "F0.XHTML").read_bytes()

        form_headers = [("Content-Type", "application/x-www-form-urlencoded")]
        status, headers, page = request(port, "POST", "http://wap-origin.test:8080/upload/f0",
                                        b"note=probe&marker=F0", form_headers)
        assert status == 200 and headers.get_content_type() == "application/vnd.wap.xhtml+xml"
        assert headers.get("X-Ogygia-Upload-Status") == "RECORDED"
        assert_back(page, "http://wap-origin.test:8080/F0.XHTML")

        status, headers, page = request(port, "POST", "/upload", b"x", [("Content-Type", "text/plain")])
        assert status == 422 and headers.get("X-Ogygia-Upload-Status") == "REJECTED"
        assert_back(page, "/upload.xhtml")
        status, _, page = request(port, "GET", "/unknown")
        assert status == 404
        assert_back(page, "/FHUB.XHTML")
