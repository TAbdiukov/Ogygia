"""Native035E row producer and dispatcher under controlled task/mode inputs.

The retained protocols retire initial configuration, three TXs and two RXs.
Original active-mode4 B27DBE/B27D1E/B2BEF6 then constructs every new packet.
Entries between fragments and IRQ frames are controlled, not boot/scheduling.
No new response, timer completion, GUI callback or packet bytes are supplied.
"""
from copy import deepcopy

import pytest

from ot756 import mailbox_selector_gate as gate
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_channel_config import channel,rmw  # noqa:F401
from test_ot756_dsp_mailbox_third_transaction import (third_enqueue,service as service_third,
    finish as finish_third,task_entry,irq_entry,old_records,assert_old_records,STACK,SIZE,TCB,END,RING,META)
from test_ot756_dsp_mailbox_second_transaction import protected
from test_ot756_dsp_mailbox_rx import advance
from test_ot756_flash_execute import until

S,STATE=0x0314C0E0,0x031639A8
READ,WRITE,POST,RETURN=0x03B725EE,0x03B725F6,0x03B725F8,0x03B27D58
CONTROL,SEQUENCE,COUNTDOWN,FLAG=0x06004008,0x03167ACC,0x03166AE0,0x03166B22


def prefix(m):
    for i in range(9):rmw(m,i)  # Retired existing configuration, no new fields.
    m,prior=third_enqueue(m);service_third(m);finish_third(m,prior)
    until(m,0x214,budget=30,quantum=1000)
    assert (m.board.dsp_mailbox.ready_serviced,m.board.dsp_mailbox.rx_serviced)==(3,2)
    return m


def enqueue(m,*,s=S,index=0,boundary=WRITE):
    prior=old_records(m);box=m.board.dsp_mailbox;generation=box.ready_generation+1
    m.write(0x2D35,b'\0')  # Separate ordinary-task entry, not an IRQ return.
    # These outer mode inputs choose the original already-active branch and
    # native ROM row selector. The producer, shadows and packet are not seeded.
    m.write(STATE+0x2B,b'\1');m.write(STATE+0x2E,b'\1');m.w32(STATE+4,index)
    task_entry(m,0x03B27DBE,((0,4),),sp=s+0x60,lr=0x03B27F39)
    until(m,boundary,budget=40,quantum=1000)
    expected=b'\x5E\x03'+(b'\0\x03' if index==0 else b'\x04\x03')+b'\0\0'
    source=RING+0x10+6*(generation-4)
    assert m.cpu.reg(13)==s and m.cpu.reg(10)==STACK
    assert m.read(s+0x20,6)==m.read(source,6)==expected
    for offset,value in {4:s+0x20,8:3,0x1C:0x03B2BF0F,0x2C:0x03B27D59,
                         0x44:0x03B27E25,0x5C:0x03B27F39}.items():assert m.u32(s+offset)==value
    assert tuple(m.u32(META+o) for o in (0,4,8,12))==(source+6,source,source+6,META)
    assert m.read(META+16,2)==b'\1\0' and m.read(SEQUENCE,1)==bytes((generation+2,))
    assert_old_records(m,prior)
    return m,prior


def service(m,*,s=S,boundary=0x16BF0):
    until(m,POST,budget=30,quantum=1000)
    until(m,RETURN,budget=40,quantum=1000)
    assert m.cpu.reg(13)==s+0x30 and m.board.interrupts.depth==0
    irq_entry(m);until(m,boundary,budget=40,quantum=1000)


def complete(m,prior,*,generation=4,pair=0x0300,rolling_source=False):
    until(m,0x16BF0,budget=40,quantum=1000)
    box,source=m.board.dsp_mailbox,m.board.source0_timer
    assert (box.published,box.sequence,box.ready_serviced,box.rx_serviced)==(generation+1,generation+3,generation,2)
    assert box.history[-1]['packet']==(0x035E,pair,0)
    assert (box.header,box.control)==((3<<8)|(generation+2),0x0101)
    assert box.ready_history[-1]['packet']==box.history[-1]['packet']
    assert box.ready_history[-1]['packet'] is not box.history[-1]['packet']
    assert box.rx_phase=='retired' and box.rx_trigger is box.rx_event is box.rx_owner is None
    assert source.phase=='idle' and source.mailbox_acknowledged_generation==generation
    assert m.u32(COUNTDOWN)==2 and m.read(FLAG,1)[0]&8
    if rolling_source:
        # The DSP journals retain all publications under this bound. Source0
        # independently retains32 mixed-kind retirements, so its old records
        # may age even before the final DSP publication fills its journal.
        for actual,before in zip((box.history,box.ready_history,box.rx_history),prior[:3]):
            appended=0 if actual is box.rx_history else 1
            evicted=max(0,len(before)+appended-actual.maxlen)
            assert list(actual)[:len(before)-evicted]==before[evicted:]
        previous=next(r['generation'] for r in reversed(prior[3]) if r['kind']=='mailbox-tx')
        appended=source.mailbox_serviced-previous
        assert appended==1
        evicted=max(0,len(prior[3])+appended-source.history.maxlen)
        actual=list(source.history)
        assert actual[:-appended]==prior[3][evicted:]
        assert [(r['kind'],r['generation'],r['status_first'],r['status_final'])
                for r in actual[-appended:]]==[('mailbox-tx',generation,1,0x8000)]
    else:assert_old_records(m,prior)
    until(m,0x214,budget=30,quantum=1000)
    box.validate_state();source.validate_state()


def test_native_fourth_and_fifth_rows_at_distinct_depths_preserve_prior_rx_and_tx(channel):
    m=prefix(channel);m,prior=enqueue(m);service(m);complete(m,prior)
    m,prior=enqueue(m,s=END-0x140,index=3);service(m,s=END-0x140)
    complete(m,prior,generation=5,pair=0x0304)
    rx=deepcopy({k:v for k,v in vars(m.board.dsp_mailbox).items() if k.startswith('rx_')})
    advance(m,1)
    assert {k:v for k,v in vars(m.board.dsp_mailbox).items() if k.startswith('rx_')}==rx


@pytest.mark.parametrize('stage',('gate-pre','gate-post','bank-post','strobe-post','ack-pre','ack-post'))
def test_parameter_tx_boundaries_resume_returned_replacement(channel,tmp_path,stage):
    m,prior=enqueue(prefix(channel))
    if stage=='gate-post':until(m,POST,quantum=1000)
    elif stage not in ('gate-pre','gate-post'):
        service(m,boundary={'bank-post':0x03B5D200,'strobe-post':0x16DC4,
                           'ack-pre':0x16BEE,'ack-post':0x16BF0}[stage])
    old=m;before=protected(m);path=tmp_path/f'CONTROLLED-parameter-TX-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    if stage.startswith('gate-'):service(m)
    complete(m,prior);assert protected(old)==before


@pytest.mark.parametrize('changed',('opcode','row','caller','ring','sequence','lease'))
def test_parameter_demand_ignores_producer_fields_but_rejects_foreign_lease(channel,changed):
    m,_=enqueue(prefix(channel),boundary=WRITE if changed in ('sequence','lease') else READ)
    if changed=='opcode':m.write(S+0x20,b'\x5F')
    elif changed=='row':m.write(S+0x22,b'\x05\x03')
    elif changed=='caller':m.w32(S+0x44,0x03B27F39)  # Original BL, wrong callee.
    elif changed=='ring':m.w32(META+4,RING+0x12)
    elif changed=='sequence':m.write(SEQUENCE,b'\7')
    else:m.device_transaction=(object(),CONTROL,CONTROL+2)
    before=protected(m)
    if changed=='lease':
        with pytest.raises(Trap):m.board.write(CONTROL,2,0)
        assert protected(m)==before
    elif changed=='sequence':
        cpu=m.cpu.snapshot();ram=m.read(S,0x60),m.read(RING,0x40)
        m.board.write(CONTROL,2,0)
        assert m.board.dsp_mailbox.ready_generation==4
        assert (m.cpu.snapshot(),m.read(S,0x60),m.read(RING,0x40))==(cpu,*ram)
    else:
        assert m.board.read(CONTROL,2)==0
        assert protected(m)==before


def test_retired_parameter_packet_validation_does_not_reopen_producer_or_queue(channel,monkeypatch):
    m,prior=enqueue(prefix(channel));service(m);complete(m,prior)
    original=m.read
    def read(a,n):
        assert not (a<END and STACK<a+n) and not (a<META+0x12 and RING<a+n)
        assert not (a<STATE+0x190 and STATE<a+n)
        return original(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',read)
        m.board.dsp_mailbox._structure()


def drain_deferred(m):
    """Controlled original source19 consumer; no queue/callback edits."""
    assert m.board.source0_timer.phase=='idle' and m.board.interrupts.depth==0
    records=old_records(m)
    active=m.u32(0x03166AD0)
    assert active in (0x031667C8,0x0316694C) and 1<=m.read(active,1)[0]<=32
    assert m.board.interrupts.causes&(1<<19) and m.board.interrupts.mask&(1<<19)
    m.write(0x2D35,b'\0')  # A separate controlled ordinary-task fragment.
    task_entry(m,0x13924,sp=END-0x80)
    until(m,0x50000,budget=80,quantum=1000)
    assert m.u32(0x03166AD0)!=active
    assert m.read(active,1)==b'\0' and not m.board.interrupts.causes&(1<<19)
    assert m.read(m.u32(0x03166AD0),1)==b'\0'
    assert_old_records(m,records)


def test_native_transactions_cross_old_journal_admission_limit(channel):
    m=channel
    # This long consumer test also needs original incoming-ring cursors before
    # any publications. Execute its constructor, stopping before the separate
    # outgoing-ring setup; no queue count, callback result or payload is seeded.
    task_entry(m,0x03B72218,sp=END-0x80)
    until(m,0x03B72256,budget=20,quantum=1000)
    assert m.u32(0x03166E5C)==0x03166E88 and m.u32(0x03166E60)==0x03166E96
    m=prefix(m)
    for generation in range(4,32):
        drain_deferred(m)
        m,prior=enqueue(m);service(m);complete(m,prior,generation=generation,rolling_source=True)
    assert len(m.board.dsp_mailbox.history)==32 and m.board.dsp_mailbox.ready_serviced==31
    m.write(0x2D35,b'\0');m.w32(STATE+4,0)
    task_entry(m,0x03B27DBE,((0,4),),sp=S+0x60,lr=0x03B27F39)
    until(m,READ,budget=40,quantum=1000)
    before=protected(m)
    assert m.board.read(CONTROL,2)==0
    assert protected(m)==before
    until(m,WRITE,budget=40,quantum=1000)
    prior=old_records(m);service(m);complete(m,prior,generation=32,rolling_source=True)
    assert m.board.dsp_mailbox.published==33 and len(m.board.dsp_mailbox.history)==32
