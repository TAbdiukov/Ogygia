"""Original DSP LDRH loads retain CPU, clock and MMIO history through native filtering.

Only original two-byte instructions are copied from the supplied image into
their native scatterload addresses. These isolated instruction checks do not
claim to boot the firmware or to establish the physical DSP clock frequency.
"""
import os
from pathlib import Path

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715 import state
from ot715.dsp import DspControl
from ot715.dsp_read_cache import DspReadCache
from ot715.frame_timer import FrameTimer
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu import native_hooks
from phoneemu.savestates import StateGraph, load_state, save_state


class Trace:
    # This fixture only records diagnostics; it never changes guest state.
    deferred_events = True

    def __init__(self, categories=()):
        self.categories = set(categories)
        self.events = []

    def __call__(self, category, event, **fields):
        if category in self.categories:
            self.events.append((category,event,fields))


@pytest.fixture(scope='module')
def firmware():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the original external OT715 image')
    if not native_hooks.NativeHooks('auto').scalar_mmio_available:
        pytest.skip('optional scalar-MMIO native extension is unavailable')
    return Path(filename)


@pytest.fixture
def phones(firmware, tmp_path):
    instances = []
    def create(enabled=True, categories=()):
        instance = OT715Machine(firmware, native_hooks='native',
            native_poll_cache_enabled=enabled, trace=Trace(categories),
            profile=OT715Profile(auto_power_on=False), fresh_nvram=True,
            output_dir=tmp_path / str(len(instances)), audio_config={'enabled':False})
        instances.append(instance)
        return instance
    yield create
    for instance in reversed(instances):
        state.dispose(instance)


# The two counter loads belong to the original low56D4 helper. Component
# consumers are independently enumerated by DspControl's existing contract.
COUNTER_SITES = ((DspControl.FRAME_COUNTER_HIGH,0x56D8),
                 (DspControl.FRAME_COUNTER_LOW,0x56DA))
COMPONENT_SITES = tuple((address,pc) for address,pcs in DspControl.COMPONENT_READ_SITES.items()
                        for pc in pcs)
ACTION_SITES = ((FrameTimer.ACTION_COUNT_LOW,0x8808),
                (FrameTimer.ACTION_COUNT_HIGH,0x880A),
                (FrameTimer.ACTION_COUNT_LOW,0x880C))
COUNT_SITES = ((FrameTimer.COUNT_LOW,0xBAB8),(FrameTimer.COUNT_HIGH,0xBABA),
               (FrameTimer.COUNT_LOW,0xBB84),(FrameTimer.COUNT_HIGH,0xBB88))


def prepare(instance, pc):
    code = instance.firmware.data[pc+0x507188:pc+0x50718A]
    opcode = int.from_bytes(code,'little')
    assert opcode & 0xF800 == 0x8800
    instance.memory.write_code(pc,code)
    return (opcode >> 3) & 7, ((opcode >> 6) & 31)*2, opcode & 7


def load(instance, address, pc, operands=None):
    rn, addend, rd = prepare(instance,pc) if operands is None else operands
    instance.cpu.set_reg(rn,address-addend)
    instance.cpu.branch(pc | 1)
    instance._run_cpu(1)
    return instance.cpu.reg(rd)


def observable(instance):
    return (instance.cpu.snapshot(),instance.time,instance.dsp.snapshot(),
            instance.devices.snapshot(),dict(instance.devices.polls),
            instance.irq.snapshot(),instance.timers.snapshot(),instance.frame_timer.snapshot(),
            instance.pending,instance.trace.events)


@pytest.mark.parametrize('address,pc', COUNTER_SITES + COMPONENT_SITES + ACTION_SITES + COUNT_SITES)
def test_every_original_clock_consumer_preserves_cpu_board_and_diagnostics(phones,address,pc):
    slow,fast = phones(False),phones(True)
    for instance in (slow,fast):
        instance.dsp.advance(1326*8 + 5)
        operands = prepare(instance,pc)
        for _ in range(12):
            load(instance,address,pc,operands)
            assert instance.pending is None
            assert not instance.dsp_read_cache.running
            assert not instance.dsp_read_cache.cache.scalar.active
        assert instance.devices.reads == 12
        assert instance.irq.gate_depth == 0
    assert observable(fast) == observable(slow)
    assert fast.dsp_read_cache.fast_reads > 0 and slow.dsp_read_cache.fast_reads == 0


def test_next_slice_refreshes_counter_and_t1_t2_t3_at_all_relevant_boundaries(phones):
    slow,fast = phones(False),phones(True)
    sites = COUNTER_SITES + ((DspControl.FRAME_T1,0x56EC),
        (DspControl.FRAME_T2,0x56EA),(DspControl.FRAME_T3,0x56EE))
    for instance in (slow,fast):
        for _,pc in sites:
            prepare(instance,pc)
    for frames in (0,12,13,25,26,50,51,1325,1326,65535,65536):
        for instance in (slow,fast):
            instance.dsp.advance(frames*8 + 7-instance.dsp.ticks)
            for address,pc in sites:
                for _ in range(6):
                    load(instance,address,pc)
        assert observable(fast) == observable(slow)
    assert fast.dsp_read_cache.fast_reads > 0
    assert fast.dsp_read_cache._published[DspControl.FRAME_COUNTER_HIGH] == 1


@pytest.mark.parametrize('change', ['code','base','cpsr','unknown-counter-consumer'])
def test_changed_live_context_falls_back_before_any_new_proof(phones,change,monkeypatch):
    instance = phones()
    address,pc = COUNTER_SITES[0]
    operands = prepare(instance,pc)
    for _ in range(8):
        load(instance,address,pc,operands)
    before = instance.dsp_read_cache.fast_reads
    calls = []
    raw = instance.dsp.read
    def read(address,width):
        calls.append((address,width))
        return raw(address,width)
    monkeypatch.setattr(instance.dsp,'read',read)
    rn,addend,_ = operands
    if change == 'code':
        # Another legal destination still performs the slow device load, but
        # changed RAM cannot authorize a new native rule from the old image.
        code = bytearray(instance.read(pc,2))
        code[0] ^= 1
        instance.memory.write_code(pc,bytes(code))
    elif change == 'base':
        address = DspControl.FRAME_COUNTER_LOW
    elif change == 'cpsr':
        instance.uc.reg_write(UC_ARM_REG_CPSR,instance.cpu.cpsr ^ 0x40000000)
    else:
        instance.memory.write_code(0x5700,instance.read(pc,2))
        pc = 0x5700
    instance.cpu.set_reg(rn,address-addend)
    instance.cpu.branch(pc | 1)
    instance._run_cpu(1)
    assert instance.pending is None and calls == [(address,2)]
    assert instance.dsp_read_cache.fast_reads == before


def test_unknown_component_consumer_and_rollover_keep_original_lazy_traps(phones):
    instance = phones()
    pc = 0x56EC
    operands = prepare(instance,pc)
    instance.memory.write_code(0x5700,instance.read(pc,2))
    rn,addend,_ = operands
    instance.cpu.set_reg(rn,DspControl.FRAME_T1-addend)
    instance.cpu.branch(0x5701)
    instance._run_cpu(1)
    assert instance.pending[0] == 'trap' and 'unverified consumer' in instance.pending[1]
    assert instance.dsp_read_cache.fast_reads == 0
    instance.pending = None
    instance.dsp.advance(1326*2048*8)
    # Slice setup itself must not manufacture an eager component read/trap.
    instance.irq_boundary.running = True
    instance.irq_gate_reads.begin_slice()
    instance.dsp_read_cache.begin_slice()
    try:
        assert not instance.dsp_read_cache.running and instance.pending is None
    finally:
        instance.dsp_read_cache.end_slice()
        instance.irq_gate_reads.end_slice()
        instance.irq_boundary.running = False
    load(instance,DspControl.FRAME_T1,pc,operands)
    assert instance.pending[0] == 'trap' and 'rollover relationship' in instance.pending[1]


def test_status_snapshot_request_and_cooperative_poll_are_never_scalar_values(phones):
    instance = phones()
    cache = instance.dsp_read_cache
    instance.irq_boundary.running = True
    instance.irq_gate_reads.begin_slice()
    cache.begin_slice()
    try:
        assert set(cache._published) == set(DspReadCache.ADDRESSES)
        assert DspControl.FRAME_STATUS not in cache._published
        assert DspControl.FRAME_REQUEST not in cache._published
        cache.observe(DspControl.FRAME_STATUS,2,0)
        assert cache.cache.scalar.rule_count == 0
    finally:
        cache.end_slice()
        instance.irq_gate_reads.end_slice()
        instance.irq_boundary.running = False
    assert instance.poll_reads.cooperative_yields == 0
    assert instance.dsp.frame_snapshots == 0


def test_scalar_and_gate_reads_keep_one_ordered_history_across_a_real_device_write(phones):
    slow,fast = phones(False),phones(True)
    address,pc = COUNTER_SITES[0]
    for instance in (slow,fast):
        rn,addend,_ = prepare(instance,pc)
        instance.dsp.advance(65536*8)
        instance.irq_boundary.running = True
        instance.irq_gate_reads.begin_slice()
        instance.dsp_read_cache.begin_slice()
        try:
            for index in range(24):
                instance.cpu.set_reg(rn,address-addend)
                instance.cpu.branch(pc | 1)
                instance.cpu.run(1)  # Each original load shares one stable board interval.
                instance.cpu.set_reg(0,0x060028C8)
                instance.cpu.branch(0x03C00943)
                instance.cpu.run(1)  # Original counted IRQ-gate LDRH, in the same ring.
                if index == 11:
                    instance.device_write(instance.devices,DspControl.POWER_CONFIG,2,0x1234)
            assert instance.pending is None
        finally:
            instance.dsp_read_cache.end_slice()
            instance.irq_gate_reads.end_slice()
            instance.irq_boundary.running = False
        assert instance.irq.gate_depth == 24 and instance.dsp.power_config == 0x1234
        assert instance.devices.reads == 48 and instance.devices.writes == 1
    assert observable(fast) == observable(slow)
    assert fast.dsp_read_cache.fast_reads > 0 and fast.irq_gate_reads.fast_reads > 0


@pytest.mark.parametrize('selection', ['disabled','replay','mmio-trace','irq-trace','offline-false'])
def test_uncertain_or_detailed_execution_does_not_activate_scalar_values(phones,selection):
    categories = ('mmio',) if selection == 'mmio-trace' else ('irq',) if selection == 'irq-trace' else ()
    instance = phones(selection != 'disabled',categories)
    if selection == 'replay':
        instance.irq_boundary.replaying = True
    elif selection == 'offline-false':
        instance.dsp.offline = False
    cache = instance.dsp_read_cache
    instance.irq_gate_reads.begin_slice()
    cache.begin_slice()
    try:
        assert not cache.running and not cache.cache.scalar.active
    finally:
        cache.end_slice()
        instance.irq_gate_reads.end_slice()
        instance.irq_boundary.replaying = False


def test_live_cache_is_excluded_and_rebuilt_after_actual_save_load(phones,tmp_path):
    instance = phones()
    address,pc = COUNTER_SITES[0]
    instance.dsp.advance(65536*8)
    for _ in range(8):
        assert load(instance,address,pc) == 1
    cache = instance.dsp_read_cache
    assert cache.fast_reads > 0 and cache.cache.scalar.rule_count > 0
    assert StateGraph(state.state_adapter()).omitted(instance,'dsp_read_cache',cache)
    path = tmp_path / 'native-dsp-read-cache.ppst'
    save_state(instance,path)
    clone = load_state(instance,path)
    try:
        restored = clone.dsp_read_cache
        assert restored is not cache and restored.machine is clone
        assert not restored.running and restored.fast_reads == 0
        assert restored.cache.scalar.rule_count == 0 and not restored._published
        for _ in range(8):
            assert load(clone,address,pc) == 1
        assert restored.fast_reads > 0 and clone.dsp.ticks == instance.dsp.ticks
    finally:
        state.dispose(clone)


def begin_interval(instance,*,cooperative=False):
    instance.poll_reads.begin_slice(cooperative=cooperative)
    instance.irq_boundary.running = True
    instance.irq_gate_reads.begin_slice()
    instance.poll_reads.before_cpu()
    instance.dsp_read_cache.begin_slice()


def finish_interval(instance):
    instance.poll_reads.finish_cpu()
    instance.dsp_read_cache.end_slice()
    instance.irq_gate_reads.end_slice()
    instance.poll_reads.flush()
    instance.irq_boundary.running = False


def copy_store(instance,pc):
    original = instance.firmware.data[pc+0x507188:pc+0x50718A]
    assert int.from_bytes(original,'little') & 0xF800 == 0x8000
    instance.memory.write_code(pc,original)


@pytest.mark.parametrize('remaining',[None,0,1,0xFFFF,0x10000,0x3FFFF])
def test_action_counter_pair_retains_disabled_encoding_and_full_eighteen_bit_values(phones,remaining):
    slow,fast = phones(False),phones(True)
    for instance in (slow,fast):
        low = 0 if remaining is None else remaining & 0xFFFF
        high = 0x8000 if remaining is None else remaining >> 16
        instance.device_write(instance.devices,FrameTimer.ACTION_COUNT_LOW,2,low)
        instance.device_write(instance.devices,FrameTimer.ACTION_COUNT_HIGH,2,high)
        for _ in range(8):
            for address,pc in ACTION_SITES:
                expected = low if address == FrameTimer.ACTION_COUNT_LOW else high
                assert load(instance,address,pc) == expected
        assert instance.frame_timer.action_remaining == remaining
    assert observable(fast) == observable(slow)
    assert fast.dsp_read_cache.fast_reads > 0


@pytest.mark.parametrize('low,high',[(0x5678,1),(0,0x8000)])
def test_original_action_low_latch_and_high_commit_refresh_inside_one_cpu_interval(phones,low,high):
    slow,fast = phones(False),phones(True)
    for instance in (slow,fast):
        instance.device_write(instance.devices,FrameTimer.ACTION_COUNT_LOW,2,0x2345)
        instance.device_write(instance.devices,FrameTimer.ACTION_COUNT_HIGH,2,1)
        for _ in range(8):
            for address,pc in ACTION_SITES:
                load(instance,address,pc)
        for pc in (0x877A,0x877C):
            copy_store(instance,pc)
        before = instance.dsp_read_cache.fast_reads
        begin_interval(instance)
        try:
            instance.cpu.set_reg(7,0x06006000)
            instance.cpu.set_reg(0,low)
            instance.cpu.set_reg(1,high)
            instance.cpu.branch(0x877B)
            instance.cpu.run(1)  # Original low write only latches.
            instance.cpu.set_reg(5,0x06006000)
            instance.cpu.branch(0x8809)
            instance.cpu.run(3)
            assert tuple(instance.cpu.reg(i) for i in (2,3,4)) == (0x2345,1,0x2345)
            assert instance.frame_timer.action_low_latch == low
            instance.cpu.branch(0x877D)
            instance.cpu.run(1)  # Original high write commits or disables.
            instance.cpu.branch(0x8809)
            instance.cpu.run(3)
            assert tuple(instance.cpu.reg(i) for i in (2,3,4)) == (low,high,low)
        finally:
            finish_interval(instance)
        assert instance.frame_timer.action_low_latch is None
        assert instance.frame_timer.action_remaining == (None if high == 0x8000 else high << 16 | low)
        assert instance.pending is None and instance.time == instance.dsp.ticks == 0
        if instance is fast:
            assert instance.dsp_read_cache.fast_reads == before+6
    assert observable(fast) == observable(slow)


def test_action_expiration_refreshes_at_next_interval_without_changing_irq_or_countdown(phones):
    slow,fast = phones(False),phones(True)
    for instance in (slow,fast):
        for address,value in ((FrameTimer.CONTROL,1),(FrameTimer.FRAME_CONFIG,0x60),
                              (FrameTimer.ACTION_COUNT_LOW,1),(FrameTimer.ACTION_COUNT_HIGH,0)):
            instance.device_write(instance.devices,address,2,value)
    for ticks,expected in ((0,(1,0)),(8,(0,0)),(8,(0,0x8000))):
        for instance in (slow,fast):
            instance.dsp.advance(ticks)
            instance.frame_timer.advance(ticks)
            instance.time += ticks
            for _ in range(6):
                for address,pc in ACTION_SITES:
                    assert load(instance,address,pc) == expected[address == FrameTimer.ACTION_COUNT_HIGH]
        assert observable(fast) == observable(slow)
    assert fast.frame_timer.action_expirations == 1 and fast.frame_timer.action_pending


def test_action_unknown_consumer_and_offline_guard_retain_original_device_path(phones,monkeypatch):
    instance = phones()
    calls = []
    raw = instance.frame_timer.read
    def read(address,width):
        calls.append((address,width))
        return raw(address,width)
    monkeypatch.setattr(instance.frame_timer,'read',read)
    for _ in range(6):
        assert load(instance,FrameTimer.ACTION_COUNT_LOW,0x56D8) == 0
    assert len(calls) == 6 and instance.dsp_read_cache.fast_reads == 0
    instance.frame_timer.offline = False
    load(instance,FrameTimer.ACTION_COUNT_LOW,0x8808)
    assert instance.pending[0] == 'trap' and 'requires explicit offline' in instance.pending[1]
    assert FrameTimer.ACTION_COUNT_LOW not in instance.dsp_read_cache._published


@pytest.mark.parametrize('remaining',[None,0,1,0xFFFF,0x10000,0x1FFFFFF])
def test_software_countdown_reads_preserve_all_twenty_five_bits_and_disabled_encoding(phones,remaining):
    slow,fast = phones(False),phones(True)
    for instance in (slow,fast):
        low = 0 if remaining is None else remaining & 0xFFFF
        high = 0x8000 if remaining is None else remaining >> 16
        instance.device_write(instance.devices,FrameTimer.COUNT_LOW,2,low)
        instance.device_write(instance.devices,FrameTimer.COUNT_HIGH,2,high)
        for _ in range(8):
            for address,pc in COUNT_SITES:
                assert load(instance,address,pc) == (high if address == FrameTimer.COUNT_HIGH else low)
        assert instance.frame_timer.remaining == remaining
    assert observable(fast) == observable(slow)
    assert fast.dsp_read_cache.fast_reads > 0


def test_original_software_timer_stores_refresh_only_after_high_commit(phones):
    slow,fast = phones(False),phones(True)
    for instance in (slow,fast):
        instance.device_write(instance.devices,FrameTimer.COUNT_LOW,2,0x2345)
        instance.device_write(instance.devices,FrameTimer.COUNT_HIGH,2,1)
        for _ in range(8):
            for address,pc in COUNT_SITES:
                load(instance,address,pc)
        before = instance.dsp_read_cache.fast_reads
        begin_interval(instance)
        try:
            for pc,value,expected in ((0xBAA2,0,(0x2345,1)),(0xBAAA,0x8000,(0,0x8000))):
                copy_store(instance,pc)
                opcode = int.from_bytes(instance.read(pc,2),'little')
                rn,rd,addend = (opcode >> 3) & 7,opcode & 7,((opcode >> 6) & 31)*2
                address = FrameTimer.COUNT_LOW if pc == 0xBAA2 else FrameTimer.COUNT_HIGH
                instance.cpu.set_reg(rn,address-addend)
                instance.cpu.set_reg(rd,value)
                instance.cpu.branch(pc | 1)
                instance.cpu.run(1)
                for address,read_pc in COUNT_SITES:
                    operands = prepare(instance,read_pc)
                    base,offset,result = operands
                    instance.cpu.set_reg(base,address-offset)
                    instance.cpu.branch(read_pc | 1)
                    instance.cpu.run(1)
                    assert instance.cpu.reg(result) == expected[address == FrameTimer.COUNT_HIGH]
        finally:
            finish_interval(instance)
        assert instance.frame_timer.remaining is None and instance.frame_timer.low_latch is None
        assert instance.pending is None and instance.time == 0
        if instance is fast:
            assert instance.dsp_read_cache.fast_reads == before+8
    assert observable(fast) == observable(slow)


def test_ready_snapshot_load_is_scalar_but_release_and_new_request_revoke_it(phones):
    slow,fast = phones(True),phones(True)
    # Keep the established cooperative scheduling policy enabled in both;
    # disable only the two new host filters in the reference instance.
    slow.dsp_read_cache.supported = False
    slow.poll_reads.native_wait_enabled = False
    for instance in (slow,fast):
        instance.memory.write_code(0x544A,
            instance.firmware.data[0x544A+0x507188:0x5450+0x507188])
        instance.device_write(instance.devices,DspControl.FRAME_REQUEST,2,1)
        instance.dsp.advance(1)
        ready = instance.dsp.frame_word
        assert ready != 0
        for _ in range(8):
            assert load(instance,DspControl.FRAME_STATUS,0x544A) == ready
        for pc in (0x5446,0x5452):
            copy_store(instance,pc)
        before = instance.dsp_read_cache.fast_reads
        begin_interval(instance,cooperative=True)
        try:
            instance.cpu.set_reg(2,DspControl.FRAME_REQUEST-8)
            instance.cpu.set_reg(3,0)
            instance.cpu.branch(0x5453)
            instance.cpu.run(1)  # Original release clears the ready snapshot.
            assert DspControl.FRAME_STATUS not in instance.dsp_read_cache._published
            instance.cpu.set_reg(3,DspControl.FRAME_STATUS-8)
            instance.cpu.branch(0x544B)
            instance.cpu.run(1)
            assert instance.cpu.reg(1) == 0 and not instance.dsp.frame_requested
            instance.cpu.set_reg(1,1)
            instance.cpu.branch(0x5447)
            instance.cpu.run(1)  # Original request installs a fresh future deadline.
            instance.cpu.set_reg(3,DspControl.FRAME_STATUS-8)
            instance.cpu.branch(0x544B)
            instance.cpu.run(3)
        finally:
            finish_interval(instance)
        assert instance.dsp_read_cache.fast_reads == before
        assert instance.pending[0] == 'device_wait' and instance.cpu.reg(15) == 0x544C
        assert instance.dsp.frame_word == 0 and instance.dsp.frame_due == 2
        if instance is fast:
            assert before > 0
            assert instance.poll_reads.native_reads == int(instance.poll_reads._native_wait is not None)
    assert observable(fast) == observable(slow)


def test_lost_then_restored_bus_owner_preserves_read_history_and_reuses_only_fresh_values(phones,monkeypatch):
    slow,fast = phones(False),phones(True)
    address,pc = COUNTER_SITES[0]
    for instance in (slow,fast):
        instance.dsp.advance(65536*8)
        for _ in range(8):
            assert load(instance,address,pc) == 1
    assert fast.dsp_read_cache.fast_reads > 0
    class OtherOwner:
        def read(self,address,width):
            return 1
    for instance in (slow,fast):
        original = instance.devices._device
        def routed(address,width,original=original):
            return OtherOwner() if address in DspReadCache.CLOCK_ADDRESSES else original(address,width)
        with monkeypatch.context() as scoped:
            scoped.setattr(instance.devices,'_device',routed)
            before = instance.dsp_read_cache.fast_reads
            for _ in range(6):
                assert load(instance,address,pc) == 1
                assert not instance.dsp_read_cache.cache.scalar.active
            assert instance.dsp_read_cache.fast_reads == before
        # Reusing an old value must not reuse pre-fallback poll repetitions.
        for _ in range(6):
            assert load(instance,address,pc) == 1
        assert instance.devices.polls[(pc,address,2)] == (1,20)
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('component', ['dsp','frame_timer'])
def test_offline_guard_failure_then_recovery_cannot_reuse_pre_trap_diagnostics(phones,component):
    slow,fast = phones(False),phones(True)
    address,pc = COUNTER_SITES[0] if component == 'dsp' else ACTION_SITES[0]
    for instance in (slow,fast):
        for _ in range(8):
            load(instance,address,pc)
        owner = getattr(instance,component)
        owner.offline = False
        load(instance,address,pc)
        assert instance.pending[0] == 'trap' and 'requires explicit offline' in instance.pending[1]
        assert not instance.dsp_read_cache.cache.scalar.active
        owner.offline = True
        instance.pending = None
        load(instance,address,pc)
        assert instance.pending is None
        assert instance.devices.polls[(pc,address,2)][1] == 1
    assert observable(fast) == observable(slow)
