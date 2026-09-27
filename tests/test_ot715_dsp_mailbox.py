"""Real request/response causality at the bounded offline DSP mailbox boundary."""
import pytest

from ot715.dsp_mailbox import DspMailbox
from ot715.frame_timer import FrameTimer
from ot715.interrupts import InterruptController
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401


def device(**kwargs):
    return DspMailbox(offline=True, guard=lambda packet: True, **kwargs)


def stage(mailbox, packet):
    for index, word in enumerate(packet):
        mailbox.write(mailbox.WINDOW + 4 * index, 2, word)
    mailbox.write(mailbox.HEADER, 2, len(packet) << 8 | mailbox.sequence)


def publish(mailbox, packet):
    stage(mailbox, packet)
    strobe = {mailbox.SOUND_BATCH: 0x102, mailbox.ACTIVATION_BATCH: 0x103,
              mailbox.BOOT_STREAM_BATCH: 0x102}.get(packet, 0x101)
    mailbox.write(mailbox.CONTROL, 2, strobe)


def consume(mailbox):
    header = mailbox.read(mailbox.HEADER, 2)
    words = tuple(mailbox.read(mailbox.WINDOW + 4 * n, 2) for n in range(header >> 8))
    mailbox.write(mailbox.CONTROL, 2, mailbox.read(mailbox.CONTROL, 2) & 0xFDFF)
    return words


def test_identity_requires_payload_header_publish_time_and_native_style_acknowledgement():
    irq = InterruptController()
    timer = FrameTimer(irq, offline=True)
    mailbox = device(frame_timer=timer)
    stage(mailbox, mailbox.QUERY)
    assert mailbox.read(mailbox.WINDOW, 2) == 0x12B  # Original outgoing history copy.
    mailbox.advance(100)
    assert mailbox.replies == mailbox.published == irq.pending == 0
    mailbox.write(mailbox.CONTROL, 2, 0x101)
    mailbox.advance(1)
    assert irq.pending == 0
    mailbox.advance(1)
    assert irq.pending == 1 and timer.response_pending
    assert timer.read(timer.TIMER_STATUS, 2) == 2
    assert mailbox.read(mailbox.CONTROL, 2) == 0x201
    assert mailbox.read(mailbox.HEADER, 2) == 0x0B01
    assert consume(mailbox) == (0x0BA1,) + (0,) * 10
    assert mailbox.sequence == 2 and mailbox.acknowledgements == 1
    assert mailbox.reply is None and mailbox.control == 1


def test_exact_diagnostic_read_requires_start_and_reports_completion_only_after_its_deadline():
    mailbox = device(reply_ticks=1, selftest_ticks=4)
    publish(mailbox, mailbox.START)
    mailbox.advance(1)
    assert mailbox.selftest_started and not mailbox.selftest_complete and mailbox.reply is None
    publish(mailbox, mailbox.RESULT)
    mailbox.advance(1)
    assert consume(mailbox) == (0x03E0, 0, 0)
    mailbox.advance(3)
    assert mailbox.selftest_complete
    publish(mailbox, mailbox.RESULT)
    mailbox.advance(1)
    assert consume(mailbox) == (0x03E0, 0, 1)
    assert mailbox.published == mailbox.completed == 3


def test_read_and_header_staging_do_not_advance_virtual_diagnostic_time():
    mailbox = device(selftest_ticks=4)
    publish(mailbox, mailbox.START)
    mailbox.advance(2)
    stage(mailbox, mailbox.RESULT)
    before = mailbox.snapshot()
    for _ in range(20):
        assert mailbox.read(mailbox.WINDOW, 2) == 0x0336
    assert mailbox.snapshot() == before and not mailbox.selftest_complete


def test_split_and_bulk_time_have_the_same_transaction_and_operation_deadlines():
    bulk, split = device(), device()
    for mailbox in (bulk, split):
        publish(mailbox, mailbox.START)
    bulk.advance(20)
    for _ in range(20):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    for mailbox in (bulk, split):
        publish(mailbox, mailbox.RESULT)
    bulk.advance(20)
    for _ in range(20):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()


@pytest.mark.parametrize('packet', [(0x012C,), (0x0437, 1, 0x3025, 1),
                                    (0x0437, 2, 0x3024, 1), (0x0437, 1, 0x3024, 0),
                                    (0x0336, 1, 0x3024), (0x045D, 3, 0x03FE, 0xA000),
                                    (0x045D, 4, 0x03FE, 0xA002),
                                    (0x027C, 0xFF05), (0x027C, 0x0006),
                                    (0x035E, 0x0300, 0), (0x035E, 0, 1), (0x035E, 0x8000, 1),
                                    (0x0243, 0xE000), (0x0243, 0xE101), (0x0243, 0xE100, 0),
                                    (0x0243, 0xE100, 0x035E, 0x8300, 0),
                                    (0x035E, 0x8300, 0, 0x0243, 0xE101)])
def test_unknown_commands_and_address_variants_do_not_create_success(packet):
    mailbox = device()
    for index, word in enumerate(packet):
        mailbox.write(mailbox.WINDOW + 4 * index, 2, word)
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='unknown command packet'):
        mailbox.write(mailbox.HEADER, 2, len(packet) << 8)
    assert mailbox.snapshot() == before


def test_diagnostic_read_without_start_and_overlapping_start_are_explicit_blockers():
    mailbox = device(selftest_ticks=20)
    with pytest.raises(Trap, match='without its preceding start'):
        stage(mailbox, mailbox.RESULT)
    mailbox = device(selftest_ticks=20)
    publish(mailbox, mailbox.START)
    mailbox.advance(2)
    with pytest.raises(Trap, match='operation is pending'):
        stage(mailbox, mailbox.START)


def test_resource_setup_requires_completed_diagnostic_then_finishes_without_reply_or_irq():
    timer = FrameTimer(InterruptController(), offline=True)
    mailbox = device(frame_timer=timer)
    with pytest.raises(Trap, match='before the native diagnostic completes'):
        stage(mailbox, mailbox.RESOURCE_SETUP)
    # A rejected packet cannot be republished; use a fresh device for the
    # complete ordered transaction sequence.
    mailbox = device(frame_timer=timer)
    publish(mailbox, mailbox.START)
    mailbox.advance(4)
    assert mailbox.selftest_complete
    sequence = mailbox.sequence
    publish(mailbox, mailbox.RESOURCE_SETUP)
    assert mailbox.resource_setup is None
    mailbox.advance(1)
    assert mailbox.resource_setup is None and mailbox.active is not None
    mailbox.advance(1)
    assert mailbox.resource_setup == (4, 0x03FE, 0xA000)
    assert mailbox.active is None and mailbox.control == 0
    assert mailbox.reply is None and mailbox.replies == mailbox.acknowledgements == 0
    assert mailbox.sequence == sequence + 1 and mailbox.completed == 2
    assert not timer.response_pending and timer.irq.pending == 0
    with pytest.raises(Trap, match='without a completed reply'):
        mailbox.read(mailbox.HEADER, 2)


def test_selector_reply_follows_exact_prior_setup_and_elapsed_transaction_time():
    with pytest.raises(Trap, match='before its completed resource setup'):
        stage(device(), DspMailbox.SELECTOR)
    timer = FrameTimer(InterruptController(), offline=True)
    mailbox = device(frame_timer=timer)
    publish(mailbox, mailbox.START)
    mailbox.advance(4)
    publish(mailbox, mailbox.RESOURCE_SETUP)
    mailbox.advance(2)
    publish(mailbox, mailbox.SELECTOR)
    mailbox.advance(1)
    assert mailbox.reply is None and mailbox.selector is None
    assert not timer.response_pending
    mailbox.advance(1)
    assert mailbox.selector == 6 and timer.response_pending
    assert timer.read(timer.TIMER_STATUS, 2) == 2
    # Request's FF is not an incoming status. The original parser expects
    # the requested selector in low8 and an explicit offline result in high8.
    assert consume(mailbox) == (0x02A8, 6)
    assert mailbox.replies == mailbox.acknowledgements == 1


@pytest.mark.parametrize('packet', DspMailbox.AUDIO_SETUPS)
def test_exact_audio_configuration_retains_words_after_selection_without_faking_a_reply(packet):
    with pytest.raises(Trap, match='before its completed selector transaction'):
        stage(device(), packet)
    timer = FrameTimer(InterruptController(), offline=True)
    mailbox = device(frame_timer=timer)
    publish(mailbox, mailbox.START)
    mailbox.advance(4)
    publish(mailbox, mailbox.RESOURCE_SETUP)
    mailbox.advance(2)
    publish(mailbox, mailbox.SELECTOR)
    mailbox.advance(2)
    assert consume(mailbox) == (0x02A8, 6)
    timer.read(timer.TIMER_STATUS, 2)
    publish(mailbox, packet)
    assert mailbox.audio_setup is None
    mailbox.advance(1)
    assert mailbox.audio_setup is None
    mailbox.advance(1)
    assert mailbox.audio_setup == packet[1:]
    assert mailbox.active is None and mailbox.reply is None and mailbox.control == 0
    assert mailbox.replies == mailbox.acknowledgements == 1
    assert not timer.response_pending and timer.irq.pending == 0


def test_strict_mode_and_missing_or_expired_consumer_guard_reject_response():
    with pytest.raises(Trap, match='offline profile'):
        DspMailbox().write(DspMailbox.WINDOW, 2, 0x12B)
    with pytest.raises(Trap, match='verified original consumer'):
        stage(DspMailbox(offline=True), DspMailbox.QUERY)
    allowed = [True]
    mailbox = DspMailbox(offline=True, guard=lambda packet: allowed[0])
    publish(mailbox, mailbox.QUERY)
    before = mailbox.snapshot()
    allowed[0] = False
    with pytest.raises(Trap, match='verified original consumer'):
        mailbox.advance(2)
    assert mailbox.snapshot() == before
    allowed[0] = True
    mailbox.advance(2)
    allowed[0] = False
    for address in (mailbox.HEADER, mailbox.CONTROL, mailbox.WINDOW):
        with pytest.raises(Trap, match='verified original consumer'):
            mailbox.read(address, 2)


@pytest.mark.parametrize('batch', [False, True])
def test_signed_sound_parameter_completes_after_its_configuration_without_reply_or_irq(batch):
    packet = DspMailbox.SOUND_BATCH if batch else DspMailbox.SOUND_PARAMETER
    with pytest.raises(Trap, match='before its completed'):
        stage(device(), packet)
    timer = FrameTimer(InterruptController(), offline=True)
    mailbox = device(frame_timer=timer)
    for setup_packet, ticks in ((mailbox.START, 4), (mailbox.RESOURCE_SETUP, 2), (mailbox.SELECTOR, 2)):
        publish(mailbox, setup_packet)
        mailbox.advance(ticks)
    consume(mailbox)
    timer.read(timer.TIMER_STATUS, 2)
    if not batch:
        publish(mailbox, (0x035E, 0x8300, 0))
        mailbox.advance(2)
    publish(mailbox, packet)
    mailbox.advance(1)
    assert mailbox.sound_parameter is None
    mailbox.advance(1)
    assert mailbox.sound_parameter == 0xE100
    assert mailbox.audio_setup == (0x8300, 0)
    assert mailbox.replies == mailbox.acknowledgements == 1
    assert mailbox.reply is None and mailbox.control == 0
    assert not timer.response_pending and timer.irq.pending == 0


def test_batch_strobe_counts_two_commands_not_five_halfwords():
    mailbox = device()
    mailbox.selector = 6  # Isolate publication after the separately tested setup.
    stage(mailbox, mailbox.SOUND_BATCH)
    before = mailbox.snapshot()
    for value in (0x100, 0x101, 0x105, 2):
        with pytest.raises(Trap, match='publish strobe'):
            mailbox.write(mailbox.CONTROL, 2, value)
        assert mailbox.snapshot() == before
    mailbox.write(mailbox.CONTROL, 2, 0x102)
    mailbox.advance(2)
    assert mailbox.completed == 1 and mailbox.sound_parameter == 0xE100


def test_unread_reply_cannot_be_overwritten_or_acknowledged_before_native_copy():
    mailbox = device()
    publish(mailbox, mailbox.QUERY)
    mailbox.advance(2)
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='full native copy'):
        mailbox.write(mailbox.CONTROL, 2, 1)
    with pytest.raises(Trap, match='unread reply'):
        mailbox.write(mailbox.WINDOW, 2, 0x0336)
    assert mailbox.snapshot() == before
    consume(mailbox)


@pytest.mark.parametrize('address,width', [(DspMailbox.WINDOW, 1), (DspMailbox.WINDOW, 4),
                                          (DspMailbox.WINDOW + 2, 2),
                                          (DspMailbox.CONTROL + 2, 2), (0x06003A00, 2)])
def test_unknown_mailbox_lanes_and_access_widths_remain_strict(address, width):
    mailbox = device()
    with pytest.raises(Trap, match='unsupported register/width'):
        mailbox.write(address, width, 0)
    with pytest.raises(Trap, match='unsupported register/width'):
        mailbox.read(address, width)


def test_packet_sequence_and_complete_staging_are_verified_before_publication():
    mailbox = device()
    mailbox.write(mailbox.WINDOW, 2, 0x12B)
    for header in (0x0101, 0x0200, 0):
        with pytest.raises(Trap, match='sequence|staged halfwords'):
            mailbox.write(mailbox.HEADER, 2, header)
    stage(mailbox, mailbox.QUERY)
    with pytest.raises(Trap, match='repeated'):
        mailbox.write(mailbox.HEADER, 2, 0x100)
    with pytest.raises(Trap, match='after its header'):
        mailbox.write(mailbox.WINDOW, 2, 0x12B)
    with pytest.raises(Trap, match='publish strobe'):
        mailbox.write(mailbox.CONTROL, 2, 0x100)


def test_optional_context_rejects_unverified_arm_mode_and_store_pc():
    context = dict(pc=0x03C39136, state='Thumb', mode=0x13)
    mailbox = device(context=lambda: context)
    mailbox.write(mailbox.WINDOW, 2, 0x12B)
    before = mailbox.snapshot()
    for changed in (dict(pc=0x6020), dict(state='ARM'), dict(mode=0x12)):
        context.update(dict(pc=0x6022, state='Thumb', mode=0x13) | changed)
        with pytest.raises(Trap, match='unverified native consumer'):
            mailbox.write(mailbox.HEADER, 2, 0x100)
        assert mailbox.snapshot() == before


def test_response_cause_combines_with_command_and_countdown_without_losing_pending_state():
    irq = InterruptController()
    timer = FrameTimer(irq, offline=True)
    timer.write(timer.FRAME_CONFIG, 2, 0x60)
    timer.write(timer.CONTROL, 2, 1)
    timer.write(timer.CONTROL, 2, 0)
    timer.write(timer.COUNT_LOW, 2, 0)
    timer.write(timer.COUNT_HIGH, 2, 0)
    timer.advance(8)
    timer.raise_response()
    assert timer.read(timer.FRAME_STATUS, 2) == 1 and irq.pending == 1
    assert timer.read(timer.TIMER_STATUS, 2) == 0xB and irq.pending == 0
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    with pytest.raises(Trap, match='offline profile'):
        FrameTimer().raise_response()


def test_external_original_receiver_copies_reply_sequence_count_and_stride(firmware):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion

    raw = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    machine.memory.map(MemoryRegion(0, 0x30000, 'original copied receiver', 'rwx', 0))
    machine.write(0, raw[0x507188:0x537188])
    machine.memory.map(MemoryRegion(0x03C00000, 0x400000, 'original aliases', 'rwx', 0))
    machine.write(0x03C00000, raw[0x200000:])
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'native queue fixture', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack/return', 'rwx', 0))
    mailbox = device()
    publish(mailbox, mailbox.QUERY)
    mailbox.advance(2)
    mailbox.context = lambda: dict(pc=machine.cpu.reg(15), state='Thumb' if machine.cpu.cpsr & 32 else 'ARM',
                                   mode=machine.cpu.cpsr & 31)
    machine.map_device(0x06003000, 0x1000, mailbox, 'DSP mailbox')
    output, frame = 0x03080000, 0x03080200
    for address, value in ((0x0307EFE0, output), (0x0307EFD8, 0x03081000),
                           (0x0307EFBC, 0x03070000), (0x0307EFE4, frame),
                           (0x0307EFC4, 0x03070000)):
        machine.write(address, value.to_bytes(4, 'little'))
    machine.write(0x0307FC34, b'\x01')

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'native_mailbox_receiver_returned')
        uc.emu_stop()

    machine.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.branch(0x5F1F)
    assert machine.run(1, quantum=1000) == 'native_mailbox_receiver_returned'
    assert machine.read(output, 22) == b'\xA1\x0B' + bytes(20)
    assert machine.read(0x0307FC34, 1) == b'\x02'
    assert machine.u32(0x0307EFEC) == output
    assert machine.u32(0x0307EFE0) == output + 22
    assert machine.read(frame + 12, 2) == b'\x0B\x0B'
    assert mailbox.reply_reads == set(range(11)) and mailbox.acknowledgements == 0
