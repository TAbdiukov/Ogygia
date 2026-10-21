"""Original VOX framing/ownership ABI; these fixtures are not a fresh boot.

The external image supplies every resource and instruction. RAM arrangements
isolate publication boundaries and never change a running Games admission gate.
No codec, PCM, DSP readiness, acknowledgement or completion RX is substituted.
"""
import struct

import pytest

from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import action
from test_ot715_dsp_stream_guard import execute_original


ALLOCATION = (0x0300A7A0, 0x0300A7B4, 0x03013908)


@pytest.fixture
def vox(guarded):
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    machine.host_audio.config['enabled'] = False
    # Original activation map/callers are scatterloaded at reset. The fixture
    # supplies those exact bytes without claiming a reset or active client.
    for address, original in machine.factory_fallback._activation_clock_guards:
        if address < 0x03A00000:
            machine.write(address, original)
    return machine, guard.vox_stream


def sources(packet, addresses):
    return dict(enumerate(zip(addresses, packet)))


def native_action(machine, state, action_id, delay, *, released=False):
    action(machine, state, action_id, delay, released=released)
    machine.write(0x03094FA3, b'\0\0\1' if released else b'\1\0\1')
    machine.write(0x0309872B, b'\1')


def start(machine, stream, *, source=0x90A6A600, origin=0, repeats=1):
    descriptor = struct.pack('<IBBBBHBB', source, 1, 2, 0, repeats, 0xFFFF, 1, 0)
    machine.write(0x0307EBDC, descriptor)
    machine.cpu.branch(0x03C04229)
    machine.cpu.set_reg(5, 0x0307EB84)
    machine.cpu.set_reg(6, 0x0307EBE8)
    stream.observe_request(machine.uc, 0x03C04228, 2, None)
    machine.w32(0x0307EBD0, 5208)  # Retained opaque native scalar, not codec timing.
    machine.write(0x0309872C, struct.pack('<IHBB', 5208, 0xFFFF, 0, 17))
    machine.write(0x0307EBE1, b'\2')
    machine.write(0x0307EBA5, b'\0')
    native_action(machine, 2, 6, 3)
    control, ring, buffer = ALLOCATION
    machine.w32(0x03098718, control)
    machine.w32(control+12, ring)
    machine.write(ring, struct.pack('<4HI', 504, 0, origin, origin, buffer))
    machine.cpu.branch(0x6023)
    return stream.START


def transaction(stream, packet, addresses):
    stream.submitted(packet, sources(packet, addresses))
    result = stream.receive(packet)
    stream.completed(packet)
    return result


def active(machine, stream, **kwargs):
    assert transaction(stream, start(machine, stream, **kwargs), stream.START_SOURCES) is None
    native_action(machine, 3, 7, machine.read(0x03CDD80F, 1)[0])
    machine.write(0x03098738, b'\1')
    assert transaction(stream, stream.CONTROL, stream.CONTROL_SOURCES) is None
    return stream.plan()


def data(machine, stream):
    plan, offset = stream.plan(), len(stream.payload)
    frame = plan.transport_data[offset:offset+18]
    assert len(frame) == 18
    original = b'\x90\x09'+frame[2:]
    control, ring, buffer = ALLOCATION
    for i, byte in enumerate(original):
        machine.write(buffer+(stream.read_cursor+i) % 504, bytes((byte,)))
    cursor = (stream.read_cursor+18) % 504
    machine.write(ring, struct.pack('<4HI', 504, 0, cursor, cursor, buffer))
    if offset+18 == len(plan.transport_data):
        machine.w32(0x0307EBC8, len(plan.source_body))
        machine.w32(0x0307EBCC, len(plan.source_body))
        machine.write(0x0307EBE3, b'\0')
        machine.write(0x03098736, b'\1')
    return struct.unpack('<9H', frame)


def terminal(machine, stream, **kwargs):
    plan = active(machine, stream, **kwargs)
    while len(stream.payload) < len(plan.transport_data):
        assert transaction(stream, data(machine, stream), stream.DATA_SOURCES) is None
    return plan


def test_complete_transport_preserves_payload_and_never_creates_dsp_rx(vox):
    machine, stream = vox
    plan = terminal(machine, stream, source=0x90A6A60E, origin=498)
    assert stream.payload == plan.transport_data
    assert stream.data_frames == 57 and stream.eof
    assert machine.dsp_mailbox.reply is machine.dsp_mailbox.sound_due is None
    assert machine.host_audio.frames_written == 0
    assert stream.snapshot()['codec'] == plan.codec
    native_action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    assert transaction(stream, stream.STOP, stream.CONTROL_SOURCES) is None
    native_action(machine, 0, 6, 0, released=True)
    machine.write(0x0309870C, bytes(8))
    assert transaction(stream, stream.RELEASE, stream.RELEASE_SOURCES) is None
    assert stream.phase == 'released' and stream.stops == stream.releases == 1


def test_original_four_word_start_has_one_delayed_transaction(vox):
    from test_ot715_key_sound_stream import publish
    machine, stream = vox
    packet = start(machine, stream, source=0x90A6A60E)
    guard, box = stream.guard, machine.dsp_mailbox
    publish(machine, guard, packet, stream.START_SOURCES)
    assert stream.starts == 0 and stream.phase == 'idle'
    box.advance(box.reply_ticks)
    assert stream.starts == 1 and stream.phase == 'started'
    assert box.reply is box.sound_due is None and box.replies == 0
    native_action(machine, 3, 7, machine.read(0x03CDD80F, 1)[0])
    machine.write(0x03098738, b'\1')
    publish(machine, guard, stream.CONTROL, stream.CONTROL_SOURCES)
    box.advance(box.reply_ticks)
    publish(machine, guard, data(machine, stream), stream.DATA_SOURCES)
    box.advance(box.reply_ticks)
    assert stream.data_frames == 1 and stream.payload == stream.plan().transport_data[:18]
    assert box.published == box.completed == 3 and box.replies == box.acknowledgements == 0


@pytest.mark.parametrize('damage', ['owner', 'source', 'selector', 'activation'])
def test_four_word_start_requires_original_pending_owner_and_publication(vox, damage):
    machine, stream = vox
    prefix = start(machine, stream)[:4]
    provenance = sources(prefix, stream.START_SOURCES[:4])
    if damage == 'owner':
        stream.pending_descriptor = None
    elif damage == 'source':
        provenance[1] = (stream.START_SOURCES[1]+2, prefix[1])
    elif damage == 'selector':
        machine.write(0x0309872B, b'\0')
    elif damage == 'activation':
        machine.write(0x03094FA3, b'\0\1\1')
    with pytest.raises(Trap):
        stream.submitted(prefix, provenance)
    assert stream.starts == 0 and stream.inflight is None


@pytest.mark.parametrize('packet', [(0x04F5, 5208, 17 << 8, 255),
                                  (0x0437, 1, 0x1CBA, 0, 0x04F5, 5208, 17 << 8, 255)])
def test_rejects_unproved_seq_configuration_and_merged_start(vox, packet):
    machine, stream = vox
    start(machine, stream)
    assert not stream.handles(packet)
    with pytest.raises(Trap, match='unsupported packet'):
        stream.submitted(packet, sources(packet, range(len(packet))))
    assert stream.starts == 0 and stream.inflight is None


@pytest.mark.parametrize('mutation', ['payload', 'count', 'selector', 'flag', 'source', 'cursor', 'ring-byte'])
def test_rejects_unowned_or_changed_native_frame(vox, mutation):
    machine, stream = vox
    active(machine, stream)
    packet = list(data(machine, stream))
    words = sources(packet, stream.DATA_SOURCES)
    if mutation == 'source':
        words[4] = (words[4][0]+2, words[4][1])
    elif mutation == 'cursor':
        machine.write(ALLOCATION[1]+4, struct.pack('<H', 19))
    elif mutation == 'ring-byte':
        machine.write(ALLOCATION[2]+3, b'\xff')
    else:
        index = {'payload': 3, 'count': 0, 'selector': 8, 'flag': 8}[mutation]
        packet[index] ^= {'payload': 1, 'count': 0x100, 'selector': 0x600, 'flag': 0x4000}[mutation]
        words = sources(packet, stream.DATA_SOURCES)
    with pytest.raises(Trap):
        stream.submitted(packet, words)
    assert stream.payload == b'' and stream.inflight is None


def test_rejects_early_stop_and_release_without_completion(vox):
    machine, stream = vox
    active(machine, stream)
    native_action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    with pytest.raises(Trap, match='EOF or owned cancellation'):
        stream.submitted(stream.STOP, sources(stream.STOP, stream.CONTROL_SOURCES))
    with pytest.raises(Trap, match='completed STOP'):
        stream.submitted(stream.RELEASE, sources(stream.RELEASE, stream.RELEASE_SOURCES))


@pytest.mark.parametrize('field', [0x0307EBC8, 0x0307EBCC, 0x0307EBE3, 0x03098736])
def test_final_frame_requires_native_file_extent_and_eof(vox, field):
    machine, stream = vox
    plan = active(machine, stream)
    while len(stream.payload)+18 < len(plan.transport_data):
        transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    packet = data(machine, stream)
    machine.write(field, bytes((machine.read(field, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='native file EOF'):
        stream.submitted(packet, sources(packet, stream.DATA_SOURCES))
    assert not stream.eof


@pytest.mark.parametrize('frame_index', [0, 11])
def test_original_stream1_producer_rewrites_command_and_preserves_frame(vox, frame_index):
    machine, stream = vox
    active(machine, stream, source=0x90A6A60E)
    frame = stream.plan().source_body[frame_index*18:(frame_index+1)*18]
    _, ring, buffer = ALLOCATION
    machine.write(buffer, frame)
    machine.write(ring, struct.pack('<4HI', 504, 18, 0, 18, buffer))
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    machine.write(ALLOCATION[0], bytes(12))
    execute_original(machine, 0x03CD89E4)
    assert machine.read(0x03097982, 18) == b'\x3c\x09'+frame[2:]
    assert struct.unpack('<4H', machine.read(ring, 8)) == (504, 0, 18, 18)
    assert machine.read(0x0309813C, 2) == b'\1\11'


def test_original_stream1_eof_selects_stop_action_without_b5_or_b7(vox):
    machine, stream = vox
    terminal(machine, stream)
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    # Stop before the original frame-queue API call. This component fixture
    # has no created frame task; it proves native branch selection, without
    # substituting a scheduler result. Fresh firmware proves its continuation.
    execute_original(machine, 0x03CD8FAE, 0x03CD902A)
    assert machine.cpu.reg(0) == 6
    assert machine.cpu.reg(1) == machine.cpu.reg(13)
    # Separately execute the original control producer with its feeder flag
    # cleared, isolating its selector1 STOP encoding from frame scheduling.
    machine.write(0x03098738, b'\0')
    execute_original(machine, 0x1466A, 0x14676)
    execute_original(machine, 0x03CD89BC)
    assert machine.read(0x0309797E, 4) == struct.pack('<2H', *stream.STOP)
    assert machine.read(0x0309813C, 2) == b'\1\2'
    assert machine.dsp_mailbox.reply is machine.dsp_mailbox.sound_due is None
    assert machine.dsp_mailbox.replies == machine.dsp_mailbox.acknowledgements == 0


@pytest.mark.parametrize('mutation,stop', [('eof', 0x03CD907C), ('selector', 0x03CD907C),
                                         ('remaining', 0x03CD904E)])
def test_original_eof_branch_does_not_admit_missing_prerequisite(vox, mutation, stop):
    machine, stream = vox
    terminal(machine, stream)
    if mutation == 'eof':
        machine.write(0x03098736, b'\0')
    elif mutation == 'selector':
        machine.write(0x0309872B, b'\0')
    else:
        machine.write(ALLOCATION[1], struct.pack('<4HI', 504, 2, stream.read_cursor,
                      (stream.read_cursor+2) % 504, ALLOCATION[2]))
    execute_original(machine, 0x03CD8FAE, stop)
    assert machine.read(0x03098715, 1) == b'\3'
    assert machine.dsp_mailbox.replies == 0


def cancellation(machine, stream):
    machine.cpu.branch(0x03CD86AB)
    machine.cpu.set_reg(14, 0x03CB515B)
    for register, value in zip((0, 1, 4, 5), (3, 0x03098714, 0x03098734, 0)):
        machine.cpu.set_reg(register, value)
    machine.cpu.set_reg(13, 0x03001000)
    machine.w32(0x25D4, 0x1B20)
    machine.w32(0x03001004, 0x03093D6C)
    machine.w32(0x0300100C, 0x03CB515B)
    machine.w32(0x03093D74, 0x03CD8689)
    stream.cancel_started(machine.uc, 0x03CD86AA, 2, None)


def test_owned_native_cancel_stops_only_vox_host_channel(vox, monkeypatch):
    machine, stream = vox
    active(machine, stream)
    cancellation(machine, stream)
    calls = []
    monkeypatch.setattr(machine.host_audio, 'stop', lambda channel: calls.append(channel))
    native_action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    machine.cpu.branch(0x6023)
    transaction(stream, stream.STOP, stream.CONTROL_SOURCES)
    assert calls == ['ot715-vox'] and stream.cancelled == 1
    assert machine.dsp_mailbox.sound_due is None


def test_cancel_can_retain_exact_owned_unpublished_data_transfer(vox):
    machine, stream = vox
    active(machine, stream)
    packet = data(machine, stream)
    stream.submitted(packet, sources(packet, stream.DATA_SOURCES))
    box = machine.dsp_mailbox
    box.active, box.due = packet, box.ticks+box.reply_ticks
    cancellation(machine, stream)
    assert stream.cancel_candidate == (1, 17)
    assert stream.receive(packet) is None
    stream.completed(packet)
    native_action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    machine.cpu.branch(0x6023)
    transaction(stream, stream.STOP, stream.CONTROL_SOURCES)
    assert stream.cancelled == 1


def test_reserved_authorization_survives_queue_reuse_but_cannot_replay(vox):
    machine, stream = vox
    active(machine, stream)
    packet = data(machine, stream)
    stream.submitted(packet, sources(packet, stream.DATA_SOURCES))
    machine.write(0x03097982, bytes(18))
    assert stream.validate(packet, {})
    with pytest.raises(Trap, match='already owned'):
        stream.submitted(packet, {})
    stream.receive(packet)
    with pytest.raises(Trap, match='retained native transfer'):
        stream.receive(packet)
    stream.completed(packet)
    with pytest.raises(Trap):
        stream.submitted(packet, sources(packet, stream.DATA_SOURCES))


def test_partial_transport_save_load_preserves_owned_frame_prefix(vox, tmp_path):
    from ot715 import state
    from phoneemu.savestates import save_state, load_state

    machine, stream = vox
    active(machine, stream, origin=498)
    transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    expected = stream.snapshot(), stream.payload, stream.plan()
    path = tmp_path / 'partial-native-vox.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.vox_stream
        assert restored.machine is clone and restored.guard is clone.dsp_mailbox.guard
        assert (restored.snapshot(), restored.payload, restored.plan()) == expected
        assert restored._decoder is None
        assert restored.read_cursor == 12
        transaction(restored, data(clone, restored), restored.DATA_SOURCES)
        assert restored._decoder.decoded_frames == 2
        assert restored.payload == restored.plan().transport_data[:36]
        assert restored.read_cursor == 30
        assert clone.dsp_mailbox.reply is clone.dsp_mailbox.sound_due is None
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('field,value', [('payload', b'\x00'*18), ('request_id', 256),
                                      ('eof', True), ('read_cursor', 99), ('starts', -1),
                                      ('starts', '1')])
def test_restored_transport_rejects_tampered_ownership(vox, field, value):
    machine, stream = vox
    active(machine, stream)
    transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    setattr(stream, field, value)
    with pytest.raises(ValueError, match='ownership is malformed'):
        stream.validate_state()


def test_factory_vox_clock_configuration_has_distinct_identity(vox):
    from ot715.factory_resources import CLOCK_VOX_CLIENT_POLICY
    from ot715.state import configuration
    machine, _ = vox
    assert configuration(machine)['factory_vox_clock_policy'] == CLOCK_VOX_CLIENT_POLICY


def test_dispose_unregisters_only_the_retired_vox_observer(vox, tmp_path):
    from ot715 import state
    from phoneemu.savestates import save_state, load_state
    machine, stream = vox
    path = tmp_path/'idle-vox.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    retired = clone.dsp_mailbox.guard.vox_stream
    assert retired.hooks and stream.hooks
    state.dispose(clone)
    assert retired.hooks == [] and clone.host_audio.closed
    assert stream.hooks and not machine.host_audio.closed


@pytest.fixture
def decoded_vox(vox, monkeypatch):
    from ot715.vox_codec import _load_library
    try:
        _load_library()
    except OSError as error:
        pytest.skip(str(error))
    machine, stream = vox
    emitted = []

    def append(pcm, sample_rate, *, channel, transition_ms=0):
        emitted.append((pcm, sample_rate, channel, transition_ms))
        return True

    monkeypatch.setattr(machine.host_audio, 'firmware_pcm_append', append)
    return machine, stream, emitted


def test_only_accepted_frames_are_decoded_and_appended_in_order(decoded_vox):
    from ot715.vox_codec import decode
    machine, stream, emitted = decoded_vox
    plan = active(machine, stream, source=0x90A6A60E)
    assert emitted == []
    packet = data(machine, stream)
    stream.submitted(packet, sources(packet, stream.DATA_SOURCES))
    assert emitted == []  # Native TX still owns the undelivered bytes.
    stream.receive(packet)
    stream.completed(packet)
    assert emitted == [(decode(plan.encoded_frames[:1], plan.frame_flags[:1]).pcm,
                        8000, 'ot715-vox', 0)]
    while len(stream.payload) < len(plan.transport_data):
        transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    complete = decode(plan.encoded_frames, plan.frame_flags)
    assert len(emitted) == plan.frame_count == stream.decoded_frames == 57
    assert all(len(row[0]) == 320 for row in emitted)
    assert b''.join(row[0] for row in emitted) == complete.pcm


def test_original_a3_two_pass_transport_keeps_one_continuous_decoder_history(decoded_vox):
    from ot715.vox_codec import decode
    machine, stream, emitted = decoded_vox
    plan = active(machine, stream, source=0x90A3A326, repeats=2)
    assert len(plan.source_body) == 63*18 and plan.frame_count == 126
    for _ in range(63):
        transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    assert len(stream.payload) == len(plan.source_body) and not stream.eof
    assert stream.phase == 'controlled' and stream.starts == stream.controls == 1
    machine.write(0x0307EBE3, b'\1')  # Original per-pass decrement; body ABI tested separately.
    for _ in range(63):
        transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    assert stream.eof and stream.data_frames == stream.decoded_frames == len(emitted) == 126
    assert stream.payload == plan.transport_data and stream.starts == stream.controls == 1
    assert b''.join(row[0] for row in emitted) == decode(plan.encoded_frames, plan.frame_flags).pcm
    assert machine.u32(0x0307EBC8) == machine.u32(0x0307EBCC) == len(plan.source_body)
    assert machine.dsp_mailbox.reply is machine.dsp_mailbox.sound_due is None
    assert machine.dsp_mailbox.replies == 0


def test_live_frames_advance_codec_once_and_rebuild_only_discarded_history(decoded_vox, monkeypatch):
    from ot715 import vox_codec
    from ot715.state import state_adapter
    from phoneemu.savestates import StateGraph
    machine, stream, emitted = decoded_vox
    plan = active(machine, stream, source=0x90A3A326, repeats=2)
    unpacked = []
    original = vox_codec.unpack_frame
    def unpack(frame, flag):
        unpacked.append((frame, flag))
        return original(frame, flag)
    monkeypatch.setattr(vox_codec, 'unpack_frame', unpack)
    for _ in range(3):
        transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    assert unpacked == list(zip(plan.encoded_frames[:3], plan.frame_flags[:3]))
    assert StateGraph(state_adapter()).omitted(stream, '_decoder', stream._decoder)
    retired = stream._decoder
    stream._close_decoder()  # A loaded board starts without an opaque output cache.
    transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    assert retired._state is None
    assert unpacked[3:] == list(zip(plan.encoded_frames[:4], plan.frame_flags[:4]))
    assert len(emitted) == 4 and b''.join(row[0] for row in emitted) == vox_codec.decode(
        plan.encoded_frames[:4], plan.frame_flags[:4]).pcm
    live = stream._decoder
    stream.close()
    assert live._state is None


def test_failed_incremental_rebuild_closes_cache_and_next_data_recovers_history(decoded_vox, monkeypatch):
    from ot715 import vox_codec
    machine, stream, emitted = decoded_vox
    plan = active(machine, stream, source=0x90A6A60E)
    for _ in range(3):
        transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    stream._close_decoder()
    original = vox_codec.Decoder
    failed = []
    class FailingDecoder(original):
        def __init__(self):
            super().__init__()
            failed.append(self)
        def decode(self, frame, flag):
            if self.decoded_frames == 1:
                raise OSError('isolated interrupted predictor rebuild')
            return super().decode(frame, flag)
    monkeypatch.setattr(vox_codec, 'Decoder', FailingDecoder)
    transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    assert stream.output_error == 'isolated interrupted predictor rebuild'
    assert stream._decoder is None and failed[0]._state is None
    assert failed[0].decoded_frames == 1
    assert stream.phase == 'controlled' and stream.payload == plan.transport_data[:4*18]
    assert stream.data_frames == 4 and stream.decoded_frames == len(emitted) == 3
    assert machine.dsp_mailbox.reply is machine.dsp_mailbox.sound_due is None
    assert machine.dsp_mailbox.replies == 0
    monkeypatch.setattr(vox_codec, 'Decoder', original)
    transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    expected = vox_codec.decode(plan.encoded_frames[:5], plan.frame_flags[:5]).pcm
    assert stream.output_error is None and stream._decoder.decoded_frames == 5
    assert stream.data_frames == stream.decoded_frames == 5 and len(emitted) == 4
    assert b''.join(row[0] for row in emitted[:3]) == expected[:3*320]
    assert emitted[-1][0] == expected[4*320:5*320]
    assert machine.dsp_mailbox.reply is machine.dsp_mailbox.sound_due is None
    assert machine.dsp_mailbox.replies == 0


def test_rejected_native_frame_never_decodes_or_appends_pcm(decoded_vox):
    machine, stream, emitted = decoded_vox
    active(machine, stream)
    packet = list(data(machine, stream))
    packet[3] ^= 1
    with pytest.raises(Trap):
        stream.submitted(packet, sources(packet, stream.DATA_SOURCES))
    assert not emitted and stream.decoded_frames == 0 and stream.audio_epoch is None


def test_output_failure_does_not_change_native_completion_or_create_error_reply(vox, monkeypatch):
    machine, stream = vox
    plan = active(machine, stream)
    def failed():
        raise OSError('isolated unavailable host decoder')
    monkeypatch.setattr(stream, '_decode_new_frame', failed)
    transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    assert stream.output_error == 'isolated unavailable host decoder'
    assert stream.phase == 'controlled' and stream.payload == plan.transport_data[:18]
    assert machine.dsp_mailbox.reply is machine.dsp_mailbox.sound_due is None


def test_saved_time_resume_replays_only_remaining_accepted_pcm(decoded_vox):
    from ot715.vox_codec import decode
    machine, stream, emitted = decoded_vox
    plan = active(machine, stream)
    for _ in range(3):
        transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    accepted = decode(plan.encoded_frames[:3], plan.frame_flags[:3]).pcm
    machine.dsp_mailbox.ticks = 52  # Exactly30ms of saved native board time.
    before = (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000),
              machine.time, machine.dsp_mailbox.snapshot())
    stream.resume_audio()
    assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000),
            machine.time, machine.dsp_mailbox.snapshot()) == before
    assert emitted[-1] == (accepted[480:], 8000, 'ot715-vox', 0)
    assert len(stream.payload) == 54  # The untransmitted fourth frame stays excluded.


def test_owned_cancelled_stream_does_not_restart_host_pcm_after_load(decoded_vox):
    machine, stream, emitted = decoded_vox
    active(machine, stream)
    transaction(stream, data(machine, stream), stream.DATA_SOURCES)
    cancellation(machine, stream)
    before = list(emitted)
    stream.resume_audio()
    assert emitted == before and not stream.audio_pending
