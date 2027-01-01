"""A proved passive sink retains original stores, observers and fallback."""
import ctypes
import gc
import weakref

import pytest
from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R0, UC_ARM_REG_R1

from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.native_hooks import NativeHooks


PC, PEER, SINK = 0x1000, 0x2000, 0x4000
ARM, THUMB = bytes.fromhex('0010c0e5'), bytes.fromhex('0170')


class Device:
    def __init__(self):
        self.writes = []
        self.error = False

    def read(self, address, width):
        return 0

    def write(self, address, width, value):
        self.writes.append((address, width, value))
        if self.error:
            raise Trap('original device rejected store')


class Sink:
    def __init__(self, *, thumb=False, enabled=True):
        if not NativeHooks('auto').passive_writes_available:
            pytest.skip('optional native passive-write journal is unavailable')
        self.core = CoreMachine(native_hooks='native', grouped_pending_hooks=True,
                                sparse_code_hooks=True)
        self.helper, self.uc = self.core.cpu.native_hooks, self.core.uc
        self.uc.mem_map(PC, 0x1000)
        self.code, self.thumb = (THUMB if thumb else ARM), thumb
        self.uc.mem_write(PC, self.code)
        self.device, self.peer_device = Device(), Device()
        self.peer = self.core.map_device(PEER, 0x1000, self.peer_device,
            mapper=self.helper.map_counter_mmio, native_fragments=True)
        self.cache = self.core.map_device(SINK, 0x1000, self.device,
            mapper=self.helper.map_passive_write_mmio, native_fragments=True,
            board_callbacks=True)
        self.journal = self.cache.journal
        assert self.journal is not None
        self.guard = ctypes.c_uint32(23)
        self.rows, self.publications, self.barriers = [], [], []
        self.helper.set_python_callback_barrier(self.before)
        self.core.cpu.branch(PC | int(thumb))
        self.journal.learn_store(pc=PC, cpsr=self.core.cpu.cpsr, code=self.code,
            address_register=UC_ARM_REG_R0, address_addend=0, source_register=UC_ARM_REG_R1)
        self.peer.begin_counter()
        if enabled:
            self.prepare()

    def prepare(self, budget=256, time=42):
        self.journal.prepare(address=SINK, byte_budget=budget, time=time,
            guard=self.guard, guard_value=23, peer=self.peer)

    def flush(self):
        if self.peer.counter.record_count:
            self.publications.extend(('peer', row) for row in self.peer.drain_counter())
        for row in self.journal.drain():
            self.rows.append(row)
            address, pc, cpsr, value, width, time = row
            self.publications.append(('sink', value))
            self.device.write(address, width, value)
        self.journal.resume_peer()

    def before(self, kind):
        self.barriers.append(kind)
        self.flush()
        if kind == 'observer':
            self.journal.revoke()

    def store(self, value=0x93, *, address=SINK, flush=True):
        self.core.cpu.set_reg(0, address)
        self.core.cpu.set_reg(1, value)
        self.core.cpu.branch(PC | int(self.thumb))
        self.core.cpu.run(1)
        if flush:
            self.flush()


@pytest.mark.parametrize('thumb', [False, True])
def test_each_original_byte_store_retains_full_cpu_state_and_ordered_context(thumb):
    slow, fast = Sink(thumb=thumb, enabled=False), Sink(thumb=thumb)
    for value in (0, 1, 255, 0x12345678):
        slow.store(value)
        fast.store(value)
    assert fast.core.cpu.snapshot() == slow.core.cpu.snapshot()
    assert fast.device.writes == slow.device.writes == [(SINK, 1, value & 255)
                                                       for value in (0, 1, 255, 0x12345678)]
    assert fast.journal.accepted == len(fast.rows) == 4
    assert [(address, pc, value, width, time) for address, pc, cpsr, value, width, time in fast.rows] == [
        (SINK, PC, value, 1, 42) for value in (0, 1, 255, 0x78)]
    assert all(row[2] == fast.core.cpu.cpsr for row in fast.rows)
    assert fast.core.device_transaction is slow.core.device_transaction is None
    assert fast.cache._fragment_transport[0].consumed == 4


def test_accepted_store_sets_the_live_transaction_before_later_observers():
    sink = Sink()
    seen = []
    sink.uc.hook_add(UC_HOOK_MEM_WRITE,
        lambda *args: seen.append((list(sink.device.writes), sink.core.device_transaction,
                                   sink.journal.pending)), begin=SINK, end=SINK)
    sink.store()
    assert seen == [([(SINK, 1, 0x93)], (sink.device, SINK, SINK+1), 0)]
    assert sink.journal.accepted == 1 and not sink.journal.active
    assert sink.core.device_transaction is None


@pytest.mark.parametrize('mutation', ['none', 'foreign', 'next', 'short', 'list', 'unbounded'])
def test_observer_transaction_replacements_retain_original_mapped_fallback(mutation):
    results = []
    for enabled in (False, True):
        sink = Sink(enabled=enabled)
        foreign = Device()
        def change(*args):
            sink.core.device_transaction = {
                'none': None, 'foreign': (foreign, SINK, SINK+1),
                'next': (sink.device, SINK+1, SINK+1), 'short': (sink.device, SINK, SINK),
                'list': [sink.device, SINK, SINK+1],
                'unbounded': (sink.device, SINK, 1 << 70)}[mutation]
        sink.uc.hook_add(UC_HOOK_MEM_WRITE, change, begin=SINK, end=SINK)
        sink.store()
        transaction = sink.core.device_transaction
        results.append((sink.core.cpu.snapshot(), sink.core.pending, sink.device.writes,
                        None if transaction is None else transaction[1:]))
    assert results[0] == results[1]


@pytest.mark.parametrize('change', ['code', 'cpsr', 'address', 'guard', 'revoked',
                                    'own-cache', 'peer-cache', 'peer-history', 'transaction'])
def test_every_live_guard_miss_keeps_the_ordinary_architectural_store(change):
    sink = Sink()
    address = SINK
    if change == 'code':
        # Legal byte store with a different source; the old rule cannot accept.
        sink.uc.mem_write(PC, bytes.fromhex('0020c0e5'))
        sink.uc.ctl_remove_cache(PC, PC+4)
        sink.core.cpu.set_reg(2, 17)
    elif change == 'cpsr':
        sink.uc.reg_write(UC_ARM_REG_CPSR, sink.core.cpu.cpsr ^ 0x40000000)
    elif change == 'address':
        address += 1
    elif change == 'guard':
        sink.guard.value = 24
    elif change == 'revoked':
        sink.journal.revoke()
    elif change == 'own-cache':
        sink.cache._state.active = 1
    elif change == 'peer-cache':
        sink.peer._state.active = 1
    elif change == 'peer-history':
        sink.peer.counter.record_count = 1
    else:
        sink.core.device_transaction = (sink.device, SINK, SINK+1)
    sink.store(address=address)
    assert sink.journal.accepted == 0
    if change == 'transaction':
        assert sink.core.pending == ('trap', 'Unfinished MMIO write transaction')
    else:
        assert len(sink.device.writes) == 1


def test_guard_storage_is_retained_and_observed_fresh_at_every_store():
    sink = Sink()
    guard = sink.guard
    retained = weakref.ref(guard)
    del sink.guard
    del guard
    gc.collect()
    assert retained() is not None
    sink.store()
    retained().value = 24
    sink.store()
    assert sink.journal.accepted == 1 and len(sink.device.writes) == 2


@pytest.mark.parametrize('limit', [1, 64, 65, 200, 255, 256, 257])
def test_finite_byte_budget_and_full_ring_flush_before_original_fallback(limit):
    sink = Sink()
    sink.journal.revoke()
    sink.prepare(limit)
    for index in range(min(limit, 256)):
        sink.store(index, flush=False)
    assert sink.journal.pending == min(limit, 256)
    assert not sink.device.writes and not sink.peer.counter.active
    assert not sink.barriers
    with pytest.raises(RuntimeError, match='Replay'):
        sink.journal.resume_peer()
    sink.store(0xEE)
    assert sink.device.writes == [(SINK, 1, index) for index in range(min(limit, 256))] + [(SINK, 1, 0xEE)]
    assert sink.journal.pending == 0 and sink.peer.counter.active == 1


def test_revoke_and_drain_preserve_accepted_fragment_and_prior_peer_permission():
    sink = Sink()
    sink.peer.end_counter()
    observed = []
    def observe(*args):
        observed.append(sink.core.device_transaction)
        sink.journal.revoke()
        sink.flush()
        observed.append(sink.core.device_transaction)
    sink.uc.hook_add(UC_HOOK_MEM_WRITE, observe, begin=SINK, end=SINK)
    sink.store()
    assert observed == [(sink.device, SINK, SINK+1)] * 2
    assert not sink.peer.counter.active and not sink.peer._state.active
    assert sink.core.device_transaction is None


def test_peer_history_precedes_sink_and_later_peer_access_enters_python_first():
    sink = Sink()
    sink.peer.counter.record_count = 1
    sink.store(1)
    assert sink.journal.accepted == 0 and sink.publications[0][0] == 'peer'
    sink.prepare()
    sink.store(2, flush=False)
    assert not sink.peer.counter.active
    # A normal main-bus read must cross the barrier before its device callback.
    assert sink.core.read(PEER, 2) == b'\0\0'
    assert sink.device.writes == [(SINK, 1, 1), (SINK, 1, 2)]
    assert sink.publications[-1] == ('sink', 2)


def test_direct_host_store_and_unsupported_word_store_keep_original_width():
    sink = Sink()
    sink.uc.mem_write(SINK, b'\x12\x34')
    sink.uc.mem_write(PC, bytes.fromhex('001080e5'))
    sink.uc.ctl_remove_cache(PC, PC+4)
    sink.store(0x12345678)
    assert sink.device.writes == [(SINK, 2, 0x3412), (SINK, 4, 0x12345678)]
    assert sink.journal.accepted == 0


def test_unknown_guard_miss_keeps_original_device_error_and_pc():
    sink = Sink()
    sink.device.error = True
    sink.guard.value = 24
    sink.store()
    assert sink.core.pending == ('trap', 'original device rejected store')
    assert sink.journal.accepted == 0 and sink.core.cpu.reg(15) == PC


def test_close_refuses_unpublished_history_then_removes_its_owned_hook():
    sink = Sink()
    sink.store(flush=False)
    with pytest.raises(RuntimeError, match='Close requires'):
        sink.cache.close()
    sink.flush()
    sink.cache.close()
    assert sink.cache.closed and sink.cache._write_hook is None


@pytest.mark.parametrize('bad', ['guard', 'peer', 'time', 'address', 'budget', 'pending'])
def test_interval_validation_rejects_unbounded_or_unowned_inputs(bad):
    sink = Sink()
    kwargs = dict(address=SINK, byte_budget=1, time=0, guard=sink.guard,
                  guard_value=23, peer=sink.peer)
    kwargs.update({'guard': {'guard': ctypes.c_uint64(23)}, 'peer': {'peer': sink.cache},
                   'time': {'time': -1}, 'address': {'address': SINK+0x1000},
                   'budget': {'byte_budget': 0}, 'pending': {}}[bad])
    if bad == 'pending':
        sink.store(flush=False)
    with pytest.raises(ValueError, match='Passive writes'):
        sink.journal.prepare(**kwargs)


def test_missing_optional_extension_retains_original_mapper_and_architectural_writer():
    sink = Sink()
    library = sink.helper.library
    class Older:
        def __getattr__(self, name):
            if name.startswith('phoneemu_passive_write_'):
                raise AttributeError(name)
            return getattr(library, name)
    sink.helper.library = Older()
    device = Device()
    cache = sink.core.map_device(0x6000, 0x1000, device,
        mapper=sink.helper.map_passive_write_mmio, native_fragments=True)
    assert cache.journal is None and not cache.passive_writes_available
    sink.store(address=0x6000)
    assert device.writes == [(0x6000, 1, 0x93)]


def test_old_journal_layout_keeps_other_native_features_and_original_writer(monkeypatch):
    from pathlib import Path
    from phoneemu import native_hooks
    sink = Sink()
    library = sink.helper.library
    # Model the preceding 64-record optional allocation with the complete
    # current generic ABI. It must never receive a 256-record Python state.
    def old_size():
        return (ctypes.sizeof(native_hooks._PassiveWriteState)
                - 192*ctypes.sizeof(native_hooks._PassiveWriteRecord))
    class OlderLayout:
        def __getattr__(self, name):
            return getattr(library, name)
    older = OlderLayout()
    older.phoneemu_passive_write_size = old_size
    monkeypatch.setattr(native_hooks, '_candidate_paths', lambda: iter((Path(library._name),)))
    monkeypatch.setattr(native_hooks.ctypes, 'CDLL', lambda path: older)
    loaded, path = native_hooks._load_library()
    assert loaded is older and not loaded._phoneemu_passive_writes_layout
    sink.helper.library = loaded
    assert sink.helper.available and sink.helper.fragment_transport_available
    assert sink.helper.counter_mmio_available and not sink.helper.passive_writes_available
    device = Device()
    cache = sink.core.map_device(0x6000, 0x1000, device,
        mapper=sink.helper.map_passive_write_mmio, native_fragments=True)
    assert cache.journal is None and not cache.passive_writes_available
    sink.store(address=0x6000)
    assert device.writes == [(0x6000, 1, 0x93)]


@pytest.mark.parametrize('thumb,code,addend', [
    (False, bytes.fromhex('0310c0e5'), 3),   # STRB r1,[r0,#3].
    (False, bytes.fromhex('031040e5'), -3),  # STRB r1,[r0,#-3].
    (True, bytes.fromhex('c170'), 3)])       # STRB r1,[r0,#3].
def test_original_signed_and_thumb_immediate_addressing_keeps_exact_store(thumb, code, addend):
    sink = Sink(thumb=thumb)
    sink.uc.mem_write(PC, code)
    sink.uc.ctl_remove_cache(PC, PC+4)
    sink.journal.learn_store(pc=PC, cpsr=sink.core.cpu.cpsr, code=code,
        address_register=UC_ARM_REG_R0, address_addend=addend, source_register=UC_ARM_REG_R1)
    sink.core.cpu.set_reg(0, SINK-addend)
    sink.core.cpu.set_reg(1, 0xBA)
    sink.core.cpu.branch(PC | int(thumb))
    sink.core.cpu.run(1)
    sink.flush()
    assert sink.journal.accepted == 1 and sink.device.writes == [(SINK, 1, 0xBA)]


@pytest.mark.parametrize('code', [
    bytes.fromhex('001080e5'),  # STR word.
    bytes.fromhex('0010d0e5'),  # LDRB.
    bytes.fromhex('0110c0e4'),  # Post-indexed STRB.
    bytes.fromhex('0110e0e5'),  # STRB with writeback.
    bytes.fromhex('0010cfe5'),  # PC-relative base.
    bytes.fromhex('00f0c0e5'),  # PC as source.
    bytes.fromhex('0010c015')]) # Conditional STRB.
def test_unproved_store_forms_cannot_authorize_passive_transport(code):
    sink = Sink()
    with pytest.raises(ValueError, match='Passive byte-store'):
        sink.journal.learn_store(pc=PC, cpsr=sink.core.cpu.cpsr, code=code,
            address_register=UC_ARM_REG_R0, address_addend=0, source_register=UC_ARM_REG_R1)


def test_guard_can_be_an_owned_live_view_of_shared_guest_ram():
    from phoneemu.memory import MemoryRegion
    sink = Sink()
    sink.core.memory.map_shared(MemoryRegion(0x6000, 0x1000))
    region, allocation, pointer, offset, alias = sink.core.memory._shared[0x6000]
    guard = ctypes.c_uint32.from_buffer(allocation, pointer-ctypes.addressof(allocation))
    guard.value = 23
    sink.journal.revoke()
    sink.guard = guard
    sink.prepare()
    sink.store(1)
    sink.uc.mem_write(0x6000, (24).to_bytes(4, 'little'))
    sink.store(2)
    assert sink.journal.accepted == 1
    assert sink.device.writes == [(SINK, 1, 1), (SINK, 1, 2)]


def test_callback_exception_sees_replayed_store_and_keeps_original_exception():
    sink = Sink()
    seen = []
    def observer(*args):
        seen.append(list(sink.device.writes))
        raise ValueError('observer failed after original write')
    sink.uc.hook_add(UC_HOOK_MEM_WRITE, observer, begin=SINK, end=SINK)
    with pytest.raises(ValueError, match='observer failed'):
        sink.store()
    assert seen == [[(SINK, 1, 0x93)]]
    assert not sink.journal.pending and sink.journal.accepted == 1


def paired_sinks(enabled):
    sink = Sink(enabled=False)
    other = Device()
    cache = sink.core.map_device(0x6000, 0x1000, other,
        mapper=sink.helper.map_passive_write_mmio, native_fragments=True,
        board_callbacks=True)
    journals = (sink.journal, cache.journal)
    if not sink.helper.ordered_passive_writes_available:
        pytest.skip('optional ordered passive-write extension is unavailable')
    assert journals[0].order_with(journals[1])
    journals[1].learn_store(pc=PC, cpsr=sink.core.cpu.cpsr, code=sink.code,
        address_register=UC_ARM_REG_R0, address_addend=0, source_register=UC_ARM_REG_R1)
    sequence = []
    for device in (sink.device, other):
        original = device.write
        def write(address, width, value, original=original):
            sequence.append((address, width, value))
            original(address, width, value)
        device.write = write

    def flush():
        assert sum(bool(journal.pending) for journal in journals) <= 1
        for journal, device in zip(journals, (sink.device, other)):
            for address, pc, cpsr, value, width, ticks in journal.drain():
                device.write(address, width, value)
            journal.resume_peer()

    def before(kind):
        flush()
        if kind == 'observer':
            for journal in journals:
                journal.revoke()
    sink.helper.set_python_callback_barrier(before)

    def prepare():
        if enabled:
            for journal, address in zip(journals, (SINK, 0x6000)):
                journal.prepare(address=address, byte_budget=256, time=42,
                    guard=sink.guard, guard_value=23, peer=sink.peer)
    prepare()
    return sink, journals, sequence, flush, prepare


def test_paired_journals_keep_cross_port_order_and_original_cpu_state():
    results = []
    for enabled in (False, True):
        sink, journals, sequence, flush, prepare = paired_sinks(enabled)
        for address, value in ((SINK, 1), (SINK, 2), (0x6000, 3), (0x6000, 4), (SINK, 5)):
            sink.store(value, address=address, flush=False)
            if not any(journal.pending for journal in journals):
                prepare()
        flush()
        results.append((sequence, sink.core.cpu.snapshot(), sink.core.device_transaction))
        assert sum(journal.accepted for journal in journals) == (3 if enabled else 0)
        for journal in journals:
            journal.close()
        assert all(journal._sibling is None and not journal._state.sibling for journal in journals)
    assert results[0] == results[1]
    assert [value for address, width, value in results[0][0]] == [1, 2, 3, 4, 5]


def test_paired_history_is_visible_to_later_architectural_observers():
    sink, journals, sequence, flush, prepare = paired_sinks(True)
    observed = []
    sink.uc.hook_add(UC_HOOK_MEM_WRITE,
        lambda *args: observed.append((list(sequence), tuple(j.pending for j in journals))),
        begin=SINK, end=0x6000)
    sink.store(1, flush=False)
    prepare()
    sink.store(2, address=0x6000, flush=False)
    flush()
    assert observed == [([(SINK, 1, 1)], (0, 0)),
                        ([(SINK, 1, 1), (0x6000, 1, 2)], (0, 0))]


@pytest.mark.parametrize('extension', ['missing', 'wrong-size'])
def test_old_ordering_extension_keeps_original_passive_transport(monkeypatch, extension):
    from pathlib import Path
    from phoneemu import native_hooks
    sink = Sink()
    library = sink.helper.library
    class Older:
        def __getattr__(self, name):
            if extension == 'missing' and name.startswith('phoneemu_ordered_passive_write_'):
                raise AttributeError(name)
            return getattr(library, name)
    older = Older()
    if extension == 'wrong-size':
        older.phoneemu_ordered_passive_write_size = lambda: 1
    monkeypatch.setattr(native_hooks, '_candidate_paths', lambda: iter((Path(library._name),)))
    monkeypatch.setattr(native_hooks.ctypes, 'CDLL', lambda path: older)
    loaded, path = native_hooks._load_library()
    sink.helper.library = loaded
    assert sink.helper.passive_writes_available
    assert not sink.helper.ordered_passive_writes_available
    device = Device()
    cache = sink.core.map_device(0x6000, 0x1000, device,
        mapper=sink.helper.map_passive_write_mmio, native_fragments=True)
    assert cache.journal is not None
    sink.journal.revoke()
    assert not cache.journal.order_with(sink.journal)
    cache.journal.learn_store(pc=PC, cpsr=sink.core.cpu.cpsr, code=sink.code,
        address_register=UC_ARM_REG_R0, address_addend=0, source_register=UC_ARM_REG_R1)
    cache.journal.prepare(address=0x6000, byte_budget=1, time=42,
        guard=sink.guard, guard_value=23, peer=sink.peer)
    sink.store(address=0x6000, flush=False)
    captured = cache.journal.drain()
    for address, pc, cpsr, value, width, ticks in captured:
        device.write(address, width, value)
    cache.journal.resume_peer()
    assert cache.journal.accepted == 1 and len(captured) == 1
    assert device.writes == [(0x6000, 1, 0x93)]
