"""Short original-LDRH tests for the optional OT host counter adapter."""
import os
import inspect
import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR
from ot715.machine import OT715Machine
from ot715.interrupts import InterruptController
from phoneemu.native_hooks import NativeHooks


class Trace:
    def __init__(self, categories=()):
        self.categories = set(categories)
        self.events = []

    def __call__(self, category, event, **fields):
        if category in self.categories:
            self.events.append((category, event, fields))


@pytest.fixture
def firmware():
    path = os.environ.get('OT715_FIRMWARE')
    if not path:
        pytest.skip('OT715_FIRMWARE is required for original gate-load evidence')
    if not NativeHooks('auto').counter_mmio_available:
        pytest.skip('optional counter-MMIO native extension is unavailable')
    return path


def machine(firmware, tmp_path, enabled, categories=()):
    return OT715Machine(firmware, native_hooks='native', native_irq_gate=enabled,
        trace=Trace(categories), fresh_nvram=True, read_only_nvram=True,
        output_dir=tmp_path, audio_config={'enabled': False})


@pytest.mark.parametrize('pc,thumb', [(0x03C00348, False), (0x03C00942, True)])
def test_original_gate_load_cpu_and_history_equivalence(firmware, tmp_path, pc, thumb):
    slow = machine(firmware, tmp_path / 'slow', False)
    fast = machine(firmware, tmp_path / 'fast', True)
    assert fast.irq_gate_reads.enabled and slow.irq_gate_reads is None
    for instance in (slow, fast):
        for _ in range(12):
            instance.cpu.set_reg(0, 0x060028C8)
            instance.cpu.branch(pc | thumb)
            instance._run_cpu(1)
            assert instance.pending is None
        assert instance.irq.gate_depth == instance.cpu.reg(0) == 12
    assert fast.cpu.snapshot() == slow.cpu.snapshot()
    assert fast.devices.snapshot() == slow.devices.snapshot()
    assert fast.irq.snapshot() == slow.irq.snapshot()
    assert fast.irq_gate_reads.fast_reads == 11
    assert fast.time == slow.time == 0


def test_live_diagnostics_flush_same_slice_without_changing_original_loads(firmware, tmp_path):
    instance = machine(firmware, tmp_path, True)
    instance.cpu.set_reg(14, 0x03C00941)  # Reexecute original LDR literal then LDRH.
    instance.cpu.branch(0x03C00941)
    seen = []
    def successor(uc, address, size, data):
        reads = instance.devices.reads
        depth = instance.irq.gate_depth
        row = instance.devices.last_access
        polls = instance.devices.polls[(row['pc'], row['address'], row['width'])]
        seen.append((reads, depth, row['value'], polls))
    instance.uc.hook_add(UC_HOOK_CODE, successor, begin=0x03C00944, end=0x03C00944)
    instance._run_cpu(9)
    assert seen == [(1, 1, 1, (1, 1)), (2, 2, 2, (2, 1)), (3, 3, 3, (3, 1))]
    assert instance.irq_gate_reads.fast_reads == 2
    assert instance.devices.reads == 3
    assert instance.irq.__dict__['gate_depth'] == 3


def test_history_drains_do_not_recompute_routes_and_real_changes_still_refresh(
        firmware, tmp_path, monkeypatch):
    instance = machine(firmware, tmp_path, True)
    for _ in range(2):
        instance.cpu.set_reg(0, 0x060028C8)
        instance.cpu.branch(0x03C00943)
        instance._run_cpu(1)
    adapter = instance.irq_gate_reads
    getter = InterruptController.fiq_routes.fget
    queries = []
    def routes(controller):
        queries.append(controller)
        return getter(controller)
    monkeypatch.setattr(InterruptController, 'fiq_routes', property(routes))
    instance.irq_boundary.running = True
    adapter.begin_slice()
    queries.clear()
    try:
        for _ in range(2):
            instance.cpu.set_reg(0, 0x060028C8)
            instance.cpu.branch(0x03C00943)
            instance.cpu.run(1)
        assert adapter.pending_reads == 2
        adapter.flush()
        for _ in range(30):
            adapter.flush()
        assert queries == []
        assert instance.irq.__dict__['gate_depth'] == instance.irq.gate_depth == 4
        instance.irq.write(0x06002890, 2, 8)
        instance.irq.raise_irq(3)
        assert queries and adapter.cache.counter.release_clear_mask == 0x80
    finally:
        instance.irq_boundary.running = False
        adapter.end_slice()


def test_direct_cpu_run_and_host_read_use_complete_slow_route(firmware, tmp_path):
    instance = machine(firmware, tmp_path, True)
    for _ in range(2):
        instance.cpu.set_reg(0, 0x060028C8)
        instance.cpu.branch(0x03C00943)
        instance._run_cpu(1)
    before = instance.irq_gate_reads.fast_reads
    instance.cpu.set_reg(0, 0x060028C8)
    instance.cpu.branch(0x03C00943)
    instance.cpu.run(1)
    assert instance.device_read(instance.devices, 0x060028C8, 2) == 4
    assert instance.irq_gate_reads.fast_reads == before
    assert instance.devices.reads == instance.irq.gate_depth == 4


def test_begin_slice_cannot_arm_native_counter_during_irq_replay(firmware, tmp_path):
    instance = machine(firmware, tmp_path, True)
    adapter = instance.irq_gate_reads
    adapter.begin_slice()
    assert adapter.running and adapter.cache.counter.active
    instance.irq_boundary.replaying = True
    try:
        adapter.begin_slice()
        assert not adapter.running and not adapter.cache.counter.active
        assert instance.irq.gate_depth == 0 and instance.devices.reads == 0
    finally:
        instance.irq_boundary.replaying = False
        adapter.end_slice()


def test_ot_constructor_enables_validated_host_counter_by_default():
    assert inspect.signature(OT715Machine).parameters['native_irq_gate'].default is True
    assert inspect.signature(OT715Machine).parameters['native_poll_cache_enabled'].default is True


def test_host_policy_disables_both_caches_and_reenables_exact_poll_counts(firmware, tmp_path):
    instance = machine(firmware, tmp_path, True)
    adapter = instance.irq_gate_reads
    instance.irq.gate_depth = 7
    def peek(count):
        for _ in range(count):
            instance.cpu.set_reg(0, 0x060028C4)
            instance.cpu.branch(0x03C00328)
            instance._run_cpu(1)
            assert instance.cpu.reg(0) == instance.irq.gate_depth == 7
    peek(2)
    assert adapter.fast_reads == 1
    instance.configure_host({'native_poll_cache': False})
    assert not instance.native_poll_cache_enabled and not instance.poll_reads.enabled
    assert adapter.supported and not adapter.enabled and instance.irq._gate_counter is None
    peek(3)
    assert adapter.fast_reads == 1
    instance.configure_host({'native_poll_cache': True})
    assert instance.native_poll_cache_enabled and instance.poll_reads.enabled and adapter.enabled
    assert instance.irq._gate_counter is adapter.cache.counter
    peek(2)
    assert adapter.fast_reads == 3
    assert instance.devices.polls[(0x03C00328, 0x060028C4, 2)] == (7, 7)
    assert [row['repeat'] for row in instance.devices.recent] == list(range(1, 8))
    assert instance.time == 0


def test_initial_disabled_host_policy_preserves_integer_gate_depth(firmware, tmp_path):
    instance = OT715Machine(firmware, trace=Trace(), output_dir=tmp_path,
        native_hooks='native', native_poll_cache_enabled=False, fresh_nvram=True,
        audio_config={'enabled': False})
    assert instance.irq_gate_reads.supported and not instance.irq_gate_reads.enabled
    assert not instance.poll_reads.enabled and instance.irq._gate_counter is None
    instance.irq.gate_depth = 11
    instance.configure_host({'native_poll_cache': True})
    assert instance.irq_gate_reads.enabled
    assert instance.irq.gate_depth == instance.irq._gate_counter.value == 11


@pytest.mark.parametrize('value', [0, 1, None, 'true'])
def test_host_filter_policy_requires_bool_before_loading_image(tmp_path, value):
    with pytest.raises(ValueError, match='native poll cache selection must be boolean'):
        OT715Machine('no-firmware-is-opened', native_poll_cache_enabled=value, output_dir=tmp_path)


@pytest.mark.parametrize('categories', [('irq',), ('mmio',)])
def test_detailed_diagnostics_disable_adapter(firmware, tmp_path, categories):
    instance = machine(firmware, tmp_path, True, categories)
    assert not instance.irq_gate_reads.enabled
    instance.trace.events.clear()
    for _ in range(2):
        instance.cpu.set_reg(0, 0x060028C8)
        instance.cpu.branch(0x03C00943)
        instance._run_cpu(1)
    assert instance.irq_gate_reads.fast_reads == 0
    assert len(instance.trace.events) == 2


def test_eligible_outer_release_retains_native_replay_and_pending_irq(firmware, tmp_path):
    instance = machine(firmware, tmp_path, True)
    instance.irq.write(0x06002890, 2, 8)
    instance.irq.raise_irq(3)
    pending = instance.irq.pending
    instance.irq.gate_depth = 3
    instance.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    for expected in (2, 1):
        instance.cpu.set_reg(0, 0x060028C0)
        instance.cpu.branch(0x03C0094B)
        instance._run_cpu(1)
        assert instance.cpu.reg(0) == instance.irq.gate_depth == expected
    instance.cpu.set_reg(0, 0x060028C0)
    instance.cpu.branch(0x03C0094B)
    before = instance.cpu.snapshot()
    instance._run_cpu(1)
    assert instance.pending == ('irq_gate', 'outermost_gate_release')
    assert instance.cpu.snapshot() == before and instance.irq.gate_depth == 1
    instance.irq_boundary.finish()
    assert instance.cpu.reg(0) == instance.irq.gate_depth == 0
    assert instance.irq.pending == pending and instance.irq_boundary.completed == 1
    assert instance.devices.reads == 3


@pytest.mark.parametrize('value', [1, None, 'yes'])
def test_counter_selection_requires_bool(tmp_path, value):
    with pytest.raises(ValueError, match='boolean'):
        OT715Machine('no-firmware-is-opened', native_irq_gate=value, output_dir=tmp_path)
