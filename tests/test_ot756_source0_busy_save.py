"""Controlled original busy-loop retirement, including typed callback tails."""
from collections import deque
from copy import deepcopy
from hashlib import sha256
import json
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import source0_timer, state
from phoneemu.savestates import CPU_FIELDS, StateGraph, adapter_for, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_source0_poll_yield import fixed_point as ordinary_fixed_point
from test_ot756_source0_timer import seed_due, POLL, STATUS




@pytest.fixture(params=('queued25','deadline18'))
def timer(controlled_library,request):
    if request.param=='queued25':return seed_due(controlled_library)
    from test_ot756_deadline18_active import due
    return due(controlled_library)


def fixed_point(m,lr=None):
    if m.board.source0_timer.kind=='queued25':return ordinary_fixed_point(m,lr)
    # The original17540 collector must really commit its disable pair before
    # deadline ACK. CPU-only work keeps the declared due epoch unchanged.
    from unicorn import UC_HOOK_CODE
    from test_ot756_deadline18_active import original_entry,protocol_final_poll
    original_entry(m)
    target=0x16D0A
    def stop(uc,address,width,data):uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=target,end=target)
    try:
        for _ in range(20):
            m.pending=None;m.cpu.run(1000)
            if m.cpu.reg(15)==target:break
            assert m.pending is not None and m.pending[0]=='rom_hle'
            assert m._finish_run_pending() is None
        else:pytest.fail('Original deadline collector did not reach its native boundary')
    finally:m.uc.hook_del(hook)
    assert m.board.deadline_timer.history[-1]['gate']==0
    protocol_final_poll(m)
    m.board.interrupts.mask|=3
    if lr is not None:m.cpu.set_reg(14,lr)
    m.cpu.run(3)
    assert m.board.source0_timer.phase=='ack-pending' and m.cpu.reg(15)==POLL
    return m


def exact_state(m):
    graph=StateGraph(adapter_for(m));captured=graph.capture(m)
    return (export_context(m.cpu.save(),m.cpu),{name:getattr(m.cpu,name)for name in CPU_FIELDS},
        captured,{name:sha256(data).hexdigest()for name,data in graph.blobs.items()},
        tuple((r.base,r.size,sha256(m.read(r.base,r.size)).hexdigest())for r in m.memory.descriptors))


def originals(m):
    c=m.board.source0_timer
    return deepcopy((c.receipt,c.history,m.board.queued_timer.history,m.board.deadline_timer.history))




@pytest.mark.parametrize('ready',(False,True))
@pytest.mark.parametrize('cycles',(1,3))
@pytest.mark.parametrize('lr',(None,0x03CD1FA5))
def test_actual_completed_cycles_save_load_resume_exact_architecture_and_every_guest_blob(
        timer,tmp_path,monkeypatch,ready,cycles,lr):
    m=fixed_point(timer,lr);c=m.board.source0_timer
    if cycles>1:m.cpu.run(3*(cycles-1))
    if ready:
        with monkeypatch.context() as patch:
            patch.setattr(type(c),'poll_yield_boundary',lambda *args:False)
            assert m.run(1,quantum=3)=='budget_exhausted'
    assert c.phase==('ack-ready'if ready else'ack-pending')
    assert m.last_instruction==(POLL+4,2) and m.cpu.reg(15)==POLL
    assert list(m.recent_instructions)[-3:]==[
        dict(address=pc,width=2,state='Thumb')for pc in(POLL,POLL+2,POLL+4)]
    before=exact_state(m);prior=originals(m)
    c.validate_state()
    path=tmp_path/'completed-native-busy-loop.ppst';save_state(m,path)
    assert exact_state(m)==before
    replacement=load_state(m,path)
    try:
        assert replacement is not m and exact_state(replacement)==before
        assert originals(replacement)==prior
        if not ready:
            # Direct CPU work retires six actual instructions without an epoch.
            for owner in(m,replacement):owner.cpu.run(6)
            assert exact_state(m)==exact_state(replacement)
            assert originals(m)==originals(replacement)==prior
            for owner in(m,replacement):assert owner.run(1,quantum=3)=='budget_exhausted'
            assert exact_state(m)==exact_state(replacement)
            assert originals(m)==originals(replacement)==prior
        for owner in(m,replacement):owner.cpu.run(3)
        assert exact_state(m)==exact_state(replacement)
        assert m.board.source0_timer.phase=='idle',(m.context(),m.pending,m.cpu.last_stop_reason)
        assert m.board.source0_timer.receipt['value']==0x8000
        assert m.board.source0_timer.history[-1]['status_final']==0x8000
        end=tmp_path/'after-original-final-poll.ppst';save_state(replacement,end)
        final=load_state(replacement,end)
        try:assert exact_state(final)==exact_state(replacement)
        finally:state.dispose(final)
    finally:state.dispose(replacement)


@pytest.mark.parametrize('change',('negative','zero','carry','r0','lr','last-instruction','recent',
    'code','receipt-one','receipt-ready','generation','tcb','sp','frame','busy','shadow'))
def test_forged_or_nonbusy_cycle_archives_reject_without_changing_original(timer,tmp_path,change):
    m=fixed_point(timer);c=m.board.source0_timer
    if change in('negative','zero','carry'):
        m.uc.reg_write(UC_ARM_REG_CPSR,m.cpu.cpsr|dict(negative=0x80000000,zero=0x40000000,carry=0x20000000)[change])
    elif change=='r0':m.cpu.set_reg(0,c._status_word())
    elif change=='lr':m.cpu.set_reg(14,0x16BEF)
    elif change=='last-instruction':m.last_instruction=(POLL,2)
    elif change=='recent':m.recent_instructions[-2]['address']=POLL
    elif change=='code':m.memory.write_code(POLL+2,b'\0\0')
    elif change=='receipt-one':c.receipt['value']=1
    elif change=='receipt-ready':c.receipt['value']=0x8000
    elif change=='generation':c.receipt['generation']+=1
    elif change=='tcb':m.w32(0x2D30,0)
    elif change=='sp':m.cpu.set_reg(13,m.cpu.reg(13)+4)
    elif change=='frame':m.w32(m.cpu.reg(13)+12,0x218)
    elif change=='busy':m.write(0x03166ADC,b'\1')
    else:m.write(0x03166B1C,(c._status_word()^12).to_bytes(2,'little'))
    before=exact_state(m)
    with pytest.raises(ValueError):c.validate_state()
    path=tmp_path/f'INVALID-completed-busy-{change}.ppst';save_state(m,path)
    with pytest.raises(ValueError):load_state(m,path)
    assert exact_state(m)==before


def test_real_unretired_ldrh_hook_is_still_rejected(timer,tmp_path):
    m=fixed_point(timer);c=m.board.source0_timer
    from unicorn import UC_HOOK_MEM_READ
    def stop_before_ldrh(uc,kind,address,width,value,data):uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_MEM_READ,stop_before_ldrh,begin=STATUS,end=STATUS)
    try:m.cpu.run(1)
    finally:m.uc.hook_del(hook)
    assert m.last_instruction==(POLL,2)
    before=exact_state(m)
    with pytest.raises(ValueError):c.validate_state()
    path=tmp_path/'INVALID-native-ldrh-hook-stop.ppst';save_state(m,path)
    with pytest.raises(ValueError):load_state(m,path)
    assert exact_state(m)==before


@pytest.mark.parametrize('change',('r0','flags'))
def test_archive_cpu_corruption_cannot_claim_prior_native_cycle(timer,tmp_path,change):
    m=fixed_point(timer);valid=tmp_path/'valid.ppst';save_state(m,valid)
    with zipfile.ZipFile(valid)as z:contents={name:z.read(name)for name in z.namelist()}
    manifest=json.loads(contents['manifest.json'])
    if change=='r0':manifest['cpu']['shared'][0]^=1
    else:manifest['cpu']['cpsr']|=0x40000000
    contents['manifest.json']=json.dumps(manifest).encode()
    invalid=tmp_path/f'INVALID-forged-cpu-{change}.ppst'
    with zipfile.ZipFile(invalid,'w',compression=zipfile.ZIP_DEFLATED)as z:
        for name,data in contents.items():z.writestr(name,data)
    before=exact_state(m)
    with pytest.raises(ValueError):load_state(m,invalid)
    assert exact_state(m)==before


@pytest.mark.parametrize('change',('lr','receipt-lr','frame','receipt-generation','receipt-future',
    'unretired','ready','mailbox-publication'))
def test_opaque_cycle_archive_requires_current_typed_service_and_real_retirement(timer,tmp_path,change):
    m=fixed_point(timer,0x03CD1FA5);c=m.board.source0_timer
    assert m.board.dsp_mailbox.owns_source0_tail(POLL,m.cpu.reg(13))
    if change=='lr':m.cpu.set_reg(14,0x03CD1FA7)
    elif change=='receipt-lr':c.receipt['lr']=0x03CD1FA7
    elif change=='frame':m.w32(m.cpu.reg(13)+12,0x218)
    elif change=='receipt-generation':c.receipt['generation']+=1
    elif change=='receipt-future':c.receipt['ticks']=c.last_ticks+1
    elif change=='unretired':m.last_instruction=(POLL,2)
    elif change=='ready':c.receipt['value']=0x8000
    else:m.board.dsp_mailbox.published+=1
    before=exact_state(m)
    # Publication is independent of a timer tail's scalar read permission;
    # its forged history is rejected by the complete archive's mailbox join.
    if change!='mailbox-publication':
        with pytest.raises(ValueError):c.validate_state()
    path=tmp_path/f'INVALID-opaque-busy-{change}.ppst';save_state(m,path)
    with pytest.raises(ValueError):load_state(m,path)
    assert exact_state(m)==before
