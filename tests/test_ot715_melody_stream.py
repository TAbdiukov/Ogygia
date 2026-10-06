"""Isolated native SEQ ABI checks, not a substitute for a fresh firmware boot.

The fixture installs original copied instructions and original Circus data.
It supplies observed driver/ring publication state to exercise authorization;
it neither invents a DSP success bit nor patches firmware instructions.
"""
import struct

import pytest

from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import action


ALLOCATION = (0x0300A7A0, 0x0300A7B4, 0x03013908)
CIRCUS = 0x90A3A31A


@pytest.fixture
def stream(guarded, monkeypatch):
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    # The new endpoint must not take ownership of the first startup score.
    # This fixture isolates a later request after the startup's original ACK.
    guard.sound_endpoint.started = True
    guard.sound_endpoint.acknowledgements = 1
    model = guard.melody_stream
    renders = []
    # Synthesis has its own tests; no SDL or timing policy is exercised here.
    monkeypatch.setattr(model, '_render', lambda **kw: renders.append(kw))
    return machine, model, renders


def sources(packet, addresses):
    return dict(enumerate(zip(addresses, packet)))


def descriptor(*, source=CIRCUS, repeats=1, multiplier=1):
    return struct.pack('<IBBBBHBB', source, 1, 1, 0, repeats, 0xFFFF, multiplier, 0)


def request(machine, model, *, request_id=17, repeats=1, origin=0, source=CIRCUS, multiplier=1):
    """Isolate the native descriptor-copy and empty-ring publication ABI."""
    machine.write(0x0307EBDC, descriptor(source=source, repeats=repeats, multiplier=multiplier))
    machine.cpu.branch(0x03C04229)
    machine.cpu.set_reg(5, 0x0307EB84)
    machine.cpu.set_reg(6, 0x0307EBE8)
    model.observe_request(machine.uc, 0x03C04228, 2, None)
    plan = model.plan(model.pending_descriptor)
    tick = plan.tick_microseconds
    word6 = request_id << 8 | tick >> 16
    machine.w32(0x0307EBD0, tick)
    machine.write(0x0309872C, struct.pack('<IHBB', tick, 0xFFFF, 0, request_id))
    machine.write(0x0307EBE1, b'\1')
    action(machine, 2, 6, 3)
    control, ring, buffer = ALLOCATION
    machine.w32(0x03098718, control)
    machine.w32(control+12, ring)
    machine.write(ring, struct.pack('<4HI', 504, 0, origin, origin, buffer))
    machine.cpu.branch(0x6023)
    return (0x0437, 1, 0x1CBA, 0, 0x04F5, tick & 0xFFFF, word6, 255)


def transaction(model, packet, addresses):
    model.submitted(packet, sources(packet, addresses))
    result = model.receive(packet)
    model.completed(packet)
    return result


def active(machine, model, **kwargs):
    packet = request(machine, model, **kwargs)
    assert transaction(model, packet, model.START_SOURCES) is None
    interval = machine.read(0x03CDD80F, 1)[0]
    action(machine, 3, 7, interval)
    machine.write(0x03098738, b'\1')
    assert transaction(model, model.CONTROL, model.CONTROL_SOURCES) is None
    return model.plan()


def data_request(machine, model):
    """Supply original bytes at the ring cursor, after native consumption.

    Buffer/ring writes belong to this explicit fixture, never to the endpoint.
    The full native producer is exercised by the separate firmware smoke.
    """
    plan = model.plan()
    offset = len(model.payload)
    data = plan.transport_data[offset:offset+14]
    assert len(data) == 14
    control, ring, buffer = ALLOCATION
    for index, byte in enumerate(data):
        machine.write(buffer+(model.read_cursor+index) % 504, bytes((byte,)))
    read = (model.read_cursor+14) % 504
    machine.write(ring, struct.pack('<4HI', 504, 0, read, read, buffer))
    if offset+14 == len(plan.transport_data):
        machine.w32(0x0307EBC8, len(plan.section_data))
        machine.w32(0x0307EBCC, len(plan.section_data))
        machine.write(0x0307EBE3, b'\0')
        machine.write(0x0307EBD9, b'\xff')
        machine.write(0x0309871D, bytes(14))
    return (0x093C, *struct.unpack('<7H', data), 0x0400)


def terminal(machine, model, **kwargs):
    plan = active(machine, model, **kwargs)
    replies = []
    while len(model.payload) < len(plan.transport_data):
        packet = data_request(machine, model)
        replies.append(transaction(model, packet, model.DATA_SOURCES))
    assert all(reply is None for reply in replies[:-1])
    assert replies[-1] == (0x02B7, model.request_id)
    return packet


def stop_release(machine, model):
    action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    assert transaction(model, model.STOP, model.CONTROL_SOURCES) is None
    action(machine, 0, 6, 0, released=True)
    machine.write(0x0309870C, bytes(8))
    assert transaction(model, model.RELEASE, model.RELEASE_SOURCES) is None


def test_matched_native_ack_drains_host_pcm_without_changing_guest_completion(stream, monkeypatch):
    machine, model, _ = stream
    packet = terminal(machine, model)
    model.ack(packet)
    calls = []
    monkeypatch.setattr(machine.host_audio, 'finish', lambda channel: calls.append(('finish', channel)))
    monkeypatch.setattr(machine.host_audio, 'stop', lambda channel: calls.append(('stop', channel)))
    deadline = model.playback_ticks
    before_time = machine.time
    stop_release(machine, model)
    assert calls == [('finish', model.CHANNEL)]
    assert model.playback_ticks == deadline and machine.time == before_time
    assert model.acknowledgements == 1 and model.cancelled == 0


def queue_cleanup(machine, model):
    """Isolate an already observed successful matching1919 queue copy."""
    slot = 0x0307ECDE
    cleanup = model.cleanup
    cleanup.requests = cleanup.enqueued = cleanup.generation = model.starts
    cleanup.queued = [slot]
    machine.write(0x0307EBF8, bytes.fromhex('00830000'))
    return tuple(slot+2*index for index in range(5))


def guest_state(machine):
    return machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)


def cancel_context(machine):
    """Isolate the original task/stack ABI at the observed driver callback."""
    for reg, value in {0: 3, 1: 0x03098714, 4: 0x03098734, 5: 0,
                       13: 0x03004000, 14: 0x03CB515B}.items():
        machine.cpu.set_reg(reg, value)
    machine.w32(0x25D4, 0x1B20)
    machine.w32(0x03004004, 0x03093D6C)
    machine.w32(0x0300400C, 0x03CB515B)
    machine.w32(0x03093D74, 0x03CD8689)


def cancel_parameter_context(machine, model):
    """Original sound-task1918 ABI, separate from natural1919 completion."""
    for reg, value in {0: 0, 1: 0xFFFFFFE7, 4: 0x0307EB94, 5: 0x0307EB84,
                       6: 0, 7: 1, 13: 0x03004000, 14: 0x03C0461F}.items():
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch(0x03C029E3)
    machine.w32(0x25D4, 0x19A0)
    machine.write(0x0307EBE1, b'\1')
    machine.write(0x0307EB9B, b'\10')
    machine.write(0x0307EBA1, b'\0')
    machine.write(0x0307EBA7, bytes(((model.request_id+1) & 255,)))
    machine.w32(0x03004010, 0x03004040)
    machine.write(0x0300404C, b'\x18\x19')


@pytest.mark.parametrize('request_id,origin,repeats', [(0, 0, 1), (255, 500, 2)])
def test_original_resource_bytes_wrap_ring_in_order_and_complete_only_at_native_eof(
        stream, request_id, origin, repeats):
    machine, model, renders = stream
    plan = active(machine, model, request_id=request_id, origin=origin, repeats=repeats)
    assert plan.source == CIRCUS and plan.programs == (8,)
    assert plan.source_body == plan.section_data[:-2]*(repeats-1)+plan.section_data
    assert len(plan.transport_data) > 504
    packets = 0
    while len(model.payload) < len(plan.transport_data):
        packet = data_request(machine, model)
        before = guest_state(machine)
        assert model.validate(packet, sources(packet, model.DATA_SOURCES)) is True
        reply = transaction(model, packet, model.DATA_SOURCES)
        assert guest_state(machine) == before
        packets += 1
        if len(model.payload) < len(plan.transport_data):
            assert reply is None and not model.reply_pending and not renders
        else:
            assert reply == (0x02B7, request_id)
    assert model.payload == plan.transport_data
    assert model.read_cursor == (origin+len(plan.transport_data)) % 504
    assert model.data_frames == packets
    assert model.scheduled == 1 and model.replies == model.acknowledgements == 0
    assert model.phase == 'reply' and renders == [{}]
    assert model.playback_ticks == (plan.score.duration_us*5200+2_999_999)//3_000_000


def test_retained_transaction_and_terminal_authorization_survive_changed_scratch_ram(stream):
    machine, model, renders = stream
    active(machine, model)
    packet = data_request(machine, model)
    model.submitted(packet, sources(packet, model.DATA_SOURCES))
    machine.write(ALLOCATION[1], bytes(12))
    assert model.validate(packet, {}) is True
    with pytest.raises(Trap, match='differs from reservation'):
        model.validate((0x093C, *packet[1:-1], 0x0401), {})
    assert model.receive(packet) is None
    with pytest.raises(Trap, match='retained transaction'):
        model.receive(packet)
    model.completed(packet)
    # Restore valid fixture publication for the following native DATA blocks.
    while len(model.payload) < len(model.plan().transport_data):
        packet = data_request(machine, model)
        transaction(model, packet, model.DATA_SOURCES)
    machine.write(ALLOCATION[1], bytes(12))
    before = guest_state(machine)
    assert model.validate(packet, {}) is True
    wrong = (packet[0], packet[1] ^ 1, *packet[2:])
    with pytest.raises(Trap, match='terminal authorization'):
        model.ack(wrong)
    assert model.reply_pending and model.acknowledgements == 0
    model.ack(packet)
    assert guest_state(machine) == before
    assert model.phase == 'acknowledged' and model.replies == model.acknowledgements == 1
    with pytest.raises(Trap, match='terminal authorization'):
        model.ack(packet)
    assert renders == [{}]


def test_retained_terminal_authorization_does_not_allow_a_second_data_submission(stream):
    machine, model, renders = stream
    last = terminal(machine, model)
    before = guest_state(machine), model.payload, model.snapshot()
    assert model.validate(last, {}) is True
    with pytest.raises(Trap):
        model.submitted(last, {})
    assert (guest_state(machine), model.payload, model.snapshot()) == before
    assert model.inflight is None and renders == [{}]


def test_transaction_requires_delivery_before_transport_completion_and_cannot_reserve_twice(stream):
    machine, model, _ = stream
    packet = request(machine, model)
    provenance = sources(packet, model.START_SOURCES)
    before = guest_state(machine)
    model.submitted(packet, provenance)
    with pytest.raises(Trap, match='already reserved'):
        model.submitted(packet, provenance)
    with pytest.raises(Trap, match='retained authorization'):
        model.completed(packet)
    assert model.inflight == packet and not model.delivered and model.starts == 0
    assert model.receive(packet) is None
    model.completed(packet)
    assert model.phase == 'started' and model.starts == 1
    assert guest_state(machine) == before


@pytest.mark.parametrize('field,value', [
    (0, 0x093D), (1, 0xFFFF), (8, 0x0401), (1, True), (1, -1), (1, 0x10000),
])
def test_data_rejects_unknown_tag_content_trailer_and_non_halfwords(stream, field, value):
    machine, model, _ = stream
    active(machine, model)
    packet = list(data_request(machine, model))
    packet[field] = value
    before = guest_state(machine)
    with pytest.raises(Trap):
        model.submitted(packet, sources(packet, model.DATA_SOURCES))
    assert model.inflight is None and model.payload == b''
    assert guest_state(machine) == before


@pytest.mark.parametrize('change', ['source', 'pc', 'arm', 'phase', 'generation'])
def test_data_requires_original_halfword_source_driver_state_and_cpu_context(stream, change):
    machine, model, _ = stream
    active(machine, model)
    packet = data_request(machine, model)
    provenance = sources(packet, model.DATA_SOURCES)
    if change == 'source':
        provenance[2] = (provenance[2][0]+2, provenance[2][1])
    elif change == 'pc':
        machine.cpu.branch(0x6025)
    elif change == 'arm':
        machine.cpu.branch(0x6020)
    elif change == 'phase':
        model.phase = 'started'
    else:
        machine.write(0x03098733, bytes((model.request_id+1,)))
    before = guest_state(machine)
    with pytest.raises(Trap):
        model.submitted(packet, provenance)
    assert model.inflight is None and model.payload == b''
    assert guest_state(machine) == before


@pytest.mark.parametrize('capacity,amount,read,write', [
    (503, 0, 14, 14), (504, 505, 14, 15), (504, 0, 504, 504),
    (504, 0, 0, 0), (504, 1, 14, 14), (504, 491, 14, 1),
])
def test_data_rejects_invalid_ring_capacity_amount_or_consumption_cursor(
        stream, capacity, amount, read, write):
    machine, model, _ = stream
    active(machine, model)
    packet = data_request(machine, model)
    machine.write(ALLOCATION[1], struct.pack('<4HI', capacity, amount, read, write, ALLOCATION[2]))
    with pytest.raises(Trap, match='ring'):
        model.submitted(packet, sources(packet, model.DATA_SOURCES))
    assert model.data_frames == 0 and model.inflight is None


@pytest.mark.parametrize('mutation', ['bytes', 'buffer_overlap', 'ring_overlap', 'live_allocation'])
def test_data_rejects_wrong_consumed_bytes_or_overlapping_and_changed_allocations(stream, mutation):
    machine, model, _ = stream
    active(machine, model)
    packet = data_request(machine, model)
    if mutation == 'bytes':
        machine.write(ALLOCATION[2], b'\xff')
    elif mutation == 'buffer_overlap':
        machine.w32(ALLOCATION[1]+8, ALLOCATION[0])
    elif mutation == 'ring_overlap':
        machine.w32(ALLOCATION[0]+12, ALLOCATION[0])
    else:
        new = 0x0300B000
        machine.write(new, machine.read(ALLOCATION[1], 12))
        machine.w32(ALLOCATION[0]+12, new)
    with pytest.raises(Trap, match='bytes|overlap|allocation|ring'):
        model.submitted(packet, sources(packet, model.DATA_SOURCES))
    assert model.inflight is None and model.data_frames == 0


@pytest.mark.parametrize('address,value,width', [
    (0x0307EBC8, 0, 4), (0x0307EBCC, 0, 4), (0x0307EBE3, 1, 1),
    (0x0307EBD9, 0, 1), (0x0309871D, 1, 1),
])
def test_terminal_requires_native_exhaustion_repeat_consumption_and_zero_padding(
        stream, address, value, width):
    machine, model, renders = stream
    active(machine, model)
    total = len(model.plan().transport_data)
    while len(model.payload)+14 < total:
        packet = data_request(machine, model)
        transaction(model, packet, model.DATA_SOURCES)
    packet = data_request(machine, model)
    machine.write(address, value.to_bytes(width, 'little'))
    with pytest.raises(Trap, match='exhausted producer'):
        model.submitted(packet, sources(packet, model.DATA_SOURCES))
    assert len(model.payload) == total-14
    assert not model.reply_pending and model.scheduled == 0 and not renders


def test_natural_completion_requires_ack_stop_release_and_matching_cleanup_before_restart(stream):
    machine, model, _ = stream
    last = terminal(machine, model)
    with pytest.raises(Trap, match='completion or original cancellation'):
        model.validate(model.STOP, sources(model.STOP, model.CONTROL_SOURCES))
    model.ack(last)
    stop_release(machine, model)
    assert model.phase == 'released' and model.allocation is None
    next_start = request(machine, model, request_id=18)
    with pytest.raises(Trap, match='overlaps'):
        model.submitted(next_start, sources(next_start, model.START_SOURCES))
    provenance = queue_cleanup(machine, model)
    before = guest_state(machine)
    assert transaction(model, model.CLEANUP, provenance) is None
    assert guest_state(machine) == before
    assert model.phase == 'idle' and model.cleanup.completions == 1
    # Request helper already observed the next descriptor above.
    assert transaction(model, next_start, model.START_SOURCES) is None
    assert model.starts == 2 and model.phase == 'started'
    assert model.payload == b'' and model.cancel_candidate is None


def test_cleanup_without_original_successful_copy_token_is_rejected(stream):
    machine, model, _ = stream
    last = terminal(machine, model)
    model.ack(last)
    stop_release(machine, model)
    with pytest.raises(Trap, match='matching1919 queue token'):
        model.submitted(model.CLEANUP, sources(model.CLEANUP, tuple(0x0307ECDE+2*i for i in range(5))))
    assert model.cleanup.reserved == 0 and model.phase == 'released'


@pytest.mark.parametrize('slot,wrap', [(0x0307EF84, False), (0x0307EF86, True), (0x0307EF8C, True)])
def test_cleanup_two_original_queue_copies_preserve_native_wrap_boundary(stream, slot, wrap):
    machine, model, _ = stream
    last = terminal(machine, model)
    model.ack(last)
    stop_release(machine, model)
    cleanup = model.cleanup
    # Isolate the already verified four-byte parameter queue record. The
    # original six-byte configuration copy wraps independently of that record.
    cleanup.requests = cleanup.enqueued = cleanup.generation = 1
    cleanup.queued = [slot]
    machine.write(0x0307EBF8, bytes.fromhex('00830000'))
    tail = cleanup.QUEUE_BASE if wrap else slot+4
    addresses = (slot, slot+2, tail, tail+2, tail+4)
    if wrap:
        with pytest.raises(Trap, match='halfword publication sources'):
            model.submitted(model.CLEANUP, sources(model.CLEANUP, tuple(slot+2*i for i in range(5))))
        assert cleanup.queued == [slot] and cleanup.reserved == 0
    before = guest_state(machine)
    assert transaction(model, model.CLEANUP, addresses) is None
    assert model.phase == 'idle' and cleanup.completions == 1
    assert guest_state(machine) == before


def test_24bit_tick_packet_keeps_native_ram_reserved_byte_zero(stream):
    machine, model, _ = stream
    # Original Drum scalar5208*13=67704 exceeds16bits, while its score still
    # fits the explicit60s bound. This is an ABI fixture, not a clock claim.
    packet = request(machine, model, request_id=123, source=0x90A3A307, multiplier=13)
    tick = model.plan(model.pending_descriptor).tick_microseconds
    assert tick == 67704 and packet[6] == 0x7B01
    assert machine.read(0x0309872C, 8) == struct.pack('<IHBB', tick, 0xFFFF, 0, 123)
    wrong = struct.pack('<IHH', tick, 0xFFFF, packet[6])
    machine.write(0x0309872C, wrong)
    with pytest.raises(Trap, match='parsed SEQ request'):
        model.submitted(packet, sources(packet, model.START_SOURCES))
    assert model.inflight is None and model.starts == 0
    machine.write(0x0309872C, struct.pack('<IHBB', tick, 0xFFFF, 0, 123))
    assert transaction(model, packet, model.START_SOURCES) is None
    assert model.starts == 1 and model.request_id == 123


@pytest.mark.parametrize('bad_register', [0, 1, 4, 5, 14])
def test_cancellation_requires_observed_original_callback_not_only_active_state(stream, bad_register):
    machine, model, _ = stream
    active(machine, model)
    cancel_context(machine)
    context = {0: 3, 1: 0x03098714, 4: 0x03098734, 5: 0, 14: 0x03CB515B}
    machine.cpu.set_reg(bad_register, context[bad_register] ^ 2)
    before = guest_state(machine)
    with pytest.raises(Trap, match='original driver callback'):
        model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    assert model.cancel_candidate is None and guest_state(machine) == before
    action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    with pytest.raises(Trap, match='completion or original cancellation'):
        model.submitted(model.STOP, sources(model.STOP, model.CONTROL_SOURCES))
    assert model.stops == model.cancelled == 0


def test_native_callback_authorizes_bounded_cancellation_without_terminal_reply(stream):
    machine, model, _ = stream
    active(machine, model)
    packet = data_request(machine, model)
    transaction(model, packet, model.DATA_SOURCES)
    cancel_context(machine)
    before = guest_state(machine)
    model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    assert model.cancel_candidate == (1, 17) and guest_state(machine) == before
    stop_release(machine, model)
    assert model.cancelled == model.stops == model.releases == 1
    assert model.replies == model.acknowledgements == model.scheduled == 0
    assert not model.reply_pending
    assert model.phase == 'released'


def test_queued_terminal_cancellation_retires_only_its_unpublished_deadline(stream):
    machine, model, _ = stream
    last = terminal(machine, model)
    box = machine.dsp_mailbox
    box.sound_request, box.sound_reply, box.sound_due = last, (0x02B7, 17), 99999
    cancel_context(machine)
    model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    stop_release(machine, model)
    assert box.sound_due is box.sound_reply is box.sound_request is None
    assert model.cancelled == 1 and model.scheduled == 1 and not model.reply_pending
    assert model.acknowledgements == model.replies == 0


@pytest.mark.parametrize('address,value', [
    (0x25D4, 0), (0x03004004, 0x03093D70), (0x0300400C, 0x03CB515D),
    (0x03093D74, 0x03CD868B),
])
def test_cancellation_rejects_wrong_task_and_stack_callback_provenance(stream, address, value):
    machine, model, _ = stream
    active(machine, model)
    cancel_context(machine)
    machine.w32(address, value)
    before = guest_state(machine)
    with pytest.raises(Trap, match='original driver callback'):
        model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    assert model.cancel_candidate is None and guest_state(machine) == before


def test_cancellation_cannot_interrupt_an_unowned_data_publication(stream):
    machine, model, _ = stream
    active(machine, model)
    packet = data_request(machine, model)
    model.submitted(packet, sources(packet, model.DATA_SOURCES))
    cancel_context(machine)
    with pytest.raises(Trap, match='original driver callback'):
        model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    assert model.inflight == packet and model.cancel_candidate is None


def pending_data_context(machine, model):
    """Observed callback while the accepted DATA owns a future DSP deadline."""
    active(machine, model)
    packet = data_request(machine, model)
    model.submitted(packet, sources(packet, model.DATA_SOURCES))
    box = machine.dsp_mailbox
    box.active, box.due = packet, box.ticks+1
    cancel_context(machine)
    return packet, box


def test_native_cancel_callback_retains_its_exact_pending_data_until_normal_completion(stream):
    machine, model, renders = stream
    packet, box = pending_data_context(machine, model)
    before = guest_state(machine), box.snapshot(), model.payload, model.data_frames
    model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    assert model.cancel_candidate == (1, 17)
    assert model.inflight == packet and not model.delivered
    assert (guest_state(machine), box.snapshot(), model.payload, model.data_frames) == before
    assert not renders
    # Its regular time-driven completion still commits the original fourteen
    # bytes. Cancellation neither deletes nor fabricates the DSP transaction.
    box.advance(1)
    assert model.inflight is None and box.active is box.due is None
    assert model.payload == model.plan().transport_data[:14] and model.data_frames == 1
    assert model.cancel_candidate == (1, 17) and not renders
    machine.cpu.branch(0x6023)
    stop_release(machine, model)
    assert model.cancelled == model.stops == model.releases == 1
    assert model.acknowledgements == model.scheduled == 0


@pytest.mark.parametrize('change', [
    'inactive', 'unrelated', 'delivered', 'published', 'reply', 'missing_due',
    'expired_due', 'remote_due', 'staged_packet', 'phase', 'control',
    'wrong_tag', 'wrong_trailer', 'bool_word', 'negative_word', 'oversized_word',
])
def test_pending_data_cancellation_rejects_unowned_published_or_invalid_transactions(stream, change):
    machine, model, _ = stream
    packet, box = pending_data_context(machine, model)
    if change == 'inactive':
        box.active = None
    elif change == 'unrelated':
        box.active = (packet[0], packet[1] ^ 1, *packet[2:])
    elif change == 'delivered':
        model.delivered = True
    elif change == 'published':
        box.reply, box.reply_request = (0x02B7, 17), packet
    elif change == 'reply':
        box.reply = (0x1234,)
    elif change == 'missing_due':
        box.due = None
    elif change == 'expired_due':
        box.due = box.ticks
    elif change == 'remote_due':
        box.due = box.ticks+box.reply_ticks+1
    elif change == 'staged_packet':
        box.packet = packet
    elif change == 'phase':
        model.phase = 'reply'
        model.terminal = box.sound_request = packet
        box.sound_due = box.ticks+99999
    elif change == 'control':
        model.inflight = box.active = model.CONTROL
    else:
        words = list(packet)
        if change == 'wrong_tag':
            words[0] = 0x093D
        elif change == 'wrong_trailer':
            words[-1] = 0x0401
        else:
            words[1] = {'bool_word': True, 'negative_word': -1, 'oversized_word': 0x10000}[change]
        model.inflight = box.active = tuple(words)
    before = guest_state(machine), box.snapshot(), model.snapshot(), model.inflight
    assert not model._pending_data_cancellation()
    with pytest.raises(Trap, match='original driver callback'):
        model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    assert (guest_state(machine), box.snapshot(), model.snapshot(), model.inflight) == before
    assert model.cancel_candidate is None


def test_cancellation_cannot_retire_an_already_published_terminal_reply(stream):
    machine, model, _ = stream
    last = terminal(machine, model)
    box = machine.dsp_mailbox
    box.sound_request, box.sound_due, box.reply_request = last, 99999, last
    with pytest.raises(Trap, match='already published terminal RX'):
        model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    assert model.cancel_candidate is None and model.reply_pending


def test_cancelled_request_requires_successful_original1918_parameter_copy_before_restart(stream):
    machine, model, _ = stream
    active(machine, model)
    cancel_context(machine)
    model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    stop_release(machine, model)
    next_start = request(machine, model, request_id=18)
    with pytest.raises(Trap, match='overlaps'):
        model.submitted(next_start, sources(next_start, model.START_SOURCES))
    cancel_parameter_context(machine, model)
    observer = machine.factory_fallback.sound_cleanup
    before = guest_state(machine)
    observer.parameter(machine.uc, 0x03C029E2, 2, None)
    assert model.cleanup.candidate == (0x03004000, False)
    assert model.cleanup.generation == 1 and guest_state(machine) == before
    # Isolate the successful original signed-parameter queue-copy ABI.
    stack, slot = 0x03004000, 0x0307ECDE
    cpu = machine.cpu
    cpu.set_reg(13, stack-40)
    cpu.set_reg(4, slot)
    cpu.set_reg(5, 0x0307EF98)
    cpu.set_reg(6, 0x0307EF58)
    machine.w32(stack-36, stack-8)
    machine.w32(stack-32, 2)
    machine.w32(stack-12, 0x03C02A01)
    machine.write(stack-8, model.cleanup.PACKET_BYTES)
    machine.write(slot, model.cleanup.PACKET_BYTES)
    cpu.branch(0x57C7)
    before = guest_state(machine)
    observer.copied(machine.uc, 0x57C6, 2, None)
    assert guest_state(machine) == before
    assert model.cleanup.candidate == (stack, True) and model.cleanup.queued == [slot]
    cpu.set_reg(13, stack)
    cpu.set_reg(0, 0)
    cpu.branch(0x03C0461F)
    before = guest_state(machine)
    observer.returned(machine.uc, 0x03C0461E, 2, None)
    assert model.cleanup.candidate is None and guest_state(machine) == before
    cpu.branch(0x6023)
    machine.write(0x0307EBF8, bytes.fromhex('00830000'))
    # The parameter publication retains original released driver context.
    action(machine, 0, 6, 0, released=True)
    before = guest_state(machine)
    transaction(model, model.CLEANUP, tuple(slot+2*i for i in range(5)))
    assert guest_state(machine) == before
    assert model.phase == 'idle' and model.cleanup.completions == 1
    # Rebuild only the fixture's new START publication, keeping its descriptor.
    plan = model.plan(model.pending_descriptor)
    tick = plan.tick_microseconds
    word6 = 18 << 8 | tick >> 16
    machine.w32(0x0307EBD0, tick)
    machine.write(0x0309872C, struct.pack('<IHBB', tick, 0xFFFF, 0, 18))
    machine.write(0x0307EBE1, b'\1')
    action(machine, 2, 6, 3)
    control, ring, buffer = ALLOCATION
    machine.w32(0x03098718, control)
    machine.w32(control+12, ring)
    machine.write(ring, struct.pack('<4HI', 504, 0, 0, 0, buffer))
    assert transaction(model, next_start, model.START_SOURCES) is None
    assert model.starts == 2 and model.request_id == 18


@pytest.mark.parametrize('address,value,width', [
    (0x25D4, 0x1B20, 4), (0x0307EBE1, 3, 1), (0x0307EB9B, 0, 1),
    (0x0307EBA1, 3, 1), (0x0307EBA7, 17, 1), (0x0300404C, 0x1919, 2),
])
def test_cancel_cleanup_rejects_wrong_task_format_generation_and_packet_tag(stream, address, value, width):
    machine, model, _ = stream
    active(machine, model)
    cancel_context(machine)
    model.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    stop_release(machine, model)
    cancel_parameter_context(machine, model)
    machine.write(address, value.to_bytes(width, 'little'))
    before = guest_state(machine)
    with pytest.raises(Trap, match='cancelled SEQ caller|original1918 packet'):
        model.cleanup.parameter(machine.uc, 0x03C029E2, 2, None)
    assert model.cleanup.candidate is None and model.cleanup.requests == 0
    assert guest_state(machine) == before


def test_resume_audio_uses_saved_guest_deadline_without_advancing_device_time(stream):
    machine, model, renders = stream
    last = terminal(machine, model)
    box = machine.dsp_mailbox
    box.sound_request = last
    box.sound_due = 1000+model.playback_ticks
    box.ticks = 1200
    before = guest_state(machine), machine.time, box.ticks
    model.resume_audio()
    assert renders == [{}, {'elapsed_us': 200*3_000_000//5200}]
    assert (guest_state(machine), machine.time, box.ticks) == before
    box.sound_request = (0x093C,)
    model.resume_audio()
    assert len(renders) == 2


@pytest.mark.parametrize('filename,nonzero_tail', [
    ('Gameover.SEQ', True), ('Alert.SEQ', True), ('Space.SEQ', True),
    ('Circus.SEQ', False), ('Bass.SEQ', False), ('Zouk.SEQ', True),
])
def test_original_seq_host_submission_tapers_nonzero_terminal_sample_only_at_edges(
        stream, monkeypatch, filename, nonzero_tail):
    """Lead clips expose terminal cuts; every SEQ program selects the policy.

    The bounded host taper removes that final cut without changing native
    score duration, oscillator samples in the interior, transport or deadlines.
    Program8 and mixed scores retain the same format-level host transitions.
    """
    from ot715.approximate_synthesis import render_approximate_sequence
    from phoneemu.audio.codecs import PCM_EDGE_FADE_SECONDS

    machine, model, _ = stream
    resource = next(row for row in model.resources().resources if row.filename == filename)
    terminal(machine, model, source=resource.source)
    plan = model.plan()
    rate = machine.host_audio.sample_rate
    original = render_approximate_sequence(plan.score, rate,
        pitch_table=model.guard.sound_endpoint.pitch_table)
    if nonzero_tail:
        assert struct.unpack_from('<h', original, len(original)-2)[0] != 0
    captured = []

    def output(pcm, sample_rate, *, channel, transition_ms=0):
        captured.append((pcm, sample_rate, channel, transition_ms))
        return True

    monkeypatch.setattr(machine.host_audio, 'firmware_pcm_clip', output)
    monkeypatch.delattr(model, '_render')
    mailbox = machine.dsp_mailbox.snapshot()
    # The snapshot includes this host-only result alongside device state.
    # Account for the successful submission while retaining every guest field.
    mailbox['melody_stream']['rendered'] = True
    before = guest_state(machine), machine.time, mailbox, model.playback_ticks
    model._render()
    assert (guest_state(machine), machine.time, machine.dsp_mailbox.snapshot(), model.playback_ticks) == before
    assert len(captured) == 1 and model.rendered and model.output_error is None
    pcm, sample_rate, channel, transition_ms = captured[0]
    assert sample_rate == rate and channel == model.CHANNEL
    # The presentation policy belongs to the format path, not a filename or
    # instrument. Include program8, mixed piano/brass and bass resources too.
    assert transition_ms == 24
    assert len(pcm) == len(original) == 2*round(plan.score.duration_us*rate/1_000_000)
    assert pcm[:2] == pcm[-2:] == bytes(2)
    fade = round(rate*PCM_EDGE_FADE_SECONDS)
    assert pcm[2*fade:len(pcm)-2*(fade+1)] == original[2*fade:len(original)-2*(fade+1)]
    if nonzero_tail:
        assert pcm[-2*(fade+1):] != original[-2*(fade+1):]
    # Source events and resource bytes remain the same; the endpoint does not
    # turn this host-only shaping into a DSP completion or score mutation.
    assert model.plan() == plan and model.payload == plan.transport_data
    assert model.reply_pending and model.phase == 'reply' and model.acknowledgements == 0


def test_restored_seq_output_is_exact_saved_time_suffix_of_edge_tapered_full_clip(
        stream, monkeypatch):
    machine, model, _ = stream
    resource = next(row for row in model.resources().resources if row.filename == 'Space.SEQ')
    last = terminal(machine, model, source=resource.source)
    captured = []

    def output(pcm, sample_rate, *, channel, transition_ms=0):
        captured.append((pcm, sample_rate, channel, transition_ms))
        return True

    monkeypatch.setattr(machine.host_audio, 'firmware_pcm_clip', output)
    monkeypatch.delattr(model, '_render')
    model._render()
    complete, rate, channel, transition_ms = captured[0]
    box = machine.dsp_mailbox
    elapsed_ticks = 1040
    box.sound_request = last
    box.sound_due = 1000+model.playback_ticks
    box.ticks = 1000+elapsed_ticks
    before = guest_state(machine), machine.time, box.snapshot(), model.playback_ticks
    model.resume_audio()
    assert (guest_state(machine), machine.time, box.snapshot(), model.playback_ticks) == before
    assert len(captured) == 2 and model.output_error is None
    resumed, resumed_rate, resumed_channel, resumed_transition_ms = captured[1]
    elapsed_us = elapsed_ticks*3_000_000//5200
    offset = 2*round(elapsed_us*rate/1_000_000)
    assert resumed_rate == rate and resumed_channel == channel == model.CHANNEL
    assert resumed_transition_ms == transition_ms == 24
    assert resumed == complete[offset:]
    assert resumed[-2:] == bytes(2)
    # A new fade at the restored boundary would distort the retained waveform
    # phase. This selected position has a nonzero sample and catches that case.
    assert struct.unpack_from('<h', resumed)[0] != 0
    assert model.reply_pending and model.phase == 'reply' and model.acknowledgements == 0


def test_partial_transport_save_load_preserves_original_bytes_cursor_and_authorization(stream, tmp_path):
    from ot715 import state
    from phoneemu.savestates import load_state, save_state

    machine, model, _ = stream
    active(machine, model, origin=500)
    packet = data_request(machine, model)
    transaction(model, packet, model.DATA_SOURCES)
    expected = model.snapshot()
    expected_payload = model.payload
    expected_plan = model.plan()
    # Remove this test's host-only rendering recorder before archiving. Normal
    # endpoint methods are rebuilt from code and its derived plans are excluded.
    del model._render
    path = tmp_path / 'partial-native-seq.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.melody_stream
        assert restored.snapshot() == expected
        assert restored.payload == expected_payload and restored.read_cursor == 10
        assert restored.plan() == expected_plan
        assert restored.cleanup.stream is restored and restored.machine is clone
        packet = data_request(clone, restored)
        before = guest_state(clone)
        assert transaction(restored, packet, restored.DATA_SOURCES) is None
        assert guest_state(clone) == before
        assert restored.payload == expected_plan.transport_data[:28]
        assert restored.read_cursor == 24
    finally:
        state.dispose(clone)


def test_descriptor_observer_preserves_guest_state_and_does_not_steal_first_startup(stream):
    machine, model, _ = stream
    machine.write(0x0307EBDC, descriptor(source=0x90A3A307))
    model.guard.sound_endpoint.started = False
    before = guest_state(machine)
    model.observe_request(machine.uc, 0x03C04228, 2, None)
    assert model.pending_descriptor is None and guest_state(machine) == before
    machine.write(0x0307EBDC, descriptor())
    machine.cpu.branch(0x03C04229)
    machine.cpu.set_reg(5, 0x0307EB84)
    machine.cpu.set_reg(6, 0x0307EBE8)
    before = guest_state(machine)
    model.observe_request(machine.uc, 0x03C04228, 2, None)
    assert model.pending_descriptor == descriptor() and guest_state(machine) == before
    with pytest.raises(Trap, match='unconsumed native descriptor'):
        model.observe_request(machine.uc, 0x03C04228, 2, None)


def test_original_producer_guard_remains_active_for_reserved_transaction(stream):
    machine, model, _ = stream
    active(machine, model)
    packet = data_request(machine, model)
    model.submitted(packet, sources(packet, model.DATA_SOURCES))
    address = 0x03C04228
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original producer changed'):
            model.receive(packet)
        assert not model.delivered and model.data_frames == 0
    finally:
        machine.write(address, original)
