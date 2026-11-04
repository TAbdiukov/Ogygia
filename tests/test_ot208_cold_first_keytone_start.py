"""Existing finite0/2 policy at the actual cold MED allocation; no extra input."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn import arm_const as arm

from ot208.variant import load_unlocked
from ot208.virtual_keytone_start import (VirtualKeytoneStart,ADDRESS,IDLE_PC,REQUEST_PC,
    POLL_PC,SLEEP_CALL,FRAME_SP)
from phoneemu.errors import Trap

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    firmware,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_COLD_KEYTONE_IDLE_RUN')
    if not firmware or not root:pytest.skip('external image and genuine cold E6 pre-read state required')
    root=Path(root);proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error'] is None and proof['result']=='pre-idle'
    assert sha256((root/'pre-idle.ppst').read_bytes()).hexdigest()=='0414c2437465065009ff52d6e3e9e2c2186ea33502011d87a81e3fe97ab94286'
    d=json.loads((root/'diagnostic.json').read_text())
    assert (d['instruction_admissions'],d['device_clock_ticks'])==(85665353,147315499)
    return firmware,root,load_unlocked(firmware)[0].data,d,(root/'low-ram.bin').read_bytes(),(root/'sram.bin').read_bytes()


@pytest.fixture
def f(evidence):
    _,_,image,d,low,sram=evidence
    f=SimpleNamespace(image=image,low=bytearray(low),sram=bytearray(sram),regs=d['registers']['registers'][:],
        fir=deepcopy(d['dsp_second_upsample_fir_copy']),cycle=deepcopy(d['afe_med_configuration_cycle']),
        operation=deepcopy(d['opaque_afe_audio_operation_reassert']),vbi=deepcopy(d['vbi_second_audio_notification']),
        afe=deepcopy(d['afe_pending_audio_start']),initial=deepcopy(d['virtual_initial_playback_ack']),
        wt=deepcopy(d['virtual_wt_stop_service']),sherif=deepcopy(d['known_mcu_sherif']),word=[3,0xFFFF],tick=d['device_clock_ticks'])
    # This component fixture copies real metadata. Its prospective inputs are
    # deliberate virtual unit tests, not runtime/physical acceptance evidence.
    def read(address,size):
        for start,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if start<=address<address+size<=start+len(data):return bytes(data[address-start:address-start+size])
        pytest.fail('guard inspected an unowned MMIO source')
    f.owner=VirtualKeytoneStart(image,memory_read=read,registers=lambda n:f.regs[n],
        authored_word=lambda:tuple(f.word),sherif_snapshot=lambda:f.sherif,
        second_vbi_snapshot=lambda:f.vbi,operation_snapshot=lambda:f.operation,med_cycle_snapshot=lambda:f.cycle,
        second_fir_snapshot=lambda:f.fir,afe_start_snapshot=lambda:f.afe,initial_ack_snapshot=lambda:f.initial,
        wt_stop_snapshot=lambda:f.wt,device_clock=lambda:f.tick,enabled=True)
    return f


def idle(f):return f.owner.read_override(ADDRESS,2,pc=IDLE_PC,sp=FRAME_SP,r2=f.regs[2])


def test_actual_cold_allocation_joins_existing_idle_input_without_rewriting_mcu3(f):
    before=bytes(f.low),bytes(f.sram),f.word[:],deepcopy(f.initial),deepcopy(f.wt),f.tick
    assert idle(f)==0
    assert f.owner.snapshot()['issued_test_inputs']==1 and f.owner.snapshot()['recorded_native_requests']==0
    assert f.owner.snapshot()['issued_start_replies']==0
    assert (bytes(f.low),bytes(f.sram),f.word,f.initial,f.wt,f.tick)==before
    with pytest.raises(Trap):idle(f)


def test_intrinsic_disabled_policy_does_not_consume_or_return_test_credit(f):
    f.owner.enabled=False
    assert idle(f)is None and f.owner.snapshot()['issued_test_inputs']==0
    assert f.word==[3,0xFFFF]


@pytest.mark.parametrize('kind',['fir-descriptor','med-descriptor','operation-descriptor','vbi-descriptor',
    'vbi-nested','source-stop','saved-handle','saved-med','live-handle','live-med','primitive-tail',
    'wrong-frame','r5','wrong-open','old-budget','initial-input','old-word','old-mask','setup-history'])
def test_changed_allocation_or_source_cannot_mint_idle_credit(f,kind):
    states={'fir-descriptor':f.fir,'med-descriptor':f.cycle,'operation-descriptor':f.operation,'vbi-descriptor':f.vbi}
    if kind in states:states[kind].pop('cold_first_tone_request')
    elif kind=='vbi-nested':f.vbi['captured_request']['proof'].pop('cold_first_tone_request')
    elif kind=='source-stop':f.fir['cold_first_tone_request']['source_stop_request_sha256']='0'*64
    elif kind=='saved-handle':f.low[FRAME_SP+0x14]^=1
    elif kind=='saved-med':f.low[FRAME_SP+0x94]^=4
    elif kind=='live-handle':f.low[0x12700]^=1
    elif kind=='live-med':f.low[0x12828]^=1
    elif kind=='primitive-tail':f.low[0x12840]^=1
    elif kind=='wrong-frame':f.regs[13]=0x27F94
    elif kind=='r5':f.regs[5]=1
    elif kind=='wrong-open':f.wt['invalidating_stop_write']['address']=0x12749
    elif kind=='old-budget':f.wt['issued_notifications']=6
    elif kind=='initial-input':f.initial['issued_test_inputs']=0
    elif kind=='old-word':f.word[0]=1
    elif kind=='old-mask':f.word[1]=1
    elif kind=='setup-history':f.sherif['recent'].pop()
    else:raise AssertionError(kind)
    before=bytes(f.low),bytes(f.sram),f.word[:],deepcopy(f.initial),deepcopy(f.wt),f.tick
    with pytest.raises(Trap):idle(f)
    assert f.owner.snapshot()['issued_test_inputs']==0 and f.owner.snapshot()['recorded_native_requests']==0
    assert (bytes(f.low),bytes(f.sram),f.word,f.initial,f.wt,f.tick)==before


def test_unchanged_native_idle_request_poll_reaches_real_sleep_call_with_constructed_bus_metadata(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for start,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
        cpu.mem_map(start,len(data));cpu.mem_write(start,bytes(data))
    for register,value in zip(REGS,f.regs):cpu.reg_write(register,value)
    cpu.reg_write(arm.UC_ARM_REG_CPSR,0x20000033)
    owner=f.owner;owner._regs=lambda n:cpu.reg_read(REGS[n])
    before=bytes(f.low),bytes(f.sram),deepcopy(f.wt);accesses=[]
    def read(uc,offset,size,user):
        address=0x58000000+offset;pc=cpu.reg_read(arm.UC_ARM_REG_PC)
        value=owner.read_override(address,size,pc=pc,sp=cpu.reg_read(arm.UC_ARM_REG_SP),r2=cpu.reg_read(arm.UC_ARM_REG_R2))
        assert value is not None;accesses.append(('read',value,pc));return value
    def write(uc,offset,size,value,user):
        address=0x58000000+offset;pc=cpu.reg_read(arm.UC_ARM_REG_PC)
        assert (address,size,value,pc)==(ADDRESS,2,1,REQUEST_PC)
        # Explicit constructed accepted-write metadata, not a live Board claim.
        f.word[:]=[1,0xFFFF];f.sherif['counts']['writes']+=1
        f.sherif['recent'].append(dict(operation='write',address=ADDRESS,width=2,pc=REQUEST_PC))
        f.initial['invalidating_native_write']=dict(address=ADDRESS,width=2,value=1,pc=REQUEST_PC)
        owner.observe_native_request(address,size,value,pc=pc,sp=cpu.reg_read(arm.UC_ARM_REG_SP))
        accesses.append(('write',value,pc))
    def code(uc,pc,size,user):
        f.tick+=1
        if pc in owner.hook_pcs:owner.observe_native_instruction(pc)
        if pc==SLEEP_CALL:uc.emu_stop()
    cpu.mmio_map(0x58000000,0x10000,read,None,write,None)
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.emu_start(IDLE_PC|1,0,count=128)
    assert accesses==[('read',0,IDLE_PC),('write',1,REQUEST_PC),('read',1,POLL_PC)]
    state=owner.snapshot()
    assert state['issued_test_inputs']==1 and state['issued_start_replies']==0
    assert state['recorded_native_requests']==state['initial_authored_polls']==1
    assert state['native_sleep_call']is not None and state['native_sleep_return']is None
    assert bytes(cpu.mem_read(0,len(f.low)))==before[0] and bytes(cpu.mem_read(0x40000000,len(f.sram)))==before[1]
    assert f.wt==before[2] and f.word==[1,0xFFFF]


def test_installed_actual_cold_idle_observes_new_request_and_first_sleep_without_reply(evidence,tmp_path):
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu import savestates
    from tests.ot208_state_comparison import compare
    firmware,root,_,_,_,_=evidence
    profile=OT208Profile(**json.loads((root/'proof.json').read_text())['profile'])
    m=savestates.load_state(OT208Machine(firmware,profile),root/'pre-idle.ppst')
    before=deepcopy((m.virtual_wt_stop_service.snapshot(),m.dsp_runtime_request_epoch.snapshot(),
        m.virtual_initial_playback_ack.snapshot(),m.keypad.snapshot()))
    def stop(uc,pc,width,user):
        if m.pending is None and m.virtual_keytone_start._sleep_call is not None:
            m.pending=('stop','cold_first_keytone_actual_sleep_call');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=SLEEP_CALL,end=SLEEP_CALL)
    try:assert m.run(1,quantum=1000)=='cold_first_keytone_actual_sleep_call'
    finally:m.uc.hook_del(hook)
    policy=m.virtual_keytone_start;s=policy.snapshot()
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85665368,147315514,SLEEP_CALL)
    assert (s['issued_idle_inputs'],s['issued_start_replies'],s['recorded_native_requests'],s['initial_authored_polls'])==(1,0,1,1)
    assert s['request']['source']=='continuously-observed-new-native-store'
    assert s['request']['write_ordinal']==s['idle_input']['write_baseline']+1
    assert s['native_sleep_call']is not None and s['native_sleep_return']is None
    assert (m.board.sherif.known_words[ADDRESS],m.board.sherif.word_known_mask(ADDRESS))==(1,0xFFFF)
    after_initial=deepcopy(m.virtual_initial_playback_ack.snapshot());old_initial=deepcopy(before[2])
    assert after_initial.pop('invalidating_native_write')==dict(address=ADDRESS,width=2,value=1,pc=REQUEST_PC)
    old_initial.pop('invalidating_native_write')
    assert after_initial==old_initial
    assert (m.virtual_wt_stop_service.snapshot(),m.dsp_runtime_request_epoch.snapshot(),m.keypad.snapshot())==(before[0],before[1],before[3])
    with pytest.raises(Trap):policy.read_override(ADDRESS,2,pc=POLL_PC,sp=FRAME_SP)
    assert policy.snapshot()['issued_start_replies']==0
    path=tmp_path/'actual-first-cold-keytone-call.ppst';savestates.save_state(m,path)
    clone=savestates.load_state(OT208Machine(firmware,profile),path)
    assert compare(m,clone)['equal']
