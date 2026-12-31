"""Shared dial-up playback and Internet menu capability selection."""

from argparse import Namespace
from types import SimpleNamespace

import pytest

from ot715.wap_udp import WapUdp as OT715Wap
from ot756.wap_udp import WapUdp as OT756Wap
from phoneemu.audio import HostAudio
from phoneemu.wap_udp import CircuitSwitchedDatagramTransport
from phoneemu.wap_window import WindowInternet
from w5200.wap_udp import WapUdp as W5200Wap


@pytest.mark.parametrize(('transport_type', 'dialup'), [
    (CircuitSwitchedDatagramTransport, True), (W5200Wap, True), (OT715Wap, False), (OT756Wap, False),
])
def test_internet_controller_offers_monitor_for_circuit_switched_backends(tmp_path, transport_type, dialup):
    controls = []
    ui = SimpleNamespace(configure_internet_gateway=lambda *values, **callbacks: None,
                         configure_dialup_monitor=controls.append)
    internet = WindowInternet(object(), ui, tmp_path, tmp_path / 'wap-gateway.json',
                              transport_type=transport_type, gateway='127.0.0.1:9201')
    assert controls == ([internet.toggle_dialup_monitor] if dialup else [])


def test_dialup_audio_plays_live_through_sdl_without_recording(tmp_path, monkeypatch):
    pytest.importorskip('pygame')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    monkeypatch.setattr('phoneemu.audio.dialup.monotonic', lambda: 1.0)
    audio = HostAudio({'playback': True, 'wav_dump': True}, lambda *args, **kwargs: None, tmp_path)
    args = Namespace(wap_udp_adapter=None, allow_nonloopback=False, wap_udp_trace=None, wap_udp_replay=None)
    transport = CircuitSwitchedDatagramTransport(args, tmp_path)
    try:
        transport.set_dialup_monitor(audio)
        transport.dialup_connected()
        assert transport.send_at(1, b'a long outbound datagram') == 0
        transport.dialup_received(b'a long inbound datagram')
        assert transport.send_at(2, b'rapid acknowledgment') == 0
        assert audio.backend == 'pygame.mixer'
        assert set(audio.channels) == {'dialup-connect', 'dialup-send', 'dialup-receive'}
        assert audio.counts['played'] == 3
        assert not audio.wav_path.exists()
        transport.dialup_disconnected()
        assert not audio.channels
        audio.config['enabled'] = False
        transport.dialup_connected()
        assert transport.send_at(3, b'muted') == 0
        assert not audio.channels and audio.counts['played'] == 3
    finally:
        transport.close_host()
        audio.close()
