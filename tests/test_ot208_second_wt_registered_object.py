"""Actual registered second Wood stop; no address or UI-template allowlist.

Native fixtures copy a coherent pre-branch archive and execute the original
branch/STRB/commit only. Corruptions are detached component negatives.
"""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_second_wt_stop_service import VirtualSecondWTStopService
from ot208.virtual_wt_stop_service import STOP_PC,STOP_COMMIT_PC,CONTROL
from phoneemu.savestates import load_state
from phoneemu.errors import Trap

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(i))for i in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_SECOND_WT_REGISTERED_RUN')
    if not fw or not value:pytest.skip('external image and genuine registered second-stop pre-branch archive required')
    root=Path(value);path=root/'pre-stop.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='13d3af73e2aba19df32705cd6847acd4d1fad246a74a33670164a0b1b284d614'
    proof=json.loads((root/'proof.json').read_text());assert proof['error'] is None and proof['source_changes']==[]
    m=load_state(OT208Machine(fw,OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(208216512,346837653,0x080E90C4)
    assert m.keypad.pressed=={24} and m.diagnostic_memory_read(0x42E38,2)==b'\x03\x03'
    return m


@pytest.fixture
def f(actual):
    m=actual;u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    for base,data in((0,low),(0x08000000,m.firmware.data),(0x40000000,sram)):
        u.mem_map(base,len(data));u.mem_write(base,data)
    u.reg_write(arm.UC_ARM_REG_CPSR,m.cpu.cpsr)
    for i,r in enumerate(REGS):u.reg_write(r,m.cpu.reg(i))
    first=copy(m.virtual_wt_stop_service);first._read=u.mem_read;first._regs=lambda i:u.reg_read(REGS[i])
    states={name:deepcopy(getattr(m,name).snapshot())for name in('virtual_keytone_start','virtual_initial_playback_ack',
        'afe_pending_audio_start','vbi_pending_audio_notification','analog_audio_power_request')}
    clock=[m.device_clock()];pulses=[];authority=deepcopy(m.board.sherif.snapshot());words=deepcopy(m.board.sherif.known_words)
    owner=VirtualSecondWTStopService(m.firmware.data,memory_read=u.mem_read,registers=lambda i:u.reg_read(REGS[i]),
        first_wt_snapshot=first.snapshot,keytone_snapshot=lambda:states['virtual_keytone_start'],
        initial_ack_snapshot=lambda:states['virtual_initial_playback_ack'],afe_start_snapshot=lambda:states['afe_pending_audio_start'],
        vbi_snapshot=lambda:states['vbi_pending_audio_notification'],analog_power_snapshot=lambda:states['analog_audio_power_request'],
        sherif_snapshot=lambda:authority,authored_word=lambda a:(words[a],m.board.sherif.word_known_mask(a)),
        device_clock=lambda:clock[0],on_irq=lambda:pulses.append(clock[0]))
    return SimpleNamespace(cpu=u,first=first,owner=owner,states=states,clock=clock,pulses=pulses,
        low=low,sram=sram,authority=authority,image=m.firmware.data)


def request(f):
    writes=[]
    def code(u,pc,n,user):
        f.clock[0]+=1
        if pc==STOP_PC:
            f.first.observe_native_instruction(pc);assert f.owner.observe_native_instruction(pc)
        elif pc==STOP_COMMIT_PC:
            assert f.owner.observe_native_instruction(pc);u.emu_stop()
    def store(u,k,a,n,v,user):
        writes.append((a,n,v,u.reg_read(arm.UC_ARM_REG_PC)))
        f.first.observe_native_store(a,n,v,pc=STOP_PC,sp=u.reg_read(arm.UC_ARM_REG_SP))
        f.owner.observe_native_store(a,n,v,pc=STOP_PC,sp=u.reg_read(arm.UC_ARM_REG_SP))
    hooks=[f.cpu.hook_add(UC_HOOK_CODE,code,begin=0x080E90C4,end=STOP_COMMIT_PC),
        f.cpu.hook_add(UC_HOOK_MEM_WRITE,store,begin=0x127D9,end=0x127D9)]
    try:f.cpu.emu_start(0x080E90C5,STOP_COMMIT_PC+2,count=3)
    finally:
        for h in hooks:f.cpu.hook_del(h)
    return writes


def pre(f):
    f.cpu.reg_write(arm.UC_ARM_REG_PC,STOP_PC)
    f.first.observe_native_instruction(STOP_PC)
    return f.owner.observe_native_instruction(STOP_PC)


def test_original_branch_and_strb_capture_real_registered_object_without_new_input(f):
    source=deepcopy(f.first.snapshot());states=deepcopy(f.states)
    assert request(f)==[(0x127D9,1,1,STOP_PC)]
    state=f.owner.snapshot();assert state['request']['address']==0x127D9 and state['request']['source']=='continuously-observed-second-native-store'
    assert f.owner._pre['registers'][4]==0x127D8 and f.owner._object_address()==0x127D8
    expected=bytearray(f.low);expected[0x127D9]=1
    assert bytes(f.cpu.mem_read(0,len(expected)))==expected and bytes(f.cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    assert f.first.snapshot()['request']==source['request'] and f.first.snapshot()['virtual_inputs']==source['virtual_inputs']
    assert f.states==states and state['issued_notifications']==0 and state['virtual_inputs']==[] and not f.pulses
    assert f.owner.enabled is False and not f.owner.advance() and f.owner.next_deadline() is None


@pytest.mark.parametrize('screen,buffer',[(0x36ED,b'*\0\0\0'),(0x2AFA,b'1\0\0\0'),(0,b'\0'*4)])
def test_ui_screen_and_text_are_not_smf_stop_operands(f,screen,buffer):
    # Explicit ordinary-memory metadata variations, not guest UI changes.
    f.cpu.mem_write(0x712C6,screen.to_bytes(2,'little')*2);f.cpu.mem_write(0x735C,buffer)
    assert pre(f) and f.owner._pre['registers'][4]==0x127D8 and not f.pulses


@pytest.mark.parametrize('bad',['registry','r4','first-source','first-clear','callback','parameter','channel',
    'task','frame','caller','queue','stopflag','code','first-tone','cursor'])
def test_unproved_object_or_native_audio_source_cannot_create_a_second_token(f,bad):
    if bad=='registry':f.cpu.mem_write(0x6B624,(0x12748).to_bytes(4,'little'))
    elif bad=='r4':f.cpu.reg_write(arm.UC_ARM_REG_R4,0x12748)
    elif bad in('first-source','first-clear'):
        s=deepcopy(f.first.snapshot())
        if bad=='first-source':s['request']['address']+=0x90
        else:s['captured_native_stop_clear']['address']+=0x90
        f.owner._first=lambda:s
    elif bad=='callback':f.cpu.mem_write(0x127F0,(0x081B58DB).to_bytes(4,'little'))
    elif bad=='parameter':f.cpu.mem_write(0x1C9EC,(0x0828AFE4).to_bytes(4,'little'))
    elif bad=='channel':f.cpu.mem_write(0x1C54C+0x234,b'\1\0\0\0')
    elif bad=='task':f.cpu.mem_write(0x40006594,(0x29490).to_bytes(4,'little'))
    elif bad=='frame':f.cpu.reg_write(arm.UC_ARM_REG_SP,0x27FF4)
    elif bad=='caller':f.cpu.mem_write(0x27FE4+0x64,(0x081B6763).to_bytes(4,'little'))
    elif bad=='queue':f.cpu.mem_write(0x45BB4,(4).to_bytes(4,'little'))
    elif bad=='stopflag':f.cpu.mem_write(0x127D9,b'\1')
    elif bad=='code':f.cpu.mem_write(0x080E90CE,b'\0\0')
    elif bad=='first-tone':f.states['virtual_keytone_start']['start_reply']['request_write_ordinal']+=1
    else:f.states['virtual_keytone_start']['observed_absolute_writes']-=1
    before=deepcopy(f.owner.snapshot())
    with pytest.raises(Trap):pre(f)
    assert f.owner.snapshot()==before and not f.pulses


def test_captured_pre_object_cannot_be_rebased_to_a_later_registry(f):
    assert pre(f);old=f.owner._pre
    f.cpu.mem_write(0x6B624,(0x12748).to_bytes(4,'little'))
    assert f.owner._object_address()==0x127D8
    with pytest.raises(Trap):f.owner._registered()
    assert f.owner._pre is old and f.owner.snapshot()['issued_notifications']==0


def test_unissued_first_tone_retains_old_early_delegation_without_context_reads(f):
    f.states['virtual_keytone_start']['issued_test_inputs']=0
    f.states['virtual_keytone_start']['start_reply']=None
    f.owner._read=lambda *args:pytest.fail('unready second owner read its native context')
    f.cpu.reg_write(arm.UC_ARM_REG_PC,STOP_PC)
    assert f.owner.observe_native_instruction(STOP_PC) is False
    assert f.owner.read_override(CONTROL,2,pc=0x08188112) is None
