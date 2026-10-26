"""Controlled owned source0 fixtures; no phone boot, callback or wake claim.

The counter program is accepted by its real component. Dispatcher/task/ring
prerequisites are synthetic. The original wrapper fixture stops BEFORE native
notification BL16DA6, rather than fabricating event-queue initialization.
"""
from copy import deepcopy
from collections import deque
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import source0_timer as source0_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,save_state,load_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_queued_timer_active import program,advance_active
from test_ot756_frame_clock import first_status,retire
from test_ot756_flash_execute import until

STATUS,FIRST,POLL,S,STACK=0x0600400C,0x16BD8,0x16BEE,0x3C2E8,0x38000
BODY,HEADER,OUTPUT=0x3C2C8,0x3C2A0,0x3C2A8
H30,H38,H40=0x06006030,0x06006038,0x06006040
HIGH,LOW,HIGH_PC,LOW_PC=0x06006004,0x06006000,0x03B72062,0x03B72064
SHADOW,BUSY,SAVED30=0x03166B1C,0x03166ADC,0x03166AEA
FLAG,CACHE=0x03167EA4,0x03167EA8


def component(machine): return machine.board.source0_timer


def architecture(machine): return export_context(machine.cpu.save(),machine.cpu)


def at(machine,pc,sp,lr,registers=()):
    for register,value in ((8,0x3C2FC),(10,STACK),(13,sp),(14,lr),*registers):
        machine.cpu.set_reg(register,value)
    machine.board.interrupts.depth=0
    machine.cpu.branch(pc|1);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)


def setup_data(machine):
    # Explicit ordinary-RAM input/ring prerequisites; no received packet.
    machine.write(0x03163DCE,b'\0');machine.write(FLAG,b'\0\0');machine.w32(CACHE,0xA5A5A5A5)
    machine.write(0x03166AEC,b'\0');machine.write(0x03167ACF,b'\0')
    machine.write(0x03167AC8,b'\0\0')
    for address,value in ((0x03166E6C,0x03166E88),(0x03166E70,0x03167AC6),
            (0x03166E78,0x03166E88),(0x03166E54,0x03166E88)):
        machine.w32(address,value)


def seed_due(machine):
    program(machine,loaded=0)  # Actual component admission; no forged active/due dict.
    retire(machine);machine.board.queued_timer.observe_epoch();component(machine).observe_epoch()
    advance_active(machine,machine.board.queued_timer.active['due_ticks']-machine.board.timers.elapsed_ticks)
    # Complete the coincident source1 status using explicit protocol staging,
    # before starting the separate source0 service. No nested IRQ claim.
    first_status(machine);retire(machine)
    machine.board.queued_timer.observe_epoch();component(machine).observe_epoch()
    setup_data(machine)
    assert component(machine).phase=='due' and machine.board.queued_timer.due is not None
    return machine


@pytest.fixture
def source0(controlled_library): return seed_due(controlled_library)


def first_read(machine):
    """Synthetic already-pushed dispatcher frame; host read is not native LDRH."""
    machine.write(S,bytes(16));machine.w32(S+12,0x214)
    at(machine,FIRST,S,0x214,((4,0x06004000),))
    return machine.board.read(STATUS,2)


def original_entry(machine):
    machine.write(S,b'\xA5'*16)
    at(machine,0x16BD4,0x3C2F8,0x214,((4,0x11111111),(5,0x22222222),(7,0x06002800)))


def protected(machine):
    fields=lambda obj:deepcopy({k:v for k,v in vars(obj).items() if k not in ('machine','firmware')})
    return (architecture(machine),fields(component(machine)),fields(machine.board.queued_timer),
            machine.board.interrupts.snapshot(),machine.read(HEADER,0x58),machine.read(FLAG,8),
            machine.read(0x03166E54,0x34),machine.flash.snapshot(),machine.device_transaction)


def protocol_inputs(machine,*,before_last=False):
    """Only protocol/TOCTOU tests: every host-staged native result is explicit."""
    assert first_read(machine)==component(machine)._status_word()
    machine.cpu.set_reg(0,8);machine.cpu.branch((FIRST+2)|1)
    machine.write(SHADOW,component(machine)._status_word().to_bytes(2,'little'))  # Native wrapper STRH prerequisite.
    for offset,value in ((4,0),(0xC,0x06004000),(0x10,SHADOW),(0x1C,0x16BEF)):
        machine.w32(BODY+offset,value)
    machine.write(BUSY,b'\1')  # Native16C44 prerequisite.
    at(machine,0x16C48,BODY,0x16BEF,((0,0x06006020),(1,BUSY),(4,0),(5,0),(6,0),(7,0)))
    t1=machine.board.read(H30,2);machine.write(SAVED30,t1.to_bytes(2,'little'))
    machine.w32(0x3C2C0,0);machine.w32(0x3C2C4,0x16C51)
    at(machine,HIGH_PC,0x3C2C0,0x03B7885F,((0,0x06006000),))
    hi=machine.board.read(HIGH,2)
    at(machine,LOW_PC,0x3C2C0,0x03B7885F,((0,0x06006000),(1,hi)))
    lo=machine.board.read(LOW,2)
    machine.w32(CACHE,(hi<<16)|lo)  # NativeB78860 prerequisite.
    machine.w32(HEADER,0x03166E88);machine.w32(HEADER+4,0x155D1)
    for offset,value in ((0xC,0),(0x10,0),(0x14,0),(0x18,0),(0x1C,0x16C6B)):
        machine.w32(OUTPUT+offset,value)
    at(machine,0x03B7248C,HEADER,0x155D1,((0,OUTPUT),(1,0x06006020),(4,0x03166E88)))
    a=machine.board.read(H30,2)
    at(machine,0x03B7248E,HEADER,0x155D1,((0,OUTPUT),(1,0x06006020),(3,a)))
    b=machine.board.read(H38,2)
    at(machine,0x03B72494,HEADER,0x155D1,((0,OUTPUT),(1,b),(2,H40),(3,a)))
    machine.board.read(H40,2)
    at(machine,0x16DE2,BODY,0x16DC9,((0,0x06006020),))
    if before_last:return
    machine.board.read(H30,2)
    machine.write(BUSY,b'\0')  # Native16DEE prerequisite, not an endpoint effect.
    at(machine,POLL,S,0x16DC9,((4,0x06004000),(5,SHADOW)))


def test_default_idle_state_can_observe_quiet_epochs_without_arming(controlled_library):
    c=component(controlled_library)
    assert c.phase=='idle' and c.event is None and not c.history
    c.observe_epoch();c.validate_state();json.dumps(c.summary())


def test_first_status_requires_a_real_due_program_and_changes_no_cpu_ram_or_nor(source0):
    machine=source0
    machine.write(S,bytes(16));machine.w32(S+12,0x214)
    at(machine,FIRST,S,0x214,((4,0x06004000),))
    before=architecture(machine),machine.read(HEADER,0x58),machine.flash.snapshot()
    assert machine.board.read(STATUS,2)==8
    assert component(machine).phase=='ack-pending'
    assert (architecture(machine),machine.read(HEADER,0x58),machine.flash.snapshot())==before
    assert machine.board.interrupts.causes&1


@pytest.mark.parametrize('changed',('caller','gate','current-tcb','nesting','code','due','lease'))
def test_first_rejection_preserves_every_owner_and_event(source0,changed):
    machine=source0
    machine.write(S,bytes(16));machine.w32(S+12,0x214)
    at(machine,FIRST,S,0x214,((4,0x06004000),))
    if changed=='caller':machine.cpu.set_reg(14,0x218)
    elif changed=='gate':machine.board.interrupts.depth=1
    elif changed=='current-tcb':machine.w32(0x2D30,0)
    elif changed=='nesting':machine.write(0x2D35,b'\2')
    elif changed=='code':machine.memory.write_code(0x16BD4,b'\0\0')
    elif changed=='due':machine.board.queued_timer.due['due_ticks']+=1
    else:machine.device_transaction=(machine.board,STATUS,STATUS+2)
    before=protected(machine)
    with pytest.raises(Trap):machine.board.read(STATUS,2)
    assert protected(machine)==before


@pytest.mark.parametrize('address,width',((STATUS,4),(H30,1),(H38,4)))
def test_only_proven_halfword_widths_are_inputs(source0,address,width):
    before=protected(source0)
    with pytest.raises(Trap):component(source0).read(address,width)
    assert protected(source0)==before


def test_status_ack_needs_a_later_epoch_and_full_native_input_progress(source0):
    machine=source0;protocol_inputs(machine);c=component(machine)
    before=architecture(machine),machine.flash.snapshot(),machine.board.queued_timer.due.copy()
    assert machine.board.read(STATUS,2)==8
    assert (architecture(machine),machine.flash.snapshot(),machine.board.queued_timer.due)==before
    advance_active(machine,1)
    assert c.phase=='ack-ready' and not machine.board.interrupts.causes&1
    before=architecture(machine),machine.read(HEADER,0x58),machine.flash.snapshot()
    assert machine.board.read(STATUS,2)==0x8000
    assert (architecture(machine),machine.read(HEADER,0x58),machine.flash.snapshot())==before
    assert c.phase=='idle' and c.serviced==1 and machine.board.queued_timer.due is None
    assert machine.board.queued_timer.acknowledged_generation==c.history[-1]['generation']
    assert machine.board.queued_timer.active is not None


@pytest.mark.parametrize('boundary',(LOW_PC,LOW_PC+2,0x03B7248E,0x03B72490,0x03B72496))
def test_original_input_boundaries_archive_and_resume_without_cpu_repairs(source0,tmp_path,boundary):
    machine=source0;original_entry(machine)
    until(machine,boundary,budget=20,quantum=1000)
    if boundary==LOW_PC:
        assert component(machine).owns_timestamp_low()
        assert machine.board.frame_snapshot.pending is None
        json.dumps(component(machine).summary())
    before=architecture(machine),deepcopy(component(machine).summary())
    path=tmp_path/f'native-{boundary:X}.ppst';save_state(machine,path)
    restored=load_state(machine,path)
    assert (architecture(restored),component(restored).summary())==before
    until(restored,0x16DA6,budget=20,quantum=1000)
    assert restored.cpu.reg(0)==1 and restored.cpu.reg(1)==0
    assert component(restored).inputs['header']==3
    assert restored.board.queued_timer.due is not None
    assert restored.board.queued_timer.acknowledged_generation==0


def test_original_wrapper_writes_header_and_stops_before_notification(source0):
    machine=source0;original_entry(machine);before=machine.flash.snapshot()
    until(machine,0x16DA6,budget=20,quantum=1000)
    c=component(machine);f=c.handler['frame_number']
    expected=f.to_bytes(4,'little')+bytes((f%51,f%26))+(f//1326).to_bytes(2,'little')+bytes((f%104,f%102))+bytes(4)
    assert machine.read(0x03166E88,14)==expected
    assert machine.u32(CACHE)==f and machine.read(BUSY,1)==b'\1'
    assert machine.cpu.reg(0)==1 and machine.cpu.reg(1)==0
    assert c.serviced==0 and machine.board.queued_timer.due is not None
    after=machine.flash.snapshot()
    assert {k:v for k,v in after.items() if k!='elapsed_ticks'}=={k:v for k,v in before.items() if k!='elapsed_ticks'}


@pytest.mark.parametrize('frame',(13,26,51,104,1326,0x296FFF,0x297000))
def test_original_header_decodes_virtual_fields_at_independent_wraps(source0,frame):
    machine=source0
    advance_active(machine,(frame-machine.board.frame_clock.frames)*1024)
    first_status(machine);retire(machine)
    machine.board.queued_timer.observe_epoch();component(machine).observe_epoch()
    original_entry(machine);until(machine,0x16DA6,budget=20,quantum=1000)
    f=frame%0x297000
    data=machine.read(0x03166E88,10)
    assert int.from_bytes(data[:4],'little')==f
    assert (data[4],data[5],int.from_bytes(data[6:8],'little'),data[8],data[9])==(
        f%51,f%26,f//1326,f%104,f%102)


def test_retired_service_and_counter_ack_do_not_reopen_expired_irq_or_ring(source0,monkeypatch):
    machine=source0;protocol_inputs(machine);advance_active(machine,1)
    assert machine.board.read(STATUS,2)==0x8000
    # The protocol callback did not execute a POP; leave the known boundary
    # explicitly before inspecting only retired scalar ownership.
    at(machine,0x50000,0x38E80,0x50001)
    machine.write(HEADER,b'R'*0x58);machine.write(0x1B7C,b'R'*0x40)
    machine.write(0x03166E54,b'R'*0x34);machine.w32(0x2D30,0)
    original=machine.read
    def bounded(address,size):
        assert not any(address<end and start<address+size for start,end in
                       ((HEADER,HEADER+0x58),(0x1B7C,0x1BBC),(0x03166E54,0x03166E88)))
        return original(address,size)
    monkeypatch.setattr(machine,'read',bounded)
    component(machine).validate_state();machine.board.queued_timer.validate_state()
    json.dumps(component(machine).summary())


def test_aged_scalar_grammar_rejects_more_services_than_program_generations(source0):
    machine=source0;c=component(machine)
    start_ticks,start_epoch=c.last_ticks,c.last_epoch
    for _ in range(70):advance_active(machine,1)
    # Isolated retired-journal grammar fixture, not a forged counter/IRQ graph.
    records=[]
    for index,generation in enumerate(range(9,41)):
        ticks=start_ticks+2*index;epoch=start_epoch+2*index
        frame=(ticks-machine.board.frame_clock.arm['ticks'])//1024
        records.append(dict(kind='queued25',deadline_generation=0,generation=generation,tcb=0x1B7C,frame_count=frame,
            frame_number=frame%0x297000,first_ticks=ticks,first_epoch=epoch,
            retired_ticks=ticks+1,retired_epoch=epoch+1,status_first=8,status_final=0x8000))
    c.phase='idle';c.kind=None;c.counter_program=None;c.event=c.handler=c.inputs=c.ack=c.receipt=None
    c.generation=c.queued_acknowledged_generation=40;c.serviced=33;c.history=deque(records,maxlen=32)
    machine.board.interrupts.set_source(0,False,owner=source0_module.OWNER)
    c._structure()
    c.serviced=100
    with pytest.raises(Trap):c._structure()


@pytest.mark.parametrize('boundary',(FIRST,0x16C48,HIGH_PC,LOW_PC,0x03B72494,0x16DE2,POLL))
def test_unretired_accepted_host_read_is_not_a_resumable_archive(source0,tmp_path,boundary):
    machine=source0
    if boundary==0x16DE2:
        protocol_inputs(machine,before_last=True);address=H30
    elif boundary==POLL:
        protocol_inputs(machine);advance_active(machine,1);address=STATUS
    else:
        original_entry(machine);until(machine,boundary,budget=20,quantum=1000)
        address={FIRST:STATUS,0x16C48:H30,HIGH_PC:HIGH,LOW_PC:LOW,0x03B72494:H40}[boundary]
    machine.board.read(address,2)  # Real acceptance; original LDRH remains unretired.
    before=protected(machine)
    with pytest.raises(ValueError):component(machine).validate_state()
    path=tmp_path/f'unretired-{boundary:X}.ppst';save_state(machine,path)
    with pytest.raises(ValueError):load_state(machine,path)
    assert protected(machine)==before


def test_foreign_low_leaf_has_no_source0_archive_ownership(source0):
    first_read(source0)
    at(source0,LOW_PC,0x3C2C0,0x03B7885F,((0,0x06006000),(1,0)))
    before=protected(source0)
    assert not component(source0).owns_timestamp_low()
    with pytest.raises(ValueError):source0.board.frame_snapshot.validate_state()
    assert protected(source0)==before


def test_old_source0_policy_is_rejected_before_replacement_construction(source0,tmp_path,monkeypatch):
    path=tmp_path/'old-source0.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(source0_module,'POLICY','ot756-obsolete-source0')
        save_state(source0,path)
    def forbidden(*args):pytest.fail('obsolete source0 policy reached construction')
    monkeypatch.setattr(state_module,'construct',forbidden)
    with pytest.raises(ValueError):load_state(source0,path)
