"""Actual third Wood request and explicitly detached ABI/guard mutations."""
from copy import deepcopy
from hashlib import sha256
import json,os
from pathlib import Path
from types import SimpleNamespace
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm
from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.dsp_third_upsample_fir_copy import DSPThirdUpsampleFIRCopy
from ot208.dsp_upsample_fir_copy import SOURCE,DESTINATION,STORE_PC,LOOP_EXIT_PC,FRAME_SP
from ot208 import third_tone_native_request as request
from tests import test_ot208_third_upsample_fir_copy as old

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_THIRD_TONE_INITIAL_RUN')
    if not fw or not value:pytest.skip('external image and genuine released-Clear third FIR pre-state required')
    root=Path(value);path=root/'pre_next_fir.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='6fcaa902dfa87c34084f1e5458706f0de1435182301552b0111347a2cc10269a'
    p=json.loads((root/'proof.json').read_text());assert p['source_changes']==[]and p['error']is None
    d=json.loads((root/'diagnostic.json').read_text());assert d['registers']['registers'][15]==STORE_PC
    return SimpleNamespace(root=root,firmware=fw,image=load_unlocked(fw)[0].data,diagnostic=d,
        low=(root/'low-ram.bin').read_bytes(),sram=(root/'sram.bin').read_bytes())


@pytest.fixture
def f(evidence):
    f=old.third_fir_fixture.__wrapped__(evidence);f.owner.enabled=True;return f


def test_fresh_actual_first_store_seals_complete36_request_and_exact_source_without_mutation(f):
    before=bytes(f.low),bytes(f.sram),deepcopy((f.first,f.second,f.analog,f.low2,f.wt,f.afe))
    assert old.issue(f)
    p=f.owner.snapshot()['initial_followup_request']
    assert p['handle_address']==0x127D8 and p['med_request_address']==0x12820 and p['ilm_address']==0x28078
    assert p['request_words'][7]>>16==3 and request.validate(f.owner,p,f.wt)==0x12820
    assert p['source_history_sha256']==f.owner._parents and p['first_fir_store']['address']==DESTINATION
    assert request.from_fir(f.owner,f.wt,f.owner.snapshot())==(0x12820,p)
    request.validate_retained(f.owner)
    assert not request.legacy_without_initial_followup(f.owner)
    assert(bytes(f.low),bytes(f.sram),(f.first,f.second,f.analog,f.low2,f.wt,f.afe))==before


@pytest.mark.parametrize('offset',[1,5,6,7,17,18,19,29,35])
def test_unowned_padding_can_differ_before_claim_but_all36_bytes_are_then_sealed(f,offset):
    f.low[0x12820+offset]^=0x5A;assert old.issue(f)
    p=deepcopy(f.owner._initial_followup_request);assert request.request_matches(f.owner,0x12820,p)
    f.low[0x12820+offset]^=1;old.prepare(f,1)
    with pytest.raises(Trap):old.issue(f,1)
    assert f.owner._initial_followup_request==p and len(f.owner._copy._writes)==1


@pytest.mark.parametrize('bad',['semantic-source','semantic-length','semantic-id','semantic-tail','packet-pointer',
    'packet-align','ilm-pointer','ilm-packet','frame-handle','registry','native-open','source-parent',
    'old-zero','partial','stop-bool','low2-mask','old-copy','entry','width'])
def test_wrong_request_frame_source_or_first_store_is_atomic(f,bad):
    kwargs={}
    if bad=='semantic-source':f.low[0x12824]=1
    elif bad=='semantic-length':f.low[0x12822]=35
    elif bad=='semantic-id':f.low[0x1283E]=2
    elif bad=='semantic-tail':f.low[0x12842]^=1
    elif bad=='packet-pointer':f.low[FRAME_SP+0xA4]=0
    elif bad=='packet-align':f.low[FRAME_SP+0xA4]|=1
    elif bad=='ilm-pointer':f.low[FRAME_SP+0xAC]|=1
    elif bad=='ilm-packet':f.low[0x28078+8]^=4
    elif bad=='frame-handle':f.low[FRAME_SP+0x24]^=4
    elif bad=='registry':f.low[0x6B624]^=4
    elif bad=='native-open':f.wt['invalidating_stop_write']['value']=1
    elif bad=='source-parent':f.wt['request']['parents']['analog']='0'*64
    elif bad=='old-zero':f.analog['captured_second_queued_zero']['value']=255
    elif bad=='partial':f.analog['captured_second_shutdown_low2_clear']['known_mask']=True
    elif bad=='stop-bool':f.wt['request']['address']=True
    elif bad=='low2-mask':f.low2['unknown_mask']=0
    elif bad=='old-copy':f.second['captured_writes'][0]['value']^=1
    elif bad=='entry':f.regs[5]=3
    else:kwargs['width']=True
    before=f.owner.snapshot(),bytes(f.low),bytes(f.sram),deepcopy((f.first,f.second,f.analog,f.low2,f.wt,f.afe))
    with pytest.raises(Trap):old.issue(f,**kwargs)
    assert(f.owner.snapshot(),bytes(f.low),bytes(f.sram),(f.first,f.second,f.analog,f.low2,f.wt,f.afe))==before
    assert f.owner._initial_followup_request is None


def test_original_native16_stores_preserve_initial_records_and_pending_zero(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,size,data in((0,0x100000,f.low),(0x08000000,0x400000,f.image),(0x40000000,0xA000,f.sram)):
        cpu.mem_map(base,size);cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.evidence.diagnostic['registers']['cpsr'])
    for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    owner=DSPThirdUpsampleFIRCopy(f.image,**dict(f.kwargs,memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(REGS[n])),enabled=True)
    writes=[];parents=deepcopy((f.first,f.second,f.analog,f.low2,f.wt,f.afe))
    def write(u,offset,width,value,user):
        address=0x68107000+offset;writes.append((address,width,value))
        assert owner.write_override(address,width,value,pc=u.reg_read(REGS[15]),sp=u.reg_read(REGS[13]))
    def stop(u,pc,n,user):
        if pc==LOOP_EXIT_PC:u.emu_stop()
    cpu.mmio_map(0x68107000,0x1000,None,None,write,None);cpu.hook_add(UC_HOOK_CODE,stop)
    ordinary=[];cpu.hook_add(UC_HOOK_MEM_WRITE,lambda u,k,a,n,v,s:ordinary.append((a,n,v))if a<0x68107000 else None)
    cpu.emu_start(STORE_PC|1,0,count=100)
    assert len(writes)==16 and not ordinary and owner.snapshot()['mcu_copy_stores_complete']
    assert owner.snapshot()['captured_writes']==f.first['captured_writes']
    assert (f.first,f.second,f.analog,f.low2,f.wt,f.afe)==parents
    assert bytes(cpu.mem_read(0,len(f.low)))==f.low and bytes(cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    request.validate_retained(owner)
    original=deepcopy(owner._initial_followup_request);owner._initial_followup_request=None
    with pytest.raises(Trap):request.validate_retained(owner)
    owner._initial_followup_request=original;request.validate_retained(owner)


@pytest.mark.parametrize('bad',['source-bool','identifier-bool','missing-store','partial-record','native-open-bool'])
def test_retained_descriptor_is_closed_typed_and_requires_original_native_record(f,bad):
    assert old.issue(f);p=f.owner._initial_followup_request
    if bad=='source-bool':p['source_history_sha256']=True
    elif bad=='identifier-bool':p['request_words'][7]=True
    elif bad=='missing-store':p.pop('first_fir_store')
    elif bad=='partial-record':f.owner._copy._writes[0]['index']=False
    else:p['native_open_write']['value']=False
    with pytest.raises(Trap):request.validate_retained(f.owner)


def test_unissued_legacy_migration_does_not_reconstruct_a_future_descriptor(f):
    assert request.legacy_without_initial_followup(f.owner)
    request.validate_retained(f.owner)
    assert f.owner._initial_followup_request is None and 'initial_followup_request'not in f.owner.snapshot()
