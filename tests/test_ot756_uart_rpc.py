"""Wire RPC contracts plus optional controlled original command-helper evidence."""
import importlib.util
from pathlib import Path
from struct import pack, unpack_from

import pytest


SPEC = importlib.util.spec_from_file_location('ot756_uart_rpc',
    Path(__file__).resolve().parents[1] / 'scripts' / 'ot756_uart_rpc.py')
rpc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rpc)


def copy_reply(data, padding=1, status=0):
    return b'\xc0\x03' + b'\x0a' * padding + b'\x03' + pack('<H', len(data)) + data + b'\x08' + pack('<I', status)


def test_copy_request_native_source_destination_order_and_no_scratch_ram_assumption():
    assert rpc.copy_request(0x03801234, 0x80) == bytes.fromhex(
        'c003023412800305800001800008')
    assert rpc.checksum_request(0x03801234, 0x80) == bytes.fromhex(
        'c029023412800302b412800307')


@pytest.mark.parametrize('address,count', [(-1, 1), (True, 1), (0, True), (0, 0),
    (0, 1001), (0x100000000, 1), (0xffffffff, 1), (0xffffff80, 128)])
def test_invalid_ranges_reject_without_wire_access(address, count):
    with pytest.raises(ValueError):
        rpc.copy_request(address, count)
    with pytest.raises(ValueError):
        rpc.checksum_request(address, count)


@pytest.mark.parametrize('padding', range(4))
def test_binary_data_is_never_interpreted_as_tags_or_text(padding):
    data = (bytes(range(256)) * 4)[:1000]
    assert rpc.parse_copy_reply(copy_reply(data, padding), 1000) == data


def test_maximum_copy_request_uses_exact_1000_byte_typed_lengths():
    request = rpc.copy_request(0x02800000, 1000)
    assert request == bytes.fromhex('c003020000800205e80301e80308')
    assert rpc.checksum_request(0x02800000, 1000) == bytes.fromhex(
        'c029020000800202e803800207')


def test_maximum_binary_reply_survives_framing_and_independent_checksum():
    from importlib import util
    protocol_spec = util.spec_from_file_location('uart_protocol_maximum_test',
        Path(__file__).resolve().parents[1] / 'scripts' / 'ot756_uart_protocol.py')
    protocol = util.module_from_spec(protocol_spec)
    # Dataclasses resolve their module through sys.modules.
    import sys
    sys.modules[protocol_spec.name] = protocol
    protocol_spec.loader.exec_module(protocol)
    data = (bytes(range(256)) * 4)[:1000]
    framed = protocol.encode_frame(copy_reply(data))
    decoder = protocol.FrameDecoder()
    events = []
    for offset in range(0, len(framed), 7):
        events.extend(decoder.feed(framed[offset:offset + 7]))
    assert len(events) == 1 and isinstance(events[0], protocol.Frame)
    replies = iter((events[0].payload,
                    b'\xc0\x29\x07' + pack('<H', rpc.checksum16(data))))
    class Link:
        def exchange(self, request):
            return next(replies)
    assert rpc.DiagnosticReader(Link()).read_block(0x02800000, 1000) == data


@pytest.mark.parametrize('reply', [b'', b'\xc0\x29\x03\x01\x00x\x08\0\0\0\0',
    copy_reply(b'x')[:-1], copy_reply(b'x') + b'\0', copy_reply(b'x', 4),
    copy_reply(b'xy'), copy_reply(b'x', status=1),
    b'\xc0\x03\x03\x01\x00x\x07\0\0\0\0'])
def test_copy_reply_rejects_wrong_command_truncation_trailing_bytes_size_and_status(reply):
    with pytest.raises(rpc.RPCError):
        rpc.parse_copy_reply(reply, 1)


@pytest.mark.parametrize('reply', [b'', b'\xc0\x03\x07\0\0', b'\xc0\x29\x08\0\0',
    b'\xc0\x29\x07\0', b'\xc0\x29\x07\0\0\0'])
def test_checksum_reply_requires_exact_command_and_width(reply):
    with pytest.raises(rpc.RPCError):
        rpc.parse_checksum_reply(reply)


def test_reader_uses_separate_native_checksum_and_detects_checksum_preserving_wire_damage():
    data = bytes(range(256))
    requests = []
    responses = iter((copy_reply(data), b'\xc0\x29\x07' + pack('<H', rpc.checksum16(data))))
    class Link:
        def exchange(self, payload):
            requests.append(payload)
            return next(responses)
    assert rpc.DiagnosticReader(Link()).read_block(0x02800000, 256) == data
    assert requests == [rpc.copy_request(0x02800000, 256), rpc.checksum_request(0x02800000, 256)]
    # Equal XOR changes can escape the transport XOR; the independent sum differs.
    damaged = bytes((1, 0))
    responses = iter((copy_reply(damaged), b'\xc0\x29\x07' + pack('<H', rpc.checksum16(b'\x03\x02'))))
    with pytest.raises(rpc.RPCError, match='checksum mismatch'):
        rpc.DiagnosticReader(Link()).read_block(0x03800000, 2)


def test_bad_copy_reply_does_not_issue_checksum_or_accept_data():
    class Link:
        calls = 0
        def exchange(self, payload):
            self.calls += 1
            assert self.calls == 1
            return copy_reply(b'broken', status=5)
    with pytest.raises(rpc.RPCError, match='status'):
        rpc.DiagnosticReader(Link()).read_block(0x03800000, 6)


def test_explicit_repeat_mode_sends_only_copy_and_retains_reply_validation():
    requests = []
    class Link:
        def exchange(self, payload):
            requests.append(payload)
            return copy_reply(b'repeated')
    assert rpc.DiagnosticReader(Link(), verify_checksum=False).read_block(0x03800000, 8) == b'repeated'
    assert requests == [rpc.copy_request(0x03800000, 8)]
    with pytest.raises(rpc.RPCError, match='length'):
        rpc.DiagnosticReader(Link(), verify_checksum=False).read_block(0x03800000, 7)


@pytest.mark.parametrize('value', [0, 1, None, 'false'])
def test_checksum_selection_requires_an_explicit_boolean(value):
    with pytest.raises(ValueError, match='explicit boolean'):
        rpc.DiagnosticReader(object(), verify_checksum=value)


# These fixtures install original copied code explicitly. They do not establish
# a boot/menu-to-UART route, a complete dispatcher transaction, or physical timing.
from test_ot756_machine import firmware  # noqa:E402,F401
from test_ot756_rom_library import controlled_library  # noqa:E402,F401


def _run_original_helper(machine, entry, arguments):
    from unicorn import UC_HOOK_CODE
    stop = 0x03b47c26
    token = object()
    def boundary(uc, address, width, unused):
        machine.pending = ('stop', token)
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, boundary, begin=stop, end=stop)
    try:
        for index, value in enumerate(arguments):
            machine.cpu.set_reg(index, value)
        machine.cpu.set_reg(13, 0x50000)
        machine.cpu.set_reg(14, stop | 1)
        machine.cpu.branch(entry | 1)
        assert machine.run(10, quantum=1000) is token
        return machine.cpu.reg(0)
    finally:
        machine.uc.hook_del(hook)


def test_original_command_table_copy_wrapper_and_checksum_helpers(controlled_library):
    """Execute original helpers with decoded request args; replies are unit-tested above."""
    machine = controlled_library
    raw = machine.firmware.data
    assert unpack_from('<I', raw, 0xb8a37c + 3 * 4)[0] == 0x03b5d1a9
    assert unpack_from('<I', raw, 0xb8a37c + 0x29 * 4)[0] == 0x03b47c07
    address, count, destination = 0x03800000, 128, 0x50100
    request = rpc.copy_request(address, count)
    source = unpack_from('<I', request, 3)[0]
    size = unpack_from('<H', request, 8)[0]
    assert size == unpack_from('<H', request, 11)[0]
    before = machine.read(source, size)
    assert _run_original_helper(machine, 0x03b5d1a8, (source, destination, size)) == 0
    assert machine.read(destination, size) == before
    assert machine.rom_library.history[-1]['source'] == source
    assert machine.rom_library.history[-1]['destination'] == destination
    checksum = rpc.checksum_request(address, count)
    start, end = unpack_from('<I', checksum, 3)[0], unpack_from('<I', checksum, 8)[0]
    assert _run_original_helper(machine, 0x03b47c06, (start, end)) == rpc.checksum16(before)


def test_wire_requests_execute_original_dispatch_parse_copy_checksum_and_reply_format(controlled_library):
    """Allocator/enqueue are declared fixture services; RPC bytes remain native."""
    from unicorn import UC_HOOK_CODE
    machine = controlled_library
    request_address, allocation = 0x50200, 0x51000
    sent = []
    allocations = []
    def fixture_service(uc, address, width, unused):
        if address == 0x03b6b02c:
            # The real RTOS allocator writes a result through r3. This fixture
            # declares that one allocation without booting tasks or pools.
            assert machine.cpu.reg(0) == 0
            count = machine.cpu.reg(1)
            assert 1 <= count <= 0x405
            allocations.append(count)
            machine.write(allocation, bytes(count))
            machine.write(machine.cpu.reg(3), pack('<I', allocation))
            machine.cpu.set_reg(0, 0)
        else:
            # Capture the original dispatcher's completed RTOS message before
            # queueing. No response bytes or command result are synthesized.
            assert address == 0x03b6b04c
            pointer = machine.cpu.reg(0)
            assert pointer == allocation
            size = int.from_bytes(machine.read(pointer + 6, 2), 'little')
            assert 16 <= size <= allocations[-1]
            sent.append(machine.read(pointer + 16, size - 16))
        machine.cpu.branch(machine.cpu.reg(14))
    hooks = [machine.uc.hook_add(UC_HOOK_CODE, fixture_service, begin=address, end=address)
             for address in (0x03b6b02c, 0x03b6b04c)]
    class OriginalDispatcherLink:
        def exchange(self, payload):
            machine.write(request_address, payload)
            machine.write(0x03167fc0, pack('<I', request_address))
            machine.write(0x03167f08, pack('<I', request_address + 1))
            before = len(sent)
            assert _run_original_helper(machine, 0x03b46d18, (len(payload) - 1,)) == 0
            assert len(sent) == before + 1
            return sent[-1]
    try:
        reader = rpc.DiagnosticReader(OriginalDispatcherLink())
        for address, size in ((0x03800000, 128), (0x03b8a37c, 256),
                              (0x02800000, 128), (0x02ffc000, 128)):
            expected = (machine.flash.read_array_bytes(address, size)
                        if address < 0x03000000 else machine.read(address, size))
            assert reader.read_block(address, size) == expected
        assert len(sent) == 8 and len(allocations) == 8
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
