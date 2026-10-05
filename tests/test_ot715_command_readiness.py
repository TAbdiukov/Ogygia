"""Command-service admission waits for owned TX/RX without losing other causes."""
import json
import zipfile

import pytest

from ot715.dsp_mailbox import DspMailbox
from ot715.frame_timer import FrameTimer
from ot715.interrupts import InterruptController
from ot715.state import dispose
from phoneemu.errors import Trap
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.savestates import load_state, save_state
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_frame_timer import enable, arm
from test_ot715_dsp_mailbox import publish, consume
from test_ot715_key_sound_stream import start_request, publish as key_publish


def wired():
    irq = InterruptController()
    timer = FrameTimer(irq, offline=True)
    mailbox = DspMailbox(timer, offline=True, guard=lambda packet: True)
    timer.bind_command_ready(mailbox.command_ready)
    enable(timer)
    timer.write(timer.CONTROL, 2, 0)
    return irq, timer, mailbox


@pytest.mark.parametrize('other_causes', [0, 2, 4, 8, 14])
def test_busy_read_hides_only_command_and_retains_its_unread_cause(other_causes):
    irq, timer, mailbox = wired()
    publish(mailbox, mailbox.START)
    timer.advance(8)
    timer.response_pending = bool(other_causes & 2)
    timer.action_pending = bool(other_causes & 4)
    timer.timer_pending = bool(other_causes & 8)
    timer.refresh_command_ready()
    assert timer.command_pending and not timer.command_eligible
    assert irq.pending == (2 | bool(other_causes))
    before_time = (timer.ticks, mailbox.ticks, mailbox.due, timer.command_events)
    assert timer.read(timer.TIMER_STATUS, 2) == (other_causes or 0x8000)
    assert timer.command_pending and irq.pending == 2  # Independent frame cause.
    for _ in range(5):
        assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    assert before_time == (timer.ticks, mailbox.ticks, mailbox.due, timer.command_events)
    mailbox.advance(2)  # Real delayed no-RX completion, without another frame.
    assert timer.command_eligible and irq.pending == 3
    assert timer.read(timer.TIMER_STATUS, 2) == 1
    assert not timer.command_pending and irq.pending == 2
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000


def test_response_copy_and_ack_clear_busy_before_retained_command_becomes_eligible():
    irq, timer, mailbox = wired()
    publish(mailbox, mailbox.QUERY)
    timer.advance(8)
    mailbox.advance(2)
    assert mailbox.reply is not None and timer.command_pending and not timer.command_eligible
    assert timer.read(timer.TIMER_STATUS, 2) == 2  # RX remains eligible while TX is deferred.
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    assert timer.command_pending and irq.pending == 2
    assert consume(mailbox)[0] == 0x0BA1
    assert timer.command_eligible and irq.pending == 3
    assert timer.read(timer.TIMER_STATUS, 2) == 1
    assert mailbox.acknowledgements == 1 and mailbox.completed == 1


@pytest.mark.parametrize('owned_stage', ['payload', 'header', 'active', 'reply'])
def test_admission_is_deferred_through_each_owned_mailbox_stage(owned_stage):
    irq, timer, mailbox = wired()
    timer.advance(8)
    assert timer.command_eligible and irq.pending == 3
    mailbox.write(mailbox.WINDOW, 2, mailbox.QUERY[0])
    if owned_stage != 'payload':
        mailbox.write(mailbox.HEADER, 2, 0x100 | mailbox.sequence)
    if owned_stage in ('active', 'reply'):
        mailbox.write(mailbox.CONTROL, 2, 0x101)
    if owned_stage == 'reply':
        mailbox.advance(2)
        assert timer.read(timer.TIMER_STATUS, 2) == 2
    assert not timer.command_eligible and timer.command_pending
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    assert timer.command_pending and irq.pending == 2


def test_masked_command_is_retained_and_restored_eligibility_does_not_change_the_mask():
    irq, timer, mailbox = wired()
    publish(mailbox, mailbox.START)
    timer.advance(8)
    irq.mask = irq.SOURCE_MASK
    mask = irq.mask
    assert timer.command_pending and irq.pending == 2 and not irq.irq_asserted
    mailbox.advance(2)
    assert irq.mask == mask and irq.pending == 3 and not irq.irq_asserted
    irq.write(irq.BASE + 0x90, 2, 1)
    assert irq.irq_pending == 1 and irq.irq_asserted
    assert timer.read(timer.TIMER_STATUS, 2) == 1
    assert irq.pending == 2 and irq.irq_pending == 0


def test_transport_ownership_does_not_stop_frame_action_or_software_countdown_time():
    irq, timer, mailbox = wired()
    publish(mailbox, mailbox.START)
    arm(timer, 0)
    timer.write(timer.ACTION_COUNT_LOW, 2, 0)
    timer.write(timer.ACTION_COUNT_HIGH, 2, 0)
    timer.advance(8)
    assert timer.frame_events == timer.expirations == timer.action_expirations == 1
    assert timer.command_pending and not timer.command_eligible
    assert timer.read(timer.FRAME_STATUS, 2) == 1
    assert timer.read(timer.TIMER_STATUS, 2) == 12
    assert timer.command_pending and irq.pending == 0
    mailbox.advance(2)
    assert irq.pending == 1 and timer.read(timer.TIMER_STATUS, 2) == 1


def test_delayed_transport_and_unread_response_overlap_guards_are_unchanged():
    _, timer, mailbox = wired()
    publish(mailbox, mailbox.QUERY)
    timer.advance(8)
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='active transaction or unread reply'):
        mailbox.write(mailbox.WINDOW, 2, mailbox.START[0])
    assert mailbox.snapshot() == before
    mailbox.advance(2)
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='active transaction or unread reply'):
        mailbox.write(mailbox.WINDOW, 2, mailbox.START[0])
    assert mailbox.snapshot() == before


def test_elapsed_time_split_and_bulk_preserve_same_deferred_cause_and_reply():
    _, bulk_timer, bulk = wired()
    _, split_timer, split = wired()
    for mailbox in (bulk, split):
        publish(mailbox, mailbox.QUERY)
    bulk_timer.advance(8)
    split_timer.advance(8)
    bulk.advance(2)
    split.advance(1)
    split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    assert bulk_timer.snapshot() == split_timer.snapshot()
    for timer, mailbox in ((bulk_timer, bulk), (split_timer, split)):
        assert timer.read(timer.TIMER_STATUS, 2) == 2
        consume(mailbox)
        assert timer.read(timer.TIMER_STATUS, 2) == 1
    assert bulk.snapshot() == split.snapshot()
    assert bulk_timer.snapshot() == split_timer.snapshot()


def test_unwired_component_policy_and_invalid_callback_handling_remain_explicit():
    timer = FrameTimer(offline=True)
    enable(timer)
    timer.write(timer.CONTROL, 2, 0)
    timer.advance(8)
    assert timer.command_eligible and timer.read(timer.TIMER_STATUS, 2) == 1
    with pytest.raises(ValueError, match='callable or None'):
        timer.bind_command_ready(False)


def test_original_source_zero_handler_does_not_dispatch_deferred_tx_cause(firmware):
    # Execute unchanged63F2..6412 status/store/dispatch/poll/return bytes.
    # Isolate only its tracing callee and downstream dispatcher body; this
    # proves admission, not a complete queued TX or a fresh-reset phone boot.
    from unicorn import UC_HOOK_CODE
    image = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks='python')
    machine.memory.map(MemoryRegion(0x6000, 0x1000, 'original copied IRQ handler', 'rx'))
    machine.write(0x6000, image[0x507188 + 0x6000:0x507188 + 0x7000])
    machine.memory.map(MemoryRegion(0x2E000, 0x1000, 'isolated tracing callee', 'rx'))
    machine.write(0x2EE48, b'\x70\x47')
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'IRQ stack/globals', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture return', 'rx'))
    irq, timer, mailbox = wired()
    machine.map_device(0x06004000, 0x1000, timer)
    publish(mailbox, mailbox.START)
    timer.advance(8)
    original = machine.read(0x63F2, 0x22)
    dispatched = []
    def dispatch(uc, address, size, data):
        dispatched.append(machine.read(0x03080906, 2))
        machine.cpu.return_call(0)
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original source-zero handler returned')
        uc.emu_stop()
    machine.uc.hook_add(UC_HOOK_CODE, dispatch, begin=0x61FA, end=0x61FA)
    machine.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    def call():
        machine.cpu.set_reg(13, 0x030FFFF0)
        machine.cpu.set_reg(14, 0x00100001)
        machine.cpu.branch(0x63F3)
        assert machine.run(1, quantum=100) == 'original source-zero handler returned'
    call()
    assert dispatched == [] and machine.read(0x03080906, 2) == b'\0\x80'
    assert timer.command_pending and irq.pending == 2
    mailbox.advance(2)
    call()
    assert dispatched == [b'\1\0'] and not timer.command_pending
    assert machine.read(0x63F2, 0x22) == original == image[0x507188+0x63F2:0x507188+0x6414]


def test_owned_start_and_deferred_command_restore_with_fresh_host_binding(guarded, tmp_path):
    machine, guard = guarded
    packet = start_request(machine, guard, 13)
    key_publish(machine, guard, packet, guard.key_sound_stream.START_SOURCES)
    machine.dsp_mailbox.advance(1)
    timer = machine.frame_timer
    enable(timer)
    timer.write(timer.CONTROL, 2, 0)
    timer.advance(8)
    assert timer.command_pending and not timer.command_eligible
    path = tmp_path / 'deferred-command.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
    node = next(row for row in manifest['graph']['nodes']
                if row.get('cls') == 'ot715.frame_timer.FrameTimer')
    assert 'command_ready' not in node['attrs']
    clone = load_state(machine, path)
    try:
        restored = clone.frame_timer
        assert restored.command_ready.__self__ is clone.dsp_mailbox
        assert restored.command_ready.__self__ is not machine.dsp_mailbox
        assert restored.command_pending and not restored.command_eligible
        assert clone.dsp_mailbox.due - clone.dsp_mailbox.ticks == 1
        before = (clone.time, clone.quanta, restored.ticks)
        assert restored.read(restored.TIMER_STATUS, 2) == 0x8000
        assert restored.command_pending and before == (clone.time, clone.quanta, restored.ticks)
        clone.dsp_mailbox.advance(1)
        assert restored.command_eligible and restored.read(restored.TIMER_STATUS, 2) == 1
        assert clone.dsp_mailbox.guard.key_sound_stream.starts == 1
    finally:
        dispose(clone)
