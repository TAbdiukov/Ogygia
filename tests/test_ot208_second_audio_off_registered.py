"""Actual second masked clear from the registered Wood-stop receipt."""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_second_audio_off_control import OpaqueSecondDSPAudioOffControl,FRAME_SP
from ot208.opaque_audio_off_control import ADDRESS,READ_PC,STORE_PC,PATH
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(i))for i in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_SECOND_AUDIO_OFF_REGISTERED_RUN')
    if not fw or not value:pytest.skip('external image and actual registered second-clear pre-read archive required')
    root=Path(value);path=root/'pre-clear.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='ecc877511fddf0f8fa20c5345c0046309da4d4c487fab39c02dd3167b295c33d'
    p=json.loads((root/'proof.json').read_text());assert p['error'] is None and p['source_changes']==[]
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(208225788,346989179,READ_PC)
    return fw,profile,path,m


@pytest.fixture
def f(evidence):
    m=evidence[3];u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    for base,data in((0,low),(0x40000000,sram),(0x08000000,m.firmware.data),(0x58000000,bytes(0x1000))):
        u.mem_map(base,len(data));u.mem_write(base,data)
    u.reg_write(arm.UC_ARM_REG_CPSR,m.cpu.cpsr)
    for i,r in enumerate(REGS):u.reg_write(r,m.cpu.reg(i))
    authority=copy(m.board.sherif)
    for key in('_words','_known_masks','counts','seed_sources','recent'):
        setattr(authority,key,deepcopy(getattr(authority,key)))
    sources=deepcopy((m.opaque_audio_off_control.snapshot(),m.virtual_second_wt_stop_service.snapshot()))
    owner=OpaqueSecondDSPAudioOffControl(m.firmware.data,memory_read=u.mem_read,registers=lambda i:u.reg_read(REGS[i]),
        sherif_snapshot=authority.snapshot,record_partial=authority.record_second_audio_ctrl2_clear,
        word_known_mask=authority.word_known_mask,first_audio_off_snapshot=lambda:sources[0],
        second_wt_snapshot=lambda:sources[1],enabled=True)
    return dict(cpu=u,owner=owner,authority=authority,sources=sources,low=low,sram=sram)


def issue(f,**changes):
    args=dict(address=ADDRESS,width=2,pc=READ_PC,sp=FRAME_SP,r2=0x80320000);args.update(changes)
    return f['owner'].read_override(**args)


def native(f):
    u=f['cpu'];owner=f['owner'];writes=[]
    def code(c,pc,n,user):
        if pc!=READ_PC:
            owner.observe_instruction(pc,r0=c.reg_read(arm.UC_ARM_REG_R0),r1=c.reg_read(arm.UC_ARM_REG_R1),
                r2=c.reg_read(arm.UC_ARM_REG_R2),cpsr=c.reg_read(arm.UC_ARM_REG_CPSR),sp=c.reg_read(arm.UC_ARM_REG_SP))
        if pc==PATH[-1]:c.emu_stop()
    def read(c,k,a,n,v,user):
        assert issue(f)==0;c.mem_write(a,bytes(n))  # Existing opaque representative; not physical input.
    def store(c,k,a,n,v,user):
        writes.append((a,n,v,c.reg_read(arm.UC_ARM_REG_PC)))
        assert owner.write_override(a,n,v,pc=STORE_PC,sp=c.reg_read(arm.UC_ARM_REG_SP))
        owner.observe_guest_write(a,n,v,pc=STORE_PC)
    u.hook_add(UC_HOOK_CODE,code)
    u.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    u.hook_add(UC_HOOK_MEM_WRITE,store)
    u.emu_start(READ_PC|1,PATH[-1]+2,count=20)
    return writes


def test_original_native_sameword_tail_retains_all14_unknown_bits_and_old_histories(f):
    before=deepcopy(f['authority'].snapshot());sources=deepcopy(f['sources'])
    assert f['sources'][1]['request']['address']==0x127D9
    assert native(f)==[(ADDRESS,2,0,STORE_PC)]
    owner=f['owner'];authority=f['authority'];u=f['cpu']
    assert owner.snapshot()['completed'] and owner.snapshot()['known_mask']==3 and owner.snapshot()['unknown_mask']==0xFFFC
    assert bytes(u.mem_read(0,len(f['low'])))==f['low'] and bytes(u.mem_read(0x40000000,len(f['sram'])))==f['sram']
    assert f['sources']==sources and authority.known_words=={a:v for a,v in authority._words.items()if authority.word_known_mask(a)==0xFFFF}
    assert authority.snapshot()['full_known_words_sha256']==before['full_known_words_sha256']
    assert authority.snapshot()['partial_words']==before['partial_words'] and authority.counts['second_audio_ctrl2_clears']==1
    with pytest.raises(Trap):authority.read_override(ADDRESS,2)
    assert issue(f) is None


@pytest.mark.parametrize('bad',[True,None,1,0x127DA,0x100001])
def test_untyped_unaligned_or_unbounded_request_address_cannot_issue(f,bad):
    f['sources'][1]['request']['address']=bad
    before=f['owner'].snapshot(),deepcopy(f['authority'].snapshot())
    with pytest.raises(Trap):issue(f)
    assert(f['owner'].snapshot(),f['authority'].snapshot())==before


@pytest.mark.parametrize('bad',['clear-address','source','clock','first-clear','state2','event','width','pc'])
def test_current_request_clear_parent_and_native_entry_remain_strict(f,bad):
    source=f['sources'][1];changes={}
    if bad=='clear-address':source['captured_native_stop_clear']['address']=0x12749
    elif bad=='source':source['request']['source']='diagnostic reconstruction'
    elif bad=='clock':source['request']['commit_device_tick']=source['request']['store_device_tick']-1
    elif bad=='first-clear':f['sources'][0]['completed']=False
    elif bad=='state2':source['native_state2_observed']=True
    elif bad=='event':source['virtual_inputs'][-1]['control']=2
    elif bad=='width':changes['width']=4
    else:changes['pc']=READ_PC+2
    with pytest.raises(Trap):issue(f,**changes)
    assert not f['owner'].snapshot()['issued']


def test_parent_address_cannot_change_after_unknown_read_is_confined(f):
    assert issue(f)==0
    f['sources'][1]['request']['address']=0x12749
    u=f['cpu'];u.reg_write(arm.UC_ARM_REG_PC,PATH[0]);u.reg_write(arm.UC_ARM_REG_R1,0)
    with pytest.raises(Trap):f['owner'].observe_instruction(PATH[0],r0=ADDRESS,r1=0,r2=0x80320000,cpsr=0x20000033,sp=FRAME_SP)
    assert f['owner'].sequence_pending


def test_normal_machine_runs_same_confinement_and_roundtrips_complete_partial_authority(evidence,tmp_path):
    fw,profile,path,_=evidence;m=load_state(OT208Machine(fw,profile),path)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    parents=deepcopy((m.opaque_audio_off_control.snapshot(),m.virtual_second_wt_stop_service.snapshot(),
        m.sim_dma.snapshot(),m.virtual_sim_card.snapshot(),m.keypad.snapshot()))
    def stop(u,pc,n,user):
        if m.pending is None and m.opaque_second_audio_off_control._completed:
            m.pending=('stop','registered_second_clear_clobbered');u.emu_stop()
    h=m.uc.hook_add(UC_HOOK_CODE,stop,begin=PATH[-1],end=PATH[-1])
    try:assert m.run(1,quantum=32)=='registered_second_clear_clobbered'
    finally:m.uc.hook_del(h)
    assert m.opaque_second_audio_off_control._completed and m._active_opaque_control is None
    assert m.diagnostic_memory_read(0,len(low))==low and m.diagnostic_memory_read(0x40000000,len(sram))==sram
    assert (m.opaque_audio_off_control.snapshot(),m.virtual_second_wt_stop_service.snapshot(),m.sim_dma.snapshot(),
        m.virtual_sim_card.snapshot(),m.keypad.snapshot())==parents
    assert m.board.sherif.word_known_mask(ADDRESS)==3 and ADDRESS not in m.board.sherif.known_words
    out=tmp_path/'registered-second-clear.ppst';save_state(m,out)
    clone=load_state(OT208Machine(fw,profile),out)
    result=compare(m,clone);assert result['equal'],result['differences']
