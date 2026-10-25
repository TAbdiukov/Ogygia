"""Controlled original UART compare programmers/IRQ23, not an AT boot claim.

The initializer, actual compare producer, IRQ body and deferred-work enqueue
execute original instructions. Task/deferred queue setup and an inhibited CPU
are declared prerequisites. Counter phase/rate and crossing ACK are virtual.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256

import pytest

from ot756 import state
from ot756.time_grid import COUNTER
from phoneemu.errors import Trap
from phoneemu.savestates import _json,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_timer_bank0 import (fragment,seed as seed0,retired_entry,epoch,protected,
    arm as arm0)
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node

BASE,SOURCE,BIT,CLOCK=0x06009200,23,1<<23,1<<5
A,B=0x10,0x14


def seed(m):
    m.board.interrupts.configuration[SOURCE]=0x20
    seed0(m)
    assert m.u32(0x3C364)==0x03B421BF
    # Original deferred-buffer installation, without a fabricated queue entry
    # or callback result. IRQ19 stays masked during the controlled IRQ body.
    fragment(m,0x03B76B54)
    m.board.interrupts.mask|=1<<19
    m.write(0x03163D8C,bytes(7))
    return m


@pytest.fixture
def bank(controlled_library):return seed(controlled_library)


def read(m,offset):return m.board.read(BASE+offset,2)
def write(m,offset,value):m.board.write(BASE+offset,2,value)


def program(m,channel=0,delay=258):
    fragment(m,0x03B41FE8,r0=channel,r1=delay)


def test_original_three_character_delay_programs_counter_minus_104_minus_six(bank):
    m=bank;program(m)
    assert read(m,A)==0xFF92 and read(m,0)==0x0C83
    assert m.read(0x03163D91,1)==b'\1' and m.board.requested_clock_mask&CLOCK
    p=m.board.timers.bank2_programs[A]
    assert (p['start'],p['deadline'],p['target'])==(0,110,0xFF92)
    epoch(m,8);assert read(m,0xC)==(-99)&0xFFFF and read(m,4)==0
    epoch(m,1);assert read(m,4)==2 and m.board.interrupts.causes&BIT
    queue=m.u32(0x03166AD0);assert m.read(queue,1)==b'\0'
    fragment(m,0x03B421BE)
    assert read(m,4)==0 and read(m,0)==0x83
    assert not m.board.interrupts.causes&BIT and not m.board.requested_clock_mask&CLOCK
    assert m.read(0x03163D91,1)==b'\0'
    assert m.read(queue,1)==b'\1' and m.u32(queue+8)==0x03B41F35 and m.u32(queue+12)==0
    assert m.board.interrupts.causes&(1<<19)  # Native enqueue, no host wake.


def test_native_repeat_programmer_extends_previous_compare_instead_of_current(bank):
    m=bank;program(m);epoch(m,2);program(m)
    assert read(m,A)==0xFF24  # Prior FF92 minus104 minus6.
    assert m.board.timers.bank2_programs[A]['deadline']==220


def test_native_direct_b_programmer_preserves_its_distinct_no_six_adjustment(bank):
    m=bank;fragment(m,0x03B41F86,r0=258,r1=0x03BB9A6F)
    assert read(m,B)==0xFF98 and read(m,0)==0x7083
    assert m.u32(0x03163D8C)==0x03BB9A6F and m.read(0x03163D90,1)==b'\1'


def test_both_channels_latch_and_original_irq_acknowledges_a_then_b(bank):
    m=bank;program(m,0);program(m,1);epoch(m,9)
    assert read(m,4)==6
    fragment(m,0x03B421BE)
    assert read(m,4)==4 and m.board.interrupts.causes&BIT
    assert m.board.requested_clock_mask&CLOCK
    fragment(m,0x03B421BE)
    assert read(m,4)==0 and not m.board.interrupts.causes&BIT
    queue=m.u32(0x03166AD0)
    assert m.read(queue,1)==b'\2' and m.u32(queue+24)==1


def test_counter_fraction_clock_gate_and_other_bank_are_independent(bank):
    m=bank;epoch(m,101);assert read(m,0xC)==0
    m.board.requested_clock_mask|=CLOCK
    epoch(m,1);assert read(m,0xC)==(-12)&0xFFFF
    epoch(m,1);assert read(m,0xC)==(-24)&0xFFFF
    epoch(m,16382);assert read(m,0xC)==(-203125)&0xFFFF
    assert m.board.timers._bank_count()==1536
    m.board.requested_clock_mask&=~CLOCK;epoch(m,500)
    assert read(m,0xC)==(-203125)&0xFFFF
    m.board.requested_clock_mask|=CLOCK;epoch(m,1)
    assert read(m,0xC)==(-203137)&0xFFFF


def test_latched_irq_is_not_acknowledged_by_status_reads_masks_or_clock_off(bank):
    m=bank;program(m);m.board.interrupts.mask|=BIT;epoch(m,9)
    m.board.requested_clock_mask&=~CLOCK;before=protected(m)
    for _ in range(4):assert read(m,4)==2
    epoch(m,0);assert protected(m)==before
    epoch(m,100);assert read(m,4)==2 and m.board.interrupts.causes&BIT
    m.board.interrupts.mask&=~BIT;assert m.board.interrupts.pending_irq&BIT
    write(m,A,(read(m,0xC)-20)&0xFFFF)
    assert read(m,4)==0 and not m.board.interrupts.causes&BIT


@pytest.mark.parametrize('ticks',(10,100000))
def test_crossing_is_detected_without_exact_counter_equality(bank,ticks):
    program(bank);epoch(bank,ticks)
    assert read(bank,4)==2


def test_native_bank2_ack_keeps_shared_clock_on_for_active_bank0(bank):
    m=bank;arm0(m,b=0xF000);program(m);epoch(m,9)
    fragment(m,0x03B421BE)
    assert m.board.requested_clock_mask&CLOCK and m.board.timers.bank_programs
    assert read(m,4)==0


def test_compare_requires_a_later_native_entry_and_positive_epoch(bank):
    m=bank;write(m,A,0xFFFF);write(m,0,0x0C83);m.board.requested_clock_mask|=CLOCK
    epoch(m,2);assert read(m,4)==0
    retired_entry(m);before=protected(m);epoch(m,0);assert protected(m)==before
    epoch(m,1);assert read(m,4)==2


@pytest.mark.parametrize('changed',('width','bool','float-address','lease','pending','vector','irq-owner','cause','mode','reload'))
def test_bad_protocol_refuses_atomically(bank,changed):
    m=bank;t=m.board.timers;address=BASE+A;width=2;value=0xFFFF
    if changed=='width':width=4
    elif changed=='bool':value=True
    elif changed=='float-address':address=float(address)
    elif changed=='lease':m.device_transaction=(m.board,BASE,BASE+2)
    elif changed=='pending':m.pending=('foreign','held')
    elif changed=='irq-owner':m.board.interrupts.owners[SOURCE]='foreign'
    elif changed=='cause':m.board.interrupts.causes|=BIT
    else:
        write(m,A,value);address=BASE;value=0x0C83
        if changed=='vector':m.w32(0x3C364,0)
        elif changed=='mode':value=0x0883
        else:write(m,8,0)
    before=protected(m)
    with pytest.raises((Trap,ValueError)):t.write(address,width,value)
    assert protected(m)==before


@pytest.mark.parametrize('stage',('armed','latched','retired'))
def test_current_state_preserves_fraction_receipts_and_native_cause(bank,tmp_path,stage):
    m=bank;program(m)
    if stage!='armed':epoch(m,9)
    if stage=='retired':fragment(m,0x03B421BE)
    before=protected(m);p=tmp_path/'bank2.ppst';save_state(m,p);clone=load_state(m,p)
    assert protected(clone)==before==protected(m)
    if stage=='armed':epoch(clone,9);assert read(clone,4)==2


@pytest.mark.parametrize('changed',('missing','bool-ticks','status','config-alias','bank0-alias','receipt-entry','phase'))
def test_current_bank2_schema_refuses_before_mapping(bank,tmp_path,monkeypatch,changed):
    m=bank;program(m);manifest,blobs=capture(m,tmp_path/'current.ppst')
    g=manifest['graph'];a=object_node(g,'ot756.timers.Timers')['attrs']
    if changed=='missing':del a['bank2_ticks']
    elif changed=='bool-ticks':a['bank2_ticks']=False
    elif changed=='status':a['bank2_status']=2
    elif changed=='config-alias':a['bank2_programs']=a['configuration']
    elif changed=='bank0-alias':a['bank2_programs']=a['bank_programs']
    else:
        programs=g['nodes'][a['bank2_programs']['ref']]['items'];record=g['nodes'][programs[0][1]['ref']]['items']
        key='entry' if changed=='receipt-entry' else 'start'
        next(x for x in record if x[0]==key)[1]=m.instruction_entries+1
    path=tmp_path/'bad-current.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *a:pytest.fail('bad bank2 reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def project_previous_bank2(m,manifest):
    from ot756_sound_state_helpers import legacy_sound_projection
    legacy_sound_projection(m,manifest)
    g=manifest['graph'];a=object_node(g,'ot756.timers.Timers')['attrs']
    index=a['bank2_programs']['ref']
    assert not g['nodes'][index]['items']
    for k in ('bank2_ticks','bank2_status','bank2_programs'):del a[k]
    del g['nodes'][index]
    def renumber(v):
        if type(v)is dict:
            if set(v)=={'ref'}:
                assert v['ref']!=index
                if v['ref']>index:v['ref']-=1
            else:
                for child in v.values():renumber(child)
        elif type(v)is list:
            for child in v:renumber(child)
    renumber(g)
    previous=state._before_bank2_configuration(state.configuration(m))
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()


@pytest.mark.parametrize('selection',('legacy1024','counter32768'))
@pytest.mark.parametrize('bank0_active',(False,True))
def test_pristine_old_bank2_adopts_zero_phase_without_retiming_bank0(bank,tmp_path,monkeypatch,selection,bank0_active):
    m=bank;m.profile=replace(m.profile,virtual_frame_timebase=selection)
    epoch(m,20)  # Clock5 off; elapsed work is not retroactively bank2 time.
    if bank0_active:arm0(m,b=0xF000)
    manifest,blobs=capture(m,tmp_path/'current.ppst');project_previous_bank2(m,manifest)
    path=tmp_path/'old.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    with monkeypatch.context() as patch:
        patch.setattr(type(m.board.timers),'advance',lambda *a:pytest.fail('load advanced clock'))
        patch.setattr(type(m.board.interrupts),'set_source',lambda *a,**k:pytest.fail('load changed IRQ'))
        clone=load_state(m,path)
    assert protected(clone)==before==protected(m)
    assert (clone.board.timers.bank2_ticks,clone.board.timers.bank2_status,clone.board.timers.bank2_programs)==(0,0,{})
    save_state(clone,tmp_path/'new.ppst')


@pytest.mark.parametrize('changed',('owner','cause','armed','callback','new-field'))
def test_old_bank2_rejects_unproved_request_before_mapping(bank,tmp_path,monkeypatch,changed):
    m=bank;manifest,blobs=capture(m,tmp_path/'current.ppst');project_previous_bank2(m,manifest)
    g=manifest['graph'];board=object_node(g,'ot756.board.Board')['attrs']
    irq=object_node(g,'ot756.interrupts.InterruptController')['attrs']
    a=object_node(g,'ot756.timers.Timers')['attrs']
    if changed=='owner':g['nodes'][irq['owners']['ref']]['items'].append([SOURCE,'bank2-comparator'])
    elif changed=='cause':irq['causes']|=BIT
    elif changed=='armed':
        next(x for x in g['nodes'][a['configuration']['ref']]['items'] if x[0]==BASE)[1]=0x0C83
    elif changed=='new-field':a['bank2_ticks']=0
    else:
        r=next(r for r in manifest['memory'] if r['base']<=0x03163D91<r['base']+r['size'])
        data=bytearray(blobs[r['blob']]);data[0x03163D91-r['base']]=1;blobs[r['blob']]=bytes(data)
        manifest['blobs'][r['blob']]={'bytes':len(data),'sha256':sha256(data).hexdigest()}
    path=tmp_path/'bad-old.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *a:pytest.fail('bad old bank reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before
