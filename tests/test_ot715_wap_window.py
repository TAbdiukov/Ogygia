import socket
from time import monotonic, sleep
from types import SimpleNamespace

import pytest

from ot715.wap_udp import FIRMWARE_SHA256
from ot715.wap_window import WindowInternet, load_gateway
from ot715.wap_window import GatewayProbe as OT715Probe
from ot756.wap_udp import GatewayProbe as OT756Probe
from phoneemu import open_id_wap, wap_gateway, wap_udp
from scripts.wap_reference_receiver import Receiver, load_profile


def machine_for_window():
    return SimpleNamespace(firmware=SimpleNamespace(sha256=FIRMWARE_SHA256),
                           quanta=0, _wap_udp=None,
                           uc=SimpleNamespace(hook_del=lambda hook: None),
                           _code_hook=lambda hook, address: address)


def test_window_gateway_toggle_and_rebind(tmp_path):
    notices, menu_states, settings = [], [], []
    ui = SimpleNamespace(set_notice=notices.append, set_internet_enabled=menu_states.append,
                         configure_internet_gateway=lambda *values, **callbacks: settings.append(values))
    machine = machine_for_window()
    prefs = tmp_path / 'preferences' / 'wap-gateway.json'
    internet = WindowInternet(machine, ui, tmp_path / 'traces', prefs)
    assert settings == [('127.0.0.1', 9201, False)]
    assert not internet.enabled and machine._wap_udp is None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.settimeout(1)
        host, port = listener.getsockname()
        try:
            assert internet.apply_gateway(host, port, False) == (host, port, False)
            assert load_gateway(prefs) == (f'{host}:{port}', False)
            with pytest.raises(ValueError, match='Allow remote gateways'):
                internet.apply_gateway('192.0.2.1', port, False)
            assert load_gateway(prefs) == (f'{host}:{port}', False)

            internet.toggle()
            transport = machine._wap_udp
            assert internet.enabled and transport is internet.transport
            assert transport.send_at(1, b'test') == 0
            assert listener.recv(32) == b'test'
            transport.binding = (0, 8502)
            connection = transport.socket
            transport.ingress.append(((0, 8502, b'peer'), b'pending'))
            internet.toggle()
            assert connection.fileno() == -1 and transport.socket is None
            assert not transport.ingress and transport.binding is None and transport.status_pending
            assert not internet.enabled

            internet.toggle()
            assert internet.transport is transport
            replacement = machine_for_window()
            internet.rebind(replacement)
            assert machine._wap_udp is None and transport.trace.closed
            assert internet.enabled and replacement._wap_udp is internet.transport
            assert replacement._wap_udp.send_at(2, b'rebound') == 0
            assert listener.recv(32) == b'rebound'
        finally:
            internet.close()
    assert replacement._wap_udp is None and not internet.enabled
    assert menu_states == [True, False, True, False, True, False]


def test_gateway_probe_negotiates_wsp_1_0_and_disconnects(tmp_path):
    receiver = Receiver(tmp_path, profile=load_profile('profiles/ot715.json'))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.settimeout(1)
        probe = WindowInternet.probe_gateway(*listener.getsockname(), False)
        try:
            assert probe.poll() is None
            connect, peer = listener.recvfrom(256)
            reply, = receiver.receive(peer, connect)
            assert peer in receiver.sessions
            listener.sendto(reply, peer)
            assert probe.poll() == 'Gateway replied to WAP Connect.'
            assert receiver.receive(peer, listener.recv(256)) == ()
            assert receiver.receive(peer, listener.recv(256)) == ()
            assert peer not in receiver.sessions
        finally:
            probe.close()


@pytest.mark.parametrize('probe_type', (OT715Probe, OT756Probe))
def test_gateway_probe_verifies_the_outstanding_connect_transaction(probe_type):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.settimeout(1)
        probe = probe_type((socket.AF_INET, listener.getsockname()))
        try:
            _, peer = listener.recvfrom(32)
            listener.sendto(bytes.fromhex('1c 80 01'), peer)
            assert probe.poll() is None
            assert listener.recv(32) == bytes.fromhex('1c 00 01')
            listener.sendto(bytes.fromhex('16 80 01 02 01 00 00'), peer)
            assert probe.poll() == 'Gateway replied to WAP Connect.'
            assert listener.recv(32) == bytes.fromhex('18 00 01')
            assert listener.recv(32) == bytes.fromhex('0e 00 02 00 05 01')
        finally:
            probe.close()


@pytest.mark.parametrize(('regular_probe', 'version'), [(OT715Probe, 0x10), (OT756Probe, 0x13)])
@pytest.mark.parametrize('host', ['wap.open.id.au', 'gateway.example'])
def test_named_gateway_saves_without_dns_and_forwards_to_the_regular_probe(tmp_path, monkeypatch,
                                                                         regular_probe, version, host):
    resolved = []
    verified = []
    invite_only = host == 'wap.open.id.au'

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.settimeout(0.02)

        def resolve(host, port, *, type, proto):
            resolved.append((host, port, type, proto))
            return [(socket.AF_INET, type, proto, '', listener.getsockname())]

        monkeypatch.setattr(wap_udp.socket, 'getaddrinfo', resolve)
        monkeypatch.setattr(wap_gateway, 'verify_invitation', verified.append)
        gateway = tmp_path / 'wap-gateway.json'
        wap_gateway.save_gateway_preferences(gateway, f'{host}:9201', True)
        assert wap_gateway.load_gateway_preferences(gateway) == (f'{host}:9201', True)
        assert wap_udp.endpoint('WAP.OPEN.ID.AU.:9201', True) == (socket.AF_UNSPEC, ('wap.open.id.au', 9201))
        with pytest.raises(ValueError, match='Allow remote gateways'):
            wap_gateway.probe_window_gateway(host, 9201, False, regular_probe)
        assert not resolved

        probe = wap_gateway.probe_window_gateway(host, 9201, True, regular_probe)
        try:
            for _ in range(50):
                assert probe.poll() is None
                try:
                    connect, peer = listener.recvfrom(32)
                except TimeoutError:
                    continue
                break
            else:
                pytest.fail('The regular probe did not send its WSP Connect.')
            assert connect == bytes((0x0e, 0, 1, 0x22, 1, version, 0, 0))
            assert resolved == [(host, 9201, socket.SOCK_DGRAM, socket.IPPROTO_UDP)]
            assert verified == ([(socket.AF_INET, listener.getsockname())] if invite_only else [])
            listener.sendto(bytes.fromhex('12 80 01 02 01 00 00'), peer)
            assert probe.poll() == ('Invitation confirmed. ' if invite_only else '') + 'Gateway replied to WAP Connect.'
            assert listener.recv(32) == bytes.fromhex('18 00 01')
            assert listener.recv(32) == bytes.fromhex('0e 00 02 00 05 01')
        finally:
            probe.close()


@pytest.mark.parametrize(('status', 'payload', 'outcome'), [
    (200, b'{"allowed":true}', None),
    (403, b'{"allowed":false}', 'not on the WAP gateway invitation list'),
    (200, b'{"allowed":1}', 'valid invitation decision'),
    (404, b'{}', 'invitation decision'),
])
def test_invitation_requires_an_explicit_https_allowlist_response(monkeypatch, status, payload, outcome):
    destination = (socket.AF_INET, ('192.0.2.20', 9201))
    requests = []
    closed = []
    response = SimpleNamespace(status=status, read=lambda limit: payload[:limit],
                               headers=SimpleNamespace(get_content_type=lambda: 'application/json'))

    class Connection:
        def __init__(self, address):
            assert address == destination

        def close(self):
            closed.append(True)

        def request(self, method, path, *, headers):
            requests.append((method, path, headers))

        def getresponse(self):
            return response

    monkeypatch.setattr(open_id_wap, '_GatewayHTTPS', Connection)
    if outcome is None:
        open_id_wap.verify_invitation(destination)
    else:
        with pytest.raises(ValueError, match=outcome):
            open_id_wap.verify_invitation(destination)
    assert requests == [('GET', '/access', {'Accept': 'application/json', 'Cache-Control': 'no-cache'})]
    assert closed == [True]


def test_invite_denial_prevents_regular_wap_probe(monkeypatch):
    monkeypatch.setattr(wap_gateway, 'resolve_udp_address', lambda _: (socket.AF_INET, ('127.0.0.1', 9201)))

    def deny(_):
        raise ValueError('Invite denied')

    monkeypatch.setattr(wap_gateway, 'verify_invitation', deny)
    probe = wap_gateway.probe_window_gateway('wap.open.id.au', 9201, True,
                                             lambda _: pytest.fail('Sent WSP Connect after invite denial'))
    deadline = monotonic() + 2
    try:
        with pytest.raises(ValueError, match='Invite denied'):
            while monotonic() < deadline:
                probe.poll()
                sleep(0.01)
    finally:
        probe.close()
