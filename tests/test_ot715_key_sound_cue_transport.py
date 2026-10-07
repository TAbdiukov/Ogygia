"""Fitted1709 audio follows consumed native bytes and the board-clock gate."""
import struct

import pytest

from phoneemu.audio.host import HostAudio
from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_key_sound_stream import ALLOCATION, action, publish, start_request
from test_ot715_key_sound_update import copied_update, release
from test_ot715_c_sound_state import cancel_original_callback


def cue_controlled(machine, guard, *, request_id=1):
    stream = guard.key_sound_stream
    packet = start_request(machine, guard, request_id)
    machine.write(stream.SOURCE, CUE_PACKED_PARAMETERS)
    key = machine.factory_fallback.key_sound_resources
    key.last_selector, key.last_source = 1, CUE_PACKED_PARAMETERS
    publish(machine, guard, packet, stream.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    action(machine, 3, 7, 4)
    machine.write(0x03098738, b'\1')
    publish(machine, guard, stream.CONTROL, stream.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    return stream


def consume_frame(machine, guard, stream):
    """Supply isolated native ring-consumed state; no acoustic shortcut."""
    _, ring, buffer = ALLOCATION
    pending = stream.fifo
    payload = pending[:14].ljust(14, b'\0')
    end = (stream.read_cursor + 14) % stream.CAPACITY
    remaining = max(0, len(pending)-14)
    for index, value in enumerate(payload):
        machine.write(buffer+(stream.read_cursor+index) % stream.CAPACITY, bytes((value,)))
    machine.write(ring, struct.pack('<4HI', 504, remaining, end, (end+remaining) % 504, buffer))
    machine.write(0x0307EBAC, struct.pack('<IHH', stream.SOURCE, 8, 8))
    machine.write(0x0309871D, bytes(14))
    packet = (0x093C, *struct.unpack('<7H', payload), 0x0400)
    publish(machine, guard, packet, stream.DATA_SOURCES)
    machine.dsp_mailbox.advance(2)
    return packet


def test_cue_gate_uses_virtual_ticks_and_no_success_until_all_current_data(guarded, monkeypatch):
    machine, guard = guarded
    outputs = []
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip',
        lambda sink, pcm, rate, **options: outputs.append((pcm, rate, options)) or True)
    stream = cue_controlled(machine, guard)
    box = machine.dsp_mailbox
    assert outputs == [] and stream.playback_ticks == 0
    consume_frame(machine, guard, stream)
    assert len(outputs) == 1 and any(outputs[0][0])
    assert stream.audio_data == CUE_PACKED_PARAMETERS and stream.playback_ticks == 139
    assert len(outputs[0][0]) // 2 == 2999  # Fitted136ms host extent at22050Hz.
    assert box.sound_due == stream.audio_epoch + 139 and stream.replies == 0
    box.advance(138)
    assert box.reply is None and stream.replies == 0
    box.advance(1)
    assert box.reply == (0x02B7, 1) and stream.replies == 1
    assert stream.acknowledgements == stream.stops == stream.releases == 0
    assert stream.audio_pending  # Host presentation tail owns no extra B7.
    stream.validate_audio_state()


@pytest.mark.parametrize('prefix_size', [2, 8])
@pytest.mark.parametrize('old_cue', [False, True])
def test_cancelled_prefix_is_transport_only_and_current_unit_renders_once(
        guarded, monkeypatch, prefix_size, old_cue):
    machine, guard = guarded
    outputs = []
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip',
        lambda sink, pcm, rate, **options: outputs.append(pcm) or True)
    if old_cue:
        stream = cue_controlled(machine, guard, request_id=9)
    else:
        from test_ot715_key_sound_stream import controlled
        stream = controlled(machine, guard, request_id=9)
    old = stream.source[-prefix_size:]
    # The preceding native feeder may have consumed a prefix without current
    # DATA. This fixture isolates its known retained suffix before the actual
    # cancellation callback and real STOP/RELEASE/1918 parameter completion.
    stream.fifo = old
    _, ring, buffer = ALLOCATION
    machine.write(buffer, old)
    machine.write(ring, struct.pack('<4HI', 504, len(old), 0, len(old), buffer))
    machine.write(0x0307EBAC, struct.pack('<IHH', stream.SOURCE, 8, 8))
    cancel_original_callback(machine, stream)
    action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    publish(machine, guard, stream.STOP, stream.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    release(machine, guard, stream)
    machine.write(0x0307EBA7, b'\12')  # Original next-ID store preceding1918.
    _, slot = copied_update(machine, guard, stream)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot+2))
    machine.dsp_mailbox.advance(2)
    assert stream.phase == 'idle' and stream.cancelled_generation == stream.superseded_generation == 1
    assert outputs == []
    packet = start_request(machine, guard, request_id=10)
    machine.write(stream.SOURCE, CUE_PACKED_PARAMETERS)
    key = machine.factory_fallback.key_sound_resources
    key.last_selector, key.last_source = 1, CUE_PACKED_PARAMETERS
    machine.write(ring, struct.pack('<4HI', 504, len(old), 0, len(old), buffer))
    publish(machine, guard, packet, stream.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    action(machine, 3, 7, 4)
    machine.write(0x03098738, b'\1')
    publish(machine, guard, stream.CONTROL, stream.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert stream.fifo == old+CUE_PACKED_PARAMETERS
    consume_frame(machine, guard, stream)
    if prefix_size == 8:
        assert stream.audio_data == CUE_PACKED_PARAMETERS[:6] and outputs == []
        stream.validate_audio_state()
        consume_frame(machine, guard, stream)
    assert stream.audio_data == CUE_PACKED_PARAMETERS and len(outputs) == 1
    assert stream.audio_source_offset == prefix_size and stream.playback_ticks == 139
    assert machine.dsp_mailbox.sound_due == stream.audio_epoch+139
    stream.validate_audio_state()


def test_received_start_seed_cannot_change_before_any_data(guarded):
    machine, guard = guarded
    stream = cue_controlled(machine, guard)
    assert stream.audio_epoch is None and stream.audio_data == b''
    stream.excitation_seed ^= 1
    with pytest.raises(ValueError, match='audio ownership'):
        stream.validate_audio_state()


def test_pending_start_archive_keeps_constructor_seed_until_native_receipt(guarded, tmp_path):
    from phoneemu.savestates import save_state, load_state
    from ot715 import state
    machine, guard = guarded
    stream = guard.key_sound_stream
    packet = start_request(machine, guard, request_id=7)
    publish(machine, guard, packet, stream.START_SOURCES)
    assert stream.phase == 'idle' and stream.starts == 0 and stream.request_id == 7
    assert stream.excitation_seed == 0x715C
    archive = tmp_path/'pending-start.ppst'
    save_state(machine, archive)
    clone = load_state(machine, archive)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        assert restored.excitation_seed == 0x715C and restored.starts == 0
        clone.dsp_mailbox.advance(2)
        assert restored.phase == 'started' and restored.starts == 1
        assert restored.excitation_seed == restored._seed(1, 7)
    finally:
        state.dispose(clone)
