"""Controlled original UART drivers and RX rings, distinct from boot/AT service.

Inputs declare a native task, software ring and IRQ frame. Every UART access,
ring copy/commit and deferred request below is executed by original code. No
native return, UART reply or ring write is supplied by the host transport.
"""
from copy import deepcopy
import pytest
from unicorn import UC_HOOK_CODE

from ot756.uart import BASES, OWNERS, PHASE_SCALE, WIRE_CAPACITY
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_a800_serial import enter, stop, S, STACK, SIZE, TCB, RETURN, TX_SP
from test_ot756_card_channel_pulse import architecture
from test_ot756_external_link import advance_epoch


def state(index): return 0x031645E8+index*0x10DC


def configured(m,index=1):
    # Explicit native-pool prerequisites can be reused for the second bank;
    # they do not clear the first bank's hardware queues or interrupt levels.
    for a,v in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,TCB),(0x2D34,1)):
        m.w32(a,v)
    m.write(TCB,bytes(0x40));m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,bytes(SIZE));m.w32(STACK,0x03B476DD);m.w32(STACK+SIZE-0xC,0x03B80EF3)
    m.cpu.set_reg(10,STACK)
    m.write(state(index),bytes(0x10DC))
    enter(m,0x03B719A0,S+0x40,((0,index),(1,0x80),(2,0x80)),0x03B77DC1)
    stop(m,0x03B71A68)  # Original first prefix; allocation is outside this fixture.
    enter(m,0x03B71AB4 if index == 0 else 0x03B71AC4,S)
    stop(m,0x03B71ABA if index == 0 else 0x03B71ACA)
    enter(m,0x03B71AD2,S);stop(m,0x03B71B00)
    enter(m,0x03B71B06,S);stop(m,0x03B71B0C)
    assert [m.board.configuration[BASES[index]+o] for o in (8,12,16,20)] == [0x70,0,0x29,0x79]
    m.board.uart.validate_state()
    return m


def epoch(m,ticks):
    advance_epoch(m,ticks)


def tx(m,byte,index=1):
    enter(m,0x03B71904,TX_SP,((0,index),(1,byte)),RETURN|1)
    stop(m,RETURN)


def irq_frame(m,depth=1,bootstrap=False):
    # Original first IRQ saves the interrupted task's ARM frame separately and
    # switches to workspace3C2F8; a nested IRQ has an inline 0x34-byte ARM save.
    root=TX_SP-0x34
    if bootstrap:
        # Original base-zero bootstrap TCB convention, explicitly declared.
        m.write(0x1A3C,bytes(0x40));m.w32(0x1A3C+0x1C,0x400);m.w32(0x2D30,0x1A3C)
        root=0x26CC+0x400-0x34
    frame=(0x33).to_bytes(4,'little')+bytes(0x2C)+RETURN.to_bytes(4,'little')
    m.write(root,frame);m.w32(0x3C3F8,root)
    sp=0x3C2F8 if depth==1 else 0x3C2C4
    if depth>1:m.write(sp,frame)
    m.write(0x2D35,bytes((depth,)))
    return sp,root if depth==1 else sp,frame


def receive_irq(m,index=1,depth=1,bootstrap=False):
    # Use the actual original ring initializer and declared 128-byte ring.
    ring=state(index)+0x848
    enter(m,0x03B71214,TX_SP,((0,ring),(1,128),(2,1),(3,1)),RETURN|1)
    stop(m,RETURN)
    # Original deferred queue prerequisites, kept masked until explicitly drained.
    m.w32(0x03166AD0,0x031667C8)
    m.write(0x031667C8,bytes(0x184));m.write(0x0316694C,bytes(0x184))
    irq_sp,saved_sp,frame=irq_frame(m,depth,bootstrap)
    enter(m,0x14040+12*index,irq_sp,lr=0x214)
    stop(m,0x214)
    assert m.cpu.reg(13)==irq_sp and m.read(saved_sp,0x34)==frame
    return ring


def protected(m):
    return (architecture(m),m.read(STACK,SIZE),deepcopy(m.board.uart.ports),
            deepcopy(m.board.configuration),deepcopy(m.board.interrupts.snapshot()),
            m.board.timers.elapsed_ticks,m.board.timers.epochs,m.pending,m.device_transaction)


@pytest.mark.parametrize('index',(0,1))
def test_native_uart_tx_is_completed_wire_bytes_not_an_at_reply(controlled_library,index):
    m=configured(controlled_library,index);u=m.board.uart
    before=architecture(m);assert u.receive(index,b'')==0 and architecture(m)==before
    for byte in (0,0x41,0xFF):tx(m,byte,index)
    epoch(m,128)
    assert u.drain_tx(index,20)==bytes((0,0x41,0xFF))
    assert u.drain_tx(index,20)==b'' and not u.ports[index]['rx']
    assert u.ports[index]['tx_completed']==u.ports[index]['tx_drained']==3


@pytest.mark.parametrize('index',(0,1))
@pytest.mark.parametrize('depth',(1,2))
def test_original_rx_irq_copies_to_native_ring_and_requests_original_callback(controlled_library,index,depth):
    m=configured(controlled_library,index);u=m.board.uart;before=architecture(m)
    assert u.receive(index,b'AT\r')==3
    assert not u.ports[index]['rx'] and architecture(m)==before
    epoch(m,224)
    assert bytes(u.ports[index]['rx'])==b'AT\r'
    assert m.board.interrupts.causes&(1<<(24+2*index))
    ring=receive_irq(m,index,depth)
    assert m.read(ring+0x1A,3)==b'AT\r'
    assert m.u32(ring+4)==ring+0x1D and not u.ports[index]['rx']
    assert not m.board.interrupts.causes&(1<<(24+2*index))
    queue=m.u32(0x03166AD0)
    assert m.read(queue,1)==b'\x01' and m.u32(queue+8)==0x03B7152D
    assert m.u32(queue+12)==0 and m.board.interrupts.causes&(1<<19)
    # The original source19 handler executes that original deferred callback.
    hits=[]
    hook=m.uc.hook_add(UC_HOOK_CODE,lambda uc,pc,w,d:hits.append(pc),begin=0x03B7152C,end=0x03B7152C)
    callback_sp=m.cpu.reg(13);root=m.u32(0x3C3F8)
    root_frame=m.read(root,0x34);inline=m.read(callback_sp,0x34) if depth>1 else None
    try:
        enter(m,0x13924,callback_sp,lr=0x214);stop(m,0x214)
    finally:m.uc.hook_del(hook)
    assert hits==[0x03B7152C] and not m.board.interrupts.causes&(1<<19)
    assert m.read(root,0x34)==root_frame
    if inline is not None:assert m.read(callback_sp,0x34)==inline
    assert u.drain_tx(index,20)==b''  # The model never parses AT or fabricates OK.


def test_original_rx_irq_can_interrupt_native_base_zero_bootstrap_allocation(controlled_library):
    m=configured(controlled_library);u=m.board.uart
    assert u.receive(1,b'Q')==1;epoch(m,160)
    ring=receive_irq(m,bootstrap=True)
    assert m.read(ring+0x1A,1)==b'Q' and not u.ports[1]['rx']
    assert 0x26CC<=m.u32(0x3C3F8)<0x26CC+0x400


@pytest.mark.parametrize('change',('clock','enable'))
def test_wire_progress_pauses_and_resumes_without_catching_up_host_time(controlled_library,change):
    m=configured(controlled_library);u=m.board.uart
    assert u.receive(1,b'Q')==1
    epoch(m,10);phase=deepcopy(u.ports[1])
    if change=='clock':m.board.requested_clock_mask&=~8
    else:m.board.configuration[BASES[1]+20]&=~1
    epoch(m,1000)
    assert u.ports[1]==phase
    if change=='clock':m.board.requested_clock_mask|=8
    else:m.board.configuration[BASES[1]+20]|=1
    epoch(m,21);assert not u.ports[1]['rx']
    epoch(m,1);assert bytes(u.ports[1]['rx'])==b'Q'


def test_level_mask_and_gate_do_not_consume_pending_rx(controlled_library):
    m=configured(controlled_library);u=m.board.uart;bit=1<<26
    assert u.receive(1,b'12345678')==8;epoch(m,256)
    assert m.board.interrupts.causes&bit and not m.board.interrupts.pending_irq&bit
    snapshot=deepcopy(u.ports[1]);m.board.interrupts.mask&=~bit;m.board.interrupts.depth=1
    assert not m.board.interrupts.eligible_irq(m.cpu.cpsr)
    assert u.ports[1]==snapshot and m.board.interrupts.causes&bit
    m.board.interrupts.depth=0
    assert m.board.interrupts.eligible_irq(m.cpu.cpsr)
    m.board.interrupts.mask|=bit


def test_overrun_retains_old_fifo_bytes_and_sets_native_consumed_error(controlled_library):
    m=configured(controlled_library);u=m.board.uart
    assert u.receive(1,bytes(range(20)))==20;epoch(m,640)
    p=u.ports[1]
    assert bytes(p['rx'])==bytes(range(16)) and p['rx_overruns']==4 and p['errors']==4
    assert p['rx_accepted']==p['rx_arrived']==20
    u.validate_state()


@pytest.mark.parametrize('value',(True,1.0,-1,256))
def test_typed_native_data_store_rejects_atomically(controlled_library,value):
    m=configured(controlled_library);enter(m,0x03B71904,TX_SP,((0,1),(1,0x41)),RETURN|1)
    stop(m,0x03B71922);before=protected(m)
    with pytest.raises(Trap):m.board.uart.write(BASES[1],1,value)
    assert protected(m)==before


@pytest.mark.parametrize('change',('width','code','base','lease','irq-owner','clock-origin'))
def test_live_native_uart_guards_remain_atomic(controlled_library,change):
    m=configured(controlled_library);enter(m,0x03B71904,TX_SP,((0,1),(1,0x41)),RETURN|1)
    stop(m,0x03B71922)
    if change=='code':m.memory.write_code(0x03B71920,bytes(2))
    elif change=='base':m.cpu.set_reg(0,BASES[0])
    elif change=='lease':m.device_transaction=(m.board,BASES[1],BASES[1]+2)
    elif change=='irq-owner':m.board.interrupts.owners[26]='foreign'
    elif change=='clock-origin':m.board.uart.last_epoch+=1
    before=protected(m)
    with pytest.raises(Trap):m.board.uart.write(BASES[1],2 if change=='width' else 1,0x41)
    assert protected(m)==before


def test_host_queue_is_bounded_and_polling_does_not_clock_or_write_native_memory(controlled_library):
    m=configured(controlled_library);u=m.board.uart;before=(architecture(m),m.read(state(1),0x10DC),m.board.timers.elapsed_ticks)
    assert u.receive(1,b'X'*(WIRE_CAPACITY+1))==WIRE_CAPACITY
    assert u.receive(1,b'Y')==0
    assert (architecture(m),m.read(state(1),0x10DC),m.board.timers.elapsed_ticks)==before
    assert not u.ports[1]['rx']


def test_uart_address_dispatch_requires_exact_int_without_observing_cpu():
    from ot756.uart import UartChannels
    assert UartChannels.handles(BASES[0]) and UartChannels.handles(BASES[1]+32)
    for value in (float(BASES[0]),True,None,'0600A800'):
        assert UartChannels.handles(value) is False


@pytest.mark.parametrize('index',(0,1))
@pytest.mark.parametrize('depth',(1,2))
def test_original_buffered_transmitter_and_tx_irq_own_ring_backpressure(controlled_library,index,depth):
    m=configured(controlled_library,index);u=m.board.uart;ring=0x50000
    # Declared allocated ring ownership; its header/data producers are original.
    enter(m,0x03B71214,TX_SP,((0,ring),(1,64),(2,1),(3,1)),RETURN|1)
    stop(m,RETURN)
    payload=bytes(range(32))
    for value in payload:
        enter(m,0x03B71344,TX_SP,((0,ring),(1,value)),RETURN|1)
        stop(m,RETURN)
    m.w32(state(index)+0x28,ring)
    m.w32(state(index)+0x1068,25+2*index)
    irq_sp,saved_sp,frame=irq_frame(m,depth)
    # Same producer can execute in a native deferred callback's IRQ workspace.
    enter(m,0x13D7C,irq_sp,((0,index),),0x214)
    stop(m,0x214)
    sent=m.u32(ring)-(ring+0x1A)
    assert 1<=sent<len(payload) and u.ports[index]['tx_enqueued']==sent
    assert u.ports[index]['tx_shift'] is not None and len(u.ports[index]['tx'])==16
    assert m.read(saved_sp,0x34)==frame and m.cpu.reg(13)==irq_sp
    epoch(m,32*sent)
    assert u.drain_tx(index,64)==payload[:sent]
    # The genuine original TX-IRQ wrapper drains the remaining software ring.
    # Original dispatcher1E0..1F4 publishes the in-service source mask before
    # clearing CPSR.I and entering the wrapper. Declare that prerequisite for
    # this explicit handler fragment; retain its cause and all other sources.
    irq=m.board.interrupts;bit=1<<(25+2*index)
    irq.mask|=bit;entries=m.irq_entries
    assert irq.causes&bit and not irq.pending_irq&bit
    enter(m,0x03B71988+12*index,irq_sp,lr=0x214)
    assert not m.cpu.cpsr&0x80
    stop(m,0x214)
    assert (m.u32(ring)==m.u32(ring+4) and m.read(saved_sp,0x34)==frame
            and m.irq_entries==entries)
    epoch(m,32*len(payload))
    assert u.drain_tx(index,64)==payload[sent:]
    assert u.ports[index]['tx_enqueued']==u.ports[index]['tx_completed']==len(payload)


@pytest.mark.parametrize('change',('first-pointer','root-PC','root-mode','root-lifetime',
    'nested-PC','nested-mode','nested-depth','prefix-code','first-workspace'))
def test_actual_irq_frame_guards_reject_before_fifo_or_cpu_effects(controlled_library,change):
    m=configured(controlled_library);depth=2 if change.startswith('nested-') else 1
    sp,saved,frame=irq_frame(m,depth)
    enter(m,0x1404C,sp,lr=0x214);stop(m,0x13EBC)
    root=m.u32(0x3C3F8)
    if change=='first-pointer':m.w32(0x3C3F8,0x50000)
    elif change=='root-PC':m.w32(root+0x30,RETURN|1)
    elif change=='root-mode':m.w32(root,0x32)
    elif change=='root-lifetime':m.w32(STACK+SIZE-0xC,0)
    elif change=='nested-PC':m.w32(saved+0x30,RETURN|1)
    elif change=='nested-mode':m.w32(saved,0x30)
    elif change=='nested-depth':m.write(0x2D35,b'\x03')
    elif change=='prefix-code':m.memory.write_code(0x78,bytes(4))
    else:m.cpu.set_reg(13,m.cpu.reg(13)-4)
    before=protected(m),m.read(0x3BEFC,0x500)
    with pytest.raises(Trap):m.board.uart.read(BASES[1]+24,1)
    assert (protected(m),m.read(0x3BEFC,0x500))==before
