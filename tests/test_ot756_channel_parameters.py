"""Original task1007 parameter caller under declared outer mode/task inputs.

The retained fixture accepts the original initializer's nine MMIO protocols.
Original B27DBE follows its already-active branch and B2BD40 executes all four
loads/stores. The test stops before unrelated B27D1E packet construction; it
does not establish boot, a waveform, a peripheral transfer or a GUI result.
"""
from copy import deepcopy
from unicorn.arm_const import UC_ARM_REG_CPSR

import pytest

from ot756 import channel_parameters as p
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_channel_config import channel,rmw  # noqa:F401
from test_ot756_external_link import architecture,start,until

S,END,STATE=0x0314C118,p.STACK+p.SIZE,0x031639A8
RETURN=0x03B27E1C


def old_record(m):
    return deepcopy({k:v for k,v in vars(m.board.channel_config).items() if k not in ('machine','firmware')})


def protected(m):
    return (architecture(m),deepcopy(m.board.configuration),old_record(m),
        m.read(p.STACK,p.SIZE),m.read(STATE,0x50),deepcopy(m.board.interrupts.snapshot()),
        m.board.requested_clock_mask,m.flash.snapshot(),m.device_transaction,m.pending)


def enter(m,s=S,boundary=p.READ_CC,*,initialized=False):
    if not initialized:
        for i in range(9):rmw(m,i)
        assert m.board.channel_config.step==9
        for address,value in ((0x660,0x1A3C),(0x664,50),(0x668,0x40)):m.w32(address,value)
        m.w32(0x2D30,p.TCB);m.write(0x2D35,b'\0')
        m.write(p.TCB,bytes(0x40));m.w32(p.TCB+0x18,p.STACK);m.w32(p.TCB+0x1C,p.SIZE)
        m.write(p.STACK,b'\xA5'*p.SIZE);m.w32(p.STACK,p.ENTRY);m.w32(END-12,0x03B80EF3)
        # Declared outer mode fields select the original already-active branch
        # and already-matching flag helper, avoiding unrelated hardware calls.
        m.w32(STATE+4,0);m.write(STATE+0x2B,b'\1');m.write(STATE+0x2E,b'\1')
    start(m,0x03B27DBE,((0,4),(10,p.STACK)))
    m.cpu.set_reg(13,s+0x28);m.cpu.set_reg(14,0x03B27F39)
    until(m,boundary,budget=30,quantum=100)
    assert m.cpu.reg(13)==s
    assert (m.u32(s),m.u32(s+12),m.u32(s+0x24))==(4,p.LR,0x03B27F39)
    return m


def finish(m,s=S):
    until(m,RETURN,budget=20,quantum=100)
    assert m.cpu.reg(0)==1 and m.cpu.reg(13)==s+0x10
    assert m.board.configuration[p.CC]==0 and m.board.configuration[p.C8]==0x6000
    m.board.validate_state();m.board.channel_config.validate_state()


@pytest.mark.parametrize('s',(S,END-0x100))
def test_original_parameter_pair_and_repeated_stored_read_preserve_retired_initializer(channel,s):
    m=enter(channel,s);retired=old_record(m)
    assert not p.REGISTERS&set(m.board.configuration)
    finish(m,s)
    assert old_record(m)==retired
    # The same original caller now reads the values its prior stores retained.
    enter(m,s,boundary=p.READ_C8,initialized=True)
    before=protected(m);assert m.board.read(p.C8,2)==0x6000 and protected(m)==before
    finish(m,s);assert old_record(m)==retired


@pytest.mark.parametrize('boundary',(p.READ_CC,p.WRITE_CC+2,p.READ_C8,p.WRITE_C8+2))
def test_actual_parameter_load_store_boundaries_restore_returned_replacement(channel,tmp_path,boundary):
    m=enter(channel,boundary=boundary);retired=old_record(m)
    if boundary==p.READ_CC:assert not p.REGISTERS&set(m.board.configuration)
    elif boundary!=p.WRITE_C8+2:assert p.REGISTERS&set(m.board.configuration)=={p.CC}
    old=m;before=protected(m);path=tmp_path/f'CONTROLLED-CC-C8-{boundary:x}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    finish(m);assert old_record(m)==retired and protected(old)==before


@pytest.mark.parametrize('changed',('width','caller','code','task','clock','gate','lease','operand'))
def test_parameter_storage_retires_context_guards_and_keeps_width_and_transaction_fences(channel,changed):
    write=changed in ('lease','operand')
    m=enter(channel,boundary=p.WRITE_CC if write else p.READ_CC)
    if changed=='caller':m.w32(S+0x24,0x03B27F3B)
    elif changed=='code':m.write(0x03B27E10,b'\0\0')
    elif changed=='task':m.w32(p.TCB+0x1C,p.SIZE+4)
    elif changed=='clock':m.board.requested_clock_mask&=~0x200
    elif changed=='gate':m.board.interrupts.depth=1
    elif changed=='lease':m.device_transaction=(object(),p.CC,p.CC+2)
    elif changed=='operand':m.cpu.set_reg(2,1)
    before=protected(m)
    if changed in ('width','lease'):
        with pytest.raises(Trap):
            if write:m.board.write(p.CC,2,0)
            else:m.board.read(p.CC,4)
        assert protected(m)==before
    elif write:
        m.board.write(p.CC,2,0)
        assert m.board.configuration[p.CC]==0 and old_record(m)==before[2]
    else:
        assert m.board.read(p.CC,2)==0 and protected(m)==before


@pytest.mark.parametrize('changed',('missing-CC','boolean-CC','wrong-C8'))
def test_parameter_saved_storage_accepts_independent_uint16_keys_and_rejects_boolean(channel,changed):
    m=enter(channel);finish(m)
    if changed=='missing-CC':del m.board.configuration[p.CC]
    elif changed=='boolean-CC':m.board.configuration[p.CC]=False
    else:m.board.configuration[p.C8]=0x2000
    before=protected(m)
    if changed=='boolean-CC':
        with pytest.raises(ValueError):m.board.validate_state()
    else:
        m.board.validate_state()
        assert m.board.read(p.C8,2)==(0x2000 if changed=='wrong-C8' else 0x6000)
    assert protected(m)==before


def test_generic_C8_store_uses_actual_store_value_without_hidden_native_read_lease(channel):
    m=enter(channel);finish(m)
    enter(m,boundary=p.WRITE_C8,initialized=True)
    assert m.cpu.reg(2)==0x4000
    del m.board.configuration[p.C8]  # A legal earlier prefix, but not the loaded old value.
    before=protected(m)
    m.board.write(p.C8,2,0x6000)
    assert m.board.read(p.C8,2)==0x6000
    assert old_record(m)==before[2]  # Generic register RMW has no hidden read lease.


def test_parameter_guard_ignores_expired_initializer_and_saved_opaque_registers(channel,monkeypatch):
    m=enter(channel);original=m.read;before=protected(m)
    def read(address,n):
        assert not (0x2A34<=address<0x2A44)
        if S<=address<END:assert (address,n) in ((S,4),(S+12,4),(S+0x24,4),(END-12,4))
        return original(address,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',read)
        assert m.board.read(p.CC,2)==0
    assert protected(m)==before



@pytest.mark.parametrize('address,mode',((p.CC,0x1F),(p.C8,0x11),(p.C0,0x12),(p.C4,0x10),(p.D0,0x17)))
def test_general_halfword_storage_before_initializer_ignores_task_and_caller_metadata(channel,monkeypatch,address,mode):
    m=channel;component=m.board.channel_config
    m.uc.reg_write(UC_ARM_REG_CPSR,mode)
    m.cpu.set_reg(15,0x50000);m.cpu.set_reg(13,0x60000);m.cpu.set_reg(14,0x50200)
    before=architecture(m);snapshot=old_record(m)
    elapsed=m.board.timers.elapsed_ticks;irq=deepcopy(m.board.interrupts.snapshot())
    def no_guest_read(*args):pytest.fail('plain channel storage read guest task/frame or instructions')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',no_guest_read)
        assert m.board.read(address,2)==0
        m.board.write(address,2,0xA55A)
        assert m.board.read(address,2)==0xA55A
        m.board.write(address,2,0xFFFF)
        assert m.board.read(address,2)==0xFFFF
    assert architecture(m)==before and old_record(m)==snapshot
    assert component.step==0 and component.pending is component.owner is None
    assert m.board.timers.elapsed_ticks==elapsed and m.board.interrupts.snapshot()==irq


def test_generic_preinit_storage_returns_replacement_without_initializing_component(channel,tmp_path):
    m=channel;start(m,0x50000)
    for address,value in ((p.CC,0x1357),(p.C8,0x2468),(p.C0,0xABCD),(p.C4,0xEF12),(p.D0,0x3456)):
        m.board.write(address,2,value)
    before=protected(m);path=tmp_path/'CONTROLLED-generic-channel-preinit.ppst'
    save_state(m,path);clone=load_state(m,path)
    assert clone is not m and protected(clone)==before and protected(m)==before
    assert clone.board.channel_config.step==0 and clone.board.channel_config.owner is None
    assert p.PIN not in m.board.configuration
    for address in p.PARAMETER_REGISTERS|p.LATE_REGISTERS:
        assert clone.board.read(address,2)==m.board.configuration[address]


def test_active_initializer_has_no_generic_fallback_but_CC_is_independent(channel):
    from test_ot756_channel_config import at
    m=channel;old=m.board.read(p.C0,2);assert old==0
    start(m,0x50000);before=protected(m)
    with pytest.raises(Trap):m.board.read(p.C0,2)
    with pytest.raises(Trap,match='active native initializer'):p.write(m,p.C0,2,0)
    assert protected(m)==before
    m.board.write(p.CC,2,0xBEEF)
    assert m.board.read(p.CC,2)==0xBEEF
    assert old_record(m)==before[2]
    at(m,0,write=True,value=0);m.board.write(p.C0,2,0)
    assert m.board.channel_config.step==1 and m.board.channel_config.pending is None


@pytest.mark.parametrize('address',(p.C0,p.C4,p.D0))
def test_recognized_initializer_rejects_divergent_preinit_storage_without_losing_it(channel,address):
    from test_ot756_channel_config import at
    m=channel;start(m,0x50000);m.board.write(address,2,0xA55A)
    assert m.board.read(address,2)==0xA55A
    at(m,0);before=protected(m)
    with pytest.raises(Trap,match='pre-initializer current storage'):m.board.read(p.C0,2)
    assert protected(m)==before and m.board.channel_config.owner is None
    start(m,0x50000);assert m.board.read(address,2)==0xA55A


def test_only_accepted_native_stores_remove_matching_preinit_shadows(channel):
    m=channel;start(m,0x50000)
    for address in (p.C0,p.C4,p.D0):m.board.write(address,2,0)
    assert p.LATE_REGISTERS.issubset(m.board.configuration)
    for index in range(9):rmw(m,index)
    assert not p.LATE_REGISTERS&set(m.board.configuration)
    assert m.board.channel_config.step==9 and m.board.channel_config.owner is None
    start(m,0x50000)
    assert [m.board.read(a,2) for a in (p.C0,p.C4,p.D0)]==[0,0,10]
    retired=old_record(m);m.board.write(p.D0,2,0xFFFF)
    assert m.board.read(p.D0,2)==0xFFFF and old_record(m)==retired
    m.board.validate_state()


@pytest.mark.parametrize('value',(False,-1,0x10000,1.0))
def test_generic_storage_rejects_untyped_or_wide_values_before_owned_effects(channel,value):
    m=channel;start(m,0x50000);before=protected(m)
    with pytest.raises(Trap):m.board.write(p.C8,2,value)
    assert protected(m)==before


def test_generic_configuration_validation_rejects_foreign_channel_shape(channel):
    m=channel;old=m.board.channel_config;m.board.channel_config=object()
    try:
        with pytest.raises(ValueError,match='stored channel halfwords'):p.validate_configuration(m)
    finally:m.board.channel_config=old
