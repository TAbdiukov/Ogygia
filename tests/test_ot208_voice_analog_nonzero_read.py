"""Genuine native13 sources; private CPU exhaustive proof is not readback."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_voice_analog_nonzero_read import OpaqueVoiceAnalogNonzeroRead,ADDRESS,READ_PC,FRAME_SP,PATH
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_ANALOG_NONZERO_RUN')
    if not fw or not run:pytest.skip('external image and genuine native13 nonzero pre-read archive required')
    run=Path(run);path=run/'pre-voice-analog-read.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='24ceef296295fac16e1a7a6ff221d0950fb453ac30dff606cf6149556a1a1d65'
    proof=json.loads((run/'proof.json').read_text());assert proof['error']is None and proof['source_changes']==[]
    assert proof['new_contacts']is False
    profile=OT208Profile(**json.loads((run/'pre-voice-analog-read-diagnostic.json').read_text())['settings'])
    return load_state(OT208Machine(fw,profile),path)


@pytest.fixture
def f(actual):
    m=actual;row=m.audio_runtime_epochs.active
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        flags=m.cpu.cpsr,tick=m.device_clock(),word=(0x13,0x1F),calls=0,
        sources=dict(stop=deepcopy(row.stop.snapshot()),off=deepcopy(row.off.snapshot()),
            analog=deepcopy(m.analog_audio_power_request.snapshot()),voice=deepcopy(m.voice_dac_route_requests.snapshot())))
    def read(address,size):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('ordinary source read functional MMIO')
    def sources():f.calls+=1;return deepcopy(f.sources)
    f.kwargs=dict(memory_read=read,registers=lambda n:f.regs[n],source_snapshot=sources,
        authored_word=lambda:f.word,device_clock=lambda:f.tick,enabled=True)
    f.owner=OpaqueVoiceAnalogNonzeroRead(f.image,**f.kwargs)
    return f


def issue(f,**changes):
    return f.owner.read_override(**(dict(address=ADDRESS,width=2,pc=READ_PC,sp=FRAME_SP,r2=f.regs[2])|changes))


def execute(f,flags=None,regs=None):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags if flags is None else flags)
    for reg,value in zip(REGS,f.regs if regs is None else regs):cpu.reg_write(reg,value)
    owner=OpaqueVoiceAnalogNonzeroRead(f.image,**(f.kwargs|dict(memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(REGS[n]))))
    writes=[]
    def read(uc,kind,address,width,value,user):
        assert owner.read_override(address,width,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]),r2=uc.reg_read(REGS[2]))==0x13
        uc.mem_write(address,b'\x13\0')
    def code(uc,pc,width,user):
        if owner.sequence_pending:owner.observe_instruction(pc,r0=uc.reg_read(REGS[0]),r1=uc.reg_read(REGS[1]),
            r2=uc.reg_read(REGS[2]),cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR),sp=uc.reg_read(REGS[13]))
        if pc==PATH[-1]:uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE,lambda uc,k,a,w,v,u:writes.append((a,w,v)))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.emu_start(READ_PC|1,0,count=20)
    assert not writes and owner._completed and owner._last_pc==PATH[-1]
    assert bytes(cpu.mem_read(0,len(f.low)))==f.low and bytes(cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    return owner,cpu


def test_private_actual_nine_instructions_discard_upper11_and_reload_known_am2_without_store(f):
    old=deepcopy(f.sources);owner,cpu=execute(f)
    assert f.sources==old and owner.snapshot()['representative']==0x13
    assert owner.snapshot()['known_mask']==0x1F and owner.snapshot()['unknown_mask']==0xFFE0
    assert cpu.reg_read(REGS[1])==2 and cpu.reg_read(REGS[2])==f.regs[2]
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
    assert owner._receipt['stop_request_sha256'] is not None and owner._receipt['entry_cpsr']==f.flags
    owner.validate_state()


def test_all2048_reserved_patterns_take_identical_nonzero_path_and_am2_clobber(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    final=None
    for upper in range(2048):
        word=0x13|(upper<<5);cpu.mem_write(ADDRESS,word.to_bytes(2,'little'))
        cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
        for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
        cpu.emu_start(READ_PC|1,PATH[-1],count=20)
        result=tuple(cpu.reg_read(r)for r in REGS),cpu.reg_read(arm.UC_ARM_REG_CPSR)
        if final is None:final=result
        assert result==final and cpu.mem_read(ADDRESS,2)==word.to_bytes(2,'little')
    assert final[0][1]==2 and final[1]==0x20000033


def test_known_retained_registers_and_initial_nzcv_are_recorded_not_zero_allowlisted(f):
    for nzcv in range(16):
        regs=list(f.regs);regs[2]=0xDEADBEEF;regs[3]=0x12345678
        owner,cpu=execute(f,(nzcv<<28)|0x33,regs)
        assert owner._entry[2:4]==(0xDEADBEEF,0x12345678)
        assert owner._receipt['entry_cpsr']==(nzcv<<28)|0x33
        assert cpu.reg_read(REGS[2])==0xDEADBEEF and cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
        owner.validate_state()


@pytest.mark.parametrize('kind',['disabled','other-address','other-pc','full-known','other-control','unknown-mask'])
def test_early_delegation_never_builds_full_source_or_reads_registers(f,kind):
    args={}
    if kind=='disabled':f.owner.enabled=False
    elif kind=='other-address':args['address']=ADDRESS+4
    elif kind=='other-pc':args['pc']=READ_PC+2
    elif kind=='full-known':f.word=(0x13,0xFFFF)
    elif kind=='other-control':f.word=(0,0x1F)
    else:f.word=(0x13,0)
    f.owner._source=lambda:pytest.fail('early delegation built full source')
    f.owner._regs=lambda *args:pytest.fail('early delegation read registers')
    arguments=dict(address=ADDRESS,width=2,pc=READ_PC,sp=FRAME_SP,r2=0)|args
    assert f.owner.read_override(**arguments)is None and not f.owner._issued


@pytest.mark.parametrize('kind',['width','sp','operand','frame','code','am','flags','queue','state2','fake839',
    'off','off-request','voice','analog-word','mask','record','source','future-request'])
def test_synthetic_changed_actual_source_cannot_issue_unknown_physical_word(f,kind):
    args={}
    if kind=='width':args['width']=4
    elif kind=='sp':args['sp']=FRAME_SP+4
    elif kind=='operand':args['r2']=f.regs[2]-1
    elif kind=='frame':f.sram[FRAME_SP-0x40000000+0x44]^=1
    elif kind=='code':f.image=f.image[:0xD8EE8]+bytes([f.image[0xD8EE8]^1])+f.image[0xD8EE9:]
    elif kind=='am':f.low[0x45BAC]=0
    elif kind=='flags':f.low[0x45B78]=0
    elif kind=='queue':f.low[0x45B80]-=1
    elif kind=='state2':f.sources['stop']['native_state2_observed']=False
    elif kind=='fake839':f.sources['stop']['captured_pending_vbi839']={}
    elif kind=='off':f.sources['off']['completed']=False
    elif kind=='off-request':f.sources['off']['stop_request_sha256']='0'*64
    elif kind=='voice':f.sources['voice']['captured_analog_request']=None
    elif kind=='analog-word':f.sources['analog']['authored_configuration_word']=0xFF
    elif kind=='mask':f.sources['analog']['partial_control_word']['known_mask']=0xFFFF
    elif kind=='record':f.sources['analog']['captured_voice_dac_route_request']['proof']['tone_request_sha256']='0'*64
    elif kind=='source':f.sources['stop']['native_call_stop']['evidence_sha256']='0'*64
    else:f.sources['stop']['invalidating_stop_write']={'unobserved':True}
    try:result=issue(f,**args)
    except(Trap,ValueError):pass
    else:assert result is None
    assert f.owner._receipt is None and not f.owner._issued


def test_unknown_register_cannot_escape_into_any_store_or_another_instruction(f):
    assert issue(f)==0x13
    with pytest.raises(Trap):f.owner.write_override(0x80400024,2,0,pc=READ_PC+2)
    with pytest.raises(Trap):f.owner.observe_guest_write(0x1000,4,0,pc=READ_PC+2)
    with pytest.raises(Trap):f.owner.observe_instruction(READ_PC+4,r0=0,r1=0,r2=0,cpsr=0x33,sp=FRAME_SP)
    with pytest.raises(ValueError):f.owner.validate_state()


@pytest.mark.parametrize('kind',['entry','frame','source','step','lastpc','known','clock','flags'])
def test_synthetic_closed_receipt_cannot_drop_its_actual_source_or_gate(f,kind):
    owner,_=execute(f)
    if kind=='entry':owner._entry=tuple([0,*owner._entry[1:]])
    elif kind=='frame':owner._frame=bytes(0x48)
    elif kind=='source':owner._receipt['stop_request_sha256']='0'*64
    elif kind=='step':owner._step=0
    elif kind=='lastpc':owner._last_pc-=2
    elif kind=='known':f.sources['analog']['partial_control_word']['known_mask']=0xFFFF
    elif kind=='clock':f.tick-=1
    else:owner._receipt['entry_cpsr']=True
    with pytest.raises((Trap,ValueError)):owner.validate_state()


def test_later_authority_metadata_does_not_rebase_or_reread_the_closed_source(f):
    owner,_=execute(f);before=deepcopy(owner.snapshot())
    f.sources['analog'].update(authored_configuration_word=0x10,diagnostic_extension={'later':True},
        partial_control_word=dict(representative=0x10,known_mask=0x1F,unknown_mask=0xFFE0))
    f.word=(0x10,0x1F);owner._read=lambda *args:pytest.fail('closed proof reread an expired frame')
    owner.validate_state();assert owner.snapshot()==before
