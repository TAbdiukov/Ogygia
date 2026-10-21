"""Controlled native D140 enqueue after actual first RX retirement.

The task, one-client queue and mode byte are declared outer inputs. Original
raw-ring extraction, parser/client retirement, mutex, B2B292/B284A6/D140,
packet construction, TX and RX execute; no boot, scheduler or UI is claimed.
"""
import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_dsp_mailbox_second_transaction import (first_rx_prefix,first_rx_complete,
    old_records,assert_old_records,task_entry,raw_receive,irq_entry,finish,protected,architecture,
    STACK,SIZE,ENTRY,TCB,END,RING,META,REQUESTS,APP,APP_BUFFER,POINTERS,RETURN,WIRE)
from test_ot756_dsp_mailbox_rx import FLAG,SELECTOR,advance,receive
from test_ot756_flash_execute import until

READ,WRITE,POST,RELEASE=0x03B725EE,0x03B725F6,0x03B725F8,0x03B284C0
GATE=0x06004008
ACTUAL=0x0314C128


def enqueue(m,s=ACTUAL,boundary=WRITE):
    first_rx_complete(first_rx_prefix(m));until(m,0x214,budget=30,quantum=1000)
    prior=old_records(m)
    m.board.interrupts.mask|=2  # Declared fragment mask, retained clock remains live.
    m.write(0x2D35,b'\0');m.w32(0x2D30,TCB)
    m.write(TCB,bytes(0x40));m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY);m.w32(END-12,0x03B80EF3)
    task_entry(m,0x03B7BF64,((0,REQUESTS+0x18),));until(m,RETURN,quantum=1000)
    # One existing client is retired by the real parser; there is no queued
    # second request yet. D140 later inserts that request itself.
    m.w32(REQUESTS,0x03CD69F9);m.write(REQUESTS+4,b'\6')
    m.w32(REQUESTS+0x10,1);m.w32(REQUESTS+0x14,0)
    m.write(REQUESTS+0x24,b'\1\0\1')
    output=m.u32(0x03166E7C)+14
    assert raw_receive(m)==output and m.read(output,4)==WIRE
    for offset,value in ((0,13),(4,APP_BUFFER),(8,APP_BUFFER),(12,APP_BUFFER),(16,APP_BUFFER)):
        m.w32(APP+offset,value)
    m.write(APP_BUFFER,b'\xA5'*26)
    task_entry(m,0x03B4D35C,((0,POINTERS),(1,1)))
    until(m,0x03B4D3E6,quantum=1000)
    task_entry(m,0x03B4D4AA);until(m,RETURN,budget=40,quantum=1000)
    assert m.u32(REQUESTS+0x10)==m.u32(REQUESTS+0x14)==1
    assert not m.read(FLAG,1)[0]&1 and m.read(SELECTOR,2)==b'\6\1'
    m.write(0x031639A8+0x27,b'\1')  # Controlled prior mode; native caller requests0.
    task_entry(m,0x03B2B292,sp=s+0x78)
    until(m,boundary,budget=40,quantum=1000)
    assert m.cpu.reg(13)==s and m.read(s+0x20,4)==b'\x7C\2\6\xFF'
    for offset,value in {4:s+0x20,8:2,0x1C:0x03B4D259,0x34:0x03B4D0B5,
                         0x4C:0x03B4D1B5,0x64:0x03B284C1,0x74:0x03B2B299}.items():
        assert m.u32(s+offset)==value
    assert m.read(RING+6,4)==m.read(s+0x20,4)
    assert_old_records(m,prior)
    return m,prior


def service(m,s,boundary=0x16BF0):
    until(m,POST,budget=30,quantum=1000)
    assert m.board.dsp_mailbox.ready_generation==2
    until(m,RELEASE,budget=40,quantum=1000)
    assert m.cpu.reg(13)==s+0x68 and m.board.interrupts.depth==0
    irq_entry(m);until(m,boundary,budget=40,quantum=1000)


def complete(m,prior):
    until(m,0x16BF0,budget=40,quantum=1000)
    until(m,0x214,budget=30,quantum=1000);m.write(0x2D35,b'\0')
    assert raw_receive(m)==0
    box=m.board.dsp_mailbox
    if box.rx_generation==1:box.observe_epoch()
    if box.rx_phase=='armed':advance(m,1)
    irq_entry(m);receive(m);finish(m,prior)


@pytest.mark.parametrize('s',(ACTUAL,END-0x120))
def test_original_native_enqueue_at_two_owned_depths_retires_same_second_tx_rx(controlled_library,s):
    m,prior=enqueue(controlled_library,s);service(m,s);complete(m,prior)


@pytest.mark.parametrize('stage',('gate-pre','gate-post','tx-strobe-post','rx-ack-post'))
def test_native_enqueue_archives_preserve_returned_replacement(controlled_library,tmp_path,stage):
    m,prior=enqueue(controlled_library)
    if stage=='gate-post':until(m,POST,quantum=1000)
    elif stage=='tx-strobe-post':service(m,ACTUAL,0x16DC4)
    elif stage=='rx-ack-post':
        service(m,ACTUAL);until(m,0x214,budget=30,quantum=1000);m.write(0x2D35,b'\0')
        assert raw_receive(m)==0
        b=m.board.dsp_mailbox
        if b.rx_generation==1:b.observe_epoch()
        if b.rx_phase=='armed':advance(m,1)
        irq_entry(m);receive(m,0x16C96)
    old=m;before=protected(m);path=tmp_path/f'CONTROLLED-D140-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(old)==protected(m)==before
    if stage.startswith('gate-'):service(m,ACTUAL);complete(m,prior)
    elif stage=='tx-strobe-post':complete(m,prior)
    else:finish(m,prior)
    assert protected(old)==before


@pytest.mark.parametrize('changed',('width','ancestor','caller-code','trampoline','task','packet','foreign-lease','transaction-fence'))
def test_generic_demand_ignores_producer_whitelists_and_keeps_real_bus_fences(controlled_library,changed):
    m,_=enqueue(controlled_library,boundary=WRITE if changed in ('foreign-lease','transaction-fence') else READ)
    if changed=='ancestor':m.w32(ACTUAL+0x64,0x03B284C3)
    elif changed=='caller-code':m.write(0x03B2B294,b'\0\0')
    elif changed=='trampoline':m.w32(END-12,0x03B80EF1)
    elif changed=='task':m.w32(TCB+0x1C,SIZE+4)
    elif changed=='packet':m.write(ACTUAL+0x20,b'\x7D')
    elif changed=='foreign-lease':m.device_transaction=(object(),GATE,GATE+2)
    elif changed=='transaction-fence':m.write(0x03167ACC,b'\4')
    before=protected(m)
    if changed in ('width','foreign-lease'):
        with pytest.raises(Trap):
            if changed=='foreign-lease':m.board.write(GATE,2,0)
            else:m.board.read(GATE,4)
        assert protected(m)==before
    elif changed=='transaction-fence':
        # Guest sequence is native software state, not demand authorization.
        # Do not continue the altered native producer after this bus input.
        before=architecture(m),m.read(STACK,SIZE),m.read(RING,META+0x12-RING),m.read(0x03167ACC,1)
        m.board.write(GATE,2,0)
        assert m.board.dsp_mailbox.ready_generation==2
        assert (architecture(m),m.read(STACK,SIZE),m.read(RING,META+0x12-RING),m.read(0x03167ACC,1))==before
    else:
        assert m.board.read(GATE,2)==0
        assert protected(m)==before


def test_native_enqueue_guard_ignores_opaque_stack_and_retired_frames(controlled_library,monkeypatch):
    m,_=enqueue(controlled_library,boundary=READ);original=m.read
    allowed={4,8,0x1C,0x34,0x4C,0x64,0x74,END-12-ACTUAL}
    def read(address,n):
        if ACTUAL<=address<END:
            assert (address-ACTUAL in allowed and n==4) or (address==ACTUAL+0x20 and n==4)
        assert not 0x0314FDB8<=address<0x0314FE20
        return original(address,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',read)
        assert m.board.read(GATE,2)==0
