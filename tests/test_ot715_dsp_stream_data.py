"""Bounded opaque selector-zero stream transport, without playback responses."""
import pytest

from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from test_ot715_dsp_mailbox import publish, stage
from test_ot715_dsp_stream import ready as stream_ready

FIRST = (0x093C, 0x003B, 0x1003, 0x9204, 0x7402, 0x05F7, 0x0316, 0x7402, 0x0400)
SECOND = (0x093C, 0x05F7, 0x0316, 0x7402, 0x05F7, 0x0316, 0x7402, 0x05F7, 0x0400)


def ready():
    mailbox, timer = stream_ready()
    publish(mailbox, mailbox.BOOT_STREAM_BATCH)
    mailbox.advance(2)
    publish(mailbox, mailbox.STREAM_CONTROL)
    mailbox.advance(2)
    return mailbox, timer


def test_data_publication_and_each_delayed_completion_preserve_absent_rx():
    mailbox, timer = ready()
    before = mailbox.replies, mailbox.acknowledgements
    for count, packet in enumerate((FIRST, SECOND), 1):
        stage(mailbox, packet)
        mailbox.advance(4)
        assert mailbox.stream_data_completions == count - 1
        with pytest.raises(Trap, match='publish strobe'):
            mailbox.write(mailbox.CONTROL, 2, 0x0109)
        mailbox.write(mailbox.CONTROL, 2, 0x0101)
        mailbox.advance(1)
        assert mailbox.stream_data_completions == count - 1
        mailbox.advance(1)
        assert mailbox.stream_data_completions == count and mailbox.stream_data == packet
        assert mailbox.reply is None and mailbox.control == 0 and mailbox.active is None
    assert (mailbox.replies, mailbox.acknowledgements) == before
    assert timer.irq.pending == 0 and not timer.response_pending
    with pytest.raises(Trap, match='without a completed reply'):
        mailbox.read(mailbox.HEADER, 2)


@pytest.mark.parametrize('packet', [FIRST[:-1], FIRST + (0,), (0x093D,) + FIRST[1:],
                                  FIRST[:-1] + (0,), (0x083C,) + FIRST[1:]])
def test_data_does_not_authorize_different_shapes(packet):
    mailbox, _ = ready()
    with pytest.raises(Trap, match='unknown command packet'):
        stage(mailbox, packet)
    assert mailbox.stream_data_completions == 0


def test_data_cannot_overtake_stream_control():
    mailbox, _ = stream_ready()
    publish(mailbox, mailbox.BOOT_STREAM_BATCH)
    mailbox.advance(2)
    with pytest.raises(Trap, match='completed initial stream control'):
        stage(mailbox, FIRST)
    assert mailbox.stream_data is None and mailbox.stream_data_completions == 0


def test_data_delay_does_not_depend_on_host_advance_chunk_size():
    bulk, _ = ready()
    split, _ = ready()
    for mailbox in (bulk, split):
        publish(mailbox, FIRST)
    bulk.advance(7)
    for _ in range(7):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()


def test_data_predicate_rejects_invalid_words():
    for word in (-1, 0x10000, True, None):
        assert not DspMailbox.is_stream_data(FIRST[:2] + (word,) + FIRST[3:])
