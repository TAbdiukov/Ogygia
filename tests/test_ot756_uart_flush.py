"""Original counted RX flush used by native Infrared initialization.

Controlled task/ring prerequisites are declared; the original flush loop and
software-ring reset execute without a supplied return or register result.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_uart import configured,epoch,state,protected
from test_ot756_a800_serial import enter,stop,TX_SP,RETURN,STACK,SIZE
from ot756.uart import BASES


def ready(m,index):
    configured(m,index)
    ring=state(index)+0x848
    enter(m,0x03B71214,TX_SP,((0,ring),(1,128),(2,1),(3,1)),RETURN|1)
    stop(m,RETURN)
    for byte in b'RS':
        enter(m,0x03B71344,TX_SP,((0,ring),(1,byte)),RETURN|1)
        stop(m,RETURN)
    return ring


@pytest.mark.parametrize('index',(0,1))
@pytest.mark.parametrize('data',(b'',b'Q',b'ABCD'))
def test_original_flush_discards_only_actual_fifo_bytes_then_resets_native_ring(controlled_library,index,data):
    m=controlled_library;ring=ready(m,index);u=m.board.uart
    if data:
        assert u.receive(index,data)==len(data)
        epoch(m,32*len(data))
    assert bytes(u.ports[index]['rx'])==data
    before=deepcopy(u.ports[index]);config=deepcopy(m.board.configuration)
    clock=(m.board.timers.elapsed_ticks,m.board.timers.epochs)
    enter(m,0x03B4917A,TX_SP,((0,index),(7,0x12345678)),RETURN|1)
    stop(m,RETURN)
    p=u.ports[index]
    assert m.cpu.reg(0)==0 and m.cpu.reg(7)==0x12345678 and m.cpu.reg(13)==TX_SP
    assert not p['rx'] and p['rx_consumed']==before['rx_consumed']+len(data)
    assert p['rx_latch']==(data[-1]if data else before['rx_latch'])
    assert p['rx_accepted']==before['rx_accepted'] and p['rx_arrived']==before['rx_arrived']
    assert p['tx_enqueued']==before['tx_enqueued'] and p['tx_completed']==before['tx_completed']
    assert p['wire']==before['wire'] and p['output']==before['output']
    assert not m.board.interrupts.causes&(1<<(24+2*index))
    assert m.board.configuration==config
    ticks,epochs=m.board.timers.elapsed_ticks-clock[0],m.board.timers.epochs-clock[1]
    assert ticks==epochs*m.profile.counter_ticks_per_opportunity and epochs>=0
    assert m.u32(ring)==m.u32(ring+4)==ring+0x1A
    assert m.u32(ring+0xC)==m.u32(ring+0x10)==0
    u.validate_state()


@pytest.mark.parametrize('change',('stride','table','bank','stack','code','width','lease','lifetime'))
def test_flush_admission_rejects_consumed_context_changes_atomically(controlled_library,change):
    m=controlled_library;ready(m,1);u=m.board.uart
    assert u.receive(1,b'Q')==1;epoch(m,32)
    enter(m,0x03B4917A,TX_SP,((0,1),),RETURN|1);stop(m,0x03B4918E)
    if change=='stride':m.cpu.set_reg(1,0)
    elif change=='table':m.cpu.set_reg(2,0x031645EC)
    elif change=='bank':m.cpu.set_reg(0,BASES[0])
    elif change=='stack':m.cpu.set_reg(13,STACK)
    elif change=='code':m.memory.write_code(0x03B49190,bytes(2))
    elif change=='lease':m.device_transaction=(m.board,BASES[1],BASES[1]+1)
    elif change=='lifetime':m.w32(STACK+SIZE-0xC,0)
    before=protected(m)
    with pytest.raises(Trap):u.read(BASES[1],2 if change=='width'else 1)
    assert protected(m)==before


@pytest.mark.parametrize('index',(0,1))
def test_other_empty_data_context_still_rejects_without_manufacturing_rx(controlled_library,index):
    m=controlled_library;ready(m,index);u=m.board.uart
    # A valid original direct DATA store context is not an RX-flush admission.
    enter(m,0x03B71904,TX_SP,((0,index),(1,0x41)),RETURN|1);stop(m,0x03B71922)
    before=protected(m)
    with pytest.raises(Trap):u.read(BASES[index],1)
    assert protected(m)==before
