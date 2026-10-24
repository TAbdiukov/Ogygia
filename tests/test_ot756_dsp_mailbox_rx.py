"""Controlled original A8 RX fragments; no reset, DSP execution or UI claim.

Native registration/request-side fragments precede the retained real two-TX
publication/ACK prefix. Their caller/table prerequisites are synthetic. The
source0 dispatcher, receive header/bank copy, control ACK and deferred tail run
original instructions. A separate parser fragment stops before its application
callback; no scheduler/task wake is fabricated or claimed.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_dsp_mailbox_txready import accepted_prefix, service, irq_entry, STACK, SIZE
from test_ot756_flash_execute import until


STATUS, CONTROL, HEADER, WINDOW = 0x0600400C, 0x06004000, 0x06003800, 0x06003804
FLAG, SELECTOR, AVAILABLE, CALLBACK = 0x5038, 0x031697CE, 0x031697CF, 0x031697C4
REGISTRATION, REG_TABLE, SEQUENCE = 0x0316980C, 0x031697D0, 0x03167ACC
APP, APP_BUFFER, POINTERS = 0x031697F8, 0x50140, 0x50120
WORDS, WIRE = (0x02A8,0x0006), b'\xA8\x02\x06\0'
RETURN, HOST_SP = 0x50000, 0x39E00


def architecture(m):
    result = export_context(m.cpu.save())
    result['cp15'] = {name:m.uc.reg_read(UC_ARM_REG_CP_REG, reg) for name,reg in CP15.items()}
    return result


def protected(m):
    fields = lambda obj:deepcopy({k:v for k,v in vars(obj).items()
                                  if k not in ('machine','firmware','trace')})
    return (architecture(m),tuple(fields(c) for c in (m.board.dsp_mailbox,m.board.source0_timer,
            m.board.frame_clock,m.board.queued_timer,m.board.deadline_timer)),
            deepcopy(m.board.interrupts.snapshot()),m.read(0x03166E20,0xD00),
            m.read(0x0316979C,0x90),m.read(FLAG,1),m.read(0x3C270,0x8C),
            m.device_transaction,m.pending,m.board.timers.elapsed_ticks,m.board.timers.epochs)


def entry(m, pc, registers=(), *, sp=HOST_SP, lr=RETURN|1):
    # Explicit entry between controlled fragments, never after load repair.
    for register,value in ((13,sp),(14,lr),*registers):m.cpu.set_reg(register,value)
    m.cpu.branch(pc|1);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)


def native_request(m):
    # Synthetic empty native registration table. Original B4D41C itself stores
    # opcodeA8 and its original parser pointer; no callback is invoked here.
    m.w32(REGISTRATION,REG_TABLE)
    m.write(REG_TABLE,bytes.fromhex('ff00a5a500000000')*5)
    entry(m,0x03B4D41C,((0,POINTERS),(1,0xA8),(2,0x03B4D261)))
    until(m,RETURN,quantum=1000)
    assert m.u32(POINTERS)==0 and m.read(REG_TABLE,2)==b'\xA8\0'
    assert m.u32(REG_TABLE+4)==0x03B4D261
    # Original initialization tail writes native availability1. Then original
    # request code clears it, sets5038 and stores the selector/client pointer.
    entry(m,0x03B4D31C,((7,0x031697CC),))
    until(m,0x03B4D320,quantum=1000)
    assert m.read(AVAILABLE,1)==b'\1'
    entry(m,0x03B4D218,((0,0x03B4D02B),(1,6),(2,0xFF)))
    until(m,0x03B4D250,quantum=1000)  # Before original enqueue; separate TX fixture follows.
    assert m.read(FLAG,1)[0]&1 and m.read(SELECTOR,2)==b'\6\0'
    assert m.u32(CALLBACK)==0x03B4D02B
    assert m.u32(0x031699C4)==0  # A8 forwarding-filter bit100 is not RX admission.
    # Empty incoming-ring byte cursor is an initial ring prerequisite, before
    # any publications. Later positions are advanced only by original1568C.
    m.w32(0x03166E58,0x03166E96)


def advance(m,ticks):
    m.board.timers.advance(ticks)
    m.board.free_counter_alarm.observe_epoch();m.board.frame_clock.observe_epoch()
    m.board.source1_sample.observe_epoch();m.board.deadline_timer.observe_epoch()
    m.board.queued_timer.observe_epoch();m.board.dsp_mailbox.observe_epoch()
    m.board.source0_timer.observe_epoch()
    m.board.card_channel_transport.advance(
        m.board.timers.elapsed_ticks,m.board.timers.epochs)
    m.board.uart.advance(m.board.timers.elapsed_ticks,m.board.timers.epochs)


def prefix(m):
    # Original B466FC initializer installs all three default callbacks.
    # The retained TX fixture installs only slot0; RX also consumes slot1.
    entry(m,0x03B46746,((0,1),))
    until(m,RETURN,quantum=1000)
    assert m.u32(0x031667B0+0x10)==0x03B46805
    native_request(m)
    service(accepted_prefix(m,pre_flag20=False))
    until(m,0x214,budget=30,quantum=1000)
    box=m.board.dsp_mailbox
    assert (box.published,box.sequence,box.ready_serviced)==(2,2,1)
    assert m.read(FLAG,1)[0]&1 and m.read(SEQUENCE,1)==b'\2'
    # Consume only old outgoing-only software headers with original1568C.
    # No received payload is supplied by the fixture and no queue is reset.
    m.write(0x2D35,b'\0')  # Separate task fragment; no IRQ epilogue claim.
    entry(m,0x1568C,((0,POINTERS),(1,POINTERS+4)),sp=STACK+SIZE-0x80)
    until(m,RETURN,quantum=1000)
    assert m.u32(POINTERS)==m.u32(POINTERS+4)==0
    assert m.u32(0x03166E54)==m.u32(0x03166E78)
    if box.rx_generation==0:box.observe_epoch()  # Arm after the diagnostic stop has cleared.
    if box.rx_phase=='armed':
        clock=m.board.timers.elapsed_ticks,m.board.timers.epochs
        box.observe_epoch()
        assert box.rx_event is None and (m.board.timers.elapsed_ticks,m.board.timers.epochs)==clock
        advance(m,1)  # A distinct positive epoch, never a ready result/flag write.
    assert box.rx_generation==1 and box.rx_event is not None
    assert m.board.source0_timer.kind=='mailbox-rx' and m.board.interrupts.causes&1
    # Retain the original controlled prefix's source1 mask; RX enables none.
    assert m.board.interrupts.mask==(1<<19)|1
    irq_entry(m)
    return m


def receive(m,boundary=0x16BF0):
    if boundary=='bank2':
        until(m,0x03B5D20E,budget=30,quantum=1000)
        assert m.cpu.reg(2)==1
        assert m.run(1,quantum=1)=='budget_exhausted'  # Original first STRH only.
        until(m,0x03B5D20E,budget=30,quantum=1000)
        assert m.cpu.reg(2)==0
    else:until(m,boundary,budget=30,quantum=1000)
    return m


def complete(m):
    until(m,0x16BF0,budget=30,quantum=1000)
    box,source=m.board.dsp_mailbox,m.board.source0_timer
    assert (box.published,box.sequence,box.rx_generation,box.rx_serviced)==(2,2,1,1)
    assert box.rx_phase=='retired' and box.rx_event is None and box.rx_owner is None
    assert (source.phase,source.rx_serviced,source.rx_acknowledged_generation)==('idle',1,1)
    assert source.history[-1]['kind']=='mailbox-rx'
    assert (source.history[-1]['status_first'],source.history[-1]['status_final'])==(2,0x8000)
    assert m.read(SEQUENCE,1)==b'\3' and m.read(FLAG,1)[0]&1
    assert m.board.interrupts.causes&(1<<19) and m.board.interrupts.mask&(1<<19)
    assert not m.board.interrupts.causes&1


def test_original_irq_receives_two_words_and_native_ack_preserves_other_cause(controlled_library):
    m=prefix(controlled_library);receive(m,0x16C96)
    header=m.u32(0x03166E7C);output=header+0xE
    assert m.read(output,4)==WIRE and m.read(header+0xC,2)==b'\2\2'
    assert m.cpu.reg(0)==1 and m.board.dsp_mailbox.rx_phase=='acknowledged'
    complete(m)


@pytest.mark.parametrize('boundary',(0x16C76,0x15458,0x15476,0x03B5D20E,'bank2',0x16C96,0x16BEE,0x16BF0))
def test_actual_receive_boundaries_archive_and_resume_returned_replacement(controlled_library,tmp_path,boundary):
    m=receive(prefix(controlled_library),boundary)
    before=protected(m);old=m;path=tmp_path/'CONTROLLED-original-a8-rx.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    complete(m)
    assert protected(old)==before


@pytest.mark.parametrize('changed',('sequence','width','window-index','foreign-lease'))
def test_generic_rx_registers_keep_bus_fences_without_software_context_permissions(controlled_library,changed):
    m=prefix(controlled_library)
    site=0x15456 if changed=='sequence' else 0x03B5D20C
    receive(m,site)
    if changed=='sequence':m.write(SEQUENCE,b'\3')
    elif changed=='window-index':m.cpu.set_reg(1,WINDOW+4)
    elif changed=='foreign-lease':m.device_transaction=(m.board,CONTROL,CONTROL+2)
    address=HEADER if changed=='sequence' else WINDOW
    before=protected(m)
    if changed in ('width','foreign-lease'):
        with pytest.raises(Trap):m.board.read(address,4 if changed=='width' else 2)
        assert protected(m)==before
    else:
        # Software sequence/registers are consumers, not hardware permissions.
        value=m.board.read(address,2)
        assert value==(0x0202 if changed=='sequence' else WORDS[0])
        after=protected(m)
        assert after[0]==before[0] and after[2:]==before[2:]
        # No native continuation is claimed from these deliberately changed inputs.



def test_native_registered_parser_clears5038_before_application_callback(controlled_library):
    m=prefix(controlled_library);complete(m)
    output=m.u32(0x03166E7C)+0xE
    assert m.read(output,4)==WIRE and m.read(FLAG,1)[0]&1
    # Separate original receive-ring copy and registered parser fragments.
    # An empty13-word application ring is explicit; no message/task is made.
    for offset,value in ((0,13),(4,APP_BUFFER),(8,APP_BUFFER),(0xC,APP_BUFFER),(0x10,APP_BUFFER)):
        m.w32(APP+offset,value)
    m.w32(POINTERS,output);m.write(APP_BUFFER,b'\xA5'*26)
    m.write(0x2D35,b'\0')  # Controlled ordinary fragment after handler fixture.
    entry(m,0x03B4D35C,((0,POINTERS),(1,1)))
    until(m,0x03B4D3E6,quantum=1000)  # Before native notification allocation.
    assert m.read(APP_BUFFER,4)==WIRE and m.u32(APP+0xC)==APP_BUFFER+4
    entry(m,0x03B4D4AA)
    until(m,0x03B4D296,quantum=1000)  # Native dispatcher calls A8; stop before saved callback.
    assert not m.read(FLAG,1)[0]&1 and m.read(SELECTOR,2)==b'\6\1'
    assert m.cpu.reg(4)==0 and m.u32(0x031699C4)==0
