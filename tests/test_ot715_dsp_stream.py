"""Exact early stream transfer: elapsed transport time is not a stream result."""
import pytest

from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from test_ot715_dsp_activation import ready as activation_ready
from test_ot715_dsp_mailbox import publish, stage


def ready():
    mailbox, timer = activation_ready()
    publish(mailbox, mailbox.ACTIVATION_BATCH)
    mailbox.advance(2)
    return mailbox, timer


def test_stream_staging_publication_and_completion_do_not_manufacture_a_receive_result():
    mailbox, timer = ready()
    before = (mailbox.completed, mailbox.replies, mailbox.acknowledgements)
    stage(mailbox, mailbox.BOOT_STREAM_BATCH)
    mailbox.advance(20)
    assert mailbox.boot_stream_batch is None and mailbox.boot_stream_completions == 0
    assert mailbox.completed == before[0]
    mailbox.write(mailbox.CONTROL, 2, 0x0102)
    assert mailbox.header >> 8 == 8  # Two commands, eight halfwords.
    mailbox.advance(1)
    assert mailbox.active == mailbox.BOOT_STREAM_BATCH
    assert mailbox.boot_stream_completions == 0
    mailbox.advance(1)
    assert mailbox.boot_stream_batch == mailbox.BOOT_STREAM_BATCH
    assert mailbox.boot_stream_completions == 1
    assert mailbox.completed == before[0] + 1
    assert (mailbox.replies, mailbox.acknowledgements) == before[1:]
    assert mailbox.control == 0 and mailbox.active is None and mailbox.reply is None
    assert not timer.response_pending and timer.irq.pending == 0
    with pytest.raises(Trap, match='without a completed reply'):
        mailbox.read(mailbox.HEADER, 2)


@pytest.mark.parametrize('strobe', [0x0101, 0x0103, 0x0108])
def test_stream_command_count_is_distinct_from_word_count(strobe):
    mailbox, _ = ready()
    stage(mailbox, mailbox.BOOT_STREAM_BATCH)
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='publish strobe'):
        mailbox.write(mailbox.CONTROL, 2, strobe)
    assert mailbox.snapshot() == before
    mailbox.write(mailbox.CONTROL, 2, 0x0102)
    mailbox.advance(2)
    assert mailbox.boot_stream_completions == 1


def test_stream_transfer_cannot_overtake_initial_activation():
    mailbox, _ = activation_ready()
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='completed initial activation'):
        stage(mailbox, mailbox.BOOT_STREAM_BATCH)
    assert mailbox.published == before['published']
    assert mailbox.packet is None and mailbox.active is None and mailbox.due is None
    assert mailbox.boot_stream_completions == 0


@pytest.mark.parametrize('packet', [
    DspMailbox.BOOT_STREAM_BATCH[:4], DspMailbox.BOOT_STREAM_BATCH[4:],
    DspMailbox.BOOT_STREAM_BATCH[4:] + DspMailbox.BOOT_STREAM_BATCH[:4],
    (0x0437, 1, 0x1CBB, 0) + DspMailbox.BOOT_STREAM_BATCH[4:],
    (0x0437, 1, 0x1CBA, 1) + DspMailbox.BOOT_STREAM_BATCH[4:],
    DspMailbox.BOOT_STREAM_BATCH[:5] + (0x1459, 0, 0xFF),
    DspMailbox.BOOT_STREAM_BATCH[:6] + (1, 0xFF),
    DspMailbox.BOOT_STREAM_BATCH[:-1] + (0,),
])
def test_stream_batch_does_not_authorize_arbitrary_dsp_writes(packet):
    mailbox, _ = ready()
    for index, word in enumerate(packet):
        mailbox.write(mailbox.WINDOW + 4 * index, 2, word)
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='unknown command packet'):
        mailbox.write(mailbox.HEADER, 2, len(packet) << 8 | mailbox.sequence)
    assert mailbox.snapshot() == before


def test_stream_deadline_is_independent_of_host_advance_chunk_size():
    bulk, _ = ready()
    split, _ = ready()
    for mailbox in (bulk, split):
        publish(mailbox, mailbox.BOOT_STREAM_BATCH)
    bulk.advance(9)
    for _ in range(9):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    assert bulk.boot_stream_completions == 1


def test_native_stream_control_order_and_time_do_not_create_a_playback_reply():
    mailbox, timer = ready()
    with pytest.raises(Trap, match='completed initial stream transfer'):
        stage(mailbox, mailbox.STREAM_CONTROL)
    mailbox, timer = ready()
    publish(mailbox, mailbox.BOOT_STREAM_BATCH)
    mailbox.advance(2)
    before = mailbox.replies, mailbox.acknowledgements
    stage(mailbox, mailbox.STREAM_CONTROL)
    mailbox.advance(5)
    assert mailbox.stream_control is None and mailbox.stream_control_completions == 0
    with pytest.raises(Trap, match='publish strobe'):
        mailbox.write(mailbox.CONTROL, 2, 0x0102)
    mailbox.write(mailbox.CONTROL, 2, 0x0101)
    mailbox.advance(1)
    assert mailbox.stream_control is None
    mailbox.advance(1)
    assert mailbox.stream_control == 3 and mailbox.stream_control_completions == 1
    assert mailbox.reply is None and mailbox.control == 0 and mailbox.active is None
    assert (mailbox.replies, mailbox.acknowledgements) == before
    assert timer.irq.pending == 0 and not timer.response_pending


@pytest.mark.parametrize('packet', [(0x0225, 0), (0x0225, 1),
                                    (0x0225, 4), (0x0225, 3, 0), (0x0325, 3)])
def test_stream_control_does_not_authorize_other_operations(packet):
    mailbox, _ = ready()
    publish(mailbox, mailbox.BOOT_STREAM_BATCH)
    mailbox.advance(2)
    before = mailbox.completed
    with pytest.raises(Trap, match='unknown command packet'):
        stage(mailbox, packet)
    assert mailbox.completed == before and mailbox.stream_control is None


def test_stream_stop_cannot_precede_completed_startup_data():
    mailbox, _ = ready()
    publish(mailbox, mailbox.BOOT_STREAM_BATCH)
    mailbox.advance(2)
    with pytest.raises(Trap, match='completed startup data sequence'):
        stage(mailbox, mailbox.STREAM_STOP)
    assert mailbox.stream_stop is None and mailbox.stream_stop_completions == 0
