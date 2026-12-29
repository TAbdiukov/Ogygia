"""Exercise acquisition against a loopback peer using the ROM-A1 grammar."""

from contextlib import contextmanager
from functools import reduce
from hashlib import sha256
import json
from operator import xor
from pathlib import Path
import socketserver
from struct import pack, unpack_from
import sys
from threading import Thread
from types import SimpleNamespace

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ot756_rom_acquire as acquire
import run_ot756_rom_acquisition as launcher


def frame(sequence, payload):
    return (bytes((0x10, sequence)) + payload.replace(b'\x10', b'\x10\x10') +
            b'\x10\x03' + bytes((reduce(xor, payload, 0),)))


class Peer(socketserver.StreamRequestHandler):
    def handle(self):
        server = self.server
        try:
            self.exchange_requests()
        except BaseException as error:
            server.errors.append(error)

    def exchange_requests(self):
        server = self.server
        server.connections += 1
        assert self.rfile.read(4) == b'\x10\x0a\x10\x1e'
        self.request.sendall(b'\x10\x1e')
        assert self.rfile.read(2) == b'\x10\x06'
        sequence = 2
        while start := self.rfile.read(2):
            assert start == bytes((0x10, sequence))
            payload = self.message()
            assert payload.startswith(b'\xc0')
            opcode = payload[1]
            assert payload[2] == 2
            address, = unpack_from('<I', payload, 3)
            if opcode == 0x03:
                assert len(payload) == 14 and (payload[7], payload[10], payload[13]) == (5, 1, 8)
                count, = unpack_from('<H', payload, 8)
                assert count == unpack_from('<H', payload, 11)[0]
                data = server.read(address, count)
                reply = b'\xc0\x03\x0a\x0a\x0a\x03' + pack('<H', count) + data + b'\x08\0\0\0\0'
            else:
                assert opcode == 0x29 and len(payload) == 13 and (payload[7], payload[12]) == (2, 7)
                end, = unpack_from('<I', payload, 8)
                count = end - address
                data = server.read(address, count)
                reply = b'\xc0\x29\x07' + pack('<H', (0xFFFF - sum(data) + server.checksum_delta) & 0xFFFF)
            server.requests.append((opcode, address, count, server.connections))
            if server.drop == (opcode, address):
                server.drop = None
                self.request.sendall(b'\x10\x06')
                assert self.rfile.read(1) == b'', 'A new request used a session with an outstanding reply'
                return
            if server.unexpected == (opcode, address):
                server.unexpected = None
                reply = b'\xc0\x29\x07\0\0'
            self.request.sendall(b'\x10\x06' + frame(sequence, reply))
            assert self.rfile.read(2) == b'\x10\x06'
            sequence ^= 0x80

    def message(self):
        payload = bytearray()
        while byte := self.rfile.read(1):
            if byte == b'\x10':
                escaped = self.rfile.read(1)
                if escaped == b'\x03':
                    assert self.rfile.read(1) == bytes((reduce(xor, payload, 0),))
                    return bytes(payload)
                assert escaped == b'\x10'
            payload.extend(byte)
        raise AssertionError('Truncated request')


class MockDevice(socketserver.TCPServer):
    def __init__(self, profile, data):
        super().__init__(('127.0.0.1', 0), Peer)
        self.profile = profile
        self.data = data
        self.requests = []
        self.connections = 0
        self.errors = []
        self.drop = self.unexpected = None
        self.checksum_delta = 0

    def read(self, address, count):
        assert 1 <= count <= self.profile.chunk_size
        offset = 0
        for base, size in self.profile.banks:
            if base <= address < base + size:
                assert address + count <= base + size
                start = offset + address - base
                return self.data[start:start + count]
            offset += size
        raise AssertionError(f'Read outside the profile at {address:#x}')


@contextmanager
def mock_device(profile, data):
    with MockDevice(profile, data) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=2)
            assert not thread.is_alive()
            assert not server.errors, server.errors


@pytest.fixture
def small_image(monkeypatch, tmp_path):
    profile = acquire.Profile(((0x1000, 11), (0x2340, 13)), 8, 0x1E)
    monkeypatch.setitem(acquire.PROFILES, 'test', profile)
    data = bytes(range(profile.image_size))
    reference = tmp_path / 'original.bin'
    reference.write_bytes(data)
    return profile, data, reference


def invoke(server, reference, output, *options):
    return acquire.main(['--profile', 'test', '--tcp', f'127.0.0.1:{server.server_address[1]}',
                         '--reference', str(reference), '--output', str(output), '--timeout', '0.18',
                         '--wall-seconds', '5', '--handshake-settle', '0', *options])


def sidecar(output):
    return json.loads((output / 'firmware.bin.json').read_text())


def test_full_chunked_image_and_stdout(monkeypatch, tmp_path, capsys):
    profile = acquire.Profile(((0x100000, 33333), (0x200000, 32203)), acquire.MAX_BLOCK, 0x1E)
    monkeypatch.setitem(acquire.PROFILES, 'test', profile)
    data = bytes(range(256)) * 256
    reference, output = tmp_path / 'original.bin', tmp_path / 'acquisition'
    reference.write_bytes(data)
    with mock_device(profile, data) as peer:
        assert invoke(peer, reference, output) == 0
        copies = [(addr, size) for command, addr, size, _ in peer.requests if command == 0x03]
        checksums = [(addr, size) for command, addr, size, _ in peer.requests if command == 0x29]
        assert copies == checksums and len(copies) == 67
        assert copies[33:35] == [(0x100000 + 33000, 333), (0x200000, 1000)]
        assert copies[-1] == (0x200000 + 32000, 203)
    assert (output / 'firmware.bin').read_bytes() == data
    receipt = sidecar(output)
    assert receipt['sha256'] == receipt['comparison']['reference_range_sha256'] == sha256(data).hexdigest()
    assert receipt['comparison']['status'] == 'MATCH'
    assert receipt['timing_sample']['bytes'] == 3000 and receipt['timing_sample']['seconds'] > 0
    with (output / 'uart-transcript.log').open() as transcript:
        assert 'TX 10 0a 10 1e' in transcript.readline()
    terminal = capsys.readouterr()
    assert 'MATCH | 65536 bytes' in terminal.out and 'ETA' in terminal.err


def test_dropped_reply_retries_after_new_handshake(small_image, tmp_path, capsys):
    profile, data, reference = small_image
    output = tmp_path / 'retry'
    with mock_device(profile, data) as peer:
        peer.drop = (0x29, 0x1000)
        assert invoke(peer, reference, output, '--attempts', '2') == 0
        assert peer.requests[:4] == [(3, 0x1000, 8, 1), (0x29, 0x1000, 8, 1),
                                     (3, 0x1000, 8, 2), (0x29, 0x1000, 8, 2)]
    assert (output / 'firmware.bin').read_bytes() == data
    assert 'Retry 1' in capsys.readouterr().err


def test_unexpected_payload_retries_in_the_same_healthy_session(small_image, tmp_path):
    profile, data, reference = small_image
    with mock_device(profile, data) as peer:
        peer.unexpected = (0x03, 0x1000)
        assert invoke(peer, reference, tmp_path / 'unexpected') == 0
        assert peer.requests[:3] == [(3, 0x1000, 8, 1), (3, 0x1000, 8, 1), (0x29, 0x1000, 8, 1)]


def test_resume_mid_range_discards_uncommitted_tail(small_image, tmp_path):
    profile, data, reference = small_image
    output = tmp_path / 'resumed'
    with mock_device(profile, data) as peer:
        peer.drop = (0x03, 0x1008)
        assert invoke(peer, reference, output, '--attempts', '1') == 1
        state = json.loads((output / 'resume.json').read_text())
        assert state['offset'] == 8 and state['sha256'] == sha256(data[:8]).hexdigest()
        part = output / 'firmware.bin.part'
        assert part.read_bytes() == data[:8]
        with part.open('ab') as stream:
            stream.write(b'bad')
        assert invoke(peer, reference, output, '--resume') == 0
        assert peer.requests[3] == (0x03, 0x1008, 3, 2)
    assert (output / 'firmware.bin').read_bytes() == data
    assert sidecar(output)['comparison']['status'] == 'MATCH'


def test_bad_resume_prefix_never_reopens_uart(small_image, tmp_path):
    profile, data, reference = small_image
    output = tmp_path / 'damaged'
    with mock_device(profile, data) as peer:
        peer.drop = (0x03, 0x1008)
        assert invoke(peer, reference, output, '--attempts', '1') == 1
        (output / 'firmware.bin.part').write_bytes(b'invalid!')
        assert invoke(peer, reference, output, '--resume') == 1
        assert peer.connections == 1


def test_resume_can_publish_a_verified_image_after_sidecar_failure(small_image, tmp_path, monkeypatch):
    profile, data, reference = small_image
    output = tmp_path / 'finalizing'
    original_save = acquire.save_json

    def fail_once(path, document):
        if path.name == 'firmware.bin.json':
            monkeypatch.setattr(acquire, 'save_json', original_save)
            raise OSError('Simulated sidecar write failure')
        return original_save(path, document)

    monkeypatch.setattr(acquire, 'save_json', fail_once)
    with mock_device(profile, data) as peer:
        assert invoke(peer, reference, output) == 1
        assert (output / 'firmware.bin').read_bytes() == data
        assert invoke(peer, reference, output, '--resume') == 0
        assert peer.connections == 1
    assert sidecar(output)['comparison']['status'] == 'MATCH'


def test_checksum_mismatch_never_commits_unverified_data(small_image, tmp_path, capsys):
    profile, data, reference = small_image
    output = tmp_path / 'bad-checksum'
    with mock_device(profile, data) as peer:
        peer.checksum_delta = 1
        assert invoke(peer, reference, output, '--attempts', '2') == 1
        assert [request[0] for request in peer.requests] == [3, 0x29, 3, 0x29]
    assert not (output / 'firmware.bin').exists()
    assert (output / 'firmware.bin.part').read_bytes() == b''
    assert 'checksum mismatch' in capsys.readouterr().err


def test_mismatch_reports_original_rom_coordinate(small_image, tmp_path, capsys):
    profile, data, reference = small_image
    changed = bytearray(data)
    changed[13] ^= 0x80
    reference.write_bytes(changed)
    output = tmp_path / 'mismatch'
    with mock_device(profile, data) as peer:
        assert invoke(peer, reference, output, '--offset', '9', '--length', '10') == 2
        assert [request[1:3] for request in peer.requests[::2]] == [(0x1009, 2), (0x2340, 8)]
    assert (output / 'firmware.bin').read_bytes() == data[9:19]
    assert sidecar(output)['comparison']['first_mismatching_offset'] == 13
    assert 'MISMATCH | first ROM offset 0x0000000d' in capsys.readouterr().out


def test_dry_run_and_probe_send_no_rpc(small_image, tmp_path):
    profile, data, reference = small_image
    with mock_device(profile, data) as peer:
        dry = tmp_path / 'dry'
        assert invoke(peer, reference, dry, '--dry-run') == 0
        assert not dry.exists() and peer.connections == 0
        probe = tmp_path / 'probe'
        assert invoke(peer, reference, probe, '--probe-only') == 0
        assert peer.connections == 1 and not peer.requests
        assert (probe / 'uart-transcript.log').is_file()


def test_non_loopback_endpoint_is_refused(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail('Opened a network connection while rejecting the endpoint')
    monkeypatch.setattr(acquire, 'RecordedTCP', unexpected)
    with pytest.raises(SystemExit) as error:
        acquire.main(['--tcp', '192.0.2.1:9000', '--dry-run'])
    assert error.value.code == 2


@pytest.mark.parametrize('failure', [None, 'write attempt', 'changed image', 'missing checkpoint'])
def test_full_launcher_checks_protected_validation(monkeypatch, tmp_path, failure, capsys):
    validation = tmp_path / 'validation'
    acquisition = validation / 'acquisition'
    acquisition.mkdir(parents=True)
    firmware = tmp_path / 'reference.bin'
    mode = launcher.MODES['validation']
    expected = b'\x5a' * mode['length']
    firmware.write_bytes(b'\xff' * mode['offset'] + expected)
    with firmware.open('rb') as stream:
        firmware_sha = launcher.file_digest(stream, 'sha256').hexdigest()
    monkeypatch.setattr(launcher, 'IMAGE_SIZE', firmware.stat().st_size)
    monkeypatch.setattr(launcher, 'IMAGE_SHA256', firmware_sha)
    ranges = acquire.PROFILES['ot756'].ranges(mode['offset'], mode['length'])
    receipt = dict(format=acquire.FORMAT, profile='ot756', ranges=ranges, length=mode['length'],
                   reference_sha256=firmware_sha, sha256=sha256(expected).hexdigest(), comparison={'status': 'MATCH'})
    (acquisition / 'firmware.bin.json').write_text(json.dumps(receipt))
    (acquisition / 'firmware.bin').write_bytes(expected if failure != 'changed image' else b'\x59' + expected[1:])
    if failure != 'missing checkpoint':
        (validation / 'end.ppst').touch()
    stop = dict(mode='validation', firmware_sha256=firmware_sha, reason='client completed', client_rc=0,
                attempted_nor_writes=[{'kind': 'program'}] if failure == 'write attempt' else [],
                completed_nor_operations=0, cleanup_errors=[], checkpoint_error=None)
    (validation / 'stop.json').write_text(json.dumps(stop))
    output = tmp_path / 'full'
    calls = []

    def record_launch(args, limits, evidence):
        calls.append((args.mode, evidence))
        return 0

    monkeypatch.setattr(launcher, 'run_guest', record_launch)
    status = launcher.main(['full', '--firmware', str(firmware), '--output', str(output),
                            '--validation-directory', str(validation)])
    if failure is None:
        assert status == 0 and calls == [('full', output)]
    else:
        assert status == 1 and not calls and not output.exists()
        assert 'No passing protected validation' in capsys.readouterr().err


@pytest.mark.parametrize('program_attempt', [True, False])
def test_guard_reports_write_attempt_or_cap_without_starting_client(monkeypatch, tmp_path, program_attempt):
    import ot756.machine as ot_machine
    import ot756.state as ot_state
    from phoneemu import at_interfaces, savestates

    flash = SimpleNamespace(read_only=True, sectors={}, pending=None, completed_operations=0,
                            _begin=lambda kind, address, value: None)
    uart = SimpleNamespace(ports=[dict(armed=True, rx_consumed=0, rx=[], wire=[])])
    machine = SimpleNamespace(quanta=0, flash=flash, board=SimpleNamespace(uart=uart),
                              context=lambda: dict(pc=0x1234))

    def construct(firmware, profile, **kwargs):
        assert kwargs['read_only'] and kwargs['fresh']
        assert not profile.virtual_full_battery and not profile.fast_nor
        return machine

    def step(quanta):
        machine.quanta += quanta
        if program_attempt:
            flash._begin('program', 0x02800400, None)
        return 'budget_exhausted'

    def unexpected_client(*args, **kwargs):
        pytest.fail('Started a client during the first quantum')

    machine.run = step
    interfaces = SimpleNamespace(enable_socket=lambda *args: None, close=lambda: None, poll=lambda: None)
    monkeypatch.setattr(ot_machine, 'OT756Machine', construct)
    monkeypatch.setattr(ot_state, 'dispose', lambda instance: None)
    monkeypatch.setattr(at_interfaces, 'ATInterfaceManager', lambda instance: interfaces)
    monkeypatch.setattr(savestates, 'save_state', lambda instance, path, **kwargs: path.touch())
    monkeypatch.setattr(launcher.subprocess, 'Popen', unexpected_client)
    args = SimpleNamespace(mode='validation', output=tmp_path, firmware=tmp_path / 'reference.bin',
                           checkpoint=None, port=19568, resume=False)
    limits = dict(launcher.MODES['validation'], wall_seconds=1, quanta=1)
    assert launcher.run_guest(args, limits, tmp_path) == 1
    evidence = json.loads((tmp_path / 'stop.json').read_text())
    assert evidence['run_quanta'] == 1 and evidence['completed_nor_operations'] == 0
    if program_attempt:
        assert evidence['reason'] == 'native NOR program or erase attempt'
        assert evidence['attempted_nor_writes'] == [dict(kind='program', address=0x02800400, quantum=1, pc=0x1234)]
    else:
        assert evidence['reason'] == 'quantum cap' and not evidence['attempted_nor_writes']
    assert (tmp_path / 'end.ppst').is_file() and (tmp_path / 'paste-back.txt').is_file()
