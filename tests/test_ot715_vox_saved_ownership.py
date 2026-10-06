"""Saved VOX transfers retain original bytes and cannot restore their own proof."""
import pytest

from phoneemu.savestates import save_state, load_state
from ot715 import state
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_vox_stream import vox, active, data, start  # noqa: F401
from test_ot715_key_sound_stream import publish


def presentation_and_guest(machine, stream):
    return (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000),
            machine.time, machine.dsp_mailbox.snapshot(),
            machine.host_audio.frames_written, dict(machine.host_audio.counts),
            stream.payload, stream.decoded_frames)


def reserved_data(machine, stream):
    active(machine, stream)
    packet = data(machine, stream)
    publish(machine, stream.guard, packet, stream.DATA_SOURCES)
    stream.validate_state()
    return packet


@pytest.mark.parametrize('mutation', ['speech', 'marker', 'trailer', 'operation', 'extent', 'delivered'])
def test_joint_saved_mailbox_and_frame_corruption_is_rejected_without_output(vox, mutation):
    machine, stream = vox
    packet = list(reserved_data(machine, stream))
    if mutation == 'speech':
        packet[3] ^= 1
    elif mutation == 'marker':
        packet[0] ^= 1
    elif mutation == 'trailer':
        packet[-1] ^= 0x4000
    elif mutation == 'operation':
        packet = list(stream.STOP)
    elif mutation == 'extent':
        packet.pop()
    else:
        stream.delivered = True
    box = machine.dsp_mailbox
    stream.inflight = box.active = tuple(packet)
    box.staged = dict(enumerate(packet))
    box.header = len(packet) << 8 | ((box.sequence-1) & 255)
    before = presentation_and_guest(machine, stream)
    with pytest.raises(ValueError, match='ownership is malformed'):
        stream.validate_state()
    assert presentation_and_guest(machine, stream) == before


def test_saved_transfer_keeps_authorization_after_native_staging_slot_reuse(vox):
    machine, stream = vox
    reserved_data(machine, stream)
    machine.write(0x03097982, bytes(18))
    stream.validate_state()


def test_saved_active_stream_cannot_change_its_pinned_native_request_id(vox):
    machine, stream = vox
    reserved_data(machine, stream)
    stream.request_id ^= 1
    before = presentation_and_guest(machine, stream)
    with pytest.raises(ValueError, match='ownership is malformed'):
        stream.validate_state()
    assert presentation_and_guest(machine, stream) == before


@pytest.mark.parametrize('token', [1, True, (), (0x093C,False)])
def test_saved_transfer_token_shape_is_rejected_before_lifecycle_checks(vox, token):
    machine, stream = vox
    reserved_data(machine, stream)
    stream.inflight = token
    before = presentation_and_guest(machine, stream)
    with pytest.raises(ValueError, match='ownership is malformed'):
        stream.validate_state()
    assert presentation_and_guest(machine, stream) == before


@pytest.mark.parametrize('deadline', [-1, 3, True, None])
def test_saved_pending_frame_cannot_change_bounded_transport_deadline(vox, deadline):
    machine, stream = vox
    reserved_data(machine, stream)
    machine.dsp_mailbox.due = deadline
    before = presentation_and_guest(machine, stream)
    with pytest.raises(ValueError, match='ownership is malformed'):
        stream.validate_state()
    assert presentation_and_guest(machine, stream) == before


@pytest.mark.parametrize('corrupt', [False, True])
def test_delivered_saved_transfer_matches_the_preceding_original_frame(vox, corrupt):
    machine, stream = vox
    packet = reserved_data(machine, stream)
    machine.dsp_mailbox.ticks = machine.dsp_mailbox.due
    stream.receive(packet)
    if corrupt:
        changed = list(packet)
        changed[2] ^= 1
        stream.inflight = machine.dsp_mailbox.active = tuple(changed)
        machine.dsp_mailbox.staged = dict(enumerate(changed))
    before = presentation_and_guest(machine, stream)
    if corrupt:
        with pytest.raises(ValueError, match='ownership is malformed'):
            stream.validate_state()
    else:
        stream.validate_state()
    assert presentation_and_guest(machine, stream) == before


def test_reserved_original_frame_survives_complete_save_load(vox, tmp_path):
    machine, stream = vox
    packet = reserved_data(machine, stream)
    path = tmp_path / 'reserved-vox.ppst'
    save_state(machine, path)
    replacement = load_state(machine, path)
    try:
        restored = replacement.dsp_mailbox.guard.vox_stream
        assert restored.inflight == packet and not restored.payload
        replacement.dsp_mailbox.advance(2)
        assert restored.payload == restored.plan().transport_data[:18]
        assert restored.inflight is None and restored.decoded_frames == 1
    finally:
        state.dispose(replacement)


def test_saved_original_four_word_start_is_admitted(vox):
    machine, stream = vox
    packet = start(machine, stream)
    assert len(packet) == 4
    publish(machine, stream.guard, packet, stream.START_SOURCES)
    stream.validate_state()


@pytest.mark.parametrize('mutation', ['stream-id', 'borrowed-seq-tail', 'request-id'])
def test_saved_setup_cannot_change_original_stream_or_request(vox, mutation):
    machine, stream = vox
    packet = start(machine, stream)
    publish(machine, stream.guard, packet, stream.START_SOURCES)
    if mutation == 'stream-id':
        packet = packet[:2]+(packet[2]^1,)+packet[3:]
    elif mutation == 'borrowed-seq-tail':
        packet += (0x04F5,5208,17 << 8,255)
    else:
        stream.request_id ^= 1
    box = machine.dsp_mailbox
    stream.inflight = box.active = packet
    box.staged = dict(enumerate(packet))
    box.header = len(packet) << 8 | ((box.sequence-1) & 255)
    before = presentation_and_guest(machine, stream)
    with pytest.raises(ValueError, match='ownership is malformed'):
        stream.validate_state()
    assert presentation_and_guest(machine, stream) == before


def clear_saved_code_proofs(machine, stream):
    guard = stream.guard
    for name in ('code', 'boot_stream_code', 'stream_data_code', 'stream_stop_code', 'stream_release_code'):
        setattr(guard, name, [])
    guard.sound_endpoint.code = []
    stream.cleanup.code = []
    machine.factory_fallback._activation_clock_guards = []


def test_derived_saved_code_caches_are_rebuilt_from_original_firmware(vox, tmp_path):
    machine, stream = vox
    active(machine, stream)
    expected = list(stream.guard.code)
    expected_activation = list(machine.factory_fallback._activation_clock_guards)
    clear_saved_code_proofs(machine, stream)
    path = tmp_path / 'derived-vox-proof.ppst'
    save_state(machine, path)
    replacement = load_state(machine, path)
    try:
        restored = replacement.dsp_mailbox.guard.vox_stream
        assert restored.guard.code == expected
        assert replacement.factory_fallback._activation_clock_guards == expected_activation
        assert restored.guard.sound_endpoint.code and restored.cleanup.code
        restored.validate_state()
    finally:
        state.dispose(replacement)


def test_saved_expected_bytes_cannot_authorize_patched_native_code(vox, tmp_path):
    machine, stream = vox
    active(machine, stream)
    clear_saved_code_proofs(machine, stream)
    original = machine.read(0x6022, 2)
    machine.write(0x6022, bytes((original[0] ^ 1, original[1])))
    try:
        path = tmp_path / 'patched-native-vox.ppst'
        save_state(machine, path)
        before = presentation_and_guest(machine, stream)
        with pytest.raises(ValueError, match='native transport provenance changed'):
            load_state(machine, path)
        assert presentation_and_guest(machine, stream) == before
    finally:
        machine.write(0x6022, original)
