"""HTTPS allowlist check for the invite-only Open ID WAP gateway."""

from contextlib import closing
from http.client import HTTPException, HTTPSConnection
import json
import socket
import ssl

from .wap_udp import OPEN_ID_GATEWAY_HOST


ACCESS_PATH = '/api/wap/access'


class _GatewayHTTPS(HTTPSConnection):
    def __init__(self, address):
        self.address = address
        self.tls_context = ssl.create_default_context()
        super().__init__(OPEN_ID_GATEWAY_HOST, timeout=3, context=self.tls_context)

    def connect(self):
        # Use the same destination and IP family as WAP while verifying the HTTPS hostname.
        family, (host, _, *scope) = self.address
        raw = socket.socket(family, socket.SOCK_STREAM)
        try:
            raw.settimeout(self.timeout)
            raw.connect((host, self.port, *scope))
            self.sock = self.tls_context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def verify_invitation(address):
    """Require the gateway to confirm the connection's source IP before probing WAP."""
    try:
        with closing(_GatewayHTTPS(address)) as connection:
            connection.request('GET', ACCESS_PATH, headers={'Accept': 'application/json',
                                                            'Cache-Control': 'no-cache'})
            response = connection.getresponse()
            if response.status not in (200, 403) or response.headers.get_content_type() != 'application/json':
                raise ValueError('The gateway did not provide an invitation decision.')
            payload = response.read(1025)
    except (OSError, HTTPException) as error:
        raise OSError(f'Could not verify the WAP invitation: {error}') from error
    try:
        data = json.loads(payload) if len(payload) <= 1024 else None
    except ValueError:
        data = None
    allowed = data.get('allowed') if isinstance(data, dict) else None
    if response.status == 200 and allowed is True:
        return
    if response.status == 403 and allowed is False:
        raise ValueError('This IP address is not on the WAP gateway invitation list.')
    raise ValueError('The gateway did not provide a valid invitation decision.')
