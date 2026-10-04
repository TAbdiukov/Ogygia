"""1918 supersession uses its delayed copied parameter, never a fake cleanup."""
import pytest
import struct

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot715 import state
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import (action, controlled, exhausted, publish,
                                        source_words, start_request)
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_sound_cleanup import prepare_cleanup, SLOT
from test_ot715_key_sound_cleanup import native_enqueue


def stopped_request(machine, guard, request_id):
    model = controlled(machine, guard, request_id)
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
    machine.write(0x0307EBA7, bytes(((request_id + 1) & 255,)))
    assert model.phase == 'stopped' and model.stops == 1
    return model


def release(machine, guard, model):
    action(machine, 0, 6, 0, released=True)
    machine.write(0x0309870C, bytes(8))
    publish(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    machine.dsp_mailbox.advance(2)


def copied_update(machine, guard, model, *, returned=True):
    # Isolate the successfully copied1918 parameter slot and proven native
    # return. Original producer/copy/return execution is tested separately in
    # test_ot715_sound_resources; this fixture tests actual delayed transport.
    sound = machine.factory_fallback.sound_resources
    machine.dsp_mailbox.audio_setup = (0x8300, 0)  # Preceding native configuration completed.
    slot = 0x0307EC98
    sound.signed_queue.append(slot)
    sound.update_tokens[slot] = dict(generation=model.update_generation(),
                                     returned=returned, completed=False)
    machine.write(slot, bytes.fromhex('430200e1'))
    return sound, slot


@pytest.mark.parametrize('request_id', [0, 9, 255])
@pytest.mark.parametrize('release_first', [False, True])
@pytest.mark.parametrize('returned_first', [False, True])
def test_supersession_requires_native_return_and_delayed_parameter_and_release(
        guarded, request_id, release_first, returned_first):
    machine, guard = guarded
    model = stopped_request(machine, guard, request_id)
    if release_first: release(machine, guard, model)
    sound, slot = copied_update(machine, guard, model, returned=returned_first)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(1)
    assert model.superseded == sound.update_completions == 0
    assert model.cleanup.completions == model.cleanup.requests == 0
    machine.dsp_mailbox.advance(1)
    if not returned_first:
        assert model.superseded == 0 and sound.update_tokens[slot]['completed']
        sound.update_tokens[slot]['returned'] = True
        sound._finish_update(slot)
    assert model.superseded == sound.update_completions == 1
    assert not sound.update_tokens and not sound.signed_queue
    assert model.cleanup.completions == model.cleanup.requests == 0
    if not release_first:
        assert model.phase == 'stopped'
        release(machine, guard, model)
    assert model.phase == 'idle' and model.releases == 1
    with pytest.raises(Trap, match='no reserved authorization'):
        guard.completed(guard.SOUND_PARAMETER)
    next_packet = start_request(machine, guard, (request_id + 1) & 255)
    publish(machine, guard, next_packet, model.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert model.starts == 2 and model.phase == 'started'
    assert model.superseded == 1 and model.cleanup.completions == 0


@pytest.mark.parametrize('mutation', ['request', 'generation', 'missing', 'source'])
def test_unmatched_or_missing_copied_update_cannot_finish_previous_tone(guarded, mutation):
    machine, guard = guarded
    model = stopped_request(machine, guard, 9)
    release(machine, guard, model)
    sound, slot = copied_update(machine, guard, model)
    if mutation == 'request': sound.update_tokens[slot]['generation'] = (1, 10)
    elif mutation == 'generation': sound.update_tokens[slot]['generation'] = (2, 9)
    elif mutation == 'missing': sound.signed_queue.clear()
    sources = (slot + 2, slot + 4) if mutation == 'source' else (slot, slot + 2)
    with pytest.raises(Trap, match='superseded generation|original mode-eleven request'):
        publish(machine, guard, guard.SOUND_PARAMETER, sources)
        machine.dsp_mailbox.advance(2)
    assert model.superseded == model.cleanup.completions == 0
    assert model.phase == 'released'


def test_parameter_completion_without_native_return_cannot_authorize_next_start(guarded):
    machine, guard = guarded
    model = stopped_request(machine, guard, 9)
    release(machine, guard, model)
    sound, slot = copied_update(machine, guard, model, returned=False)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(2)
    packet = start_request(machine, guard, 10)
    source_words(machine, guard, packet, model.START_SOURCES)
    with pytest.raises(Trap, match='newly packed original'):
        guard.staged(packet)
    assert sound.update_tokens[slot]['completed']
    assert model.starts == 1 and model.superseded == 0


@pytest.mark.parametrize('mutation', ['counter', 'pending', 'cleanup', 'ack', 'stop'])
def test_1918_generation_requires_matching_native_counter_and_finished_stop(guarded, mutation):
    machine, guard = guarded
    model = stopped_request(machine, guard, 255)
    if mutation == 'counter': machine.write(0x0307EBA7, b'\1')
    elif mutation == 'pending': model.cleanup.queued.append(0x0307EC98)
    elif mutation == 'cleanup': model.cleanup.completions = 1
    elif mutation == 'ack': model.acknowledgements = 0
    else: model.stops = 0
    with pytest.raises(Trap, match='superseded native1918 generation'):
        model.update_generation()
    assert model.superseded == 0


def ready_reused_ring(machine, guard, *, prior_cursor=0):
    model = stopped_request(machine, guard, 9)
    release(machine, guard, model)
    sound, slot = copied_update(machine, guard, model)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(2)
    # Isolate a completed preceding cursor; repeated real UI execution checks
    # the full sequence. The actual original consumer below proves ring wrap.
    model.start_cursor = prior_cursor
    model.read_cursor = (prior_cursor + 14) % model.CAPACITY
    packet = start_request(machine, guard, 10)
    control, ring, buffer = model.allocation
    cursor = (prior_cursor + 14) % model.CAPACITY
    machine.write(ring, struct.pack('<4HI', model.CAPACITY, 0, cursor, cursor, buffer))
    return model, packet, ring, buffer, cursor


@pytest.mark.parametrize('prior_cursor', [0, 476, 490])
def test_superseded_start_retains_cursor_and_native_padded_frame_including_wrap(
        guarded, prior_cursor):
    machine, guard = guarded
    model, packet, ring, buffer, cursor = ready_reused_ring(machine, guard, prior_cursor=prior_cursor)
    publish(machine, guard, packet, model.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert model.start_cursor == cursor
    action(machine, 3, 7, 4)
    machine.write(0x03098738, b'\1')
    publish(machine, guard, model.CONTROL, model.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    # Original ROM routine pads and consumes the retained native ring cursor.
    machine.write(0x03093E00, b'\1')
    machine.write(ring, struct.pack('<4HI', model.CAPACITY, 8, cursor,
                                   (cursor + 8) % model.CAPACITY, buffer))
    machine.write(buffer + cursor, machine.read(model.SOURCE, 8))
    machine.write(0x0309871D, bytes(14))
    execute_original(machine, 0x14676, 0x14682)
    machine.write(0x0309813C, bytes(0x68))
    execute_original(machine, 0x03CD89E4, 0x14682)
    end = (cursor + 14) % model.CAPACITY
    assert machine.read(ring, 12) == struct.pack('<4HI', model.CAPACITY, 0, end, end, buffer)
    machine.write(0x0307EBAC, struct.pack('<IHH', model.SOURCE, 8, 8))
    publish(machine, guard, model.DATA, model.DATA_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert machine.dsp_mailbox.reply == (0x02B7, 10)


@pytest.mark.parametrize('mutation', ['position', 'amount', 'allocation', 'missing-update'])
def test_reused_cursor_cannot_authorize_stale_nonempty_or_different_ring(guarded, mutation):
    machine, guard = guarded
    model, packet, ring, buffer, cursor = ready_reused_ring(machine, guard)
    if mutation == 'position': machine.write(ring + 4, struct.pack('<2H', cursor + 14, cursor + 14))
    elif mutation == 'amount': machine.write(ring + 2, struct.pack('<3H', 1, cursor, cursor + 1))
    elif mutation == 'allocation': machine.w32(ring + 8, buffer + 4)
    else: model.superseded_generation = 0
    source_words(machine, guard, packet, model.START_SOURCES)
    with pytest.raises(Trap, match='new empty native ring'):
        guard.staged(packet)
    assert model.starts == 1


def test_restored_pending_update_retains_request_generation_and_delayed_completion(guarded, tmp_path):
    machine, guard = guarded
    model = stopped_request(machine, guard, 255)
    release(machine, guard, model)
    sound, slot = copied_update(machine, guard, model)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(1)
    path = tmp_path / 'native-update-pending.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        restored_sound = clone.factory_fallback.sound_resources
        assert restored_sound.update_tokens[slot]['generation'] == (1, 255)
        assert restored.superseded == restored.cleanup.completions == 0
        clone.dsp_mailbox.advance(1)
        assert restored.phase == 'idle' and restored.superseded == 1
        assert restored_sound.update_completions == 1 and not restored_sound.update_tokens
        assert restored.cleanup.requests == restored.cleanup.completions == 0
    finally:
        state.dispose(clone)


def test_previous_complete_archive_defaults_new_update_state_and_checks_current_code(guarded, tmp_path):
    machine, guard = guarded
    model, sound = guard.key_sound_stream, machine.factory_fallback.sound_resources
    for name in ('start_cursor', 'start_retained', 'superseded', 'superseded_generation',
                 'cancelled', 'cancelled_generation', 'cancel_candidate', 'fifo', 'read_cursor'):
        delattr(model, name)
    for name in ('update_candidate', 'update_reads', 'updates', 'update_tokens', 'update_completions'):
        delattr(sound, name)
    path = tmp_path / 'previous-key-guard.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        restored_sound = clone.factory_fallback.sound_resources
        assert restored.start_cursor == restored.superseded == restored.superseded_generation == 0
        assert restored.cancelled == restored.cancelled_generation == restored.start_retained == 0
        assert restored.cancel_candidate is None
        assert restored.fifo is None and restored.read_cursor == 0
        assert restored_sound.update_candidate is None and not restored_sound.update_tokens
        assert restored_sound.update_reads == restored_sound.updates == restored_sound.update_completions == 0
        restored_sound.validate()
        address = 0x03C02EF2
        clone.write(address, bytes((clone.read(address, 1)[0] ^ 1,)))
        with pytest.raises(Trap, match='native update code changed'):
            restored_sound.validate()
    finally:
        state.dispose(clone)


def original_cancel_before_data(machine, guard, *, mutation=None, stop=0x03CB515A):
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    model = controlled(machine, guard, 26)
    _, ring, buffer = model.allocation
    machine.write(ring, struct.pack('<4HI', 504, 8, 0, 8, buffer))
    machine.write(buffer, machine.read(model.SOURCE, 8))
    machine.write(0x0307EBAC, struct.pack('<IHH', model.SOURCE, 8, 8))
    machine.w32(0x25D4, 0x1B20)
    machine.w32(0x03093D74, 0x03CD8689)
    machine.write(0x03098737, b'\0')
    machine.write(0x03093E0C, bytes(32))
    machine.write(0x03093E0B, b'\0')
    if mutation == 'id': machine.write(0x03098733, b'\x1b')
    elif mutation == 'bytes': machine.write(buffer, b'\xff')
    elif mutation == 'amount': machine.write(ring + 2, b'\7\0')
    elif mutation == 'task': machine.w32(0x25D4, 0x1B21)
    elif mutation == 'source': machine.write(0x0307EBB2, b'\7\0')
    elif mutation == 'code': machine.write(0x03CD86AC, b'\0\0')

    # Isolate timer service clients; state/action stores, callback dispatch,
    # cancel return and the subsequent original STOP producer stay native.
    def service(uc, address, size, data):
        machine.cpu.return_call(100 if address == 0x03C3B190 else 0)
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original cancellation reached')
        uc.emu_stop()
    hooks = [machine._code_hook(service, address) for address in
             (0x03CC0F1C, 0x03CDB0FC, 0x03C3B190, 0x03CDB0DC)]
    hooks.append(machine._code_hook(reached, stop))
    machine.cpu.set_reg(13, 0x03001000)
    machine.cpu.set_reg(5, 0x03093D6C)
    machine.cpu.branch(0x03CB5155)
    try:
        assert machine.run(1, quantum=1000) == 'original cancellation reached'
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
        if mutation == 'code': machine.write(0x03CD86AC, machine.firmware.data[0x2d86ac:0x2d86ae])
    return model


def test_original_callback_cancels_unconsumed_request_then_real_stop_cleanup_and_release(guarded):
    machine, guard = guarded
    model = original_cancel_before_data(machine, guard)
    assert model.cancel_candidate['returned'] and model.cancelled == 0
    assert machine.read(0x03098714, 2) == b'\1\10'
    assert machine.read(0x03093DA4, 2) == b'\1\0'
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    execute_original(machine, 0x146E2, 0x1471A)
    execute_original(machine, 0x1466A, 0x14676)
    machine.write(0x03093DA4, b'\0')
    def timer_service(uc, address, size, data):
        if address == 0x03CDB2FC:
            machine.write(machine.cpu.reg(1), b'\0')
        machine.cpu.return_call(0)
    hooks = [machine._code_hook(timer_service, address)
             for address in (0x03CDB2FC, 0x03CC0F1C, 0x03CDB0DC)]
    try:
        execute_original(machine, 0x03CD8CD8, 0x14676)
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
    assert machine.read(0x0309797E, 4) == struct.pack('<2H', *model.STOP)
    assert machine.read(0x03098738, 1) == b'\0'
    publish(machine, guard, model.STOP, model.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert model.cancelled == model.stops == 1 and model.cancel_candidate is None
    assert model.data_frames == model.replies == model.acknowledgements == 0
    assert not model.reply_pending and machine.dsp_mailbox.reply is None
    prepare_cleanup(machine, guard)
    native_enqueue(machine, 26)
    assert model.cleanup.queued == [SLOT]
    machine.write(0x0307EBF8, bytes.fromhex('00830000'))
    publish(machine, guard, model.CLEANUP, tuple(SLOT + 2 * i for i in range(5)))
    machine.dsp_mailbox.advance(2)
    release(machine, guard, model)
    assert model.phase == 'idle' and model.cleanup.completions == model.releases == 1
    assert model.cancelled == 1 and model.superseded == 0


@pytest.mark.parametrize('mutation', ['id', 'bytes', 'amount', 'task', 'source', 'code'])
def test_original_callback_cannot_cancel_changed_request_ring_or_provenance(guarded, mutation):
    machine, guard = guarded
    with pytest.raises(Trap, match='cancellation'):
        original_cancel_before_data(machine, guard, mutation=mutation)
    assert guard.key_sound_stream.cancel_candidate is None
    assert guard.key_sound_stream.cancelled == guard.key_sound_stream.stops == 0


@pytest.mark.parametrize('mutation', ['cleanup', 'reply'])
def test_update_completion_cannot_take_new_cleanup_or_reply_ownership(guarded, mutation):
    machine, guard = guarded
    model = stopped_request(machine, guard, 9)
    release(machine, guard, model)
    sound, slot = copied_update(machine, guard, model)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    if mutation == 'cleanup': model.cleanup.queued.append(slot + 4)
    else: model.reply_pending = True
    with pytest.raises(Trap, match='matching superseded generation'):
        machine.dsp_mailbox.advance(2)
    assert model.superseded == 0 and model.phase == 'released'


@pytest.mark.parametrize('cursor', [0, 490])
def test_retained_prefix_produces_nonterminal_then_padded_terminal_through_native_ring(guarded, cursor):
    machine, guard = guarded
    model = stopped_request(machine, guard, 9)
    release(machine, guard, model)
    sound, slot = copied_update(machine, guard, model)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(2)
    # Isolate the preceding proved callback STOP: its known eight-byte prefix
    # stays in guest RAM. Live physical burst covers production of this state.
    model.cancelled_generation = model.starts
    model.fifo = machine.read(model.SOURCE, 8)
    model.read_cursor = cursor
    packet = start_request(machine, guard, 10)
    _, ring, buffer = model.allocation
    for index, value in enumerate(model.fifo):
        machine.write(buffer + (cursor + index) % model.CAPACITY, bytes((value,)))
    machine.write(ring, struct.pack('<4HI', 504, 8, cursor, (cursor + 8) % 504, buffer))
    publish(machine, guard, packet, model.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert model.start_retained == 8 and len(model.fifo) == 16
    action(machine, 3, 7, 4)
    machine.write(0x03098738, b'\1')
    publish(machine, guard, model.CONTROL, model.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    machine.write(0x03093E00, b'\1')
    execute_original(machine, 0x14676, 0x14682)
    for index, value in enumerate(model.fifo):
        machine.write(buffer + (cursor + index) % model.CAPACITY, bytes((value,)))
    machine.write(ring, struct.pack('<4HI', 504, 16, cursor, (cursor + 16) % 504, buffer))
    machine.write(0x0307EBAC, struct.pack('<IHH', model.SOURCE, 8, 8))
    for remaining in (2, 0):
        pending = model.fifo
        expected = (0x093C, *struct.unpack('<7H', pending[:14].ljust(14, b'\0')), 0x0400)
        machine.write(0x0309813C, bytes(0x68))
        execute_original(machine, 0x03CD89E4, 0x14682)
        publish(machine, guard, expected, model.DATA_SOURCES)
        machine.dsp_mailbox.advance(2)
        assert len(model.fifo) == remaining
        if remaining:
            assert model.phase == 'controlled' and not model.reply_pending
            assert machine.dsp_mailbox.reply is None
        else:
            assert model.phase == 'reply' and machine.dsp_mailbox.reply == (0x02B7, 10)
    assert model.data_frames == 3 and model.replies == 2
    assert model.read_cursor == (cursor + 28) % 504


def test_complete_archive_retains_pending_original_callback_and_rebuilds_owned_hooks(guarded, tmp_path):
    machine, guard = guarded
    model = original_cancel_before_data(machine, guard, stop=0x03CD86DA)
    assert model.cancel_candidate and not model.cancel_candidate['returned']
    path = tmp_path / 'native-cancel-return-pending.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        assert restored.cancel_candidate == model.cancel_candidate
        assert restored.fifo == model.fifo and restored.read_cursor == model.read_cursor
        def service(uc, address, size, data): clone.cpu.return_call(0)
        def reached(uc, address, size, data):
            clone.pending = ('stop', 'restored original callback returned')
            uc.emu_stop()
        hooks = [clone._code_hook(service, address) for address in (0x03CC0F1C, 0x03CDB0DC)]
        hooks.append(clone._code_hook(reached, 0x03CB515A))
        try:
            assert clone.run(1, quantum=1000) == 'restored original callback returned'
        finally:
            for hook in hooks: clone.uc.hook_del(hook)
        assert restored.cancel_candidate['returned'] and restored.cancelled == 0
        assert restored.cancel_candidate['generation'] == 1 and restored.request_id == 26
        assert machine.factory_fallback.sound_resources.hooks != clone.factory_fallback.sound_resources.hooks
    finally:
        state.dispose(clone)


def original_stop_while_callback_suspended(machine, guard):
    """Execute the real STOP producer on a distinct task stack."""
    model = guard.key_sound_stream
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    execute_original(machine, 0x146E2, 0x1471A)
    execute_original(machine, 0x1466A, 0x14676)
    machine.write(0x03093DA4, b'\0')  # Isolated delivery of the armed action6.
    def timer_service(uc, address, size, data):
        if address == 0x03CDB2FC:
            machine.write(machine.cpu.reg(1), b'\0')
        machine.cpu.return_call(0)
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original overlapping STOP finished')
        uc.emu_stop()
    hooks = [machine._code_hook(timer_service, address)
             for address in (0x03CDB2FC, 0x03CC0F1C, 0x03CDB0DC)]
    hooks.append(machine._code_hook(reached, 0x14676))
    machine.cpu.set_reg(13, 0x03002000)
    machine.cpu.set_reg(14, 0x14677)
    machine.cpu.branch(0x03CD8CD9)
    try:
        assert machine.run(1, quantum=1000) == 'original overlapping STOP finished'
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
    assert machine.read(0x0309797E, 4) == struct.pack('<2H', *model.STOP)
    publish(machine, guard, model.STOP, model.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)


@pytest.mark.parametrize('restore', [False, True])
def test_action6_stop_can_complete_before_original_cancel_callback_return(guarded, tmp_path, restore):
    machine, guard = guarded
    model = original_cancel_before_data(machine, guard, stop=0x03CD85E6)
    assert model.cancel_candidate['armed'] and not model.cancel_candidate['returned']
    registers = [machine.cpu.reg(index) for index in range(16)]
    saved_stack = machine.read(registers[13], 24)
    original_stop_while_callback_suspended(machine, guard)
    assert model.cancelled == model.stops == 1
    assert model.data_frames == model.replies == model.acknowledgements == 0
    assert model.cancel_candidate['stopped'] and not model.cancel_candidate['returned']
    clone = None
    if restore:
        path = tmp_path / 'cancel-stop-complete-return-pending.ppst'
        save_state(machine, path)
        clone = load_state(machine, path)
        active = clone
        assert clone.dsp_mailbox.guard.key_sound_stream.cancel_candidate == model.cancel_candidate
    else:
        active = machine
    active.write(registers[13], saved_stack)  # Restore the isolated suspended task frame.
    for index, value in enumerate(registers[:15]): active.cpu.set_reg(index, value)
    active.cpu.branch(registers[15] | 1)
    def service(uc, address, size, data): active.cpu.return_call(0)
    def reached(uc, address, size, data):
        active.pending = ('stop', 'original suspended cancellation returned')
        uc.emu_stop()
    hooks = [active._code_hook(service, 0x03CDB0DC),
             active._code_hook(reached, 0x03CB515A)]
    try:
        assert active.run(1, quantum=1000) == 'original suspended cancellation returned'
        restored = active.dsp_mailbox.guard.key_sound_stream
        assert restored.cancel_candidate is None
        assert restored.cancelled == restored.stops == 1
        assert restored.data_frames == restored.replies == restored.acknowledgements == 0
    finally:
        for hook in hooks: active.uc.hook_del(hook)
        if clone is not None: state.dispose(clone)


@pytest.mark.parametrize('mutation', ['missing_arm', 'request', 'generation', 'return', 'replay', 'code', 'literal'])
def test_overlapping_stop_requires_exact_original_arm_witness(guarded, mutation):
    machine, guard = guarded
    model = original_cancel_before_data(machine, guard, stop=0x03CD85E6)
    if mutation == 'missing_arm':
        model.cancel_candidate['armed'] = False
        with pytest.raises(Trap, match='acknowledged terminal'):
            original_stop_while_callback_suspended(machine, guard)
        assert model.cancelled == 0
        return
    model.cancel_candidate['armed'] = False
    if mutation == 'request': machine.write(0x03098733, b'\x1b')
    elif mutation == 'generation': model.cancel_candidate['generation'] = 2
    elif mutation == 'return': machine.w32(machine.cpu.reg(13) + 4, 0x03CD8E01)
    elif mutation == 'replay': model.cancel_candidate['armed'] = True
    elif mutation == 'code': machine.write(0x03CD85DC, b'\0\0')
    elif mutation == 'literal': machine.w32(0x03CD8614, 0x03093DB0)
    machine.cpu.branch(0x03CD85E5)
    try:
        with pytest.raises(Trap, match='cancellation|native code changed'):
            model.cancel_armed(None, 0x03CD85E4, 2, None)
        assert model.cancelled == model.stops == 0
    finally:
        if mutation == 'code': machine.write(0x03CD85DC, machine.firmware.data[0x2d85dc:0x2d85de])
        if mutation == 'literal': machine.write(0x03CD8614, machine.firmware.data[0x2d8614:0x2d8618])
