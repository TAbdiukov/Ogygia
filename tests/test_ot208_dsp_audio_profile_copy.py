"""Explicit synthetic index1 MCU-output fixtures; no DSP responses."""
from copy import deepcopy
import struct

import pytest

from phoneemu.errors import Trap
from ot208 import dsp_audio_profile_copy as profile
from ot208 import dsp_runtime_audio_copy as audio
from tests.test_ot208_dsp_runtime_audio_copy import fixture, build_fixture, complete

SP = 0x28014


def configure(f):
    complete(f)
    frame=bytearray(0x50);struct.pack_into('<3I',frame,0,1,1,1)
    for offset,value in (*audio.SAVED_RETURNS[:-1],(0x10,0x8330),(0x4C,0x081B5437)):
        struct.pack_into('<I',frame,offset,value)
    f['low'][SP:SP+0x50]=frame
    task=0x280AC;f['tcb']=task
    f['low'][task+0xC:task+0x18]=b'KSATMED\0MED '
    for offset,value in ((0x24,0x274B0),(0x30,0xBF8),(0x5C,0x081ED355)):
        struct.pack_into('<I',f['low'],task+offset,value)
    values=[tuple(0x4000+0x100*stage+17*n for n in range(45))for stage in range(2)]
    for source,words in zip(profile.PROFILE_SOURCES,values):struct.pack_into('<45H',f['low'],source,*words)
    f['profile_values']=values
    old=f['model']._read
    f['model']._read=lambda a,n:f['tcb'].to_bytes(4,'little') if (a,n)==(0x40006594,4) else old(a,n)
    f['old_read']=old
    return f


@pytest.fixture
def ready(fixture):
    return configure(fixture)


def store(f,stage=0,index=0,**changes):
    value=f['profile_values'][stage][index]
    args=profile._row(stage,index,value,SP);args.pop('stage');args.pop('index');args.update(changes)
    return f['model'].write_override(**args)


def finish(f):
    for stage in range(2):
        for index in range(45):assert store(f,stage,index)


def retained(f):
    m=f['model']
    return deepcopy((m._current_writes,m.total_writes,m.completed_copies,m._sources,m._sp,
                     m._frame,m._bridge_proof,m._history))


def test_profile_overlays_only_observed_words_and_retains_every_old_value(ready):
    f=ready;m=f['model'];old=retained(f);original=dict(m.registers);snapshot=m.snapshot()
    assert store(f)
    assert retained(f)==old and m._profile_copy['initial_registers']==original
    assert m.authored_word(audio.DESTINATIONS[0])==f['profile_values'][0][0]
    assert m.authored_word(audio.DESTINATIONS[0]+2)==original[audio.DESTINATIONS[0]+2]
    view=m.authored_words();view.clear();assert len(m.registers)==90
    assert m.snapshot()['profile_copy']['writes']==1
    m.validate_profile_copy()
    for key in snapshot.keys()-{'source_scope'}:assert m.snapshot()[key]==snapshot[key]


def test_complete_profile_keeps_both_payloads_and_old_frame_history(ready):
    f=ready;m=f['model'];old=retained(f);initial=dict(m.registers)
    finish(f);m.validate_profile_copy()
    assert retained(f)==old and m._profile_copy['initial_registers']==initial
    assert m.snapshot()['profile_copy']['complete'] is True and m.snapshot()['current_total_writes']==180
    assert m.completed_copies==1 and m.total_writes==90 and len(m._history)==1
    for stage,destination in enumerate(audio.DESTINATIONS):
        for index,value in enumerate(f['profile_values'][stage]):assert m.authored_word(destination+2*index)==value
    with pytest.raises(Trap,match='later profile'):store(f, index=1)
    with pytest.raises(Trap,match='read outputs are UNKNOWN'):m.read_override(audio.DESTINATIONS[0],2)


@pytest.mark.parametrize('bad',['width','bool-width','value','bool-value','pc','r0','r1','r2','r3',
    'sp','index','outer','inner','source-base','flag','disabled-helper','code','task','task-tag',
    'task-stack','task-entry','bridge','legacy-count','legacy-source','legacy-frame','legacy-history','legacy-register',
    'legacy-history-type','legacy-history-bool','legacy-bridge'])
def test_first_profile_store_is_atomic_for_changed_native_source(ready,bad):
    f=ready;m=f['model'];changes={}
    if bad in ('width','bool-width','value','bool-value','pc','r0','r1','r2','r3','sp'):
        key={'bool-width':'width','bool-value':'value'}.get(bad,bad)
        changes[key]={'width':4,'bool-width':True,'value':0xFFFF,'bool-value':True,'pc':audio.STORE_PCS[0]+2,
            'r0':profile.PROFILE_SOURCES[0],'r1':audio.SOURCES[1],'r2':1,'r3':0,'sp':SP+1}[bad]
    elif bad=='index':f['low'][SP]=2
    elif bad=='outer':f['low'][SP+0x4C]^=1
    elif bad=='inner':f['low'][SP+0x14]^=1
    elif bad=='source-base':f['low'][0x8330]^=1
    elif bad=='flag':f['low'][0x45BA8]=0
    elif bad=='disabled-helper':f['low'][0x45C00]=1
    elif bad=='code':f['image'][profile.PROFILE_WINDOWS[-1][0]-0x08000000]^=1
    elif bad=='task':f['tcb']=0
    elif bad=='task-tag':f['low'][0x280AC+0xC]^=1
    elif bad=='task-stack':struct.pack_into('<I',f['low'],0x280AC+0x30,4)
    elif bad=='task-entry':f['low'][0x280AC+0x5C]^=1
    elif bad=='bridge':f['bridge']['total_writes']=299
    elif bad=='legacy-count':m.total_writes=89
    elif bad=='legacy-source':m._sources=(bytes(90),m._sources[1])
    elif bad=='legacy-frame':m._frame=bytes(0x50)
    elif bad=='legacy-history':m._history.clear()
    elif bad=='legacy-history-type':m._history=list(m._history)
    elif bad=='legacy-history-bool':m._history[0]['sequence']=True
    elif bad=='legacy-bridge':m._bridge_proof=None
    else:m.registers[audio.DESTINATIONS[0]]=0
    before=retained(f),dict(m.registers)
    with pytest.raises(Trap):store(f,**changes)
    assert m._profile_copy is None and (retained(f),m.registers)==before


@pytest.mark.parametrize('bad',['input-source','output-source','frame','task','bridge','order','current-map','old-frame'])
def test_partial_profile_cannot_rebase_sources_or_overwrite_initial_history(ready,bad):
    f=ready;m=f['model'];assert store(f);stage,index=0,1
    if bad=='input-source':f['low'][profile.PROFILE_SOURCES[0]+2]^=1
    elif bad=='output-source':
        f['low'][profile.PROFILE_SOURCES[1]]^=1
        for n in range(1,45):store(f,0,n)
        stage,index=1,0
    elif bad=='frame':f['low'][SP+0x34]^=1
    elif bad=='task':f['low'][0x280AC+0x14]^=1
    elif bad=='bridge':f['bridge']['runtime_parameters']['completed_copies']=2;f['bridge']['runtime_parameter_writes']=24
    elif bad=='order':index=2
    elif bad=='current-map':m.registers[audio.DESTINATIONS[0]]=1
    else:m._frame=bytes(0x50)
    count=len(m._profile_copy['stores']);before=dict(m.registers)
    with pytest.raises(Trap):store(f,stage,index)
    assert len(m._profile_copy['stores'])==count and m.registers==before


@pytest.mark.parametrize('bad',['empty','extra','sources','frame','hash','old-registers','registers',
    'row','bool-row','bridge','task','truncated','future'])
def test_profile_history_is_closed_and_complete_without_live_frame_reads(ready,bad):
    f=ready;m=f['model'];finish(f);p=m._profile_copy
    if bad=='empty':p['stores'].clear()
    elif bad=='extra':p['physical_DSP_complete']=True
    elif bad=='sources':p['sources']=(bytes(90),p['sources'][1])
    elif bad=='frame':p['frame']=bytes(0x50)
    elif bad=='hash':p['legacy_history_sha256']='0'*64
    elif bad=='old-registers':p['initial_registers'][audio.DESTINATIONS[0]]=0
    elif bad=='registers':m.registers[audio.DESTINATIONS[0]]=p['initial_registers'][audio.DESTINATIONS[0]]
    elif bad=='row':p['stores'][1]['r0']+=2
    elif bad=='bool-row':p['stores'][0]['width']=True
    elif bad=='bridge':p['bridge_proof']['runtime12_writes']=0
    elif bad=='task':p['native_task']['header']=bytes(12)
    elif bad=='truncated':p['stores'].pop()
    else:p['stores'].append(dict(p['stores'][-1]))
    with pytest.raises(ValueError):m.validate_profile_copy()


def test_retained_profile_does_not_reread_reused_med_or_configuration_ram(ready):
    f=ready;m=f['model'];finish(f);before=m.snapshot()
    m._read=lambda a,n:bytes(n)
    m.validate_profile_copy();assert m.snapshot()==before
    view=m.snapshot();view['profile_copy']['accepted_stores'].clear()
    assert m.snapshot()==before


@pytest.mark.parametrize('full',[False,True])
def test_lost_profile_cannot_relabel_new_current_values_as_initial(ready,full):
    f=ready;m=f['model']
    if full:finish(f)
    else:assert store(f)
    m._profile_copy=None
    with pytest.raises(ValueError,match='without its owned'):m.validate_profile_copy()


def test_completed_legacy_index0_pairs_remain_valid_without_new_profile(fixture):
    complete(fixture);fixture['model'].validate_profile_copy()
    complete(fixture);fixture['model'].validate_profile_copy()
    assert fixture['model']._profile_copy is None and fixture['model'].completed_copies==2


def test_real_native_helper_executes_profile_pair_without_any_dsp_read():
    import os
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_MEM_WRITE,UC_HOOK_MEM_READ
    import unicorn.arm_const as arm
    from ot208.variant import load_unlocked
    path=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:pytest.skip('external unlocked image required for original native index1 helper')
    image=load_unlocked(path)[0].data;f=configure(build_fixture(image));m=f['model'];old=retained(f)
    cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for base,size in ((0,0x100000),(0x08000000,0x400000),(0x58000000,0x1000),(0x68107000,0x1000)):
        cpu.mem_map(base,size)
    cpu.mem_write(0,bytes(f['low']));cpu.mem_write(0x08000000,image)
    for name,value in dict(R0=profile.PROFILE_SOURCES[0],R1=profile.PROFILE_SOURCES[1],R4=1,R5=1,R6=1,
        R7=0x8330,SP=SP+16,LR=0x0819CD1F).items():cpu.reg_write(getattr(arm,'UC_ARM_REG_'+name),value)
    m._read=lambda a,n:f['tcb'].to_bytes(4,'little') if (a,n)==(0x40006594,4) else bytes(cpu.mem_read(a,n))
    reads=[];writes=[]
    def output(u,kind,address,width,value,user):
        writes.append((address,width,value))
        if audio.DSPRuntimeAudioCopy._stage(address) is not None:
            assert m.write_override(address,width,value,pc=u.reg_read(arm.UC_ARM_REG_PC),sp=u.reg_read(arm.UC_ARM_REG_SP),
                **{f'r{n}':u.reg_read(getattr(arm,f'UC_ARM_REG_R{n}'))for n in range(4)})
    cpu.hook_add(UC_HOOK_MEM_WRITE,output)
    cpu.hook_add(UC_HOOK_MEM_READ,lambda u,k,a,w,v,d:reads.append((a,w)),begin=0x68107000,end=0x68107FFF)
    cpu.emu_start(0x081854DC|1,0x0818551C,count=1000)
    assert getattr(cpu,'_hook_exception',None) is None and cpu.reg_read(arm.UC_ARM_REG_PC)==0x0818551C
    assert not reads and len(m._profile_copy['stores'])==90 and retained(f)==old
    assert [(a,w,v)for a,w,v in writes if a in (0x58000220,0x58000224)]==[(0x58000220,2,45),(0x58000224,2,45)]
    m.validate_profile_copy()
