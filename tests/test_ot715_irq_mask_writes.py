"""Original ARM IRQ mask stores retain CPU, IRQ and ordered bus observations."""
from contextlib import contextmanager
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715 import state
from ot715.irq_mask_writes import IRQMaskWrites
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.native_hooks import NativeHooks
from phoneemu.savestates import load_state, save_state


class Trace:
    deferred_events = True

    def __init__(self, categories=()):
        self.categories = set(categories)
        self.events = []

    def __call__(self, category, event, **fields):
        if category == 'irq':
            self.events.append((category, event, fields))


class ImmediateTrace(Trace):
    pass


@pytest.fixture
def phones(tmp_path):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the original external OT715 image')
    if not NativeHooks('auto').bit_mask_stores_available:
        pytest.skip('optional native bit-mask store extension is unavailable')
    instances = []
    def create(enabled=True, *, trace_type=Trace, categories=()):
        phone = OT715Machine(Path(filename), native_hooks='native',
            native_poll_cache_enabled=enabled, trace=trace_type(categories),
            profile=OT715Profile(auto_power_on=False), fresh_nvram=True,
            output_dir=tmp_path/str(len(instances)), audio_config={'enabled': False})
        instances.append(phone)
        return phone
    create.instances = instances
    yield create
    for phone in reversed(instances):
        state.dispose(phone)


def store(phone, pc, value, *, cpu_only=False):
    address, code, rn, addend, rd, operation, shift = IRQMaskWrites.STORES[pc]
    assert phone.read(pc, 4) == code
    phone.cpu.set_reg(rn, address-addend)
    phone.cpu.set_reg(rd, value)
    # Both conditional high-halfword sites are STRHNE. Preserve the other
    # architectural flags while selecting their established taken condition.
    phone.uc.reg_write(UC_ARM_REG_CPSR, phone.cpu.cpsr & ~((1 << 30) | 32))
    phone.cpu.branch(pc)
    (phone.cpu.run if cpu_only else phone._run_cpu)(1)
    assert phone.pending is None
    assert phone.cpu.reg(15) == pc+4


def observable(phone):
    return (phone.cpu.snapshot(), phone.irq.snapshot(), phone.devices.snapshot(),
            dict(phone.devices.polls), phone.time, phone.pending, tuple(phone.trace.events))


@contextmanager
def interval(phone):
    phone.irq_boundary.running = True
    phone.irq_gate_reads.begin_slice()
    phone.dsp_read_cache.begin_slice()
    phone.poll_reads.before_cpu()
    phone.snapshot_latch.before_cpu()
    phone.irq_mask_writes.before_cpu()
    try:
        yield
    finally:
        phone.irq_mask_writes.finish_cpu()
        phone.snapshot_latch.finish_cpu()
        phone.poll_reads.finish_cpu()
        phone.dsp_read_cache.end_slice()
        phone.irq_gate_reads.end_slice()
        phone.irq_boundary.running = False


@pytest.mark.parametrize('pc', tuple(IRQMaskWrites.STORES))
def test_each_original_store_preserves_register_events_and_complete_cpu_bus_state(phones, pc):
    slow, fast = phones(False), phones()
    for phone in (slow, fast):
        phone.irq.pending = 0x0F00000F
        phone.irq.config[2] = 0x20
        phone.irq.config[25] = 0x20
        for value in (0, 1, 8, 0x8000, 0xFFFF, 0xABCD0003)*3:
            store(phone, pc, value)
    assert observable(fast) == observable(slow)
    assert fast.irq_mask_writes.fast_writes > 6
    assert slow.irq_mask_writes.fast_writes == 0


def test_same_interval_captures_each_pending_mask_and_fiq_projection_in_order(phones):
    slow, fast = phones(False), phones()
    for phone in (slow, fast):
        phone.irq.pending = (1 << 2) | (1 << 17)
        phone.irq.config[17] = 0x20
        for pc in IRQMaskWrites.STORES:
            store(phone, pc, 1)
        with interval(phone):
            for _ in range(20):
                for pc, value in ((0x238,4),(0x240,2),(0x1EC,4),(0x1F4,2)):
                    store(phone, pc, value, cpu_only=True)
            phone.irq_gate_reads.flush()
    assert observable(fast) == observable(slow)
    # One original callback drains the full 64-row ring; it is deliberately
    # not counted as a native store.
    assert fast.irq_mask_writes.fast_writes == 79
    events = [row[2] for row in fast.trace.events]
    assert len({row['mask'] for row in events}) >= 3


@pytest.mark.parametrize('fiq', (False, True))
def test_native_unmask_preserves_immediate_outer_gate_interrupt_boundary(phones, fiq):
    slow, fast = phones(False), phones()
    for phone in (slow, fast):
        phone.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
        phone.irq.pending = 4
        phone.irq.config[2] = 0x20 if fiq else 0
        store(phone, 0x238, 4)
        store(phone, 0x1EC, 4)
        # Learn the original Thumb decrement while the pending source is
        # masked, then unmask through native ARM STRH in that same interval.
        phone.irq.gate_depth = 2
        phone.cpu.set_reg(0, 0x060028C0)
        phone.cpu.branch(0x03C0094B)
        phone._run_cpu(1)
        assert phone.irq.gate_depth == 1
        with interval(phone):
            store(phone, 0x238, 4, cpu_only=True)
            phone.cpu.set_reg(0, 0x060028C0)
            phone.cpu.branch(0x03C0094B)
            before = phone.cpu.snapshot()
            phone.cpu.run(1)
            assert phone.pending == ('irq_gate', 'outermost_gate_release')
            assert phone.cpu.snapshot() == before and phone.irq.gate_depth == 1
        phone.irq_boundary.finish()
        assert phone.irq.gate_depth == 0 and phone.irq.pending == 4
        assert phone.irq_boundary.completed == 1
        # The preexisting optional gate adapter omits unselected gate-read
        # diagnostics. All mask and interrupt-boundary events remain exact.
        phone.trace.events[:] = [row for row in phone.trace.events if row[1] != 'gate_read']
    assert observable(fast) == observable(slow)
    assert fast.irq_mask_writes.fast_writes == 1


def test_direct_controller_mutations_publish_prior_stores_and_revoke_stale_inputs(phones):
    slow, fast = phones(False), phones()
    for phone in (slow, fast):
        store(phone, 0x238, 4)
        with interval(phone):
            store(phone, 0x1EC, 4, cpu_only=True)
            store(phone, 0x238, 4, cpu_only=True)
            phone.irq.raise_irq(2)
            assert phone.trace.events[-1][1] == 'pending_set'
            store(phone, 0x1EC, 4, cpu_only=True)
            phone.irq.clear_irq(2)
            phone.irq.write(0x06002808, 2, 0x20)
            store(phone, 0x238, 4, cpu_only=True)
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('pc', (0x1F4, 0x240))
def test_untaken_conditional_store_has_no_mask_event_or_transaction(phones, pc):
    slow, fast = phones(False), phones()
    for phone in (slow, fast):
        store(phone, pc, 2)
        before = (phone.irq.snapshot(), phone.devices.writes, len(phone.trace.events))
        phone.uc.reg_write(UC_ARM_REG_CPSR, phone.cpu.cpsr | (1 << 30))
        phone.cpu.branch(pc)
        phone._run_cpu(1)
        assert (phone.irq.snapshot(), phone.devices.writes, len(phone.trace.events)) == before
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('change', ('opcode', 'address'))
def test_changed_live_instruction_or_effective_address_uses_original_bus(phones, change):
    slow, fast = phones(False), phones()
    for phone in (slow, fast):
        store(phone, 0x238, 4)
        before = phone.irq_mask_writes.fast_writes
        phone.cpu.set_reg(0, 8)
        phone.cpu.set_reg(7, 0x06002800+(8 if change == 'address' else 0))
        if change == 'opcode':
            # Execute EQ instead of the original unconditional STRH. The
            # replacement really stores, but cannot inherit the old proof.
            phone.memory.write_code(0x238, bytes.fromhex('b009c701'))
            phone.uc.reg_write(UC_ARM_REG_CPSR, phone.cpu.cpsr | (1 << 30))
        phone.cpu.branch(0x238)
        phone._run_cpu(1)
        assert phone.pending is None
        assert phone.irq_mask_writes.fast_writes == before
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('hook', ('store', 'successor'))
def test_observer_sees_architectural_mask_status_shadow_and_ordered_history(phones, hook):
    slow, fast = phones(False), phones()
    seen = {}
    for phone in (slow, fast):
        phone.irq.pending = 4
        store(phone, 0x238, 4)
        store(phone, 0x1EC, 4)
        seen[phone] = []
        def observe(uc, *args, instance=phone):
            seen[instance].append((instance.irq.snapshot(), instance.devices.snapshot(),
                dict(instance.irq.shadow), tuple(instance.trace.events)))
            instance.irq.mask = instance.irq.SOURCE_MASK
        if hook == 'store':
            handle = phone.uc.hook_add(UC_HOOK_MEM_WRITE, observe,
                begin=0x06002890, end=0x06002891)
        else:
            handle = phone.uc.hook_add(UC_HOOK_CODE, observe, begin=0x23C, end=0x23C)
        store(phone, 0x238, 4)
        if hook == 'successor':
            phone.cpu.run(1)
        phone.uc.hook_del(handle)
    assert seen[fast] == seen[slow]
    assert seen[fast][0][0]['mask'] == fast.irq.SOURCE_MASK & ~4
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('change', ('writer', 'event', 'route', 'trace', 'config-value',
                                   'pending-overflow', 'mask-overflow', 'shadow-value', 'reader'))
def test_unknown_owners_and_unbounded_host_values_retain_normal_store(phones, change):
    phone = phones()
    store(phone, 0x238, 4)
    before = phone.irq_mask_writes.fast_writes
    if change == 'writer':
        original = phone.irq.write
        phone.irq.write = lambda *args: original(*args)
    elif change == 'event':
        original = phone.irq._event
        phone.irq._event = lambda *args, **kwargs: original(*args, **kwargs)
    elif change == 'reader':
        original = phone.read
        phone.read = lambda *args: original(*args)
    elif change == 'route':
        original = phone.irq.write
        proxy = type('Proxy', (), {'write': staticmethod(original)})()
        phone.devices.routes.insert(0, (0x06002890,0x06002892,proxy))
        phone.devices._route_cache.clear()
    elif change == 'trace':
        phone.irq.trace = lambda *args, **kwargs: None
    elif change == 'config-value':
        phone.irq.config[3] = 0x100
    elif change == 'pending-overflow':
        phone.irq.pending = 1 << 40
    elif change == 'mask-overflow':
        phone.irq.mask = (1 << 40) | phone.irq.mask
    else:
        phone.irq.shadow[0x06002890] = 1 << 40
    store(phone, 0x238, 4)
    assert phone.irq_mask_writes.fast_writes == before
    if change == 'mask-overflow':
        assert phone.irq.mask & (1 << 40)


@pytest.mark.parametrize('trace_type,categories', ((ImmediateTrace,()), (Trace,('irq',)),
                                                   (Trace,('mmio',))))
def test_detailed_or_immediate_event_callbacks_keep_original_delivery(phones, trace_type, categories):
    phone = phones(trace_type=trace_type, categories=categories)
    for _ in range(5):
        store(phone, 0x238, 4)
    assert phone.irq_mask_writes.fast_writes == 0
    assert len(phone.trace.events) == 5


def test_saved_controller_restores_integer_mask_and_fresh_host_bindings(phones, tmp_path):
    phone = phones()
    store(phone, 0x238, 0x1234)
    store(phone, 0x240, 0x123)
    saved = tmp_path/'irq-mask.ppst'
    save_state(phone, saved)
    clone = load_state(phone, saved)
    phones.instances.append(clone)
    assert clone.irq.mask == phone.irq.mask
    assert clone.irq_mask_writes.mask is not phone.irq_mask_writes.mask
    assert clone.irq._mask_source is clone.irq_mask_writes.mask
    for _ in range(4):
        store(clone, 0x1EC, 0x4567)
    assert clone.irq.mask != phone.irq.mask
