"""Original state2 cancellation before CONTROL, isolated native ABI fixtures.

START and signed cleanup use the actual delayed mailbox. The native dispatch
table executes unchanged firmware bytes. These tests arrange observed task,
ring and queue boundaries; they do not claim to be a fresh firmware boot.
"""
from copy import deepcopy
from fractions import Fraction
import struct

import pytest

from ot715 import file_sound_precontrol as precontrol
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_vox_stream import start as vox_request
from test_ot715_melody_stream import request as melody_request
from test_ot715_key_sound_stream import action, source_words


STACK = 0x03001000
PARAMETER_STACK = 0x03005000
MESSAGE = 0x03005100


def publish(machine, guard, stream, packet, addresses):
    box = machine.dsp_mailbox
    for index, (source, word) in enumerate(zip(addresses, packet)):
        machine.cpu.set_reg(1, source + 2)
        machine.cpu.branch(0x03C39137)
        box.write(box.WINDOW + 4 * index, 2, word)
    machine.cpu.branch(0x6023)
    box.write(box.HEADER, 2, len(packet) << 8 | box.sequence)
    machine.cpu.branch(0x63C3)
    commands = 2 if (stream.is_start(packet) and len(packet) == 8 or packet == stream.CLEANUP) else 1
    box.write(box.CONTROL, 2, 0x100 | commands)


@pytest.fixture(params=['vox', 'seq'])
def started(guarded, request):
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    machine.host_audio.config['enabled'] = False
    guard.sound_endpoint.started = True
    guard.sound_endpoint.acknowledgements = 1
    machine.dsp_mailbox.sound_cleanup_completions = 1
    if request.param == 'vox':
        stream = guard.vox_stream
        for address, original in machine.factory_fallback._activation_clock_guards:
            if address < 0x03A00000:
                machine.write(address, original)
        packet = vox_request(machine, stream, source=0x90A3A326, repeats=2)
    else:
        stream = guard.melody_stream
        packet = melody_request(machine, stream, repeats=2)
        # The isolated RAM begins erased; arrange the original ordinary SEQ
        # clock flags explicitly rather than retaining an uninitialized FF.
        machine.write(0x03094FA3, b'\0\1\1')
    publish(machine, guard, stream, packet, stream.START_SOURCES)
    assert stream.starts == 0
    machine.dsp_mailbox.advance(2)
    assert stream.starts == 1 and stream.phase == 'started'
    return machine, guard, stream


def callback(machine, stream):
    """Arrange the observed original state2 callback, before its flag clear."""
    kind = stream.descriptor[5] - 1
    machine.write(0x0307EBDC, stream.descriptor[:7] + b'\1' + stream.descriptor[8:])
    action(machine, 2, 6, 3)
    machine.write(0x0309872B, bytes((kind,)))
    machine.write(0x03094FA3, b'\1\0\1' if kind else b'\0\1\1')
    machine.write(0x03098738, b'\0\1')
    machine.w32(0x25D4, 0x1B20)
    machine.w32(0x03093D74, 0x03CD8689)
    machine.w32(STACK + 4, 0x03093D6C)
    machine.w32(STACK + 12, precontrol.CALLER)
    machine.cpu.branch(precontrol.ENTRY | 1)
    for register, value in {0: 2, 1: 0x03098714, 4: 0x03098734, 5: 0,
                            13: STACK, 14: precontrol.CALLER}.items():
        machine.cpu.set_reg(register, value)


def observed(machine, stream):
    callback(machine, stream)
    assert precontrol.observe(stream, precontrol.ENTRY)


def parameter(machine, stream):
    cleanup = stream.cleanup
    machine.cpu.branch(0x03C029E3)
    for register, value in {0: 0, 1: 0xFFFFFFE7, 4: 0x0307EB94, 5: 0x0307EB84,
                            6: 0, 7: 1, 13: PARAMETER_STACK, 14: 0x03C0461F}.items():
        machine.cpu.set_reg(register, value)
    machine.w32(0x25D4, 0x19A0)
    machine.write(0x03098738, bytes(2))  # Original state2 clears enabled.
    machine.write(0x0307EB9B, b'\10')
    machine.write(0x0307EBA1, b'\0')
    machine.write(0x0307EBA7, bytes(((stream.request_id + 1) & 255,)))
    machine.w32(PARAMETER_STACK + 0x10, MESSAGE)
    machine.write(MESSAGE + 12, b'\x18\x19')
    machine.write(MESSAGE + 16, b'\0')  # Genuine state2 supplied r0=0.
    cleanup.parameter(None, cleanup.ENTRY, 2, None)
    return cleanup


def cleanup_copy(machine, stream, pointer=0x0307ECE6):
    cleanup = parameter(machine, stream)
    stack, _ = cleanup.candidate
    machine.cpu.branch(0x57C7)
    for register, value in {4: pointer, 5: 0x0307EF98, 6: 0x0307EF58, 13: stack - 40}.items():
        machine.cpu.set_reg(register, value)
    machine.w32(stack - 36, stack - 8)
    machine.w32(stack - 32, 2)
    machine.w32(stack - 12, 0x03C02A01)
    machine.write(stack - 8, cleanup.PACKET_BYTES)
    machine.write(pointer, cleanup.PACKET_BYTES)
    cleanup.copied(None, cleanup.COPIED, 2, None)
    machine.cpu.branch(0x03C0461F)
    machine.cpu.set_reg(13, stack)
    machine.cpu.set_reg(0, 0)
    cleanup.returned(None, cleanup.CANCEL_RETURN, 2, None)
    assert cleanup.candidate is None and cleanup.queued == [pointer]
    tail = pointer + 4 if pointer + 10 < cleanup.QUEUE_END else cleanup.QUEUE_BASE
    machine.write(tail, struct.pack('<3H', *stream.CLEANUP[2:]))
    machine.write(0x0307EBF8, struct.pack('<2H', *stream.CLEANUP[3:]))
    machine.cpu.branch(0x6023)
    return (pointer, pointer + 2, tail, tail + 2, tail + 4)


def frozen(machine, stream):
    return (deepcopy(precontrol._history(stream)), machine.cpu.snapshot(),
            machine.read(0x03000000, 0x200000), machine.host_audio.frames_written)


def test_observer_retains_original_owner_without_changing_guest_or_command_history(started):
    machine, _, stream = started
    callback(machine, stream)
    before = frozen(machine, stream)
    assert precontrol.observe(stream, precontrol.ENTRY)
    assert frozen(machine, stream) == before
    assert precontrol.cleanup_pending(stream) and not precontrol.validate_state(stream)
    assert stream.cancel_candidate is None
    assert stream.starts == 1 and precontrol.serviced_count(stream) == 1
    assert stream.controls == stream.data_frames == stream.stops == stream.releases == 0
    with pytest.raises(Trap): precontrol.start_submitted(stream)
    with pytest.raises(Trap): precontrol.cleanup_completed(stream)


def test_original_state2_jump_table_reaches_observed_branch(started):
    machine, _, stream = started
    callback(machine, stream)
    machine.cpu.branch(0x03CD8689)
    # The unchanged dispatch pushes r5 and LR into the exact observed owner
    # slots, then replaces r5 with zero before taking the state2 table entry.
    machine.cpu.set_reg(13, STACK + 16)
    machine.cpu.set_reg(5, 0x03093D6C)
    seen = []

    def reached(uc, address, size, data):
        seen.append(address)
        machine.pending = ('stop', 'original state2 dispatch reached')
        uc.emu_stop()

    hook = machine._code_hook(reached, precontrol.ENTRY)
    try:
        quantum = Fraction(512) / Fraction(machine.profile.cpu_work_scale)
        assert quantum.denominator == 1
        assert machine.run(1, quantum=quantum.numerator) == 'original state2 dispatch reached'
    finally:
        machine.uc.hook_del(hook)
    assert seen == [precontrol.ENTRY] and precontrol.cleanup_pending(stream)
    assert stream.starts == 1 and stream.controls == stream.stops == stream.releases == 0


@pytest.mark.parametrize('damage', ['task', 'caller', 'stack-owner', 'state', 'selector', 'request',
    'clock', 'flags', 'counter', 'ring-amount', 'ring-cursor', 'allocation', 'repeat',
    'code', 'payload', 'audio', 'inflight', 'counter-bool'])
def test_observer_rejects_changed_native_owner(started, damage):
    machine, _, stream = started
    callback(machine, stream)
    addresses = {'task': 0x25D4, 'stack-owner': STACK + 4, 'state': 0x03098715,
        'selector': 0x0309872B, 'request': 0x03098733, 'clock': 0x0307EB54,
        'flags': 0x03094FA3, 'counter': 0x0307EB6C, 'code': precontrol.ENTRY}
    if damage in addresses:
        address = addresses[damage]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    elif damage == 'caller': machine.cpu.set_reg(14, precontrol.CALLER + 2)
    elif damage == 'ring-amount': machine.write(stream.allocation[1] + 2, b'\1\0')
    elif damage == 'ring-cursor': machine.write(stream.allocation[1] + 4, b'\1\0')
    elif damage == 'allocation': machine.w32(0x03098718, stream.allocation[0] + 4)
    elif damage == 'repeat': machine.write(0x0307EBE3, b'\3')
    elif damage == 'payload': stream.payload = b'\0' * 18
    elif damage == 'audio': stream.rendered = True
    elif damage == 'inflight': stream.inflight = stream.CONTROL
    elif damage == 'counter-bool': stream.starts = True
    try:
        with pytest.raises(Trap): precontrol.observe(stream, precontrol.ENTRY)
    finally:
        if damage == 'code':
            machine.write(precontrol.ENTRY, machine.firmware.data[
                precontrol.ENTRY - 0x03A00000:precontrol.ENTRY - 0x03A00000 + 1])
    assert stream.precontrol_cancel is None and stream.discarded_before_control == 0


@pytest.mark.parametrize('pointer', [0x0307ECE6, 0x0307EF8C])
def test_real_signed_cleanup_retires_only_uncontrolled_start_after_delay(started, pointer):
    machine, guard, stream = started
    observed(machine, stream)
    before = deepcopy(precontrol._history(stream))
    allocation = stream.allocation
    addresses = cleanup_copy(machine, stream, pointer)
    assert not precontrol.validate_state(stream)
    publish(machine, guard, stream, stream.CLEANUP, addresses)
    assert stream.cleanup.reserved == 1 and stream.cleanup.completions == 0
    assert not precontrol.validate_state(stream)
    machine.dsp_mailbox.advance(1)
    assert stream.discarded_before_control == 0 and stream.phase == 'started'
    machine.dsp_mailbox.advance(1)
    assert stream.phase == 'idle' and stream.discarded_before_control == 1
    assert precontrol.serviced_count(stream) == 0
    assert stream.allocation == allocation and stream.inflight is None
    assert stream.cleanup.requests == stream.cleanup.enqueued == stream.cleanup.reserved == stream.cleanup.completions == 1
    before['discarded_before_control'] += 1
    assert precontrol._history(stream) == before
    assert precontrol.validate_state(stream)
    assert machine.dsp_mailbox.reply is machine.dsp_mailbox.sound_due is None
    assert machine.host_audio.frames_written == 0
    with pytest.raises(Trap): precontrol.cleanup_completed(stream)
    # A copied later descriptor is permitted; only the next actual START clears
    # the retired proof. No old allocation is fabricated or released here.
    packet = (vox_request(machine, stream, source=0x90A3A327, repeats=2)
              if stream.descriptor[5] == 2 else melody_request(machine, stream, request_id=18, repeats=2))
    publish(machine, guard, stream, packet, stream.START_SOURCES)
    assert stream.precontrol_cancel is None
    stream.validate_state()
    machine.dsp_mailbox.advance(2)
    assert stream.starts == 2 and precontrol.serviced_count(stream) == 1
    assert stream.phase == 'started'


def test_next_start_binds_new_native_allocation_without_releasing_old_proof_early(started):
    machine, guard, stream = started
    observed(machine, stream)
    publish(machine, guard, stream, stream.CLEANUP, cleanup_copy(machine, stream))
    machine.dsp_mailbox.advance(2)
    old_allocation, token = stream.allocation, deepcopy(stream.precontrol_cancel)
    packet = (vox_request(machine, stream, source=0x90A3A327, repeats=2)
              if stream.descriptor[5] == 2 else melody_request(machine, stream, request_id=18, repeats=2))
    new_allocation = (0x0300A8A0, 0x0300A8B4, 0x03014100)
    control, ring, buffer = new_allocation
    machine.w32(0x03098718, control)
    machine.w32(control + 12, ring)
    machine.write(ring, struct.pack('<4HI', 504, 0, 238, 238, buffer))
    assert precontrol.validate_state(stream)
    assert stream.allocation == old_allocation and stream.precontrol_cancel == token
    publish(machine, guard, stream, packet, stream.START_SOURCES)
    assert stream.precontrol_cancel is None and stream.allocation == new_allocation
    assert stream.origin == stream.read_cursor == 238
    machine.dsp_mailbox.advance(2)
    assert stream.phase == 'started' and stream.starts == 2
    assert stream.discarded_before_control == 1 and stream.stops == stream.releases == 0


def test_repeated_real_state2_cleanup_counts_each_start_once_without_invented_service(started):
    machine, guard, stream = started
    for generation in (1, 2):
        observed(machine, stream)
        publish(machine, guard, stream, stream.CLEANUP, cleanup_copy(machine, stream))
        machine.dsp_mailbox.advance(2)
        assert stream.starts == stream.cleanup.completions == stream.discarded_before_control == generation
        assert stream.phase == 'idle' and precontrol.serviced_count(stream) == 0
        assert precontrol.validate_state(stream)
        assert stream.controls == stream.stops == stream.releases == stream.data_frames == 0
        if generation == 1:
            packet = (vox_request(machine, stream, source=0x90A3A327, repeats=2)
                      if stream.descriptor[5] == 2 else melody_request(machine, stream, request_id=18, repeats=2))
            publish(machine, guard, stream, packet, stream.START_SOURCES)
            machine.dsp_mailbox.advance(2)
    assert machine.host_audio.frames_written == 0
    assert machine.dsp_mailbox.reply is machine.dsp_mailbox.sound_due is None


@pytest.mark.parametrize('body', [1, 17, 255])
def test_parameter_requires_original_state2_zero_body(started, body):
    machine, _, stream = started
    observed(machine, stream)
    original = stream.cleanup.parameter
    stream.cleanup.parameter = lambda *args: None
    parameter(machine, stream)
    stream.cleanup.parameter = original
    machine.write(MESSAGE + 16, bytes((body,)))
    with pytest.raises(Trap): original(None, stream.cleanup.ENTRY, 2, None)
    assert stream.cleanup.requests == 0


def test_saved_uncompleted_token_rejects_atomically_completed_cleanup_history(started):
    machine, _, stream = started
    observed(machine, stream)
    for name in ('requests', 'enqueued', 'reserved', 'completions', 'generation'):
        setattr(stream.cleanup, name, stream.starts)
    # Actual receive updates cleanup, token, discarded history and phase as
    # one operation. A saved graph cannot stop between those assignments.
    with pytest.raises(ValueError, match='file precontrol ownership'):
        precontrol.validate_state(stream)


@pytest.mark.parametrize('active', [False, True])
@pytest.mark.parametrize('damage', ['token-request-bool', 'generation', 'baseline', 'missing-field',
    'allocation', 'counter-bool', 'staged-bool', 'staged-key-bool', 'packet-bool',
    'source', 'due', 'header', 'code', 'cleanup-code', 'parameter-code'])
def test_saved_transaction_rejects_changed_proof_and_equal_valued_bools(started, active, damage):
    machine, guard, stream = started
    observed(machine, stream)
    addresses = cleanup_copy(machine, stream)
    source_words(machine, guard, stream.CLEANUP, addresses)
    box = machine.dsp_mailbox
    box.staged = dict(enumerate(stream.CLEANUP))
    box.write(box.HEADER, 2, len(stream.CLEANUP) << 8 | box.sequence)
    if active:
        machine.cpu.branch(0x63C3)
        box.write(box.CONTROL, 2, 0x0102)
    assert not precontrol.validate_state(stream)
    if damage == 'token-request-bool': stream.precontrol_cancel['request'] = True
    elif damage == 'generation': stream.precontrol_cancel['generation'] += 1
    elif damage == 'baseline': stream.precontrol_cancel['baseline']['controls'] += 1
    elif damage == 'missing-field': del stream.precontrol_cancel['cursor']
    elif damage == 'allocation': stream.precontrol_cancel['allocation'] = (1, 2, 3)
    elif damage == 'counter-bool': stream.discarded_before_control = False
    elif damage == 'staged-bool': box.staged[4] = False
    elif damage == 'staged-key-bool': box.staged[False] = box.staged.pop(0)
    elif damage == 'packet-bool':
        packet = stream.CLEANUP[:-1] + (False,)
        if active: box.active = packet
        else: box.packet = packet
    elif damage == 'source': guard.transmitted_words[0] = (addresses[0] + 2, stream.CLEANUP[0])
    elif damage == 'due': box.due = box.ticks + box.reply_ticks + 1
    elif damage == 'header': box.header ^= 0x100
    else:
        address = {'code': precontrol.ENTRY, 'cleanup-code': 0x5754,
                   'parameter-code': 0x03C04574}[damage]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    try:
        with pytest.raises(ValueError, match='file precontrol ownership'):
            precontrol.validate_state(stream)
    finally:
        if damage in ('code', 'cleanup-code', 'parameter-code'):
            delta = 0x507188 if address < 0x03000000 else -0x03A00000
            machine.write(address, machine.firmware.data[address + delta:address + delta + 1])


@pytest.mark.parametrize('active', [False, True])
def test_saved_owned_cleanup_keeps_exact_remaining_delay_and_no_playback(started, tmp_path, active):
    from ot715 import state
    from phoneemu.savestates import load_state, save_state
    machine, guard, stream = started
    observed(machine, stream)
    addresses = cleanup_copy(machine, stream)
    source_words(machine, guard, stream.CLEANUP, addresses)
    box = machine.dsp_mailbox
    box.staged = dict(enumerate(stream.CLEANUP))
    box.write(box.HEADER, 2, len(stream.CLEANUP) << 8 | box.sequence)
    if active:
        machine.cpu.branch(0x63C3)
        box.write(box.CONTROL, 2, 0x0102)
        box.advance(1)
    # The copied native cleanup owns the reservation. Its task's local body
    # scratch can be reused without manufacturing a new cleanup request.
    machine.write(MESSAGE, bytes(24))
    path = tmp_path / 'owned-state2-cleanup.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = (clone.dsp_mailbox.guard.vox_stream if stream is guard.vox_stream
                    else clone.dsp_mailbox.guard.melody_stream)
        restored_box = clone.dsp_mailbox
        assert restored.inflight == stream.CLEANUP and not restored.delivered
        assert not precontrol.validate_state(restored)
        assert restored_box.ticks == box.ticks and restored_box.due == box.due
        if not active:
            clone.cpu.branch(0x63C3)
            restored_box.write(restored_box.CONTROL, 2, 0x0102)
        remaining = restored_box.due - restored_box.ticks
        assert remaining == (1 if active else 2)
        restored_box.advance(remaining - 1)
        assert restored.discarded_before_control == 0 and restored.cleanup.completions == 0
        restored_box.advance(1)
        assert restored.discarded_before_control == restored.cleanup.completions == 1
        assert restored.phase == 'idle' and restored.inflight is None
        assert precontrol.validate_state(restored)
        assert restored.controls == restored.stops == restored.releases == restored.data_frames == 0
        assert restored_box.reply is restored_box.sound_due is None
        assert clone.host_audio.frames_written == 0
        restored_box.advance(2)
        assert restored.discarded_before_control == restored.cleanup.completions == 1
    finally:
        state.dispose(clone)


def test_saved_retired_request_keeps_new_pending_descriptor_but_requires_old_token(started, tmp_path):
    from ot715 import state
    from phoneemu.savestates import load_state, save_state
    machine, guard, stream = started
    observed(machine, stream)
    publish(machine, guard, stream, stream.CLEANUP, cleanup_copy(machine, stream))
    machine.dsp_mailbox.advance(2)
    old_descriptor = stream.descriptor
    if old_descriptor[5] == 2:
        vox_request(machine, stream, source=0x90A3A327, repeats=2)
    else:
        melody_request(machine, stream, request_id=18, repeats=2)
    assert precontrol.validate_state(stream)
    path = tmp_path / 'retired-with-next-descriptor.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = (clone.dsp_mailbox.guard.vox_stream if stream is guard.vox_stream
                    else clone.dsp_mailbox.guard.melody_stream)
        assert restored.descriptor == old_descriptor
        assert restored.pending_descriptor == stream.pending_descriptor
        assert precontrol.validate_state(restored)
        restored.precontrol_cancel = None
        with pytest.raises(ValueError, match='file precontrol ownership'):
            precontrol.validate_state(restored)
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('cache', ['empty', 'forged'])
def test_saved_cleanup_cache_is_rebuilt_from_original_external_code(started, tmp_path, cache):
    from ot715 import state
    from phoneemu.savestates import load_state, save_state
    machine, guard, stream = started
    observed(machine, stream)
    expected = list(stream.cleanup.code)
    stream.cleanup.code = [] if cache == 'empty' else [(address, bytes(len(code))) for address, code in expected]
    path = tmp_path / 'owned-state2-provenance.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = (clone.dsp_mailbox.guard.vox_stream if stream is guard.vox_stream
                    else clone.dsp_mailbox.guard.melody_stream)
        assert restored.cleanup.code == expected
        assert not precontrol.validate_state(restored)
    finally:
        state.dispose(clone)


def test_saved_forged_cache_cannot_authorize_changed_original_queue_code(started, tmp_path):
    from phoneemu.savestates import load_state, save_state
    machine, _, stream = started
    observed(machine, stream)
    address, code = next((address, code) for address, code in stream.cleanup.code if address < 0x03000000)
    changed = bytes((code[0] ^ 1,)) + code[1:]
    machine.write(address, changed)
    stream.cleanup.code = [(pointer, changed if pointer == address else original)
                           for pointer, original in stream.cleanup.code]
    path = tmp_path / 'forged-state2-provenance.ppst'
    save_state(machine, path)
    try:
        with pytest.raises((Trap, ValueError), match='code changed|ownership is malformed'):
            load_state(machine, path)
    finally:
        machine.write(address, code)


def retire_started(machine, guard, stream):
    observed(machine, stream)
    publish(machine, guard, stream, stream.CLEANUP, cleanup_copy(machine, stream))
    machine.dsp_mailbox.advance(2)
    assert precontrol.validate_state(stream)


def file_clock(machine, flags):
    machine.write(0x03094FA3, bytes(flags))
    machine.write(0x0307EB6C, bytes((sum(flags),)))


def opposite_start(machine, guard, retired):
    # Each format keeps its own retired generation. Original activation map
    # instructions must be present even when the preceding request was SEQ.
    for address, original in machine.factory_fallback._activation_clock_guards:
        if address < 0x03A00000:
            machine.write(address, original)
    stream = guard.melody_stream if retired is guard.vox_stream else guard.vox_stream
    packet = (melody_request(machine, stream, request_id=18, repeats=2)
              if stream is guard.melody_stream
              else vox_request(machine, stream, source=0x90A3A324, repeats=2))
    file_clock(machine, (1, 1, 1))
    publish(machine, guard, stream, packet, stream.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert stream.phase == 'started' and stream.starts == 1
    return stream


def test_clock_matcher_keeps_the_exact_ordinary_baseline(started):
    machine, _, stream = started
    callback(machine, stream)
    before = frozen(machine, stream)
    assert precontrol.matches_clock(stream, active=True)
    assert not precontrol.matches_clock(stream, active=False)
    assert not precontrol.matches_clock(stream, active=None)
    assert frozen(machine, stream) == before
    file_clock(machine, (0, 0, 1))
    assert precontrol.matches_clock(stream, active=False)
    assert precontrol.matches_clock(stream, active=None)
    assert not precontrol.matches_clock(stream, active=True)
    file_clock(machine, (0, 0, 0))
    assert precontrol.matches_clock(stream, active=None, radio=0)
    assert not precontrol.matches_clock(stream, active=None)


@pytest.mark.parametrize('damage', ['missing-token', 'uncompleted-token', 'old-generation',
    'cleanup-history', 'token-bool', 'wrong-guard', 'own-flag', 'radio-flag', 'count', 'nonbinary'])
def test_clock_matcher_requires_each_retired_other_owner_and_exact_native_bits(started, damage):
    machine, guard, retired = started
    retire_started(machine, guard, retired)
    stream = guard.melody_stream if retired is guard.vox_stream else guard.vox_stream
    assert precontrol.matches_clock(stream, active=False)
    assert precontrol.matches_clock(stream, active=None)
    if damage == 'missing-token': retired.precontrol_cancel = None
    elif damage == 'uncompleted-token': retired.precontrol_cancel['completed'] = False
    elif damage == 'old-generation': retired.precontrol_cancel['generation'] -= 1
    elif damage == 'cleanup-history': retired.cleanup.completions = 0
    elif damage == 'token-bool': retired.precontrol_cancel['generation'] = True
    elif damage == 'wrong-guard': retired.guard = object()
    elif damage == 'own-flag':
        file_clock(machine, (1, 1, 1))
    elif damage == 'radio-flag': machine.write(0x03094FA5, b'\0')
    elif damage == 'count': machine.write(0x0307EB6C, b'\3')
    elif damage == 'nonbinary': machine.write(0x03094FA3, b'\2')
    assert not precontrol.matches_clock(stream, active=False)
    assert not precontrol.matches_clock(stream, active=None)


@pytest.mark.parametrize('active,radio', [(2, 1), (-1, 1), ('1', 1), (True, True), (None, False), (None, 2)])
def test_clock_matcher_rejects_malformed_arguments(started, active, radio):
    _, _, stream = started
    assert not precontrol.matches_clock(stream, active=active, radio=radio)


def test_actual_other_format_start_control_stop_release_preserves_retired_lease(started):
    machine, guard, retired = started
    retire_started(machine, guard, retired)
    token = deepcopy(retired.precontrol_cancel)
    stream = opposite_start(machine, guard, retired)
    assert precontrol.matches_clock(stream, active=True)
    interval = machine.read(0x03CDD80F, 1)[0]
    action(machine, 3, 7, interval)
    machine.write(0x0309872B, bytes((stream.descriptor[5] - 1,)))
    machine.write(0x03098738, b'\1')
    file_clock(machine, (1, 1, 1))
    publish(machine, guard, stream, stream.CONTROL, stream.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert stream.phase == 'controlled' and stream.controls == 1
    machine.w32(0x25D4, 0x1B20)
    machine.w32(0x03093D74, 0x03CD8689)
    machine.w32(STACK + 4, 0x03093D6C)
    machine.w32(STACK + 12, precontrol.CALLER)
    machine.cpu.branch(0x03CD86AB)
    for register, value in {0: 3, 1: 0x03098714, 4: 0x03098734, 5: 0,
                            13: STACK, 14: precontrol.CALLER}.items():
        machine.cpu.set_reg(register, value)
    stream.cancel_started(None, 0x03CD86AA, 2, None)
    assert stream.cancel_candidate == (1, stream.request_id)
    action(machine, 8, 6, 3)
    machine.write(0x0309872B, bytes((stream.descriptor[5] - 1,)))
    machine.write(0x03098738, b'\0')
    file_clock(machine, (1, 1, 1))
    publish(machine, guard, stream, stream.STOP, stream.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert stream.phase == 'stopped' and stream.stops == stream.cancelled == 1
    action(machine, 0, 6, 0, released=True)
    machine.write(0x0309872B, bytes((stream.descriptor[5] - 1,)))
    machine.write(0x0309870C, bytes(8))
    file_clock(machine, (1, 0, 1) if retired is guard.vox_stream else (0, 1, 1))
    assert precontrol.matches_clock(stream, active=False)
    publish(machine, guard, stream, stream.RELEASE, stream.RELEASE_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert stream.phase == 'released' and stream.releases == 1
    assert retired.precontrol_cancel == token and precontrol.validate_state(retired)
    assert stream.starts == stream.controls == stream.stops == stream.releases == 1
    assert retired.starts == retired.discarded_before_control == retired.cleanup.completions == 1
    assert retired.controls == retired.stops == retired.releases == stream.data_frames == 0
    assert machine.host_audio.frames_written == 0


def test_two_actual_uncontrolled_starts_keep_both_retired_native_clock_owners(started):
    machine, guard, retired = started
    retire_started(machine, guard, retired)
    token = deepcopy(retired.precontrol_cancel)
    stream = opposite_start(machine, guard, retired)
    callback(machine, stream)
    file_clock(machine, (1, 1, 1))
    assert precontrol.observe(stream, precontrol.ENTRY)
    publish(machine, guard, stream, stream.CLEANUP, cleanup_copy(machine, stream))
    machine.dsp_mailbox.advance(2)
    assert retired.precontrol_cancel == token
    assert precontrol.validate_state(retired) and precontrol.validate_state(stream)
    before = frozen(machine, stream)
    assert precontrol.matches_clock(stream, active=None)
    assert precontrol.matches_clock(retired, active=None)
    assert frozen(machine, stream) == before
    assert machine.read(0x03094FA3, 3) == b'\1\1\1'
    assert machine.read(0x0307EB6C, 1) == b'\3'
    assert all(owner.starts == owner.discarded_before_control == owner.cleanup.completions == 1
               for owner in (retired, stream))
    assert all(owner.controls == owner.stops == owner.releases == owner.data_frames == 0
               for owner in (retired, stream))


def test_clock_release_matches_flag_clear_before_and_after_native_decrement(started):
    machine, guard, retired = started
    retire_started(machine, guard, retired)
    stream = opposite_start(machine, guard, retired)
    callback(machine, stream)
    file_clock(machine, (1, 1, 1))
    assert precontrol.observe(stream, precontrol.ENTRY)
    publish(machine, guard, stream, stream.CLEANUP, cleanup_copy(machine, stream))
    machine.dsp_mailbox.advance(2)
    file_clock(machine, (1, 0, 1) if retired is guard.vox_stream else (0, 1, 1))
    machine.write(0x0307EB6C, b'\3')
    # This is only the numerical lease relation. The release admission guard
    # separately verifies the original client service caller and both tokens.
    assert precontrol.matches_clock(stream, active=False, pending_release=True)
    assert not precontrol.matches_clock(stream, active=False)
    assert not precontrol.matches_clock(stream, active=True, pending_release=True)
    assert not precontrol.matches_clock(stream, active=None, pending_release=True)
    assert not precontrol.matches_clock(stream, active=False, pending_release=1)
    machine.write(0x0307EB6C, b'\2')
    assert precontrol.matches_clock(stream, active=False)
    assert not precontrol.matches_clock(stream, active=False, pending_release=True)
    retired.precontrol_cancel['generation'] -= 1
    machine.write(0x0307EB6C, b'\3')
    assert not precontrol.matches_clock(stream, active=False, pending_release=True)
