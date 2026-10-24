"""Controlled source1 quiet sample; no boot/input claim.

Installation, interrupted task/frame and prior source1 protocol are synthetic.
The command80 STRH and sample BL/bridge/PUSH/gates/poll/decode/POP below execute
original instructions. Initial StartupSample remains its separate9000 policy.
"""
from copy import deepcopy
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import source1_sample as sample_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_platform_services import (e2,sample,e2_complete,sample_done,
    command_ready,request_context)  # noqa: F401
from test_ot756_frame_power import seed_command,POST as POWER_POST
from test_ot756_frame_clock import retire,due,first_status,STACK
from test_ot756_flash_execute import until


REQUEST,STATUS,START,POLL,CLEAR=0x06006048,0x06006028,0x03B72364,0x03B7236A,0x03B72374
S,OUTPUT,LR=0x3C2C0,0x3C2D0,0x03B72361
MODE,FLAGS,SHADOW=0x03163E04,0x03163E05,0x03166B1E
FRAME=(0x03163DF4,SHADOW,0x06002800,0x03B428E3,0x6655A5C7,
       0x06004000,SHADOW,0x16F45,0x06002800,0x16E57)


def fields(obj):
    return deepcopy({k:v for k,v in vars(obj).items() if k not in ('machine','firmware')})


def architecture(m):return export_context(m.cpu.save(),m.cpu)


def advance(m,ticks):
    m.board.timers.advance(ticks)
    m.board.free_counter_alarm.observe_epoch();m.board.frame_clock.observe_epoch()
    m.board.source1_sample.observe_epoch()
    m.board.queued_timer.observe_epoch();m.board.source0_timer.observe_epoch()
    m.board.card_channel_transport.advance(
        m.board.timers.elapsed_ticks,m.board.timers.epochs)
    m.board.uart.advance(m.board.timers.elapsed_ticks,m.board.timers.epochs)


def at(m,pc=START):
    """Component-only synthetic instruction boundary, never an archive positive."""
    for register,value in ((1,1),(2,0x06006040),(3,0xDEADBEEF),(4,OUTPUT),
            (5,SHADOW if pc==START else 0x06006020),(7,0x06002800),
            (8,0x3C2FC),(10,STACK),(13,S),(14,LR)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(pc|1);m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.board.interrupts.depth=1


def seed(m):
    # Complete the existing old policy via its public controlled helpers; no
    # partial fabricated done dictionary is serialized as startup ownership.
    m.write(0x2A24,bytes(0x70));m.w32(0x2A40,0x03B48DA5)
    e2_complete(m)
    m.board.configuration[0x06000800]=0x14
    m.w32(0x3C334,0x03B3768D);m.board.interrupts.mask&=~0x800
    m.w32(0x2A40,0x03B48DAD);m.w32(0x2A30,0x03B46845)
    sample_done(m)
    seed_command(m);m.write(FLAGS,b'\4')
    until(m,POWER_POST,quantum=20)  # Actual original STRH creates command receipt.
    retire(m);due(m);first_status(m)  # Explicit synthetic second IRQ protocol.
    m.write(SHADOW,b'\1\0');m.board.interrupts.mask|=2
    m.board.source1_sample=sample_module.Source1Sample(m)
    m.board.source1_sample.observe_epoch()  # Dormant catch-up after replacement.
    m.write(MODE,b'\1\0')
    for i,value in enumerate(FRAME):m.w32(S+4*i,value)
    at(m)
    return m


@pytest.fixture
def source(controlled_library):return seed(controlled_library)


def protected(m):
    return (architecture(m),fields(m.board.source1_sample),m.read(S,0x28),m.read(MODE,2),
        fields(m.board.frame_clock),fields(m.board.frame_power),fields(m.board.startup_sample),
        m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks,m.board.timers.epochs,
        m.flash.snapshot(),m.device_transaction)


def native_entry(m):
    # Parent two words/handler are synthetic. Both inner PUSHs and argument/
    # gate setup are original; source bytes are poisoned until those PUSHs.
    m.write(S,b'\xA5'*0x20);m.w32(S+0x20,0x06002800);m.w32(S+0x24,0x16E57)
    for register,value in ((3,FRAME[4]),(4,0x06004000),(5,SHADOW),(7,0x06002800),
            (8,0x3C2FC),(10,STACK),(13,0x3C2E0),(14,0x16F41)):
        m.cpu.set_reg(register,value)
    m.board.interrupts.depth=0;m.cpu.branch(0x16F41);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)


def cpu_until(m,address):
    """Actual CPU retirement without a model opportunity/time advance."""
    hook=m.uc.hook_add(UC_HOOK_CODE,lambda uc,*args:uc.emu_stop(),begin=address,end=address)
    try:m.cpu.run(1000)
    finally:m.uc.hook_del(hook)
    assert m.cpu.reg(15)==address and m.pending is None


def test_initial_startup_sample_route_remains_separate_9000(sample):
    m=sample;command_ready(m);request_context(m,START);m.cpu.set_reg(1,1)
    assert not m.board.source1_sample.owns_site(REQUEST)
    m.board.write(REQUEST,2,1);assert m.board.startup_sample.phase=='sample-pending'
    m.board.startup_sample.advance(1);request_context(m,POLL)
    assert m.board.read(STATUS,2)==0x9000 and m.board.source1_sample.calls==0


def test_idle_epoch_accounting_does_not_reopen_code_history_or_frames(controlled_library,monkeypatch):
    m=controlled_library;c=m.board.source1_sample
    monkeypatch.setattr(c,'_source',lambda *a,**k:pytest.fail('idle opportunity did live proof'))
    monkeypatch.setattr(c,'_structure',lambda *a,**k:pytest.fail('idle opportunity scanned history'))
    before=architecture(m),m.board.interrupts.snapshot()
    m.board.timers.advance(3);c.observe_epoch();c.observe_epoch()
    assert (c.last_ticks,c.last_epoch)==(3,1) and c.phase=='idle'
    assert (architecture(m),m.board.interrupts.snapshot())==before


@pytest.mark.parametrize('lease',(False,True))
def test_request_requires_one_positive_epoch_without_guest_output_or_irq_mutation(source,lease):
    m=source;c=m.board.source1_sample
    marker=(m.board,REQUEST,REQUEST+2) if lease else None;m.device_transaction=marker
    before=protected(m);c.write(REQUEST,2,1)
    assert architecture(m)==before[0] and m.read(S,0x28)==before[2]
    assert m.board.interrupts.snapshot()==before[7] and m.device_transaction is marker
    assert c.phase=='pending' and c.calls==0
    m.device_transaction=None
    # Component-only retired-STRH precondition, distinct from native archives.
    m.cpu.branch((START+2)|1);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    c.observe_epoch();assert c.phase=='pending'
    advance(m,1);assert c.phase=='ready' and not c.observed
    at(m,POLL);before=architecture(m),m.read(S,0x28),m.board.interrupts.snapshot()
    assert c.read(STATUS,2)==0x8000
    assert (architecture(m),m.read(S,0x28),m.board.interrupts.snapshot())==before
    assert c.observed and c.calls==0;json.dumps(c.summary())


@pytest.mark.parametrize('changed',('pc','caller','frame','mode','flags','gate','mask','task',
    'command','old-active','old-foreign','copy','periodic-off','sample-off'))
def test_live_owned_irq_command_frame_flags_and_shared_aperture_rejections(source,changed):
    m=source;c=m.board.source1_sample
    if changed=='pc':m.cpu.branch((START+2)|1)
    elif changed=='caller':m.cpu.set_reg(14,LR+2)
    elif changed=='frame':m.w32(S+0x1C,0x16F47)
    elif changed=='mode':m.write(MODE,b'\2')
    elif changed=='flags':m.write(FLAGS,b'\4')
    elif changed=='gate':m.board.interrupts.depth=0
    elif changed=='mask':m.board.interrupts.mask&=~2
    elif changed=='task':m.w32(0x2D30,0x1BBC)
    elif changed=='command':m.board.frame_power.history[-1]['flag_after']=2
    elif changed=='old-active':m.board.startup_sample.phase='sample-pending'
    elif changed=='old-foreign':m.board.startup_sample=SimpleNamespace(machine=m,active=False)
    elif changed=='copy':m.memory.write_code(0x12150,b'\0\0')
    elif changed=='periodic-off':m.profile=replace(m.profile,virtual_periodic_clock=False)
    else:m.profile=replace(m.profile,virtual_startup_sample=False)
    before=protected(m)
    with pytest.raises(Trap):c.write(REQUEST,2,1)
    assert protected(m)==before


@pytest.mark.parametrize('marker',('other','wrong-end','float','list'))
def test_foreign_native_write_lease_is_never_cleared(source,marker):
    m=source;c=m.board.source1_sample
    lease={'other':(m.board.timers,REQUEST,REQUEST+2),'wrong-end':(m.board,REQUEST,REQUEST+4),
        'float':(m.board,float(REQUEST),REQUEST+2),'list':[m.board,REQUEST,REQUEST+2]}[marker]
    m.device_transaction=lease;before=protected(m)
    with pytest.raises(Trap):c.write(REQUEST,2,1)
    assert protected(m)==before and m.device_transaction is lease


def test_poll_and_clear_without_owned_ready_word_reject_before_mutation(source):
    m=source;c=m.board.source1_sample;at(m,POLL);before=protected(m)
    with pytest.raises(Trap):c.read(STATUS,2)
    assert protected(m)==before
    at(m);c.write(REQUEST,2,1);at(m,CLEAR);m.cpu.set_reg(1,0x8000);m.cpu.set_reg(3,0)
    before=protected(m)
    with pytest.raises(Trap):c.write(REQUEST,2,0)
    assert protected(m)==before


@pytest.mark.parametrize('address,width,value',((REQUEST,2,True),(REQUEST,2,1.0),
    (REQUEST,2,0x9000),(REQUEST,True,1),(REQUEST,4,1)))
def test_exact_integer_width_and_word_are_not_generic_inputs(source,address,width,value):
    m=source;before=protected(m)
    with pytest.raises(Trap):m.board.source1_sample.write(address,width,value)
    assert protected(m)==before


def test_original_bl_bridge_request_poll_clear_decode_and_pop_leave_quiet_flags_unchanged(source):
    m=source;c=m.board.source1_sample;native_entry(m)
    until(m,0x16F44,quantum=1000)
    assert c.calls==1 and c.phase=='idle' and c.owner is c.pending is None
    assert m.read(OUTPUT,4)==b'\0\xA5\0\0'  # Actual native stores; untouched byte1.
    assert m.read(MODE,2)==b'\1\0' and m.board.interrupts.depth==0
    assert m.cpu.reg(13)==0x3C2E0 and m.cpu.reg(15)==0x16F44
    assert m.board.startup_sample.phase=='done' and m.board.startup_sample.completed_count==1
    r=c.history[-1]
    assert (r['word'],r['type'],r['payload'])==(0x8000,0,0)
    assert r['ready_ticks']>r['started_ticks'] and r['ready_epoch']>r['started_epoch']


@pytest.mark.parametrize('boundary',(START+2,POLL+2,CLEAR+2))
def test_actual_native_active_and_retired_archive_boundaries_resume_replacement(source,tmp_path,boundary):
    m=source;native_entry(m)
    if boundary==START+2:
        cpu_until(m,boundary);assert m.board.source1_sample.phase=='pending'
    else:until(m,boundary,quantum=1000)
    before=protected(m);path=tmp_path/'source1-sample.state';save_state(m,path)
    restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    until(restored,0x16F44,quantum=1000)
    assert restored.read(OUTPUT,4)==b'\0\xA5\0\0' and restored.board.source1_sample.calls==1
    assert protected(m)==before


@pytest.mark.parametrize('changed',('unretired','gate','status-register','observed','overdue'))
def test_malformed_active_archive_rejects_before_adopting_live_machine(source,tmp_path,changed):
    m=source;native_entry(m);cpu_until(m,START+2);c=m.board.source1_sample
    if changed=='unretired':m.cpu.branch(START|1)
    elif changed=='gate':m.board.interrupts.depth=0
    elif changed=='status-register':m.cpu.set_reg(1,99)
    elif changed=='observed':c.observed=True
    else:c.last_ticks=c.pending['due_ticks'];c.last_epoch+=1
    before=protected(m)
    with pytest.raises(ValueError):c.validate_state()
    path=tmp_path/'invalid.state';save_state(m,path)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_completed_history_never_reopens_expired_low_frames_or_prior_command_frame(source,monkeypatch):
    m=source;native_entry(m);until(m,0x16F44,quantum=1000);c=m.board.source1_sample
    # Advance ordinary synthetic instructions so the last clear's receipt is
    # retired before reusing its low-stack PC/address in this controlled fixture.
    m.memory.write_code(0x50000,b'\xc0\x46'*4);m.cpu.branch(0x50001);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    m.cpu.run(3);m.write(S,b'R'*0x28)
    read=m.read
    def no_expired(address,size):
        assert not(address<S+0x28 and S<address+size),'retired sample frame read'
        return read(address,size)
    monkeypatch.setattr(m,'read',no_expired);c.validate_state();json.dumps(c.summary())
    c.history[-1]['sequence']=True
    with pytest.raises(ValueError):c.validate_state()


def test_sample_policy_mismatch_rejects_before_replacement_construction(source,tmp_path,monkeypatch):
    m=source;path=tmp_path/'old-source1-sample.state'
    with monkeypatch.context() as patch:
        patch.setattr(sample_module,'POLICY','obsolete-quiet-sample-policy');save_state(m,path)
    monkeypatch.setattr(state_module,'construct',lambda *a,**k:pytest.fail('old policy adopted'))
    before=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_cleared_sample_cannot_restart_within_the_same_native_handler_generation(source):
    m=source;native_entry(m);until(m,0x16F44,quantum=1000)
    at(m);before=protected(m)
    with pytest.raises(Trap):m.board.source1_sample.write(REQUEST,2,1)
    assert protected(m)==before and m.board.source1_sample.calls==1
