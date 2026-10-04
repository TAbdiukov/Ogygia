"""Musical DSP completion is timed separately from transport and host output."""
from types import SimpleNamespace

import pytest

from ot715.dsp_mailbox import DspMailbox
from ot715.frame_timer import FrameTimer
from ot715.interrupts import InterruptController
from ot715.pacing import bounded_board_ticks
from test_ot715_dsp_mailbox import publish, consume


class SoundGuard:
    def __init__(self):
        self.sound_endpoint = SimpleNamespace(playback_ticks=7)
        self.accepted = []
        self.acknowledged = []

    def __call__(self, packet):
        self.accepted.append(packet)
        return True

    def stream_received(self, packet):
        return (0x02B7, 0x73)

    def reply_acknowledged(self, packet):
        self.acknowledged.append(packet)


def startup_mailbox():
    guard = SoundGuard()
    irq = InterruptController()
    timer = FrameTimer(irq, offline=True)
    mailbox = DspMailbox(timer, offline=True, guard=guard, reply_ticks=2)
    mailbox.stream_control_completions, mailbox.stream_control = 1, 3
    packet = (0x093C, 0x01FE, 0, 0, 0, 0, 0, 0, 0x0400)
    publish(mailbox, packet)
    return mailbox, guard, irq, timer, packet


def test_transport_finishes_before_score_reply_and_exact_deadline_raises_normal_irq():
    mailbox, guard, irq, timer, packet = startup_mailbox()
    mailbox.advance(2)
    assert mailbox.completed == mailbox.stream_data_completions == 1
    assert mailbox.active is None and mailbox.reply is None and mailbox.control == 0
    assert mailbox.sound_due == 9 and mailbox.sound_reply == (0x02B7, 0x73)
    assert mailbox.sound_request == packet and mailbox.replies == irq.pending == 0
    mailbox.advance(6)
    assert mailbox.reply is None and not timer.response_pending
    mailbox.advance(1)
    assert mailbox.reply == (0x02B7, 0x73) and mailbox.reply_request == packet
    assert mailbox.sound_due is mailbox.sound_reply is mailbox.sound_request is None
    assert timer.response_pending and irq.pending == 1
    assert consume(mailbox) == (0x02B7, 0x73)
    assert guard.acknowledged == [packet]
    assert mailbox.completed == 1 and mailbox.replies == mailbox.acknowledgements == 1


@pytest.mark.parametrize('pending', ['staged', 'packet', 'active', 'reply'])
def test_due_sound_does_not_overwrite_native_transport_or_unread_reply(pending):
    mailbox, _, _, _, _ = startup_mailbox()
    mailbox.advance(2)
    if pending == 'staged': mailbox.staged[0] = 0x012B
    elif pending == 'packet': mailbox.packet = mailbox.QUERY
    elif pending == 'active': mailbox.active, mailbox.due = mailbox.QUERY, 12
    else: mailbox.reply, mailbox.reply_request = (0x02A8, 6), mailbox.SELECTOR
    mailbox.advance(7)
    assert mailbox.sound_due == 9 and mailbox.sound_reply == (0x02B7, 0x73)
    assert mailbox.replies == 0
    if pending == 'staged': mailbox.staged.clear()
    elif pending == 'packet': mailbox.packet = None
    elif pending == 'active': mailbox.active = mailbox.due = None
    else: mailbox.reply = mailbox.reply_request = None
    mailbox.advance(0)
    assert mailbox.sound_due is None and mailbox.reply == (0x02B7, 0x73)


def test_bulk_and_split_advancement_produce_the_same_score_completion():
    bulk, _, _, _, _ = startup_mailbox()
    split, _, _, _, _ = startup_mailbox()
    bulk.advance(20)
    for _ in range(20): split.advance(1)
    for field in ('ticks', 'sequence', 'reply', 'reply_request', 'reply_header',
                  'sound_due', 'sound_reply', 'sound_request', 'completed', 'replies'):
        assert getattr(bulk, field) == getattr(split, field)


def test_pacing_stops_at_sound_deadline_but_allows_a_blocking_transaction_to_finish():
    mailbox, _, _, timer, _ = startup_mailbox()
    mailbox.advance(2)
    timer.control, timer.configuration = 0, 0
    device = SimpleNamespace(ticks=0, frame_due=None, power_due=None, aux_power_due=None)
    machine = SimpleNamespace(frame_timer=timer, dsp=device,
        serial=SimpleNamespace(ticks=0, due=None, endpoint=SimpleNamespace(ticks=0, adc_due=None)),
        aux_serial=SimpleNamespace(ticks=0, tx_due=None, rx_due=None, pending_events=0, rx=[]),
        dsp_mailbox=mailbox, flash=SimpleNamespace(pending=None), pending=None)
    assert bounded_board_ticks(machine, 100) == 7
    mailbox.staged[0] = 0x012B
    mailbox.advance(7)
    assert bounded_board_ticks(machine, 100) == 100
    mailbox.staged.clear()
    mailbox.active, mailbox.due = mailbox.QUERY, 12
    assert bounded_board_ticks(machine, 100) == 3
