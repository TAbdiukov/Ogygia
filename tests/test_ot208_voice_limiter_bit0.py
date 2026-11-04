"""Actual limiter consumer; synthetic source negatives and raw all-U16 proof."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.opaque_voice_limiter_bit0 import OpaqueVoiceLimiterBit0Set,ADDRESS,READ_PC,STORE_PC,GATE_PC,PATH
from ot208.variant import load_unlocked
from ot208.virtual_wt_stop_service import _digest
from phoneemu.errors import Trap

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_LIMITER_RUN')
    if not image or not root:pytest.skip('external image and genuine VAFEON-to-limiter archive required')
    root=Path(root);path=root/'pre-limiter.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='cb65bd30afbfb5d73313f3cadf605f525b68f921360ea74007d8a51b2bb0d425'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['new_contacts'] is False
    assert json.loads((root/'limiter-authority-before.json').read_text())==dict(value=None,known_mask=0)
    return (load_unlocked(image)[0].data,json.loads((root/'voice-request-diagnostic.json').read_text()),
        (root/'low-ram.bin').read_bytes(),(root/'sram.bin').read_bytes(),proof['voice'])


@pytest.fixture
def fixture(evidence):
    image,d,low,sram,voice=evidence
    f=SimpleNamespace(image=image,regs=d['registers']['registers'][:],flags=d['registers']['cpsr'],
        low=bytearray(low),sram=bytearray(sram),voice=deepcopy(voice),
        wt=deepcopy(d['virtual_wt_stop_cycle']),authority=deepcopy(d['known_mcu_sherif']),mask=0,records=[])
    # JSON diagnostics encode the actual public tuple as a list. This detached
    # component fixture restores its type, never a guest or request history.
    f.voice['captured_requests'][0]['registers']=tuple(f.voice['captured_requests'][0]['registers'])
    def read(address,size):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('ordinary guard attempted a functional MMIO read')
    def publish(**row):
        assert row==dict(value=1,pc=STORE_PC,voice_request_sha256=_digest(f.voice['captured_requests'][0]))
        assert not f.records;f.records.append(row);f.mask=1
        f.authority.setdefault('partial_words',{})[ADDRESS]=dict(representative=1,known_mask=1,unknown_mask=0xFFFE)
    f.args=dict(memory_read=read,registers=lambda n:f.regs[n],cpsr=lambda:f.flags,
        voice_snapshot=lambda:deepcopy(f.voice),wt_stop_snapshot=lambda:deepcopy(f.wt),
        sherif_snapshot=lambda:deepcopy(f.authority),word_known_mask=lambda a:f.mask,record_partial=publish)
    f.owner=OpaqueVoiceLimiterBit0Set(image,**f.args,enabled=True)
    return f


def admit(f):return f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])


def store_boundary(f):
    assert admit(f)==0
    f.regs[1]=0  # Explicitly synthetic representative LDRH for negative tests.
    for pc in PATH[:2]:
        f.regs[15]=pc
        f.owner.observe_instruction(pc,r0=f.regs[0],r1=f.regs[1],r2=f.regs[2],sp=f.regs[13],cpsr=f.flags)


def test_unselected_owner_does_not_read_or_credit_unknown_hardware(fixture):
    f=fixture;f.owner=OpaqueVoiceLimiterBit0Set(f.image,**f.args)
    assert admit(f)is None and f.owner.snapshot()['issued'] is False and f.records==[] and f.mask==0


@pytest.mark.parametrize('kind',['width','pc','sp','register','flags','voice','tone','mask','code','frame'])
def test_synthetic_bad_read_source_cannot_start_confinement(fixture,kind):
    f=fixture;args=dict(address=ADDRESS,width=2,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])
    if kind=='width':args['width']=4
    elif kind=='pc':args['pc']+=2
    elif kind=='sp':args['sp']+=4
    elif kind=='register':f.regs[2]^=4
    elif kind=='flags':f.flags|=0x40000000
    elif kind=='voice':f.voice['captured_requests'][0]['value']=0
    elif kind=='tone':f.wt['pending_native_tone_on']['consumer_commit']=None
    elif kind=='mask':f.mask=1
    elif kind=='code':data=bytearray(f.image);data[0xD91A8]^=1;f.image=bytes(data)
    else:f.sram[f.regs[13]-0x40000000]^=1
    before=f.owner.snapshot(),deepcopy(f.authority),bytes(f.low),bytes(f.sram)
    with pytest.raises(Trap):f.owner.read_override(**args)
    assert (f.owner.snapshot(),f.authority,bytes(f.low),bytes(f.sram))==before and not f.records


def test_whole_mcu_authored_word_delegates_without_an_opaque_caller_restriction(fixture):
    f=fixture;f.mask=0xFFFF
    def unavailable():raise AssertionError('normal known latch access consulted an opaque source')
    f.owner._voice=unavailable
    before=f.owner.snapshot()
    for pc in (0,READ_PC,0x08000000):
        assert f.owner.read_override(ADDRESS,2,pc=pc)is None
    assert f.owner.snapshot()==before and not f.records


def test_unissued_owner_cannot_restore_already_partial_word_without_history(fixture):
    f=fixture;f.mask=1
    with pytest.raises(ValueError,match='partial output'):f.owner.validate_state()


@pytest.mark.parametrize('kind',['address','width','value','pc','sp','r0','r2','flags','source','frame','authority'])
def test_synthetic_wrong_store_or_changed_source_cannot_publish_any_known_bit(fixture,kind):
    f=fixture;store_boundary(f);args=dict(address=ADDRESS,width=2,value=1,pc=STORE_PC,sp=f.regs[13])
    if kind in('address','width','value','pc','sp'):args[kind]+=2 if kind!='value'else 1
    elif kind=='r0':f.regs[0]=3
    elif kind=='r2':f.regs[2]^=2
    elif kind=='flags':f.flags^=0x20000000
    elif kind=='source':f.wt['request']['value']=0
    elif kind=='frame':f.sram[f.regs[13]-0x40000000]^=1
    else:f.authority['full_known_words_sha256']='0'*64
    before=f.owner.snapshot(),deepcopy(f.authority),f.mask
    with pytest.raises(Trap):f.owner.write_override(**args)
    assert (f.owner.snapshot(),f.authority,f.mask)==before and not f.records


@pytest.mark.parametrize('kind',['pc','flags','r0','r1','r2','sp'])
def test_synthetic_escape_before_first_or_instruction_is_diagnostic(fixture,kind):
    f=fixture;assert admit(f)==0;f.regs[1]=0;f.regs[15]=PATH[0]
    args=dict(pc=PATH[0],r0=f.regs[0],r1=0,r2=f.regs[2],sp=f.regs[13],cpsr=f.flags)
    if kind=='flags':args['cpsr']^=0x20000000
    else:args[kind]^=2
    before=f.owner.snapshot(),deepcopy(f.authority),f.mask
    with pytest.raises(Trap):f.owner.observe_instruction(**args)
    assert (f.owner.snapshot(),f.authority,f.mask)==before and not f.records


def native_cpu(evidence):
    image,d,low,sram=evidence[:4];cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for address,size in((0,0x100000),(0x08000000,0x400000),(0x40000000,0xA000),(0x58000000,0x10000)):cpu.mem_map(address,size)
    cpu.mem_write(0,low);cpu.mem_write(0x08000000,image);cpu.mem_write(0x40000000,sram)
    def reset():
        cpu.reg_write(arm.UC_ARM_REG_CPSR,d['registers']['cpsr'])
        for register,value in zip(REGS,d['registers']['registers']):cpu.reg_write(register,value)
    return cpu,reset


@pytest.mark.parametrize('order',['board-first','global-first'])
def test_native_opaque_echo_publishes_only_after_both_observers_and_clobbers(fixture,evidence,order):
    f=fixture;cpu,reset=native_cpu(evidence);reset();f.owner._regs=lambda n:cpu.reg_read(REGS[n]);f.owner._cpsr=lambda:cpu.reg_read(arm.UC_ARM_REG_CPSR)
    before=deepcopy(f.wt),deepcopy(f.voice),bytes(f.low),bytes(f.sram)
    def code(cpu,pc,width,user):
        if pc in PATH:
            f.owner.observe_instruction(pc,r0=cpu.reg_read(REGS[0]),r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]),sp=cpu.reg_read(REGS[13]),cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR))
            if pc==GATE_PC:cpu.emu_stop()
    def read(cpu,access,address,width,value,user):
        result=f.owner.read_override(address,width,pc=cpu.reg_read(REGS[15]),sp=cpu.reg_read(REGS[13]),r2=cpu.reg_read(REGS[2]))
        assert result==0;cpu.mem_write(address,result.to_bytes(width,'little'))
    def write(cpu,access,address,width,value,user):
        pc=cpu.reg_read(REGS[15]);sp=cpu.reg_read(REGS[13])
        board=lambda:f.owner.write_override(address,width,value,pc=pc,sp=sp)
        global_=lambda:f.owner.observe_guest_write(address,width,value,pc=pc)
        first,second=(board,global_)if order=='board-first'else(global_,board)
        first();assert f.records==[] and f.mask==0
        second();assert len(f.records)==1 and f.mask==1
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1);cpu.hook_add(UC_HOOK_MEM_WRITE,write)
    cpu.emu_start(READ_PC|1,0,count=32)
    assert cpu.reg_read(REGS[15])==GATE_PC and cpu.reg_read(REGS[0])==0x10 and cpu.reg_read(REGS[1])==2
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
    assert f.owner.snapshot()['completed'] is True and not f.owner.sequence_pending
    f.owner.validate_state()
    assert f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13])is None
    assert (f.wt,f.voice,bytes(f.low),bytes(f.sram))==before
    assert bytes(cpu.mem_read(0,0x100000))==bytes(f.low)and bytes(cpu.mem_read(0x40000000,0xA000))==bytes(f.sram)


def test_all65536_unknown_halfwords_have_same_native_path_register_flags_and_partial_output(evidence):
    cpu,reset=native_cpu(evidence);value=[0];paths=[];writes=[]
    def code(cpu,pc,width,user):
        paths.append(pc)
        if pc==GATE_PC:cpu.emu_stop()
    def read(cpu,access,address,width,ignored,user):cpu.mem_write(address,value[0].to_bytes(2,'little'))
    def write(cpu,access,address,width,data,user):writes.append((address,width,data,cpu.reg_read(REGS[15])))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1);cpu.hook_add(UC_HOOK_MEM_WRITE,write)
    expected=evidence[1]['registers']['registers'][:15];expected[0],expected[1]=0x10,2
    for n in range(65536):
        value[0]=n;paths.clear();writes.clear();reset();cpu.emu_start(READ_PC|1,0,count=32)
        assert paths==[READ_PC,*PATH]
        assert writes==[(ADDRESS,2,n|1,STORE_PC)]
        assert [cpu.reg_read(r)for r in REGS[:15]]==expected
        assert cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
