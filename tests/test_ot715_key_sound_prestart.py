"""Original state1 cancellation can queue RELEASE without a START or STOP.

These bounded fixtures isolate the original cancellation/dispatcher instructions;
they do not claim a reset boot, real timer delivery or a recovered DSP response.
"""
import struct

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot715.state import dispose
from ot715.key_sound_resources import PACKED_PARAMETERS

from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import start_request, publish, source_words


def cancel_before_start(machine, guard, *, native_state=1, request_id=1,
                        retained_cursor=None, cancelled_prefix=False):
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    # The packed producer has not published its START or copied source bytes.
    start_request(machine, guard, request_id=request_id)
    if retained_cursor is not None:
        model = guard.key_sound_stream
        model.starts = model.controls = model.stops = model.releases = 1
        model.superseded = model.superseded_generation = 1
        model.cancelled = model.cancelled_generation = int(cancelled_prefix)
        model.row_generation = 1
        model.read_cursor = retained_cursor
        model.allocation, _ = model._allocation()
        model.fifo = PACKED_PARAMETERS if cancelled_prefix else b''
        machine.factory_fallback.key_sound_resources.packed += 1
        _, ring, buffer = model.allocation
        pending = model.fifo
        machine.write(ring, struct.pack('<4HI', model.CAPACITY, len(pending),
            retained_cursor, (retained_cursor + len(pending)) % model.CAPACITY, buffer))
        for index, value in enumerate(pending):
            machine.write(buffer + (retained_cursor + index) % model.CAPACITY, bytes((value,)))
    machine.write(0x03098734, bytes(6))
    machine.write(0x03098735, b'\1')
    machine.write(0x03098739, b'\1')
    machine.write(0x03094FA4, b'\0\1')
    machine.write(0x0307EB6C, b'\1')
    machine.write(0x03093DA4, bytes(2))
    machine.w32(0x25D4, 0x1B20)
    machine.w32(0x03093D74, 0x03CD8689)
    machine.write(0x03093E0C, bytes(32))
    machine.write(0x03093E0B, b'\0')

    # Isolate external timer clients. The state table, action6 arm/stores,
    # actual callback branch and return execute unchanged external bytes.
    def service(uc, address, size, data):
        machine.cpu.return_call(100 if address == 0x03C3B190 else 0)

    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original prestart cancellation returned')
        uc.emu_stop()

    hooks = [machine._code_hook(service, address) for address in
             (0x03CC0F1C, 0x03CDB0FC, 0x03C3B190, 0x03CDB0DC, 0x03CDBA1C)]
    hooks.append(machine._code_hook(reached, 0x03CB515A))
    try:
        # Isolate a native request descriptor, then execute original setup
        # and its real action6 enqueue-return witness before cancellation.
        packet = 0x03001200
        machine.write(packet, bytes(0x20))
        machine.w32(packet + 0x14, 5000)
        machine.write(packet + 0x18, bytes((0, 255, 255, request_id)))
        machine.w32(0x03093D6C, packet)
        machine.cpu.set_reg(13, 0x03001000)
        machine.cpu.set_reg(14, 0x03CB515B)
        machine.cpu.set_reg(5, 0x03093D6C)
        machine.cpu.branch(0x03CD8625)
        assert machine.run(1, quantum=1000) == 'original prestart cancellation returned'
        assert guard.key_sound_stream.prestart_setup is not None
        # The replacement's pack may already overwrite the same known row.
        machine.factory_fallback.key_sound_resources.packed += 1
        machine.write(0x03098714, bytes((1, native_state)))
        machine.cpu.set_reg(13, 0x03001000)
        machine.cpu.set_reg(5, 0x03093D6C)
        machine.cpu.branch(0x03CB5155)
        assert machine.run(1, quantum=1000) == 'original prestart cancellation returned'
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
    return guard.key_sound_stream


def original_release(machine, guard):
    model = guard.key_sound_stream
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    machine.write(0x03093E78, b'\0')
    machine.write(0x03093E7C, bytes(32))
    execute_original(machine, 0x146E2, 0x1471A)
    # The real action6 caller removes its pending flag before invoking the
    # dispatcher. Only the notification endpoint is isolated below.
    machine.write(0x03093DA4, b'\0')
    calls = []

    def notify(uc, address, size, data):
        calls.append((address, machine.cpu.reg(0)))
        machine.cpu.return_call(0)

    hooks = [machine._code_hook(notify, address) for address in
             (0x03CDBA1C, 0x03CDBA4C)]
    try:
        execute_original(machine, 0x03CD8CD8, 0x14676)
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)

    assert calls == [(0x03CDBA1C, 1)]
    assert machine.read(0x03098714, 2) == b'\1\0'
    assert machine.read(0x03093FA4, 8) == struct.pack('<4H', *model.RELEASE)
    assert machine.read(0x0309813C, 2) == b'\1\4'
    assert machine.u32(0x03098140) == 0x03093FA4
    assert machine.read(0x03098144, 1) == b'\4'


def test_original_state1_cancel_queues_release_without_start_stop_or_audio_owner(guarded):
    machine, guard = guarded
    model = cancel_before_start(machine, guard)
    mailbox = machine.dsp_mailbox
    assert machine.read(0x03098714, 2) == b'\1\10'
    assert machine.read(0x03098737, 2) == b'\1\0'
    assert machine.read(0x03093DA4, 2) == b'\1\0'
    assert model.prestart_setup['generation'] == model.prestart_cancel['generation'] == 1
    assert machine.factory_fallback.key_sound_resources.packed == 2
    original_release(machine, guard)
    # Original CC193C sees the absent format-zero audio-clock owner and does
    # not decrement the other owner or fabricate a sound completion.
    assert machine.read(0x03094FA4, 2) == b'\0\1'
    assert machine.read(0x0307EB6C, 1) == b'\1'
    assert model.starts == model.controls == model.data_frames == model.stops == 0
    assert model.replies == model.acknowledgements == model.releases == 0
    assert mailbox.boot_stream_completions == mailbox.stream_stop_completions == 0
    assert mailbox.reply is None


def test_original_state2_cancel_table_returns_without_arming_state8(guarded):
    machine, guard = guarded
    model = cancel_before_start(machine, guard, native_state=2)
    assert machine.read(0x03098714, 2) == b'\1\2'
    assert machine.read(0x03098737, 2) == bytes(2)
    assert model.starts == model.stops == model.releases == 0
    assert model.prestart_cancel is None


@pytest.mark.parametrize('cursor', [0, 14, 500])
@pytest.mark.parametrize('prefix', [False, True])
def test_original_prestart_setup_and_cancel_reuse_only_the_terminal_owned_ring(guarded, cursor, prefix):
    machine, guard = guarded
    model = cancel_before_start(machine, guard, retained_cursor=cursor, cancelled_prefix=prefix)
    assert model.prestart_setup['allocation'] == model.allocation
    assert model.prestart_cancel['armed'] and model.prestart_cancel['returned']
    assert model.prestart_setup['generation'] == model.prestart_cancel['generation'] == 2
    original_release(machine, guard)
    source_words(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    # RELEASE retires the new prestart request only. No B7 or extra STOP is
    # fabricated for either the retained prefix or the unstarted replacement.
    before = model.starts, model.stops, model.releases, model.replies, model.acknowledgements
    publish(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert model.prestart_cancellations == model.prestart_releases == 1
    assert before == (model.starts, model.stops, model.releases, model.replies, model.acknowledgements)
    assert model.prestart_setup is model.prestart_cancel is None


@pytest.mark.parametrize('mutation', ['cancel_generation', 'terminal_generation', 'allocation',
    'read_cursor', 'prefix', 'amount', 'write_cursor'])
def test_retained_prestart_ring_rejects_unowned_or_changed_cancelled_prefix(guarded, mutation):
    from ot715.key_sound_prestart import _source
    machine, guard = guarded
    model = cancel_before_start(machine, guard, retained_cursor=500, cancelled_prefix=True)
    _, ring, buffer = model.allocation
    if mutation == 'cancel_generation': model.cancelled_generation = 0
    elif mutation == 'terminal_generation': model.superseded_generation = 0
    elif mutation == 'allocation': model.allocation = (model.allocation[0] + 4, ring, buffer)
    elif mutation == 'read_cursor': model.read_cursor = 498
    elif mutation == 'prefix': machine.write(buffer + 500, b'\xff')
    elif mutation == 'amount': machine.write(ring + 2, b'\x07\0')
    elif mutation == 'write_cursor': machine.write(ring + 6, b'\x05\0')
    with pytest.raises(Trap, match='owned ring origin'):
        _source(model, 1)


def test_prestart_observer_does_not_claim_startup_before_any_key_row(guarded):
    machine, guard = guarded
    model = guard.key_sound_stream
    machine.write(0x03098714, b'\1\1')
    assert machine.factory_fallback.key_sound_resources.packed == 0
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    model.cancel_started(None, 0x03CD86AA, 2, None)
    assert model.prestart_setup is model.prestart_cancel is None
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))


def test_prestart_release_uses_delayed_transport_preserving_replacement_and_startup(guarded):
    machine, guard = guarded
    model = cancel_before_start(machine, guard)
    original_release(machine, guard)
    mailbox = machine.dsp_mailbox
    # Isolate the previously completed startup counters, independent of this
    # original key producer's cancellation and actual delayed transfer.
    mailbox.stream_release_completions = guard.stream_release_consumed = 1
    source_words(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    assert guard(model.RELEASE)
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    publish(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    assert model.prestart_cancellations == 1 and model.prestart_releases == 0
    assert model.row_generation == 1
    mailbox.advance(1)
    assert model.prestart_releases == 0 and mailbox.reply is None
    mailbox.advance(1)
    assert model.prestart_releases == 1 and model.inflight is None
    assert model.prestart_setup is model.prestart_cancel is None
    assert model.phase == 'idle'
    assert model.starts == model.controls == model.stops == model.releases == 0
    assert model.data_frames == model.replies == model.acknowledgements == 0
    assert mailbox.stream_release_completions == guard.stream_release_consumed == 1
    assert mailbox.sound_cleanup_completions == guard.sound_endpoint.acknowledgements == 1
    assert mailbox.reply is None
    source_words(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    with pytest.raises(Trap, match='first acknowledged startup cleanup'):
        guard.staged(model.RELEASE)
    # Publication of the already packed replacement is isolated here. Its
    # generation2 remains fresh; no additional tone pack is needed to accept it.
    replacement = start_request(machine, guard, request_id=2)
    machine.factory_fallback.key_sound_resources.packed -= 1
    assert machine.factory_fallback.key_sound_resources.packed == 2
    publish(machine, guard, replacement, model.START_SOURCES)
    mailbox.advance(2)
    assert model.starts == 1 and model.request_id == 2 and model.row_generation == 2
    assert model.prestart_releases == 1


@pytest.mark.parametrize('mutation', ['missing_setup','missing_cancel','unarmed','returned_replay',
                                     'generation','packed','row_replay','request','source','offset',
                                     'ring','action6','action7','deadline','owner','code','setup_code','word_source'])
def test_prestart_release_rejects_missing_changed_or_replayed_provenance(guarded, mutation):
    machine, guard = guarded
    model = cancel_before_start(machine, guard)
    original_release(machine, guard)
    if mutation == 'missing_setup': model.prestart_setup = None
    elif mutation == 'missing_cancel': model.prestart_cancel = None
    elif mutation == 'unarmed': model.prestart_cancel['armed'] = False
    elif mutation == 'returned_replay': model.prestart_cancel['released'] = True
    elif mutation == 'generation': model.prestart_cancel['generation'] += 1
    elif mutation == 'packed': machine.factory_fallback.key_sound_resources.packed = 0
    elif mutation == 'row_replay': model.row_generation = 1
    elif mutation == 'request': machine.write(0x03098733, b'\2')
    elif mutation == 'source': machine.write(model.SOURCE, b'\xff')
    elif mutation == 'offset': machine.write(0x0307EBB2, b'\1\0')
    elif mutation == 'ring': machine.write(model.prestart_cancel['allocation'][1] + 2, b'\1\0')
    elif mutation == 'action6': machine.write(0x03093DA4, b'\1')
    elif mutation == 'action7': machine.write(0x03093DA5, b'\1')
    elif mutation == 'deadline': machine.w32(0x03093DAC, 104)
    elif mutation == 'owner': machine.write(0x03094FA4, b'\1')
    address = 0x03CD865C if mutation == 'setup_code' else 0x03CD86AA
    original = machine.read(address, 1)
    if mutation in ('code','setup_code'): machine.write(address, bytes((original[0]^1,)))
    source_words(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    if mutation == 'word_source': guard.transmitted_words[0] = (model.RELEASE_SOURCES[0] + 2, model.RELEASE[0])
    try:
        with pytest.raises(Trap):
            guard.staged(model.RELEASE)
    finally:
        if mutation in ('code','setup_code'): machine.write(address, original)
    assert model.inflight is None and model.prestart_cancellations == model.prestart_releases == 0
    assert model.starts == model.stops == model.releases == 0
    assert machine.dsp_mailbox.reply is None


@pytest.mark.parametrize('reserved', [False, True])
@pytest.mark.parametrize('retained_prefix', [False, True])
def test_prestart_original_witness_and_delayed_reservation_survive_complete_state(
        guarded, tmp_path, reserved, retained_prefix):
    machine, guard = guarded
    model = cancel_before_start(machine, guard, retained_cursor=500 if retained_prefix else None,
                                cancelled_prefix=retained_prefix)
    counters = model.starts, model.stops, model.releases, model.replies
    original_release(machine, guard)
    if reserved:
        publish(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
        machine.dsp_mailbox.advance(1)
    path = tmp_path/'prestart.ppst'
    save_state(machine, path, slot=1)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        restored_key = clone.factory_fallback.key_sound_resources
        assert restored_key.pointers == machine.factory_fallback.key_sound_resources.pointers
        assert restored_key.pointers[8] != restored_key.pointers[9]
        restored_key.validate()
        assert restored.prestart_cancel == model.prestart_cancel
        assert restored.prestart_setup == model.prestart_setup
        if not reserved:
            publish(clone, clone.dsp_mailbox.guard, restored.RELEASE, restored.RELEASE_SOURCES)
        clone.dsp_mailbox.advance(1 if reserved else 2)
        assert restored.prestart_releases == restored.prestart_cancellations == 1
        assert restored.inflight is restored.prestart_cancel is restored.prestart_setup is None
        assert counters == (restored.starts, restored.stops, restored.releases, restored.replies)
        assert clone.dsp_mailbox.reply is None
    finally:
        dispose(clone)


def test_previous_complete_archive_defaults_prestart_witnesses_without_authorization(guarded, tmp_path):
    machine, guard = guarded
    model = guard.key_sound_stream
    for name in ('prestart_setup','prestart_cancel','prestart_cancellations','prestart_releases',
                 'prestart_update','prestart_update_completions','prestart_released'):
        delattr(model, name)
    path = tmp_path/'previous-key-stream.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        assert restored.prestart_setup is restored.prestart_cancel is None
        assert restored.prestart_cancellations == restored.prestart_releases == 0
        assert restored.prestart_update is None and restored.prestart_update_completions == 0
        assert restored.prestart_released is None
        assert not restored.handles(restored.RELEASE)
    finally:
        dispose(clone)
