"""Shared encoded-file pre-START release, isolated original firmware ABI.

Fixtures arrange the observed native message/ring boundaries. The original
state1 cancellation table and state8 RELEASE producer execute unchanged bytes;
timer-client/notification endpoints are isolated, not claimed as a reset boot.
"""
from copy import deepcopy
import struct

import pytest

from ot715 import file_sound_prestart as prestart
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_vox_stream import start as vox_request
from test_ot715_melody_stream import request as melody_request
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_key_sound_stream import publish, source_words
from test_ot715_file_sound_precontrol import started  # noqa: F401


STACK = 0x03001000
MESSAGE = 0x03001200
READER = 0x03020000


@pytest.fixture(params=['vox', 'seq'])
def prepared(guarded, request):
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    machine.host_audio.config['enabled'] = False
    guard.sound_endpoint.started = True
    guard.sound_endpoint.acknowledgements = 1
    machine.dsp_mailbox.sound_cleanup_completions = 1
    # Both kinds retain authentic firmware data and the existing descriptor
    # copy/empty-ring fixture; no PCM or artificial sound command is supplied.
    if request.param == 'vox':
        stream = guard.vox_stream
        for address, original in machine.factory_fallback._activation_clock_guards:
            if address < 0x03A00000:
                machine.write(address, original)
        vox_request(machine, stream, source=0x90A3A326, repeats=2)
    else:
        stream = guard.melody_stream
        melody_request(machine, stream, repeats=2)
    prestart.initialize(stream)
    desc = stream.pending_descriptor
    kind = desc[5] - 1
    native = desc[:7] + bytes((desc[7] - 1,)) + desc[8:]
    machine.write(0x0307EBDC, native)
    plan = stream.plan(desc)
    source = plan.source_body
    size = min(1024, len(source))
    machine.write(READER, source[:size])
    machine.write(0x0307EBAC, struct.pack('<IHH', READER, size, 0))
    scalar = machine.u32(0x0307EBD0)
    request_id = machine.read(0x03098733, 1)[0]
    message = bytearray(28)
    message[6:16] = bytes.fromhex('1c0014002800092a0000')
    message[16] = kind
    struct.pack_into('<I', message, 20, scalar)
    message[24:28] = bytes((0, 255, 255, request_id))
    machine.write(MESSAGE, message)
    machine.w32(0x03093D6C, MESSAGE)
    machine.w32(0x03093D74, 0x03CD8689)
    machine.write(0x03098714, b'\1\1')
    machine.write(0x03098738, b'\0')
    machine.write(0x03094FA3, b'\0\0\1')
    machine.write(0x0307EB6C, b'\1')
    machine.write(0x03093DA4, bytes(2))
    machine.write(0x03093DA8, b'\6')
    machine.w32(0x03093DAC, 103)
    machine.w32(0x25D4, 0x1B20)
    return machine, guard, stream


def setup(machine, stream):
    machine.cpu.branch(0x03CD85E5)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(5, 0x03093D6C)
    machine.cpu.set_reg(4, 103)
    machine.w32(STACK + 4, 0x03CD8687)
    machine.w32(STACK + 12, prestart.CALLER)
    assert prestart.observe(stream, 0x03CD85E4)


def cancellation(machine, stream, *, returned=True):
    setup(machine, stream)
    cancel_setup(machine, stream, returned=returned)


def cancel_setup(machine, stream, *, returned=True):
    machine.cpu.branch(0x03CD86AB)
    for r, v in {0: 1, 1: 0x03098714, 4: 0x03098734, 5: 0,
                 13: STACK, 14: prestart.CALLER}.items():
        machine.cpu.set_reg(r, v)
    machine.w32(STACK + 4, 0x03093D6C)
    machine.w32(STACK + 12, prestart.CALLER)
    machine.write(0x03093DA4, b'\1\0')
    assert prestart.observe(stream, 0x03CD86AA)
    machine.cpu.branch(0x03CD85E5)
    machine.cpu.set_reg(13, STACK - 8)
    machine.cpu.set_reg(4, 107)
    machine.w32(STACK - 4, 0x03CD86DF)
    machine.w32(0x03093DAC, 107)
    machine.write(0x03098714, b'\1\10')
    machine.write(0x03098737, b'\1')
    assert prestart.observe(stream, 0x03CD85E4)
    if returned:
        machine.cpu.branch(0x03CD86DF)
        machine.cpu.set_reg(13, STACK)
        assert prestart.observe(stream, 0x03CD86DE)


def release_context(machine, stream):
    machine.cpu.branch(0x6023)
    machine.write(0x03098714, b'\1\0')
    machine.write(0x0309870C, bytes(8))
    machine.write(0x03093DA4, bytes(2))
    machine.w32(0x03093E50, 108)
    machine.write(0x03093FA4, struct.pack('<4H', *stream.RELEASE))
    return dict(enumerate(zip(stream.RELEASE_SOURCES, stream.RELEASE)))


def normal_counts(stream):
    return deepcopy(prestart._history(stream))


def test_shared_cancellation_owns_only_delayed_release_and_preserves_startup(prepared):
    machine, guard, stream = prepared
    cancellation(machine, stream)
    sources = release_context(machine, stream)
    before = normal_counts(stream), machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    assert prestart.validate_release(stream, sources)
    assert before == (normal_counts(stream), machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    box = machine.dsp_mailbox
    box.stream_release_completions = box.stream_stop_completions = 1
    guard.stream_release_consumed = 1
    publish(machine, guard, stream.RELEASE, stream.RELEASE_SOURCES)
    assert stream.prestart_cancellations == 1 and stream.prestart_releases == 0
    assert prestart.validate_state(stream)
    box.advance(1)
    assert stream.prestart_releases == 0
    box.advance(1)
    assert stream.prestart_cancellations == stream.prestart_releases == 1
    assert stream.pending_descriptor is stream.prestart_setup is stream.inflight is None
    assert stream.phase == 'idle' and normal_counts(stream) == before[0]
    assert box.reply is box.sound_due is None
    assert box.stream_release_completions == box.stream_stop_completions == 1
    assert machine.host_audio.frames_written == 0
    assert not prestart.handles_release(stream, stream.RELEASE)
    assert not prestart.validate_state(stream)
    with pytest.raises(Trap):
        prestart.reserve_release(stream)
    with pytest.raises(Trap):
        prestart.receive_release(stream)


@pytest.mark.parametrize('damage', ['descriptor', 'request', 'format', 'reader', 'source',
    'ring-amount', 'ring-cursor', 'ring-allocation', 'clock', 'message', 'task', 'caller', 'action', 'deadline'])
def test_setup_rejects_changed_native_owner_without_mutating_history(prepared, damage):
    machine, _, stream = prepared
    address = {'descriptor': 0x0307EBDC, 'request': 0x03098733, 'format': 0x0309872B,
        'reader': 0x0307EBAC, 'source': READER, 'clock': 0x03094FA3,
        'message': MESSAGE + 27, 'task': 0x25D4, 'action': 0x03093DA8,
        'deadline': 0x03093DAC}.get(damage)
    if address is not None:
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    allocation, _ = stream._ring()
    if damage == 'ring-amount': machine.write(allocation[1] + 2, b'\1\0')
    elif damage == 'ring-cursor': machine.write(allocation[1] + 4, b'\1\0')
    elif damage == 'ring-allocation': machine.w32(0x03098718, allocation[0] + 4)
    before = normal_counts(stream)
    if damage == 'caller':
        machine.cpu.branch(0x03CD85E5)
        machine.cpu.set_reg(13, STACK)
        machine.cpu.set_reg(5, 0x03093D6C)
        machine.cpu.set_reg(4, 103)
        machine.w32(STACK + 4, 0x03CD8687)
        machine.w32(STACK + 12, prestart.CALLER + 2)
        with pytest.raises(Trap): prestart.observe(stream, 0x03CD85E4)
    else:
        with pytest.raises(Trap): setup(machine, stream)
    assert normal_counts(stream) == before
    assert stream.prestart_setups == stream.prestart_cancellations == stream.prestart_releases == 0
    assert stream.prestart_setup is stream.prestart_cancel is None


@pytest.mark.parametrize('damage', ['unreturned', 'sources', 'state', 'owned-clock', 'native-request',
    'driver-owner', 'action-pending', 'deadline', 'normal-count', 'descriptor', 'token-type'])
def test_release_rejects_unowned_early_or_changed_cancellation(prepared, damage):
    machine, _, stream = prepared
    cancellation(machine, stream, returned=damage != 'unreturned')
    sources = release_context(machine, stream)
    if damage == 'sources': sources[1] = (stream.RELEASE_SOURCES[1] + 2, stream.RELEASE[1])
    elif damage == 'state': machine.write(0x03098715, b'\2')
    elif damage == 'owned-clock': machine.write(0x03094FA3, b'\1')
    elif damage == 'native-request': machine.write(0x03098733, b'\0')
    elif damage == 'driver-owner': machine.w32(0x0309870C, 0x03CDD79C)
    elif damage == 'action-pending': machine.write(0x03093DA4, b'\1')
    elif damage == 'deadline': machine.w32(0x03093DAC, 108)
    elif damage == 'normal-count': stream.starts = 1
    elif damage == 'descriptor': stream.pending_descriptor = None
    elif damage == 'token-type': stream.prestart_cancel['request'] = True
    with pytest.raises(Trap): prestart.validate_release(stream, sources)
    assert stream.prestart_cancellations == stream.prestart_releases == 0


@pytest.mark.parametrize('active', [False, True])
def test_reserved_release_survives_native_scratch_reuse_and_validates_archive(prepared, active):
    machine, guard, stream = prepared
    cancellation(machine, stream)
    release_context(machine, stream)
    source_words(machine, guard, stream.RELEASE, stream.RELEASE_SOURCES)
    box = machine.dsp_mailbox
    box.stream_release_completions = box.stream_stop_completions = 1
    guard.stream_release_consumed = 1
    # Original halfword publication remains the source of the saved transfer.
    for i, word in enumerate(stream.RELEASE):
        box.staged[i] = word
    box.write(box.HEADER, 2, len(stream.RELEASE) << 8 | box.sequence)
    if active:
        machine.cpu.branch(0x63C3)
        box.write(box.CONTROL, 2, 0x0101)
    machine.write(0x0309870C, bytes(46))
    machine.write(READER, bytes(16))
    machine.write(MESSAGE, bytes(28))
    assert prestart.validate_state(stream)
    assert prestart.validate_release(stream, {})
    if not active:
        machine.cpu.branch(0x63C3)
        box.write(box.CONTROL, 2, 0x0101)
    box.advance(2)
    assert stream.prestart_releases == 1 and stream.inflight is None
    assert normal_counts(stream)['starts'] == 0


@pytest.mark.parametrize('damage', ['token-request-bool', 'baseline-bool', 'counter-bool', 'active-packet',
    'staged-word', 'header', 'due', 'source', 'reservation', 'missing-token'])
def test_saved_release_rejects_substituted_graph_ownership(prepared, damage):
    machine, guard, stream = prepared
    cancellation(machine, stream)
    release_context(machine, stream)
    machine.dsp_mailbox.stream_release_completions = machine.dsp_mailbox.stream_stop_completions = 1
    guard.stream_release_consumed = 1
    publish(machine, guard, stream.RELEASE, stream.RELEASE_SOURCES)
    if damage == 'token-request-bool': stream.prestart_cancel['request'] = True
    elif damage == 'baseline-bool': stream.prestart_cancel['baseline']['starts'] = False
    elif damage == 'counter-bool': stream.prestart_cancellations = True
    elif damage == 'active-packet': machine.dsp_mailbox.active = (1,)
    elif damage == 'staged-word': machine.dsp_mailbox.staged[0] = 1
    elif damage == 'header': machine.dsp_mailbox.header ^= 0x100
    elif damage == 'due': machine.dsp_mailbox.due += 1
    elif damage == 'source': guard.transmitted_words[0] = (stream.RELEASE_SOURCES[0] + 2, stream.RELEASE[0])
    elif damage == 'reservation': stream.prestart_cancel['reserved'] = False
    elif damage == 'missing-token': stream.prestart_cancel = None
    with pytest.raises(ValueError, match='file prestart ownership'):
        prestart.validate_state(stream)


def test_start_clears_unused_setup_but_cannot_overtake_cancellation(prepared):
    machine, _, stream = prepared
    setup(machine, stream)
    prestart.start_submitted(stream)
    assert stream.prestart_setup is stream.prestart_cancel is None
    # A real START fixture may have no arm witness; this remains a no-op.
    prestart.start_submitted(stream)
    cancellation(machine, stream)
    with pytest.raises(Trap): prestart.start_submitted(stream)


def delivered_release(machine, guard, stream):
    cancellation(machine, stream)
    release_context(machine, stream)
    machine.dsp_mailbox.stream_release_completions = machine.dsp_mailbox.stream_stop_completions = 1
    guard.stream_release_consumed = 1
    publish(machine, guard, stream.RELEASE, stream.RELEASE_SOURCES)
    machine.dsp_mailbox.advance(2)


def cleanup_parameter(machine, stream, *, delegated=False):
    cleanup = stream.prestart_cleanup
    token = stream.prestart_cancel
    machine.cpu.branch(0x03C029E3)
    for r, v in {0: 0, 1: 0xFFFFFFE7, 4: 0x0307EB94, 5: 0x0307EB84,
                 6: 0, 7: 1, 13: 0x03005000, 14: 0x03C0461F}.items():
        machine.cpu.set_reg(r, v)
    machine.w32(0x25D4, 0x19A0)
    machine.write(0x03098714, bytes(2))
    machine.write(0x0307EB9B, b'\10')
    machine.write(0x0307EBA1, b'\0')
    machine.write(0x0307EBA7, bytes(((token['request'] + 1) & 255,)))
    machine.w32(0x03005010, 0x03005100)
    machine.write(0x0300510C, b'\x18\x19')
    machine.write(0x03005110, b'\1')
    observer = machine.factory_fallback.sound_cleanup if delegated else cleanup
    observer.parameter(None, 0x03C029E2, 2, None)
    return cleanup


def cleanup_copy(machine, stream, pointer=0x0307ECE6, *, delegated=False):
    cleanup = cleanup_parameter(machine, stream, delegated=delegated)
    observer = machine.factory_fallback.sound_cleanup if delegated else cleanup
    stack, _ = cleanup.candidate
    machine.cpu.branch(0x57C7)
    for r, v in {4: pointer, 5: 0x0307EF98, 6: 0x0307EF58, 13: stack - 40}.items():
        machine.cpu.set_reg(r, v)
    machine.w32(stack - 36, stack - 8)
    machine.w32(stack - 32, 2)
    machine.w32(stack - 12, 0x03C02A01)
    machine.write(stack - 8, cleanup.PACKET_BYTES)
    machine.write(pointer, cleanup.PACKET_BYTES)
    observer.copied(None, cleanup.COPIED, 2, None)
    machine.cpu.branch(0x03C0461F)
    machine.cpu.set_reg(13, stack)
    machine.cpu.set_reg(0, 0)
    observer.returned(None, cleanup.CANCEL_RETURN, 2, None)
    assert cleanup.candidate is None and cleanup.queued == [pointer]
    tail = pointer + 4 if pointer + 10 < cleanup.QUEUE_END else cleanup.QUEUE_BASE
    machine.write(tail, struct.pack('<3H', *stream.CLEANUP[2:]))
    machine.write(0x0307EBF8, struct.pack('<2H', *stream.CLEANUP[3:]))
    machine.cpu.branch(0x6023)
    return (pointer, pointer + 2, tail, tail + 2, tail + 4)


@pytest.mark.parametrize('request_id', [0, 1, 2, 255])
def test_signed_cleanup_can_prepare_during_release_without_early_completion(prepared, request_id):
    machine, guard, stream = prepared
    machine.write(0x03098733, bytes((request_id,)))
    machine.write(MESSAGE + 27, bytes((request_id,)))
    cancellation(machine, stream)
    release_context(machine, stream)
    publish(machine, guard, stream.RELEASE, stream.RELEASE_SOURCES)
    box = machine.dsp_mailbox
    box.advance(1)
    before, due = normal_counts(stream), box.due
    assert stream.prestart_releases == 0 and box.active == stream.RELEASE
    # The original shared observer must route all three producer boundaries
    # while RELEASE remains active. Its1918 argument is1 even for request2.
    addresses = cleanup_copy(machine, stream, delegated=True)
    cleanup = stream.prestart_cleanup
    assert machine.read(0x03005110, 1) == b'\1'
    assert cleanup.requests == cleanup.enqueued == 1
    assert cleanup.reserved == cleanup.completions == 0
    assert box.active == stream.RELEASE and box.due == due
    assert stream.prestart_cancellations == 1 and stream.prestart_releases == 0
    assert prestart.validate_state(stream)
    with pytest.raises(Trap):
        prestart.validate_cleanup(stream, dict(enumerate(zip(addresses, stream.CLEANUP))))
    with pytest.raises(Trap):
        prestart.start_submitted(stream)
    box.advance(1)
    assert stream.prestart_releases == 1 and cleanup.queued == [addresses[0]]
    publish(machine, guard, stream.CLEANUP, addresses)
    box.advance(2)
    assert cleanup.requests == cleanup.enqueued == cleanup.reserved == cleanup.completions == 1
    assert normal_counts(stream) == before and machine.host_audio.frames_written == 0
    assert box.reply is box.sound_due is None
    prestart.start_submitted(stream)
    assert stream.prestart_cancel is None


@pytest.mark.parametrize('damage', ['unpublished', 'active', 'reservation', 'argument'])
def test_pending_release_cleanup_producer_requires_exact_accepted_owner(prepared, damage):
    machine, guard, stream = prepared
    machine.write(0x03098733, b'\2')
    machine.write(MESSAGE + 27, b'\2')
    cancellation(machine, stream)
    release_context(machine, stream)
    source_words(machine, guard, stream.RELEASE, stream.RELEASE_SOURCES)
    box = machine.dsp_mailbox
    box.staged = dict(enumerate(stream.RELEASE))
    box.write(box.HEADER, 2, len(stream.RELEASE) << 8 | box.sequence)
    if damage != 'unpublished':
        machine.cpu.branch(0x63C3)
        box.write(box.CONTROL, 2, 0x0101)
    cleanup = stream.prestart_cleanup
    original = cleanup.parameter
    cleanup.parameter = lambda *args: None
    cleanup_parameter(machine, stream)
    cleanup.parameter = original
    if damage == 'active': box.active = (0x0437, 1, 0x1CBA, 0)
    elif damage == 'reservation': stream.prestart_cancel['reserved'] = False
    elif damage == 'argument': machine.write(0x03005110, b'\2')
    with pytest.raises(Trap): original(None, 0x03C029E2, 2, None)
    assert cleanup.requests == cleanup.enqueued == cleanup.reserved == cleanup.completions == 0
    assert stream.prestart_releases == 0


@pytest.mark.parametrize('producer_phase', ['parameter', 'copied'])
def test_saved_cleanup_producer_keeps_pending_release_deadline_and_queue(prepared, tmp_path, producer_phase):
    from ot715 import state
    from phoneemu.savestates import load_state, save_state
    machine, guard, stream = prepared
    machine.write(0x03098733, b'\2')
    machine.write(MESSAGE + 27, b'\2')
    cancellation(machine, stream)
    release_context(machine, stream)
    publish(machine, guard, stream.RELEASE, stream.RELEASE_SOURCES)
    machine.dsp_mailbox.advance(1)
    if producer_phase == 'parameter':
        cleanup_parameter(machine, stream, delegated=True)
    else:
        cleanup_copy(machine, stream, delegated=True)
    assert prestart.validate_state(stream)
    path = tmp_path / 'pending-release-cleanup-producer.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.vox_stream if stream is guard.vox_stream else clone.dsp_mailbox.guard.melody_stream
        cleanup, box = restored.prestart_cleanup, clone.dsp_mailbox
        assert prestart.validate_state(restored)
        assert restored.prestart_releases == 0 and box.due - box.ticks == 1
        assert cleanup.requests == 1 and cleanup.enqueued == int(producer_phase == 'copied')
        box.advance(1)
        assert restored.prestart_releases == 1 and cleanup.completions == 0
        assert cleanup.candidate == stream.prestart_cleanup.candidate
        assert cleanup.queued == stream.prestart_cleanup.queued
        assert normal_counts(restored) == normal_counts(stream)
        assert clone.host_audio.frames_written == 0 and box.reply is box.sound_due is None
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('pointer', [0x0307ECE6, 0x0307EF8C])
def test_authentic_prestart_1918_copy_completes_separately_and_unlocks_next_start(prepared, pointer):
    machine, guard, stream = prepared
    delivered_release(machine, guard, stream)
    before = normal_counts(stream)
    with pytest.raises(Trap): prestart.start_submitted(stream)
    addresses = cleanup_copy(machine, stream, pointer)
    cleanup = stream.prestart_cleanup
    assert prestart.owns_cleanup(stream) and prestart.handles_cleanup(stream, stream.CLEANUP)
    assert prestart.validate_cleanup(stream, dict(enumerate(zip(addresses, stream.CLEANUP))))
    publish(machine, guard, stream.CLEANUP, addresses)
    assert cleanup.reserved == 1 and cleanup.completions == 0
    assert prestart.validate_state(stream)
    machine.dsp_mailbox.advance(1)
    assert cleanup.completions == 0
    machine.dsp_mailbox.advance(1)
    assert cleanup.requests == cleanup.enqueued == cleanup.reserved == cleanup.completions == 1
    assert normal_counts(stream) == before and machine.host_audio.frames_written == 0
    assert not prestart.owns_cleanup(stream)
    assert not prestart.handles_cleanup(stream, stream.CLEANUP)
    assert not prestart.validate_state(stream)
    prestart.start_submitted(stream)
    assert stream.prestart_cancel is None
    with pytest.raises(Trap): prestart.receive_cleanup(stream)


@pytest.mark.parametrize('damage', ['task', 'parameter', 'request', 'event', 'format', 'native-request',
    'counter', 'pending-release', 'ordinary-history', 'code'])
def test_prestart_1918_parameter_rejects_other_request_or_native_owner(prepared, damage):
    machine, guard, stream = prepared
    delivered_release(machine, guard, stream)
    # Arrange a parameter boundary but stop before calling its observer.
    cleanup = stream.prestart_cleanup
    original = cleanup.parameter
    cleanup.parameter = lambda *args: None
    cleanup_parameter(machine, stream)
    cleanup.parameter = original
    address = {'task': 0x25D4, 'request': 0x03005110, 'event': 0x0300510C,
        'format': 0x0309872B, 'native-request': 0x03098733,
        'counter': 0x0307EBA7, 'code': 0x03C04574}.get(damage)
    if address is not None: machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    elif damage == 'parameter': machine.cpu.set_reg(1, 0xFFFFFFE6)
    elif damage == 'pending-release': stream.prestart_cancel['released'] = False
    elif damage == 'ordinary-history': stream.starts = 1
    try:
        with pytest.raises(Trap): original(None, 0x03C029E2, 2, None)
    finally:
        if damage == 'code':
            machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    assert cleanup.requests == cleanup.enqueued == cleanup.reserved == cleanup.completions == 0


@pytest.mark.parametrize('damage', ['generation', 'source', 'queue', 'reserved-count', 'request-bool'])
def test_prestart_cleanup_rejects_changed_queue_or_saved_reservation(prepared, damage):
    machine, guard, stream = prepared
    delivered_release(machine, guard, stream)
    addresses = cleanup_copy(machine, stream)
    cleanup = stream.prestart_cleanup
    sources = dict(enumerate(zip(addresses, stream.CLEANUP)))
    if damage == 'generation': cleanup.generation += 1
    elif damage == 'source': sources[3] = (addresses[3] + 2, stream.CLEANUP[3])
    elif damage == 'queue': cleanup.queued = []
    elif damage == 'reserved-count': cleanup.reserved = True
    elif damage == 'request-bool': stream.prestart_cancel['request'] = True
    with pytest.raises(Trap): prestart.validate_cleanup(stream, sources)
    assert cleanup.completions == 0 and normal_counts(stream)['starts'] == 0


def test_saved_cleanup_requires_its_separate_exact_native_mailbox(prepared):
    machine, guard, stream = prepared
    delivered_release(machine, guard, stream)
    addresses = cleanup_copy(machine, stream)
    publish(machine, guard, stream.CLEANUP, addresses)
    assert prestart.validate_state(stream)
    machine.dsp_mailbox.active = stream.RELEASE
    with pytest.raises(ValueError, match='file prestart ownership'):
        prestart.validate_state(stream)


@pytest.mark.parametrize('cleanup_phase', ['unrequested', 'queued', 'active'])
def test_saved_delivered_release_cannot_lose_owner_before_signed_cleanup(prepared, cleanup_phase):
    machine, guard, stream = prepared
    delivered_release(machine, guard, stream)
    if cleanup_phase != 'unrequested':
        addresses = cleanup_copy(machine, stream)
        if cleanup_phase == 'active': publish(machine, guard, stream.CLEANUP, addresses)
    stream.prestart_cancel = None
    with pytest.raises(ValueError, match='file prestart ownership'):
        prestart.validate_state(stream)


def successor_setup(started, retained_clock, *, additional_clock=False):
    from ot715 import file_sound_precontrol
    from test_ot715_file_sound_precontrol import callback, observed, file_clock, cleanup_copy as precontrol_copy, publish as precontrol_publish
    machine, guard, stream = started
    if additional_clock:
        callback(machine, stream)
        file_clock(machine, (1, 1, 1))
        assert file_sound_precontrol.observe(stream, file_sound_precontrol.ENTRY)
    else:
        observed(machine, stream)
    addresses = precontrol_copy(machine, stream)
    precontrol_publish(machine, guard, stream, stream.CLEANUP, addresses)
    machine.dsp_mailbox.advance(2)
    old_allocation = stream.allocation
    assert stream.phase == 'idle' and stream.discarded_before_control == 1
    before = normal_counts(stream)
    if stream is guard.vox_stream:
        vox_request(machine, stream, source=0x90A3A327, repeats=2)
    else:
        melody_request(machine, stream, repeats=2)
    kind = stream.pending_descriptor[5] - 1
    plan = stream.plan(stream.pending_descriptor)
    body = plan.source_body
    amount = min(1024, len(body))
    machine.write(READER, body[:amount])
    machine.write(0x0307EBAC, struct.pack('<IHH', READER, amount, 0))
    allocation = (0x03030000, 0x03030014, 0x03030200)
    machine.w32(0x03098718, allocation[0])
    machine.w32(allocation[0] + 12, allocation[1])
    machine.write(allocation[1], struct.pack('<4HI', 504, 0, 0, 0, allocation[2]))
    scalar, _, _, request_id = struct.unpack('<IHBB', machine.read(0x0309872C, 8))
    message = bytearray(28)
    message[6:16] = bytes.fromhex('1c0014002800092a0000')
    message[16] = kind
    struct.pack_into('<I', message, 20, scalar)
    message[24:28] = bytes((0, 255, 255, request_id))
    machine.write(MESSAGE, message)
    machine.w32(0x03093D6C, MESSAGE)
    machine.write(0x03098714, b'\1\1')
    machine.write(0x03098738, b'\0')
    machine.write(0x03094FA3, (b'\1\0\1' if kind else b'\0\1\1') if retained_clock else b'\0\0\1')
    machine.write(0x0307EB6C, b'\2' if retained_clock else b'\1')
    if additional_clock:
        file_clock(machine, (1, 1, 1))
    machine.write(0x03093DA4, bytes(2))
    machine.write(0x03093DA8, b'\6')
    machine.w32(0x03093DAC, 103)
    machine.w32(0x25D4, 0x1B20)
    with pytest.raises(Trap): stream._ring()
    setup(machine, stream)
    return machine, guard, stream, old_allocation, before


@pytest.mark.parametrize('retained_clock', [False, True])
def test_fresh_setup_bounds_successor_ring_and_keeps_completed_start_allocation(started, retained_clock):
    machine, _, stream, old_allocation, before = successor_setup(started, retained_clock)
    allocation, _ = stream._ring(fresh=True)
    assert stream.prestart_setup['allocation'] == allocation
    assert stream.allocation == old_allocation and normal_counts(stream) == before
    assert not prestart.validate_state(stream)
    if retained_clock:
        old_token = stream.precontrol_cancel
        stream.precontrol_cancel = None
        with pytest.raises(ValueError, match='file prestart ownership'):
            prestart.validate_state(stream)
        stream.precontrol_cancel = old_token
    # Bounds/empty-source checks still apply to the newly observed ring.
    machine.write(allocation[1] + 2, b'\1\0')
    with pytest.raises(ValueError, match='file prestart ownership'):
        prestart.validate_state(stream)


@pytest.mark.parametrize('cleanup_delivered', [False, True])
@pytest.mark.parametrize('address', [0x03CD85E4, 0x03CD86DE])
def test_released_old_file_does_not_claim_reused_successor_callback_stack(prepared, cleanup_delivered, address):
    machine, guard, stream = prepared
    delivered_release(machine, guard, stream)
    if cleanup_delivered:
        publish(machine, guard, stream.CLEANUP, cleanup_copy(machine, stream))
        machine.dsp_mailbox.advance(2)
    before = deepcopy(stream.prestart_cancel), normal_counts(stream)
    machine.cpu.branch(address | 1)
    machine.cpu.set_reg(13, STACK - 8 if address == 0x03CD85E4 else STACK)
    machine.write(0x03098715, b'\3')  # Successor's callback, not the old state1 owner.
    assert not prestart.observe(stream, address)
    assert (deepcopy(stream.prestart_cancel), normal_counts(stream)) == before


@pytest.fixture
def retained_vox_clock_release(guarded):
    return retained_clock_release_boundary(guarded)


def retained_clock_release_boundary(guarded, *, both=False):
    from ot715.factory_resources import VOX_ACTION_CALLBACK_RANGES
    from test_ot715_file_sound_precontrol import file_clock, retire_started, publish as precontrol_publish
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    machine.host_audio.config['enabled'] = False
    guard.sound_endpoint.started = True
    guard.sound_endpoint.acknowledgements = 1
    machine.dsp_mailbox.sound_cleanup_completions = 1
    for address, code in machine.factory_fallback._activation_clock_guards:
        if address < 0x03A00000: machine.write(address, code)
    if both:
        # Actual SEQ START and signed cleanup establish the foreign retired
        # owner before the VOX request. No token/counter is manufactured.
        other = guard.melody_stream
        packet = melody_request(machine, other, repeats=2)
        file_clock(machine, (0, 1, 1))
        precontrol_publish(machine, guard, other, packet, other.START_SOURCES)
        machine.dsp_mailbox.advance(2)
        retire_started(machine, guard, other)
    stream = guard.vox_stream
    packet = vox_request(machine, stream, source=0x90A3A326, repeats=2)
    if both:
        file_clock(machine, (1, 1, 1))
    precontrol_publish(machine, guard, stream, packet, stream.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    successor_setup((machine, guard, stream), True, additional_clock=both)
    cancel_setup(machine, stream)
    release_context(machine, stream)
    # Native CC193C clears its flag before C024AA reads the class mapping;
    # original instructions subsequently decrement the still-held counter.
    machine.write(0x03094FA3, b'\0\1\1' if both else b'\0\0\1')
    machine.frame_timer.service_snapshot_open = True
    machine.write(0x03080906, b'\4\0')
    for start, end, delta in VOX_ACTION_CALLBACK_RANGES:
        if start < 0x03000000: machine.write(start, machine.firmware.data[start + delta:end + delta])
    sp = 0x03006000
    for offset, value in {4: 0x03CC1955, 12: 0x03CD8E7D, 36: 0x03CD84F9,
                          44: 0xCB7F, 92: 0x632B, 124: 0x640D}.items():
        machine.w32(sp + offset, value)
    machine.cpu.branch(0x03C024AB)
    for reg, value in {0: 5, 1: 0x030E33A2, 13: sp, 14: 0x16CEF}.items():
        machine.cpu.set_reg(reg, value)
    # Isolate the observed original resource getter boundary, without mocking
    # calibration/clock admission or changing any playback success status.
    machine.factory_fallback.sound_resources.active.update((0, 2, 0x0C))
    return machine, stream


@pytest.mark.parametrize('damage', [None, 'missing-owner', 'forged-generation', 'uncompleted', 'counter'])
def test_actual_retained_vox_client_keeps_only_proved_foreign_seq_clock(guarded, damage):
    from ot715 import file_sound_precontrol
    machine, stream = retained_clock_release_boundary(guarded, both=True)
    other = stream.guard.melody_stream
    assert file_sound_precontrol.validate_state(other)
    assert stream.prestart_cancel is not None and other.discarded_before_control == 1
    if damage == 'missing-owner': other.precontrol_cancel = None
    elif damage == 'forged-generation': other.precontrol_cancel['generation'] -= 1
    elif damage == 'uncompleted': other.precontrol_cancel['completed'] = False
    elif damage == 'counter': machine.write(0x0307EB6C, b'\2')
    before = normal_counts(stream), machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    if damage is None:
        assert prestart.owns_retained_clock_release(stream)
        machine.factory_fallback._vox_clock_client(False)
    else:
        with pytest.raises((Trap, ValueError)):
            machine.factory_fallback._vox_clock_client(False)
    assert before == (normal_counts(stream), machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    assert stream.starts == stream.discarded_before_control == stream.cleanup.completions == 1
    assert other.starts == other.discarded_before_control == other.cleanup.completions == 1
    assert stream.controls == stream.data_frames == stream.stops == stream.releases == 0


def test_actual_factory_guard_admits_only_retained_vox_client_decrement(retained_vox_clock_release):
    machine, stream = retained_vox_clock_release
    before = normal_counts(stream), machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), deepcopy(stream.prestart_cancel)
    assert prestart.owns_retained_clock_release(stream)
    machine.factory_fallback._vox_clock_client(False)
    assert before == (normal_counts(stream), machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), deepcopy(stream.prestart_cancel))
    assert stream.starts == stream.discarded_before_control == stream.cleanup.completions == 1
    assert stream.controls == stream.stops == stream.releases == stream.data_frames == 0
    assert stream.prestart_cancellations == stream.prestart_releases == 0


@pytest.mark.parametrize('damage', ['old-owner', 'current-owner', 'returned', 'reserved', 'counter',
    'flag', 'request', 'deadline', 'driver', 'source-return', 'callback-chain', 'snapshot'])
def test_factory_guard_rejects_forged_retained_clock_release(retained_vox_clock_release, damage):
    machine, stream = retained_vox_clock_release
    if damage == 'old-owner': stream.precontrol_cancel = None
    elif damage == 'current-owner': stream.prestart_cancel = None
    elif damage == 'returned': stream.prestart_cancel['returned'] = False
    elif damage == 'reserved': stream.prestart_cancel['reserved'] = True
    elif damage == 'counter': machine.write(0x0307EB6C, b'\1')
    elif damage == 'flag': machine.write(0x03094FA3, b'\1')
    elif damage == 'request': machine.write(0x03098733, b'\x12')
    elif damage == 'deadline': machine.w32(0x03093DAC, 108)
    elif damage == 'driver': machine.w32(0x0309870C, 0x03CDD79C)
    elif damage == 'source-return': machine.w32(0x0300600C, 0x03CD8E7F)
    elif damage == 'callback-chain': machine.w32(0x03006024, 0x03CD84FB)
    elif damage == 'snapshot': machine.frame_timer.service_snapshot_open = False
    before = normal_counts(stream), machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    with pytest.raises((Trap, ValueError)):
        machine.factory_fallback._vox_clock_client(False)
    assert before == (normal_counts(stream), machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))


@pytest.mark.parametrize('native_repeat', [2, 1, 0])
def test_setup_binds_observed_repeat_progress_and_rejects_later_substitution(prepared, native_repeat):
    machine, _, stream = prepared
    machine.write(0x0307EBE3, bytes((native_repeat,)))
    setup(machine, stream)
    assert stream.prestart_setup['native_descriptor'][7] == native_repeat
    machine.write(0x0307EBE3, bytes((3 - native_repeat,)))
    with pytest.raises(ValueError, match='file prestart ownership'):
        prestart.validate_state(stream)


@pytest.mark.parametrize('native_repeat', [3, 255])
def test_setup_rejects_repeat_outside_requested_pass_count(prepared, native_repeat):
    machine, _, stream = prepared
    machine.write(0x0307EBE3, bytes((native_repeat,)))
    with pytest.raises(Trap): setup(machine, stream)
    assert stream.prestart_setups == 0 and stream.prestart_setup is None


def test_setup_retains_callback_unused_native_bytes_without_zero_substitution(prepared):
    machine, _, stream = prepared
    machine.write(MESSAGE + 17, b'\x3f\0\x7f')
    setup(machine, stream)
    assert stream.prestart_setup['body'][11:14] == b'\x3f\0\x7f'
    assert not prestart.validate_state(stream)


@pytest.mark.parametrize('cleanup_queued', [False, True])
def test_next_setup_cannot_replace_released_owner_before_signed_cleanup(prepared, cleanup_queued):
    machine, guard, stream = prepared
    delivered_release(machine, guard, stream)
    if cleanup_queued:
        cleanup_copy(machine, stream)
    token = deepcopy(stream.prestart_cancel)
    stream.pending_descriptor = token['descriptor']
    machine.w32(0x25D4, 0x1B20)
    machine.write(0x03098714, b'\1\1')
    machine.write(0x03093DA4, bytes(2))
    machine.w32(0x03093DAC, 103)
    with pytest.raises(Trap): setup(machine, stream)
    assert stream.prestart_cancel == token and stream.prestart_setups == 1


@pytest.mark.parametrize('packet_kind', ['release', 'cleanup'])
@pytest.mark.parametrize('state', ['staged', 'active'])
@pytest.mark.parametrize('damage', ['bool-word', 'list', 'negative-word', 'oversized-word'])
def test_saved_file_transfer_rejects_wrong_word_types(prepared, packet_kind, state, damage):
    machine, guard, stream = prepared
    if packet_kind == 'release':
        cancellation(machine, stream)
        release_context(machine, stream)
        packet, addresses = stream.RELEASE, stream.RELEASE_SOURCES
    else:
        delivered_release(machine, guard, stream)
        packet, addresses = stream.CLEANUP, cleanup_copy(machine, stream)
    source_words(machine, guard, packet, addresses)
    box = machine.dsp_mailbox
    box.staged = dict(enumerate(packet))
    box.write(box.HEADER, 2, len(packet) << 8 | box.sequence)
    if state == 'active':
        machine.cpu.branch(0x63C3)
        box.write(box.CONTROL, 2, 0x0102 if packet_kind == 'cleanup' else 0x0101)
    assert prestart.validate_state(stream)
    damaged = list(packet)
    index = 1 if packet_kind == 'release' else 4
    damaged[index] = {'bool-word': bool(packet[index]), 'negative-word': -1,
        'oversized-word': 0x10000, 'list': packet[index]}[damage]
    setattr(box, 'packet' if state == 'staged' else 'active', damaged if damage == 'list' else tuple(damaged))
    with pytest.raises(ValueError, match='file prestart ownership'):
        prestart.validate_state(stream)


@pytest.mark.parametrize('packet_kind', ['release', 'cleanup'])
@pytest.mark.parametrize('damage', ['sound-reply', 'reply-reads', 'reply-reads-type'])
def test_saved_file_transfer_rejects_unrelated_rx(prepared, packet_kind, damage):
    machine, guard, stream = prepared
    if packet_kind == 'release':
        cancellation(machine, stream)
        release_context(machine, stream)
        packet, addresses = stream.RELEASE, stream.RELEASE_SOURCES
    else:
        delivered_release(machine, guard, stream)
        packet, addresses = stream.CLEANUP, cleanup_copy(machine, stream)
    publish(machine, guard, packet, addresses)
    assert prestart.validate_state(stream)
    box = machine.dsp_mailbox
    if damage == 'sound-reply': box.sound_reply = (0x02B7, 17)
    elif damage == 'reply-reads': box.reply_reads = {0}
    else: box.reply_reads = []
    with pytest.raises(ValueError, match='file prestart ownership'):
        prestart.validate_state(stream)


def test_normal_cleanup_after_prestart_and_real_start_keeps_ordinary_owner(prepared, monkeypatch):
    from test_ot715_vox_stream import terminal as vox_terminal, native_action, transaction as vox_transaction
    from test_ot715_melody_stream import terminal as melody_terminal, stop_release, queue_cleanup
    machine, guard, stream = prepared
    delivered_release(machine, guard, stream)
    addresses = cleanup_copy(machine, stream)
    publish(machine, guard, stream.CLEANUP, addresses)
    machine.dsp_mailbox.advance(2)
    assert stream.prestart_cleanup.completed_pointer is None
    if stream is guard.vox_stream:
        vox_terminal(machine, stream)
        native_action(machine, 8, 6, 3)
        machine.write(0x03098738, b'\0')
        vox_transaction(stream, stream.STOP, stream.CONTROL_SOURCES)
        native_action(machine, 0, 6, 0, released=True)
        machine.write(0x0309870C, bytes(8))
        vox_transaction(stream, stream.RELEASE, stream.RELEASE_SOURCES)
    else:
        monkeypatch.setattr(stream, '_render', lambda **kwargs: None)
        last = melody_terminal(machine, stream)
        stream.ack(last)
        stop_release(machine, stream)
    assert stream.prestart_cancel is None and stream.starts == 1
    addresses = queue_cleanup(machine, stream)
    assert not prestart.handles_cleanup(stream, stream.CLEANUP)
    publish(machine, guard, stream.CLEANUP, addresses)
    assert not prestart.validate_state(stream)
    stream.validate_state()
    machine.dsp_mailbox.advance(2)
    assert stream.cleanup.completions == 1 and stream.prestart_cleanup.completions == 1
    assert stream.phase == 'idle' and stream.inflight is None
    assert stream.prestart_cancellations == stream.prestart_releases == 1


@pytest.mark.parametrize('cache', ['empty', 'forged'])
def test_saved_prestart_cleanup_rebuilds_expected_code_from_external_image(prepared, tmp_path, cache):
    from ot715 import state
    from phoneemu.savestates import load_state, save_state
    machine, guard, stream = prepared
    setup(machine, stream)
    cleanup = stream.prestart_cleanup
    expected = list(cleanup.code)
    cleanup.code = [] if cache == 'empty' else [(address, b'\0' * len(code)) for address, code in expected]
    path = tmp_path / 'retained-file-setup.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.vox_stream if stream is guard.vox_stream else clone.dsp_mailbox.guard.melody_stream
        assert restored.prestart_cleanup.code == expected
        assert restored.prestart_cleanup.stream is restored and restored.prestart_cleanup.machine is clone
        assert restored.prestart_setup == stream.prestart_setup
    finally:
        state.dispose(clone)


def test_saved_prestart_cleanup_cannot_make_changed_native_code_authentic(prepared, tmp_path):
    from phoneemu.savestates import load_state, save_state
    machine, _, stream = prepared
    setup(machine, stream)
    cleanup = stream.prestart_cleanup
    address, code = next((address, code) for address, code in cleanup.code if address < 0x03000000)
    changed = bytes((code[0] ^ 1,)) + code[1:]
    machine.write(address, changed)
    cleanup.code = [(pointer, changed if pointer == address else original) for pointer, original in cleanup.code]
    path = tmp_path / 'forged-native-code.ppst'
    save_state(machine, path)
    before = machine.cpu.snapshot(), machine.time, machine.dsp_mailbox.snapshot(), machine.host_audio.frames_written
    try:
        with pytest.raises((Trap, ValueError), match='code changed|ownership is malformed'):
            load_state(machine, path)
        assert (machine.cpu.snapshot(), machine.time, machine.dsp_mailbox.snapshot(), machine.host_audio.frames_written) == before
    finally:
        machine.write(address, code)


def test_unused_prestart_guard_does_not_add_queue_code_proof_to_other_archive_paths(prepared):
    machine, _, stream = prepared
    address, code = next((address, code) for address, code in stream.prestart_cleanup.code if address < 0x03000000)
    machine.write(address, bytes((code[0] ^ 1,)) + code[1:])
    try:
        assert not prestart.validate_state(stream)
    finally:
        machine.write(address, code)


@pytest.mark.parametrize('packet_kind', ['release', 'cleanup'])
@pytest.mark.parametrize('active', [False, True])
def test_saved_owned_transfer_keeps_scratch_independent_native_deadline(prepared, tmp_path, packet_kind, active):
    from ot715 import state
    from phoneemu.savestates import load_state, save_state
    machine, guard, stream = prepared
    if packet_kind == 'release':
        cancellation(machine, stream)
        release_context(machine, stream)
        packet, addresses = stream.RELEASE, stream.RELEASE_SOURCES
    else:
        delivered_release(machine, guard, stream)
        packet, addresses = stream.CLEANUP, cleanup_copy(machine, stream)
    source_words(machine, guard, packet, addresses)
    box = machine.dsp_mailbox
    box.staged = dict(enumerate(packet))
    box.write(box.HEADER, 2, len(packet) << 8 | box.sequence)
    if active:
        machine.cpu.branch(0x63C3)
        box.write(box.CONTROL, 2, 0x0102 if packet_kind == 'cleanup' else 0x0101)
        box.advance(1)
    # The reservation now owns transport history. Native driver/body scratch
    # may be reused; no host or decoder substitution supplies the transfer.
    machine.write(0x0309870C, bytes(46))
    machine.write(READER, bytes(16))
    machine.write(MESSAGE, bytes(28))
    path = tmp_path / 'owned-file-transfer.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.vox_stream if stream is guard.vox_stream else clone.dsp_mailbox.guard.melody_stream
        restored_box = clone.dsp_mailbox
        assert restored.inflight == packet and not restored.delivered
        assert prestart.validate_state(restored)
        assert restored_box.ticks == box.ticks and restored_box.due == box.due
        if not active:
            clone.cpu.branch(0x63C3)
            restored_box.write(restored_box.CONTROL, 2, 0x0102 if packet_kind == 'cleanup' else 0x0101)
        remaining = restored_box.due - restored_box.ticks
        assert remaining == (1 if active else 2)
        count = restored.prestart_releases if packet_kind == 'release' else restored.prestart_cleanup.completions
        restored_box.advance(remaining - 1)
        assert (restored.prestart_releases if packet_kind == 'release' else restored.prestart_cleanup.completions) == count
        restored_box.advance(1)
        assert (restored.prestart_releases if packet_kind == 'release' else restored.prestart_cleanup.completions) == count + 1
        assert restored.inflight is None and restored_box.active is restored_box.due is None
        assert normal_counts(restored) == normal_counts(stream)
        assert restored_box.reply is restored_box.sound_due is None
        assert clone.host_audio.frames_written == 0
        restored_box.advance(2)
        assert (restored.prestart_releases if packet_kind == 'release' else restored.prestart_cleanup.completions) == count + 1
    finally:
        state.dispose(clone)


def test_original_state1_dispatch_queues_release_without_start_stop_or_clock_request(prepared):
    machine, guard, stream = prepared
    # Reset the supplied driver parameters, then execute its initial setup and
    # state1 cancellation rather than hand-selecting a resulting branch.
    machine.write(0x03093DA4, bytes(2))
    machine.write(0x03093E0B, b'\0')
    machine.write(0x03093E0C, bytes(32))
    hooks = []
    def service(uc, address, size, data):
        machine.cpu.return_call(100 if address == 0x03C3B190 else 0)
    def stop(uc, address, size, data):
        machine.pending = ('stop', 'original file callback returned')
        uc.emu_stop()
    for address in (0x03CC0F1C, 0x03CDB0FC, 0x03C3B190, 0x03CDB0DC, 0x03CDBA1C):
        hooks.append(machine._code_hook(service, address))
    hooks.append(machine._code_hook(stop, 0x03CB515A))
    try:
        machine.cpu.set_reg(13, STACK + 0x10)
        machine.cpu.set_reg(14, prestart.CALLER)
        machine.cpu.set_reg(5, 0x03093D6C)
        machine.cpu.branch(0x03CD8625)
        assert machine.run(1, quantum=1000) == 'original file callback returned'
        assert stream.prestart_setup is not None
        machine.cpu.set_reg(13, STACK + 0x10)
        machine.cpu.set_reg(5, 0x03093D6C)
        machine.cpu.branch(0x03CB5155)
        assert machine.run(1, quantum=1000) == 'original file callback returned'
        assert stream.prestart_cancel['armed'] and stream.prestart_cancel['returned']
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    machine.write(0x03093E78, b'\0')
    machine.write(0x03093E7C, bytes(32))
    execute_original(machine, 0x146E2, 0x1471A)
    machine.write(0x03093DA4, b'\0')
    def notify(uc, address, size, data): machine.cpu.return_call(0)
    hooks = [machine._code_hook(notify, address) for address in (0x03CDBA1C, 0x03CDBA4C)]
    try:
        execute_original(machine, 0x03CD8CD8, 0x14676)
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
    assert machine.read(0x03093FA4, 8) == struct.pack('<4H', *stream.RELEASE)
    assert machine.read(0x0309813C, 2) == b'\1\4'
    assert machine.factory_fallback.clock_client_lookups == 0
    assert normal_counts(stream)['starts'] == normal_counts(stream)['stops'] == 0
