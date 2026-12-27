import socket
from types import SimpleNamespace

import pytest

from ot715.wap_udp import FIRMWARE_SHA256
from ot715.wap_window import WindowInternet, load_gateway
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
