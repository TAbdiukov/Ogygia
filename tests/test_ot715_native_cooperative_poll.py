"""Native DSP waits stop after the original load without changing board semantics."""
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_READ_AFTER
from unicorn.arm_const import UC_ARM_REG_CPSR
from unicorn.unicorn_py3 import unicorn as binding

from ot715 import state
from ot715.machine import OT715Machine
from ot715.poll_cache import PollReadCache
from ot715.profile import OT715Profile
from phoneemu import native_hooks
from phoneemu.savestates import load_state, save_state
from test_ot715_dsp_read_cache import Trace


@pytest.fixture(scope='module')
def firmware():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the original external OT715 image')
    if not native_hooks.NativeHooks('auto').committed_poll_available:
        pytest.skip('optional native committed-poll extension is unavailable')
    return Path(filename)


@pytest.fixture
def phones(firmware,tmp_path,monkeypatch):
    instances,observers,seen = [],{},{}
    current = [None]
    original = native_hooks.NativeHooks.pending_code_hook
    def pending(helper,uc,callback):
        owner = getattr(callback,'__self__',None)
        observer = current[0]
        if isinstance(owner,PollReadCache) and observer is not None:
            box = {}
            def earlier(engine,address,size,data):
                if address == PollReadCache.PC+2:
                    box['gate'].disarm()
                    seen[owner.machine] += 1
                    observer(owner.machine,engine)
            box['gate'] = original(helper,uc,earlier)
            observers[owner.machine] = box['gate']
            seen[owner.machine] = 0
        return original(helper,uc,callback)
    monkeypatch.setattr(native_hooks.NativeHooks,'pending_code_hook',pending)
    def create(native=True,categories=(),observer=None,backend='native',trace_type=Trace):
        current[0] = observer
        try:
            instance = OT715Machine(firmware,native_hooks=backend,
                profile=OT715Profile(auto_power_on=False),trace=trace_type(categories),
                fresh_nvram=True,output_dir=tmp_path/str(len(instances)),
                audio_config={'enabled':False})
        finally:
            current[0] = None
        instances.append(instance)
        instance.poll_reads.native_wait_enabled = native
        # Include the original request STRH, poll and literal pool. These are
        # runtime copies of external firmware, not replacement instructions.
        start,end,delta = 0x5400,0x5700,0x507188
        instance.memory.write_code(start,instance.firmware.data[start+delta:end+delta])
        assert instance.read(PollReadCache.PC,len(PollReadCache.CODE)) == PollReadCache.CODE
        return instance
    create.observers,create.seen = observers,seen
    yield create
    for instance in reversed(instances):
        state.dispose(instance)


def observable(instance):
    return (instance.cpu.snapshot(),instance.time,instance.dsp.snapshot(),
        instance.devices.snapshot(),dict(instance.devices.polls),instance.irq.snapshot(),
        instance.timers.snapshot(),instance.pending,instance.trace.events)


def request(instance):
    instance.device_write(instance.devices,instance.dsp.FRAME_REQUEST,2,1)


def poll(instance,*,cooperative=True,instructions=100,pc=PollReadCache.PC,base=None):
    instance.pending = None
    instance.poll_reads.begin_slice(cooperative=cooperative)
    instance.cpu.set_reg(3,PollReadCache.ADDRESS-8 if base is None else base)
    instance.cpu.branch(pc | 1)
    instance._run_cpu(instructions)


def expected_wait(instance):
    return ('device_wait',dict(source='dsp_snapshot',pc=0x544C,poll_pc=0x544A,
        due=instance.dsp.frame_due,remaining_ticks=instance.dsp.frame_due-instance.dsp.ticks))


def test_original_load_commits_once_at_identical_successor_and_never_advances_board(phones):
    slow,fast = phones(False),phones(True)
    for instance in (slow,fast):
        request(instance)
        for _ in range(12):
            poll(instance)
            assert instance.pending == expected_wait(instance)
            assert instance.cpu.reg(15) == 0x544C and instance.cpu.reg(1) == 0
            assert instance.cpu.reg(5) == 0  # The original LSRS has not run.
        assert instance.devices.reads == instance.poll_reads.cooperative_yields == 12
        assert instance.time == instance.dsp.ticks == 0
        assert instance.dsp.frame_requested and instance.dsp.frame_due == 1
    assert observable(fast) == observable(slow)
    assert fast.poll_reads.native_reads > 0 and slow.poll_reads.native_reads == 0


def test_original_request_store_can_prime_its_first_poll_inside_the_same_cpu_slice(phones):
    slow,fast = phones(False),phones(True)
    for instance in (slow,fast):
        instance.poll_reads.begin_slice(cooperative=True)
        instance.cpu.branch(0x5441)  # Original LDR/MOV/ADD/STRH/LDR/LDRH.
        instance._run_cpu(100)
        assert instance.pending == expected_wait(instance)
        assert instance.cpu.reg(15) == 0x544C and instance.cpu.reg(1) == 0
        assert instance.devices.reads == instance.devices.writes == 1
        assert [row['operation'] for row in instance.devices.recent] == ['write','read']
    assert observable(fast) == observable(slow)
    assert fast.poll_reads.native_reads == 1


@pytest.mark.parametrize('seed',[4095,65535])
def test_poll_warning_and_blocker_boundaries_keep_original_diagnostics_and_cpu(phones,seed):
    slow,fast = phones(False,('poll',)),phones(True,('poll',))
    for instance in (slow,fast):
        request(instance)
        instance.devices.reads = seed
        instance.devices.polls[(0x544A,PollReadCache.ADDRESS,2)] = (0,seed)
        poll(instance)
        assert instance.devices.reads == seed+1
        if seed == 4095:
            assert instance.pending == expected_wait(instance)
            warnings = [fields['repeat'] for category,event,fields in instance.trace.events
                        if category == 'poll' and event == 'repeated_read']
            assert warnings == [4096]
        else:
            assert instance.pending[0] == 'trap' and 'polling blocker' in instance.pending[1]
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('change',['code','base','pc','already-due','no-deadline',
    'not-requested','nonzero','deterministic','host-disabled','replay','mmio-trace','irq-trace'])
def test_unproved_or_disabled_context_retains_the_existing_python_path(phones,change):
    categories = ('mmio',) if change == 'mmio-trace' else ('irq',) if change == 'irq-trace' else ()
    slow,fast = phones(False,categories),phones(True,categories)
    for instance in (slow,fast):
        request(instance)
        pc,base = PollReadCache.PC,None
        cooperative = change != 'deterministic'
        if change == 'code':
            instance.memory.write_code(0x544E,bytes.fromhex('fcd1'))
        elif change == 'base':
            base = instance.dsp.FRAME_REQUEST-8
        elif change == 'pc':
            instance.memory.write_code(0x554A,PollReadCache.CODE)
            pc = 0x554A
        elif change == 'already-due':
            instance.dsp.frame_due = instance.dsp.ticks
        elif change == 'no-deadline':
            instance.dsp.frame_due = None
        elif change == 'not-requested':
            instance.dsp.frame_requested = False
        elif change == 'nonzero':
            instance.dsp.frame_word = 0x8000
        elif change == 'host-disabled':
            instance.configure_host({'native_poll_cache':False})
        elif change == 'replay':
            instance.irq_boundary.replaying = True
        try:
            poll(instance,cooperative=cooperative,instructions=3,pc=pc,base=base)
        finally:
            instance.irq_boundary.replaying = False
    assert observable(fast) == observable(slow)
    assert fast.poll_reads.native_reads == 0


@pytest.mark.parametrize('change',['ticks','due','status','request','pending','cpsr','base',
                                  'result','code','snapshot','journal-drain'])
def test_earlier_pending_observer_retains_full_fallback_guards_and_valid_load_history(phones,change):
    def observer(instance,uc):
        if change == 'ticks':
            instance.dsp.ticks += 1
        elif change == 'due':
            instance.dsp.frame_due += 1
        elif change == 'status':
            instance.dsp.frame_word = 0x8000
        elif change == 'request':
            instance.dsp.frame_requested = False
        elif change == 'pending':
            instance.pending = ('stop','earlier-observer')
        elif change == 'cpsr':
            uc.reg_write(UC_ARM_REG_CPSR,instance.cpu.cpsr ^ 0x40000000)
        elif change == 'base':
            instance.cpu.set_reg(3,instance.cpu.reg(3)+2)
        elif change == 'result':
            instance.cpu.set_reg(1,1)
        elif change == 'code':
            instance.memory.write_code(0x544E,bytes.fromhex('fcd1'))
        elif change == 'snapshot':
            instance.poll_reads.snapshot()
        else:
            instance.devices.snapshot()  # Publish the shared journal without revoking its proof.
    slow,fast = phones(False,observer=observer),phones(True,observer=observer)
    for instance in (slow,fast):
        request(instance)
        phones.observers[instance].arm()
        poll(instance,instructions=2)
        assert phones.seen[instance] == 1
        assert instance.devices.reads == 1
        assert instance.devices.last_access['value'] == 0
        if change == 'journal-drain':
            assert instance.pending == expected_wait(instance)
        elif change == 'pending':
            assert instance.pending == ('stop','earlier-observer')
        else:
            assert instance.pending is None
    assert observable(fast) == observable(slow)
    # The opaque group member also runs at the load boundary (its body only
    # mutates at the successor). Future native reads are conservatively off.
    # Separate READ_AFTER cases below exercise an already accepted native load.
    assert fast.poll_reads.native_reads == 0


def test_python_only_backend_keeps_the_existing_committed_wait_without_native_extension(phones):
    instance = phones(backend='python')
    assert instance.poll_reads._native_wait is None
    request(instance)
    poll(instance)
    assert instance.pending == expected_wait(instance)
    assert instance.cpu.reg(15) == 0x544C and instance.devices.reads == 1
    assert instance.poll_reads.native_reads == 0


@pytest.mark.parametrize('change', ['ticks', 'due', 'status', 'request'])
def test_real_after_load_observer_keeps_the_original_rejected_wait_successor(phones, change):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        request(instance)
        seen = []
        def observed(uc, access, address, size, value, data, phone=instance):
            seen.append((address, value))
            if change == 'ticks':
                phone.dsp.ticks += 1
            elif change == 'due':
                phone.dsp.frame_due += 1
            elif change == 'status':
                phone.dsp.frame_word = 0x8000
            else:
                phone.dsp.frame_requested = False
        # Unicorn's Python hook table omits its native READ_AFTER observer.
        # Use the documented C signature with the ordinary callback barrier.
        helper = instance.cpu.native_hooks
        @binding.uccallback(instance.uc, binding.HOOK_MEM_ACCESS_CFUNC)
        def after_read(uc, access, address, width, value, data, callback=observed):
            helper._python_callback('observer', callback,
                uc, access, address, width, value, data)
        helper._register(instance.uc, UC_HOOK_MEM_READ_AFTER, after_read, None,
            (after_read,), begin=PollReadCache.ADDRESS, end=PollReadCache.ADDRESS+1)
        poll(instance, instructions=2)
        assert seen == [(PollReadCache.ADDRESS, 0)]
        assert instance.pending is None
        assert instance.cpu.reg(15) == 0x544E  # Rejected wait executes LSRS.
        assert instance.devices.reads == 1
    assert observable(fast) == observable(slow)
    assert fast.poll_reads.native_reads == 1


def test_opaque_memory_observer_revokes_the_deterministic_zero_read_batch(phones):
    slow, fast = phones(), phones()
    slow.poll_reads.enabled = False
    for instance in (slow, fast):
        request(instance)
        seen = []
        def observed(uc, access, address, size, value, data, phone=instance):
            seen.append(address)
            if len(seen) == 5:
                phone.dsp.frame_word = 0x8000
        instance.uc.hook_add(UC_HOOK_MEM_READ, observed,
            begin=PollReadCache.ADDRESS, end=PollReadCache.ADDRESS+1)
        poll(instance, cooperative=False, instructions=15)
        assert len(seen) == 5
        assert instance.cpu.reg(1) == 0x8000
        assert instance.cpu.reg(15) == 0x5450
        assert instance.devices.reads == 5
        assert instance.pending is None
    assert observable(fast) == observable(slow)


def test_immediate_trace_without_latch_still_revokes_future_native_zero_on_observation(phones):
    class ImmediateTrace(Trace):
        pass  # No class-local passive-event promise.
    slow, fast = phones(False, trace_type=ImmediateTrace), phones(True, trace_type=ImmediateTrace)
    for instance in (slow, fast):
        assert instance.snapshot_latch.native is None
        request(instance)
        def observed(uc, access, address, size, value, data, phone=instance):
            phone.dsp.frame_word = 0x8000
        instance.uc.hook_add(UC_HOOK_MEM_READ, observed,
            begin=PollReadCache.ADDRESS, end=PollReadCache.ADDRESS+1)
        poll(instance, instructions=2)
        assert instance.cpu.reg(1) == 0x8000
        assert instance.cpu.reg(15) == 0x544E
        assert instance.pending is None
    assert observable(fast) == observable(slow)


def test_actual_save_load_discards_native_epochs_and_rebuilds_fresh_wait_authorization(phones,tmp_path):
    instance = phones()
    request(instance)
    poll(instance)
    assert instance.poll_reads.native_reads == 1
    path = tmp_path/'native-committed-poll.ppst'
    save_state(instance,path)
    clone = load_state(instance,path)
    try:
        assert clone.poll_reads is not instance.poll_reads
        assert clone.poll_reads._native_proof is None and clone.poll_reads._waiting is None
        assert clone.poll_reads._native_wait.read_proof is None
        assert clone.poll_reads.native_reads == clone.poll_reads.cooperative_yields == 0
        for phone in (instance,clone):
            poll(phone)
        assert observable(clone) == observable(instance)
        assert clone.poll_reads.native_reads == 1 and clone.dsp.frame_due == 1
    finally:
        state.dispose(clone)
