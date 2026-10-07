"""C-key model identity and candidate audio ownership during state loading."""
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
import struct

import pytest

from ot715 import state
from ot715.key_sound_synthesis import POLICY, CUE_PACKED_PARAMETERS
from ot715.radio_resources import RADIO_POLICY
from phoneemu.savestates import export_context, load_state, save_state
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import (
    ALLOCATION, action, exhausted, publish, start_request,
)


def live_identity(machine):
    return (export_context(machine.cpu.save(), machine.cpu), machine.time,
            sha256(machine.read(0x03000000, 0x200000)).hexdigest(),
            sha256(machine.flash.data).hexdigest(), machine.host_audio,
            machine.host_audio.snapshot())


def test_c_key_audio_identity_is_device_and_factory_policy_local(guarded):
    from w5200 import state as lg_state
    machine, _ = guarded
    assert state.configuration(machine)['key_sound_audio_policy'] == POLICY
    assert state.VERSION == 3 and lg_state.VERSION == 1
    machine.profile = replace(machine.profile, factory_resource_fallback=False)
    assert 'key_sound_audio_policy' not in state.configuration(machine)


def test_previous_zero_1709_archive_rejects_before_constructing_or_retiring_live_audio(
        guarded, tmp_path, monkeypatch):
    machine, _ = guarded
    current_configuration = state.configuration
    path = tmp_path / 'previous-zero-key-tone.ppst'

    def previous_configuration(phone):
        return {key: value for key, value in current_configuration(phone).items()
                if key != 'key_sound_audio_policy'}

    # Model only the previous archive's identity; no historical firmware or
    # private archive is included as a fixture.
    with monkeypatch.context() as previous:
        previous.setattr(state, 'configuration', previous_configuration)
        save_state(machine, path)
    before = live_identity(machine)

    def must_not_construct(_):
        pytest.fail('A preceding key model must reject before candidate construction')

    monkeypatch.setattr(state, 'construct', must_not_construct)
    with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
        load_state(machine, path)
    assert live_identity(machine) == before


def test_virtual_radio_identity_is_factory_policy_local(guarded):
    machine, _ = guarded
    assert state.configuration(machine)['factory_radio_layout'] == RADIO_POLICY
    machine.profile = replace(machine.profile, factory_resource_fallback=False)
    assert 'factory_radio_layout' not in state.configuration(machine)


def test_previous_zero_radio_profile_rejects_before_constructing_or_retiring_audio(
        guarded, tmp_path, monkeypatch):
    machine, _ = guarded
    current_configuration = state.configuration
    path = tmp_path / 'previous-zero-radio.ppst'

    def previous_configuration(phone):
        return {key: value for key, value in current_configuration(phone).items()
                if key != 'factory_radio_layout'}

    with monkeypatch.context() as previous:
        previous.setattr(state, 'configuration', previous_configuration)
        save_state(machine, path)
    before = live_identity(machine)

    def must_not_construct(_):
        pytest.fail('A preceding radio profile must reject before candidate construction')

    monkeypatch.setattr(state, 'construct', must_not_construct)
    with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
        load_state(machine, path)
    assert live_identity(machine) == before


def test_changed_virtual_radio_record_rejects_before_retiring_live_audio(guarded, tmp_path):
    from ot715.radio_resources import RADIO_INDICES
    machine, _ = guarded
    record = next(row for row in machine.factory_fallback.records if row['tag'] == 0x21)
    pointer = record['node'] + 4 + RADIO_INDICES[0x21][0x17]
    original = machine.read(pointer, 1)
    machine.write(pointer, b'\1')
    path = tmp_path / 'changed-radio-record.ppst'
    try:
        save_state(machine, path)
    finally:
        machine.write(pointer, original)
    before = live_identity(machine)
    with pytest.raises(ValueError, match='virtual factory tail or directory differs from current board policy'):
        load_state(machine, path)
    assert live_identity(machine) == before


def test_first_run_resumes_key_owner_after_installation_and_before_host_service():
    from ot715.machine import OT715Machine
    calls = []
    machine = OT715Machine.__new__(OT715Machine)
    machine.profile = SimpleNamespace(quantum=1000)
    machine._audio_resume_pending = True

    def endpoint(name):
        return SimpleNamespace(resume_audio=lambda: calls.append(name))

    machine.dsp_mailbox = SimpleNamespace(guard=SimpleNamespace(
        sound_endpoint=endpoint('startup'), melody_stream=endpoint('melody'),
        vox_stream=endpoint('vox'), key_sound_stream=endpoint('key')))
    machine.ial_tone = endpoint('ial')
    machine.host_audio = SimpleNamespace(service=lambda: calls.append('host service'))

    def closed_window():
        calls.append('window')
        return False

    assert machine.run(1, ui=SimpleNamespace(pump=closed_window)) == 'window_closed'
    assert calls == ['startup', 'melody', 'vox', 'key', 'ial', 'host service', 'window']
    assert machine._audio_resume_pending is False


def accepted_cue(machine, guard, *, send_data=True):
    """Isolate native publication/consumption, not a fresh phone boot."""
    machine.host_audio.config.update(playback=False, wav_dump=False, enabled=True, volume=1)
    stream = guard.key_sound_stream
    packet = start_request(machine, guard)
    machine.write(stream.SOURCE, CUE_PACKED_PARAMETERS)
    key = machine.factory_fallback.key_sound_resources
    key.last_selector, key.last_source = 1, CUE_PACKED_PARAMETERS
    publish(machine, guard, packet, stream.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    action(machine, 3, 7, 4)
    machine.write(0x03098738, b'\1')
    publish(machine, guard, stream.CONTROL, stream.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    if not send_data:
        return stream
    exhausted(machine, stream)
    machine.write(ALLOCATION[2], CUE_PACKED_PARAMETERS + bytes(6))
    packet = (0x093C, *struct.unpack('<7H', CUE_PACKED_PARAMETERS + bytes(6)), 0x0400)
    publish(machine, guard, packet, stream.DATA_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert stream.audio_data == CUE_PACKED_PARAMETERS and stream.audio_pending
    assert machine.dsp_mailbox.sound_due == stream.audio_epoch + stream.playback_ticks
    assert machine.dsp_mailbox.reply is None and stream.replies == 0
    return stream


def reserved_cue_data(machine, guard, *, staged=False):
    """Reserve the real mailbox header, optionally before its native strobe."""
    stream = accepted_cue(machine, guard, send_data=False)
    exhausted(machine, stream)
    machine.write(ALLOCATION[2], CUE_PACKED_PARAMETERS + bytes(6))
    packet = (0x093C, *struct.unpack('<7H', CUE_PACKED_PARAMETERS + bytes(6)), 0x0400)
    box = machine.dsp_mailbox
    for index, (source, word) in enumerate(zip(stream.DATA_SOURCES, packet)):
        machine.cpu.set_reg(1, source + 2)
        machine.cpu.branch(0x03C39137)
        box.write(box.WINDOW + 4*index, 2, word)
    machine.cpu.branch(0x6023)
    box.write(box.HEADER, 2, len(packet) << 8 | box.sequence)
    if not staged:
        machine.cpu.branch(0x63C3)
        box.write(box.CONTROL, 2, 0x0101)
    return stream, packet


@pytest.mark.parametrize('phase', ['pending-data', 'playing'])
def test_phone_reset_abandons_active_cue_without_completing_or_replaying_it(
        guarded, phase):
    from ot715.session import restart_phone

    machine, guard = guarded
    if phase == 'pending-data':
        stream, _ = reserved_cue_data(machine, guard)
        assert machine.dsp_mailbox.due is not None and not stream.audio_pending
    else:
        stream = accepted_cue(machine, guard)
        assert machine.dsp_mailbox.sound_due is not None and stream.audio_pending

    # Model an owned SDL clip to check immediate retirement at Reset without
    # depending on the host audio driver or waiting for wall-clock playback.
    stops, sound = [], object()
    playing = SimpleNamespace(get_busy=lambda: True, get_sound=lambda: sound,
                              stop=lambda: stops.append(stream.CHANNEL))
    machine.host_audio.channels[stream.CHANNEL] = (playing, sound)
    before = (stream.replies, stream.acknowledgements,
              machine.dsp_mailbox.stream_stop_completions)
    replacement = restart_phone(machine)
    try:
        fresh = replacement.dsp_mailbox.guard.key_sound_stream
        assert machine.host_audio.closed and not machine.host_audio.channels
        assert stops == [stream.CHANNEL]
        assert before == (stream.replies, stream.acknowledgements,
                          machine.dsp_mailbox.stream_stop_completions) == (0, 0, 0)
        assert fresh.phase == 'idle' and fresh.audio_data == b''
        assert fresh.starts == fresh.data_frames == fresh.replies == 0
        assert replacement.dsp_mailbox.active is replacement.dsp_mailbox.sound_due is None
        assert replacement.time == 0 and replacement.cpu.reg(15) == 0
        assert replacement.run(1, quantum=2) == 'budget_exhausted'
        assert replacement.cpu.reg(15) == 0x03C005B0
        assert replacement.host_audio.counts['firmware_pcm'] == 0
    finally:
        state.dispose(replacement)


def test_unknown_predatacue_phase_archive_preserves_the_live_phone(guarded, tmp_path):
    machine, guard = guarded
    stream = accepted_cue(machine, guard, send_data=False)
    stream.phase = 'unknown_phase'
    archive = tmp_path / 'unknown-key-phase.ppst'
    try:
        save_state(machine, archive)
    finally:
        stream.phase = 'controlled'
    before = live_identity(machine)
    with pytest.raises(ValueError, match='key cue audio ownership'):
        load_state(machine, archive)
    assert live_identity(machine) == before


@pytest.mark.parametrize('staged', [False, True])
def test_pending_cue_data_survives_archive_and_native_source_slot_reuse(
        guarded, tmp_path, monkeypatch, staged):
    from phoneemu.audio.host import HostAudio
    machine, guard = guarded
    outputs = []
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip',
                        lambda sink, pcm, *args, **kwargs: outputs.append((sink, pcm)) or True)
    stream, packet = reserved_cue_data(machine, guard, staged=staged)
    machine.write(stream.DATA_SOURCES[0], bytes(18))
    archive = tmp_path / 'reserved-cue-data.ppst'
    save_state(machine, archive)
    clone = load_state(machine, archive)
    try:
        pending = clone.dsp_mailbox.guard.key_sound_stream
        assert pending.inflight == packet and not pending.delivered and not outputs
        if staged:
            clone.cpu.branch(0x63C3)
            clone.dsp_mailbox.write(clone.dsp_mailbox.CONTROL, 2, 0x0101)
        clone.dsp_mailbox.advance(2)
        assert pending.audio_data == CUE_PACKED_PARAMETERS and pending.audio_pending
        assert len(outputs) == 1 and outputs[0][0] is clone.host_audio
        assert len(outputs[0][1]) == 5998 and any(outputs[0][1])
        assert clone.dsp_mailbox.reply is None
        assert clone.dsp_mailbox.sound_due == pending.audio_epoch + 139
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('mutation', ['payload', 'trailer', 'sources', 'delivered', 'control'])
def test_joint_pending_cue_transfer_corruption_preserves_live_audio(
        guarded, tmp_path, monkeypatch, mutation):
    from phoneemu.audio.host import HostAudio
    machine, guard = guarded
    outputs = []
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip',
                        lambda sink, *args, **kwargs: outputs.append(sink) or True)
    stream, packet = reserved_cue_data(machine, guard)
    box = machine.dsp_mailbox
    original = (stream.inflight, box.active, box.staged.copy(), guard.transmitted_words.copy(),
                box.header, stream.delivered)
    changed = list(packet)
    if mutation == 'payload':
        changed[2] ^= 1
    elif mutation == 'trailer':
        changed[-1] ^= 1
    elif mutation == 'delivered':
        stream.delivered = True
    elif mutation == 'control':
        changed = list(stream.CONTROL)
    addresses = stream.CONTROL_SOURCES if mutation == 'control' else stream.DATA_SOURCES
    stream.inflight = box.active = tuple(changed)
    box.staged = dict(enumerate(changed))
    guard.transmitted_words = dict(enumerate(zip(addresses, changed)))
    box.header = len(changed) << 8 | ((box.sequence-1) & 255)
    if mutation == 'sources':
        guard.transmitted_words[0] = (addresses[0]+2, changed[0])
    archive = tmp_path / f'corrupted-pending-cue-{mutation}.ppst'
    try:
        save_state(machine, archive)
    finally:
        (stream.inflight, box.active, box.staged, guard.transmitted_words,
         box.header, stream.delivered) = original
    box.advance(2)
    assert outputs == [machine.host_audio] and stream.audio_pending
    before = live_identity(machine)
    with pytest.raises(ValueError, match='key cue audio ownership'):
        load_state(machine, archive)
    assert live_identity(machine) == before and outputs == [machine.host_audio]


def test_pending_stop_cannot_be_jointly_replaced_by_control(guarded, tmp_path):
    machine, guard = guarded
    stream = accepted_cue(machine, guard)
    acknowledge_cue(machine, stream)
    action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    publish(machine, guard, stream.STOP, stream.CONTROL_SOURCES)
    box = machine.dsp_mailbox
    original = stream.inflight, box.active, box.staged.copy(), guard.transmitted_words.copy()
    stream.inflight = box.active = stream.CONTROL
    box.staged = dict(enumerate(stream.CONTROL))
    guard.transmitted_words = dict(enumerate(zip(stream.CONTROL_SOURCES, stream.CONTROL)))
    archive = tmp_path / 'stop-replaced-by-control.ppst'
    try:
        save_state(machine, archive)
    finally:
        stream.inflight, box.active, box.staged, guard.transmitted_words = original
    before = live_identity(machine)
    with pytest.raises(ValueError, match='key cue audio ownership'):
        load_state(machine, archive)
    assert live_identity(machine) == before


@pytest.mark.parametrize('playback', [False, True])
def test_saved_playing_cue_resumes_only_exact_guest_elapsed_suffix(
        guarded, tmp_path, monkeypatch, playback):
    from phoneemu.audio.host import HostAudio
    machine, guard = guarded
    submissions = []

    def accept(sink, pcm, rate, **options):
        submissions.append((sink, pcm, rate, options))
        return True

    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip', accept)
    stream = accepted_cue(machine, guard)
    machine.host_audio.config['playback'] = playback
    assert len(submissions) == 1
    complete_pcm = submissions[0][1]
    machine.dsp_mailbox.advance(20)
    elapsed_frames = (machine.dsp_mailbox.ticks - stream.audio_epoch) * 3 * stream.audio_sample_rate // 5200
    archive = tmp_path / 'playing-cue.ppst'
    save_state(machine, archive)
    before = live_identity(machine)
    clone = load_state(machine, archive)
    try:
        resumed = clone.dsp_mailbox.guard.key_sound_stream
        assert resumed.audio_epoch == stream.audio_epoch and resumed.audio_owner == stream.audio_owner
        assert resumed.excitation_seed == stream.excitation_seed
        assert resumed.audio_pending and clone._audio_resume_pending is playback
        if playback:
            assert len(submissions) == 1  # Candidate construction never touches SDL.
            assert clone.run(1, ui=SimpleNamespace(pump=lambda: False)) == 'window_closed'
            assert clone._audio_resume_pending is False
        assert submissions[-1][0] is clone.host_audio
        assert submissions[-1][1] == complete_pcm[elapsed_frames * 2:]
        assert submissions[-1][3]['channel'] == resumed.CHANNEL
        assert live_identity(machine) == before
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('mutation', ['owner', 'seed', 'epoch', 'source'])
def test_rejected_active_cue_owner_preserves_live_guest_and_output(
        guarded, tmp_path, monkeypatch, mutation):
    from phoneemu.audio.host import HostAudio
    machine, guard = guarded
    outputs = []
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip',
                        lambda sink, *args, **kwargs: outputs.append(sink) or True)
    stream = accepted_cue(machine, guard)
    field = {'owner': 'audio_owner', 'seed': 'excitation_seed',
             'epoch': 'audio_epoch', 'source': 'audio_data'}[mutation]
    original = getattr(stream, field)
    archive = tmp_path / 'corrupted-cue-owner.ppst'
    changed = {'owner': (stream.starts, (stream.request_id + 1) & 255),
               'seed': stream.excitation_seed ^ 1,
               'epoch': machine.dsp_mailbox.ticks + 1,
               'source': b'\xff' + CUE_PACKED_PARAMETERS[1:]}[mutation]
    setattr(stream, field, changed)
    try:
        save_state(machine, archive)
    finally:
        setattr(stream, field, original)
    before = live_identity(machine)
    with pytest.raises(ValueError, match='key cue'):
        load_state(machine, archive)
    assert live_identity(machine) == before and outputs == [machine.host_audio]


def test_saved_cue_terminal_cannot_be_jointly_replaced_by_a_different_native_unit(guarded, monkeypatch):
    from phoneemu.audio.host import HostAudio
    machine, guard = guarded
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip', lambda *args, **kwargs: True)
    stream = accepted_cue(machine, guard)
    stream.terminal = stream.DATA  # Exact zero1708 packet, not the accepted1709 bytes.
    machine.dsp_mailbox.sound_request = stream.terminal
    with pytest.raises(ValueError, match='audio ownership'):
        stream.validate_audio_state()


def test_saved_cue_cannot_invent_playback_without_any_accepted_data(guarded):
    machine, guard = guarded
    stream, box = guard.key_sound_stream, machine.dsp_mailbox
    stream.source = stream.audio_data = CUE_PACKED_PARAMETERS
    stream.phase, stream.starts, stream.request_id = 'reply', 1, 1
    stream.excitation_seed = stream._seed(1, 1)
    stream.audio_epoch, stream.audio_owner = box.ticks, (1, 1)
    stream.playback_ticks, stream.reply_pending = 139, True
    stream.terminal = (0x093C, *struct.unpack('<7H', CUE_PACKED_PARAMETERS + bytes(6)), 0x0400)
    box.sound_request, box.sound_reply = stream.terminal, (0x02B7, 1)
    box.sound_due = stream.audio_epoch + stream.playback_ticks
    assert stream.data_frames == 0 and stream.allocation is None and stream.audio_transport_cursor == 0
    with pytest.raises(ValueError, match='audio ownership'):
        stream.validate_audio_state()


@pytest.mark.parametrize('lifecycle', ['held-b7', 'published-b7', 'acknowledged',
                                       'natural-tail', 'cancelled'])
def test_completed_cue_cannot_erase_timing_owner_while_retaining_native_history(
        guarded, tmp_path, monkeypatch, lifecycle):
    from phoneemu.audio.host import HostAudio
    machine, guard = guarded
    outputs = []
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip',
                        lambda sink, *args, **kwargs: outputs.append(sink) or True)
    stream = accepted_cue(machine, guard)
    box = machine.dsp_mailbox
    if lifecycle == 'published-b7':
        box.advance(box.sound_due - box.ticks)
        assert box.reply == (0x02B7, stream.request_id)
    elif lifecycle in ('acknowledged', 'natural-tail'):
        acknowledge_cue(machine, stream)
        if lifecycle == 'natural-tail':
            stop_and_release(machine, guard, stream)
    elif lifecycle == 'cancelled':
        cancel_original_callback(machine, stream)
        action(machine, 8, 6, 3)
        machine.write(0x03098738, b'\0')
        publish(machine, guard, stream.STOP, stream.CONTROL_SOURCES)
        box.advance(2)
        assert stream.audio_cancelled
    stream.validate_audio_state()
    fields = ('audio_epoch', 'audio_owner', 'playback_ticks', 'rendered')
    originals = tuple(getattr(stream, name) for name in fields)
    archive = tmp_path / ('erased-cue-timing-' + lifecycle + '.ppst')
    for name, value in zip(fields, (None, None, 0, False)):
        setattr(stream, name, value)
    try:
        save_state(machine, archive)
    finally:
        for name, value in zip(fields, originals):
            setattr(stream, name, value)
    before = live_identity(machine)
    with pytest.raises(ValueError, match='key cue audio ownership'):
        load_state(machine, archive)
    assert live_identity(machine) == before and outputs == [machine.host_audio]


@pytest.mark.parametrize('prefix_size', [2, 8])
def test_saved_predatacue_cannot_retain_unaccepted_audio_bytes(guarded, prefix_size):
    machine, guard = guarded
    stream = accepted_cue(machine, guard, send_data=False)
    assert stream.audio_epoch is None and stream.audio_transport_cursor == stream.data_frames == 0
    stream.audio_data = CUE_PACKED_PARAMETERS[:prefix_size]
    with pytest.raises(ValueError, match='audio ownership'):
        stream.validate_audio_state()


def acknowledge_cue(machine, stream):
    box = machine.dsp_mailbox
    box.advance(box.sound_due - box.ticks)
    assert box.reply == (0x02B7, stream.request_id)
    machine.cpu.branch(0x03C39145)
    for index in range(2):
        box.read(box.WINDOW + 4 * index, 2)
    machine.cpu.branch(0x6293)
    box.write(box.CONTROL, 2, 1)
    assert stream.phase == 'acknowledged'


def stop_and_release(machine, guard, stream):
    action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    publish(machine, guard, stream.STOP, stream.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    action(machine, 0, 6, 0, released=True)
    machine.write(0x0309870C, bytes(8))
    publish(machine, guard, stream.RELEASE, stream.RELEASE_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert stream.phase == 'released'


def test_natural_stop_and_release_restore_only_remaining_fitted_host_tail(
        guarded, tmp_path, monkeypatch):
    from phoneemu.audio.host import HostAudio
    machine, guard = guarded
    submissions, finishes = [], []
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip',
                        lambda sink, pcm, *args, **kwargs: submissions.append((sink, pcm)) or True)
    monkeypatch.setattr(HostAudio, 'finish', lambda sink, channel: finishes.append((sink, channel)))
    stream = accepted_cue(machine, guard)
    pcm = submissions[0][1]
    acknowledge_cue(machine, stream)
    stop_and_release(machine, guard, stream)
    assert stream.replies == stream.acknowledgements == 1 and stream.audio_pending
    assert not stream.audio_cancelled and finishes == [(machine.host_audio, stream.CHANNEL)]
    elapsed = stream._elapsed_audio_frames()
    archive = tmp_path / 'draining-cue-tail.ppst'
    save_state(machine, archive)
    clone = load_state(machine, archive)
    try:
        resumed = clone.dsp_mailbox.guard.key_sound_stream
        assert resumed.phase == 'released' and resumed.audio_pending
        assert submissions[-1] == (clone.host_audio, pcm[elapsed * 2:])
        assert finishes[-1] == (clone.host_audio, stream.CHANNEL)
        assert clone.dsp_mailbox.sound_due is None  # No new gate/B7 for a host tail.
        assert resumed.replies == resumed.acknowledgements == 1
    finally:
        state.dispose(clone)


def cancel_original_callback(machine, stream):
    """Original dispatch/callback; only isolated timer-service ABI is supplied."""
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    machine.w32(0x25D4, 0x1B20)
    machine.w32(0x03093D74, 0x03CD8689)
    machine.write(0x03098737, b'\0')
    machine.write(0x03093E0C, bytes(32))
    machine.write(0x03093E0B, b'\0')

    def service(uc, address, size, data):
        machine.cpu.return_call(100 if address == 0x03C3B190 else 0)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original active cue cancellation reached')
        uc.emu_stop()

    hooks = [machine._code_hook(service, address) for address in
             (0x03CC0F1C, 0x03CDB0FC, 0x03C3B190, 0x03CDB0DC)]
    hooks.append(machine._code_hook(returned, 0x03CB515A))
    machine.cpu.set_reg(13, 0x03001000)
    machine.cpu.set_reg(5, 0x03093D6C)
    machine.cpu.branch(0x03CB5155)
    try:
        assert machine.run(1, quantum=1000) == 'original active cue cancellation reached'
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
    assert stream.cancel_candidate['returned'] and machine.dsp_mailbox.reply is None


def test_cancelled_active_cue_archive_never_replays_pcm_or_publishes_success(
        guarded, tmp_path, monkeypatch):
    from phoneemu.audio.host import HostAudio
    machine, guard = guarded
    outputs = []
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip',
                        lambda sink, *args, **kwargs: outputs.append(sink) or True)
    stream = accepted_cue(machine, guard)
    cancel_original_callback(machine, stream)
    action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    publish(machine, guard, stream.STOP, stream.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert stream.audio_cancelled and stream.cancelled == stream.stops == 1
    assert not stream.audio_pending and machine.dsp_mailbox.sound_due is None
    archive = tmp_path / 'cancelled-cue.ppst'
    save_state(machine, archive)
    clone = load_state(machine, archive)
    try:
        resumed = clone.dsp_mailbox.guard.key_sound_stream
        assert resumed.audio_cancelled and not resumed.audio_pending
        assert resumed.replies == resumed.acknowledgements == 0
        assert clone.dsp_mailbox.reply is None and clone.dsp_mailbox.sound_due is None
        assert outputs == [machine.host_audio]
    finally:
        state.dispose(clone)
