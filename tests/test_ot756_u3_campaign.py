import json
from pathlib import Path
import socket
import sys
from types import SimpleNamespace

import pytest

from ot756_campaign import select_u3_python as python_selector
from ot756_campaign import u3_campaign as campaign
from wap_reference_receiver import (
    ACK, CONNECT, GTR, INVOKE, POST, RESULT, RID, SEGMENTED_INVOKE, TTR,
    Receiver, parse_datagram, uintvar,
)


@pytest.mark.parametrize('outcome', ['DELIVERED', 'DELIVERED_WITH_DIFFERENCES', 'NOT_DELIVERED', 'INCONCLUSIVE'])
def test_summary_from_status_files(tmp_path, outcome):
    entity_size, entity, part_size, part = campaign.CASES['U3']
    status = dict(case='U3', epoch=470000, segment=1, received_bytes=entity_size,
                  post_seen=True, reply_displayed=True, entity_bytes=entity_size, entity_sha256=entity,
                  part_bytes=part_size, part_sha256=part, segment_sizes=[1400, 1400, 1000])
    if outcome == 'DELIVERED_WITH_DIFFERENCES':
        status.update(part_sha256='bad', reply_displayed=False)
    elif outcome == 'NOT_DELIVERED':
        status.update(post_seen=False, received_bytes=2000, stop='stall', reached='partial body')
    elif outcome == 'INCONCLUSIVE':
        status.update(post_seen=False, received_bytes=0, stop='total wall cap')
    segment = tmp_path / 'segments/0001'
    segment.mkdir(parents=True)
    campaign.write_json(tmp_path / 'status.json', status)
    campaign.write_json(segment / 'status.json', status)
    summary = campaign.summarize(tmp_path)
    assert (tmp_path / 'summary.txt').read_text(encoding='ascii') == summary
    assert summary.startswith(f'Outcome: {outcome}\n')
    assert len(summary.splitlines()) <= 60
    if outcome == 'DELIVERED_WITH_DIFFERENCES':
        assert 'attachment SHA-256 differs' in summary
        assert 'receiver reply display unverified' in summary


def test_stall_requires_no_bytes_and_no_datagrams_and_excludes_deferred_waits():
    now = 0
    stall = campaign.Stall(30, lambda: now)
    assert not stall.expired(0, 0, 0)
    now = 31
    assert not stall.expired(1, 0, 0)
    now = 61
    assert not stall.expired(1, 1, 0)
    now = 91
    assert not stall.expired(1, 1, 10)
    now = 200
    assert not stall.expired(1, 1, 10, deferred=True)
    now = 485
    assert not stall.expired(1, 1, 10)
    now = 515
    assert stall.expired(1, 1, 10)


def test_rotates_and_selects_newest_consistent_pair(tmp_path):
    pairs = [tmp_path / f'pair-0001-{epoch:012d}' for epoch in range(5)]
    for pair in pairs:
        pair.mkdir()
        guest, transport = pair / 'guest.ppst', pair / 'transport.json'
        guest.write_bytes(b'guest')
        transport.write_bytes(b'{}')
        campaign.write_json(pair / 'pair.json', dict(guest_sha256=campaign.digest(guest),
                                                      transport_sha256=campaign.digest(transport)))
    (tmp_path / '.pending-unpublished').mkdir()
    campaign.rotate(tmp_path, 3)
    assert sorted(tmp_path.glob('pair-*')) == pairs[-3:]
    assert campaign.newest_pair(tmp_path) == pairs[-1]
    (pairs[-1] / 'transport.json').write_bytes(b'incomplete')
    assert campaign.newest_pair(tmp_path) == pairs[-2]


@pytest.mark.parametrize('action', ['preflight', 'smoke', 'run', 'resume', 'status', 'summarize'])
def test_dry_run_starts_nothing(action, tmp_path, monkeypatch, capsys):
    def unexpected(*_args, **_kwargs):
        pytest.fail('dry run tried to start a process or socket')

    monkeypatch.setattr(campaign, 'read_git', unexpected)
    monkeypatch.setattr(campaign, 'loopback_socket', unexpected)
    monkeypatch.setattr(campaign, 'run_segment', unexpected)
    directory = tmp_path / 'unused output'
    assert campaign.main([action, '--directory', str(directory), '--dry-run']) == 0
    output = capsys.readouterr().out
    assert f'{action} --directory' in output
    assert 'driver.log' in output and 'receiver.log' in output
    assert 'Dry run' in output
    if action in ('preflight', 'run', 'smoke'):
        plan = json.loads(next(line.removeprefix('Plan: ') for line in output.splitlines()
                               if line.startswith('Plan: ')))
        assert plan['total_seconds'] == (21600 if action == 'smoke' else 43200)
    assert not directory.exists()


def test_python_selection_rejects_314_and_its_native_packages(tmp_path, monkeypatch):
    site = tmp_path / '.venv/Lib/site-packages'
    site.mkdir(parents=True)
    (tmp_path / '.venv/pyvenv.cfg').write_text('version = 3.14.7\n', encoding='utf-8')
    local = str(tmp_path / '.venv/Scripts/python.exe')
    older, current = 'Python 314/python.exe', 'Python 315/python.exe'
    monkeypatch.setattr(python_selector, 'registered_pythons', lambda _env: iter((older, current)))
    monkeypatch.setattr(python_selector.shutil, 'which', lambda candidate: candidate)
    driver_probes = []

    def probe(command, environment):
        executable, _, code = command
        assert 'PYTHONHOME' not in environment
        if executable == local:
            return SimpleNamespace(returncode=1, stdout='')
        if code == python_selector.VERSION:
            return SimpleNamespace(returncode=0, stdout='3.15\n' if executable == current else '3.14\n')
        paths = environment['PYTHONPATH'].split(python_selector.os.pathsep)
        driver_probes.append((executable, paths))
        return SimpleNamespace(returncode=0, stdout=executable + '\n')

    monkeypatch.setattr(python_selector, 'run_probe', probe)
    inherited = {'PYTHONHOME': 'stale', 'PYTHONPATH': str(site)}
    selected, path = python_selector.select(tmp_path, inherited, older)
    assert selected == current
    assert str(site) not in path.split(python_selector.os.pathsep)
    assert driver_probes == [(current, path.split(python_selector.os.pathsep))]
    override = inherited | {'OGYGIA_PYTHON': older}
    assert python_selector.select(tmp_path, override, current) is None
    assert python_selector.select(tmp_path, override, current, require_driver=False) is None


def invoke(tid, payload, *, psn=0, flags=TTR):
    """Test-only WTP sender for the fixture's segmented class 2 requests."""
    kind = SEGMENTED_INVOKE if psn else INVOKE
    extra = psn if psn else 0x12
    return bytes(((kind << 3) | flags,)) + tid.to_bytes(2, 'big') + bytes((extra,)) + payload


def test_udp_receiver_restores_mid_group_and_preserves_entity(tmp_path):
    part = bytes(range(256)) * 425 + bytes(range(181))
    header = b'\x83x-fixture\0' + b'a' * 48 + b'\0'
    body = b'\x01' + uintvar(len(header)) + uintvar(len(part)) + header + part
    assert (len(body), len(part)) == (109046, 108981)
    uri = b'http://origin.test/upload'
    wsp = bytes((POST, len(uri), 1)) + uri + b'\xa4' + body
    chunks = [wsp[i:i + 1400] for i in range(0, len(wsp), 1400)]

    def group_packet(psn):
        flags = TTR if psn == len(chunks) - 1 else GTR if psn % 3 == 2 else 0
        return invoke(2, chunks[psn], psn=psn, flags=flags)

    def bind(listener, client, output):
        listener.bind(('127.0.0.1', 0))
        client.bind(('127.0.0.1', 0))
        listener.setblocking(False)
        client.settimeout(2)
        wire = campaign.Loopback(listener, Receiver(output, 3, 309248))
        wire.peer = client.getsockname()
        return wire

    def transmit(wire, client, packet, epoch):
        client.sendto(packet, wire.listener.getsockname())
        wire.pump(epoch)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        wire = bind(listener, client, tmp_path / 'first')
        transmit(wire, client, invoke(1, bytes((CONNECT, 0x10, 0, 0))), 0)
        assert parse_datagram(client.recv(1500)).kind == RESULT
        for psn in range(40):
            transmit(wire, client, group_packet(psn), psn + 1)
            if psn % 3 == 2:
                assert parse_datagram(client.recv(1500)).psn == psn
        assert wire.receiver.transactions[wire.peer, 2].group_start == 39
        assert wire.stats['received_bytes'] < len(body)
        client.sendto(group_packet(40), listener.getsockname())
        wire.collect()  # Leave PSN 40 pending, outside the receiver reassembly buffers.
        checkpoint = tmp_path / 'receiver.json'
        campaign.write_json(checkpoint, wire.snapshot())

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        wire = bind(listener, client, tmp_path / 'second')
        wire.restore(campaign.read_json(checkpoint))
        wire.pump(41)
        transmit(wire, client, group_packet(38), 42)
        retry_ack = parse_datagram(client.recv(1500))
        assert (retry_ack.kind, retry_ack.psn, bool(retry_ack.flags & RID)) == (ACK, 38, True)
        for psn in range(41, len(chunks)):
            transmit(wire, client, group_packet(psn), psn + 2)
            if psn == len(chunks) - 1:
                assert parse_datagram(client.recv(1500)).kind == RESULT
            elif psn % 3 == 2:
                assert parse_datagram(client.recv(1500)).psn == psn
        receipt, = (tmp_path / 'second').glob('post-*/receipt.json')
        assert (receipt.parent / 'entity.bin').read_bytes() == body
        assert (receipt.parent / 'part-001.bin').read_bytes() == part
        assert json.loads(receipt.read_text())['entity_sha256'] == campaign.digest(receipt.parent / 'entity.bin')
        assert wire.stats['received_bytes'] == len(body)
        assert wire.stats['groups_acknowledged'] == (len(chunks) - 1) // 3 + 1
        assert wire.stats['retransmissions'] == 1


def test_smoke_pipeline_pauses_and_restores_handoff_without_emulator(tmp_path, monkeypatch):
    monkeypatch.setattr(campaign, 'GATEWAY', ('127.0.0.1', 0))
    (tmp_path / 'checkpoints').mkdir()
    (tmp_path / 'segments').mkdir()
    seed = tmp_path / 'loaded.ppst'
    seed.write_text('428671')
    plan = campaign.DEFAULTS | dict(case='U2', checkpoint=str(seed), firmware='fixture', profile='fixture',
                                    commit='fixture', keep_awake=False)

    def fake_driver(argv, managed):
        checkpoint = Path(argv[argv.index('--checkpoint') + 1])
        paired = '--resume-after-handoff' in argv
        machine = SimpleNamespace(quanta=int(checkpoint.read_text()), read=lambda *_: b'\x02')
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.connect(managed.wire.listener.getsockname())
            adapter = SimpleNamespace(socket=client, counts={'sent': 0, 'received': 0},
                                      route=None, receive_poll_until=0, ingress=[], callback=None, advance=lambda: None)
            session = SimpleNamespace(browser_schedule=lambda: {'request_count': 0})
            managed.bind(machine, adapter, session)
            try:
                if paired:
                    assert managed.wire.receiver.sessions[client.getsockname()].session_id == 1
                    assert machine.quanta == 428672
                else:
                    assert '--warm-post-session' in argv
                    client.send(invoke(1, bytes((CONNECT, 0x10, 0, 0))))
                    managed.check('warm GET', machine)
                    machine.quanta += 1
                managed.begin_observation()
            finally:
                managed.capture_end(managed.stop_reason or 'fixture completed')
            campaign.write_json(managed.directory / 'receipt.json', dict(stop='fixture completed'))

    def fake_save(machine, destination):
        destination.write_text(str(machine.quanta))

    monkeypatch.setitem(sys.modules, 'check_ot756_wap_udp', SimpleNamespace(main=fake_driver, save_state=fake_save))
    paused = campaign.run_segment(tmp_path, plan, smoke_stop=True)
    assert paused['stop'] == 'smoke pause'
    assert campaign.newest_pair(tmp_path / 'checkpoints') is not None
    resumed = campaign.run_segment(tmp_path, plan)
    assert resumed['stop'] == 'fixture completed'
    assert resumed['datagrams_out'] == paused['datagrams_out'] == 1
    assert resumed['datagrams_in'] == paused['datagrams_in'] == 1
    assert resumed['start_epoch'] == paused['epoch']
    assert 'resume --directory' in (tmp_path / 'RESUME.txt').read_text()
