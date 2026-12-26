"""WSP GETs against an independent loopback HTTP origin."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from scripts.wap_browsing_gateway import BrowsingGateway, allowed_origin
from scripts.wap_reference_receiver import Cursor
from test_wap_reference_receiver import PEER, client_connect, client_uintvar


@pytest.fixture
def origin():
    seen = []
    page = b'<?xml version="1.0"?><wml><card><p>' + b'WML content '*180 + b'</p></card></wml>'

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers['Accept']))
            if self.path in ('/redirect', '/outside'):
                self.send_response(302)
                self.send_header('Location', 'page.wml' if self.path == '/redirect' else 'http://outside.test/page')
                self.end_headers()
                return
            self.send_response(200)
            self.send_header('Content-Type', 'text/vnd.wap.wml; charset=UTF-8')
            self.send_header('Content-Length', str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *_args):
            pass

    with HTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}', page, seen
        finally:
            server.shutdown()
            thread.join(timeout=2)


def browser(gateway, connect=client_connect()):
    assert gateway.receive(PEER, connect)
    gateway.receive(PEER, bytes.fromhex('18 00 01'))

    def exchange(tid, uri):
        target = uri.encode('ascii')
        invoke = b'\x0e' + bytes((0, tid, 2, 0x40)) + client_uintvar(len(target)) + target
        result, = gateway.receive(PEER, invoke)
        response = Cursor(result[3:])
        assert response.byte() == 4
        status = response.byte()
        headers = response.take(response.uintvar())
        return status, headers, response.rest()

    return exchange


def test_wap_fetch_returns_origin_wml_and_query_without_rewriting_it(origin, tmp_path):
    url, page, seen = origin
    get = browser(BrowsingGateway(tmp_path, [allowed_origin(url)]))
    assert len(page) > 1200
    assert get(2, url + '/page.wml?card=2') == (0x20, b'\x03\x88\x81\xea', page)
    assert seen[0][0] == '/page.wml?card=2'
    assert 'text/vnd.wap.wml' in seen[0][1]


def test_redirect_uses_native_wsp_location_and_checks_both_origins(origin, tmp_path):
    url, _, seen = origin
    get = browser(BrowsingGateway(tmp_path, [allowed_origin(url)]))
    assert get(2, url + '/redirect') == (0x32, b'\x83\x9c' + (url + '/page.wml').encode() + b'\0', b'')
    assert get(3, url + '/outside')[0] == 0x43
    assert get(4, 'http://outside.test/page')[0] == 0x43
    assert [path for path, _ in seen] == ['/redirect', '/outside']


def test_large_origin_page_respects_client_sdu(origin, tmp_path):
    url, _, _ = origin
    connect = bytes.fromhex('0e 00 01 22 01 13 09 00 03 80 89 30 04 81 92 f0 00')
    get = browser(BrowsingGateway(tmp_path, [allowed_origin(url)]), connect)
    assert get(2, url + '/page.wml') == (0x62, b'\x83', b'The page exceeds the WAP reply limit.')
