"""Controlled second selector/RX fragments; no reset, task dispatch or UI claim.

First RX is the retained original fragment fixture. A declared task1007 and a
two-slot native request queue are explicit subsequent inputs. Original mutex
initialization, raw receive extraction, application-ring copy, registered A8
parser/client callback, second enqueue, TX/RX bodies and ACKs execute. Entries
between fragments and IRQ frames are controlled; no clock/history is reset.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_dsp_mailbox_rx import (prefix as first_rx_prefix, complete as first_rx_complete,
    receive, entry, protected as first_protected, advance, FLAG, SELECTOR, AVAILABLE,
    POINTERS, APP, APP_BUFFER, RETURN, SEQUENCE, WIRE, architecture)
from test_ot756_flash_execute import until


STACK,SIZE,ENTRY,TCB,S=0x0314BC28,0x640,0x03B3D6A1,0x1F7C,0x0314C180
END=STACK+SIZE
RING,META,REQUESTS=0x03166B30,0x03166E28,0x03169768
GATE,HEADER,WINDOW=0x06004008,0x06003800,0x06003804
WORDS=(0x027C,0xFF06)
TX_WIRE=b'\x7C\x02\x06\xFF'


def protected(m):
    return first_protected(m),m.read(STACK,SIZE),m.read(REQUESTS,0x28),m.read(RING,10)


def old_records(m):
    b=m.board.dsp_mailbox;s=m.board.source0_timer
    totals=(b.published,b.ready_serviced,b.rx_serviced,
            s.serviced+s.counter_serviced+s.mailbox_serviced+s.rx_serviced)
    return deepcopy((list(b.history),list(b.ready_history),list(b.rx_history),list(s.history),totals))


def assert_old_records(m,records):
    b=m.board.dsp_mailbox;s=m.board.source0_timer
    totals=(b.published,b.ready_serviced,b.rx_serviced,
            s.serviced+s.counter_serviced+s.mailbox_serviced+s.rx_serviced)
    # Journals are finite diagnostics. Every surviving old field must remain
    # exact; only the actual number of newly retired entries can evict a row.
    for actual,prior,previous,total in zip((b.history,b.ready_history,b.rx_history,s.history),
                                          records[:4],records[4],totals):
        appended=total-previous
        assert appended>=0
        evicted=max(0,len(prior)+appended-actual.maxlen)
        surviving=max(0,len(prior)-evicted)
        assert list(actual)[:surviving]==prior[evicted:]
        assert len(actual)==min(len(prior)+appended,actual.maxlen)


def task_entry(m,pc,registers=(),*,sp=END-0x20,lr=RETURN|1):
    entry(m,pc,((10,STACK),*registers),sp=sp,lr=lr)


def raw_receive(m):
    task_entry(m,0x1568C,((0,POINTERS),(1,POINTERS+4)))
    until(m,RETURN,quantum=1000)
    return m.u32(POINTERS)


def second_enqueue(m,*,boundary=0x03B725F6):
    first_rx_complete(first_rx_prefix(m));until(m,0x214,budget=30,quantum=1000)
    records=old_records(m)
    # Independent ordinary-task fragment. Hold the unrelated periodic source
    # during this longer fixture; the clock/grid/cause/history remain live.
    m.board.interrupts.mask|=2
    m.write(0x2D35,b'\0');m.w32(0x2D30,TCB)
    m.write(TCB,bytes(0x40));m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY);m.w32(END-12,0x03B80EF3)
    # The native mutex initializer copies its own three-word SDK template.
    task_entry(m,0x03B7BF64,((0,REQUESTS+0x18),))
    until(m,RETURN,quantum=1000)
    assert m.cpu.reg(0)==0
    # Two declared client records: slot0's actual native no-op client is
    # executed. Slot1's callback remains unexecuted by these transport tests.
    for offset,value in ((0,0x03CD69F9),(8,0x03B27A97),(0x10,0),(0x14,0)):
        m.w32(REQUESTS+offset,value)
    m.write(REQUESTS+4,b'\6');m.write(REQUESTS+12,b'\6')
    m.write(REQUESTS+0x24,b'\1\1\1')  # Enabled/full/first request in flight.
    output=m.u32(0x03166E7C)+14
    assert raw_receive(m)==output and m.read(output,4)==WIRE
    assert m.read(m.u32(0x03166E54)+12,2)==b'\2\0'  # Consumed RX count, sequence retained.
    # Application ring is an explicit empty13-word input. The original copy
    # consumes the pointer supplied by1568C; no payload result is injected.
    for offset,value in ((0,13),(4,APP_BUFFER),(8,APP_BUFFER),(12,APP_BUFFER),(16,APP_BUFFER)):
        m.w32(APP+offset,value)
    m.write(APP_BUFFER,b'\xA5'*26)
    task_entry(m,0x03B4D35C,((0,POINTERS),(1,1)))
    until(m,0x03B4D3E6,quantum=1000)  # Before unrelated notification allocation.
    assert m.read(APP_BUFFER,4)==WIRE and m.u32(APP+12)==APP_BUFFER+4
    # All five captured new inner returns are constructed by original PUSHs.
    task_entry(m,0x03B4D4AA,sp=S+0x88)
    until(m,0x03B4D296,quantum=1000)
    assert not m.read(FLAG,1)[0]&1 and m.read(SELECTOR,2)==b'\6\1'
    until(m,boundary,budget=40,quantum=1000)
    assert m.cpu.reg(13)==S and m.cpu.reg(10)==STACK
    assert m.read(S+0x20,4)==TX_WIRE and m.read(RING+6,4)==TX_WIRE
    for offset,value in {0x1C:0x03B4D259,0x34:0x03B4D0B5,0x4C:0x03B4D089,
                         0x64:0x03B4D29F,0x74:0x03B4D4ED}.items():
        assert m.u32(S+offset)==value
    assert m.read(FLAG,1)[0]&1 and m.u32(REQUESTS+0x14)==1
    assert (m.board.dsp_mailbox.published,m.board.dsp_mailbox.rx_serviced)==(2,1)
    assert_old_records(m,records)
    return m,records


def irq_entry(m):
    # Separate controlled dispatcher entry; native task scheduling is excluded.
    interrupted=END-0x80
    m.write(interrupted,bytes(0x34));m.w32(interrupted,0x33);m.w32(interrupted+0x30,0x16394)
    m.w32(0x3C3F8,interrupted);m.write(0x2D35,b'\1');m.write(0x3C2E8,b'\xA5'*16)
    entry(m,0x16BD4,((4,0x11111111),(5,0x22222222),(7,0x06002800),(8,0x3C2FC),
                    (10,STACK)),sp=0x3C2F8,lr=0x214)


def service_tx(m,*,boundary=0x16BF0):
    until(m,0x03B725F8,budget=30,quantum=1000)
    assert m.board.dsp_mailbox.ready_generation==2 and m.board.dsp_mailbox.ready_event is not None
    until(m,RETURN,budget=40,quantum=1000)
    assert m.board.interrupts.depth==0 and m.cpu.reg(13)==S+0x88
    assert m.u32(APP+8)==m.u32(APP+12)  # Original parser consumed its one packet.
    irq_entry(m);until(m,boundary,budget=40,quantum=1000)
    return m


def service_rx(m,*,boundary=0x16BF0):
    service_tx(m);until(m,0x214,budget=30,quantum=1000)
    b=m.board.dsp_mailbox
    assert (b.published,b.sequence,b.ready_serviced)==(3,4,2)
    assert b.history[-1]['packet']==WORDS and b.history[-1]['header']==0x0203
    assert b.history[-1]['control']==0x0101 and m.read(SEQUENCE,1)==b'\4'
    m.write(0x2D35,b'\0')  # Separate ordinary raw-ring drain after the IRQ fragment.
    assert raw_receive(m)==0
    assert m.u32(0x03166E54)==m.u32(0x03166E78)
    if b.rx_generation==1:b.observe_epoch()
    if b.rx_phase=='armed':advance(m,1)
    assert b.rx_generation==2 and b.rx_event is not None
    assert m.board.source0_timer.kind=='mailbox-rx'
    irq_entry(m);receive(m,boundary)
    return m


def finish(m,records):
    until(m,0x16BF0,budget=40,quantum=1000)
    b,s=m.board.dsp_mailbox,m.board.source0_timer
    assert (b.published,b.sequence,b.ready_serviced,b.rx_generation,b.rx_serviced)==(3,4,2,2,2)
    assert b.rx_phase=='retired' and b.rx_event is b.rx_owner is None
    assert (s.phase,s.mailbox_serviced,s.rx_serviced,s.rx_acknowledged_generation)==('idle',2,2,2)
    assert [r['sequence'] for r in b.history]==[1,2,4]
    assert [r['sequence'] for r in b.rx_history]==[2,4]
    assert m.read(SEQUENCE,1)==b'\5' and m.read(FLAG,1)[0]&1
    assert s.history[-1]['status_first']==2 and s.history[-1]['status_final']==0x8000
    assert not m.board.interrupts.causes&1 and m.board.interrupts.causes&(1<<19)
    assert m.board.interrupts.mask&((1<<19)|3)==((1<<19)|3)
    assert_old_records(m,records)


def test_original_a8_callback_enqueues_second_request_then_native_tx_rx_and_ack(controlled_library):
    m,records=second_enqueue(controlled_library)
    service_rx(m, boundary=0x16C96)
    header=m.u32(0x03166E7C)
    # Original154C6/C8 stores (wordcount<<8)|wordcount, independently of the
    # hardware's frozen0204 wire sequence.
    assert m.read(header+12,2)==b'\2\2' and m.read(header+14,4)==WIRE
    assert m.board.dsp_mailbox.rx_owner['sequence']==4
    finish(m,records)


@pytest.mark.parametrize('stage',('gate-pre','gate-post','tx-word-post','tx-header-post',
                                  'tx-strobe-post','rx-header-post','rx-bank2','rx-ack-post'))
def test_second_transaction_actual_boundaries_restore_returned_replacement(controlled_library,tmp_path,stage):
    m,records=second_enqueue(controlled_library)
    if stage=='gate-post':until(m,0x03B725F8,quantum=1000)
    elif stage.startswith('tx-'):
        service_tx(m,boundary={'tx-word-post':0x03B5D200,'tx-header-post':0x03B720D6,
                               'tx-strobe-post':0x16DC4}[stage])
    elif stage.startswith('rx-'):
        service_rx(m,boundary={'rx-header-post':0x15476,'rx-bank2':'bank2','rx-ack-post':0x16C96}[stage])
    old=m;before=protected(m);path=tmp_path/f'CONTROLLED-second-selector-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    if stage in ('gate-pre','gate-post'):service_rx(m)
    elif stage.startswith('tx-'):
        until(m,0x16BF0,budget=40,quantum=1000)
        # Continue from the already-started TX fragment without re-entering it.
        until(m,0x214,budget=30,quantum=1000);m.write(0x2D35,b'\0')
        assert raw_receive(m)==0
        b=m.board.dsp_mailbox
        if b.rx_generation==1:b.observe_epoch()
        if b.rx_phase=='armed':advance(m,1)
        irq_entry(m);receive(m)
    finish(m,records)
    assert protected(old)==before


@pytest.mark.parametrize('changed',('task','count','sequence'))
def test_second_demand_does_not_authorize_native_task_queue_or_sequence(controlled_library,changed):
    m,_=second_enqueue(controlled_library,boundary=0x03B725EE)
    if changed=='task':m.w32(TCB+0x1C,SIZE+4)
    elif changed=='count':m.write(META+16,b'\2\0')
    else:m.write(SEQUENCE,b'\4')
    if changed=='task':
        before=protected(m)
        assert m.board.read(GATE,2)==0
        assert protected(m)==before
    else:
        # Explicit bus demand, not continued execution of the changed native
        # software queue. Demand storage neither repairs nor inspects it.
        before=architecture(m),m.read(STACK,SIZE),m.read(RING,META+0x12-RING),m.read(SEQUENCE,1)
        m.board.write(GATE,2,0)
        assert m.board.dsp_mailbox.ready_generation==2
        assert (architecture(m),m.read(STACK,SIZE),m.read(RING,META+0x12-RING),m.read(SEQUENCE,1))==before
