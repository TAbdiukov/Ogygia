"""Original bank0 IRQ body calls the UART empty helper over declared IRQ saves.

The bank programmer/expiry and native handler/helper/deferred enqueue execute.
Task allocation, dispatcher entry/in-service mask and ARM saves are fixture
prerequisites; no complete architectural interrupt entry/unwind is claimed.
"""
from copy import deepcopy
import pytest

from phoneemu.errors import Trap
from ot756.uart import BASES
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_uart import configured,irq_frame,state,protected
from test_ot756_a800_serial import enter,stop
from test_ot756_timer_bank0 import seed,fragment,arm,retired_entry,epoch


def prepare(m,index=0,depth=1,nonempty=False):
    configured(m,index);seed(m);fragment(m,0x03B76B54)
    m.board.interrupts.mask|=(1<<19)|(1<<21)  # Declared actual in-service mask.
    # The configured prefix intentionally omits B77D18 UART IRQ installation.
    # Preserve its real pending levels but exclude those uninstalled vectors
    # from this controlled bank0 body; architectural UART dispatch is separate.
    m.board.interrupts.mask|=3<<(24+2*index)
    if nonempty:
        assert m.board.uart.receive(index,b'Q')==1
        epoch(m,32)
    arm(m,a=0xFFFF);retired_entry(m);epoch(m,11)
    assert m.board.timers.bank_status&2 and m.board.interrupts.causes&(1<<21)
    m.write(0x03163D88,bytes((index,)))
    m.write(0x03163D82+4*index,b'\1')
    sp,frame_address,frame=irq_frame(m,depth)
    enter(m,0x03B420B0,sp,lr=0x214)
    return sp,frame_address,frame


@pytest.mark.parametrize('index',(0,1))
@pytest.mark.parametrize('depth',(1,2))
def test_original_bank0_irq_empty_helper_queues_native_callback_without_a_byte(controlled_library,index,depth):
    m=controlled_library;sp,where,frame=prepare(m,index,depth)
    counts=deepcopy(m.board.uart.ports[index]);root=m.u32(0x3C3F8);root_frame=m.read(root,0x34)
    stop(m,0x214)
    assert m.cpu.reg(13)==sp and m.read(where,0x34)==frame
    assert m.read(root,0x34)==root_frame
    assert m.board.timers.bank_status==0 and not m.board.interrupts.causes&(1<<21)
    queue=m.u32(0x03166AD0)
    assert m.read(queue,1)==b'\1' and m.u32(queue+8)==0x03B7152D and m.u32(queue+12)==0
    assert m.board.interrupts.causes&(1<<19)
    assert m.u32(state(index)+0x107C)&1
    for field in ('tx','rx','wire','output','rx_consumed','rx_arrived','rx_overruns','tx_completed'):
        assert m.board.uart.ports[index][field]==counts[field]


@pytest.mark.parametrize('index',(0,1))
def test_original_helper_leaves_real_pending_rx_byte_and_does_not_enqueue_when_nonempty(controlled_library,index):
    m=controlled_library;sp,where,frame=prepare(m,index,nonempty=True)
    stop(m,0x214)
    assert m.cpu.reg(13)==sp and m.read(where,0x34)==frame
    assert bytes(m.board.uart.ports[index]['rx'])==b'Q'
    assert m.board.uart.ports[index]['rx_consumed']==0
    assert m.read(m.u32(0x03166AD0),1)==b'\0'


@pytest.mark.parametrize('change',('width','caller','saved-caller','return','state','slot',
    'selected','r6','status','vector','owner','cause','root','sentinel','code','lease'))
def test_foreign_irq_empty_helper_contexts_refuse_atomically(controlled_library,change):
    m=controlled_library;prepare(m);stop(m,0x03B716BC);sp=m.cpu.reg(13)
    if change=='caller':m.cpu.set_reg(14,0x03B4211B)
    elif change=='saved-caller':m.w32(sp+4,0)
    elif change=='return':m.w32(sp+0x1C,0)
    elif change=='state':m.cpu.set_reg(0,state(1))
    elif change=='slot':m.write(0x03163D82,b'\1')
    elif change=='selected':m.write(0x03163D88,b'\1')
    elif change=='r6':m.cpu.set_reg(6,0x06009200)
    elif change=='status':m.cpu.set_reg(5,0)
    elif change=='vector':m.w32(0x3C35C,0)
    elif change=='owner':m.board.interrupts.owners[21]='foreign'
    elif change=='cause':m.board.interrupts.causes&=~(1<<21)
    elif change=='root':m.w32(0x3C3F8,0x3C300)
    elif change=='sentinel':
        tcb=m.u32(0x2D30);m.w32(m.u32(tcb+0x18)+m.u32(tcb+0x1C)-12,0)
    elif change=='code':m.memory.write_code(0x03B42114,bytes(4))
    elif change=='lease':m.device_transaction=(m.board,BASES[0]+24,BASES[0]+25)
    def untouched():
        return (protected(m),deepcopy({k:v for k,v in vars(m.board.timers).items()if k not in ('trace','_machine')}),
            m.read(0x3BEFC,0x3FC),m.read(state(0),0x10DC))
    before=untouched()
    with pytest.raises(Trap):m.board.uart.read(BASES[0]+24,2 if change=='width'else 1)
    assert untouched()==before
