"""Bounded offline activation transport; no synthetic modem or RX result."""
import pytest

from ot715.dsp_mailbox import DspMailbox
from ot715.frame_timer import FrameTimer
from ot715.interrupts import InterruptController
from phoneemu.errors import Trap
from test_ot715_dsp_mailbox import consume, device, publish, stage


def ready():
    timer = FrameTimer(InterruptController(), offline=True)
    mailbox = device(frame_timer=timer)
    publish(mailbox, mailbox.START)
    mailbox.advance(4)
    publish(mailbox, mailbox.RESOURCE_SETUP)
    mailbox.advance(2)
    publish(mailbox, mailbox.SELECTOR)
    mailbox.advance(2)
    assert consume(mailbox) == (0x02A8, 6)
    assert timer.read(timer.TIMER_STATUS, 2) == 2
    publish(mailbox, mailbox.SOUND_BATCH)
    mailbox.advance(2)
    return mailbox, timer


def test_activation_requires_publication_and_time_then_retains_exact_native_words_without_rx():
    mailbox, timer = ready()
    before = (mailbox.completed, mailbox.replies, mailbox.acknowledgements)
    stage(mailbox, mailbox.ACTIVATION_BATCH)
    mailbox.advance(100)
    assert mailbox.activation_batch is None and mailbox.activation_completions == 0
    assert mailbox.completed == before[0]
    mailbox.write(mailbox.CONTROL, 2, 0x0103)
    assert mailbox.header >> 8 == 13  # Halfwords, distinct from three commands.
    mailbox.advance(1)
    assert mailbox.activation_batch is None and mailbox.active == mailbox.ACTIVATION_BATCH
    mailbox.advance(1)
    assert mailbox.activation_batch == mailbox.ACTIVATION_BATCH
    assert mailbox.activation_completions == 1 and mailbox.completed == before[0] + 1
    assert (mailbox.replies, mailbox.acknowledgements) == before[1:]
    assert mailbox.active is None and mailbox.reply is None and mailbox.control == 0
    assert not timer.response_pending and timer.irq.pending == 0
    with pytest.raises(Trap, match='without a completed reply'):
        mailbox.read(mailbox.HEADER, 2)


@pytest.mark.parametrize('strobe', [0x0101, 0x0102, 0x010D])
def test_wrong_command_count_does_not_publish_activation(strobe):
    mailbox, _ = ready()
    stage(mailbox, mailbox.ACTIVATION_BATCH)
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='publish strobe'):
        mailbox.write(mailbox.CONTROL, 2, strobe)
    assert mailbox.snapshot() == before
    mailbox.write(mailbox.CONTROL, 2, 0x0103)
    mailbox.advance(2)
    assert mailbox.activation_completions == 1


@pytest.mark.parametrize('field', ['resource_setup', 'selector', 'audio_setup', 'sound_parameter'])
def test_activation_requires_its_completed_preceding_setup(field):
    mailbox, _ = ready()
    setattr(mailbox, field, None)
    for index, word in enumerate(mailbox.ACTIVATION_BATCH):
        mailbox.write(mailbox.WINDOW + 4 * index, 2, word)
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='completed native setup sequence'):
        mailbox.write(mailbox.HEADER, 2, 13 << 8 | mailbox.sequence)
    assert mailbox.snapshot() == before


@pytest.mark.parametrize('packet', [
    (0x013A,), (0x0115,), DspMailbox.ACTIVATION_BATCH[1:-1],
    DspMailbox.ACTIVATION_BATCH[1:] + (0x013A,),
    (0x013B,) + DspMailbox.ACTIVATION_BATCH[1:],
    DspMailbox.ACTIVATION_BATCH[:-1] + (0x0116,),
    DspMailbox.ACTIVATION_BATCH[:2] + (0xF009,) + DspMailbox.ACTIVATION_BATCH[3:],
    DspMailbox.ACTIVATION_BATCH[:4] + (1,) + DspMailbox.ACTIVATION_BATCH[5:],
])
def test_recognized_activation_does_not_authorize_other_packets_or_factory_values(packet):
    mailbox, _ = ready()
    for index, word in enumerate(packet):
        mailbox.write(mailbox.WINDOW + 4 * index, 2, word)
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='unknown command packet'):
        mailbox.write(mailbox.HEADER, 2, len(packet) << 8 | mailbox.sequence)
    assert mailbox.snapshot() == before


def test_activation_deadline_is_independent_of_host_advance_chunk_size():
    bulk, _ = ready()
    split, _ = ready()
    for mailbox in (bulk, split):
        publish(mailbox, mailbox.ACTIVATION_BATCH)
    bulk.advance(9)
    for _ in range(9):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    assert bulk.activation_completions == 1
