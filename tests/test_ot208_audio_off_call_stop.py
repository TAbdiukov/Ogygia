"""Actual call-stop AM2 cleanup; copied metadata fixtures are unit-only."""
from collections import deque
from copy import copy,deepcopy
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
from ot208.opaque_audio_off_cycle import OpaqueDSPAudioOffCycle,_digest
from ot208 import opaque_audio_off_control as control
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_CALL_STOP_OFF_RUN')
    if not fw or not run:pytest.skip('external image and genuine call-stop pre37E archive required')
    run=Path(run);path=run/'pre-audio-off13.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='be84e22783e7b72fcab5b42f8c0af2b67cf68d28ba5e5536dc46e75b3db55c8a'
    proof=json.loads((run/'proof.json').read_text());assert proof['error']is None and proof['source_changes']==[]
    assert proof['new_contacts']is False
    profile=OT208Profile(**json.loads((run/'pre-audio-off13-diagnostic.json').read_text())['settings'])
    return fw,profile,path,load_state(OT208Machine(fw,profile),path)


@pytest.fixture
def f(actual):
    m=actual[3];source=m.audio_runtime_epochs.active.stop
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        flags=m.cpu.cpsr,source=copy(source),analog=deepcopy(m.analog_audio_power_request.snapshot()),
        prior=[deepcopy(fn())for fn in m.audio_runtime_epochs.active.off._prior])
    for name in('_pre','_request','_inputs','_shutdown_stores','_shutdown_enqueue','_shutdown_dequeue_store',
        '_shutdown_dequeue','_native_clear','_control_stop','_vbi_stop'):
        setattr(f.source,name,deepcopy(getattr(source,name)))
    f.source._analog=lambda:f.analog
    f.authority=copy(m.board.sherif)
    for name in('_words','_known_masks','counts','seed_sources'):
        setattr(f.authority,name,deepcopy(getattr(m.board.sherif,name)))
    f.authority.recent=deque(deepcopy(m.board.sherif.recent),maxlen=m.board.sherif.recent.maxlen)
    def read(address,size):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('ordinary proof read functional MMIO')
    f.kwargs=dict(cycle_serial=13,memory_read=read,registers=lambda n:f.regs[n],
        sherif_snapshot=f.authority.snapshot,word_known_mask=f.authority.word_known_mask,
        record_partial=lambda value,pc:f.authority.record_audio_ctrl2_cycle_clear(value,pc=pc,
            cycle_serial=13,request_sha256=_digest(f.source._request)),stop_snapshot=f.source.snapshot,
        prior_clear_snapshots=tuple(lambda n=n:f.prior[n]for n in range(12)))
    f.owner=OpaqueDSPAudioOffCycle(f.image,**f.kwargs,enabled=True)
    return f


def issue(f,**changes):
    return f.owner.read_override(**(dict(address=control.ADDRESS,width=2,pc=control.READ_PC,
        sp=f.regs[13],r2=f.regs[2])|changes))


def execute(f,global_first=False):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x58000000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
    for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    owner=OpaqueDSPAudioOffCycle(f.image,**(f.kwargs|dict(memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(REGS[n]))),enabled=True)
    writes=[]
    def read(uc,kind,address,width,value,user):
        assert owner.read_override(address,width,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]),r2=uc.reg_read(REGS[2]))==0
        uc.mem_write(address,b'\0\0')
    def store(uc,kind,address,width,value,user):
        pc,sp=uc.reg_read(REGS[15]),uc.reg_read(REGS[13]);writes.append((address,width,value,pc))
        board=lambda:owner.write_override(address,width,value,pc=pc,sp=sp)
        observation=lambda:owner.observe_guest_write(address,width,value,pc=pc)
        if global_first:observation();assert board()
        else:assert board();observation()
    def code(uc,pc,width,user):
        if owner.sequence_pending:owner.observe_instruction(pc,r0=uc.reg_read(REGS[0]),r1=uc.reg_read(REGS[1]),
            r2=uc.reg_read(REGS[2]),cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR),sp=uc.reg_read(REGS[13]))
        if pc==control.PATH[-1]:uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ,read,begin=control.ADDRESS,end=control.ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE,store);cpu.hook_add(UC_HOOK_CODE,code)
    cpu.emu_start(control.READ_PC|1,0,count=20)
    assert writes==[(control.ADDRESS,2,0,control.STORE_PC)]
    return owner,cpu


@pytest.mark.parametrize('global_first',[False,True])
def test_private_actual_nine_instructions_preserve_unknown14_oldhistories_and_both_store_orders(f,global_first):
    old=deepcopy((f.source.snapshot(),f.prior,f.analog));known=f.authority.snapshot()['full_known_words_sha256']
    owner,cpu=execute(f,global_first)
    assert owner._completed and owner._request_hash==_digest(f.source._request)
    assert f.authority.word_known_mask(control.ADDRESS)==3
    assert f.authority.counts['audio_ctrl2_cycle_clears']==10
    assert f.authority.snapshot()['full_known_words_sha256']==known
    assert (f.source.snapshot(),f.prior,f.analog)==old
    assert bytes(cpu.mem_read(0,len(f.low)))==f.low and bytes(cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    owner.validate_state()
    owner._read=lambda *args:pytest.fail('historical clear validation reread an expired frame')
    owner.validate_state()


@pytest.mark.parametrize('kind',['width','r1','r2','lr','frame','am','flag','fake839','dequeue','missing-proof',
    'proof','request','prior','mask','counter','missing-authority'])
def test_synthetic_changed_actual_ownership_cannot_issue_or_publish_unknown_word(f,kind):
    args={}
    if kind=='width':args['width']=4
    elif kind=='r1':f.regs[1]=0x45B74
    elif kind=='r2':f.regs[2]-=1
    elif kind=='lr':f.regs[14]=0x080D9853
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+4]^=2
    elif kind=='am':f.low[control.AM_BASE]=0
    elif kind=='flag':f.low[control.FLAG_ADDRESS]=1
    elif kind=='fake839':f.source._vbi_stop=dict(address=0x80320004,width=2,value=0x839,pc=0x080D9844)
    elif kind=='dequeue':f.source._shutdown_dequeue['cursor']-=1
    elif kind=='missing-proof':f.source._pre.pop('native_call_stop')
    elif kind=='proof':f.source._pre['native_call_stop']['evidence_sha256']='0'*64
    elif kind=='request':f.source._request['native_call_stop_sha256']='0'*64
    elif kind=='prior':f.prior[-1]['completed']=False
    elif kind=='mask':f.authority._known_masks[control.ADDRESS]=0xFFFF
    elif kind=='counter':f.authority.counts['audio_ctrl2_cycle_clears']+=1
    else:f.analog.pop('captured_voice_dac_route_request')
    before=deepcopy(f.authority.snapshot())
    try:result=issue(f,**args)
    except(Trap,ValueError):pass
    else:assert result is None
    assert not f.owner._issued and f.authority.snapshot()==before


@pytest.mark.parametrize('kind',['board','global','request','frame','entry','lastpc','known'])
def test_synthetic_retained_completed_clear_cannot_drop_its_own_closure(f,kind):
    owner,_=execute(f)
    if kind=='board':owner._board_store=False
    elif kind=='global':owner._global_store=False
    elif kind=='request':owner._request_hash='0'*64
    elif kind=='frame':owner._frame=bytes(40)
    elif kind=='entry':owner._entry=tuple([0,*owner._entry[1:]])
    elif kind=='lastpc':owner._last_pc-=2
    else:owner._known_hash='g'*64
    with pytest.raises(Trap):owner.validate_state()


def test_all16384_unknown_upper_patterns_converge_for_actual_r2_27_without_learning_upperbits(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x58000000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    final=None
    for upper in range(16384):
        value=upper<<2;cpu.mem_write(control.ADDRESS,value.to_bytes(2,'little'))
        cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
        for reg,word in zip(REGS,f.regs):cpu.reg_write(reg,word)
        cpu.emu_start(control.READ_PC|1,control.PATH[-1],count=20)
        result=tuple(cpu.reg_read(reg)for reg in REGS),cpu.reg_read(arm.UC_ARM_REG_CPSR)
        if final is None:final=result
        assert result==final and bytes(cpu.mem_read(control.ADDRESS,2))==value.to_bytes(2,'little')
    assert final[0][1:3]==(2,27)and final[1]==0x20000033


def test_installed_actual_clear_to_gate_restores_complete_state_without_native_end_claim(actual,tmp_path):
    from tests.ot208_state_comparison import compare
    fw,profile,path,_=actual;m=load_state(OT208Machine(fw,profile),path)
    row=m.audio_runtime_epochs.active;old=deepcopy((row.stop.snapshot(),m.voice_dac_route_requests.snapshot(),m.analog_audio_power_request.snapshot()))
    def boundary(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','actual_call_stop_clear_closed');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,boundary,begin=control.PATH[-1],end=control.PATH[-1])
    try:assert m.run(1,quantum=30)=='actual_call_stop_clear_closed'
    finally:m.uc.hook_del(hook)
    assert row.off._completed and not row.stop._native_state2 and row.stop._vbi_stop is None
    assert (row.stop.snapshot(),m.voice_dac_route_requests.snapshot(),m.analog_audio_power_request.snapshot())==old
    assert m.native_key_event_count==22 and not m.keypad.pressed
    row.off.validate_state()
    target=tmp_path/'actual-call-clear.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target)
    clone.audio_runtime_epochs.active.off.validate_state();assert compare(m,clone)['equal']
