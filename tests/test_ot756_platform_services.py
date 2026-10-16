"""Bounded platform service fixtures; virtual sample is no physical reading."""
from copy import deepcopy
from dataclasses import replace
import json
from types import SimpleNamespace
import zipfile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.platform_services import (COMMAND,COMMAND_STATUS,CONFIGURATION,E2_REGISTERS,
    E2_STATUS,REQUEST,SAMPLE_STATUS,SAMPLE_WORD)
from ot756.profile import OT756Profile
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401

STACK=0x2A34


def at(machine,pc,sp=STACK,lr=0x03B376A9):
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)
    machine.cpu.set_reg(13,sp);machine.cpu.set_reg(14,lr);machine.cpu.branch(pc|1)


@pytest.fixture
def e2(controlled_library):
    m=controlled_library;m.write(STACK,bytes(0x60));m.w32(STACK+0xC,0x03B48DA5)
    m.cpu.set_reg(4,0);m.cpu.set_reg(2,0)
    return m


def e2_write(m,index):
    address=E2_REGISTERS[index]
    at(m,0x03BBA038 if index==0 else 0x03BBA03A if index==1 else 0x03BBA042)
    m.cpu.set_reg(0,0x0600E280 if index<2 else index-2);m.cpu.set_reg(1,address)
    m.board.e2_init.write(address,2,0)


def e2_complete(m):
    for i in range(18):e2_write(m,i)
    at(m,0x03BBA050);m.cpu.set_reg(0,0x0600E200);m.cpu.set_reg(1,0x0600E298)
    assert m.board.e2_init.read(E2_STATUS,2)==0


@pytest.fixture
def sample(e2):
    """Synthetic proven-boundary metadata; original function case below is separate."""
    m=e2;e2_complete(m)
    m.board.configuration[COMMAND]=0x14
    m.w32(0x3C334,0x03B3768D);m.board.interrupts.mask&=~0x800
    m.w32(STACK+0xC,0x03B48DAD);m.w32(STACK-4,0x03B46845)
    m.write(STACK,b'\xC7\xA5\x55\x66')
    return m


def command_context(m,pc):
    at(m,pc,lr=0x03B72387 if pc in (0x03B46852,0x03B4685E) else 0x03B4682D)
    m.cpu.set_reg(4,COMMAND)


def request_context(m,pc):
    at(m,pc,STACK-0x10,0x03B72361)
    m.cpu.set_reg(4,STACK);m.cpu.set_reg(2,0x06006040);m.cpu.set_reg(5,0x06006020)
    m.board.interrupts.depth=1


def command_pending(m):
    command_context(m,0x03B46830);m.cpu.set_reg(0,0x80)
    m.board.write(COMMAND,2,0x80)


def command_ready(m):
    command_pending(m);m.board.startup_sample.advance(1)
    command_context(m,0x03B46832);assert m.board.read(COMMAND_STATUS,2)==1


def sample_pending(m):
    command_ready(m);request_context(m,0x03B72364);m.cpu.set_reg(1,1)
    m.board.write(REQUEST,2,1)


def sample_ready(m):
    sample_pending(m);m.board.startup_sample.advance(1)
    request_context(m,0x03B7236A);assert m.board.read(SAMPLE_STATUS,2)==SAMPLE_WORD


def sample_cleared(m):
    sample_ready(m);request_context(m,0x03B72374)
    m.cpu.set_reg(1,SAMPLE_WORD);m.cpu.set_reg(3,0);m.board.write(REQUEST,2,0)


def native_decode_boundary(m):
    # Synthetic fixture of the two original stores; whole native test executes them.
    m.write(STACK,b'\x01');m.write(STACK+2,bytes(2));m.board.interrupts.depth=0


def sample_done(m):
    sample_cleared(m);native_decode_boundary(m)
    command_context(m,0x03B46852);assert m.board.read(CONFIGURATION,2)==0
    command_context(m,0x03B4685E);m.cpu.set_reg(0,0);m.board.write(CONFIGURATION,2,0)


def protected(m):
    return (export_context(m.cpu.save(),m.cpu),m.read(STACK-0x10,0x70),
        deepcopy(m.board.e2_init.summary()),deepcopy(m.board.startup_sample.summary()),
        m.board.interrupts.snapshot(),m.board.power.summary(),m.flash.snapshot())


def test_e2_exact_zero_stores_and_discard_do_not_create_irq_or_ready(e2):
    before=e2.board.interrupts.snapshot(),e2.read(STACK,0x60)
    e2_complete(e2);port=e2.board.e2_init
    assert port.phase=='initialized' and port.next_write==18 and port.discarded_reads==1
    assert port.registers=={a:0 for a in E2_REGISTERS}
    assert (e2.board.interrupts.snapshot(),e2.read(STACK,0x60))==before
    # Its retired frame may be reused by the next native caller.
    e2.w32(STACK+0xC,0);port.validate_state()


@pytest.mark.parametrize('changed',('width','nonzero','order','index','register','caller','frame','mode','code','literal','handler-read'))
def test_e2_unknown_contexts_stay_strict(e2,changed):
    m=e2;at(m,0x03BBA038);m.cpu.set_reg(0,0x0600E280)
    address,width,value=E2_REGISTERS[0],2,0
    if changed=='width':width=4
    elif changed=='nonzero':value=1
    elif changed=='order':address=E2_REGISTERS[1]
    elif changed=='index':m.cpu.branch(0x03BBA043);m.cpu.set_reg(0,15)
    elif changed=='register':m.cpu.set_reg(2,1)
    elif changed=='caller':m.cpu.set_reg(14,0x03B376AB)
    elif changed=='frame':m.w32(STACK+0xC,0)
    elif changed=='mode':m.uc.reg_write(UC_ARM_REG_CPSR,0x32)
    elif changed in ('code','literal'):
        a=0x03BBA032 if changed=='code' else 0x03BBA054;m.memory.write_code(a,bytes([m.read(a,1)[0]^1]))
    else:m.cpu.branch(0x03B37693)
    before=protected(m)
    with pytest.raises(Trap):
        if changed=='handler-read':m.board.read(E2_STATUS,2)
        else:m.board.e2_init.write(address,width,value)
    assert protected(m)==before


@pytest.mark.parametrize('step',(1,7,18))
def test_e2_partial_state_roundtrip_preserves_exact_prefix_and_reset(e2,tmp_path,step):
    for i in range(step):e2_write(e2,i)
    path=tmp_path/'e2.ppst';save_state(e2,path);before=protected(e2)
    restored=load_state(e2,path);assert protected(restored)==before
    for i in range(step,18):e2_write(restored,i)
    at(restored,0x03BBA050);restored.cpu.set_reg(0,0x0600E200);restored.cpu.set_reg(1,0x0600E298)
    assert restored.board.read(E2_STATUS,2)==0
    reset=restored.reset();assert reset.board.e2_init.phase=='reset' and reset.board.e2_init.registers=={}


def test_command_and_sample_readiness_are_separate_causal_events(sample):
    m=sample;s=m.board.startup_sample;old=m.read(STACK,4)
    command_pending(m);command_context(m,0x03B46832)
    assert m.board.read(COMMAND_STATUS,2)==0
    s.advance(0);assert m.board.read(COMMAND_STATUS,2)==0
    s.advance(1);assert m.board.read(COMMAND_STATUS,2)==1
    request_context(m,0x03B72364);m.cpu.set_reg(1,1);m.board.write(REQUEST,2,1)
    request_context(m,0x03B7236A)
    assert m.board.read(SAMPLE_STATUS,2)==0 and m.read(STACK,4)==old
    s.advance(1)
    for _ in range(3):assert m.board.read(SAMPLE_STATUS,2)==0x9000
    assert m.read(STACK,4)==old and not m.board.interrupts.causes
    s.validate_state()


@pytest.mark.parametrize('changed',('disabled','wrong-parent','e2-stack','handler','masked','power',
    'width','source','caller','mode','code','literal'))
def test_initial_command_requires_exact_owned_software_progress(sample,changed):
    m=sample;command_context(m,0x03B46830);m.cpu.set_reg(0,0x80);width=2
    if changed=='disabled':m.profile=replace(m.profile,virtual_startup_sample=False)
    elif changed=='wrong-parent':m.w32(STACK+0xC,0)
    elif changed=='e2-stack':m.board.e2_init.retired_sp+=4
    elif changed=='handler':m.w32(0x3C334,0)
    elif changed=='masked':m.board.interrupts.mask|=0x800
    elif changed=='power':m.board.power.phase='off'
    elif changed=='width':width=4
    elif changed=='source':m.cpu.set_reg(0,0)
    elif changed=='caller':m.cpu.set_reg(14,0x03B4682F)
    elif changed=='mode':m.uc.reg_write(UC_ARM_REG_CPSR,0x32)
    else:
        a=0x03B46824 if changed=='code' else 0x03B46A80;m.memory.write_code(a,bytes([m.read(a,1)[0]^1]))
    before=protected(m)
    with pytest.raises(Trap):m.board.write(COMMAND,width,0x80)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('early-clear','wrong-word','foreign-output','gate','alternate-caller','byte1'))
def test_sample_does_not_authorize_other_callers_or_unobserved_data(sample,changed):
    m=sample
    if changed=='early-clear':sample_pending(m)
    else:sample_ready(m)
    request_context(m,0x03B72374);m.cpu.set_reg(1,0x9000);m.cpu.set_reg(3,0)
    if changed=='wrong-word':m.cpu.set_reg(1,0xA000)
    elif changed=='foreign-output':m.cpu.set_reg(4,STACK+4)
    elif changed=='gate':m.board.interrupts.depth=0
    elif changed=='alternate-caller':m.w32(STACK-4,0x03B40001)
    elif changed=='byte1':m.write(STACK+1,b'\0')
    before=protected(m)
    with pytest.raises(Trap):m.board.write(REQUEST,2,0)
    assert protected(m)==before


@pytest.mark.parametrize('point',('command-pending','command-ready','sample-pending','sample-ready',
    'sample-cleared','partial-decode','config-read','done'))
def test_startup_event_state_roundtrip_cancels_on_reset_without_forcing_decode(sample,tmp_path,point):
    m=sample
    if point=='command-pending':command_pending(m)
    elif point=='command-ready':command_ready(m)
    elif point=='sample-pending':sample_pending(m)
    elif point=='sample-ready':sample_ready(m)
    elif point in ('sample-cleared','partial-decode','config-read'):sample_cleared(m)
    else:sample_done(m)
    if point=='partial-decode':m.write(STACK,b'\x01')
    elif point=='config-read':
        native_decode_boundary(m);command_context(m,0x03B46852);m.board.read(CONFIGURATION,2)
    path=tmp_path/f'{point}.ppst';save_state(m,path);before=protected(m)
    restored=load_state(m,path);assert protected(restored)==before
    s=restored.board.startup_sample
    if point in ('command-pending','sample-pending'):
        s.advance(1);assert s.phase==('command-ready' if point=='command-pending' else 'sample-ready')
    reset=restored.reset();assert reset.board.startup_sample.phase=='reset' and reset.board.startup_sample.pending is None
    assert reset.board.startup_sample.marks=={} and not reset.flash.path.exists()
    assert protected(m)==before


@pytest.mark.parametrize('corruption',('ready-now','overdue','reserved','owner','gate','gate-lost','fake-sample','observed'))
def test_impossible_startup_state_is_rejected(sample,corruption):
    m=sample;sample_pending(m);s=m.board.startup_sample
    if corruption=='ready-now':s.marks['sample-ready']=[s.elapsed_ticks,s.epochs]
    elif corruption=='overdue':s.elapsed_ticks+=1
    elif corruption=='reserved':s.configuration=1
    elif corruption=='owner':s.owner['sp']+=4
    elif corruption=='gate':s.sample_gate_depth=0
    elif corruption=='gate-lost':m.board.interrupts.depth=0
    elif corruption=='fake-sample':s.latched_sample=0xA123
    else:s.sample_observed=True
    with pytest.raises(ValueError):s.validate_state()


@pytest.mark.parametrize('corruption',('zero-captured-gate','missing-output','float-mark','missing-owner'))
def test_mutated_pending_event_does_not_publish_virtual_ready(sample,corruption):
    sample_pending(sample);s=sample.board.startup_sample
    if corruption=='zero-captured-gate':s.sample_gate_depth=0;sample.board.interrupts.depth=0
    elif corruption=='missing-output':s.output_before=None
    elif corruption=='float-mark':s.marks['sample-start'][0]=float(s.marks['sample-start'][0])
    else:s.owner=None
    before=s.elapsed_ticks,s.epochs
    with pytest.raises(Trap):s.advance(1)
    assert s.phase=='sample-pending' and s.latched_sample is None and (s.elapsed_ticks,s.epochs)==before


@pytest.mark.parametrize('corruption',('misaligned','foreign-e2','disabled'))
def test_retired_sample_state_keeps_typed_shared_platform_proof(sample,corruption):
    sample_done(sample);s=sample.board.startup_sample
    if corruption=='misaligned':s.retired_sp+=1
    elif corruption=='foreign-e2':sample.board.e2_init.retired_sp+=4
    else:sample.profile=replace(sample.profile,virtual_startup_sample=False)
    with pytest.raises(ValueError):s.validate_state()


@pytest.mark.parametrize('replacement',('changed-raw-refs','lying-initial-image'))
def test_virtual_ready_requires_actual_supported_raw_backing(sample,replacement):
    m=sample
    if replacement=='changed-raw-refs':
        command_pending(m)
        raw=bytes(bytearray(m.firmware.file_data))
        object.__setattr__(m.firmware,'data',raw);object.__setattr__(m.firmware,'file_data',raw)
        command_context(m,0x03B46832)
        with pytest.raises(Trap,match='backing'):m.board.read(COMMAND_STATUS,2)
    else:
        original=m.firmware;raw=bytearray(original.file_data);raw[0]^=1
        m.firmware=SimpleNamespace(data=raw,file_data=raw,sha256=original.sha256)
        command_context(m,0x03B46830);m.cpu.set_reg(0,0x80)
        with pytest.raises(Trap,match='actual raw'):m.board.write(COMMAND,2,0x80)
    assert m.board.startup_sample.phase!='command-ready'


@pytest.mark.parametrize('name',('E2_POLICY','SAMPLE_POLICY'))
def test_foreign_component_policy_rejects_before_construct(sample,tmp_path,monkeypatch,name):
    import ot756.platform_services as module
    sample_pending(sample);path=tmp_path/'policy.ppst';save_state(sample,path)
    monkeypatch.setattr(module,name,getattr(module,name)+'-foreign');before=protected(sample)
    def forbidden(*args,**kwargs):pytest.fail('foreign policy constructed a session')
    monkeypatch.setattr('ot756.state.construct',forbidden)
    with pytest.raises(ValueError,match='different device'):load_state(sample,path)
    assert protected(sample)==before


@pytest.mark.parametrize('corruption',('gate','sample','extra-register','retired-sp','overdue'))
def test_malformed_platform_archive_rejects_before_live_effects(sample,tmp_path,corruption):
    m=sample;sample_pending(m);path=tmp_path/'valid.ppst';save_state(m,path)
    with zipfile.ZipFile(path) as archive:members={name:archive.read(name) for name in archive.namelist()}
    manifest=json.loads(members['manifest.json']);nodes=manifest['graph']['nodes']
    node=lambda name:next(n for n in nodes if n.get('cls')=='ot756.'+name)
    service=node('platform_services.StartupSample');init=node('platform_services.E2Initialization')
    if corruption=='gate':node('interrupts.InterruptController')['attrs']['depth']=0
    elif corruption=='sample':service['attrs']['latched_sample']=SAMPLE_WORD
    elif corruption=='retired-sp':init['attrs']['retired_sp']=STACK+1
    elif corruption=='overdue':service['attrs']['elapsed_ticks']+=1
    else:nodes[init['attrs']['registers']['ref']]['items'].append([0x0600E200,0])
    members['manifest.json']=json.dumps(manifest).encode();bad=tmp_path/'bad.ppst'
    with zipfile.ZipFile(bad,'w') as archive:
        for name,data in members.items():archive.writestr(name,data)
    before=protected(m)
    with pytest.raises(ValueError):load_state(m,bad)
    assert protected(m)==before


@pytest.mark.parametrize('value',(0,1,1.0,None,'true'))
def test_virtual_sample_profile_requires_exact_boolean(value):
    with pytest.raises(ValueError):OT756Profile(virtual_startup_sample=value)


def test_original_e2_and_command_sample_decode_execute_as_native_instructions(controlled_library):
    """Manual original-function entries on original copied code; not reset boot."""
    m=controlled_library;m.board.configuration[COMMAND]=0x14
    m.write(STACK-0x10,bytes(0x70));m.write(STACK,b'\xC7\xA5\x55\x66')
    before_nor=m.flash.snapshot();events=[]
    def observe(uc,address,width,data):
        if address in (0x03B48DA4,0x03B72374,0x03B7237E,0x03B72382,0x03B4685E,0x03B48DAC):
            events.append((address,m.cpu.reg(0),m.cpu.reg(1),m.read(STACK,4)))
        if address in (0x03B48DA4,0x03B48DAC):m.pending=('stop','CONTROLLED_PLATFORM_RETURN');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,observe)
    at(m,0x03B376A0,STACK+0x10,0x03B48DA5)
    assert m.run(100)=='CONTROLLED_PLATFORM_RETURN'
    assert m.board.e2_init.phase=='initialized' and m.u32(0x3C334)==0x03B3768D
    assert not m.board.interrupts.mask&0x800 and not m.board.interrupts.causes
    at(m,0x03B46824,STACK+0x10,0x03B48DAD)
    m.cpu.set_reg(3,0x6655A5C7)
    assert m.run(1000,quantum=100)=='CONTROLLED_PLATFORM_RETURN'
    m.uc.hook_del(hook)
    assert [e[0] for e in events]==[0x03B48DA4,0x03B72374,0x03B7237E,0x03B72382,0x03B4685E,0x03B48DAC]
    assert events[1][2]==SAMPLE_WORD and events[2][3]==b'\xC7\xA5\x55\x66'
    assert events[3][3]==b'\x01\xA5\0\0' and m.read(STACK,4)==b'\x01\xA5\0\0'
    assert m.cpu.reg(0)==0 and m.cpu.reg(13)==STACK+0x10
    assert m.board.startup_sample.phase=='done' and m.board.startup_sample.completed_count==1
    assert m.board.interrupts.depth==0 and not m.board.interrupts.causes
    after=m.flash.snapshot();assert after['elapsed_ticks']>before_nor['elapsed_ticks']
    assert {k:v for k,v in after.items() if k!='elapsed_ticks'}=={k:v for k,v in before_nor.items() if k!='elapsed_ticks'}
    m.board.e2_init.validate_state();m.board.startup_sample.validate_state()
