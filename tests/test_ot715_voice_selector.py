"""Bounded offline voice-unavailable response, native parser and state lifecycle."""
import pytest

from ot715.dsp_mailbox import DspMailbox
from ot715.state import dispose
from phoneemu.errors import Trap
from phoneemu.savestates import save_state, load_state
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_dsp_mailbox import consume
from test_ot715_dsp_stream_guard import execute_original


SLOT = 0x0307ECE2


@pytest.fixture
def voice(guarded):
    # Captured native post-calibration state isolates this hardware boundary;
    # cold-reset physical SOS/112 production is validated by the CLI script.
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    voice_request(machine, guard)
    return machine, guard


def voice_request(machine, guard):
    """Isolated observed request; no claim to perform native initialization."""
    machine.dsp_mailbox.resource_setup = DspMailbox.RESOURCE_SETUP[1:]
    machine.dsp_mailbox.selector = 6
    machine.write(0x030806E2, b'\7\0')
    machine.write(0x0307EB97, b'\1\0')
    sound = machine.factory_fallback.sound_resources
    sound.active.update((0, 2, 3, 4, 5))
    sound.voice_calibration_loads = 3
    machine.write(SLOT, bytes.fromhex('7c0207ff'))
    guard.transmitted_words = {i: (SLOT + 2*i, word) for i, word in enumerate(guard.VOICE_SELECTOR)}
    machine.cpu.branch(0x6023)


def stage_voice(machine):
    box = machine.dsp_mailbox
    for index, word in enumerate(box.VOICE_SELECTOR):
        machine.cpu.branch(0x03C39137)
        machine.cpu.set_reg(1, SLOT + 2*index + 2)
        box.write(box.WINDOW + 4*index, 2, word)
    machine.cpu.branch(0x6023)
    box.write(box.HEADER, 2, 0x200 | box.sequence)


def strobe(machine):
    machine.cpu.branch(0x63C3)
    machine.dsp_mailbox.write(DspMailbox.CONTROL, 2, 0x101)


def read_reply(machine):
    # Test observer reads at the existing original receiver's admitted PCs.
    box = machine.dsp_mailbox
    box.context = None
    return consume(box)


def test_voice_unavailable_has_real_latency_and_does_not_activate_voice(voice):
    machine, guard = voice
    stage_voice(machine)
    assert guard.voice_selector_inflight == DspMailbox.VOICE_SELECTOR
    machine.dsp_mailbox.advance(20)
    assert machine.dsp_mailbox.reply is None
    assert not machine.frame_timer.response_pending
    strobe(machine)
    machine.dsp_mailbox.advance(1)
    assert machine.dsp_mailbox.reply is None
    assert not machine.frame_timer.response_pending
    machine.dsp_mailbox.advance(1)
    assert guard.voice_selector_inflight == DspMailbox.VOICE_SELECTOR
    assert guard.voice_selector_complete
    assert machine.frame_timer.response_pending
    assert machine.dsp_mailbox.selector == 6
    before = machine.dsp_mailbox.ticks
    assert read_reply(machine) == (0x02A8, 0x0107)
    assert machine.dsp_mailbox.ticks == before
    assert guard.voice_selector_inflight is None and not guard.voice_selector_complete


@pytest.mark.parametrize('address,value', [
    (0x030806E2, b'\6'), (0x030806E3, b'\1'),
    (0x030806D8, b'\0'), (0x0308159C, b'\0'), (0x0308159E, b'\0'),
    (0x0307EB97, b'\2'), (0x0307EB98, b'\x0b'), (SLOT, b'\0'),
])
def test_unverified_voice_request_does_not_receive_a_response(voice, address, value):
    machine, guard = voice
    machine.write(address, value)
    with pytest.raises(Trap, match='exact native mode0 request'):
        stage_voice(machine)
    assert guard.voice_selector_inflight is None
    assert machine.dsp_mailbox.active is machine.dsp_mailbox.reply is None


def test_voice_selector_rejects_a_missing_native_calibration(voice):
    machine, guard = voice
    machine.factory_fallback.sound_resources.active.remove(4)
    with pytest.raises(Trap, match='exact native mode0 request'):
        stage_voice(machine)


@pytest.mark.parametrize('result,expected', [(0x0007, 0), (0x0107, 1), (0x0006, 1)])
def test_original_selector_parser_distinguishes_success_unavailable_and_wrong_selector(voice, result, expected):
    machine, _ = voice
    source = 0x03090000
    machine.write(source, b'\xa8\2' + result.to_bytes(2, 'little'))
    machine.cpu.set_reg(0, source)
    execute_original(machine, 0x03C1A0C8, 0x03C1A0EE)
    assert machine.cpu.reg(4) == expected
    assert machine.read(0x030806E0, 2) == (result >> 8).to_bytes(2, 'little')


@pytest.mark.parametrize('phase', ['queued', 'active', 'reply', 'partial-read'])
def test_complete_save_restores_pending_voice_failure_and_exact_deadline(voice, tmp_path, phase):
    machine, _ = voice
    stage_voice(machine)
    if phase != 'queued':
        strobe(machine)
        machine.dsp_mailbox.advance(1 if phase == 'active' else 2)
    if phase == 'partial-read':
        machine.cpu.branch(0x03C39145)
        assert machine.dsp_mailbox.read(DspMailbox.WINDOW, 2) == 0x02A8
    path = tmp_path/'voice.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    try:
        if phase == 'queued':
            strobe(restored)
        box = restored.dsp_mailbox
        if phase in ('queued', 'active'):
            box.advance(1)
            if phase == 'queued':
                assert box.reply is None
                box.advance(1)
        assert read_reply(restored) == (0x02A8, 0x0107)
        assert box.selector == 6 and box.guard.voice_selector_inflight is None
        assert restored.factory_fallback.sound_resources.voice_calibration_loads == 3
    finally:
        dispose(restored)


@pytest.mark.parametrize('phase,field,value', [
    ('reply', 'reply', None), ('reply', 'reply', (0x02A8, 7)),
    ('reply', 'reply_reads', {2}), ('reply', 'reply_header', 0),
    ('reply', 'control', 0x101), ('active', 'due', None),
    ('active', 'packet', DspMailbox.VOICE_SELECTOR), ('active', 'staged', {}),
    ('active', 'reply_reads', []), ('queued', 'reply_reads', {}),
    ('queued', 'active', DspMailbox.VOICE_SELECTOR), ('queued', 'selector', 7),
])
def test_saved_voice_state_cannot_create_success_or_impossible_lifecycle(voice, phase, field, value):
    machine, guard = voice
    stage_voice(machine)
    if phase != 'queued':
        strobe(machine)
        machine.dsp_mailbox.advance(1 if phase == 'active' else 2)
    guard.validate_voice_state()
    setattr(machine.dsp_mailbox, field, value)
    with pytest.raises(ValueError, match='voice selector lifecycle is malformed'):
        guard.validate_voice_state()
