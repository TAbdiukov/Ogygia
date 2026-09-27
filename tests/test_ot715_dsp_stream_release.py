"""Original state8 cleanup queues one final startup stream release command."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded, stream_release_request  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_sound_endpoint_mailbox import publish_native
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.mark.parametrize('deadline,publication_frame', [
    (0x34D, 0x34D), (0x34D, 0x34E), (0x34D, 0x353),
    (0x296FFF, 0), (0x296FFF, 2),
])
def test_original_state8_cleanup_queues_release_before_later_publication(
        guarded, deadline, publication_frame):
    machine, guard = guarded
    # Isolate the completed startup/clock checkpoint, then execute the actual
    # producer below. Native service notification and clock release are the
    # explicitly isolated boundaries; this is not a complete reset run.
    stream_release_request(machine, guard)
    machine.w32(0x03093E50, deadline)
    machine.w32(0x03093DAC, deadline)
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    machine.write(0x0309870C, b'\x11' * 8)
    machine.write(0x03098714, b'\1\10')
    machine.write(0x0309872B, b'\0')
    machine.write(0x03098733, b'\0')
    machine.write(0x03098737, b'\0\0')
    machine.write(0x03093E78, b'\0')
    machine.write(0x03093E7C, bytes(32))
    execute_original(machine, 0x146E2, 0x1471A)
    machine.write(0x03093FAA, b'\xff\xff')
    calls = []

    def notify(uc, address, size, data):
        calls.append(('notify', machine.cpu.reg(0)))
        machine.cpu.return_call(0)

    def clock_release(uc, address, size, data):
        calls.append(('clock_release', machine.cpu.reg(0)))
        machine.cpu.return_call(0)

    # Service notification and clock client management are isolated boundaries;
    # all state/dispatch/queue/callback stores and packet instructions are native.
    hooks = [machine._code_hook(notify, 0x03CDBA4C),
             machine._code_hook(clock_release, 0x03CC193C)]
    try:
        execute_original(machine, 0x03CD8CD8, 0x14676)
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
    assert calls == [('notify', 0), ('clock_release', 5)]
    assert machine.read(0x0309870C, 8) == bytes(8)
    assert machine.read(0x03098714, 2) == b'\1\0'
    assert machine.read(0x03093FA4, 8) == b'\x37\4\1\0\xba\x1c\1\0'
    assert machine.read(0x0309813C, 2) == b'\1\4'
    assert machine.u32(0x03098140) == 0x03093FA4
    assert machine.read(0x03098144, 1) == b'\4'
    assert machine.read(0x030981A0, 1) == b'\1'
    assert machine.read(0x03093E78, 1) == b'\1'
    assert machine.u32(0x03093E7C) == 0x03CD8CB5
    assert machine.cpu.reg(13) == 0x03001000
    assert machine.u32(0x03093DAC) == deadline
    # The native producer has queued a pointer, not a deadline-dependent TX.
    # Model elapsed frames before publishing its actual four template words.
    machine.w32(0x03093E50, publication_frame)
    packet = tuple(int.from_bytes(machine.read(address, 2), 'little')
                   for address in guard.STREAM_RELEASE_SOURCES)
    machine.dsp_mailbox.guard = guard
    publish_native(machine, guard, packet, guard.STREAM_RELEASE_SOURCES)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    machine.dsp_mailbox.advance(2)
    assert machine.dsp_mailbox.stream_release_completions == 1
    assert guard.stream_release_consumed == 1
    assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)) == before


def test_release_has_separate_delayed_history_and_no_receive_or_guest_side_effect(guarded):
    machine, guard = guarded
    stream_release_request(machine, guard)
    mailbox = machine.dsp_mailbox
    mailbox.guard = guard
    assert guard.STREAM_RELEASE == DspMailbox.STREAM_RELEASE
    publish_native(machine, guard, guard.STREAM_RELEASE, guard.STREAM_RELEASE_SOURCES)
    before_guest = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    before = mailbox.completed, mailbox.replies, mailbox.acknowledgements
    mailbox.advance(1)
    assert mailbox.stream_release is None and mailbox.active == guard.STREAM_RELEASE
    mailbox.advance(1)
    assert mailbox.stream_release == guard.STREAM_RELEASE and mailbox.stream_release_completions == 1
    assert mailbox.stream_control == 3 and mailbox.stream_stop == 2
    assert mailbox.stream_control_completions == mailbox.stream_stop_completions == 1
    assert mailbox.stream_data_completions == 8 and mailbox.completed == before[0] + 1
    assert (mailbox.replies, mailbox.acknowledgements) == before[1:]
    assert mailbox.reply is None and mailbox.control == 0 and mailbox.active is None
    assert not machine.frame_timer.response_pending and machine.irq.pending == 0
    assert before_guest == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))


def test_release_authorization_survives_callback_cleanup_and_cannot_be_reused(guarded):
    machine, guard = guarded
    stream_release_request(machine, guard)
    machine.dsp_mailbox.guard = guard
    publish_native(machine, guard, guard.STREAM_RELEASE, guard.STREAM_RELEASE_SOURCES)
    machine.write(0x03098714, bytes(0x30))
    machine.write(0x03094FA4, bytes(2))
    machine.write(0x0307EB6C, b'\0')
    machine.write(0x03093FA4, bytes(8))
    machine.w32(0x03093E50, 0x3D5)
    machine.cpu.branch(0x03CD8CB5)
    guard.transmitted_words.clear()
    assert guard(guard.STREAM_RELEASE)
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(guard.STREAM_RELEASE)
    machine.dsp_mailbox.advance(2)
    stream_release_request(machine, guard)
    with pytest.raises(Trap, match='first acknowledged startup cleanup'):
        guard(guard.STREAM_RELEASE)
    with pytest.raises(Trap, match='no reserved authorization'):
        guard.completed(guard.STREAM_RELEASE)


@pytest.mark.parametrize('mutation', ['source', 'word', 'missing', 'extra', 'pc', 'arm', 'irq'])
def test_release_rejects_other_native_sources_or_publication_context(guarded, mutation):
    machine, guard = guarded
    stream_release_request(machine, guard)
    if mutation == 'source': guard.transmitted_words[3] = (0x030979F4, 1)
    elif mutation == 'word': guard.transmitted_words[3] = (0x03093FAA, 0)
    elif mutation == 'missing': del guard.transmitted_words[3]
    elif mutation == 'extra': guard.transmitted_words[4] = (0x03093FAC, 0)
    elif mutation == 'pc': machine.cpu.branch(0x6021)
    elif mutation == 'arm': machine.cpu.branch(0x6022)
    else: machine.uc.reg_write(UC_ARM_REG_CPSR, (machine.cpu.cpsr & ~31) | 0x12)
    with pytest.raises(Trap, match='exact native sources'):
        guard.staged(guard.STREAM_RELEASE)
    assert guard.stream_release_consumed == 0


@pytest.mark.parametrize('owner,field,value', [
    ('guard', 'stream_stop_consumed', 0), ('guard', 'stream_data_consumed', 7),
    ('mailbox', 'stream_stop', 3), ('mailbox', 'stream_stop_completions', 0),
    ('mailbox', 'stream_stop_completions', 2), ('mailbox', 'stream_release_completions', 1),
    ('mailbox', 'stream_data_completions', 9), ('endpoint', 'completions', 0),
    ('endpoint', 'acknowledgements', 0), ('endpoint', 'acknowledgements', 2),
    ('endpoint', 'packets', 7), ('endpoint', 'reply_pending', True),
])
def test_release_requires_one_completed_stop_and_acknowledged_startup(guarded, owner, field, value):
    machine, guard = guarded
    stream_release_request(machine, guard)
    target = {'guard': guard, 'mailbox': machine.dsp_mailbox, 'endpoint': guard.sound_endpoint}[owner]
    setattr(target, field, value)
    with pytest.raises(Trap, match='first acknowledged startup cleanup'):
        guard.staged(guard.STREAM_RELEASE)
    assert guard.stream_release_consumed == 0


@pytest.mark.parametrize('address', [0x03094FA4, 0x03094FA5, 0x0307EB6C, 0x0309870C,
    0x03098710, 0x03098714, 0x03098715, 0x0309872B, 0x03098733, 0x03098738,
    0x03093DA4, 0x03093DA5, 0x03093DA8, 0x03093FAA])
def test_release_rejects_changed_native_cleanup_clock_and_action(guarded, address):
    machine, guard = guarded
    stream_release_request(machine, guard)
    machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='cleanup, clock or action context differs'):
        guard(guard.STREAM_RELEASE)


@pytest.mark.parametrize('address', [0x03093DAC, 0x03093E50])
@pytest.mark.parametrize('value', [0x297000, 0xFFFFFFFF])
def test_release_rejects_unnormalized_frame_or_stale_deadline(guarded, address, value):
    machine, guard = guarded
    stream_release_request(machine, guard)
    machine.w32(address, value)
    with pytest.raises(Trap, match='cleanup, clock or action context differs'):
        guard.staged(guard.STREAM_RELEASE)
    assert guard.stream_release_consumed == 0


@pytest.mark.parametrize('address', [0x14298, 0x142A8, 0x146EA, 0x03CD84BE,
    0x03CD8E44, 0x03CD8E54, 0x03CD8E78, 0x03CD8CB4, 0x03CDB10C, 0x03CDBA4C])
def test_release_checks_original_cleanup_and_producer_during_delay(guarded, address):
    machine, guard = guarded
    stream_release_request(machine, guard)
    guard.staged(guard.STREAM_RELEASE)
    original = machine.read(address, 1)
    try:
        machine.write(address, bytes((original[0] ^ 1,)))
        with pytest.raises(Trap, match='original code'):
            guard(guard.STREAM_RELEASE)
    finally:
        machine.write(address, original)


def test_release_cannot_overtake_stop_at_device_boundary(guarded):
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    with pytest.raises(Trap, match='completed startup stop'):
        publish_native(machine, guard, guard.STREAM_RELEASE, guard.STREAM_RELEASE_SOURCES)
    assert machine.dsp_mailbox.stream_release_completions == guard.stream_release_consumed == 0
