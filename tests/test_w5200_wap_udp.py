"""LG's native WAP UI and datagrams through the shared loopback gateway."""

from argparse import Namespace
from hashlib import sha256
import os
from pathlib import Path
import socket
from time import monotonic
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.savestates import save_state
from phoneemu.wap_window import WindowInternet
from scripts.wap_reference_receiver import GET, Receiver, load_profile, parse_datagram
from w5200.config import load_config
from w5200.input import LOGICAL_KEYS
from w5200.machine import Machine
from w5200.models.lg_w5200.machine import W5200_V309_SHA256
from w5200.session import RuntimeSession
from w5200.startup_settings import (ACTIVE_PROFILE, COMMIT_PROFILE_SELECTION, OPTIMIZED_HOME,
                                    PROFILE_BASE, PROFILE_SIZE)
from w5200.state import before_save
from w5200.trace import Trace
from w5200.wap_udp import WapUdp


ROOT = Path(__file__).resolve().parents[1]


def test_optimized_startup_selects_profile_one_and_saves_english(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to the external V309 BIF')
    config = load_config(overrides=['sim.inserted=true', 'audio.playback=false',
                                    'audio.wav_dump=false', 'display.dump_frames=false'])
    config['nvram'].update(path=str(tmp_path / 'w5200.nv'), fresh=True)
    session = RuntimeSession(firmware, config, tmp_path / 'phone', categories='host')
    receiver = Receiver(tmp_path / 'gateway', profile=load_profile(ROOT / 'profiles/ot715.json'))
    preferences = tmp_path / 'startup-settings.json'
    requests = []
    transport = None

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.setblocking(False)

        def attach():
            host, port = listener.getsockname()
            args = Namespace(wap_udp_adapter=f'{host}:{port}', allow_nonloopback=False,
                             wap_udp_trace=None, wap_udp_replay=None)
            adapter = WapUdp(args, session.trace.directory)
            adapter.attach(session.machine)
            return adapter

        def until(predicate, seconds=60):
            deadline = monotonic() + seconds
            while not predicate():
                assert monotonic() < deadline, 'W5200 profile startup or browser timed out'
                session.machine.run(1, realtime=True)
                while True:
                    try:
                        data, peer = listener.recvfrom(65535)
                    except BlockingIOError:
                        break
                    requests.append(parse_datagram(data))
                    for reply in receiver.receive(peer, data):
                        listener.sendto(reply, peer)

        def boot():
            phone = session.machine
            until(lambda: phone.network.registered and phone.u32(0x08131F20) == 0
                  and 'main' in phone.display.frames
                  and caption((0, 112, 42, 128)) in ('215480bab5523f', '0541cd722930b8'), seconds=180)
            assert phone._startup_settings is None

        def key(name):
            phone = session.machine
            code = LOGICAL_KEYS[name]
            completed = phone.callbacks.completed_keys
            received = phone.key_received_count
            phone.queue_key(code, 1, name)
            release_at = phone.virtual_ticks + 25
            until(lambda: phone.virtual_ticks >= release_at)
            phone.queue_key(code, 0, name)
            until(lambda: phone.callbacks.completed_keys >= completed + 2
                  and phone.key_received_count >= received + 2)

        def open_homepage():
            for name, headers in (
                ('Soft1', ('0d1953554389e5', '5294ab4805c506')),
                ('Digit8', ('8aa5b324308bfd', '1e986f65bbc540')),
                ('Digit1', ()),
            ):
                key(name)
                if headers:
                    until(lambda: caption((0, 0, 104, 20)) in headers)

        def caption(box):
            image = session.machine.display.frames['main'].image
            return sha256(image.crop(box).tobytes()).hexdigest()[:14]

        try:
            transport = attach()
            boot()
            open_homepage()
            until(lambda: caption((25, 62, 108, 95)) == 'abad2770ac92e5')
            assert not requests
            transport.close()
            transport = None

            assert session.restart('reset_requested')
            transport = attach()
            boot()
            phone = session.machine
            for name in ('Soft1', 'Digit8', 'Digit4', 'Down', 'Soft1', 'Soft1'):
                key(name)
                settle_at = phone.virtual_ticks + 140
                until(lambda: phone.virtual_ticks >= settle_at)
            assert phone.read(ACTIVE_PROFILE, 1) == b'\x01'
            transport.close()
            transport = None

            assert session.restart('reset_requested', startup_mode='optimized-always',
                                   startup_preferences=preferences)
            assert session.startup_mode == 'optimized-always' and preferences.is_file()
            transport = attach()
            phone = session.machine
            selections = []
            profile_two = PROFILE_BASE + PROFILE_SIZE
            phone.uc.hook_add(UC_HOOK_CODE, lambda *_: selections.append((
                phone.read(ACTIVE_PROFILE, 2), phone.read(profile_two, PROFILE_SIZE))),
                begin=COMMIT_PROFILE_SELECTION, end=COMMIT_PROFILE_SELECTION)
            boot()
            assert selections == [(b'\x01\x00', phone.read(profile_two, PROFILE_SIZE))]
            assert phone.read(0x081325BA, 1) == phone.read(0x080D7A55, 1) == b'\x01'
            assert phone.read(ACTIVE_PROFILE, 1) == b'\x00'
            open_homepage()
            until(lambda: transport.counts['sent'] >= 4 and transport.counts['pulled'] >= 2)
            assert any(p.payload.startswith(bytes([GET, len(OPTIMIZED_HOME)]) + OPTIMIZED_HOME)
                       for p in requests)
            due = session.machine.virtual_ticks + 100
            until(lambda: session.machine.virtual_ticks >= due)
            session.machine.display.frames['main'].image.save(tmp_path / 'english-wap.png')
            transport.close()
            transport = None

            assert session.restart('reset_requested', startup_mode='no-action')
            boot()
            assert session.machine.read(0x081325BA, 1) == session.machine.read(0x080D7A55, 1) == b'\x01'
            assert session.machine.read(ACTIVE_PROFILE, 1) == b'\x00'
            assert OPTIMIZED_HOME in session.machine.read(PROFILE_BASE + 0x18, 40)
            assert session.machine.read(PROFILE_BASE + 0xBD, 4) == b'\x7f\x00\x00\x01'
            assert session.machine.read(PROFILE_BASE + 0x110, 5) == b'\x02\x00\x01\x12\x3f'
        finally:
            if transport is not None:
                transport.close()
            session.close('startup settings test')


def test_v309_loads_compiled_wml_by_native_keypad_and_udp(tmp_path, monkeypatch):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to the external V309 BIF')
    config = load_config(overrides=['sim.inserted=true', 'input.allow_any=true',
                                    'audio.playback=true', 'audio.wav_dump=false',
                                    'display.dump_frames=false'])
    config['nvram'].update(path=None, fresh=True)
    trace = Trace(tmp_path / 'phone', 'key,lcd,network')
    machine = Machine(firmware, config, trace)
    heard = set()
    monkeypatch.setattr(machine.audio, '_play', lambda pcm, channel, **_: heard.add(channel) if pcm else None)
    receiver = Receiver(tmp_path / 'gateway', profile=load_profile(ROOT / 'profiles/ot715.json'))
    requests = []
    transport = None
    stage = 0

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.setblocking(False)
        host, port = listener.getsockname()

        def advance():
            machine.run(1, realtime=True)
            while True:
                try:
                    data, peer = listener.recvfrom(65535)
                except BlockingIOError:
                    return
                requests.append(parse_datagram(data))
                for response in receiver.receive(peer, data):
                    listener.sendto(response, peer)

        def until(predicate, seconds=60):
            deadline = monotonic() + seconds
            while not predicate():
                assert monotonic() < deadline, f'Native WAP step {stage} timed out'
                advance()

        def wait_ticks(ticks):
            due = machine.virtual_ticks + ticks
            until(lambda: machine.virtual_ticks >= due)

        def digest():
            frame = machine.display.frames.get('main')
            return frame.digest if frame else None

        def internet_icon_visible():
            image = machine.display.frames['main'].image
            # The Internet label is stable while the globe animates below it.
            return sha256(image.crop((0, 0, 128, 48)).tobytes()).hexdigest().startswith('f7000a0dd469')

        def key(name):
            nonlocal stage
            stage += 1
            code = LOGICAL_KEYS[name]
            completed = machine.callbacks.completed_keys
            received = machine.key_received_count
            machine.queue_key(code, 1, name)
            wait_ticks(25)
            machine.queue_key(code, 0, name)
            until(lambda: machine.callbacks.completed_keys >= completed + 2
                  and machine.key_received_count >= received + 2)
            wait_ticks(140)
            machine.display.frames['main'].image.save(tmp_path / f'{stage:02}-{name}.png')

        def enter_text(value):
            count = machine.text_input.counts['completed'] + len(value)
            assert not machine.text_input.queue_text(value)['rejected']
            until(lambda: machine.text_input.counts['completed'] >= count)
            key('Soft1')

        def edit(value):
            parent = digest()
            key('Soft1')
            enter_text(value)
            until(lambda: digest() == parent)

        try:
            args = Namespace(wap_udp_adapter=f'{host}:{port}', allow_nonloopback=False,
                             wap_udp_trace=None, wap_udp_replay=None)
            transport = WapUdp(args, trace.directory)
            transport.attach(machine)
            transport.set_dialup_monitor(machine.audio)
            until(lambda: machine.network.registered and machine.u32(0x08131F20) == 0 and digest(), 180)
            wait_ticks(650)
            key('Soft1')
            key('Digit8')
            internet_menu = digest()
            for name in ('Digit4', 'Soft1', 'Down', 'Soft1'):
                key(name)
            edit('wap.test/')
            for _ in range(5):
                key('Down')
            key('Soft1')
            edit('127000000001')
            key('Down')
            edit('123')
            for _ in range(4):
                key('Soft2')
            assert not requests
            assert not any(str(channel).startswith('dialup-') for channel in heard)
            key('Digit1')
            until(lambda: (digest() or '').startswith('694c0b0ef2c5'))
            assert any(packet.payload.startswith(bytes([GET, 16]) + b'http://wap.test/')
                       for packet in requests)
            assert transport.counts['sent'] >= 4
            assert transport.counts['received'] >= 2 and transport.counts['pulled'] >= 2
            assert {'dialup-connect', 'dialup-send', 'dialup-receive'} <= heard
            with pytest.raises(ValueError, match='Close the active WAP connection'):
                before_save(machine)
            key('Soft1')
            until(lambda: (digest() or '').startswith('1d6b567e2544'))
            key('EndPower')
            key('Soft1')
            until(lambda: not transport.bound and not transport.awaiting_release)
            until(lambda: not machine.network.pending and machine.network.active is None)
            until(internet_icon_visible)
            state = tmp_path / 'after-exit.ppst'
            save_state(machine, state)
            assert state.is_file()
            transport.set_dialup_monitor(None)
            heard.clear()
            requests.clear()
            key('Soft1')
            until(lambda: digest() == internet_menu)
            key('Digit5')
            enter_text('wap.test/again')
            until(lambda: (digest() or '').startswith('694c0b0ef2c5'))
            assert any(packet.payload.startswith(bytes([GET, 21]) + b'http://wap.test/again')
                       for packet in requests)
            assert not any(str(channel).startswith('dialup-') for channel in heard)
            transport.replace_live_socket(None)
            assert not transport.snapshot()['enabled']
            key('EndPower')
            key('Soft1')
            until(lambda: not transport.bound and not transport.awaiting_release)
        finally:
            if transport is not None:
                transport.close()
            machine.audio.close()
            trace.close()


def test_lg_window_uses_shared_gateway_callbacks(tmp_path):
    def machine():
        return SimpleNamespace(firmware=SimpleNamespace(sha256=W5200_V309_SHA256), code_base=0x00FFFFF8,
                               network=SimpleNamespace(enabled=True), quanta=0, _wap_udp=None,
                               audio=SimpleNamespace(closed=False, monitor_available=False,
                                                     stop=lambda _channel: None),
                               uc=SimpleNamespace(hook_add=lambda *args, **kwargs: object(),
                                                  hook_del=lambda hook: None))

    settings, toggles, controls = [], [], []
    ui = SimpleNamespace(configure_internet_gateway=lambda *values, **_: settings.append(values),
                         configure_dialup_monitor=controls.append,
                         set_notice=lambda message: None, set_internet_enabled=toggles.append)
    original, replacement = machine(), machine()
    preferences = tmp_path / 'lg-w5200' / 'wap-gateway.json'
    internet = WindowInternet(original, ui, tmp_path, preferences, transport_type=WapUdp)
    assert settings == [('127.0.0.1', 9201, False)] and original._wap_udp is None
    toggle_monitor, = controls
    assert toggle_monitor() is True and original._wap_udp is None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.settimeout(1)
        host, port = listener.getsockname()
        internet.apply_gateway(host, port, False)
        assert preferences.is_file()
        try:
            internet.toggle()
            assert original._wap_udp.dialup_monitor.audio is original.audio
            original._wap_udp.send_at(1, b'first')
            assert listener.recv(20) == b'first'
            internet.rebind(replacement)
            assert original._wap_udp is None and replacement._wap_udp is not None
            assert replacement._wap_udp.dialup_monitor.audio is replacement.audio
            assert toggle_monitor() is False and replacement._wap_udp.dialup_monitor is None
            replacement._wap_udp.send_at(2, b'rebound')
            assert listener.recv(20) == b'rebound'
        finally:
            internet.close()
    assert toggles == [True, False, True, False]
