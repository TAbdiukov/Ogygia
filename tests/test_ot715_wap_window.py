import socket
from types import SimpleNamespace

import pytest

from ot715.wap_udp import FIRMWARE_SHA256
from ot715.wap_window import WindowInternet, load_gateway
from ot715.wap_window import GatewayProbe as OT715Probe
from ot756.wap_udp import GatewayProbe as OT756Probe
from phoneemu import wap_gateway, wap_udp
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
            with pytest.raises(ValueError, match='Select Allow non-loopback gateway'):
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


@pytest.mark.parametrize(('regular_probe', 'version'), [(OT715Probe, 0x10), (OT756Probe, 0x13)])
def test_open_id_preset_saves_without_dns_and_forwards_to_the_regular_probe(tmp_path, monkeypatch,
                                                                          regular_probe, version):
    resolved = []

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.settimeout(0.02)

        def resolve(host, port, *, type, proto):
            resolved.append((host, port, type, proto))
            return [(socket.AF_INET, type, proto, '', listener.getsockname())]

        monkeypatch.setattr(wap_udp.socket, 'getaddrinfo', resolve)
        gateway = tmp_path / 'wap-gateway.json'
        wap_gateway.save_gateway_preferences(gateway, 'wap.open.id.au:9201', True)
        assert wap_gateway.load_gateway_preferences(gateway) == ('wap.open.id.au:9201', True)
        assert wap_udp.endpoint('WAP.OPEN.ID.AU.:9201', True) == (socket.AF_UNSPEC, ('wap.open.id.au', 9201))
        with pytest.raises(ValueError, match='Allow non-loopback gateway'):
            wap_gateway.probe_window_gateway('wap.open.id.au', 9201, False, regular_probe)
        assert not resolved

        probe = wap_gateway.probe_window_gateway('wap.open.id.au', 9201, True, regular_probe)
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
            assert resolved == [('wap.open.id.au', 9201, socket.SOCK_DGRAM, socket.IPPROTO_UDP)]
            listener.sendto(bytes.fromhex('12 80 01 02 01 00 00'), peer)
            assert probe.poll() == 'Gateway replied to WAP Connect.'
            assert listener.recv(32) == bytes.fromhex('18 00 01')
            assert listener.recv(32) == bytes.fromhex('0e 00 02 00 05 01')
        finally:
            probe.close()
