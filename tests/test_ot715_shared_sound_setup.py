"""Shared setup follows its current published message, before a replacement.

These fixtures retain the actual key publication and RF source ownership, then
execute the original shared setup instructions with declared timer services.
They do not claim a fresh reset or synthesize sound/mailbox completion.
"""
from copy import deepcopy
import struct

import pytest

from ot715 import key_sound_prestart
from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_publication import (
    native_publication, preempted_receiver, receiver_after_retirement,
)
from test_ot715_melody_stream import descriptor as melody_descriptor
from test_ot715_file_sound_prestart import prepared  # noqa: F401


def pending_replacement(machine, guard, kind):
    """Observe a real descriptor-copy boundary without replacing driver data."""
    if kind == 'seq':
        stream = guard.melody_stream
        descriptor = melody_descriptor(source=0x90A3A307)
        guard.sound_endpoint.started = True
    else:
        stream = guard.vox_stream
        descriptor = struct.pack('<IBBBBHBB', 0x90A3A326, 1, 2, 0, 1, 0xFFFF, 1, 0)
        for address, original in machine.factory_fallback._activation_clock_guards:
            if address < 0x03A00000:
                machine.write(address, original)
    machine.write(0x0307EBDC, descriptor)
    machine.cpu.branch(0x03C04229)
    machine.cpu.set_reg(5, 0x0307EB84)
    machine.cpu.set_reg(6, 0x0307EBE8)
    stream.observe_request(machine.uc, 0x03C04228, 2, None)
    assert stream.pending_descriptor == descriptor
    return stream, descriptor


def shared_key_setup(guarded, *, kind='seq', published=True):
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    key, radio, box = native_publication(machine, guard, returned=published)
    replacement, descriptor = pending_replacement(machine, guard, kind)
    receiver = receiver_after_retirement if published else preempted_receiver
    receiver(machine, guard, key, radio, box)
    machine.write(0x03094FA3, bytes(3))
    machine.write(0x0307EB6C, b'\0')
    machine.write(0x0307EBE1, bytes((1 if kind == 'seq' else 2,)))
    return machine, guard, key, replacement, descriptor, radio, box


def execute_setup(machine):
    """Execute original CD8624 setup and its real action6 arm return."""
    # Explicit fixture endpoints: timer client selection, enqueue status,
    # current frame and notification. Driver/code/message bytes are unchanged.
    hooks = []
    def service(uc, address, size, data):
        machine.cpu.return_call(100 if address == 0x03C3B190 else 0)
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original shared setup returned')
        uc.emu_stop()
    for address in (0x03CC0F1C, 0x03CDB0FC, 0x03C3B190, 0x03CDB0DC, 0x03CDBA1C):
        hooks.append(machine._code_hook(service, address))
    hooks.append(machine._code_hook(returned, key_sound_prestart.CALLER - 1))
    try:
        machine.write(0x03093E0B, b'\0')
        machine.write(0x03093E0C, bytes(32))
        machine.cpu.set_reg(13, machine.cpu.reg(13) + 16)
        machine.cpu.set_reg(14, key_sound_prestart.CALLER)
        machine.cpu.set_reg(5, 0x03093D6C)
        machine.cpu.branch(0x03CD8625)
        return machine.run(1, quantum=1000)
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)


@pytest.mark.parametrize('published', [True, False])
def test_original_current_key_setup_precedes_pending_seq_replacement(guarded, published):
    machine, guard, key, replacement, descriptor, _, box = shared_key_setup(
        guarded, published=published)
    assert machine.read(key.SOURCE, 8) == CUE_PACKED_PARAMETERS
    assert machine.read(0x03094FA3, 3) == bytes(3)
    assert machine.read(0x0307EB6C, 1) == b'\0'
    assert execute_setup(machine) == 'original shared setup returned'
    assert key.prestart_setup['generation'] == 1
    assert key.prestart_setup['request'] == 1
    assert key.prestart_publication['phase'] == 'consumed'
    assert replacement.pending_descriptor == descriptor
    assert replacement.prestart_setup is replacement.prestart_cancel is None
    assert replacement.prestart_setups == replacement.prestart_cancellations == replacement.prestart_releases == 0
    assert key.starts == key.data_frames == key.replies == key.acknowledgements == 0
    assert box.reply is None


@pytest.mark.parametrize('mutation', ['message', 'body', 'source', 'request', 'rf-history',
                                     'reset', 'radio-owner', 'clock'])
def test_shared_key_routing_retains_message_source_and_retired_radio_proofs(guarded, mutation):
    machine, guard, key, replacement, _, radio, box = shared_key_setup(guarded)
    token = key.prestart_publication
    if mutation == 'message':
        machine.w32(0x03093D6C, token['node'] + 4)
    elif mutation == 'body':
        machine.write(token['node'] + 24, b'\1')
    elif mutation == 'source':
        machine.write(key.SOURCE, b'\xff')
    elif mutation == 'request':
        machine.write(0x03098733, b'\2')
    elif mutation == 'rf-history':
        radio.history = radio.history[:2] + (radio.history[1],) + radio.history[3:]
    elif mutation == 'reset':
        box.radio_reset_completions = 0
    elif mutation == 'radio-owner':
        machine.write(0x0308432C + 16 * radio.owners[0], b'\1')
    else:
        machine.write(0x0307EB6C, b'\1')
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), deepcopy(token)
    with pytest.raises(Trap):
        machine.factory_fallback.sound_resources.key_cancel(machine.uc, 0x03CD85E4, 2, None)
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), key.prestart_publication)
    assert key.prestart_setup is None and replacement.prestart_setup is None
    assert replacement.prestart_setups == 0 and key.starts == 0


def test_pending_vox_descriptor_does_not_relax_unproved_shared_source_format(guarded):
    machine, guard, key, replacement, descriptor, _, _ = shared_key_setup(guarded, kind='vox')
    with pytest.raises(Trap):
        machine.factory_fallback.sound_resources.key_cancel(machine.uc, 0x03CD85E4, 2, None)
    assert replacement.pending_descriptor == descriptor
    assert key.prestart_setup is replacement.prestart_setup is None
    assert replacement.prestart_setups == 0 and key.starts == 0


def test_setup_message_probe_is_read_only_before_strict_key_admission(guarded):
    machine, _, key, replacement, descriptor, _, _ = shared_key_setup(guarded)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), deepcopy(key.prestart_publication)
    assert key_sound_prestart.owns_setup_message(key, 0x03CD85E4)
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), key.prestart_publication)
    assert key.prestart_setup is None and replacement.pending_descriptor == descriptor


def test_real_file_setup_uses_existing_file_proof_without_current_key_owner(prepared):
    machine, guard, stream = prepared
    # Import only the declared file setup fixture and its exact boundary; the
    # untouched file source must still belong to the ordinary file observer.
    from test_ot715_file_sound_prestart import STACK
    machine.cpu.branch(0x03CD85E5)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(5, 0x03093D6C)
    machine.cpu.set_reg(4, 103)
    machine.w32(STACK + 4, 0x03CD8687)
    machine.w32(STACK + 12, key_sound_prestart.CALLER)
    machine.factory_fallback.sound_resources.key_cancel(machine.uc, 0x03CD85E4, 2, None)
    assert stream.prestart_setup is not None and stream.prestart_setups == 1
    assert guard.key_sound_stream.prestart_setup is None


def pending_wake_setup(guarded):
    """Retain the complete prior C/RF origin before its new file setup."""
    from test_ot715_melody_wake import wake_request
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    stream, _, box = wake_request(machine, guard)
    descriptor = stream.pending_descriptor
    message = 0x03001200
    body = bytearray(22)
    body[:10] = bytes.fromhex('1c0014002800092a0000')
    body[14:18] = (5208).to_bytes(4, 'little')
    body[18:] = bytes((0, 255, 255, 2))
    machine.write(message, bytes(6) + body)
    machine.w32(0x03093D6C, message)
    machine.w32(0x03093D74, 0x03CD8689)
    machine.write(0x03098714, b'\1\1')
    machine.write(0x03098738, b'\0')
    machine.write(0x03094FA3, bytes(3))
    machine.write(0x0307EB6C, b'\0')
    machine.write(0x03093DA4, bytes(2))
    machine.write(0x03093DA8, b'\6')
    machine.w32(0x03093DAC, 103)
    machine.w32(0x25D4, 0x1B20)
    stack = 0x03001000
    machine.cpu.set_reg(13, stack)
    machine.cpu.set_reg(5, 0x03093D6C)
    machine.cpu.set_reg(4, 103)
    machine.cpu.branch(0x03CD85E5)
    machine.w32(stack + 4, 0x03CD8687)
    machine.w32(stack + 12, key_sound_prestart.CALLER)
    return machine, guard, stream, descriptor, box


@pytest.mark.parametrize('prior_preview', [False, True], ids=['first', 'after-preview'])
def test_original_wake_setup_defers_to_its_existing_compound_start_proof(guarded, prior_preview):
    from ot715 import melody_wake
    from test_ot715_melody_wake import audio_action, publish, retire_preview
    if prior_preview:
        retire_preview(*guarded)
    starts_before = int(prior_preview)
    machine, guard, stream, descriptor, box = pending_wake_setup(guarded)
    assert execute_setup(machine) == 'original shared setup returned'
    assert stream.prestart_setup is stream.prestart_cancel is None
    assert stream.prestart_setups == 0 and stream.pending_descriptor == descriptor
    assert stream.starts == starts_before and stream.wake_origin is None
    audio_action(machine, 2, 6, 3)
    publish(machine, guard, box, melody_wake.WAKE_START, melody_wake.SOURCES)
    assert stream.starts == starts_before and stream.inflight == melody_wake.WAKE_START
    box.advance(2)
    assert stream.starts == starts_before + 1 and stream.phase == 'started'
    assert stream.payload == b'' and box.reply is None


@pytest.mark.parametrize('mutation', ['key-release', 'rf-reset', 'rf-generation',
                                     'rf-owner', 'source', 'ring', 'code'])
def test_wake_setup_cannot_borrow_missing_origin_or_changed_live_source(guarded, mutation):
    machine, guard, stream, descriptor, box = pending_wake_setup(guarded)
    restored = None
    if mutation == 'key-release':
        guard.key_sound_stream.prestart_released['returned'] = False
    elif mutation == 'rf-reset':
        box.radio_reset_completions = 0
    elif mutation == 'rf-generation':
        guard.radio_transport.copy_generations += 1
    elif mutation == 'rf-owner':
        radio = guard.radio_transport
        radio.owners = (radio.owners[0] + 1, *radio.owners[1:])
    elif mutation == 'source':
        reader = machine.u32(0x0307EBAC)
        machine.write(reader, b'\xff')
    elif mutation == 'ring':
        control = machine.u32(0x03098718)
        ring = machine.u32(control + 12)
        machine.write(ring + 2, b'\1\0')
        machine.write(ring + 6, b'\1\0')
    else:
        restored = (0x03CD8CD8, machine.read(0x03CD8CD8, 2))
        machine.write(restored[0], b'\0\0')
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    try:
        with pytest.raises(Trap):
            machine.factory_fallback.sound_resources.key_cancel(machine.uc, 0x03CD85E4, 2, None)
        assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
        assert stream.prestart_setups == 0 and stream.pending_descriptor == descriptor
        assert stream.prestart_setup is stream.prestart_cancel is None
        assert stream.starts == 0 and stream.inflight is None
    finally:
        if restored is not None:
            machine.write(*restored)


def test_shared_setup_archive_keeps_key_owner_and_pending_file_separate(guarded, tmp_path):
    from ot715.state import dispose
    from phoneemu.savestates import load_state, save_state
    machine, guard, key, replacement, descriptor, _, _ = shared_key_setup(guarded)
    assert execute_setup(machine) == 'original shared setup returned'
    archive = tmp_path / 'current-key-and-pending-file.ppst'
    save_state(machine, archive)
    clone = load_state(machine, archive)
    try:
        current = clone.dsp_mailbox.guard
        assert current.key_sound_stream.prestart_setup == key.prestart_setup
        assert current.key_sound_stream.prestart_publication == key.prestart_publication
        assert current.melody_stream.pending_descriptor == descriptor
        assert current.melody_stream.prestart_setup is current.melody_stream.prestart_cancel is None
        assert current.key_sound_stream.starts == current.melody_stream.starts == 0
    finally:
        dispose(clone)


def test_later_counts_without_retained_preview_cannot_borrow_wake_setup_origin(guarded):
    machine, _, stream, descriptor, _ = pending_wake_setup(guarded)
    # Balanced counters alone do not prove a prior original file preview.
    stream.starts = stream.controls = stream.stops = stream.releases = 1
    stream.acknowledgements = 1
    for name in ('requests', 'enqueued', 'reserved', 'completions', 'generation'):
        setattr(stream.cleanup, name, 1)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    with pytest.raises(Trap):
        machine.factory_fallback.sound_resources.key_cancel(machine.uc, 0x03CD85E4, 2, None)
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    assert stream.prestart_setups == 0 and stream.pending_descriptor == descriptor
    assert stream.prestart_setup is stream.prestart_cancel is None


def test_deferred_wake_setup_does_not_authorize_later_start_with_reused_rf_owner(guarded):
    from ot715 import melody_wake
    from test_ot715_melody_wake import audio_action, publish
    machine, guard, stream, descriptor, box = pending_wake_setup(guarded)
    machine.write(0x0308432C + 16 * guard.radio_transport.owners[0], b'\1')
    assert execute_setup(machine) == 'original shared setup returned'
    assert stream.prestart_setups == 0 and stream.pending_descriptor == descriptor
    audio_action(machine, 2, 6, 3)
    with pytest.raises(Trap, match='native wake, retired RF'):
        publish(machine, guard, box, melody_wake.WAKE_START, melody_wake.SOURCES)
    assert stream.starts == 0 and stream.inflight is None and stream.wake_origin is None
