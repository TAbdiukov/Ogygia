"""Controlled active25 frame-grid fixtures; no phone boot or native IRQ0 claim.

TCB/installation and native slot prerequisites are explicitly synthetic. The
original copied updater constructs its frame/decrement/cache/STRHs and getter.
Source0's separate fixtures must prove actual status/service/ACK ownership.
"""
from copy import deepcopy
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import queued_timer as queued_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,save_state,load_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_deadline_timer import seed_source
from test_ot756_queued_timer import enter_original as enter_disabled
from test_ot756_frame_clock import advance,retire
from test_ot756_flash_execute import until

LOW,HIGH,LO_PC,HI_PC,READ_LOW,READ_HIGH = 0x0600601C,0x06006020,0x1BD0E,0x1BD16,0x1BD24,0x1BD26
S,LR,RETURN,CONTROL,SHADOW,STACK = 0x3C2D0,0x16EE7,0x16EE6,0x03169D40,0x03166B1E,0x38000
PERIOD,MAX = 1024,0x1FFFFFF
FRAME=(0x06004000,SHADOW,0xA1B2C3D4,LR)


def component(machine): return machine.board.queued_timer


def architecture(machine): return export_context(machine.cpu.save(),machine.cpu)


def slot(machine,loaded=9,node_index=0):
    """Explicit allocated-slot schema; no native allocation/public API claim."""
    node=0x58E8+32*node_index
    machine.write(node,b'\xA5'*32)
    machine.w32(node,loaded+1);machine.w32(node+4,loaded)
    machine.write(node+0x14,(0x100|node_index).to_bytes(2,'little'))
    machine.write(node+0x18,b'\0')
    machine.write(CONTROL+2,b'\0\0');machine.w32(CONTROL+4,node);machine.w32(CONTROL+0x14,loaded)
    return node


def at_active(machine,loaded=9,pc=LO_PC,node_index=0):
    node=0x58E8+32*node_index
    first=node if pc in (LO_PC,LO_PC+2) else loaded if pc==LO_PC+4 else loaded>>16
    for register,value in enumerate((first,loaded,HIGH,0x06006000,CONTROL,0x8000,loaded+1)):
        machine.cpu.set_reg(register,value)
    for register,value in ((8,0x3C2FC),(10,STACK),(13,S),(14,LR)):
        machine.cpu.set_reg(register,value)
    machine.board.interrupts.depth=0
    machine.cpu.branch(pc|1);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)


def seed_active(machine,loaded=9,node_index=0):
    seed_source(machine)
    # Native source1 in-service mask also inhibits source0 until dispatcher exit.
    machine.board.interrupts.mask|=3
    for index,value in enumerate(FRAME): machine.w32(S+index*4,value)
    machine.w32(S+0x10,0x06002800);machine.w32(S+0x14,0x16E57)
    slot(machine,loaded,node_index);at_active(machine,loaded,node_index=node_index)
    return machine


def program(machine,loaded=9):
    """Accepted direct callbacks with explicit synthetic STRH-retired staging."""
    seed_active(machine,loaded)
    machine.board.write(LOW,2,loaded&0xFFFF)
    at_active(machine,loaded,HI_PC);machine.board.write(HIGH,2,loaded>>16)
    at_active(machine,loaded,HI_PC+2)
    return component(machine).active


def advance_active(machine,ticks):
    """Shared epoch then independent owners; only Source0 may assert IRQ0."""
    advance(machine,ticks)
    irq=machine.board.interrupts.snapshot()
    component(machine).observe_epoch()
    assert machine.board.interrupts.snapshot()==irq
    machine.board.source0_timer.observe_epoch()


def enter_original(machine,loaded=9,node_index=0,*,dirty=True):
    node=slot(machine,loaded,node_index)
    machine.w32(node+4,loaded+1 if dirty else 0xDEADBEEF)
    machine.write(CONTROL+2,bytes((int(dirty),0xA5)))
    machine.w32(CONTROL+0x14,0xC0DEC0DE)
    machine.write(S,b'\xA5'*16)
    machine.w32(S+0x10,0x06002800);machine.w32(S+0x14,0x16E57)
    for register,value in ((4,0x06004000),(5,SHADOW),(6,FRAME[2]),(7,0x06002800),
                           (8,0x3C2FC),(10,STACK),(13,S+0x10),(14,LR)):
        machine.cpu.set_reg(register,value)
    machine.board.interrupts.depth=0
    machine.cpu.branch(0x1BCDD);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)


def read_pair(machine,low_sample=None):
    for register,value in enumerate((0,CONTROL,HIGH,0x06006000,0x06004000,SHADOW)):
        machine.cpu.set_reg(register,value)
    for register,value in ((8,0x3C2FC),(10,STACK),(13,S),(14,LR)):
        machine.cpu.set_reg(register,value)
    machine.board.interrupts.depth=0;machine.cpu.branch(READ_LOW|1);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    low=machine.board.read(LOW,2)
    machine.cpu.set_reg(0,low);machine.cpu.branch(READ_HIGH|1);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    high=machine.board.read(HIGH,2)
    machine.cpu.set_reg(2,high);machine.cpu.branch((READ_HIGH+2)|1);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return low|(high<<16)


def protected(machine):
    c=component(machine)
    return (architecture(machine),deepcopy({k:v for k,v in vars(c).items() if k not in ('machine','firmware')}),
            machine.board.interrupts.snapshot(),machine.flash.snapshot(),machine.read(S,0x18),
            machine.read(CONTROL,0x18),machine.read(0x58E8,32),machine.device_transaction)


@pytest.mark.parametrize('loaded,node_index',((0,0),(9,0),(0x10001,42),(MAX,1)))
def test_original_active_program_and_getter_have_native_outputs(controlled_library,loaded,node_index):
    machine=seed_active(controlled_library,loaded,node_index);enter_original(machine,loaded,node_index)
    before=machine.flash.snapshot()
    until(machine,RETURN,budget=100,quantum=8)
    c=component(machine);p=c.active
    assert c.writes==1 and c.pending is None and c.due is None
    assert machine.u32(p['node']+4)==loaded and machine.u32(CONTROL+0x14)==loaded
    assert p['loaded']==loaded and p['prior_delta']==loaded+1
    assert p['duration_frames']==loaded+1 and p['due_frame']==p['commit_frame']+loaded+1
    assert p['due_ticks']==p['arm_ticks']+p['due_frame']*PERIOD
    # Getter must not require the old node delta/cache; neither is consumed here.
    enter_original(machine,loaded,node_index,dirty=False)
    until(machine,RETURN,budget=100,quantum=8)
    expected=max(0,p['due_frame']-machine.board.frame_clock.frames-1)
    assert machine.u32(CONTROL+0x14)==expected and c.reads==1
    assert machine.cpu.reg(13)==S+16 and machine.cpu.reg(6)==FRAME[2]
    after=machine.flash.snapshot()
    assert {k:v for k,v in before.items() if k!='elapsed_ticks'}=={k:v for k,v in after.items() if k!='elapsed_ticks'}


@pytest.mark.parametrize('loaded',(0,9,MAX))
def test_inclusive_grid_zero_and_maximum_do_not_wrap(controlled_library,loaded):
    machine=controlled_library;p=program(machine,loaded);c=component(machine)
    assert c.active['duration_frames']==loaded+1
    if loaded: advance_active(machine,p['due_ticks']-machine.board.timers.elapsed_ticks-1)
    assert c.due is None
    advance_active(machine,p['due_ticks']-machine.board.timers.elapsed_ticks)
    assert c.due==dict(generation=p['generation'],due_frame=p['due_frame'],due_ticks=p['due_ticks'],
                       observed_ticks=machine.board.timers.elapsed_ticks,observed_epoch=machine.board.timers.epochs)
    assert read_pair(machine)==0
    saved=deepcopy(c.due);advance_active(machine,3*PERIOD)
    assert c.due==saved


def test_grid_origin_uses_commit_frame_not_commit_fraction(controlled_library):
    machine=controlled_library;seed_active(machine,9)
    advance_active(machine,137)
    machine.board.write(LOW,2,9);at_active(machine,9,HI_PC);machine.board.write(HIGH,2,0)
    p=component(machine).active
    assert p['due_ticks']==p['arm_ticks']+(p['commit_frame']+10)*PERIOD
    assert p['due_ticks']!=p['commit_ticks']+10*PERIOD


def test_low_high_snapshot_remains_latched_across_word_rollover(controlled_library):
    machine=controlled_library;program(machine,0x10001)
    for register,value in enumerate((0,CONTROL,HIGH,0x06006000,0x06004000,SHADOW)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(READ_LOW|1);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    low=machine.board.read(LOW,2);assert low==1
    # Direct API read is not instruction retirement: explicitly stage the
    # synthetic post-LDRH CPU boundary before another owner validates it.
    machine.cpu.set_reg(0,low);machine.cpu.branch(READ_HIGH|1);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    advance_active(machine,2*PERIOD)
    high=machine.board.read(HIGH,2)
    assert high==1 and component(machine).history[-1]['sampled_word']==0x10001


@pytest.mark.parametrize('changed',('head','allocated','handle','cache','delta','prior','source-value'))
def test_active_native_node_delta_and_full_store_proof_precedes_mutation(controlled_library,changed):
    machine=seed_active(controlled_library);node=0x58E8
    if changed=='head':machine.w32(CONTROL+4,0x58E9)
    elif changed=='allocated':machine.write(node+0x18,b'\1')
    elif changed=='handle':machine.write(node+0x14,b'\1\1')
    elif changed=='cache':machine.w32(CONTROL+0x14,8)
    elif changed=='delta':machine.w32(node+4,8)
    elif changed=='prior':machine.cpu.set_reg(6,11)
    before=protected(machine)
    with pytest.raises(Trap):machine.board.write(LOW,2,8 if changed=='source-value' else 9)
    assert protected(machine)==before


def test_allocator_padding_and_callback_are_not_admission_inputs(controlled_library,monkeypatch):
    machine=seed_active(controlled_library);original=machine.read
    def bounded(address,size):
        if address<0x5908 and 0x58E8<address+size:
            assert any(start<=address and address+size<=end for start,end in
                       ((0x58EC,0x58F0),(0x58FC,0x58FE),(0x5900,0x5901)))
        return original(address,size)
    monkeypatch.setattr(machine,'read',bounded)
    machine.board.write(LOW,2,9);at_active(machine,9,HI_PC);machine.board.write(HIGH,2,0)
    assert component(machine).active['handle']==0x100


@pytest.mark.parametrize('change',('frame','node-handle'))
def test_staged_active_pair_revalidates_live_ownership(controlled_library,change):
    machine=seed_active(controlled_library);machine.board.write(LOW,2,9);at_active(machine,9,HI_PC)
    if change=='frame':machine.w32(S+8,0x55667788)
    else:machine.write(0x58FC,b'\0\2')
    before=protected(machine)
    with pytest.raises(Trap):machine.board.write(HIGH,2,0)
    assert protected(machine)==before


@pytest.mark.parametrize('boundary',(0x1BD10,0x1BD14,0x1BD18,READ_HIGH,READ_HIGH+2))
def test_original_active_pair_archives_resume_without_cpu_repairs(controlled_library,tmp_path,boundary):
    machine=seed_active(controlled_library);enter_original(machine)
    if boundary>=READ_HIGH:
        until(machine,RETURN,budget=100,quantum=8);enter_original(machine,dirty=False)
    until(machine,boundary,budget=100,quantum=8)
    before=architecture(machine),deepcopy(component(machine).summary())
    path=tmp_path/f'active-{boundary:X}.ppst';save_state(machine,path);restored=load_state(machine,path)
    assert (architecture(restored),component(restored).summary())==before
    until(restored,RETURN,budget=100,quantum=8)
    assert component(restored).writes==1 and component(restored).pending is None
    component(restored).validate_state()


@pytest.mark.parametrize('operation',('reprogram','disable'))
def test_original_replacement_or_disable_accepts_exact_core_store_lease(controlled_library,operation):
    machine=controlled_library;program(machine)
    if operation=='reprogram':enter_original(machine,3)
    else:enter_disabled(machine)
    until(machine,RETURN,budget=100,quantum=8)
    c=component(machine);assert c.writes==2 and machine.device_transaction is None
    assert (c.active is None)==(operation=='disable')
    if c.active is not None:assert c.active['loaded']==3
    else:
        advance_active(machine,12*PERIOD);assert c.due is None


@pytest.mark.parametrize('operation',('reprogram','disable'))
def test_unacknowledged_due_cannot_be_reassigned_or_cancelled(controlled_library,operation):
    machine=controlled_library;p=program(machine,0);advance_active(machine,p['due_ticks']-machine.board.timers.elapsed_ticks)
    if operation=='reprogram':slot(machine,3);at_active(machine,3)
    else:
        machine.w32(CONTROL+4,0);machine.w32(CONTROL+0x14,MAX)
        for register,value in enumerate((MAX,CONTROL,HIGH,0x06006000,0,0x8000)):machine.cpu.set_reg(register,value)
        machine.cpu.branch(0x1BD1F);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    before=protected(machine)
    with pytest.raises(Trap):machine.board.write(LOW,2,3 if operation=='reprogram' else 0)
    assert protected(machine)==before


def test_committed_counter_and_due_never_reopen_retired_slot_frame(controlled_library,monkeypatch):
    machine=controlled_library;p=program(machine,2);retire(machine)
    machine.cpu.branch(0x30001);machine.write(S,b'R'*0x18);machine.write(0x58E8,b'R'*32)
    machine.write(CONTROL,b'R'*0x18)
    original=machine.read
    def bounded(address,size):
        assert not any(address<end and start<address+size for start,end in ((S,S+0x18),(0x58E8,0x5908),(CONTROL,CONTROL+0x18)))
        return original(address,size)
    monkeypatch.setattr(machine,'read',bounded)
    advance_active(machine,p['due_ticks']-machine.board.timers.elapsed_ticks)
    component(machine).validate_state();json.dumps(component(machine).summary())


@pytest.mark.parametrize('field,value',(('duration_frames',0),('due_frame',1.0),('generation',True)))
def test_immutable_scalar_program_equations_and_types_are_checked(controlled_library,field,value):
    machine=controlled_library;program(machine);component(machine).active[field]=value
    before=protected(machine)
    with pytest.raises(ValueError):component(machine).validate_state()
    assert protected(machine)==before


def test_v1_policy_cannot_adopt_v2_active_state(controlled_library,tmp_path,monkeypatch):
    machine=controlled_library;program(machine);path=tmp_path/'old-queued-v1.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(queued_module,'POLICY','ot756-source1-known-disabled-queued25-pair-v1');save_state(machine,path)
    def forbidden(*args):pytest.fail('obsolete policy reached replacement construction')
    monkeypatch.setattr(state_module,'construct',forbidden)
    before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,path)
    assert protected(machine)==before
