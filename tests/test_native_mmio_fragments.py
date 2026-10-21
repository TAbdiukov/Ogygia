"""The architectural bus write stays Python; only exact fragments move to C."""
import pytest
from unicorn import UC_HOOK_MEM_WRITE

from phoneemu.machine import CoreMachine
from phoneemu.native_hooks import NativeHooks


BASE, PC = 0x2000, 0x1000


class Device:
    def __init__(self):
        self.writes = []

    def write(self, address, width, value):
        self.writes.append((address, width, value))

    def read(self, address, width):
        return 0


def fixture(enabled=True, mapper='repeated'):
    if not NativeHooks('auto').fragment_transport_available:
        pytest.skip('optional native MMIO fragment extension is unavailable')
    core = CoreMachine(native_hooks='native', grouped_pending_hooks=True, sparse_code_hooks=True)
    helper = core.cpu.native_hooks
    device = Device()
    selected = dict(cached=helper.map_mmio, counter=helper.map_counter_mmio,
                    repeated=helper.map_repeated_counter_mmio)[mapper]
    cache = core.map_device(BASE, 0x1000, device, mapper=selected, native_fragments=enabled)
    core.uc.mem_map(PC, 0x1000)
    core.uc.mem_write(PC, bytes.fromhex('001080e5'))  # STR r1,[r0].
    core.cpu.set_reg(1, 0x12345678)
    return core, cache, device


def store(core, address=BASE):
    core.cpu.set_reg(0, address)
    core.cpu.branch(PC)
    core.cpu.run(1)


@pytest.mark.parametrize('mapper', ['cached', 'counter', 'repeated'])
@pytest.mark.parametrize('offset', [0, 1, 2, 3])
def test_original_width_and_complete_cpu_state_match_for_split_stores(mapper, offset):
    slow, _, expected = fixture(False, mapper)
    fast, cache, actual = fixture(True, mapper)
    calls = []
    original = fast.mapped_write
    def mapped(*args):
        calls.append(args)
        return original(*args)
    fast.mapped_write = mapped
    store(slow, BASE+offset)
    store(fast, BASE+offset)
    assert actual.writes == expected.writes == [(BASE+offset, 4, 0x12345678)]
    assert fast.cpu.snapshot() == slow.cpu.snapshot()
    assert fast.device_transaction is slow.device_transaction is None
    assert calls == [] and cache._fragment_transport[0].consumed >= 1


def test_observer_sees_original_pending_tuple_and_each_consumed_partial_span():
    core, cache, device = fixture()
    observed = []
    core.uc.hook_add(UC_HOOK_MEM_WRITE,
        lambda *args: observed.append(core.device_transaction), begin=BASE, end=BASE+3)
    store(core)
    assert observed == [(device, BASE, BASE+4)]
    core.device_transaction = (device, BASE, BASE+4)
    core.uc.mem_write(BASE, b'\x12\x34')
    assert core.device_transaction == (device, BASE+2, BASE+4)
    core.uc.mem_write(BASE+2, b'\x56\x78')
    assert core.device_transaction is None and len(device.writes) == 1


@pytest.mark.parametrize('mutation', ['none', 'foreign', 'next', 'short', 'list', 'unbounded'])
def test_observer_transaction_mutation_keeps_original_python_fallback(mutation):
    results = []
    for enabled in (False, True):
        core, cache, device = fixture(enabled)
        foreign = Device()
        def change(*args):
            core.device_transaction = {
                'none': None, 'foreign': (foreign, BASE, BASE+4),
                'next': (device, BASE+1, BASE+4), 'short': (device, BASE, BASE+2),
                'list': [device, BASE, BASE+4],
                'unbounded': (device, BASE, 1 << 70)}[mutation]
        core.uc.hook_add(UC_HOOK_MEM_WRITE, change, begin=BASE, end=BASE+3)
        store(core)
        transaction = core.device_transaction
        results.append((core.cpu.snapshot(), core.pending, device.writes,
                        None if transaction is None else transaction[1:]))
        if enabled:
            assert cache._fragment_transport[0].consumed == 0
    assert results[0] == results[1]


def test_direct_host_write_with_no_architectural_transaction_still_calls_device():
    slow, _, expected = fixture(False)
    fast, cache, actual = fixture(True)
    slow.uc.mem_write(BASE, b'\x12\x34')
    fast.uc.mem_write(BASE, b'\x12\x34')
    assert actual.writes == expected.writes == [(BASE, 2, 0x3412)]
    assert cache._fragment_transport[0].consumed == 0


@pytest.mark.parametrize('history', ['counter', 'cached'])
def test_pending_read_history_forces_the_original_publication_callback(history):
    core, cache, device = fixture()
    calls = []
    def publish():
        calls.append((cache.counter.record_count, cache._state.skipped))
        cache.counter.record_count = cache._state.skipped = 0
    cache.before_slow = publish
    if history == 'counter':
        cache.counter.record_count = 1
    else:
        cache._state.skipped = 1
    store(core)
    assert calls == [(int(history == 'counter'), int(history == 'cached'))]
    assert cache._fragment_transport[0].consumed == 0
    assert len(device.writes) == 1 and core.device_transaction is None


def test_native_write_chain_still_revokes_the_existing_read_proofs():
    core, cache, _ = fixture()
    cache._state.active = 1
    cache.scalar.rule_count = 1
    cache.scalar.rules[0].flags = 1
    cache.counter.poll_count = 1
    cache.counter.polls[0].valid = 1
    cache.poll.active = 1
    store(core)
    assert not cache._state.active and not cache.scalar.rules[0].flags & 1
    assert not cache.counter.polls[0].valid and not cache.poll.active
    assert cache._fragment_transport[0].consumed == 1


def test_missing_optional_export_retains_the_full_python_mapper():
    core, _, _ = fixture(False)
    helper, library = core.cpu.native_hooks, core.cpu.native_hooks.library
    class Older:
        def __getattr__(self, name):
            if name.startswith('phoneemu_fragment_'):
                raise AttributeError(name)
            return getattr(library, name)
    helper.library = Older()
    device = Device()
    cache = core.map_device(0x3000, 0x1000, device,
        mapper=helper.map_repeated_counter_mmio, native_fragments=True)
    assert cache._fragment_transport is None
    store(core, 0x3000)
    assert device.writes == [(0x3000, 4, 0x12345678)]


@pytest.mark.parametrize('enabled', [None, 0, 1, 'native'])
def test_opt_in_requires_boolean_before_mapping(enabled):
    core = CoreMachine(native_hooks='python')
    with pytest.raises(ValueError, match='native fragment selection must be boolean'):
        core.map_device(BASE, 0x1000, Device(), native_fragments=enabled)
    assert tuple(core.uc.mem_regions()) == ()
