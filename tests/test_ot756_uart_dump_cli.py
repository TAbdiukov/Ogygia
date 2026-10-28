"""CLI/range integration with synthetic UART peers, not physical OT756 evidence."""
import importlib
import json
from pathlib import Path
import socket
from struct import pack, unpack_from
import threading

import pytest


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    return importlib.import_module('dump_ot756_uart')


class Source:
    def __init__(self):
        self.calls = []

    def read_block(self, address, count):
        self.calls.append((address, count))
        data = {0x02800000: b'lower', 0x03800000: b'UPPER!'}
        for base, raw in data.items():
            if base <= address < base+len(raw) and address+count <= base+len(raw):
                return raw[address-base:address-base+count]
        raise ValueError('Synthetic unmapped address')


def test_region_reader_concatenates_noncontiguous_ranges_and_crossing_block(cli):
    source = Source()
    reader = cli.RegionReader(source, [(0x02800000, 5), (0x03800000, 6)])
    assert reader.read_block(3, 6) == b'erUPPE'
    assert source.calls == [(0x02800003, 2), (0x03800000, 4)]
    source.calls.clear()
    assert reader.read_block(5, 6) == b'UPPER!'
    assert source.calls == [(0x03800000, 6)]


@pytest.mark.parametrize('offset,count', [(-1, 1), (0, 0), (0, -1), (10, 2), (11, 1)])
def test_region_reader_refuses_outside_output_before_target_access(cli, offset, count):
    source = Source()
    reader = cli.RegionReader(source, [(0x02800000, 5), (0x03800000, 6)])
    with pytest.raises(ValueError, match='outside'):
        reader.read_block(offset, count)
    assert source.calls == []


@pytest.mark.parametrize('text,expected', [
    ('0x02800000:0x800000', (0x02800000, 0x800000)), ('123:7', (123, 7)),
    ('0:1', (0, 1)),
])
def test_region_argument_explicit_map(cli, text, expected):
    assert cli.region(text) == expected


@pytest.mark.parametrize('text', ['1', '1:2:3', 'no:2', '-1:2', '1:0',
                                '0x100000000:1', '0xffffffff:1'])
def test_region_argument_rejects_malformed_or_empty_ranges(cli, text):
    with pytest.raises(cli.argparse.ArgumentTypeError):
        cli.region(text)


@pytest.mark.parametrize('extra', [
    ['--timeout', 'nan'], ['--timeout', 'inf'], ['--timeout', '0'],
    ['--baud', '0'], ['--block-size', '0'], ['--block-size', '1001'],
    ['--reads', '1'], ['--reads', '6'], ['--port', 'COM3'],
    ['--integrity', 'repeat', '--reads', '1'],
    ['--handshake-settle', '-1'], ['--handshake-settle', '3601'],
    ['--handshake-settle', 'nan'], ['--handshake-settle', 'inf'],
])
def test_invalid_cli_options_reject_before_transport(cli, tmp_path, monkeypatch, extra):
    monkeypatch.setattr(cli, 'TCPTransport', lambda *_: pytest.fail('Invalid args opened a connection'))
    with pytest.raises(SystemExit) as raised:
        cli.main(['--tcp', '127.0.0.1:9000', '--region', '0:4',
                  '--output', str(tmp_path / 'dump'), *extra])
    assert raised.value.code == 2
    assert not (tmp_path / 'dump').exists()


def test_help_describes_explicit_regions_and_new_directory(cli, capsys):
    with pytest.raises(SystemExit) as raised:
        cli.main(['--help'])
    assert raised.value.code == 0
    text = capsys.readouterr().out
    assert '--region' in text and '--tcp' in text and '--port' in text
    assert 'NEW acquisition directory' in text


def test_existing_output_rejects_before_transport(cli, tmp_path, monkeypatch):
    output = tmp_path / 'dump'
    output.mkdir()
    original = output / 'notes.txt'
    original.write_text('Existing user data', encoding='utf-8')
    monkeypatch.setattr(cli, 'TCPTransport', lambda *_: pytest.fail('Existing output opened connection'))
    with pytest.raises(SystemExit) as raised:
        cli.main(['--tcp', '127.0.0.1:9000', '--region', '0:4', '--output', str(output)])
    assert raised.value.code == 2
    assert original.read_text(encoding='utf-8') == 'Existing user data'


def test_combined_regions_too_large_reject_before_transport(cli, tmp_path, monkeypatch):
    monkeypatch.setattr(cli, 'TCPTransport', lambda *_: pytest.fail('Invalid total opened connection'))
    with pytest.raises(SystemExit) as raised:
        cli.main(['--tcp', '127.0.0.1:9000', '--region', '1:0xfffffffe',
                  '--region', '1:0xfffffffe', '--output', str(tmp_path / 'dump')])
    assert raised.value.code == 2


def test_protocol_handshake_failure_closes_transport_and_reports_failure(cli, tmp_path, monkeypatch, capsys):
    protocol = importlib.import_module('ot756_uart_protocol')
    closed = []
    class Transport:
        def close(self):
            closed.append(True)
    class Link:
        def __init__(self, *args, **kwargs):
            pass
        def handshake(self, **kwargs):
            raise protocol.ProtocolError('Synthetic diagnostic handshake timeout')
    monkeypatch.setattr(cli, 'TCPTransport', lambda *_: Transport())
    monkeypatch.setattr(cli, 'DiagnosticLink', Link)
    output = tmp_path / 'dump'
    assert cli.main(['--tcp', '127.0.0.1:9000', '--region', '0:4',
                     '--output', str(output)]) == 1
    assert closed == [True] and not output.exists()
    captured = capsys.readouterr()
    assert 'Acquisition failed: Synthetic diagnostic handshake timeout' in captured.err
    assert 'Complete:' not in captured.out


def test_failed_acquisition_cli_never_reports_completion(cli, tmp_path, monkeypatch, capsys):
    closed = []
    class Transport:
        def close(self):
            closed.append(True)
    class Link:
        def __init__(self, *args, **kwargs):
            pass
        def handshake(self, **kwargs):
            pass
    class Reader:
        def __init__(self, *_, **kwargs):
            pass
        def read_block(self, address, count):
            raise ValueError('Synthetic target checksum mismatch')
    monkeypatch.setattr(cli, 'TCPTransport', lambda *_: Transport())
    monkeypatch.setattr(cli, 'DiagnosticLink', Link)
    monkeypatch.setattr(cli, 'DiagnosticReader', Reader)
    output = tmp_path / 'dump'
    assert cli.main(['--tcp', '127.0.0.1:9000', '--region', '0:4',
                     '--reads', '2', '--max-attempts', '2', '--output', str(output)]) == 1
    assert closed == [True]
    assert not (output / 'firmware.bin').exists()
    manifest = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['complete'] is False and manifest['total_attempts'] == 2
    captured = capsys.readouterr()
    assert 'Acquisition failed:' in captured.err and 'Complete:' not in captured.out


def test_explicit_repeat_mode_repeats_each_block_without_native_checksum_rpc(cli, tmp_path, monkeypatch):
    source = bytes(range(8))
    requests = []
    handshakes = []
    class Transport:
        def close(self):
            pass
    class Link:
        def __init__(self, *args, **kwargs):
            pass
        def handshake(self, **kwargs):
            handshakes.append(kwargs)
        def exchange(self, payload):
            assert payload[:2] == b'\xc0\x03', 'Repeat mode must not issue checksum or other commands'
            address, count = unpack_from('<I', payload, 3)[0], unpack_from('<H', payload, 8)[0]
            requests.append((address, count))
            data = source[address-0x03800000:address-0x03800000+count]
            return b'\xc0\x03\x0a\x03' + pack('<H', count) + data + b'\x08\0\0\0\0'
    monkeypatch.setattr(cli, 'TCPTransport', lambda *_: Transport())
    monkeypatch.setattr(cli, 'DiagnosticLink', Link)
    output = tmp_path / 'dump'
    assert cli.main(['--tcp', '127.0.0.1:9000', '--region', '0x03800000:8',
                     '--block-size', '4', '--reads', '2', '--integrity', 'repeat',
                     '--handshake-settle', '60',
                     '--output', str(output)]) == 0
    assert requests == [(0x03800000, 4)]*2 + [(0x03800004, 4)]*2
    assert handshakes == [dict(selector=0x0E, settle=60.0)]
    assert (output / 'firmware.bin').read_bytes() == source
    manifest = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['required_reads'] == 2 and manifest['total_attempts'] == 4
    assert manifest['metadata']['integrity'] == 'repeat'
    assert manifest['metadata']['independent_native_checksum'] is False
    assert manifest['metadata']['protocol'] == 'ot756-native-diagnostic-copy3-repeat'
    assert manifest['metadata']['handshake_settle'] == 60.0


def test_tcp_transport_timeout_returns_empty_and_eof_raises(cli):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    transport = cli.TCPTransport(f'127.0.0.1:{listener.getsockname()[1]}', 1)
    connection, _ = listener.accept()
    try:
        assert transport.read(1, 0.01) == b''
        connection.sendall(b'\x00\x10\xff')
        assert transport.read(3, 1) == b'\x00\x10\xff'
        transport.write(b'\xff\0')
        assert connection.recv(2) == b'\xff\0'
        connection.close()
        with pytest.raises(ConnectionError, match='closed'):
            transport.read(1, 1)
    finally:
        connection.close()
        transport.close()
        listener.close()


@pytest.mark.parametrize('endpoint', ['host', ':9000', 'host:0', 'host:65536', 'host:bad'])
def test_bad_tcp_endpoint_rejects_without_dns(cli, endpoint, monkeypatch):
    monkeypatch.setattr(cli.socket, 'create_connection', lambda *_: pytest.fail('Bad endpoint attempted connection'))
    with pytest.raises(ValueError, match='HOST:PORT'):
        cli.TCPTransport(endpoint, 1)


@pytest.mark.parametrize('block_size,total_attempts', [(4, 10), (1000, 4)])
def test_full_cli_tcp_synthetic_native_peer_checksums_retries_and_manifest(
        cli, tmp_path, capsys, block_size, total_attempts):
    protocol = importlib.import_module('ot756_uart_protocol')
    rpc = importlib.import_module('ot756_uart_rpc')
    source = Source()
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    listener.settimeout(5)
    endpoint = f'127.0.0.1:{listener.getsockname()[1]}'
    errors = []
    commands = []

    def exact(connection, size):
        result = bytearray()
        while len(result) < size:
            data = connection.recv(size-len(result))
            if not data:
                raise ConnectionError('Synthetic client closed early')
            result.extend(data)
        return bytes(result)

    def peer():
        try:
            with listener.accept()[0] as connection:
                connection.settimeout(5)
                connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                assert exact(connection, 4) == b'\x10\x0a\x10\x0e'
                connection.sendall(b'\x10\x0e')
                assert exact(connection, 2) == b'\x10\x06'
                decoder = protocol.FrameDecoder()
                sequence = 0x02
                expected_request_sequence = 0x02
                damage_once = True
                while True:
                    data = connection.recv(4096)
                    if not data:
                        return
                    for event in decoder.feed(data):
                        if isinstance(event, protocol.Control):
                            assert event.value == protocol.ACK
                            continue
                        assert isinstance(event, protocol.Frame)
                        assert event.sequence == expected_request_sequence
                        expected_request_sequence ^= 0x80
                        command = event.payload
                        commands.append(command)
                        address = unpack_from('<I', command, 3)[0]
                        if command[:2] == b'\xc0\x03':
                            count = unpack_from('<H', command, 8)[0]
                            payload = source.read_block(address, count)
                            if damage_once:
                                # Valid transport XOR but wrong copied data. The
                                # separate target checksum must reject this read.
                                payload = bytes((payload[0] ^ 1,)) + payload[1:]
                                damage_once = False
                            reply = b'\xc0\x03\x0a\x03' + pack('<H', count) + payload + b'\x08\0\0\0\0'
                        else:
                            assert command[:2] == b'\xc0\x29'
                            end = unpack_from('<I', command, 8)[0]
                            payload = source.read_block(address, end-address)
                            reply = b'\xc0\x29\x07' + pack('<H', rpc.checksum16(payload))
                        wire = b'\x10\x06' + protocol.encode_frame(reply, sequence)
                        sequence ^= 0x80
                        # Force fragmentation independently of UART packet layout.
                        connection.sendall(wire[:3])
                        connection.sendall(wire[3:])
        except BaseException as error:
            errors.append(error)

    thread = threading.Thread(target=peer, daemon=True)
    thread.start()
    output = tmp_path / 'dump'
    try:
        result = cli.main(['--tcp', endpoint, '--region', '0x02800000:5',
                           '--region', '0x03800000:6', '--block-size', str(block_size),
                           '--timeout', '3', '--output', str(output)])
    finally:
        thread.join(6)
        listener.close()
    assert not thread.is_alive()
    assert not errors
    assert result == 0
    assert (output / 'firmware.bin').read_bytes() == b'lowerUPPER!'
    manifest = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['complete'] and manifest['length'] == 11
    assert manifest['blocks'][0]['attempts'] == 4
    assert manifest['total_attempts'] == total_attempts
    assert manifest['metadata']['regions'] == [dict(address=0x02800000, size=5),
                                               dict(address=0x03800000, size=6)]
    assert all(command[:2] in (b'\xc0\x03', b'\xc0\x29') for command in commands)
    captured = capsys.readouterr()
    assert 'Complete:' in captured.out and manifest['sha256'] in captured.out
    assert 'Negotiating native diagnostics' in captured.err
