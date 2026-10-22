"""Controlled bank0 programming/handler fixtures, not native SIM boot proof.

The native initializer, B41EF8 programmer and B420B0 handler execute. IRQ
configuration, parent stack, original no-op callback and canceled software-A
slots are explicit fixture inputs. Counter ratio/reset/ACK are virtual policy.
"""
from copy import deepcopy
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library,architectural_state  # noqa:F401
from test_ot756_external_link import advance_epoch


BASE,SOURCE,BIT,CLOCK,RETURN=0x06009000,21,1<<21,1<<5,0x50000
A,B=0x10,0x14


def fragment(m,start,**registers):
    # Automatic IRQ delivery is inhibited: this tests the original handler
    # body with a declared parent, not native dispatcher/exception admission.
    m.uc.reg_write(UC_ARM_REG_CPSR,0xB3)
    m.cpu.set_reg(13,0x58000);m.cpu.set_reg(14,RETURN|1)
    for number,value in registers.items():m.cpu.set_reg(int(number[1:]),value)
    m.cpu.branch(start|1)
    def stop(uc,pc,width,data):uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=RETURN,end=RETURN)
    try:
        m.cpu.run(20000)
        assert m.cpu.reg(15)==RETURN and m.pending is None
    finally:m.uc.hook_del(hook)


def seed(m):
    irq=m.board.interrupts
    irq.initialization_control=0;irq.configuration[SOURCE]=0x20
    fragment(m,0x03B41D3C)
    assert m.u32(0x3C35C)==0x03B420B1 and not irq.mask&BIT
    assert m.board.read(BASE,2)==0x83
    # Both software-A slots are canceled. The original handler's index2 path
    # clears its owned hardware-A channel without entering unrelated task wake.
    m.write(0x03163D80,bytes(9));m.write(0x03163D88,b'\2')
    # Declared original BX LR leaf, not the native SIM continuation. The
    # complete B45226/B6AD7C trampoline and firmware callback still execute.
    m.w32(0x031645CC,0x03BB9A6F)
    return m


@pytest.fixture
def bank(controlled_library):return seed(controlled_library)


def current(m):return m.board.read(BASE+0xC,2)
def status(m):return m.board.read(BASE+4,2)


def write(m,offset,value):m.board.write(BASE+offset,2,value)


def arm(m,*,a=None,b=None):
    control=m.board.read(BASE,2)
    for offset,value in ((A,a),(B,b)):
        if value is not None:write(m,offset,value)
    if a is not None:control=(control&0xF0FF)|0x0C00
    if b is not None:control=(control&0x8FFF)|0x7000
    write(m,0,control)
    m.board.requested_clock_mask|=CLOCK  # Declared ordinary clock input.


def retired_entry(m):
    # Original MOVS R0,1; BX LR, not a host counter/instruction increment.
    fragment(m,0x03B4633E)


def epoch(m,ticks):advance_epoch(m,ticks)


def protected(m):
    timer=m.board.timers
    return (architectural_state(m),deepcopy({k:v for k,v in vars(timer).items()
        if k not in ('_machine','trace')}),m.board.interrupts.snapshot(),
        m.board.requested_clock_mask,m.device_transaction,m.pending,m.flash.snapshot())


def test_counter_ratio_keeps_fraction_and_clock_off_time_is_not_replayed(bank):
    m=bank
    assert current(m)==status(m)==0 and not m.board.interrupts.causes&BIT
    epoch(m,320);assert current(m)==0  # Native clock5 is still off.
    m.board.requested_clock_mask|=CLOCK
    epoch(m,10);assert current(m)==0
    epoch(m,1);assert current(m)==0xFFFF
    epoch(m,21);assert current(m)==0xFFFD
    m.board.requested_clock_mask&=~CLOCK
    epoch(m,1000);assert current(m)==0xFFFD
    m.board.requested_clock_mask|=CLOCK
    epoch(m,32);assert current(m)==0xFFFA


def test_current_and_status_reads_never_create_time_or_acknowledgement(bank):
    m=bank;arm(m,b=0xFFFF);retired_entry(m);epoch(m,11)
    assert status(m)==4
    before=protected(m)
    for _ in range(8):assert current(m)==0xFFFF and status(m)==4
    assert protected(m)==before and m.board.interrupts.causes&BIT
    epoch(m,0);assert protected(m)==before


def test_original_programmer_uses_native_current_minus_three_argument_and_handler_ack(bank):
    m=bank
    fragment(m,0x03B41EF8,r0=15)
    assert m.board.read(BASE+B,2)==0xFFD3
    assert m.board.read(BASE,2)==0x7083 and m.board.requested_clock_mask&CLOCK
    epoch(m,479);assert current(m)==0xFFD4 and status(m)==0
    epoch(m,1);assert current(m)==0xFFD3 and status(m)==4
    assert m.board.interrupts.causes&BIT
    fragment(m,0x03B420B0)
    assert status(m)==0 and m.board.read(BASE,2)==0x83
    assert not m.board.interrupts.causes&BIT and not m.board.requested_clock_mask&CLOCK
    assert m.board.interrupts.depth==0 and m.cpu.reg(13)==0x58000


def test_latched_cause_survives_masks_and_clock_gate_until_own_disable(bank):
    m=bank;arm(m,b=0xFFFF);retired_entry(m)
    irq=m.board.interrupts;irq.mask|=BIT
    epoch(m,11)
    assert status(m)==4 and irq.causes&BIT and not irq.pending_irq&BIT
    m.board.requested_clock_mask&=~CLOCK;before=current(m)
    epoch(m,1000)
    assert current(m)==before and status(m)==4 and irq.causes&BIT
    irq.mask&=~BIT;assert irq.pending_irq&BIT
    write(m,0,0x83)
    assert status(m)==0 and not irq.causes&BIT


def test_simultaneous_channels_use_one_native_snapshot_and_retire_both(bank):
    m=bank;arm(m,a=0xFFFF,b=0xFFFF);retired_entry(m);epoch(m,11)
    assert status(m)==6 and m.board.interrupts.causes&BIT
    snapshots=[]
    hook=m.uc.hook_add(UC_HOOK_CODE,lambda uc,pc,width,data:snapshots.append(m.cpu.reg(5)),
        begin=0x03B4216E,end=0x03B4216E)
    try:fragment(m,0x03B420B0)
    finally:m.uc.hook_del(hook)
    # A's control store clears A first; saved R5 must still dispatch B.
    assert snapshots==[6] and status(m)==0
    assert m.board.read(BASE,2)==0x83 and not m.board.interrupts.causes&BIT
    assert not m.board.requested_clock_mask&CLOCK


def test_compare_rewrite_acknowledges_only_its_channel_and_rearms(bank):
    m=bank;arm(m,a=0xFFFF,b=0xFFFF);retired_entry(m);epoch(m,11)
    assert status(m)==6
    write(m,A,(current(m)-3)&0xFFFF)
    assert status(m)==4 and m.board.interrupts.causes&BIT
    write(m,0,m.board.read(BASE,2)&0x8FFF)
    assert status(m)==0 and not m.board.interrupts.causes&BIT
    retired_entry(m);epoch(m,32)
    assert status(m)==2 and m.board.interrupts.causes&BIT


@pytest.mark.parametrize('ticks',(32,699072))
def test_compare_crossing_is_detected_even_when_epoch_skips_equality(bank,ticks):
    m=bank;arm(m,b=0xFFFF);retired_entry(m);epoch(m,ticks)
    assert status(m)==4 and m.board.interrupts.causes&BIT


def test_equal_target_means_next_full_wrap_and_crosses_counter_zero(bank):
    m=bank;arm(m,b=0);retired_entry(m)
    epoch(m,699040);assert current(m)==1 and status(m)==0
    epoch(m,11);assert current(m)==0 and status(m)==4


def test_completion_needs_a_retired_native_entry_and_positive_epoch(bank):
    m=bank;arm(m,b=0xFFFF)
    epoch(m,32);assert status(m)==0
    epoch(m,32);assert status(m)==0  # No instruction retired between them.
    retired_entry(m);before=protected(m)
    epoch(m,0);assert protected(m)==before and status(m)==0
    epoch(m,1);assert status(m)==4


@pytest.mark.parametrize('boundary',('armed','latched','acknowledged'))
def test_current_archives_restore_counter_phase_and_native_owned_cause(bank,tmp_path,boundary):
    m=bank;fragment(m,0x03B41EF8,r0=15)
    if boundary!='armed':epoch(m,480)
    if boundary=='acknowledged':fragment(m,0x03B420B0)
    before=protected(m);path=tmp_path/(boundary+'.ppst');save_state(m,path)
    clone=load_state(m,path)
    try:
        assert clone is not m and protected(clone)==before and protected(m)==before
        if boundary=='armed':epoch(clone,480)
        if boundary!='acknowledged':
            fragment(clone,0x03B420B0)
            assert status(clone)==0 and not clone.board.interrupts.causes&BIT
        assert protected(m)==before
    finally:dispose(clone)


@pytest.mark.parametrize('changed',('width','bool','overflow','float-address','foreign-lease','pending','image','vector','modeA','modeB','reload'))
def test_real_bus_and_unsupported_protocol_guards_reject_before_mutation(bank,changed):
    m=bank;timer=m.board.timers;address=BASE+B;width=2;value=0xFFFF
    if changed=='width':width=4
    elif changed=='bool':value=True
    elif changed=='overflow':value=0x10000
    elif changed=='float-address':arm(m,b=0xFFFF);address=float(address);value=0xFFFE
    elif changed=='foreign-lease':m.device_transaction=(m.board,BASE,BASE+2)
    elif changed=='pending':m.pending=('foreign','held')
    elif changed=='image':m.firmware=SimpleNamespace(data=b'',file_data=b'',sha256='0'*64)
    elif changed=='vector':m.w32(0x3C35C,0)
    elif changed=='reload':write(m,8,0)
    if changed in ('vector','modeA','modeB','reload'):
        write(m,B,value);address=BASE;value=0x0883 if changed=='modeA' else 0x4083 if changed=='modeB' else 0x7083
    before=protected(m)
    with pytest.raises(Trap):timer.write(address,width,value)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('impossible-arm-phase','no-time-for-epochs','unretired-latch'))
def test_forged_program_timing_cannot_adopt_or_clear_a_real_latched_cause(bank,changed):
    m=bank;epoch(m,10)  # Real stopped-clock elapsed time before native arm.
    fragment(m,0x03B41EF8,r0=15);epoch(m,480)
    timer=m.board.timers
    assert status(m)==4 and m.board.interrupts.causes&BIT
    program=timer.bank_programs[B]
    if changed=='impossible-arm-phase':program['start']=40
    elif changed=='no-time-for-epochs':program['ticks']=timer.elapsed_ticks
    else:program['entry']=m.instruction_entries
    before=protected(m)
    with pytest.raises(ValueError):timer.validate_live()
    assert protected(m)==before
