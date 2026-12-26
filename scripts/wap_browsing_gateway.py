"""Loopback WAP 1.x gateway for browsing explicitly selected HTTP(S) origins."""

import argparse
from email.message import Message
from http.client import HTTPConnection, HTTPException, HTTPSConnection
import ipaddress
import logging
from pathlib import Path
import socket
from urllib.parse import urljoin, urlsplit

if __package__:
    from . import wap_reference_receiver as wap
else:
    import wap_reference_receiver as wap


# The stock OT-756 WDP receive allocation at 0x03ED5294 is 4096 bytes.
# Use one WTP Result with a three-byte header on loopback.
CLIENT_SDU_LIMIT = 4096 - 3
HTTP_TIMEOUT = 5
REDIRECTS = {301, 302, 303, 307, 308}

# WSP assignments from Kannel 1.4.5 wap/wsp_strings.def and wap/wsp.c.
MEDIA = {
    'text/html': 0x82,
    'text/plain': 0x83,
    'text/vnd.wap.wml': 0x88,
    'text/vnd.wap.wmlscript': 0x89,
    'application/vnd.wap.wmlc': 0x94,
    'application/vnd.wap.wmlscriptc': 0x95,
    'image/gif': 0x9D,
    'image/jpeg': 0x9E,
    'image/png': 0xA0,
    'image/vnd.wap.wbmp': 0xA1,
    'application/xhtml+xml': 0xC5,
    'application/vnd.wap.xhtml+xml': 0xC5,
    'application/wml+xml': 0x88,
}
LOCATION = 0x9C
ACCEPT = ', '.join(MEDIA)
CHARSET = {
    'us-ascii': 3, 'iso-8859-1': 4, 'iso-8859-2': 5, 'iso-8859-5': 8,
    'shift_jis': 17, 'utf-8': 106, 'utf-16': 1015, 'big5': 2026,
}


def parse_url(value):
    if not value.isascii() or any(ord(char) <= 32 or ord(char) == 127 for char in value) or '\\' in value:
        raise ValueError('Use an ASCII HTTP(S) URL with percent-escaped spaces')
    url = urlsplit(value)
    if (url.scheme not in ('http', 'https') or not url.hostname or url.port == 0
            or url.username is not None or url.password is not None):
        raise ValueError('An absolute HTTP(S) URL without credentials is required')
    return url


def origin_key(url):
    return url.scheme, url.hostname, url.port or (443 if url.scheme == 'https' else 80)


def allowed_origin(value):
    try:
        url = parse_url(value)
        if url.path not in ('', '/') or url.query or url.fragment:
            raise ValueError('Supply only the origin scheme, host and optional port')
        return origin_key(url)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def wsp_status(status):
    major, minor = divmod(status, 100)
    if not 2 <= major <= 5 or minor > (31 if major == 4 else 15):
        return 0x62  # Bad Gateway.
    return ((major + (major == 5)) << 4) | minor


def reply(status, headers, body=b''):
    return bytes((wap.REPLY, wsp_status(status))) + wap.uintvar(len(headers)) + headers + body


def error_reply(status, message, client_sdu):
    headers = bytes((MEDIA['text/plain'],))
    empty = reply(status, headers)
    return empty + message.encode('ascii')[:max(0, client_sdu - len(empty))]


def content_type_field(header):
    if not header:
        return None
    message = Message()
    message['Content-Type'] = header
    media = MEDIA.get(message.get_content_type())
    if media is None:
        return None
    charset = CHARSET.get(message.get_content_charset())
    if charset is None:
        return bytes((media,))
    integer = (bytes((0x80 | charset,)) if charset < 128
               else bytes((2,)) + charset.to_bytes(2, 'big'))
    # General-form Content-Type with one well-known Charset parameter.
    value = bytes((media, 0x81)) + integer
    return bytes((len(value),)) + value


class BrowsingGateway(wap.Receiver):
    def __init__(self, output, origins, *, hex_dumps=False):
        super().__init__(output, hex_dumps=hex_dumps, client_sdu_limit=CLIENT_SDU_LIMIT)
        self.origins = frozenset(origins)

    def handle_wsp(self, peer, tid, data, now):
        if data[:1] == bytes((wap.POST,)) and peer in self.sessions:
            session = self.sessions[peer]
            session.touched = now
            return error_reply(405, 'This WAP gateway serves GET requests.', session.client_sdu)
        return super().handle_wsp(peer, tid, data, now)

    def get_reply(self, uri, client_sdu):
        try:
            url = parse_url(uri)
        except ValueError:
            return error_reply(400, 'Invalid WAP URL.', client_sdu)
        key = origin_key(url)
        if key not in self.origins:
            return error_reply(403, 'This origin is outside the WAP gateway list.', client_sdu)

        scheme, host, port = key
        connection_type = HTTPSConnection if scheme == 'https' else HTTPConnection
        connection = connection_type(host, port, timeout=HTTP_TIMEOUT)
        target = url.path or '/'
        if url.query:
            target += '?' + url.query
        try:
            connection.request('GET', target, headers={
                'Accept': ACCEPT, 'Accept-Encoding': 'identity', 'User-Agent': 'Ogygia-WAP/1.0',
            })
            with connection.getresponse() as response:
                result = self.origin_reply(uri, response, client_sdu)
                wap.LOG.info('HTTP GET origin=%r status=%d wsp_bytes=%d', key, response.status, len(result))
                return result
        except (OSError, HTTPException, ValueError) as error:
            wap.LOG.warning('HTTP GET origin=%r failed: %s', key, error)
            return error_reply(502, 'The origin could not be reached.', client_sdu)
        finally:
            connection.close()

    def origin_reply(self, uri, response, client_sdu):
        if response.status in REDIRECTS:
            location = response.getheader('Location')
            if not location:
                return error_reply(502, 'Origin redirect did not include a URL.', client_sdu)
            target = urljoin(uri, location)
            if origin_key(parse_url(target)) not in self.origins:
                return error_reply(403, 'The redirect points outside the WAP gateway list.', client_sdu)
            headers = bytes((MEDIA['text/plain'], LOCATION)) + target.encode('ascii') + b'\0'
            result = reply(301 if response.status == 301 else 302, headers)
            if len(result) > client_sdu:
                return error_reply(502, 'The redirect exceeds the WAP reply limit.', client_sdu)
            return result
        if not 200 <= response.status < 300:
            return error_reply(response.status, f'Origin returned HTTP {response.status}.', client_sdu)
        field = content_type_field(response.getheader('Content-Type'))
        if field is None or response.getheader('Content-Encoding', 'identity').lower() != 'identity':
            return error_reply(415, 'Use a WAP page or an image in a supported format.', client_sdu)
        prefix = reply(response.status, field)
        limit = max(0, client_sdu - len(prefix))
        body = response.read(limit + 1)
        if len(body) > limit:
            return error_reply(502, 'The page exceeds the WAP reply limit.', client_sdu)
        return prefix + body


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', action='append', type=allowed_origin, required=True,
                        metavar='SCHEME://HOST[:PORT]', help='Allow exact origin, repeat for linked origins')
    parser.add_argument('--bind', type=ipaddress.ip_address, default='127.0.0.1')
    parser.add_argument('--port', type=int, default=9201)
    parser.add_argument('--output', type=Path, default=Path('captures/wap-browsing'))
    parser.add_argument('--hex-dumps', action='store_true')
    args = parser.parse_args(argv)
    family = socket.AF_INET if args.bind.version == 4 else socket.AF_INET6
    if not args.bind.is_loopback:
        parser.error('The browsing gateway must bind to loopback')
    if not 1 <= args.port <= 65535:
        parser.error('Port must be 1 through 65535')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as listener:
            listener.bind((str(args.bind), args.port))
            gateway = BrowsingGateway(args.output, args.origin, hex_dumps=args.hex_dumps)
            wap.LOG.info('WAP browsing gateway listening on %s UDP %d', args.bind, args.port)
            wap.serve(gateway, listener)
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        parser.exit(1, f'{parser.prog}: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
