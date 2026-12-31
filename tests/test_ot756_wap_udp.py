from argparse import Namespace
import json
import socket
from types import SimpleNamespace

import pytest
from ot756 import wap_udp


def options(*, adapter=None, replay=None, trace=None):
    return Namespace(wap_udp_adapter=adapter, wap_udp_replay=replay,
                     wap_udp_trace=trace, allow_nonloopback=False)


def fixture_machine(epoch):
    memory = bytearray(0x4000)

    def write(address, data):
        memory[address:address+len(data)] = data

    return SimpleNamespace(
        _wap_udp=None, quanta=epoch,
        uc=SimpleNamespace(hook_add=lambda *args, **kwargs: 0, hook_del=lambda hook: None),
        read=lambda address, size: memory[address:address+size], write=write,
        u32=lambda address: int.from_bytes(memory[address:address+4], 'little'),
    )


def test_endpoint_requires_explicit_nonloopback_for_unresolved_names():
    assert wap_udp.endpoint('127.0.0.1:9201') == (socket.AF_INET, ('127.0.0.1', 9201))
    assert wap_udp.endpoint('[::1]:9201') == (socket.AF_INET6, ('::1', 9201))
    with pytest.raises(ValueError, match='allow-nonloopback'):
        wap_udp.endpoint('192.0.2.1:9201')
    with pytest.raises(ValueError, match='allow-nonloopback'):
        wap_udp.endpoint('[::ffff:192.0.2.1]:9201')
    assert wap_udp.endpoint('192.0.2.1:9201', True)[1] == ('192.0.2.1', 9201)
    assert wap_udp.endpoint('GATEWAY.example', True) == (socket.AF_UNSPEC, ('gateway.example', 9201))
    assert wap_udp.endpoint('gateway.example:9210', True) == (socket.AF_UNSPEC, ('gateway.example', 9210))
    for invalid in ('localhost:9201', '127.0.0.1:0', '127.0.0.1:65536'):
        with pytest.raises(ValueError):
            wap_udp.endpoint(invalid)
    for invalid in ('https://gateway.example', 'bad_name.example:9201', '[gateway.example]:9201'):
        with pytest.raises(ValueError):
            wap_udp.endpoint(invalid, True)


def test_datagrams_are_traced_and_replayed_at_ingress_epoch(tmp_path, monkeypatch):
    live_path = tmp_path / 'live.jsonl'
    route = (8502, 0, bytes.fromhex('040023f17f000001'))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(('127.0.0.1', 0))
        receiver.settimeout(2)
        live = wap_udp.WapUdp(options(adapter=f'127.0.0.1:{receiver.getsockname()[1]}',
                                      trace=live_path), tmp_path)
        machine = fixture_machine(10)
        live.attach(machine)
        live.route = route
        try:
            assert live.send(b'fixture WTP invoke') == 0
            data, sender = receiver.recvfrom(100)
            assert data == b'fixture WTP invoke'
            receiver.sendto(b'fixture WTP result', sender)
            assert not live.ingress
            machine.quanta += 1
            live.advance()
            assert live.ingress.popleft() == (route, b'fixture WTP result')
        finally:
            live.close()

    def no_socket(*_args):
        pytest.fail('Replay opened a host socket')

    monkeypatch.setattr(socket, 'socket', no_socket)
    replay_path = tmp_path / 'replay.jsonl'
    replay = wap_udp.WapUdp(options(replay=live_path, trace=replay_path), tmp_path)
    machine.quanta = 10
    replay.attach(machine)
    replay.route = route
    try:
        replay.advance()
        assert not replay.ingress
        assert replay.send(b'fixture WTP invoke') == 0
        machine.quanta = 11
        replay.advance()
        replay.advance()
        assert list(replay.ingress) == [(route, b'fixture WTP result')]
    finally:
        replay.close()
    assert live_path.read_text() == replay_path.read_text()


def test_receive_rejects_short_guest_buffer_without_writing(tmp_path):
    trace = tmp_path / 'empty.jsonl'
    trace.touch()
    replay = wap_udp.WapUdp(options(replay=trace), tmp_path)
    machine = fixture_machine(0)
    replay.attach(machine)
    replay.callback = (None, 0, 0x1cbc, (8502, 0, bytes.fromhex('040023f17f000001')), b'abc', wap_udp.PUMP)
    try:
        machine.write(0x1000, bytes.fromhex('0011000000120000'))
        machine.write(0x1200, b'\x02\0\0\0')
        assert replay.pull(0, 8502, 0x1300, 0x1000) == -1
        assert machine.read(0x1100, 3) == b'\0' * 3
        assert machine.u32(0x1200) == 2
        machine.write(0x1200, b'\x03\0\0\0')
        assert replay.pull(0, 8502, 0x1300, 0x1000) == 0
        assert machine.read(0x1100, 3) == b'abc'
        assert machine.read(0x1300, 8) == bytes.fromhex('040023f17f000001')
        assert replay.pull(0, 8502, 0x1300, 0x1000) == -1
    finally:
        replay.close()


def test_disabling_live_socket_queues_one_native_link_loss(tmp_path):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(('127.0.0.1', 0))
        address = f'127.0.0.1:{receiver.getsockname()[1]}'
        live = wap_udp.WapUdp(options(adapter=address), tmp_path)
        route = (8502, 0, bytes(8))
        live.attach(fixture_machine(10))
        live.route = route
        live.ingress.append((route, b'undelivered'))
        try:
            active = live.socket
            live.set_live_enabled(False)
            live.set_live_enabled(False)
            assert active.fileno() == -1 and live.socket is None and live.route is None
            assert list(live.ingress) == [(route, None)]
            live.advance()
            live.set_live_enabled(True)
            assert live.socket is not active and live.socket.getpeername() == receiver.getsockname()
        finally:
            live.close()


def test_live_gateway_switch_keeps_old_socket_on_failure_and_replaces_it_on_success(tmp_path, monkeypatch):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as old, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as new:
        old.bind(('127.0.0.1', 0))
        new.bind(('127.0.0.1', 0))
        new.settimeout(2)
        live = wap_udp.WapUdp(options(adapter=f'127.0.0.1:{old.getsockname()[1]}'), tmp_path)
        live.attach(fixture_machine(10))
        route = (8502, 0, bytes(8))
        live.route = route
        live.ingress.append((route, b'old reply'))
        original = live.socket
        destination = socket.AF_INET, new.getsockname()
        preferences = tmp_path / 'wap-gateway.json'
        wap_udp.save_gateway_preferences(preferences, f'127.0.0.1:{old.getsockname()[1]}', False)
        saved = preferences.read_bytes()

        def rejected(_address):
            raise OSError('Controlled socket error')

        def save_rejected(_temporary, _path):
            raise OSError('Controlled preference error')

        def persist():
            wap_udp.save_gateway_preferences(preferences, f'127.0.0.1:{new.getsockname()[1]}', False)

        try:
            with monkeypatch.context() as patch:
                patch.setattr(wap_udp, '_connect_udp', rejected)
                with pytest.raises(OSError, match='Controlled socket error'):
                    live.set_gateway(destination)
            assert live.socket is original and live.socket.getpeername() == old.getsockname()
            assert list(live.ingress) == [(route, b'old reply')]

            with monkeypatch.context() as patch:
                patch.setattr(wap_udp, 'replace_storage_file', save_rejected)
                with pytest.raises(OSError, match='Controlled preference error'):
                    live.set_gateway(destination, persist=persist)
            assert live.socket is original and live.socket.getpeername() == old.getsockname()
            assert list(live.ingress) == [(route, b'old reply')]
            assert preferences.read_bytes() == saved
            assert not list(tmp_path.glob('*.tmp'))

            live.set_gateway(destination, persist=persist)
            assert original.fileno() == -1 and live.socket.getpeername() == new.getsockname()
            assert wap_udp.load_gateway_preferences(preferences) == (f'127.0.0.1:{new.getsockname()[1]}', False)
            assert live.route is None and list(live.ingress) == [(route, None)]
            live.set_gateway((socket.AF_INET, old.getsockname()))
            live.set_gateway(destination)
            assert list(live.ingress) == [(route, None)]
            assert live.send(b'new request') == 0
            assert new.recv(100) == b'new request'
        finally:
            live.close()


@pytest.mark.parametrize('browsing', [False, True])
def test_gateway_probe_connects_and_disconnects_on_loopback(tmp_path, browsing):
    from scripts.wap_browsing_gateway import BrowsingGateway
    from scripts.wap_reference_receiver import Receiver

    responder = BrowsingGateway(tmp_path, []) if browsing else Receiver(tmp_path)
    responder.get_reply = lambda *_: pytest.fail('The probe requested an origin')
    responder.next_session = 130
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.settimeout(2)
        probe = wap_udp.GatewayProbe((socket.AF_INET, listener.getsockname()))
        try:
            request, peer = listener.recvfrom(128)
            reply, = responder.receive(peer, request)
            assert responder.sessions[peer].session_id == 130
            assert probe.poll() is None
            listener.sendto(b'\x18\x80\x01', peer)
            assert probe.poll() is None
            listener.sendto(reply, peer)
            assert probe.poll() == 'Gateway replied to WAP Connect.'
            for expected in (b'\x18\x00\x01', b'\x0e\x00\x02\x00\x05\x81\x02'):
                data, sender = listener.recvfrom(128)
                assert sender == peer and data == expected
                assert responder.receive(peer, data) == ()
            assert peer not in responder.sessions
        finally:
            probe.close()


def test_gateway_probe_rejects_invalid_reply_and_has_a_deadline(monkeypatch):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.settimeout(2)
        monkeypatch.setattr('phoneemu.wap_window.monotonic', lambda: 5)
        probe = wap_udp.GatewayProbe((socket.AF_INET, listener.getsockname()))
        try:
            _, peer = listener.recvfrom(128)
            listener.sendto(b'\x16\x80\x01\x02\x01\x01\x00', peer)
            with pytest.raises(ValueError, match='invalid WSP ConnectReply'):
                probe.poll()
            monkeypatch.setattr('phoneemu.wap_window.monotonic', lambda: 8)
            with pytest.raises(TimeoutError, match='No WSP ConnectReply'):
                probe.poll()
        finally:
            probe.close()


@pytest.mark.parametrize('site', [wap_udp.PUMP, wap_udp.WAP_RECEIVE])
def test_native_indication_register_order_and_return(tmp_path, site):
    trace = tmp_path / 'empty.jsonl'
    trace.touch()
    replay = wap_udp.WapUdp(options(replay=trace), tmp_path)
    machine = fixture_machine(0)
    registers = list(range(16))
    registers[13] = 0x1f00
    writes = []
    branches = []
    machine.uc.reg_write = lambda reg, value: writes.append((reg, value))
    machine.uc.emu_stop = lambda: pytest.fail('A queued packet should be indicated without waiting')
    machine.pending = None
    if site == wap_udp.WAP_RECEIVE:
        registers[14] = wap_udp.WAP_RECEIVE_RETURN
    saved_lr = registers[14]
    machine.cpu = SimpleNamespace(cpsr=0x33, reg=registers.__getitem__,
                                  set_reg=registers.__setitem__, branch=branches.append)
    def put(address, value):
        machine.write(address, value.to_bytes(4, 'little'))

    for address, value in ((0x660, 0x1a3c), (0x664, 50), (0x668, 0x40),
                           (0x1cbc + 0x18, 0x315913c), (wap_udp.CURRENT_TASK, 0x1bbc)):
        put(address, value)
    read_word = machine.u32
    machine.u32 = lambda addr: wap_udp.WAP_TASK_ENTRY if addr == 0x315913c else read_word(addr)
    replay.attach(machine)
    replay.ingress.append(((8502, 0, bytes(8)), b'abc'))
    try:
        replay.instruction(machine.uc, site, 2, None)
        assert not branches
        put(wap_udp.CURRENT_TASK, 0x1cbc)
        replay.instruction(machine.uc, site, 2, None)
        assert registers[:3] == [0, 0, 8502]
        assert registers[14] == site | 1
        assert branches == [wap_udp.READY | 1]
        other_site = wap_udp.PUMP if site == wap_udp.WAP_RECEIVE else wap_udp.WAP_RECEIVE
        replay.instruction(machine.uc, other_site, 2, None)
        assert replay.callback is not None
        replay.instruction(machine.uc, site, 2, None)
        assert registers[:4] == [0, 1, 2, 3]
        assert registers[14] == saved_lr
        assert writes[0][1] == 0x33
        assert replay.callback is None
    finally:
        replay.close()


def test_mailbox_poll_window_expires(tmp_path, monkeypatch):
    trace = tmp_path / 'empty.jsonl'
    trace.touch()
    replay = wap_udp.WapUdp(options(replay=trace), tmp_path)
    machine = fixture_machine(40)
    stops = []
    machine.pending = None
    machine.uc.emu_stop = lambda: stops.append(machine.quanta)
    machine.cpu = SimpleNamespace(cpsr=0x33, reg=lambda _index: wap_udp.WAP_RECEIVE_RETURN)
    monkeypatch.setattr(wap_udp, 'receive_task', lambda _machine, _task: True)
    replay.attach(machine)
    try:
        replay.receive_poll_until = machine.quanta + wap_udp.RECEIVE_POLL_EPOCHS
        replay.instruction(machine.uc, wap_udp.WAP_RECEIVE, 2, None)
        assert stops == [40]
        machine.quanta = replay.receive_poll_until
        replay.instruction(machine.uc, wap_udp.WAP_RECEIVE, 2, None)
        assert stops == [40]
    finally:
        replay.close()


def test_replay_rejects_misordered_trace(tmp_path):
    trace = tmp_path / 'bad.jsonl'
    with trace.open('w') as output:
        for epoch in (11, 10):
            output.write(json.dumps(dict(epoch=epoch, direction='in', size=0, data='')) + '\n')
    with pytest.raises(ValueError, match='nondecreasing'):
        list(wap_udp.replay_events(trace))
