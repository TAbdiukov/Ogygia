"""Back-to-back native Source0 services after a real final poll.

Controlled installer/task/dispatcher and empty software-ring prerequisites use
retained fixtures. Original PUSH/body/collector/notification/final LDRH/POP run;
no complete IRQ vector/exception-return or application callback delivery claim.
The second prologue runs CPU-only, without a new board epoch or observer call.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_source0_arbitration import pair,initialize_deferred,native_service,fields,CONTROLLER
from test_ot756_deadline18_active import due,advance_all
from test_ot756_source0_timer import original_entry,FIRST,POLL,STATUS,S
from test_ot756_mailbox_demand import architecture
from test_ot756_flash_execute import until


def clock_work(m):
    b=m.board
    return (m.quanta,b.timers.elapsed_ticks,b.timers.epochs,b.frame_clock.last_ticks,
        b.frame_clock.last_epoch,b.frame_clock.frames,m.flash.elapsed_ticks,
        b.serial.elapsed_ticks,b.serial.epochs)


def protected(m):
    b=m.board
    return (architecture(m),tuple(fields(x) for x in (b.source0_timer,b.queued_timer,
        b.deadline_timer,b.dsp_mailbox,b.frame_clock)),b.interrupts.snapshot(),
        m.read(0x3C2A0,0x58),m.read(CONTROLLER,0x40),m.flash.snapshot(),
        clock_work(m),m.device_transaction)


def post_ack_handoff(m,*,first='deadline18',pending='queued25',stage='post-poll',extra_ready=False):
    """Real first ACK, with an independent accepted peripheral event still due."""
    if pending=='mailbox-tx':
        assert first=='deadline18'
        m.profile=replace(m.profile,counter_ticks_per_opportunity=1,virtual_dsp_mailbox=True)
        due(m)
    else:
        assert (first,pending) in (('deadline18','queued25'),('queued25','deadline18'))
        pair(m,loaded=0 if first=='queued25' else 1)
    initialize_deferred(m)
    m.write(0x03167ACD,b'\0')  # Explicit empty native mailbox ring input.
    if pending=='mailbox-tx' or extra_ready:
        m.profile=replace(m.profile,virtual_dsp_mailbox=True)
        m.board.write(0x06004008,2,0)  # Actual generic transport demand.
        advance_all(m,1)
        m.board.dsp_mailbox.observe_epoch()
        assert m.board.dsp_mailbox.ready_event is not None
    s=m.board.source0_timer
    assert s.kind==first
    original_entry(m);until(m,POLL,budget=30,quantum=1000)
    assert s.inputs['header']==3 and s.inputs['last30']
    if s.phase=='ack-pending':advance_all(m,1)
    assert s.phase=='ack-ready'
    # No host ACK, result, retirement row or queued generation is planted.
    m.pending=None;m.cpu.run(1)
    assert m.cpu.reg(15)==POLL+2 and m.cpu.reg(0)==0x8000
    assert s.phase=='idle' and s.kind is None and s.handler is None
    assert m.board.interrupts.causes&1
    assert s.receipt['kind']==first and s.receipt['epoch']==s.last_epoch
    assert s.history[-1]['kind']==first and s.history[-1]['status_final']==0x8000
    if stage=='post-poll':return m
    m.cpu.run(3)
    assert m.cpu.reg(15)==0x214 and m.cpu.reg(13)==S+16
    if stage=='returned':return m
    assert stage=='first'
    return enter_next_first(m)


def enter_next_first(m):
    """Declared dispatcher continuation; execute its original PUSH and literal."""
    if m.cpu.reg(15)==POLL+2:
        m.cpu.run(3)
    assert m.cpu.reg(15)==0x214
    before=clock_work(m)
    original_entry(m);m.cpu.run(2)
    assert m.cpu.reg(15)==FIRST and m.cpu.reg(13)==S
    assert clock_work(m)==before and m.board.source0_timer.phase=='idle'
    return m


@pytest.mark.parametrize('first,pending',(('deadline18','queued25'),
    ('queued25','deadline18'),('deadline18','mailbox-tx')))
def test_real_first_after_another_ack_selects_existing_cause_without_time_or_peer_mutation(
        controlled_library,first,pending):
    m=post_ack_handoff(controlled_library,first=first,pending=pending,stage='first')
    s=m.board.source0_timer;before=protected(m)
    plan=s._handoff_plan(m.board.frame_clock)
    assert plan[0]==pending and protected(m)==before
    # Same-epoch observation alone still does not select or invent a service.
    s.observe_epoch();assert protected(m)==before
    m.cpu.run(1)  # Actual original FIRST LDRH, not a direct host result.
    expected=deepcopy(before[0]);expected['pc']=FIRST+2
    expected['shared'][0]={'queued25':8,'deadline18':4,'mailbox-tx':1}[pending]
    after=protected(m)
    assert after[0]==expected and after[1][1:]==before[1][1:]
    assert after[2:]==before[2:]
    assert (s.kind,s.phase)==(pending,'ack-pending')
    assert s.handler['first_epoch']==s.history[-1]['retired_epoch']
    assert s.receipt['kind']==pending and s.receipt['pc']==FIRST
    native_service(m,pending,already_in_body=True)
    assert [r['kind'] for r in s.history]==[first,pending]
    assert not m.board.interrupts.causes&1
    for peer in (s,m.board.queued_timer,m.board.deadline_timer,m.board.dsp_mailbox):peer.validate_state()


def test_all_valid_contenders_are_retained_and_next_actual_first_serializes_them(controlled_library):
    m=post_ack_handoff(controlled_library,extra_ready=True,stage='first')
    box=m.board.dsp_mailbox;held=deepcopy(box.ready_event)
    m.cpu.run(1);assert m.board.source0_timer.kind=='queued25'
    assert box.ready_event==held and box.ready_serviced==0
    native_service(m,'queued25',already_in_body=True)
    assert box.ready_event==held and m.board.interrupts.causes&1
    enter_next_first(m);m.cpu.run(1)
    assert m.board.source0_timer.kind=='mailbox-tx'
    native_service(m,'mailbox-tx',already_in_body=True)
    assert [r['kind'] for r in m.board.source0_timer.history]==['deadline18','queued25','mailbox-tx']
    assert box.ready_event is None and box.ready_serviced==1
    assert not m.board.interrupts.causes&1


@pytest.mark.parametrize('changed',('cause','receipt','ack-mirror','width','state','base','caller',
    'current-tcb','frame-return','gate','lease','contender'))
def test_late_first_validates_native_frame_and_retained_owners_before_selection(
        controlled_library,changed):
    m=post_ack_handoff(controlled_library,stage='first');s=m.board.source0_timer;width=2
    if changed=='cause':m.board.interrupts.set_source(0,False,owner='queued-timer-expiry')
    elif changed=='receipt':s.receipt['epoch']-=1
    elif changed=='ack-mirror':s.counter_acknowledged_generation-=1
    elif changed=='width':width=4
    elif changed=='state':m.uc.reg_write(UC_ARM_REG_CPSR,0x13)
    elif changed=='base':m.cpu.set_reg(4,0x06004004)
    elif changed=='caller':m.cpu.set_reg(14,0x218)
    elif changed=='current-tcb':m.w32(0x2D30,0)
    elif changed=='frame-return':m.w32(S+12,0x218)
    elif changed=='gate':m.board.interrupts.depth=1
    elif changed=='lease':m.device_transaction=(m.board,STATUS,STATUS+2)
    else:m.board.queued_timer.due['due_ticks']+=1
    before=protected(m)
    with pytest.raises(Trap):s.read(STATUS,width)
    assert protected(m)==before and s.handler is None and s.kind is None


def test_later_malformed_mailbox_contender_blocks_older_timer_atomically(controlled_library):
    m=post_ack_handoff(controlled_library,extra_ready=True,stage='first')
    m.board.dsp_mailbox.ready_event['due_ticks']+=1
    before=protected(m)
    with pytest.raises(Trap):m.board.source0_timer.read(STATUS,2)
    assert protected(m)==before


def test_late_mailbox_first_keeps_its_additional_original_code_identity_guard(controlled_library):
    m=post_ack_handoff(controlled_library,pending='mailbox-tx',stage='first')
    m.memory.write_code(0x12020,b'\0\0')
    before=protected(m)
    with pytest.raises(Trap):m.board.source0_timer.read(STATUS,2)
    assert protected(m)==before


def test_contender_is_reproved_after_native_frame_reads_before_any_selection(controlled_library,monkeypatch):
    m=post_ack_handoff(controlled_library,stage='first');s=m.board.source0_timer
    before=protected(m);read=m.read;changed=[]
    def concurrent_input(address,size):
        if address==0x2D30 and not changed:
            m.board.queued_timer.due['due_ticks']+=1;changed.append(True)
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',concurrent_input)
        with pytest.raises(Trap):s.read(STATUS,2)
    after=protected(m)
    assert changed and after[0]==before[0] and after[1][0]==before[1][0]
    assert after[2:]==before[2:]
    assert s.phase=='idle' and s.handler is None and s.kind is None
