"""Controlled native bit13 RMW; no reset, callback completion or UI claim.

The retained original external configuration and unavailable error instructions
retire first. A declared task1007 and B27E1C caller inputs are controlled. The
original BL/PUSH/compare/LDRH/mask/add/STRH execute; the fragment stops before
the subsequent native message allocation. Pristine inactive BC88 owns no lease.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import external_port_completion as config
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_external_port import controlled_native_configuration, native_probe_context
from test_ot756_flash_execute import until


STACK,SIZE,ENTRY,TCB,S=0x0314BC28,0x640,0x03B3D6A1,0x1F7C,0x0314C178
CONTROL,FIELD=0x0600E800,0x0600E810
READ,WRITE,POST=0x03B27D2E,0x03B27D3A,0x03B27D3C
OLD_SP=0x2A2C


def architecture(m):
    a=export_context(m.cpu.save())
    a['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return a


def fields(obj):
    # Timer's fresh host attachment is not guest state or archive data. Check
    # its identity separately rather than copying the attached Unicorn engine.
    return deepcopy({k:v for k,v in vars(obj).items()
                     if k not in ('machine','_machine','firmware','trace')})


def other(m):
    assert m.board.timers._machine is m
    return (architecture(m),m.read(STACK,SIZE),m.read(TCB,0x40),m.read(OLD_SP,0x18),
            m.read(0x031639A8,0x40),fields(m.board.channel_config),
            deepcopy(m.board.interrupts.snapshot()),deepcopy(m.board.configuration),
            fields(m.board.timers),m.board.requested_clock_mask,m.device_transaction,m.pending)


def protected(m):return other(m),fields(m.board.external_port)


def enter(m):
    # Actual029 saved opaque R3/R4/R6 are inputs only; the endpoint does not
    # inspect their PUSH slots. BL/PUSH constructs S+14=B27E25 itself.
    for r,v in ((3,3),(4,2),(5,0x1928),(6,0),(7,0x031639C8),
                (10,STACK),(13,S+0x18),(14,0x50001)):
        m.cpu.set_reg(r,v)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(0x03B27E1D)


def seed(m):
    controlled_native_configuration(m);native_probe_context(m);m.cpu.run(11)
    port=m.board.external_port
    assert port.stage=='unavailable' and port.probe_count==1
    assert port.configuration=={FIELD:0x2000,CONTROL:0x80}
    assert m.cpu.reg(0)==0x11001020 and m.board.channel_config.step==0
    for address,value in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,TCB)):
        m.w32(address,value)
    m.write(0x2D35,b'\0');m.write(TCB,bytes(0x40))
    m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY)
    assert m.board.interrupts.depth==0
    enter(m);return m


def test_original_caller_sets_only_stored_bit13_and_repeats_idempotently(controlled_library):
    m=seed(controlled_library);port=m.board.external_port
    prior=fields(port);irq=deepcopy(m.board.interrupts.snapshot())
    pins=deepcopy(m.board.configuration);channel=fields(m.board.channel_config)
    for old in (0x80,0x2080):
        until(m,READ,quantum=1000)
        assert m.u32(S+0x14)==0x03B27E25
        before=protected(m)
        assert m.board.read(CONTROL,2)==old and protected(m)==before
        until(m,POST,quantum=1000)
        assert port.configuration=={FIELD:0x2000,CONTROL:0x2080}
        assert (m.cpu.reg(0),m.cpu.reg(1),m.cpu.reg(2))==(0x2080,0x2000,CONTROL)
        assert {k:v for k,v in fields(port).items() if k!='configuration'}=={
               k:v for k,v in prior.items() if k!='configuration'}
        assert m.board.interrupts.snapshot()==irq and m.board.configuration==pins
        assert fields(m.board.channel_config)==channel
        port.validate_state()
        if old==0x80:enter(m)  # Separate original fragment; no message/return claim.


@pytest.mark.parametrize('boundary',(READ,READ+2,WRITE,POST))
def test_actual_pre_post_read_store_archives_resume_returned_replacement(controlled_library,tmp_path,boundary):
    m=seed(controlled_library);until(m,boundary,quantum=1000)
    old=m;before=protected(old);path=tmp_path/f'CONTROLLED-port-bit13-{boundary:x}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    until(m,POST,quantum=1000)
    assert m.board.external_port.configuration=={FIELD:0x2000,CONTROL:0x2080}
    assert m.board.external_port.stage=='unavailable' and m.board.external_port.probe_count==1
    assert m.cpu.reg(0)==0x2080 and m.u32(S+0x14)==0x03B27E25
    assert protected(old)==before


@pytest.mark.parametrize('changed',('width','code','task','return','gate','foreign-lease'))
def test_new_control_reader_rejects_foreign_scope_before_effects(controlled_library,changed):
    m=seed(controlled_library);until(m,READ,quantum=1000)
    if changed=='code':m.memory.write_code(0x03B27D32,b'\xC0\x46')
    elif changed=='task':m.w32(TCB+0x1C,SIZE+4)
    elif changed=='return':m.w32(S+0x14,0x03B27E27)
    elif changed=='gate':m.board.interrupts.depth=1
    elif changed=='foreign-lease':m.device_transaction=(m.board,CONTROL+2,CONTROL+4)
    before=protected(m)
    with pytest.raises(Trap):m.board.read(CONTROL,4 if changed=='width' else 2)
    assert protected(m)==before


def test_store_has_no_guest_side_effects_or_reads_of_expired_and_opaque_fields(controlled_library,monkeypatch):
    m=seed(controlled_library);until(m,WRITE,quantum=1000)
    port=m.board.external_port;prior=fields(port);before=other(m);read=m.read
    def guarded(address,size):
        assert not any(address<end and begin<address+size for begin,end in (
            (OLD_SP,OLD_SP+0x18),(S,S+0x14),(0x031639A8,0x031639E8)))
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',guarded)
        # Direct endpoint unit, intentionally unretired. Do not archive or
        # resume this host store as though the native STRH had executed.
        m.board.write(CONTROL,2,0x2080)
    assert other(m)==before
    prior['configuration'][CONTROL]=0x2080
    assert fields(port)==prior
