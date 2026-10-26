"""Controlled original port fragments and explicit device epochs, never boot.

The resource lookup between IRQ installation and processor launch is omitted:
launch is a separate native fragment with declared bus operands. No firmware
return, task wake, IRQ vector, readiness byte or callback result is fabricated.
"""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756.external_link import (STATUS, STREAM, INDEX, DATA, SOURCE, OWNER,
                                 BOOT_SEGMENTS, POLICY, FIRMWARE_WORDS)
from ot756.machine import OT756Machine, COPY_RANGES
from ot756.profile import OT756Profile
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_external_port import controlled_native_configuration, native_probe_context

RETURN, STACK, PACKET = 0x50000, 0x51000, 0x52000


def until(m,address,*,budget=20,quantum=100):
    """A controlled pre-instruction stop without an implicit board epoch."""
    stopped=[]
    def stop(uc,pc,width,data):
        stopped.append(pc);uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=address,end=address)
    try:
        m.cpu.run(budget*quantum)
        assert stopped==[address] and m.pending is None
    finally:m.uc.hook_del(hook)


def half(m,address,value):
    m.write(address,value.to_bytes(2,'little'))


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,register) for name,register in CP15.items()}
    return result


def start(m,pc,registers=()):
    # CPU.I deliberately masks automatic exception entry; source10's native
    # vector installation/unmask and its latched device cause remain visible.
    m.uc.reg_write(UC_ARM_REG_CPSR,0xB3)
    m.cpu.set_reg(13,STACK);m.cpu.set_reg(14,RETURN|1)
    for register,value in registers:m.cpu.set_reg(register,value)
    m.cpu.branch(pc|1)


@pytest.fixture
def link_machine(firmware,tmp_path):
    m=OT756Machine(firmware,OT756Profile(virtual_external_port=True),
                   output=tmp_path/'controlled',fresh=True,read_only=True)
    m.remap()
    for destination,source,size in COPY_RANGES:
        m.memory.write_code(destination,m.firmware.data[source:source+size])
    m.memory.write_code(RETURN,b'\xfe\xe7')
    controlled_native_configuration(m)
    m.uc.reg_write(UC_ARM_REG_CPSR,0xB3)
    native_probe_context(m)
    until(m,0x03B24E6A,budget=10,quantum=10)
    assert m.cpu.reg(0)==1  # Original helper converted the virtual raw bit8.
    assert m.board.external_port.stage=='available'
    assert m.board.external_link.phase=='probe'
    return m


def installed(m):
    # Original success branch, ACK and all9 native upload segments. Stop before
    # the unrelated resource1D05 lookup, whose result is not supplied here.
    until(m,0x03B24E88,budget=200,quantum=1000)
    link=m.board.external_link
    assert link.boot_words==sum(n for _,n,_ in BOOT_SEGMENTS)==2946
    assert link.boot_segment==9 and link.transfer is None
    assert m.u32(0x3C330)==0x03B24CE7
    assert not m.board.interrupts.mask&(1<<SOURCE)
    assert m.cpu.reg(4)==0x300  # Original BBA244 descriptor return.
    return m


def launched(m):
    installed(m)
    # Separate original007F launch fragment, retaining the real descriptor
    # result. No lookup return or missing intermediate RAM store is invented.
    start(m,0x03B24EA6,((1,INDEX),(2,DATA),(4,m.cpu.reg(4))))
    until(m,0x03B24EAC,budget=10,quantum=10)
    assert m.board.external_link.phase=='started'
    assert len(m.board.external_link.pending)==1
    return m


def advance_epoch(m,ticks=1):
    """Explicit device time in Machine.run order; no CPU or work-counter step."""
    b=m.board
    b.timers.advance(ticks)
    b.free_counter_alarm.observe_epoch();b.frame_clock.observe_epoch()
    b.source1_sample.observe_epoch();b.deadline_timer.observe_epoch()
    b.queued_timer.observe_epoch();b.dsp_mailbox.observe_epoch()
    if m.profile.virtual_external_port:b.external_link.observe_epoch()
    b.sound.observe_epoch()
    b.source0_timer.observe_epoch()
    b.source0_sample.observe_epoch()
    m.flash.advance(ticks);b.serial.advance(ticks)
    b.power.advance(ticks);b.startup_sample.advance(ticks)
    m.board.card_channel_transport.advance(
        m.board.timers.elapsed_ticks,m.board.timers.epochs)
    m.board.uart.advance(m.board.timers.elapsed_ticks,m.board.timers.epochs)


def publish(m):
    # Explicit coherent clock API: a read never advances device time.
    advance_epoch(m)
    assert m.board.external_link.event['code']==1
    assert m.board.interrupts.causes&(1<<SOURCE)
    return m


def protected(m):
    timers=m.board.timers
    return (architecture(m),deepcopy(m.board.external_link.summary()),
            deepcopy(m.board.interrupts.snapshot()),
            (timers.counter,timers.elapsed_ticks,timers.epochs,timers.service_writes,
             deepcopy(timers.configuration)),
            m.read(PACKET,0x80),m.flash.snapshot(),m.device_transaction)


def test_original_upload_and_irq_install_do_not_write_ready_or_signal_a_wait(link_machine):
    m=installed(link_machine);link=m.board.external_link
    assert m.read(0x0315F6E8,1)==b'\0'
    assert link.commands==link.notifications==0 and not link.pending
    assert not m.board.interrupts.causes&(1<<SOURCE)
    assert link.summary()['policy']==POLICY
    assert not m.flash.path.exists()
    link.validate_state()


def test_launch_requires_future_epoch_and_native_irq_ack_preserves_packet(link_machine):
    m=launched(link_machine);link=m.board.external_link
    before=deepcopy(link.summary()),m.board.interrupts.causes
    link.observe_epoch()
    assert (link.summary(),m.board.interrupts.causes)==before
    publish(m)
    # The genuine IRQ helper ACKs0909 and reads status0; stop before deferred
    # queue insertion. The original packet remains for its later consumer.
    start(m,0x03B24CE6)
    until(m,0x03B24D16,budget=10,quantum=50)
    assert not m.board.interrupts.causes&(1<<SOURCE)
    assert link.event==dict(code=1,words=[0],cursor=0,
                           ticks=link.event['ticks'],epoch=link.event['epoch'])
    assert m.read(0x0315F6E8,1)==b'\0'


@pytest.mark.parametrize('boundary',(0x03B24E88,0x03B24EAC))
def test_actual_upload_and_launch_boundaries_restore_replacement(link_machine,tmp_path,boundary):
    m=installed(link_machine) if boundary==0x03B24E88 else launched(link_machine)
    before=protected(m);path=tmp_path/f'{boundary:x}.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    assert protected(m)==before
    restored.board.external_link.validate_state()
    if boundary==0x03B24EAC:publish(restored)


def test_original_event_stream_copy_and_ack_use_owned_virtual_packet(link_machine):
    m=publish(launched(link_machine));link=m.board.external_link
    # Native event copy wrapper consumes one halfword into its declared output.
    half(m,PACKET,1);half(m,PACKET+0x40,1);half(m,PACKET+4,0xA5A5)
    start(m,0x03BBA458,((0,PACKET),))
    until(m,RETURN,budget=10,quantum=100)
    assert m.read(PACKET+4,2)==b'\0\0' and link.event['cursor']==1
    # Original reset/loader event-ACK fragment, not a host packet retirement.
    start(m,0x03B252B0,((5,0x3FC0),))
    until(m,0x03B252BE,budget=10,quantum=20)
    assert link.event is None and link.response_code==1
    half(m,PACKET+0x40,0)
    start(m,0x03BBA418,((0,PACKET),))
    until(m,RETURN,budget=10,quantum=100)
    assert link.response_code is None and link.event_responses==1
    assert m.read(0x0315F6E8,1)==b'\0'


@pytest.mark.parametrize('changed',('width','mode','address','operand','code','lease'))
def test_native_unknown_bus_context_rejects_before_owned_effects(link_machine,changed):
    m=link_machine
    # Enter the real initialACK store with explicit original operands.
    m.cpu.branch(0x03B24E72|1);m.cpu.set_reg(0,0x0909);m.cpu.set_reg(1,STATUS)
    address,width,value=STATUS,2,0x0909
    if changed=='width':width=1
    elif changed=='mode':m.uc.reg_write(UC_ARM_REG_CPSR,0xB2)
    elif changed=='address':address=STATUS+2
    elif changed=='operand':m.cpu.set_reg(0,0x0908)
    elif changed=='code':m.memory.write_code(0x03B24E72,b'\0\0')
    else:m.device_transaction=(m.board,STATUS+4,STATUS+6)
    before=protected(m)
    with pytest.raises(Trap):m.board.external_link.write(address,width,value)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('pending','history'))
def test_live_and_history_payloads_reject_boolean_success_aliases(link_machine,changed):
    m=launched(link_machine);link=m.board.external_link
    if changed=='pending':link.pending[0]['words']=[False]
    else:
        publish(m)
        link.history[-1]['words']=[False]
    before=protected(m)
    with pytest.raises(ValueError):link.validate_state()
    assert protected(m)==before


@pytest.mark.parametrize('phase',('reset','probe'))
def test_index_before_native_probe_ack_rejects_without_partial_state(link_machine,phase):
    m=link_machine
    if phase=='reset':
        m=m.reset()
        m.remap()
        for destination,source,size in COPY_RANGES:
            m.memory.write_code(destination,m.firmware.data[source:source+size])
    assert m.board.external_link.phase==phase
    start(m,0x03BBA0C8,((0,0x3F80),(1,INDEX)))
    before=protected(m)
    with pytest.raises(Trap,match='before original available-probe acknowledgement'):
        m.board.external_link.write(INDEX,2,0x3F80)
    assert protected(m)==before


def command_boundary(m,opcode,mode=1):
    """Controlled device boundary, not a bootstrap or second-upload fixture."""
    link=m.board.external_link
    # Complete the native startup event protocol, without its application callback.
    publish(launched(m))
    start(m,0x03B24CE6)
    until(m,0x03B24D16,budget=10,quantum=50)
    half(m,PACKET,1);half(m,PACKET+0x40,1)
    start(m,0x03BBA458,((0,PACKET),));until(m,RETURN,budget=10,quantum=100)
    start(m,0x03B252B0,((5,0x3FC0),));until(m,0x03B252BE,budget=10,quantum=20)
    half(m,PACKET+0x40,0)
    start(m,0x03BBA418,((0,PACKET),));until(m,RETURN,budget=10,quantum=100)
    args={2:[1,0x6651],0x62:[mode],0x66:[],0x67:[5,1]}[opcode]
    if opcode!=2:
        # Declared post-upload device state; these cases exercise native reply
        # consumption and both clears, not the omitted91729-word transfer.
        link.firmware_words=FIRMWARE_WORDS;link.commands=1
    half(m,PACKET,opcode);half(m,PACKET+2,0);half(m,PACKET+0x40,len(args))
    for i,v in enumerate(args):half(m,PACKET+4+2*i,v)
    start(m,0x03BBA394,((0,PACKET),));until(m,RETURN,budget=10,quantum=100)
    advance_epoch(m)
    assert link.reply['code']==opcode
    start(m,0x03B24CE6);until(m,0x03B24D16,budget=10,quantum=50)
    return m


@pytest.mark.parametrize('opcode,entry,stop',((2,0x03B25324,0x03B2534E),
    (0x62,0x03B251BE,0x03B251EA),(0x66,0x03B25000,0x03B2502C),
    (0x67,0x03B25F34,0x03B25F60)))
def test_original_reply_reader_and_parent_both_clear_consumed_packet(link_machine,opcode,entry,stop):
    m=command_boundary(link_machine,opcode);link=m.board.external_link
    if opcode==2:half(m,STACK+0x48,2)
    start(m,entry,((7,FIRMWARE_WORDS),))
    until(m,stop,budget=20,quantum=100)
    assert link.reply is None and not link.irq_asserted
    if opcode==0x62:
        assert [(p['kind'],p['code'],p['words']) for p in link.pending]==[('event',0x63,[0,1])]
    else:assert not link.pending
    assert link.firmware_words==(0 if opcode==2 else FIRMWARE_WORDS)
    assert int.from_bytes(m.read(m.cpu.reg(13)+(0x44 if opcode==2 else 0x40),2),'little')==(0 if opcode==2 else 1)
    if opcode!=2:assert m.read(m.cpu.reg(13)+4,2)==b'\0\0'
    link.validate_state()


@pytest.mark.parametrize('changed',('caller','opcode','length','stack_extent'))
def test_empty_reply_clear_rejects_unknown_parent_receipt(link_machine,changed):
    m=command_boundary(link_machine,2);link=m.board.external_link
    half(m,STACK+0x48,2);start(m,0x03B25324,((7,FIRMWARE_WORDS),))
    until(m,0x03B2534C,budget=20,quantum=100)
    assert link.reply is None
    if changed=='caller':m.cpu.set_reg(14,0x03B2659B)
    elif changed=='opcode':half(m,STACK+4,0x62)
    elif changed=='length':half(m,STACK+0x44,1)
    else:
        from ot756.machine import MAIN_RAM_END
        m.cpu.set_reg(13,MAIN_RAM_END-4)
    before=protected(m)
    with pytest.raises(Trap):link.write(DATA,2,0)
    assert protected(m)==before
