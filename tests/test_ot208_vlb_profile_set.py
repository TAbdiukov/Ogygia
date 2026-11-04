"""Source-bound profile OR8 fixtures; unknown physical bit3 is never learned."""
from copy import deepcopy
from hashlib import sha256
import struct

import pytest

from ot208 import opaque_vlb_set as opaque
from ot208 import vlb_profile_set as profile
from ot208.dsp_audio_profile_copy import _row,PROFILE_SOURCES
from ot208.dsp_runtime_audio_copy import DESTINATIONS
from ot208.afe_config import AFEConfiguration
from phoneemu.errors import Trap
from tests.test_ot208_opaque_vlb_set import fixture,read,step,store


@pytest.fixture
def ready(fixture):
    f=fixture
    assert read(f)==0
    for pc in opaque.FOLLOWING_PCS:
        step(f,pc)
        if pc==opaque.STORE_PC:store(f)
    f['sp']=0x28014;f['regs'][13]=f['sp'];f['regs'][15]=opaque.READ_PC
    frame=bytearray(0x50);struct.pack_into('<3I',frame,0,1,1,1)
    for offset,value in (*opaque.SAVED_RETURNS[:-1],(0x10,0x8330),(0x4C,0x081B5437)):
        struct.pack_into('<I',frame,offset,value)
    f['ram'][f['sp']:f['sp']+0x50]=frame
    f['ram'][f['tcb']+0xC:f['tcb']+0x18]=b'KSATMED\0MED '
    rows=[];buffers=[bytearray(),bytearray()]
    for stage in range(2):
        for n in range(45):
            value=0x7000+stage*0x100+n;buffers[stage].extend(value.to_bytes(2,'little'))
            rows.append(_row(stage,n,value,f['sp']))
    f['copy'].update(current_total_writes=180,profile_copy=dict(source_indices=[1,1],native_selection=1,
        sources=list(PROFILE_SOURCES),destinations=list(DESTINATIONS),writes=90,expected_writes=90,
        words_per_stage=45,complete=True,frame_sp=f['sp'],native_frame_sha256=sha256(frame).hexdigest(),
        captured_sha256_le16=[sha256(b).hexdigest()for b in buffers],accepted_stores=rows))
    f['profile_updates']=[]
    def publish(**values):
        f['profile_updates'].append(values)
        assert values==dict(value=8,pc=opaque.STORE_PC)and len(f['profile_updates'])==1
        f['afe']['iir_request'].update(requests=3,opaque_masked_sets=2)
    f['model']._record_profile=publish
    return f


def finish(f,global_first=False):
    assert read(f)==0
    for pc in opaque.FOLLOWING_PCS:
        step(f,pc)
        if pc==opaque.STORE_PC:
            board=lambda:f['model'].write_override(opaque.ADDRESS,2,8,pc=pc,sp=f['sp'])
            global_write=lambda:f['model'].observe_guest_write(opaque.ADDRESS,2,8,pc=pc)
            if global_first:global_write();assert board()
            else:assert board();global_write()


def legacy(f):
    m=f['model']
    return deepcopy((m._issued,m._step,m._sp,m._last_pc,m._board_store,m._global_store,
                     m._initial_r1,m._other_registers))


@pytest.mark.parametrize('global_first',[False,True])
def test_actual_profile_or8_retains_first_set_and_unknown_lane(ready,global_first):
    f=ready;old=legacy(f);ram=bytes(f['ram']),bytes(f['sram'])
    finish(f,global_first);m=f['model']
    assert legacy(f)==old and (bytes(f['ram']),bytes(f['sram']))==ram
    assert f['afe']['iir_request']['requests']==3 and f['afe']['iir_request']['opaque_masked_sets']==2
    assert f['afe']['iir_request']['known_mask']==0xFFF7 and f['afe']['iir_request']['unknown_mask']==8
    assert m.snapshot()['profile_set']['completed'] and m.snapshot()['completed']
    m.validate_profile_set()
    assert read(f)is None
    assert len(f['updates'])==len(f['profile_updates'])==1


@pytest.mark.parametrize('bad',['publisher','width','pc','sp','r2','mask','requests','sets','word','copy',
    'copy-bool','copy-source','copy-row','copy-hash','frame','code','task','task-stack','task-entry','legacy'])
def test_new_read_requires_fresh_native_profile_and_closed_prior_source(ready,bad):
    f=ready;args={}
    if bad=='publisher':f['model']._record_profile=None
    elif bad=='width':args['width']=True
    elif bad=='pc':args['pc']=opaque.READ_PC+2
    elif bad=='sp':args['sp']=f['sp']+4
    elif bad=='r2':args['r2']=0
    elif bad=='mask':f['afe']['iir_request']['known_mask']=0xFFF6
    elif bad=='requests':f['afe']['iir_request']['requests']=3
    elif bad=='sets':f['afe']['iir_request']['opaque_masked_sets']=0
    elif bad=='word':f['afe']['registers']['80400018']=0
    elif bad=='copy':f['copy']['profile_copy']['accepted_stores'].pop()
    elif bad=='copy-bool':f['copy']['profile_copy']['native_selection']=True
    elif bad=='copy-source':f['copy']['profile_copy']['sources'][0]+=2
    elif bad=='copy-row':f['copy']['profile_copy']['accepted_stores'][0]['r0']+=2
    elif bad=='copy-hash':f['copy']['profile_copy']['captured_sha256_le16'][0]='0'*64
    elif bad=='frame':f['ram'][f['sp']+0x4C]^=1
    elif bad=='code':f['image'][0x18552C]^=1
    elif bad=='task':f['ram'][f['tcb']+0x10]^=1
    elif bad=='task-stack':struct.pack_into('<I',f['ram'],f['tcb']+0x30,4)
    elif bad=='task-entry':f['ram'][f['tcb']+0x5C]^=1
    else:f['model']._global_store=False
    before=legacy(f),deepcopy(f['afe'])
    with pytest.raises(Trap):read(f,**args)
    assert f['model']._profile_set is None and (legacy(f),f['afe'])==before


@pytest.mark.parametrize('bad',['r0','r1','r2','cpsr','other','frame','order'])
def test_live_instruction_confinement_rejects_escaped_registers_or_flags(ready,bad):
    f=ready;assert read(f)==0;args={};pc=opaque.FOLLOWING_PCS[0]
    if bad in ('r0','r1','r2'):args[bad]=1
    elif bad=='cpsr':args['cpsr']=0x40000033
    elif bad=='other':f['regs'][7]^=1
    elif bad=='frame':args['sp']=f['sp']+4
    else:pc=opaque.FOLLOWING_PCS[1]
    with pytest.raises(Trap):step(f,pc,**args)
    assert not f['profile_updates']


@pytest.mark.parametrize('missing',['board','global'])
def test_profile_pop_requires_independent_board_and_global_stores(ready,missing):
    f=ready;assert read(f)==0
    for pc in opaque.FOLLOWING_PCS[:3]:step(f,pc)
    if missing!='board':assert f['model'].write_override(opaque.ADDRESS,2,8,pc=opaque.STORE_PC,sp=f['sp'])
    if missing!='global':f['model'].observe_guest_write(opaque.ADDRESS,2,8,pc=opaque.STORE_PC)
    with pytest.raises(Trap):step(f,opaque.FOLLOWING_PCS[3])


@pytest.mark.parametrize('bad',['legacy','copy','frame','code','request','row','flags','phase','source','extra','counter','missing'])
def test_saved_profile_set_requires_exact_retained_data(ready,bad):
    f=ready;finish(f);p=f['model']._profile_set
    if bad=='legacy':p['legacy_sha256']='0'*64
    elif bad=='copy':p['copy']['profile_copy']['writes']=89
    elif bad=='frame':p['frame']=bytes(0x50)
    elif bad=='code':p['native_code_sha256'][0]='0'*64
    elif bad=='request':p['native_store']['value']=0
    elif bad=='row':p['instructions'][0]['r0']=8
    elif bad=='flags':p['instructions'][2]['cpsr']^=0x80
    elif bad=='phase':p['step']=False
    elif bad=='source':p['afe_before']['iir_request']['requests']=3
    elif bad=='extra':p['physical_readback']=8
    elif bad=='counter':f['afe']['iir_request']['opaque_masked_sets']=1
    else:f['model']._profile_set=None
    with pytest.raises(ValueError):f['model'].validate_profile_set()


def test_retained_profile_set_never_rereads_expired_frame(ready):
    f=ready;finish(f);old=f['model'].snapshot();f['model']._read=lambda a,n:bytes(n)
    f['model'].validate_profile_set();assert f['model'].snapshot()==old
    view=f['model'].snapshot();view['profile_set']['native_instructions'].clear()
    assert f['model'].snapshot()==old


def test_generic_third_request_without_new_masked_set_does_not_require_profile(ready):
    f=ready;f['afe']['iir_request']['requests']=3
    assert f['model']._profile_set is None
    f['model'].validate_profile_set()


def test_later_fully_known_passive_word_delegates_without_an_opaque_input(ready):
    f=ready
    f['afe']['iir_request'].update(known_mask=0xFFFF,unknown_mask=0)
    assert read(f)is None and f['model']._profile_set is None and not f['profile_updates']


def test_unobserved_additional_masked_set_is_not_hidden_by_existing_receipt(ready):
    f=ready;finish(f);f['afe']['iir_request']['opaque_masked_sets']=3
    with pytest.raises(ValueError):f['model'].validate_profile_set()


def source_afe():
    a=AFEConfiguration({},retain_iir_request=True)
    assert a.write_override(opaque.ADDRESS,2,8)
    a.record_vlb_masked_clear();a.record_vlb_masked_set()
    return a


def test_publisher_counts_only_new_cpu_request_without_physical_knowledge():
    a=source_afe();before=dict(a.backing);a.record_vlb_profile_set()
    assert a.backing==before and a.word_known_mask(opaque.ADDRESS)==0xFFF7
    assert a.iir_request_count==3 and a.vlb_masked_sets==2
    with pytest.raises(Trap):a.record_vlb_profile_set()


@pytest.mark.parametrize('bad',['value','pc','set','bool-set','request','clears','mask','word','partial'])
def test_publisher_rejects_changed_baseline_atomically(bad):
    a=source_afe();args={}
    if bad=='value':args['value']=0
    elif bad=='pc':args['pc']=0
    elif bad=='set':a.vlb_masked_sets=0
    elif bad=='bool-set':a.vlb_masked_sets=True
    elif bad=='request':a.iir_request_count=3
    elif bad=='clears':a.iir_request_clears=1
    elif bad=='mask':a._vlb_unknown_mask=0
    elif bad=='word':a.backing[opaque.ADDRESS]=0
    else:a._vlb_partial_recorded=True
    before=deepcopy(a.__dict__)
    with pytest.raises(Trap):a.record_vlb_profile_set(**args)
    assert a.__dict__==before


def test_original_native_or8_converges_for_both_possible_unknown_bits():
    import os
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    from ot208.variant import load_unlocked
    value=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:pytest.skip('external image required for original OR8 equivalence')
    image=load_unlocked(value)[0].data;results=[]
    for unknown in (0,8):
        cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB);cpu.mem_map(0x08185000,0x1000);cpu.mem_write(0x08185000,image[0x185000:0x186000])
        cpu.mem_map(0x80400000,0x1000);cpu.mem_write(opaque.ADDRESS,unknown.to_bytes(2,'little'))
        cpu.reg_write(arm.UC_ARM_REG_CPSR,0x20000033)
        for name,val in dict(R0=0x8043,R1=3,R2=opaque.ADDRESS,R3=0,R4=0,R5=45,R6=0x58000220,R7=0x8330,
            R8=0,R9=0,R10=0x274B0,R11=0x280A4,R12=0,SP=0x28014,LR=0x0819CD1F).items():
            cpu.reg_write(getattr(arm,'UC_ARM_REG_'+name),val)
        writes=[];cpu.hook_add(UC_HOOK_MEM_WRITE,lambda u,k,a,w,v,d:writes.append((a,w,v)))
        cpu.emu_start(opaque.READ_PC|1,0x08185532,count=4)
        assert getattr(cpu,'_hook_exception',None)is None and writes==[(opaque.ADDRESS,2,8)]
        regs=tuple(cpu.reg_read(getattr(arm,f'UC_ARM_REG_R{n}'))for n in range(13))
        results.append((regs,cpu.reg_read(arm.UC_ARM_REG_SP),cpu.reg_read(arm.UC_ARM_REG_LR),cpu.reg_read(arm.UC_ARM_REG_CPSR),bytes(cpu.mem_read(opaque.ADDRESS,2))))
    assert results[0]==results[1]
