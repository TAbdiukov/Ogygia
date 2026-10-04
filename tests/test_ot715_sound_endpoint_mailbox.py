"""Original data producer through guarded delayed EOF RX and acknowledgement.

Only the initial allocation/action checkpoint and CPU MMIO call sites are
fixtures. Original .SEQ staging, ring refill, padding and packet production run;
the integration does not claim a full reset or execute the entire IRQ handler.
"""
import struct
import sys
from types import SimpleNamespace
import wave

import pytest

from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded, boot_stream_request, stream_control_request  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_factory_resources import firmware  # noqa: F401


def publish_native(machine, guard, packet, sources):
    mailbox = machine.dsp_mailbox
    for source, word, index in zip(sources, packet, range(len(packet))):
        machine.cpu.branch(0x03C39137)
        machine.cpu.set_reg(1, source + 2)
        mailbox.write(mailbox.WINDOW + 4 * index, 2, word)
    machine.cpu.branch(0x6023)
    mailbox.write(mailbox.HEADER, 2, (len(packet) << 8) | mailbox.sequence)
    machine.cpu.branch(0x63C3)
    mailbox.write(mailbox.CONTROL, 2, 0x0102 if packet == guard.BOOT_STREAM_BATCH else 0x0101)


def read_control(machine):
    machine.cpu.branch(0x6271)
    return machine.dsp_mailbox.read(machine.dsp_mailbox.CONTROL, 2)


def read_header(machine):
    machine.cpu.branch(0x5F27)
    return machine.dsp_mailbox.read(machine.dsp_mailbox.HEADER, 2)


def read_word(machine, index):
    machine.cpu.branch(0x03C39145)
    return machine.dsp_mailbox.read(machine.dsp_mailbox.WINDOW + 4 * index, 2)


def acknowledge(machine, value=1):
    machine.cpu.branch(0x6293)
    machine.dsp_mailbox.write(machine.dsp_mailbox.CONTROL, 2, value)


def finish_startup_playback(mailbox):
    """Finish native transport, then the separate decoded musical deadline."""
    mailbox.advance(mailbox.reply_ticks)
    assert mailbox.reply is None and mailbox.sound_due is not None
    mailbox.advance(mailbox.sound_due - mailbox.ticks)


@pytest.fixture
def terminal_transfer(guarded):
    machine, guard = guarded
    mailbox = machine.dsp_mailbox
    machine.host_audio.config['playback'] = False
    mailbox.guard = guard
    endpoint = guard.sound_endpoint
    for address, expected in endpoint.code:
        if address < 0x03000000:
            machine.write(address, expected)
    # Original staging also calls copied arithmetic/copy veneers in this range.
    machine.write(0x20000, machine.firmware.data[0x527188:0x547188])

    boot_stream_request(machine, guard)
    publish_native(machine, guard, guard.BOOT_STREAM_BATCH, guard.BOOT_STREAM_SOURCES)
    assert not endpoint.started
    mailbox.advance(1)
    assert not endpoint.started
    mailbox.advance(1)
    assert endpoint.started and endpoint.request_id == 0
    stream_control_request(machine, guard)
    publish_native(machine, guard, guard.STREAM_CONTROL, guard.STREAM_CONTROL_SOURCES)
    mailbox.advance(2)

    # Isolate the already allocated native startup stream. Populate its original
    # resource reader inputs, then execute the real final-repeat staging/refill.
    machine.write(0x0307EB84, bytes(0x80))
    machine.write(endpoint.CONTROL, bytes(16))
    machine.w32(0x03098718, endpoint.CONTROL)
    machine.w32(endpoint.CONTROL + 12, endpoint.RING)
    machine.write(endpoint.RING, struct.pack('<4HI', 504, 0, 0, 0, endpoint.BUFFER))
    machine.write(0x0309871D, bytes(14))
    machine.w32(0x0307EBAC, endpoint.STAGING)
    machine.w32(0x0307EBB4, endpoint.NEXT_STAGING)
    machine.w32(0x0307EBBC, endpoint.DATA)
    machine.w32(0x0307EBC8, endpoint.DATA_SIZE)
    machine.write(0x0307EBE1, b'\1')
    machine.write(0x0307EBE3, b'\1')
    machine.write(0x0307EBD8, b'\0')
    machine.cpu.set_reg(0, 0)
    execute_original(machine, 0x03C03CF4, 0x14682)
    assert machine.read(endpoint.STAGING, 100) == endpoint.data
    assert machine.read(0x0307EBE3, 1) == b'\0'
    assert machine.read(0x0307EBD8, 2) == b'\0\xff'
    execute_original(machine, 0x03C056A0, 0x14682)
    assert machine.read(endpoint.BUFFER, 100) == endpoint.data
    assert machine.read(0x0307EBAC, 16) == struct.pack('<IHHIHH',
        endpoint.STAGING, 100, 100, endpoint.NEXT_STAGING, 0, 0)
    machine.write(0x03093E00, b'\1')
    execute_original(machine, 0x14676, 0x14682)

    packets = []
    for index in range(8):
        machine.write(0x0309813C, bytes(0x68))  # Empty native TX queue checkpoint.
        execute_original(machine, 0x03CD89E4, 0x14682)
        packet = struct.unpack('<9H', machine.read(0x03097982, 18))
        packets.append(packet)
        stream_control_request(machine, guard)  # Isolated live action-seven context.
        publish_native(machine, guard, packet, guard.STREAM_DATA_SOURCES)
        if index != 7:
            mailbox.advance(1)
            assert endpoint.packets == index
            assert mailbox.reply is None and not machine.frame_timer.response_pending
            mailbox.advance(1)
            assert endpoint.packets == index + 1
            assert mailbox.reply is None and machine.irq.pending == 0
    assert b''.join(struct.pack('<7H', *packet[1:-1]) for packet in packets) == endpoint.expected
    assert machine.read(endpoint.RING, 12) == struct.pack('<4HI', 504, 0, 112, 112, endpoint.BUFFER)
    assert endpoint.packets == 7 and not endpoint.reply_pending
    yield machine, guard, packets[-1]
    machine.host_audio.close()


def test_native_eof_data_delivers_only_delayed_b7_and_normal_irq_cause(terminal_transfer):
    machine, guard, packet = terminal_transfer
    mailbox, endpoint = machine.dsp_mailbox, guard.sound_endpoint
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    machine.irq.write(machine.irq.BASE + 0x90, 2, 1)
    mailbox.advance(1)
    assert mailbox.reply is None and not machine.irq.irq_asserted
    mailbox.advance(1)
    assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)) == before
    assert mailbox.active is None and mailbox.reply is None and mailbox.control == 0
    assert mailbox.sound_reply == (0x02B7, 0) and mailbox.sound_request == packet
    assert mailbox.sound_due == mailbox.ticks + endpoint.playback_ticks
    assert endpoint.packets == 8 and endpoint.completions == 1 and endpoint.reply_pending
    assert not machine.frame_timer.response_pending and not machine.irq.irq_asserted
    mailbox.advance(endpoint.playback_ticks - 1)
    assert mailbox.reply is None and not machine.irq.irq_asserted
    mailbox.advance(1)
    assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)) == before
    assert mailbox.reply == (0x02B7, 0) and mailbox.reply_request == packet
    assert endpoint.packets == 8 and endpoint.completions == 1 and endpoint.reply_pending
    assert machine.frame_timer.response_pending and machine.irq.irq_asserted
    assert machine.frame_timer.read(machine.frame_timer.TIMER_STATUS, 2) == 2
    assert not machine.irq.irq_asserted
    assert read_control(machine) == 0x0201
    assert read_header(machine) == 0x0200 | ((mailbox.sequence - 1) & 0xFF)
    assert (read_word(machine, 0), read_word(machine, 1)) == (0x02B7, 0)
    acknowledge(machine)
    assert mailbox.reply is None and mailbox.control == 1 and mailbox.acknowledgements == 1
    assert not endpoint.reply_pending and endpoint.acknowledgements == 1
    assert guard.stream_data_inflight is None


@pytest.mark.parametrize('read_count,value', [(0, 1), (1, 1), (2, 0)])
def test_terminal_reply_rejects_partial_or_wrong_ack_without_consuming_it(terminal_transfer, read_count, value):
    machine, guard, _ = terminal_transfer
    mailbox, endpoint = machine.dsp_mailbox, guard.sound_endpoint
    finish_startup_playback(mailbox)
    read_header(machine)
    for index in range(read_count):
        read_word(machine, index)
    before = mailbox.snapshot(), endpoint.snapshot()
    with pytest.raises(Trap, match='acknowledgement before its full native copy'):
        acknowledge(machine, value)
    assert (mailbox.snapshot(), endpoint.snapshot()) == before
    for index in range(2):
        read_word(machine, index)
    acknowledge(machine)
    assert endpoint.acknowledgements == mailbox.acknowledgements == 1


def test_reply_authorization_survives_native_cleanup_but_ends_at_full_ack(terminal_transfer):
    machine, guard, packet = terminal_transfer
    mailbox, endpoint = machine.dsp_mailbox, guard.sound_endpoint
    finish_startup_playback(mailbox)
    # Native B7 cleanup can alter EOF globals before the receiver's final ack.
    machine.write(0x03098715, b'\10')
    machine.write(endpoint.RING, bytes(12))
    machine.write(0x0307EBAC, bytes(16))
    assert read_control(machine) == 0x0201
    assert read_header(machine) >> 8 == 2
    assert (read_word(machine, 0), read_word(machine, 1)) == (0x02B7, 0)
    acknowledge(machine)
    with pytest.raises(Trap, match='retained terminal transaction'):
        endpoint.validate_reply(packet)
    with pytest.raises(Trap, match='without a completed reply'):
        read_header(machine)
    with pytest.raises(Trap, match='DSP stream data'):
        publish_native(machine, guard, packet, guard.STREAM_DATA_SOURCES)
    assert endpoint.completions == endpoint.acknowledgements == 1


def test_pending_reply_still_rejects_changed_original_receiver_code(terminal_transfer):
    machine, guard, _ = terminal_transfer
    finish_startup_playback(machine.dsp_mailbox)
    address = 0x03CD8C38
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original code/resource changed'):
            read_header(machine)
    finally:
        machine.write(address, original)
    assert guard.sound_endpoint.reply_pending
    assert read_header(machine) >> 8 == 2


def test_host_audio_failure_does_not_shorten_startup_score_or_block_native_completion(terminal_transfer, monkeypatch):
    machine, guard, _ = terminal_transfer
    def unavailable(*args, **kwargs):
        raise OSError('host audio device unavailable')
    monkeypatch.setattr(machine.host_audio, 'firmware_pcm', unavailable)
    mailbox = machine.dsp_mailbox
    mailbox.advance(2)
    endpoint = guard.sound_endpoint
    assert endpoint.output_error == 'host audio device unavailable'
    assert not endpoint.rendered and mailbox.sound_due == mailbox.ticks + endpoint.playback_ticks
    assert mailbox.reply is None and not machine.frame_timer.response_pending
    mailbox.advance(endpoint.playback_ticks)
    assert mailbox.reply == (0x02B7, endpoint.request_id) and machine.frame_timer.response_pending
    read_word(machine, 0)
    read_word(machine, 1)
    acknowledge(machine)
    assert endpoint.acknowledgements == 1


@pytest.mark.parametrize('muted', [False, True])
def test_startup_playback_deadline_and_native_completion_survive_state_load(terminal_transfer, tmp_path, muted):
    from ot715.state import dispose
    from phoneemu.savestates import load_state, save_state

    machine, guard, packet = terminal_transfer
    machine.host_audio.config['enabled'] = not muted
    mailbox = machine.dsp_mailbox
    mailbox.advance(2)
    assert mailbox.sound_due is not None and mailbox.reply is None
    endpoint = guard.sound_endpoint
    assert endpoint.playback_ticks == 5290
    mailbox.advance(guard.sound_endpoint.playback_ticks // 2)
    endpoint_before = endpoint.snapshot()
    guest_before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    elapsed_ticks = mailbox.ticks - (mailbox.sound_due - endpoint.playback_ticks)
    elapsed_us = elapsed_ticks * 3_000_000 // 5200
    offset_frames = round(elapsed_us * machine.host_audio.sample_rate / 1_000_000)
    original_pcm = None
    machine.host_audio.close()
    if not muted:
        with wave.open(str(machine.host_audio.wav_path), 'rb') as output:
            original_pcm = output.readframes(output.getnframes())
    path = tmp_path / 'pending-sound.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    try:
        current = restored.dsp_mailbox
        assert current.sound_due == mailbox.sound_due and current.ticks == mailbox.ticks
        assert current.sound_reply == (0x02B7, 0) and current.sound_request == packet
        assert restored.host_audio.config['enabled'] is (not muted)
        assert current.guard.sound_endpoint.snapshot() == endpoint_before
        assert (restored.cpu.snapshot(), restored.read(0x03000000, 0x200000)) == guest_before
        if muted:
            assert restored.host_audio.frames_written == 0
        else:
            remaining_frames = len(original_pcm) // 2 - offset_frames
            assert restored.host_audio.frames_written == remaining_frames
            assert 0 < remaining_frames < len(original_pcm) // 2
            restored.host_audio.close()
            with wave.open(str(restored.host_audio.wav_path), 'rb') as output:
                # Deterministic phase and envelope continue from the original
                # score's exact elapsed sample, rather than restarting note one.
                resumed_pcm = output.readframes(output.getnframes())
                assert resumed_pcm == original_pcm[2 * offset_frames:]
            from ot715.synthesis import note_modes
            from test_ot715_synthesis import samples, magnitude
            signal = samples(resumed_pcm)[:882]
            # Halfway through this original score both guest pitches 50/58
            # are sounding; restoring must retain their simultaneous modes.
            rate = restored.host_audio.sample_rate
            background = magnitude(signal, 700, rate)
            for pitch in (50, 58):
                fundamental, _ = note_modes(pitch, pitch_table=current.guard.sound_endpoint.pitch_table)
                assert magnitude(signal, fundamental, rate) > 3 * background
        current.advance(current.sound_due - current.ticks - 1)
        assert current.reply is None and not restored.frame_timer.response_pending
        current.advance(1)
        assert current.reply == (0x02B7, 0) and restored.frame_timer.response_pending
        assert (read_word(restored, 0), read_word(restored, 1)) == (0x02B7, 0)
        acknowledge(restored)
        assert current.acknowledgements == current.guard.sound_endpoint.acknowledgements == 1
    finally:
        dispose(restored)


@pytest.mark.parametrize('fail_load', [False, True])
def test_audible_state_resume_waits_for_old_mixer_retirement_and_failed_load_keeps_it_playing(
        terminal_transfer, tmp_path, monkeypatch, fail_load):
    from ot715 import state
    from phoneemu.savestates import load_state, save_state

    class Mixer:
        def __init__(self):
            self.initialized = False
            self.channels = []
            self.initializations = self.quits = 0
        def get_init(self): return (22050, -16, 1) if self.initialized else None
        def init(self, **kwargs):
            self.initialized = True
            self.initializations += 1
        def get_driver(self): return 'test-output'
        def quit(self):
            self.initialized = False
            self.quits += 1
            for channel in self.channels: channel.playing = False
        def Sound(self, *, file):
            def play():
                if not self.initialized: raise RuntimeError('mixer is closed')
                channel = SimpleNamespace(playing=True)
                channel.stop = lambda: setattr(channel, 'playing', False)
                self.channels.append(channel)
                return channel
            return SimpleNamespace(play=play)

    mixer = Mixer()
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(mixer=mixer))
    machine, guard, _ = terminal_transfer
    machine.host_audio.config['playback'] = True
    machine.dsp_mailbox.advance(2)
    machine.dsp_mailbox.advance(guard.sound_endpoint.playback_ticks // 2)
    assert machine.host_audio._owns_mixer and mixer.initializations == 1
    original_channel = mixer.channels[0]
    endpoint_before = guard.sound_endpoint.snapshot()
    guest_before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    path = tmp_path / 'audible-state.ppst'
    save_state(machine, path)
    restored = None
    try:
        if fail_load:
            original_after_load = state.after_load
            def reject_candidate(candidate):
                original_after_load(candidate)
                raise ValueError('candidate state rejected after reconstruction')
            monkeypatch.setattr(state, 'after_load', reject_candidate)
            with pytest.raises(ValueError, match='candidate state rejected'):
                load_state(machine, path)
            assert original_channel.playing and mixer.get_init() is not None
            assert mixer.initializations == 1 and mixer.quits == 0
            assert not machine.host_audio.closed
            assert guard.sound_endpoint.snapshot() == endpoint_before
            assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)) == guest_before
            return
        restored = load_state(machine, path)
        assert restored._audio_resume_pending and restored.host_audio.frames_written == 0
        assert restored.host_audio._mixer is None and original_channel.playing
        assert mixer.initializations == 1 and mixer.quits == 0
        with pytest.raises(ValueError, match='budgets must be positive'):
            restored.run(0)
        assert restored._audio_resume_pending and len(mixer.channels) == 1
        machine.host_audio.close()
        assert not original_channel.playing and mixer.get_init() is None
        def stop_before_guest_execution(instructions):
            restored.pending = ('stop', 'host resume verified')
        monkeypatch.setattr(restored, '_run_cpu', stop_before_guest_execution)
        assert restored.run(1) == 'host resume verified'
        assert not restored._audio_resume_pending and restored.host_audio.frames_written > 0
        assert restored.host_audio._owns_mixer and mixer.initializations == 2
        assert len(mixer.channels) == 2 and mixer.channels[-1].playing
        assert mixer.get_init() is not None and mixer.quits == 1
        assert restored.dsp_mailbox.guard.sound_endpoint.snapshot() == endpoint_before
        assert (restored.cpu.snapshot(), restored.read(0x03000000, 0x200000)) == guest_before
    finally:
        machine.host_audio.close()
        if restored is not None: state.dispose(restored)
