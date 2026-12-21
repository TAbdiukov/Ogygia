"""Declared worker frame; complete ORIGINAL FT17 cycles and stores execute.

These are controlled native-loop/epoch proofs, not boot or filesystem evidence.
"""
from dataclasses import replace
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot756 import nor_poll_yield as poll
from ot756.flash import FACTORY_START, BASE, SECTOR_SIZE
from ot756.nor_byte_tail import COPY_BASE, COPY_RAW, COPY_SIZE, STACK_BASE, STACK_SIZE, ENTRY
from phoneemu.memory import MemoryRegion
from phoneemu.savestates import load_state, save_state
from test_ot756_flash import unlock, program
from test_ot756_frame_poll_yield import guest_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


def test_ft17_writable_witness_checks_each_complete_span():
    stack_base, sp, frame_size = poll.MAIN_STACK_BASE, 0x0314F000, 0x44
    regions = [
        MemoryRegion(0, 0x66C),
        MemoryRegion(0x2000, 0xD34),
        MemoryRegion(0x5000, 0x22),
        MemoryRegion(0x0314E000, 0x94C),
        MemoryRegion(sp, frame_size),
    ]
    assert poll._ram_covers_witness(regions, sp, frame_size, stack_base)
    for index, region in enumerate(regions):
        for change in ({'permissions': 'r'}, {'permissions': 'w'}, {'size': region.size - 1}):
            incomplete = list(regions)
            incomplete[index] = replace(region, **change)
            assert not poll._ram_covers_witness(incomplete, sp, frame_size, stack_base)

    # Adjacent writable descriptors may cover separate spans, but a frame
    # straddling their boundary still lacks a single containing descriptor.
    regions[3] = replace(regions[3], size=0x1000)
    assert not poll._ram_covers_witness(regions, sp - 0x10, frame_size, stack_base)


def busy(m, *, mode=1, data=0x83D1, factory=True):
    m.profile = replace(m.profile, virtual_epoch_policy='instruction-budget')
    m.memory.write_code(COPY_BASE, m.firmware.data[COPY_RAW:COPY_RAW+COPY_SIZE])
    for address, value in ((0x660,0x1A3C),(0x664,0x32),(0x668,0x40),(0x2D30,0x1DFC),
                           (0x1DFC+0x18,STACK_BASE),(0x1DFC+0x1C,STACK_SIZE),(STACK_BASE,ENTRY)):
        m.w32(address,value)
    sp = STACK_BASE+0x168
    m.write(sp,bytes(0x40))
    m.w32(sp+0x40,mode)
    m.write(0x5020,(10000).to_bytes(2,'little'))
    m.board.timers.write(0x0600D01C,2,0xA814)
    m.flash.read_only = False
    target = FACTORY_START if factory else BASE+49*SECTOR_SIZE
    unlock(m.flash,target)
    # Create a legal erased transaction target through the actual NOR model;
    # the original external sector need not initially contain writable1 bits.
    m.flash.write(target,2,0x20);m.flash.write(target,2,0xD0)
    m.flash.advance(20)
    if mode: program(m.flash,target,data)
    else:
        m.flash.write(target,2,0x20);m.flash.write(target,2,0xD0)
    for reg,value in ((0,0),(1,0x50),(2,1),(3,0),(4,data),(5,target),(6,mode),(7,0),
                      (10,STACK_BASE),(13,sp),(14,0x3C5BB)):
        m.cpu.set_reg(reg,value)
    assert m.flash.status==0 and m.flash.pending is not None
    m.cpu.branch(poll.FIRST|1)
    return m


def normalized(m):
    def visit(value):
        if type(value) is tuple:
            if len(value)==2 and value[0]=='service_writes':
                return ('service_writes','ACTUAL_DIAGNOSTIC')
            if len(value)==2 and value[0]=='last_entry':
                return ('last_entry','ACTUAL_CPU_WATERMARK')
            return tuple(visit(x) for x in value)
        return value
    return visit(guest_state(m))


@pytest.mark.parametrize('mode,data,length',[(1,0x83D1,36),(0,0x83D1,34),(1,0,29),(0,0,29)])
@pytest.mark.parametrize('factory',[False,True])
def test_native_complete_cycle_and_all_phases_same_full_state(controlled_library,tmp_path,monkeypatch,mode,data,length,factory):
    m=busy(controlled_library,mode=mode,data=data,factory=factory)
    source=tmp_path/'source.ppst';save_state(m,source)
    a,b=load_state(m,source),load_state(m,source)
    # Every possible phase is an actual budget remainder, not a fabricated
    # history or a host-simulated instruction/flag value.
    for phase in range(length):
        cycle=poll._HEAD+(() if data==0 else poll._PROGRAM if mode else poll._ERASE)+poll._FEED+(
            poll._PROGRAM_STATUS if mode else poll._ERASE_STATUS)+poll._TAIL
        q=length*4+(phase-cycle.index(a.cpu.reg(15)))%length
        before=b.instruction_entries
        # Direct CPU calls deliberately hold device time fixed. Each call is a
        # fresh real native orbit proof; separate tests check normal epoch time.
        a._frame_poll_run=(q,a.instruction_entries)
        b._frame_poll_run=(q,b.instruction_entries)
        try:
            with monkeypatch.context() as patch:
                patch.setattr(poll.BusyPollWitness,'observe',lambda *args:False)
                a.cpu.run(q)
            b.cpu.run(q)
        finally:a._frame_poll_run=b._frame_poll_run=None
        assert normalized(a)==normalized(b)
        assert b.cpu.reg(15)==cycle[phase]
        assert b.instruction_entries-before>=length
        omitted=a.instruction_entries-b.instruction_entries
        assert omitted>0 and omitted%length==0
        assert a.board.timers.service_writes-b.board.timers.service_writes==omitted//length
        assert b.flash_execute._poll_witness.samples=={}
        assert not b.flash_execute._poll_witness.active


@pytest.mark.parametrize('mode,data',[(1,0x83D1),(0,0x83D1),(1,0),(0,0)])
@pytest.mark.parametrize('factory',[False,True])
def test_one_normal_epoch_preserves_complete_guest_values(controlled_library,tmp_path,monkeypatch,mode,data,factory):
    m=busy(controlled_library,mode=mode,data=data,factory=factory)
    source=tmp_path/'source.ppst';save_state(m,source)
    a,b=load_state(m,source),load_state(m,source)
    with monkeypatch.context() as patch:
        patch.setattr(poll.BusyPollWitness,'observe',lambda *args:False)
        a.run(1,quantum=1000,device_ticks=1)
    b.run(1,quantum=1000,device_ticks=1)
    assert normalized(a)==normalized(b)
    assert a.board.card_channel_transport.last_entry==a.instruction_entries
    assert b.board.card_channel_transport.last_entry==b.instruction_entries
    assert a.board.timers.elapsed_ticks==b.board.timers.elapsed_ticks==1
    assert a.instruction_entries>b.instruction_entries
    path=tmp_path/'after.ppst';save_state(b,path)
    c=load_state(b,path)
    assert guest_state(b)==guest_state(c)


@pytest.mark.parametrize('quantum',[1,2,28,29,34,35,36,37,63])
def test_never_skips_without_one_actual_current_run_cycle(controlled_library,tmp_path,monkeypatch,quantum):
    m=busy(controlled_library)
    path=tmp_path/'source.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    with monkeypatch.context() as patch:
        patch.setattr(poll.BusyPollWitness,'observe',lambda *args:False)
        a.run(1,quantum=quantum,device_ticks=1)
    b.run(1,quantum=quantum,device_ticks=1)
    assert guest_state(a)==guest_state(b)
    assert a.instruction_entries==b.instruction_entries


def test_samples_only_the_phase_that_can_end_the_budget(controlled_library, monkeypatch):
    m = busy(controlled_library)
    original = poll.BusyPollWitness.observe
    sampled = set()

    def observe(self, view, address, width):
        closed = original(self, view, address, width)
        sampled.update(self.samples)
        return closed

    monkeypatch.setattr(poll.BusyPollWitness, 'observe', observe)
    m.run(1, quantum=144, device_ticks=1)
    assert sampled == {poll.FIRST}
    assert m.cpu.reg(15) == poll.FIRST
    assert m.flash.pending is not None


def test_legacy_path_does_not_call_busy_cycle_witness(controlled_library, monkeypatch):
    m = busy(controlled_library, factory=False)
    m.profile = replace(m.profile, virtual_epoch_policy='legacy-yields')

    def unexpected(*_args):
        pytest.fail('legacy-yields called the busy-cycle witness')

    monkeypatch.setattr(poll.BusyPollWitness, 'observe', unexpected)
    start = m.instruction_entries
    m.run(1, quantum=144, device_ticks=1)
    assert m.instruction_entries - start == 144
    assert m.cpu.reg(15) == poll.FIRST
    assert m.flash.pending is not None


def test_replaced_byte_comparator_keeps_the_ordinary_live_read(controlled_library, monkeypatch):
    m = busy(controlled_library)
    witness = m.flash_execute._poll_witness

    def foreign(*_args):
        pytest.fail('FT17 witness called a replacement RAM comparator')

    monkeypatch.setattr(m.memory, '_compare_bytes', foreign)
    start = m.instruction_entries
    m._frame_poll_run = (144, start)
    try:
        assert not witness.observe(m.flash_execute, poll.FIRST, 2)
        assert witness.samples[poll.FIRST][0] == start
    finally:
        m._frame_poll_run = None


@pytest.mark.parametrize('change',['legacy','code','pool','tcb','stack','r10','r2','kind','suspended',
    'ready','irq','peer','machine-read','device-read','device-write','board-read','board-write',
    'timer-write','irq-read','flash-read','class-board-write', 'uart-instance', 'uart-class',
    'uart-foreign', 'dispatch-function', 'dispatch-constant', 'dispatch-membership', 'dispatch-nested',
    'permission-accessor', 'irq-read-predicate'])
def test_unproven_context_keeps_native_execution(controlled_library,monkeypatch,change):
    m=busy(controlled_library)
    called=[]
    def foreign(*args):called.append(args);raise AssertionError('foreign callback must not be called by predicate')
    original=poll.BusyPollWitness.observe
    start=m.instruction_entries;checked=[]
    def observe(self,view,address,width):
        # Change precisely the otherwise-eligible phase AFTER one actual
        # complete original orbit, not a trivially empty first-use witness.
        if address==poll.FIRST and m.instruction_entries-start==36:
            assert self.samples[address][0]==start and m.board.timers.service_writes==2
            if change=='legacy':m.profile=replace(m.profile,virtual_epoch_policy='legacy-yields')
            elif change=='code':m.memory.write_code(COPY_BASE,b'\0\0')
            elif change=='pool':m.w32(0x664,0x31)
            elif change=='tcb':m.w32(0x2D30,0x1B7C)
            elif change=='stack':m.w32(0x1DFC+0x1C,STACK_SIZE+4)
            elif change=='r10':m.cpu.set_reg(10,STACK_BASE+4)
            elif change=='r2':m.cpu.set_reg(2,0)
            elif change=='kind':m.flash.pending['kind']='erase'
            elif change=='suspended':m.flash.pending['suspended']=True
            elif change=='ready':m.flash.status=0x80;m.flash.pending=None
            elif change=='irq':m.board.interrupts.mask&=~2;m.board.interrupts.causes|=2
            elif change=='peer':m.board.card_channel_transport.tx_started=True
            elif change=='uart-instance':monkeypatch.setattr(m.board.uart,'handles',foreign)
            elif change=='uart-class':monkeypatch.setattr(type(m.board.uart),'handles',staticmethod(foreign))
            elif change=='uart-foreign':
                class Foreign:
                    def handles(self,address):return foreign(address)
                monkeypatch.setattr(m.board,'uart',Foreign())
            elif change=='dispatch-function':monkeypatch.setattr(poll._board.card_pin_mode,'owns_site',foreign)
            elif change=='dispatch-constant':monkeypatch.setattr(poll._board.card_pin_mode,'ADDRESS',0x0600D01C)
            elif change=='dispatch-membership':monkeypatch.setitem(poll._board.WRITE_ONLY_PIN_SITES,0x0600D01C,{})
            elif change=='dispatch-nested':
                sites=next(iter(poll._board.WRITE_ONLY_PIN_SITES.values()))
                monkeypatch.setitem(sites,next(iter(sites)),999)
            elif change=='permission-accessor':
                class ForeignPermissions(str):
                    def __contains__(self,value):called.append(value);return super().__contains__(value)
                region=next(r for r in m.memory.descriptors if r.base<=COPY_BASE<r.base+r.size)
                changed=replace(region,permissions=ForeignPermissions(region.permissions))
                monkeypatch.setattr(m.memory,'descriptors',[changed if r is region else r for r in m.memory.descriptors])
                called.clear()  # Construction itself may validate permission letters.
            elif change=='irq-read-predicate':monkeypatch.setattr(poll._board.ui_leaf_type,'handles',foreign)
            else:
                owner,name={'machine-read':(m,'read'),'device-read':(m,'device_read'),
                    'device-write':(m,'device_write'),'board-read':(m.board,'read'),
                    'board-write':(m.board,'write'),'timer-write':(m.board.timers,'write'),
                    'irq-read':(m.board.interrupts,'read'),'flash-read':(m.flash,'read'),
                    'class-board-write':(type(m.board),'write')}[change]
                monkeypatch.setattr(owner,name,foreign)
            def timers():return deepcopy({k:v for k,v in vars(m.board.timers).items()if k not in('_machine','trace')})
            before=m.cpu.snapshot(),m.flash.snapshot(),timers()
            checked.append(original(self,view,address,width))
            assert (m.cpu.snapshot(),m.flash.snapshot(),timers())==before
            m.uc.emu_stop()
            return False
        return original(self,view,address,width)
    monkeypatch.setattr(poll.BusyPollWitness,'observe',observe)
    m._frame_poll_run=(144,start)
    try:
        m.cpu.run(144)
        assert checked==[False]
        assert not called
    finally:m._frame_poll_run=None


def test_save_load_resets_witness_and_native_ready_exit(controlled_library,tmp_path):
    m=busy(controlled_library)
    m.run(1,quantum=1000,device_ticks=1)
    assert m.flash.pending is not None and not m.flash_execute._poll_witness.active
    path=tmp_path/'busy.ppst';save_state(m,path)
    n=load_state(m,path)
    assert n.flash_execute._poll_witness is not m.flash_execute._poll_witness
    assert n.flash_execute._poll_witness.samples=={}
    assert normalized(m)==normalized(n)
    for _ in range(2):
        m.run(1,quantum=1000,device_ticks=1);n.run(1,quantum=1000,device_ticks=1)
        assert guest_state(m)==guest_state(n)
    assert m.flash.pending is None and m.flash.status==0x80
    # This controlled frame does not invent a complete writer caller/IRQ gate;
    # stop at its real ready-exit branch before the unrelated outer unwind.
    def ready(uc,address,width,data):
        owner=m if uc is m.uc else n
        owner.pending=('stop','CONTROLLED_READY_EXIT');uc.emu_stop()
    hooks=[owner.uc.hook_add(UC_HOOK_CODE,ready,begin=poll.END,end=poll.END)for owner in(m,n)]
    try:
        for owner in(m,n):assert owner.run(1,quantum=1000,device_ticks=1)=='CONTROLLED_READY_EXIT'
        assert guest_state(m)==guest_state(n)
        assert m.cpu.reg(15)==n.cpu.reg(15)==poll.END
    finally:
        for owner,hook in zip((m,n),hooks):owner.uc.hook_del(hook)


def test_unexpected_native_pc_and_exception_clear_host_witness(controlled_library,monkeypatch):
    m=busy(controlled_library)
    seen=[]
    def stop(uc,address,width,data):
        if address==0x3C6D4:
            seen.append(m.flash_execute._poll_witness.active)
            raise RuntimeError('observer error')
    hook=m.uc.hook_add(UC_HOOK_CODE,stop)
    with pytest.raises(RuntimeError,match='observer error'):m.run(1,quantum=144,device_ticks=1)
    assert seen==[True] and not m.flash_execute._poll_witness.active
    assert not m.flash_execute._poll_witness.samples
    m.uc.hook_del(hook)


def test_preparation_failure_preserves_first_error_without_a_second_restore(controlled_library,monkeypatch):
    view=controlled_library.flash_execute
    failure=RuntimeError('original preparation failure');calls=[]
    def fail():calls.append(1);raise failure
    monkeypatch.setattr(view,'restore',fail)
    view._poll_witness.active=True
    with pytest.raises(RuntimeError)as caught:view.run_cpu(1)
    assert caught.value is failure and calls==[1]
    assert not view._poll_witness.active and not view._poll_witness.samples


def test_irq_arbitration_precedes_busy_cycle_observation(controlled_library,monkeypatch):
    m=busy(controlled_library);observed=[]
    monkeypatch.setattr(poll.BusyPollWitness,'observe',lambda *args:observed.append(args))
    m.board.interrupts.causes=2;m.board.interrupts.mask&=~2
    start=m.instruction_entries;m._frame_poll_run=(144,start)
    try:m.cpu.run(144)
    finally:m._frame_poll_run=None
    assert m.pending==('irq',None)and m.instruction_entries==start
    assert m.cpu.reg(15)==poll.FIRST and not observed
