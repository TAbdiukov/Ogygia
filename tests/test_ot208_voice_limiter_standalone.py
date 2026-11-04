"""Genuine standalone Voice1 source; isolated native echo is not DSP input."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_voice_limiter_bit0 import OpaqueVoiceLimiterBit0Set,ADDRESS,READ_PC,STORE_PC,GATE_PC,PATH
from ot208.voice_limiter_standalone import TAG
from ot208.virtual_wt_stop_service import _digest
from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from tests.test_ot208_voice_limiter_bit0 import native_cpu,REGS


@pytest.fixture(scope='module')
def actual():
    firmware,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_STANDALONE_LIMITER_RUN')
    if not firmware or not run:pytest.skip('external image and genuine standalone limiter pre-read archive required')
    run=Path(run);path=run/'pre-standalone-limiter.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='9a2de2d8c0e2fa174f6a7a7863ce17a106402f025038ae54567cff5f9e8d8a1e'
    proof=json.loads((run/'proof.json').read_text());assert proof['error'] is None and proof['source_changes']==[]
    assert proof['new_contacts'] is False
    profile=OT208Profile(**json.loads((run/'pre-standalone-limiter-diagnostic.json').read_text())['settings'])
    return load_state(OT208Machine(firmware,profile),path)


@pytest.fixture
def f(actual):
    m=actual
    f=SimpleNamespace(image=m.firmware.data,regs=[m.cpu.reg(n)for n in range(16)],flags=m.cpu.cpsr,
        low=bytearray(m.diagnostic_memory_read(0,0x100000)),sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),
        voice=deepcopy(m.voice_afe_requests.snapshot()),wt=deepcopy(m.voice_limiter_stop_snapshot()),
        authority=deepcopy(m.board.sherif.snapshot()),mask=m.board.sherif.word_known_mask(ADDRESS),records=[])
    assert f.wt['native_stop_unissued'] is True and f.mask==0
    def read(address,size):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('standalone evidence attempted functional MMIO')
    def publish(**row):
        assert row==dict(value=1,pc=STORE_PC,voice_request_sha256=_digest(f.voice['captured_requests'][0]))
        assert not f.records;f.records.append(row);f.mask=1
        f.authority.setdefault('partial_words',{})[ADDRESS]=dict(representative=1,known_mask=1,unknown_mask=0xFFFE)
    f.args=dict(memory_read=read,registers=lambda n:f.regs[n],cpsr=lambda:f.flags,
        voice_snapshot=lambda:deepcopy(f.voice),wt_stop_snapshot=lambda:deepcopy(f.wt),
        sherif_snapshot=lambda:deepcopy(f.authority),word_known_mask=lambda a:f.mask,record_partial=publish)
    f.owner=OpaqueVoiceLimiterBit0Set(f.image,**f.args,enabled=True)
    f.evidence=(f.image,dict(registers=dict(registers=f.regs,cpsr=f.flags)),bytes(f.low),bytes(f.sram))
    return f


def admit(f):return f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])


def execute(f,order='board-first'):
    cpu,reset=native_cpu(f.evidence);reset()
    f.owner._regs=lambda n:cpu.reg_read(REGS[n]);f.owner._cpsr=lambda:cpu.reg_read(arm.UC_ARM_REG_CPSR)
    def code(uc,pc,width,user):
        if pc in PATH:
            f.owner.observe_instruction(pc,r0=uc.reg_read(REGS[0]),r1=uc.reg_read(REGS[1]),r2=uc.reg_read(REGS[2]),
                cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR),sp=uc.reg_read(REGS[13]))
        if pc==GATE_PC:uc.emu_stop()
    def read(uc,kind,address,width,value,user):
        assert f.owner.read_override(address,width,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]),r2=uc.reg_read(REGS[2]))==0
        uc.mem_write(address,bytes(width))
    def write(uc,kind,address,width,value,user):
        board=lambda:f.owner.write_override(address,width,value,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]))
        global_=lambda:f.owner.observe_guest_write(address,width,value,pc=uc.reg_read(REGS[15]))
        a,b=(board,global_)if order=='board-first'else(global_,board)
        a();assert not f.records and f.mask==0
        b();assert len(f.records)==1 and f.mask==1
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE,write);cpu.emu_start(READ_PC|1,0,count=32)
    assert cpu.reg_read(REGS[15])==GATE_PC and cpu.reg_read(REGS[0])==0x10 and cpu.reg_read(REGS[1])==2
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
    assert cpu.mem_read(0,len(f.low))==f.low and cpu.mem_read(0x40000000,len(f.sram))==f.sram
    f.owner.validate_state();return cpu


@pytest.mark.parametrize('order',['board-first','global-first'])
def test_actual_standalone_source_has_no_midi_parent_and_confines_native_echo(f,order):
    before=deepcopy(f.voice),deepcopy(f.wt)
    execute(f,order)
    source=f.owner.snapshot()['captured_source']
    assert 'stop_request_sha256'not in source and source['standalone_voice_source']['tag']==TAG
    assert source['standalone_voice_source']['am_queue_words'][:4]==[0x10,0,4,4]
    assert source['standalone_voice_source']['unissued_stop_source']['request'] is None
    assert (f.voice,f.wt)==before and f.owner.snapshot()['unknown_mask']==0xFFFE


@pytest.mark.parametrize('kind',['unchecked','false','inputs','stage','request','counter-bool','enabled',
    'partial-tone','voice','AM','callback','code','frame','mask'])
def test_synthetic_bad_source_cannot_publish_or_invent_missing_stop(f,kind):
    if kind=='unchecked':f.wt.pop('native_stop_unissued')
    elif kind=='false':f.wt['native_stop_unissued']=False
    elif kind=='inputs':f.wt['virtual_inputs']=[{}]
    elif kind=='stage':f.wt['event_stage']=1
    elif kind=='request':f.wt['request']={'damaged':True}
    elif kind=='counter-bool':f.wt['issued_notifications']=False
    elif kind=='enabled':f.wt['enabled']=0
    elif kind=='partial-tone':f.wt['pending_native_tone_on']={'admission':{}}
    elif kind=='voice':f.voice['captured_requests'][0]['prior_authored_word']=1
    elif kind=='AM':f.low[0x45BB8]=3
    elif kind=='callback':f.low[0x45BD4]^=2
    elif kind=='code':data=bytearray(f.image);data[0xD977A]^=1;f.image=bytes(data)
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+20]^=2
    else:f.mask=1
    before=f.owner.snapshot(),deepcopy(f.authority)
    with pytest.raises(Trap):admit(f)
    assert (f.owner.snapshot(),f.authority)==before and not f.records


def test_issued_or_damaged_stop_never_falls_back_to_new_standalone_mode(f):
    f.wt.update(request={'actual':'old-request'},recorded_native_stop_requests=1,issued_notifications=7,
        pending_native_tone_on={'admission':{},'consumer_store':{},'consumer_commit':None},native_stop_unissued=True)
    with pytest.raises(Trap):admit(f)
    assert f.owner._source is None and not f.records


def test_all65536_initial_words_echo_their_upper15_then_converge(f):
    cpu,reset=native_cpu(f.evidence);value=[0];path=[];writes=[]
    def code(uc,pc,width,user):
        path.append(pc)
        if pc==GATE_PC:uc.emu_stop()
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.hook_add(UC_HOOK_MEM_READ,lambda uc,k,a,w,v,u:uc.mem_write(a,value[0].to_bytes(2,'little')),begin=ADDRESS,end=ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE,lambda uc,k,a,w,v,u:writes.append((a,w,v,uc.reg_read(REGS[15]))))
    expected=f.regs[:15];expected[0:2]=[0x10,2]
    for n in range(65536):
        value[0]=n;path.clear();writes.clear();reset();cpu.emu_start(READ_PC|1,0,count=32)
        assert path==[READ_PC,*PATH] and writes==[(ADDRESS,2,n|1,STORE_PC)]
        assert [cpu.reg_read(reg)for reg in REGS[:15]]==expected
        assert cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033


@pytest.mark.parametrize('kind',['tag','voice','unissued','am','code','evidence'])
def test_retained_standalone_proof_rejects_typed_source_corruption(f,kind):
    execute(f);proof=f.owner._source['standalone_voice_source']
    if kind=='tag':proof['tag']='other'
    elif kind=='voice':proof['voice_request_sha256']='0'*64
    elif kind=='unissued':proof['unissued_stop_source']['native_stop_unissued']=False
    elif kind=='am':proof['am_queue_words'][0]=0
    elif kind=='code':proof['native_code_sha256']='0'*64
    else:proof['evidence_sha256']='0'*64
    if kind!='evidence':proof['evidence_sha256']=_digest({k:v for k,v in proof.items()if k!='evidence_sha256'})
    with pytest.raises((Trap,ValueError)):f.owner.validate_state()


def test_closed_standalone_does_not_requery_new_stop_or_expired_frame(f):
    execute(f);before=deepcopy(f.owner.snapshot())
    f.owner._wt=lambda:pytest.fail('retained standalone acquired a new MIDI parent')
    f.owner._read=lambda *a:pytest.fail('retained standalone reread an expired frame')
    f.owner.validate_state();assert f.owner.snapshot()==before
