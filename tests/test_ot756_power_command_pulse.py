"""Original10/20/80 pulse fragments and caller-independent write-only commands.

The shared image/low copies and controlled source1 protocol are fixture inputs,
not a fresh boot. Command40 is exercised at its endpoint; its prior native
B72358 sampling protocol is not skipped or supplied by this fixture.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR,UC_ARM_REG_CP_REG

from ot756 import power_command_pulse as pulse
from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_deadline_timer import seed_source
from test_ot756_flash_execute import until

BASE=0x06000800
S,RETURN,FLAG=0x3C278,0x03CD24BA,0x03163DF4
# Original full returning helpers; the actual079 pulse is first.
ROUTES={0x10:(0x03B42944,0x03B4294E),0x20:(0x03B42970,0x03B4297A),
        0x80:(0x03B429D6,0x03B429EE)}


def architecture(m):
    value=export_context(m.cpu.save())
    value['cp15']={k:m.uc.reg_read(UC_ARM_REG_CP_REG,r) for k,r in CP15.items()}
    return value


def fields(obj):return deepcopy({k:v for k,v in vars(obj).items() if k not in ('machine','firmware')})


def protected(m):
    return (architecture(m),m.read(S-0x40,0xC0),m.read(FLAG,0x20),deepcopy(m.board.configuration),
        fields(m.board.power),fields(m.board.aux_serial_config),fields(m.board.frame_power),
        fields(m.board.frame_clock),deepcopy(m.board.interrupts.snapshot()),m.flash.snapshot(),
        m.board.timers.elapsed_ticks,m.board.timers.epochs,m.device_transaction,m.pending)


def enter(m,command=0x20,active=False):
    if active:seed_source(m)  # Real existing clock status admission, synthetic dispatcher/task inputs.
    m.board.interrupts.mask|=2
    m.write(S,b'\xA5'*8);m.write(FLAG,b'\xA5'*0x20)
    if command==0x80:m.write(FLAG+0x11,b'\xB5')  # Native branch clears only bit10.
    for r,v in ((4,0xBAD00004),(5,0xBAD00005),(10,0x031524A8),(13,S+8),(14,RETURN|1)):
        m.cpu.set_reg(r,v)
    m.cpu.branch(ROUTES[command][0]|1);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    m.board.interrupts.depth=0
    return m


def stop(m,address):until(m,address,budget=20,quantum=1000)


def verify_return(m,command):
    assert m.cpu.reg(13)==S+8 and m.cpu.reg(4)==0xBAD00004
    assert m.cpu.reg(14)==0x03BB9C01 and m.board.interrupts.depth==0
    expected=bytearray(b'\xA5'*0x20)
    if command in (0x10,0x20):expected[0x13]=int(command==0x20)
    else:expected[0x11]&=~0x10
    assert m.read(FLAG,0x20)==bytes(expected)


@pytest.mark.parametrize('active',(False,True))
@pytest.mark.parametrize('command',(0x10,0x20))
def test_original_command20_gate_delay_flag_and_return_never_complete_power(controlled_library,active,command):
    m=enter(controlled_library,command,active=active)
    config=deepcopy(m.board.configuration);power=fields(m.board.power)
    aux=fields(m.board.aux_serial_config);frame=fields(m.board.frame_power)
    t,e=m.board.timers.elapsed_ticks,m.board.timers.epochs
    stop(m,ROUTES[command][1]);assert (m.cpu.reg(0),m.cpu.reg(1))==(command,BASE)
    assert m.cpu.reg(13)==S and m.board.interrupts.depth==1 and m.u32(S+4)==RETURN|1
    stop(m,RETURN);verify_return(m,command)
    dt,de=m.board.timers.elapsed_ticks-t,m.board.timers.epochs-e
    assert dt>0 and de>0
    after=fields(m.board.power)
    assert after.pop('elapsed_ticks')==power.pop('elapsed_ticks')+dt
    assert after.pop('epochs')==power.pop('epochs')+de and after==power
    assert m.board.configuration==config and fields(m.board.aux_serial_config)==aux
    assert fields(m.board.frame_power)==frame


@pytest.mark.parametrize('command',tuple(ROUTES))
@pytest.mark.parametrize('post',(False,True))
def test_native_pulse_pre_post_store_archive_returns_replacement_without_repair(controlled_library,tmp_path,command,post):
    m=enter(controlled_library,command);stop(m,ROUTES[command][1]+2*post)
    before=protected(m);path=tmp_path/f'CONTROLLED-power-pulse-{command:x}-{post}.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    stop(restored,RETURN);verify_return(restored,command)
    assert restored.board.power.phase=='idle' and restored.board.power.pending is None
    assert restored.board.frame_power.calls==0
    assert protected(m)==before


@pytest.mark.parametrize('mode',(0x13,0x33))
@pytest.mark.parametrize('command',(0x10,0x20,0x40,0x80))
def test_ordinary_commands_need_no_task_stack_caller_gate_or_clock(controlled_library,mode,command):
    m=controlled_library
    m.cpu.branch(0x50000);m.uc.reg_write(UC_ARM_REG_CPSR,mode)
    m.cpu.set_reg(13,3);m.cpu.set_reg(10,0xFFFFFFFF)
    before=protected(m);m.board.write(BASE,2,command)
    assert protected(m)==before and m.board.power.phase=='idle'


@pytest.mark.parametrize('changed',('width','bool-width','value','address','lease','fragment','pending','power','aux'))
def test_unsafe_command_or_shared_owner_rejects_before_effects(controlled_library,changed):
    m=controlled_library;address,width,value=BASE,2,0x20
    if changed=='width':width=4
    elif changed=='bool-width':width=True
    elif changed=='value':value=0x08
    elif changed=='address':address+=4
    elif changed=='lease':m.device_transaction=(m.board.timers,BASE,BASE+2)
    elif changed=='fragment':m.device_transaction=(m.board,BASE,BASE+4)
    elif changed=='pending':m.pending=('stop','controlled-foreign-assist')
    elif changed=='power':m.board.power.phase='preparing'
    else:m.board.aux_serial_config.owner={}
    before=protected(m)
    with pytest.raises(Trap):pulse.write(m,address,width,value)
    assert protected(m)==before


def test_active_source1_command80_keeps_its_receipt_and_disallows_direct_sink_bypass(controlled_library):
    from test_ot756_frame_power import seed_command
    m=seed_command(controlled_library)
    assert m.board.frame_power.owns_site(BASE)
    before=protected(m)
    with pytest.raises(Trap):pulse.write(m,BASE,2,0x80)
    assert protected(m)==before
    m.board.write(BASE,2,0x80)
    assert m.board.frame_power.calls==1 and m.board.frame_power.receipt['value']==0x80
    assert m.board.power.phase=='idle'


def test_ordinary_command80_same_helper_pc_has_no_source1_receipt(controlled_library):
    m=enter(controlled_library,0x80);stop(m,ROUTES[0x80][1])
    assert not m.board.frame_power.owns_site(BASE)
    before=protected(m);pulse.write(m,BASE,2,0x80);assert protected(m)==before
    stop(m,RETURN);verify_return(m,0x80)
    assert m.board.frame_power.calls==0


@pytest.mark.parametrize('command',(0x10,0x20))
def test_pulse_does_not_read_guest_task_frame_payload_or_old_flags(controlled_library,monkeypatch,command):
    m=controlled_library;before=protected(m)
    def forbidden(*args):raise AssertionError('passive command read guest memory')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',forbidden)
        m.board.write(BASE,2,command)
    assert protected(m)==before


@pytest.mark.parametrize('retired',(False,True))
def test_only_matching_active_source1_receipt_blocks_a_different_caller(controlled_library,retired):
    from test_ot756_frame_power import seed_command
    from test_ot756_frame_clock import retire
    m=seed_command(controlled_library);m.board.write(BASE,2,0x80)
    receipt=deepcopy(m.board.frame_power.receipt)
    # Existing protocol helper stages a valid later final-status read; this is
    # not a claim to execute the full native source1 exception unwind.
    if retired:retire(m)
    m.cpu.branch(0x50001)
    before=protected(m)
    if retired:m.board.write(BASE,2,0x20)
    else:
        with pytest.raises(Trap):m.board.write(BASE,2,0x20)
    assert protected(m)==before and m.board.frame_power.receipt==receipt


@pytest.mark.parametrize('command',(0x10,0x20,0x40,0x80))
@pytest.mark.parametrize('offset',(0,2))
def test_cold_prepare_instruction_cannot_bypass_its_status_protocol(controlled_library,command,offset):
    from ot756.power import PREPARE_PC
    m=controlled_library
    m.cpu.branch((PREPARE_PC+offset)|1);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    assert pulse.owns_site(m,BASE,command) is False
    before=protected(m)
    with pytest.raises(Trap,match='cold shutdown routine'):
        pulse.write(m,BASE,2,command)
    assert protected(m)==before
    # This deliberately foreign cold frame must reach the real cold owner and
    # reject there, rather than silently falling back to the write-only sink.
    with pytest.raises(Trap,match='OT756 cold power'):
        m.board.write(BASE,2,command)
    assert protected(m)==before
