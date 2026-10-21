"""Original TX-history LDRH transport keeps reply consumption and bus history."""
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot715 import state
from ot715.dsp_mailbox import DspMailbox
from ot715.machine import OT715Machine
from ot715.mailbox_reads import MailboxReads
from ot715.profile import OT715Profile
from phoneemu.native_hooks import NativeHooks
from phoneemu.savestates import StateGraph, save_state, load_state


class Trace:
    deferred_events = True

    def __init__(self):
        self.categories = {'dsp', 'poll'}
        self.events = []

    def __call__(self, category, event, **fields):
        if category in self.categories:
            self.events.append((category, event, fields))


@pytest.fixture
def phones(tmp_path):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the original external OT715 image')
    if not NativeHooks('auto').live_scalar_reads_available:
        pytest.skip('optional live scalar-MMIO native extension is unavailable')
    instances = []

    def create(enabled=True):
        instance = OT715Machine(Path(filename), native_hooks='native', trace=Trace(),
            native_poll_cache_enabled=enabled,
            profile=OT715Profile(auto_power_on=False), fresh_nvram=True,
            output_dir=tmp_path / str(len(instances)), audio_config={'enabled': False})
        instances.append(instance)
        return instance
    yield create
    for instance in reversed(instances):
        state.dispose(instance)


def original_copy(instance, words, *, tx):
    source, target = 0x51000, 0x52000
    if tx:
        instance.memory.write(source, b''.join(word.to_bytes(2, 'little') for word in words))
    instance.cpu.set_reg(0, DspMailbox.WINDOW if tx else target)
    instance.cpu.set_reg(1, source if tx else DspMailbox.WINDOW)
    instance.cpu.set_reg(2, len(words))
    instance.cpu.set_reg(14, 0x50001)
    instance.cpu.branch(0x03C39131 if tx else 0x03C39143)
    instance._run_cpu(6*len(words)+5)
    assert instance.pending is None
    assert instance.cpu.reg(15) == 0x50000
    if not tx:
        assert instance.memory.read(target, 2*len(words)) == b''.join(
            word.to_bytes(2, 'little') for word in words)


def observable(instance):
    return (instance.cpu.snapshot(), instance.dsp_mailbox.snapshot(),
            instance.devices.snapshot(), dict(instance.devices.polls),
            instance.irq.snapshot(), instance.frame_timer.snapshot(),
            instance.time, instance.pending, instance.trace.events)


def load(instance, index=0):
    instance.cpu.set_reg(1, DspMailbox.WINDOW+4*index)
    instance.cpu.branch(MailboxReads.PC | 1)
    instance._run_cpu(1)
    return instance.cpu.reg(3)


def test_original_nine_word_tx_and_history_copies_keep_every_source_and_diagnostic(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        for generation in range(12):
            words = tuple((generation*97+index*811) & 0xffff for index in range(9))
            original_copy(instance, words, tx=True)
            original_copy(instance, words, tx=False)
            original_copy(instance, words, tx=False)
        assert len(instance.dsp_mailbox.guard.transmitted_words) == 9
        assert instance.dsp_mailbox.staged == dict(enumerate(words))
    assert observable(fast) == observable(slow)
    assert fast.mailbox_reads.fast_reads >= 100
    assert slow.mailbox_reads.fast_reads == 0


def test_next_interval_derives_live_source_from_actual_staging_dictionary(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        original_copy(instance, (0x1234,), tx=True)
        assert load(instance) == 0x1234
        assert load(instance) == 0x1234
        instance.dsp_mailbox.staged[0] = 0x8765
        assert load(instance) == 0x8765
    assert observable(fast) == observable(slow)
    assert fast.mailbox_reads.fast_reads >= 2


def test_unwritten_word_after_lifecycle_change_uses_existing_trap(phones):
    instance = phones()
    original_copy(instance, (0x1234,), tx=True)
    load(instance); load(instance)
    before = instance.mailbox_reads.fast_reads
    instance.dsp_mailbox.staged.clear()
    load(instance)
    assert instance.pending[0] == 'trap'
    assert 'unwritten halfword' in instance.pending[1]
    assert instance.mailbox_reads.fast_reads == before


def test_reply_reads_keep_guard_and_reply_reads_side_effects(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        original_copy(instance, (0x1234,), tx=True)
        load(instance); load(instance)
        before = instance.mailbox_reads.fast_reads
        mailbox = instance.dsp_mailbox
        mailbox.reply, mailbox.reply_request = (0x5678,), (0x012b,)
        calls = []
        mailbox.guard = lambda packet: calls.append(packet) or True
        assert load(instance) == 0x5678
        assert mailbox.reply_reads == {0}
        assert calls == [(0x012b,)]
        assert instance.mailbox_reads.fast_reads == before
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('field', ['read', 'write', '_access', '_context', 'context', 'trace',
                                  'offline', 'word_staged', 'owner'])
def test_changed_callback_owner_or_policy_revokes_outgoing_authorization(phones, field):
    instance = phones()
    original_copy(instance, (0x1234,), tx=True)
    load(instance); load(instance)
    before = instance.mailbox_reads.fast_reads
    mailbox = instance.dsp_mailbox
    if field in ('read', 'write', '_access', '_context'):
        previous = getattr(mailbox, field)
        setattr(mailbox, field, lambda *args: previous(*args))
    elif field == 'word_staged':
        previous = mailbox.guard.word_staged
        mailbox.guard.word_staged = lambda *args: previous(*args)
    elif field == 'context':
        previous = mailbox.context
        mailbox.context = lambda: previous()
    elif field == 'trace':
        mailbox.trace = lambda *args, **kwargs: None
    elif field == 'offline':
        mailbox.offline = False
    else:
        instance.devices.routes = [row for row in instance.devices.routes if row[2] is not mailbox]
    load(instance)
    assert instance.mailbox_reads.fast_reads == before
    assert not instance.mailbox_reads.running


def test_opaque_observer_sees_history_then_mutates_live_staged_word(phones):
    instance = phones()
    original_copy(instance, (0x1234,), tx=True)
    load(instance); load(instance)
    before = instance.mailbox_reads.fast_reads
    seen = []

    def change(uc, address, size, data):
        seen.append(instance.devices.reads)
        instance.dsp_mailbox.staged[0] = 0x8765
    hook = instance.uc.hook_add(UC_HOOK_CODE, change, begin=MailboxReads.PC, end=MailboxReads.PC)
    try:
        assert load(instance) == 0x8765
    finally:
        instance.uc.hook_del(hook)
    assert seen == [2]
    assert instance.mailbox_reads.fast_reads == before


def test_journal_retains_accepted_value_after_live_source_changes(phones):
    instance = phones()
    original_copy(instance, (0x1234,), tx=True)
    load(instance)
    gate, reads = instance.irq_gate_reads, instance.mailbox_reads
    instance.cpu.set_reg(1, DspMailbox.WINDOW)
    instance.cpu.branch(MailboxReads.PC | 1)
    instance.irq_boundary.running = True
    gate.begin_slice()
    instance.dsp_read_cache.begin_slice()
    reads.before_cpu()
    try:
        instance.cpu.run(1)
        assert gate.pending_reads == 1
        reads._sources[DspMailbox.WINDOW].value = 0x8765
        gate.flush()
        assert instance.devices.recent[-1]['value'] == 0x1234
        assert instance.cpu.reg(3) == 0x1234
    finally:
        reads.finish_cpu()
        instance.dsp_read_cache.end_slice()
        gate.end_slice()
        instance.irq_boundary.running = False


def test_runtime_sources_omitted_and_restored_from_guest_staging_data(phones, tmp_path):
    instance = phones()
    original_copy(instance, (0x1234,), tx=True)
    load(instance); load(instance)
    assert StateGraph(state.state_adapter()).omitted(instance, 'mailbox_reads', instance.mailbox_reads)
    filename = tmp_path/'mailbox.ppst'
    save_state(instance, filename)
    restored = load_state(instance, filename)
    try:
        assert restored.mailbox_reads._sources == {}
        assert load(restored) == 0x1234
        assert load(restored) == 0x1234
        assert restored.mailbox_reads.fast_reads == 1
    finally:
        state.dispose(restored)


def test_missing_optional_live_extension_keeps_adapter_disabled(phones):
    instance = phones()
    instance.mailbox_reads.close()
    cache = instance.mailbox_reads.cache
    available = cache.live_scalar_reads_available
    try:
        cache.live_scalar_reads_available = False
        instance.mailbox_reads = MailboxReads(instance, cache)
        assert not instance.mailbox_reads.supported
        original_copy(instance, (0x1234,), tx=True)
        assert load(instance) == load(instance) == 0x1234
        assert instance.mailbox_reads.fast_reads == 0
    finally:
        cache.live_scalar_reads_available = available
