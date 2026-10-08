"""Bounded generated tone: native producer bytes and delayed mailbox lifecycle."""
import struct

import pytest

from ot715.key_sound_stream import KeySoundStream
from ot715.key_sound_resources import PACKED_PARAMETERS
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_factory_resources import firmware  # noqa: F401


ALLOCATION = (0x0300A7A0, 0x0300A7B4, 0x03013908)


def action(machine, state, action_id, delay, *, released=False):
    machine.w32(0x0307EB54, machine.factory_fallback.clock_fields[2][0])
    # Native ordinary SEQ/key boundaries have no VOX lease. Initialize the
    # whole observed flag set; isolated RAM otherwise leaves that byte FF.
    machine.write(0x03094FA3, b'\0\0\1' if released else b'\0\1\1')
    machine.write(0x0307EB6C, b'\1' if released else b'\2')
    machine.write(0x03098714, bytes((1, state)))
    machine.write(0x0309872B, b'\0')
    if released:
        machine.write(0x03093DA4, bytes(2))
    machine.write(0x03093DA8, bytes((action_id,)))
    machine.write(0x03093E49, b'\3')
    machine.w32(0x03093E50, 100)
    machine.w32(0x03093DAC, 100 + delay)


def start_request(machine, guard, request_id=1):
    """Isolate observed publication state; this helper does not claim native boot."""
    model = guard.key_sound_stream
    machine.dsp_mailbox.guard = guard
    machine.dsp_mailbox.sound_cleanup_completions = 1
    guard.sound_endpoint.acknowledgements = 1
    machine.factory_fallback.key_sound_resources.packed += 1
    machine.factory_fallback.key_sound_resources.last_selector = 0
    machine.factory_fallback.key_sound_resources.last_source = PACKED_PARAMETERS
    machine.write(model.SOURCE, PACKED_PARAMETERS)
    machine.write(0x0307EBAC, struct.pack('<IHH', model.SOURCE, 8, 0))
    machine.write(0x0307EBE1, b'\3')
    machine.w32(0x0307EBD0, 5000)
    machine.write(0x0309872C, struct.pack('<IHH', 5000, 0xFFFF, request_id << 8))
    action(machine, 2, 6, 3)
    control, ring, buffer = ALLOCATION
    machine.w32(0x03098718, control)
    machine.w32(control + 12, ring)
    machine.write(ring, struct.pack('<4HI', 504, 0, 0, 0, buffer))
    return (0x0437, 1, 0x1CBA, 0, 0x04F5, 5000, request_id << 8, 255)


def source_words(machine, guard, packet, sources):
    for index, (source, word) in enumerate(zip(sources, packet)):
        machine.cpu.set_reg(1, source + 2)
        guard.word_staged(0x06003804 + 4 * index, word)
    machine.cpu.branch(0x6023)


def publish(machine, guard, packet, sources):
    mailbox = machine.dsp_mailbox
    for index, (source, word) in enumerate(zip(sources, packet)):
        machine.cpu.set_reg(1, source + 2)
        machine.cpu.branch(0x03C39137)
        mailbox.write(mailbox.WINDOW + 4 * index, 2, word)
    machine.cpu.branch(0x6023)
    mailbox.write(mailbox.HEADER, 2, len(packet) << 8 | mailbox.sequence)
    machine.cpu.branch(0x63C3)
    two_commands = KeySoundStream.is_start(packet) or packet == KeySoundStream.CLEANUP
    mailbox.write(mailbox.CONTROL, 2, 0x102 if two_commands else 0x101)


def controlled(machine, guard, request_id=1):
    model = guard.key_sound_stream
    packet = start_request(machine, guard, request_id)
    publish(machine, guard, packet, model.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    action(machine, 3, 7, 4)
    machine.write(0x03098738, b'\1')
    publish(machine, guard, model.CONTROL, model.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    return model


def exhausted(machine, model):
    control, ring, buffer = ALLOCATION
    machine.write(ring, struct.pack('<4HI', 504, 0, 14, 14, buffer))
    machine.write(buffer, PACKED_PARAMETERS + bytes(6))
    machine.write(0x0307EBAC, struct.pack('<IHH', model.SOURCE, 8, 8))
    machine.write(0x0309871D, bytes(14))


@pytest.mark.parametrize('request_id', [0, 1, 2, 255])
@pytest.mark.parametrize('release_deadline,release_frame', [(100, 100), (100, 106), (0x296FFF, 1)])
def test_delayed_native_tone_transaction_retains_request_id_through_reply_cleanup_and_repeat(
        guarded, request_id, release_deadline, release_frame):
    machine, guard = guarded
    model = controlled(machine, guard, request_id)
    mailbox = machine.dsp_mailbox
    exhausted(machine, model)
    before = (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    source_words(machine, guard, model.DATA, model.DATA_SOURCES)
    assert guard(model.DATA)
    assert machine.read(0x03000000, 0x200000) == before[1]
    publish(machine, guard, model.DATA, model.DATA_SOURCES)
    mailbox.advance(1)
    assert mailbox.reply is None and model.data_frames == 0
    mailbox.advance(1)
    assert mailbox.reply == (0x02B7, request_id)
    machine.cpu.branch(0x03C39145)
    assert [mailbox.read(mailbox.WINDOW + 4 * index, 2) for index in range(2)] == [0x02B7, request_id]
    machine.cpu.branch(0x6293)
    mailbox.write(mailbox.CONTROL, 2, 1)
    assert model.phase == 'acknowledged' and model.acknowledgements == 1
    action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    publish(machine, guard, model.STOP, model.CONTROL_SOURCES)
    mailbox.advance(2)
    action(machine, 0, 6, 0, released=True)
    machine.w32(0x03093DAC, release_deadline)
    machine.w32(0x03093E50, release_frame)
    machine.write(0x0309870C, bytes(8))
    publish(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    mailbox.advance(2)
    assert model.phase == 'released' and model.releases == 1 and model.inflight is None
    # Separate original-copy tests exercise production of this queue token.
    # This transport fixture isolates the already successful producer state.
    slot = 0x0307ECDE
    cleanup = model.cleanup
    cleanup.requests = cleanup.enqueued = cleanup.generation = 1
    cleanup.queued = [slot]
    machine.write(0x0307EBF8, bytes.fromhex('00830000'))
    publish(machine, guard, model.CLEANUP, tuple(slot + 2 * i for i in range(5)))
    mailbox.advance(2)
    assert model.phase == 'idle' and cleanup.completions == 1
    # Original startup counters remain independent of the later tone.
    assert mailbox.boot_stream_completions == mailbox.stream_data_completions == 0
    next_packet = start_request(machine, guard, (request_id + 1) & 255)
    publish(machine, guard, next_packet, model.START_SOURCES)
    mailbox.advance(2)
    assert model.starts == 2


@pytest.mark.parametrize('address,value,width', [
    (0x03093DA4, 1, 1), (0x03093DA5, 2, 1),
    (0x03093DA8, 7, 1), (0x03098715, 8, 1),
    (0x03093DAC, 0x297000, 4), (0x03093DAC, 0xFFFFFFFF, 4),
    (0x03093E50, 0x297000, 4), (0x03093E50, 0xFFFFFFFF, 4),
])
def test_release_rejects_pending_action_or_invalid_counter_without_reserving(
        guarded, address, value, width):
    machine, guard = guarded
    model = guard.key_sound_stream
    # Isolate the already completed STOP; full lifecycle is exercised above.
    start_request(machine, guard)
    model.phase, model.request_id = 'stopped', 1
    action(machine, 0, 6, 0, released=True)
    machine.write(0x0309870C, bytes(8))
    machine.write(address, value.to_bytes(width, 'little'))
    source_words(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    with pytest.raises(Trap, match='native action or clock context changed'):
        guard.staged(model.RELEASE)
    assert model.inflight is None and model.releases == 0


@pytest.mark.parametrize('pending_feeder', [0, 1])
def test_original_state8_release_queues_without_querying_or_clearing_action7(
        guarded, pending_feeder):
    machine, guard = guarded
    model = controlled(machine, guard, request_id=9)
    mailbox = machine.dsp_mailbox
    exhausted(machine, model)
    publish(machine, guard, model.DATA, model.DATA_SOURCES)
    mailbox.advance(2)
    machine.cpu.branch(0x03C39145)
    for index in range(2): mailbox.read(mailbox.WINDOW + 4 * index, 2)
    machine.cpu.branch(0x6293)
    mailbox.write(mailbox.CONTROL, 2, 1)
    action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    publish(machine, guard, model.STOP, model.CONTROL_SOURCES)
    mailbox.advance(2)
    assert model.phase == 'stopped' and model.stops == 1

    # Isolate clock-client/service notification; execute the original state8
    # dispatcher, cleanup, template producer, copied queue and callback stores.
    # No sound return, action flag or queued packet is replaced by the fixture.
    action(machine, 0, 6, 0, released=True)
    machine.write(0x03093DA4, bytes((0, pending_feeder)))
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    machine.write(0x0309870C, b'\x11' * 8)
    machine.write(0x03098714, b'\1\10')
    machine.write(0x03098737, bytes(2))
    machine.write(0x03093E78, b'\0')
    machine.write(0x03093E7C, bytes(32))
    execute_original(machine, 0x146E2, 0x1471A)
    calls = []

    def notify(uc, address, size, data):
        calls.append(('notify', machine.cpu.reg(0)))
        machine.cpu.return_call(0)

    def clock_release(uc, address, size, data):
        calls.append(('clock_release', machine.cpu.reg(0)))
        machine.cpu.return_call(0)

    hooks = [machine._code_hook(notify, 0x03CDBA4C),
             machine._code_hook(clock_release, 0x03CC193C)]
    try:
        execute_original(machine, 0x03CD8CD8, 0x14676)
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
    assert calls == [('notify', 9), ('clock_release', 5)]
    assert machine.read(0x03093DA4, 2) == bytes((0, pending_feeder))
    assert machine.read(0x0309870C, 8) == bytes(8)
    assert machine.read(0x03098714, 2) == b'\1\0'
    assert machine.read(0x03093FA4, 8) == struct.pack('<4H', *model.RELEASE)
    assert machine.read(0x0309813C, 2) == b'\1\4'
    assert machine.u32(0x03098140) == 0x03093FA4
    assert machine.read(0x03098144, 1) == b'\4'
    assert machine.u32(0x03093E7C) == 0x03CD8CB5
    # The copied queue legitimately precedes TX by two frames. The action7
    # flag neither authorizes another phase nor replaces this original queue.
    machine.w32(0x03093E50, 102)
    before = machine.read(0x03000000, 0x200000)
    publish(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    mailbox.advance(2)
    assert model.phase == 'released' and model.releases == 1
    assert machine.read(0x03000000, 0x200000) == before


@pytest.mark.parametrize('address', [0x14298, 0x03CD8E44, 0x03CD84FA,
                                   0x03CD8FAE, 0x03CDD7D4])
def test_pending_feeder_release_still_requires_original_producer_dispatcher_and_table(
        guarded, address):
    machine, guard = guarded
    model = guard.key_sound_stream
    start_request(machine, guard)
    model.phase, model.request_id = 'stopped', 1
    action(machine, 0, 6, 0, released=True)
    machine.write(0x03093DA5, b'\1')
    machine.write(0x0309870C, bytes(8))
    source_words(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original code|native code'):
            guard.staged(model.RELEASE)
    finally:
        machine.write(address, original)
    assert model.inflight is None and model.releases == 0


@pytest.mark.parametrize('deadline', [102, 104])
def test_active_start_still_requires_its_exact_scheduled_deadline(guarded, deadline):
    machine, guard = guarded
    model = guard.key_sound_stream
    packet = start_request(machine, guard)
    machine.w32(0x03093DAC, deadline)  # This active action is due at frame103.
    source_words(machine, guard, packet, model.START_SOURCES)
    with pytest.raises(Trap, match='native action or clock context changed'):
        guard.staged(packet)
    assert model.inflight is None and model.starts == 0


def test_original_start_producers_retain_native_5000_duration_and_identifier(guarded):
    machine, _ = guarded
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    machine.write(0x0309872C, struct.pack('<IHH', 5000, 0xFFFF, 0x0100))
    execute_original(machine, 0x146E2, 0x1471A)
    machine.cpu.set_reg(0, 0)
    execute_original(machine, 0x14298)
    execute_original(machine, 0x03CD8B3E)
    assert machine.read(0x03093FA4, 8) == bytes.fromhex('37040100ba1c0000')
    assert machine.read(0x030979EE, 8) == bytes.fromhex('f50488130001ff00')
    assert machine.read(0x0309813C, 2) == b'\2\10'


def test_original_ring_producer_pads_eight_native_tone_bytes_to_one_frame(guarded):
    machine, _ = guarded
    control, ring, buffer = ALLOCATION
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309872B, b'\0')
    machine.write(0x0309871D, bytes(14))
    machine.w32(0x03098718, control)
    machine.w32(control + 12, ring)
    machine.write(ring, struct.pack('<4HI', 504, 8, 0, 8, buffer))
    machine.write(buffer, PACKED_PARAMETERS)
    execute_original(machine, 0x14676, 0x14682)
    machine.write(0x0309813C, bytes(0x68))
    execute_original(machine, 0x03CD89E4, 0x14682)
    assert machine.read(0x03097982, 18) == struct.pack('<9H', *KeySoundStream.DATA)
    assert machine.read(ring, 12) == struct.pack('<4HI', 504, 0, 14, 14, buffer)
    assert machine.read(buffer, 14) == PACKED_PARAMETERS + bytes(6)


@pytest.mark.parametrize('mutation', ['caller', 'source', 'generation', 'tone', 'size', 'position',
                                     'format', 'id', 'duration', 'capacity', 'read', 'code'])
def test_start_rejects_unsupported_native_producer_without_reserving(guarded, mutation):
    machine, guard = guarded
    model = guard.key_sound_stream
    packet = start_request(machine, guard)
    source_words(machine, guard, packet, model.START_SOURCES)
    address = {'tone': model.SOURCE, 'size': 0x0307EBB0, 'position': 0x0307EBB2,
               'format': 0x0307EBE1, 'id': 0x03098733, 'duration': 0x0309872C,
               'capacity': ALLOCATION[1], 'read': ALLOCATION[1] + 4,
               'code': 0x03CD8B4C}.get(mutation)
    original = machine.read(address, 1) if address else None
    if address: machine.write(address, bytes((original[0] ^ 1,)))
    elif mutation == 'caller': machine.cpu.branch(0x6021)
    elif mutation == 'source': guard.transmitted_words[1] = (0x03093FA4, 1)
    else: machine.factory_fallback.key_sound_resources.packed = 0
    try:
        with pytest.raises(Trap, match='key sound|sound endpoint original code'):
            guard.staged(packet)
    finally:
        if address: machine.write(address, original)
    assert model.inflight is None and model.starts == 0


@pytest.mark.parametrize('mutation', ['remaining', 'read', 'write', 'ring-data', 'source-position',
                                     'source-data', 'padding', 'request-id', 'packet'])
def test_data_requires_causal_eof_and_exact_native_padding(guarded, mutation):
    machine, guard = guarded
    model = controlled(machine, guard)
    exhausted(machine, model)
    packet = model.DATA
    address = {'remaining': ALLOCATION[1] + 2, 'read': ALLOCATION[1] + 4,
               'write': ALLOCATION[1] + 6, 'ring-data': ALLOCATION[2],
               'source-position': 0x0307EBB2, 'source-data': model.SOURCE,
               'padding': 0x0309871D, 'request-id': 0x03098733}.get(mutation)
    if address: machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    else: packet = (0x093C, 4) + model.DATA[2:]
    source_words(machine, guard, packet, model.DATA_SOURCES)
    with pytest.raises(Trap, match='key sound stream'):
        guard.staged(packet)
    assert model.data_frames == model.replies == 0 and model.inflight is None


def test_elapsed_time_and_replayed_start_do_not_finish_a_tone(guarded):
    machine, guard = guarded
    model = controlled(machine, guard)
    machine.dsp_mailbox.advance(10000)
    assert model.data_frames == model.replies == 0
    packet = (0x0437, 1, 0x1CBA, 0, 0x04F5, 5000, 256, 255)
    source_words(machine, guard, packet, model.START_SOURCES)
    with pytest.raises(Trap, match='newly packed original'):
        guard.staged(packet)
