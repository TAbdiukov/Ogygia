"""Original request stores retain device timing through shared native storage."""
import os
from contextlib import contextmanager
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715 import state
from ot715.display import LCD_COMMAND_PORT
from ot715.frame_timer import FrameTimer
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu import native_hooks
from phoneemu.savestates import load_state, save_state
from test_ot715_dsp_read_cache import Trace, load, prepare


class PassiveTrace(Trace):
    # Only records diagnostics; event delivery has no guest side effects.
    deferred_events = True


class ImmediateTrace(Trace):
    # Inheriting a recorder's implementation does not promise passive events.
    pass


@pytest.fixture(scope='module')
def firmware():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the original external OT715 image')
    if not native_hooks.NativeHooks('auto').request_latch_available:
        pytest.skip('optional native request-latch extension is unavailable')
    return Path(filename)


@pytest.fixture
def phones(firmware, tmp_path):
    instances = []
    def create(native=True, *, trace_type=PassiveTrace, categories=('dsp',), backend='native'):
        instance = OT715Machine(firmware, native_hooks=backend,
            trace=trace_type(categories), profile=OT715Profile(auto_power_on=False),
            fresh_nvram=True, output_dir=tmp_path/str(len(instances)),
            audio_config={'enabled':False})
        instances.append(instance)
        instance.snapshot_latch.native_writes_enabled = native
        start, end, delta = 0x5400, 0x5700, 0x507188
        instance.memory.write_code(start, instance.firmware.data[start+delta:end+delta])
        assert instance.read(0x5446, 2) == bytes.fromhex('1181')
        assert instance.read(0x5452, 2) == bytes.fromhex('1381')
        return instance
    yield create
    for instance in reversed(instances):
        state.dispose(instance)


def observable(instance):
    return (instance.cpu.snapshot(), instance.time, instance.dsp.snapshot(),
        instance.devices.snapshot(), dict(instance.devices.polls), instance.irq.snapshot(),
        instance.timers.snapshot(), instance.frame_timer.snapshot(), instance.pending,
        instance.trace.events)


def request(instance, *, instructions=100):
    instance.pending = None
    instance.poll_reads.begin_slice(cooperative=True)
    instance.cpu.branch(0x5441)
    instance._run_cpu(instructions)


def release(instance):
    instance.pending = None
    instance.cpu.set_reg(2, instance.dsp.FRAME_REQUEST-8)
    instance.cpu.set_reg(3, 0)
    instance.cpu.branch(0x5453)
    instance._run_cpu(1)


def cycle(instance, *, complete=True):
    request(instance)
    assert instance.pending[0] == 'device_wait'
    assert instance.cpu.reg(15) == 0x544C
    if complete:
        instance.dsp.advance(instance.dsp.snapshot_ticks)
    release(instance)
    assert instance.pending is None


@contextmanager
def cpu_interval(instance):
    """Several original instructions share one unchanged board interval."""
    instance.poll_reads.begin_slice(cooperative=False)
    instance.irq_boundary.running = True
    instance.irq_gate_reads.begin_slice()
    instance.dsp_read_cache.begin_slice()
    instance.poll_reads.before_cpu()
    instance.snapshot_latch.before_cpu()
    try:
        yield
    finally:
        instance.snapshot_latch.finish_cpu()
        instance.poll_reads.finish_cpu()
        instance.dsp_read_cache.end_slice()
        instance.irq_gate_reads.end_slice()
        instance.poll_reads.flush()
        instance.irq_boundary.running = False


@pytest.mark.parametrize('complete', [False, True])
def test_original_request_and_release_match_full_cpu_board_history_and_events(phones, complete):
    slow, fast = phones(False), phones(True)
    for _ in range(8):
        for instance in (slow, fast):
            cycle(instance, complete=complete)
            assert not instance.dsp.frame_requested and instance.dsp.frame_due is None
            assert instance.dsp.frame_word == 0
            assert not instance.snapshot_latch.running
            assert not instance.snapshot_latch.native.active
        assert observable(fast) == observable(slow)
    assert fast.snapshot_latch.fast_writes >= 12
    assert slow.snapshot_latch.fast_writes == 0
    assert fast.devices.writes == 16
    assert fast.dsp.frame_snapshots == (8 if complete else 0)
    assert {fields['aborted'] for category, event, fields in fast.trace.events
            if event == 'frame_release'} == {not complete}


@pytest.mark.parametrize('hook', ['successor', 'write'])
def test_python_observers_see_original_store_and_published_history_immediately(phones, hook):
    slow, fast = phones(False), phones(True)
    seen = {}
    for instance in (slow, fast):
        cycle(instance)
        seen[instance] = []
        def observed(uc, *args, phone=instance):
            seen[phone].append((phone.dsp.frame_requested, phone.dsp.frame_due,
                phone.dsp.frame_word, phone.devices.writes,
                tuple(phone.devices.recent), tuple(phone.trace.events)))
            uc.emu_stop()
        if hook == 'successor':
            instance.uc.hook_add(UC_HOOK_CODE, observed, begin=0x5448, end=0x5448)
        else:
            instance.uc.hook_add(UC_HOOK_MEM_WRITE, observed,
                begin=instance.dsp.FRAME_REQUEST, end=instance.dsp.FRAME_REQUEST+1)
        before = instance.snapshot_latch.fast_writes
        request(instance)
        assert seen[instance] and seen[instance][0][:4] == (True, 2, 0, 3)
        assert instance.pending is None
        assert instance.cpu.reg(15) == (0x5446 if hook == 'write' else 0x5448)
        if instance is fast:
            assert instance.snapshot_latch.fast_writes == before+1
    assert seen[fast] == seen[slow]
    assert observable(fast) == observable(slow)


def direct_request(instance, *, pc=0x5446, value=1, register=1):
    instance.pending = None
    instance.cpu.set_reg(2, instance.dsp.FRAME_REQUEST-8)
    instance.cpu.set_reg(register, value)
    instance.cpu.branch(pc | 1)
    instance._run_cpu(1)


@pytest.mark.parametrize('change', ['code', 'pc', 'cpsr', 'value', 'duplicate',
    'offline', 'ticks-overflow', 'deadline-overflow', 'zero-delay', 'detached',
    'replay', 'bus-owner'])
def test_invalid_live_permission_retains_original_device_path_and_traps(phones, monkeypatch, change):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        cycle(instance)
        pc, value, register = 0x5446, 1, 1
        if change == 'code':
            # Still a real STRH request to the same register, with another
            # source register; this live code has no original firmware proof.
            instance.memory.write_code(pc, bytes.fromhex('1081'))
            register = 0
        elif change == 'pc':
            pc = 0x5546
            instance.memory.write_code(pc, bytes.fromhex('1181'))
        elif change == 'cpsr':
            instance.uc.reg_write(UC_ARM_REG_CPSR, instance.cpu.cpsr ^ 0x40000000)
        elif change == 'value':
            value = 2
        elif change == 'duplicate':
            instance.dsp.frame_requested = True
        elif change == 'offline':
            instance.dsp.offline = False
        elif change == 'ticks-overflow':
            instance.dsp.ticks = 1 << 64
        elif change == 'deadline-overflow':
            instance.dsp.snapshot_ticks = (1 << 64)-1
        elif change == 'zero-delay':
            instance.dsp.snapshot_ticks = 0
        elif change == 'detached':
            instance.dsp.bind_frame_latch(None)
        elif change == 'replay':
            instance.irq_boundary.replaying = True
        elif change == 'bus-owner':
            original = instance.devices._device
            status = instance.dsp.FRAME_STATUS
            monkeypatch.setattr(instance.devices, '_device',
                lambda address, width, lookup=original, target=status:
                    object() if address == target else lookup(address, width))
        before = instance.snapshot_latch.fast_writes
        try:
            direct_request(instance, pc=pc, value=value, register=register)
        finally:
            instance.irq_boundary.replaying = False
        assert instance.snapshot_latch.fast_writes == before
        assert not instance.snapshot_latch.native.active
        if change in ('value', 'duplicate', 'offline'):
            assert instance.pending[0] == 'trap'
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('trace_type,categories,backend', [
    (ImmediateTrace, ('dsp',), 'native'),
    (PassiveTrace, ('dsp', 'mmio'), 'native'),
    (PassiveTrace, ('dsp', 'irq'), 'native'),
    (PassiveTrace, ('dsp',), 'python'),
])
def test_unproved_trace_and_backend_keep_immediate_python_writes(phones, trace_type, categories, backend):
    instance = phones(trace_type=trace_type, categories=categories, backend=backend)
    for _ in range(3):
        cycle(instance)
    assert instance.snapshot_latch.fast_writes == 0
    assert instance.devices.writes == 6


def test_actual_save_load_preserves_inflight_native_deadline_without_host_handles(phones, tmp_path):
    instance = phones()
    cycle(instance)
    request(instance)
    assert instance.snapshot_latch.fast_writes > 0
    assert instance.dsp.frame_requested and instance.dsp.frame_due == 2
    path = tmp_path/'native-snapshot-latch.ppst'
    save_state(instance, path)
    clone = load_state(instance, path)
    try:
        assert clone.snapshot_latch is not instance.snapshot_latch
        assert clone.snapshot_latch.native.values is not instance.snapshot_latch.native.values
        assert clone.dsp._frame_latch is clone.snapshot_latch.native.values
        assert clone.snapshot_latch.native._state.rule_count == 0
        assert clone.snapshot_latch.fast_writes == 0
        assert clone.dsp.frame_requested and clone.dsp.frame_due == 2
        assert not clone.snapshot_latch.native.active
        # Constructor state must not replace the saved inflight deadline.
        for phone in (instance, clone):
            phone.dsp.advance(1)
            assert phone.dsp.frame_word == 0xA000 and phone.dsp.frame_snapshots == 2
            release(phone)
        assert observable(clone) == observable(instance)
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('trace_type', [PassiveTrace, ImmediateTrace])
@pytest.mark.parametrize('field', ['clock', 'action', 'status'])
@pytest.mark.parametrize('native_writes', [False, True])
def test_opaque_observer_cannot_leave_a_stale_device_value_authorized(phones, trace_type, field, native_writes):
    slow, fast = phones(native_writes, trace_type=trace_type), phones(native_writes, trace_type=trace_type)
    slow.dsp_read_cache.supported = False
    for instance in (slow, fast):
        if field == 'clock':
            address, pc, initial, changed = instance.dsp.FRAME_T1, 0x56EC, 1, 2
            instance.dsp.advance(1326*8)
            def update(phone):
                phone.dsp.advance(1326*8)
        elif field == 'action':
            address, pc, initial, changed = FrameTimer.ACTION_COUNT_LOW, 0x8808, 7, 6
            instance.frame_timer.action_remaining = 7
            def update(phone):
                phone.frame_timer.action_remaining -= 1
        else:
            address, pc, initial, changed = instance.dsp.FRAME_STATUS, 0x544A, 0x8000, 0x9000
            instance.dsp.frame_word = initial
            def update(phone):
                phone.dsp.frame_word = changed
        for _ in range(4):
            assert load(instance, address, pc) == initial
        def observed(uc, *args, phone=instance, apply=update):
            apply(phone)
        instance.uc.hook_add(UC_HOOK_CODE, observed, begin=pc, end=pc)
        assert load(instance, address, pc) == changed
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('change', ['ticks', 'delay', 'offline'])
def test_earlier_opaque_observer_forces_fresh_request_device_permission(phones, change):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        cycle(instance)
        def observed(uc, *args, phone=instance):
            if change == 'ticks':
                phone.dsp.advance(7)
            elif change == 'delay':
                phone.dsp.snapshot_ticks = 9
            else:
                phone.dsp.offline = False
        instance.uc.hook_add(UC_HOOK_CODE, observed, begin=0x5444, end=0x5444)
        before = instance.snapshot_latch.fast_writes
        request(instance)
        assert instance.snapshot_latch.fast_writes == before
        if change == 'offline':
            assert instance.pending[0] == 'trap'
        else:
            assert instance.pending[0] == 'device_wait'
            assert instance.pending[1]['due'] == instance.dsp.ticks+instance.dsp.snapshot_ticks
    assert observable(fast) == observable(slow)


def test_older_optional_helper_keeps_memory_observers_before_cached_clock_reads(phones, monkeypatch):
    # Hide only the newest optional latch extension; scalar reads and native
    # committed polls remain available as they do with the preceding helper.
    monkeypatch.setattr(native_hooks.NativeHooks, 'request_latch_available', property(lambda _: False))
    slow, fast = phones(), phones()
    slow.dsp_read_cache.supported = False
    for instance in (slow, fast):
        assert instance.snapshot_latch.native is None
        instance.dsp.advance(1326*8)
        for _ in range(4):
            assert load(instance, instance.dsp.FRAME_T1, 0x56EC) == 1
        def observed(uc, *args, phone=instance):
            phone.dsp.advance(1326*8)
        instance.uc.hook_add(UC_HOOK_MEM_READ, observed,
            begin=instance.dsp.FRAME_T1, end=instance.dsp.FRAME_T1+1)
        assert load(instance, instance.dsp.FRAME_T1, 0x56EC) == 2
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('replaced', [False, True])
def test_canonical_lcd_keeps_clock_proof_but_replaced_writer_invalidates_before_it_runs(phones, replaced):
    slow, fast = phones(), phones()
    slow.dsp_read_cache.supported = False
    for instance in (slow, fast):
        instance.dsp.advance(1326*8)
        address, pc = instance.dsp.FRAME_T1, 0x56EC
        operands = prepare(instance, pc)
        for _ in range(4):
            assert load(instance, address, pc, operands) == 1
        if replaced:
            original = instance.lcd_bus.write
            def written(port, width, value, phone=instance, callback=original):
                callback(port, width, value)
                phone.dsp.advance(1326*8)
            instance.lcd_bus.write = written
        before = instance.dsp_read_cache.fast_reads
        with cpu_interval(instance):
            # Execute the original STRH to the actual LCD mapping. LCD owns
            # the width-preserving callback, not the DSP request transport.
            instance.cpu.set_reg(2, LCD_COMMAND_PORT-8)
            instance.cpu.set_reg(1, 1)
            instance.cpu.branch(0x5447)
            instance.cpu.run(1)
            rn, addend, rd = operands
            instance.cpu.set_reg(rn, address-addend)
            instance.cpu.branch(pc | 1)
            instance.cpu.run(1)
            assert instance.cpu.reg(rd) == (2 if replaced else 1)
        assert instance.pending is None and instance.lcd_bus.writes == 1
        if instance is fast:
            assert instance.dsp_read_cache.fast_reads == before+(0 if replaced else 1)
    assert observable(fast) == observable(slow)
    assert fast.lcd_bus.snapshot() == slow.lcd_bus.snapshot()
