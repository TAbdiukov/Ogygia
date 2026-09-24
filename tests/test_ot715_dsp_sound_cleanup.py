"""Original cleanup queue token authorizes exactly one delayed five-word TX."""
import struct

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_sound_cleanup import cleanup, original_enqueue, SLOT  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.fixture
def native_batch(cleanup):
    machine, guard, observer = cleanup
    assert original_enqueue(machine) == 0
    assert observer.queued == [SLOT] and observer.candidate is None
    # Isolate sufficient queue capacity for the following native035E enqueue.
    # Both packet contents and contiguous writes are made by original code.
    machine.w32(0x0307EF94, SLOT + 20)
    machine.write(0x0307EBF8, b'\0\x83\0\0')
    machine.cpu.set_reg(0, 0x0307EBF8)
    execute_original(machine, 0x03C02A94, 0x14676)
    assert machine.cpu.reg(0) == 0
    assert machine.read(SLOT, 10) == struct.pack('<5H', *guard.SOUND_CLEANUP_BATCH)
    assert observer.queued == [SLOT] and observer.enqueued == 1
    mailbox = machine.dsp_mailbox
    # Producer runs during release; later publication requires its completion.
    guard.stream_release_inflight = None
    mailbox.stream_release = guard.STREAM_RELEASE
    mailbox.stream_release_completions = 1
    return machine, guard, observer


def stage(machine, guard, packet=None):
    mailbox = machine.dsp_mailbox
    packet = guard.SOUND_CLEANUP_BATCH if packet is None else packet
    for index, word in enumerate(packet):
        machine.cpu.branch(0x03C39137)
        machine.cpu.set_reg(1, SLOT + index * 2 + 2)
        mailbox.write(mailbox.WINDOW + index * 4, 2, word)
    machine.cpu.branch(0x6023)
    mailbox.write(mailbox.HEADER, 2, len(packet) << 8 | mailbox.sequence)


def sources(machine, guard):
    for index, word in enumerate(guard.SOUND_CLEANUP_BATCH):
        machine.cpu.set_reg(1, SLOT + index * 2 + 2)
        guard.word_staged(0x06003804 + index * 4, word)
    machine.cpu.branch(0x6023)


def publish(machine, strobe=0x0102):
    machine.cpu.branch(0x63C3)
    machine.dsp_mailbox.write(machine.dsp_mailbox.CONTROL, 2, strobe)


def test_original_both_producers_authorize_only_delayed_silent_cleanup(native_batch):
    machine, guard, observer = native_batch
    mailbox = machine.dsp_mailbox
    assert guard.SOUND_CLEANUP_BATCH == DspMailbox.SOUND_CLEANUP_BATCH
    before = mailbox.completed, mailbox.replies, mailbox.acknowledgements
    stage(machine, guard)
    assert observer.queued == [] and observer.inflight == SLOT and observer.reserved == 1
    mailbox.advance(10)
    assert mailbox.sound_cleanup_batch is None and mailbox.sound_cleanup_completions == 0
    assert observer.completions == 0 and mailbox.completed == before[0]
    publish(machine)
    before_guest = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    mailbox.advance(1)
    assert mailbox.active == guard.SOUND_CLEANUP_BATCH and observer.completions == 0
    mailbox.advance(1)
    assert mailbox.sound_cleanup_batch == guard.SOUND_CLEANUP_BATCH
    assert mailbox.sound_cleanup_completions == observer.completions == 1
    assert mailbox.sound_parameter == 0xE0E7 and mailbox.audio_setup == (0x8300, 0)
    assert mailbox.completed == before[0] + 1
    assert (mailbox.replies, mailbox.acknowledgements) == before[1:]
    assert mailbox.reply is None and mailbox.control == 0 and mailbox.active is None
    assert not machine.frame_timer.response_pending and machine.irq.pending == 0
    assert guard.sound_cleanup_inflight is None and observer.inflight is None
    assert before_guest == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    assert machine.factory_fallback.sound_resources.signed_queue == []
    assert machine.factory_fallback.sound_resources.signed_requests == 0


@pytest.mark.parametrize('strobe', [0x0101, 0x0103, 0x0105])
def test_cleanup_strobe_counts_two_commands_not_five_words(native_batch, strobe):
    machine, guard, observer = native_batch
    stage(machine, guard)
    before = machine.dsp_mailbox.snapshot(), observer.snapshot()
    with pytest.raises(Trap, match='publish strobe'):
        publish(machine, strobe)
    assert (machine.dsp_mailbox.snapshot(), observer.snapshot()) == before
    publish(machine)
    machine.dsp_mailbox.advance(2)
    assert observer.completions == 1


def test_cleanup_authorization_survives_native_queue_and_state_reuse(native_batch):
    machine, guard, observer = native_batch
    stage(machine, guard)
    machine.write(SLOT, bytes(10))
    machine.write(0x0307EBF8, bytes(4))
    machine.write(0x0307EBA7, b'\xff')
    machine.write(0x03098714, bytes(0x30))
    guard.transmitted_words.clear()
    assert guard(guard.SOUND_CLEANUP_BATCH)
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(guard.SOUND_CLEANUP_BATCH)
    publish(machine)
    machine.dsp_mailbox.advance(2)
    assert observer.completions == 1
    sources(machine, guard)
    with pytest.raises(Trap, match='successful queue sources|first completed startup release'):
        guard.staged(guard.SOUND_CLEANUP_BATCH)
    with pytest.raises(Trap, match='no reserved authorization'):
        guard.completed(guard.SOUND_CLEANUP_BATCH)


@pytest.mark.parametrize('mutation', ['source', 'word', 'missing', 'extra', 'pc', 'arm', 'irq'])
def test_cleanup_rejects_altered_sources_or_publication_context(native_batch, mutation):
    machine, guard, observer = native_batch
    sources(machine, guard)
    if mutation == 'source': guard.transmitted_words[4] = (SLOT + 10, 0)
    elif mutation == 'word': guard.transmitted_words[4] = (SLOT + 8, 1)
    elif mutation == 'missing': del guard.transmitted_words[0]
    elif mutation == 'extra': guard.transmitted_words[5] = (SLOT + 10, 0)
    elif mutation == 'pc': machine.cpu.branch(0x6021)
    elif mutation == 'arm': machine.cpu.branch(0x6022)
    else: machine.uc.reg_write(UC_ARM_REG_CPSR, (machine.cpu.cpsr & ~31) | 0x12)
    with pytest.raises(Trap, match='original successful queue sources'):
        guard.staged(guard.SOUND_CLEANUP_BATCH)
    assert observer.queued == [SLOT] and observer.reserved == guard.sound_cleanup_consumed == 0


@pytest.mark.parametrize('mutation', ['missing', 'different', 'duplicate', 'candidate', 'not-enqueued'])
def test_cleanup_requires_the_successful_producer_token(native_batch, mutation):
    machine, guard, observer = native_batch
    sources(machine, guard)
    if mutation == 'missing': observer.queued.clear()
    elif mutation == 'different': observer.queued[:] = [SLOT + 4]
    elif mutation == 'duplicate': observer.queued.append(SLOT)
    elif mutation == 'candidate': observer.candidate = (0x0306EF08, True)
    else: observer.enqueued = 0
    with pytest.raises(Trap, match='original successful queue sources'):
        guard.staged(guard.SOUND_CLEANUP_BATCH)
    assert observer.reserved == 0


@pytest.mark.parametrize('pointer', [0x0307EC96, 0x0307EF8C])
def test_cleanup_does_not_authorize_an_out_of_range_or_wrapped_tail_batch(native_batch, pointer):
    machine, guard, observer = native_batch
    # Isolate a changed source/token checkpoint. Neither this fixture nor the
    # transport claims support for wrapping between the two queued commands.
    observer.queued[:] = [pointer]
    guard.transmitted_words = {
        index: (pointer + 2 * index, word)
        for index, word in enumerate(guard.SOUND_CLEANUP_BATCH)}
    machine.cpu.branch(0x6023)
    with pytest.raises(Trap, match='original successful queue sources'):
        guard.staged(guard.SOUND_CLEANUP_BATCH)
    assert observer.reserved == 0


@pytest.mark.parametrize('owner,field,value', [
    ('mailbox', 'stream_release_completions', 0), ('mailbox', 'stream_release_completions', 2),
    ('mailbox', 'stream_release', None), ('mailbox', 'sound_cleanup_completions', 1),
    ('endpoint', 'completions', 0), ('endpoint', 'acknowledgements', 0),
    ('endpoint', 'acknowledgements', 2), ('endpoint', 'reply_pending', True),
])
def test_cleanup_requires_completed_release_and_acknowledged_endpoint(native_batch, owner, field, value):
    machine, guard, observer = native_batch
    sources(machine, guard)
    target = machine.dsp_mailbox if owner == 'mailbox' else guard.sound_endpoint
    setattr(target, field, value)
    with pytest.raises(Trap, match='first completed startup release'):
        guard.staged(guard.SOUND_CLEANUP_BATCH)
    assert observer.queued == [SLOT] and observer.reserved == 0


def test_cleanup_header_cannot_overtake_release_transport(native_batch):
    machine, guard, observer = native_batch
    machine.dsp_mailbox.stream_release_completions = 0
    with pytest.raises(Trap, match='completed startup release'):
        stage(machine, guard)
    assert observer.queued == [SLOT] and observer.reserved == 0


@pytest.mark.parametrize('address', [0x0307EBF8, 0x0307EBFA])
def test_cleanup_requires_current_original_audio_configuration(native_batch, address):
    machine, guard, observer = native_batch
    sources(machine, guard)
    machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='audio setup native configuration changed'):
        guard.staged(guard.SOUND_CLEANUP_BATCH)
    assert observer.reserved == 0


@pytest.mark.parametrize('address', [0x5754, 0x57C6, 0x592C, 0xC5F4,
    0x03C029E2, 0x03C046A4, 0x03C02A94, 0x03C413D0, 0x03C464D8])
def test_cleanup_code_stays_checked_through_delayed_completion(native_batch, address):
    machine, guard, observer = native_batch
    stage(machine, guard)
    publish(machine)
    original = machine.read(address, 1)
    try:
        machine.write(address, bytes((original[0] ^ 1,)))
        before = machine.dsp_mailbox.snapshot(), observer.snapshot()
        with pytest.raises(Trap, match='original code changed'):
            machine.dsp_mailbox.advance(2)
        assert (machine.dsp_mailbox.snapshot(), observer.snapshot()) == before
    finally:
        machine.write(address, original)
    machine.dsp_mailbox.advance(2)
    assert observer.completions == 1


@pytest.mark.parametrize('packet', [
    (0x0243, 0xE0E7), (0x0243, 0xE0E6, 0x035E, 0x8300, 0),
    (0x035E, 0x8300, 0, 0x0243, 0xE0E7),
    (0x0243, 0xE0E7, 0x035E, 0x8304, 0),
    (0x0243, 0xE0E7, 0x035E, 0x8300, 1),
])
def test_cleanup_does_not_authorize_changed_or_reordered_batches(native_batch, packet):
    machine, guard, observer = native_batch
    with pytest.raises(Trap, match='unknown command packet'):
        stage(machine, guard, packet)
    assert observer.queued == [SLOT] and observer.reserved == 0


def test_strict_mailbox_rejects_cleanup_without_consuming_native_token(native_batch):
    machine, guard, observer = native_batch
    machine.dsp_mailbox.offline = False
    with pytest.raises(Trap, match='explicit offline profile'):
        stage(machine, guard)
    assert observer.queued == [SLOT] and observer.reserved == 0
