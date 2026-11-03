"""Genuine fifth pre-stop; labelled synthetic pending-enqueue component tests."""
from copy import deepcopy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_wt_stop_cycle import VirtualWTStopCycle,AM_BASE,PRODUCER,ENQUEUE_COMMIT
from ot208.virtual_wt_stop_service import STOP_PC,STOP_COMMIT_PC,STOP_BYTE
from phoneemu.savestates import load_state
from phoneemu.errors import Trap

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n)) for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_FIFTH_STOP_STATE')
    if not fw or not path:pytest.skip('external unlocked image and genuine fifth pre-stop archive required')
    p=Path(path);d=json.loads(p.with_name('diagnostic.json').read_text())
    m=load_state(OT208Machine(fw,OT208Profile(**d['settings'])),p)
    assert m.cpu.reg(15)==0x080E90C4 and m.instruction_clock()==202240057
    return m


@pytest.fixture
def f(actual):
    m=actual;cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    low,sram=m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000)
    for base,data in ((0,low),(0x08000000,m.firmware.data),(0x40000000,sram)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,data)
    cpu.reg_write(arm.UC_ARM_REG_CPSR,m.cpu.cpsr)
    for n,reg in enumerate(REGS):cpu.reg_write(reg,m.cpu.reg(n))
    row=m.audio_runtime_epochs.active
    stops=[deepcopy(actor.snapshot()) for actor in (m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,
        m.virtual_third_wt_stop_service,row.stop)]
    starts=[deepcopy(actor.snapshot()) for actor in (m.virtual_keytone_start,m.virtual_second_keytone_start,m.virtual_keytone_cycle,row.tone)]
    sources={k:deepcopy(v.snapshot()) for k,v in dict(ack=m.virtual_initial_playback_ack,afe=m.afe_pending_audio_start,
        vbi=m.vbi_pending_audio_notification,analog=m.analog_audio_power_request,program=row.program).items()}
    authority=deepcopy(m.board.sherif.snapshot());words=deepcopy(m.board.sherif.known_words);clock={'now':m.device_clock()};pulses=[]
    owner=VirtualWTStopCycle(m.firmware.data,memory_read=cpu.mem_read,registers=lambda n:cpu.reg_read(REGS[n]),
        completed_stop_snapshots=tuple(lambda item=item:item for item in stops),
        completed_start_snapshots=tuple(lambda item=item:item for item in starts),
        initial_ack_snapshot=lambda:sources['ack'],afe_start_snapshot=lambda:sources['afe'],
        vbi_snapshot=lambda:sources['vbi'],analog_power_snapshot=lambda:sources['analog'],
        programming_snapshot=lambda:sources['program'],sherif_snapshot=lambda:authority,
        authored_word=lambda a:(words[a],0xFFFF),device_clock=lambda:clock['now'],on_irq=lambda:pulses.append(clock['now']))
    return SimpleNamespace(cpu=cpu,owner=owner,clock=clock,pulses=pulses,low=low,sram=sram,
        parents=(stops,starts,sources),machine=m)


def request(f):
    def code(uc,pc,size,user):
        if pc in (STOP_PC,STOP_COMMIT_PC):assert f.owner.observe_native_instruction(pc)
        if pc==STOP_COMMIT_PC:uc.emu_stop()
    def write(uc,kind,a,n,v,user):
        assert f.owner.observe_native_store(a,n,v,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]))
        f.clock['now']+=1
    hooks=(f.cpu.hook_add(UC_HOOK_CODE,code),f.cpu.hook_add(UC_HOOK_MEM_WRITE,write,begin=STOP_BYTE,end=STOP_BYTE))
    try:f.cpu.emu_start(0x080E90C4|1,0,count=4)
    finally:
        for hook in hooks:f.cpu.hook_del(hook)


def test_actual_fifth_stop_reuses_retained_slot_without_clearing_or_input(f):
    before=deepcopy(f.parents);slot=AM_BASE+16+8
    assert bytes(f.cpu.mem_read(slot,8))==struct.pack('<2I',0x080D97F5,0)
    request(f);state=f.owner.snapshot()
    assert state['cycle_serial']==5 and state['am_cursor_before']==9 and state['shutdown_slot']==slot
    assert state['request']['source']=='continuously-observed-native-stop-cycle'
    assert state['issued_notifications']==0 and not f.owner.advance() and f.pulses==[]
    assert f.owner._am_before[24:32]==struct.pack('<2I',0x080D97F5,0)
    expected=bytearray(f.low);expected[STOP_BYTE]=1
    assert bytes(f.cpu.mem_read(0,len(expected)))==expected
    assert bytes(f.cpu.mem_read(0x40000000,len(f.sram)))==f.sram and f.parents==before


def synthetic_pending_enqueue(f):
    """Component-only phase double, never a live seven-notification history."""
    request(f);f.owner._event=f.owner._completed=f.owner._stage=7
    f.owner._control_stop=dict(address=0x5800041C,width=2,value=3,pc=0x080DCCA8)
    f.owner._parents=lambda:f.owner._request['parents']
    for n,value in ((4,0x080D97F5),(5,0),(6,0),(7,AM_BASE),(13,0x4000792C),(14,0x080D9F5B)):
        f.cpu.reg_write(REGS[n],value)


def test_synthetic_pending_enqueue_executes_three_original_stores_over_same_stale_bytes(f):
    synthetic_pending_enqueue(f);writes=[]
    def write(uc,kind,a,n,v,user):
        writes.append((a,n,v,uc.reg_read(REGS[15])))
        assert f.owner.observe_native_store(a,n,v,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]))
    def code(uc,pc,size,user):
        if pc==ENQUEUE_COMMIT:
            assert f.owner.observe_native_instruction(pc);uc.emu_stop()
    hooks=(f.cpu.hook_add(UC_HOOK_MEM_WRITE,write),f.cpu.hook_add(UC_HOOK_CODE,code))
    try:f.cpu.emu_start(0x080D9F7E|1,0,count=16)
    finally:
        for hook in hooks:f.cpu.hook_del(hook)
    slot=f.owner._am_slot
    assert writes==[(slot,4,0x080D97F5,0x080D9F86),(slot+4,4,0,0x080D9F88),(PRODUCER,4,10,0x080D9F8E)]
    assert len(f.owner._shutdown_stores)==3 and f.owner._shutdown_enqueue['cursor_after']==10
    assert f.owner._shutdown_enqueue['stores']==f.owner._shutdown_stores and f.pulses==[]


@pytest.mark.parametrize('bad',['unknown-stale','changed-baseline','held-producer','skip-function','wrong-width'])
def test_wrapped_slot_cannot_borrow_old_bytes_as_fresh_enqueue_evidence(f,bad):
    slot=AM_BASE+24
    if bad=='unknown-stale':
        f.cpu.mem_write(slot,struct.pack('<2I',0xDEADBEEF,0))
        with pytest.raises(Trap):request(f)
        assert f.owner._request is None
        return
    synthetic_pending_enqueue(f)
    if bad=='held-producer':
        f.cpu.reg_write(REGS[15],ENQUEUE_COMMIT)
        with pytest.raises(Trap):f.owner.observe_native_instruction(ENQUEUE_COMMIT)
    else:
        pc=0x080D9F88 if bad=='skip-function' else 0x080D9F86
        if bad=='changed-baseline':f.cpu.mem_write(slot+4,struct.pack('<I',0x20040))
        f.cpu.reg_write(REGS[15],pc)
        with pytest.raises(Trap):f.owner.observe_native_store(slot+(4 if bad=='skip-function' else 0),
            2 if bad=='wrong-width' else 4,0 if bad=='skip-function' else 0x080D97F5,pc=pc,sp=0x4000792C)
    assert f.owner._shutdown_stores==[] and f.owner._shutdown_enqueue is None and f.pulses==[]
