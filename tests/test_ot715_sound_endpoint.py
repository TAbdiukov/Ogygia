"""Bounded startup endpoint: exact bytes and causal EOF, no guest mutations."""
from dataclasses import replace
import struct

import pytest

from ot715.sound_endpoint import SoundEndpoint
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware  # noqa: F401


def stream_packets(endpoint):
    return tuple((0x093C,) + struct.unpack('<7H', endpoint.expected[index:index + 14])
                 + (0x0400,) for index in range(0, endpoint.TRANSFER_SIZE, 14))


def prepare_eof(machine, endpoint):
    """Observed native EOF state; helper isolation, not a boot simulation."""
    machine.w32(0x0307EBC8, 100)
    machine.w32(0x0307EBCC, 100)
    machine.write(0x0307EBE1, b'\1')
    machine.write(0x0307EBE3, b'\0')
    machine.write(0x0307EBD8, b'\0\xff')
    machine.write(0x0307EBAC, struct.pack('<IHHIHH', endpoint.STAGING, 100, 100,
                                        endpoint.NEXT_STAGING, 0, 0))
    machine.write(endpoint.STAGING, endpoint.data)
    machine.write(0x03098714, b'\1\3')
    machine.write(0x0309872B, b'\0')
    machine.write(0x03098733, b'\0')
    machine.w32(0x03098718, endpoint.CONTROL)
    machine.w32(endpoint.CONTROL + 12, endpoint.RING)
    machine.write(endpoint.RING, struct.pack('<4HI', 504, 0, 112, 112, endpoint.BUFFER))
    machine.write(0x0309871D, bytes(14))
    machine.write(endpoint.BUFFER, endpoint.expected)


def test_source_follows_native_double_buffer_allocation(endpoint):
    machine, model = endpoint
    prepare_eof(machine, model)
    staging, next_staging = model.NEXT_STAGING, model.NEXT_STAGING + 0x41C
    machine.write(0x0307EBAC, struct.pack('<IHHIHH', staging, 100, 100, next_staging, 0, 0))
    machine.write(staging, model.data)
    model.validate_source()
    machine.write(staging + 1, b'\xFF')
    with pytest.raises(Trap, match='original exhausted'):
        model.validate_source()


@pytest.mark.parametrize('staging,next_staging', [(0x03AFB8A0,0x03015204),
    (0x03015204,0x03015208),(0x03015205,0x03015620),(0x031FFFCC,0x03015204)])
def test_source_rejects_bad_staging_links(endpoint, staging, next_staging):
    machine, model = endpoint
    prepare_eof(machine, model)
    machine.write(0x0307EBAC, struct.pack('<IHHIHH', staging, 100, 100, next_staging, 0, 0))
    with pytest.raises(Trap, match='allocations are invalid'):
        model.validate_source()


@pytest.fixture
def endpoint(abi):
    model = SoundEndpoint(abi)
    abi.memory.map(MemoryRegion(0, 0x40000, 'original relocated sound/RX code', 'rwx', 0))
    for start, end, delta in model.RANGES:
        if start < 0x03000000:
            abi.write(start, abi.firmware.data[start + delta:end + delta])
    prepare_eof(abi, model)
    return abi, model


def complete(model):
    model.start(model.BOOT_STREAM_BATCH)
    packets = stream_packets(model)
    for packet in packets[:-1]:
        assert model.receive(packet) is None
    assert model.receive(packets[-1]) == (0x02B7, 0)
    return packets[-1]


def test_exact_ordered_stream_replies_only_after_last_completed_packet_without_guest_changes(endpoint):
    machine, model = endpoint
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x100000)
    terminal = complete(model)
    assert model.packets == 8 and model.completions == 1
    assert model.terminal_packet == terminal and model.reply_pending
    assert model.validate_reply(terminal)
    model.ack(terminal)
    assert model.snapshot()['transport_bytes'] == 112
    assert model.acknowledgements == 1 and not model.reply_pending
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x100000))


def test_reply_authorization_and_id_survive_native_mutable_state_cleanup(endpoint):
    machine, model = endpoint
    terminal = complete(model)
    machine.write(0x03000000, bytes(0x100000))
    assert model.validate_reply(terminal)
    assert model.request_id == 0
    model.ack(terminal)
    assert model.acknowledgements == 1


@pytest.mark.parametrize('mutation', ['not-started', 'wrong-header', 'wrong-trailer', 'length',
                                     'out-of-order', 'payload', 'unsigned', 'boolean'])
def test_unrecognized_data_is_rejected_without_counting_consumption(endpoint, mutation):
    _, model = endpoint
    first = list(stream_packets(model)[0])
    if mutation != 'not-started':
        model.start(model.BOOT_STREAM_BATCH)
    if mutation == 'wrong-header': first[0] = 0x083C
    elif mutation == 'wrong-trailer': first[-1] = 0
    elif mutation == 'length': first.pop()
    elif mutation == 'out-of-order': first = list(stream_packets(model)[1])
    elif mutation == 'payload': first[3] ^= 1
    elif mutation == 'unsigned': first[3] = 0x10000
    elif mutation == 'boolean': first[3] = True
    with pytest.raises(Trap, match='sound endpoint'):
        model.receive(first)
    assert model.payload == b'' and model.packets == model.completions == 0


@pytest.mark.parametrize('mutation', ['total', 'position', 'format', 'repeat', 'stage-index',
                                     'fill-active', 'staging-pointer', 'stage-length', 'stage-consumed',
                                     'next-stage', 'staging-data', 'active', 'state', 'kind', 'id',
                                     'control', 'ring', 'capacity', 'remaining', 'read', 'write',
                                     'buffer-pointer', 'padding', 'buffer-data'])
def test_terminal_packet_requires_original_producer_eof_and_consumed_ring(endpoint, mutation):
    machine, model = endpoint
    model.start(model.BOOT_STREAM_BATCH)
    packets = stream_packets(model)
    for packet in packets[:-1]: model.receive(packet)
    locations = {
        'total': 0x0307EBC8, 'position': 0x0307EBCC, 'format': 0x0307EBE1,
        'repeat': 0x0307EBE3, 'stage-index': 0x0307EBD8, 'fill-active': 0x0307EBD9,
        'staging-pointer': 0x0307EBAC, 'stage-length': 0x0307EBB0,
        'stage-consumed': 0x0307EBB2, 'next-stage': 0x0307EBBC - 4,
        'staging-data': model.STAGING, 'active': 0x03098714, 'state': 0x03098715,
        'kind': 0x0309872B, 'id': 0x03098733, 'control': 0x03098718,
        'ring': model.CONTROL + 12, 'capacity': model.RING, 'remaining': model.RING + 2,
        'read': model.RING + 4, 'write': model.RING + 6, 'buffer-pointer': model.RING + 8,
        'padding': 0x0309871D, 'buffer-data': model.BUFFER,
    }
    address = locations[mutation]
    machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='original'):
        model.receive(packets[-1])
    assert len(model.payload) == 98 and model.packets == 7
    assert model.completions == 0 and not model.reply_pending


@pytest.mark.parametrize('action', ['start-again', 'data-again', 'wrong-ack', 'ack-again', 'early-ack'])
def test_endpoint_lifecycle_is_one_use_and_ack_is_bound_to_terminal_transaction(endpoint, action):
    _, model = endpoint
    terminal = stream_packets(model)[-1]
    if action != 'early-ack': complete(model)
    if action == 'ack-again': model.ack(terminal)
    with pytest.raises(Trap, match='sound endpoint'):
        if action == 'start-again': model.start(model.BOOT_STREAM_BATCH)
        elif action == 'data-again': model.receive(terminal)
        elif action == 'wrong-ack': model.ack(stream_packets(model)[0])
        else: model.ack(terminal)


@pytest.mark.parametrize('address', [0x03AFB898, 0x03AFB902, 0x03C03E60, 0x03CD8F94,
                                   0x03CD8B26, 0xC7AC, 0x31B50, 0x03CD8C3C])
def test_original_parser_producer_and_rx_route_stay_guarded_during_receive_ack(endpoint, address):
    machine, model = endpoint
    terminal = complete(model)
    machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='code/resource changed'):
        model.validate_reply(terminal)
    with pytest.raises(Trap, match='code/resource changed'):
        model.ack(terminal)
    assert model.reply_pending and model.acknowledgements == 0


@pytest.mark.parametrize('mutation', ['missing-fallback', 'inactive-fallback', 'wrong-hash', 'changed-bytes'])
def test_endpoint_requires_supported_image_and_factory_profile(abi, mutation):
    fallback = abi.factory_fallback
    try:
        if mutation == 'missing-fallback': abi.factory_fallback = None
        elif mutation == 'inactive-fallback': fallback.active = False
        elif mutation == 'wrong-hash':
            abi.firmware = replace(abi.firmware, file_data=b'wrong reported image')
        else:
            abi.firmware = replace(abi.firmware, data=b'\0' + abi.firmware.data[1:])
        with pytest.raises(Trap, match='exact-image'):
            SoundEndpoint(abi)
    finally:
        abi.factory_fallback = fallback
        fallback.active = True


def test_endpoint_constructor_defers_copied_code_validation_until_start(abi):
    model = SoundEndpoint(abi)
    abi.memory.map(MemoryRegion(0, 0x40000, 'not yet scatterloaded', 'rwx', 0))
    with pytest.raises(Trap, match='code/resource changed'):
        model.start(model.BOOT_STREAM_BATCH)
    assert not model.started
