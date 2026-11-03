"""Actual native long-End caller; no virtual notification supplied here."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_wt_stop_cycle import VirtualWTStopCycle
from ot208.virtual_wt_stop_service import STOP_PC,STOP_COMMIT_PC,STOP_BYTE
from phoneemu.savestates import load_state
from phoneemu.errors import Trap

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n)) for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_PRE_STOP_STATE')
    if not fw or not path:pytest.skip('external unlocked image and genuine long-End pre-stop state required')
    p=Path(path);d=json.loads(p.with_name('diagnostic.json').read_text());m=load_state(OT208Machine(fw,OT208Profile(**d['settings'])),p)
    assert m.cpu.reg(15)==0x080E90C4 and m.instruction_clock()==206744226
    assert m.device_clock()==514773512 and m.cpu.reg(13)==0x27FEC
    return m


@pytest.fixture
def f(actual):
    m=actual;cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    low,sram=m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000)
    for base,data in ((0,low),(0x08000000,m.firmware.data),(0x40000000,sram)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,data)
    cpu.reg_write(arm.UC_ARM_REG_CPSR,m.cpu.cpsr)
    for n,reg in enumerate(REGS):cpu.reg_write(reg,m.cpu.reg(n))
    rows=m.audio_runtime_epochs.epochs
    stops=[deepcopy(o.snapshot()) for o in (m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,
        m.virtual_third_wt_stop_service,*(row.stop for row in rows))]
    starts=[deepcopy(o.snapshot()) for o in (m.virtual_keytone_start,m.virtual_second_keytone_start,
        m.virtual_keytone_cycle,*(row.tone for row in rows))]
    sources={name:deepcopy(o.snapshot()) for name,o in dict(ack=m.virtual_initial_playback_ack,afe=m.afe_pending_audio_start,
        vbi=m.vbi_pending_audio_notification,analog=m.analog_audio_power_request,program=rows[-1].program).items()}
    authority=deepcopy(m.board.sherif.snapshot());words=deepcopy(m.board.sherif.known_words)
    clock={'now':m.device_clock()};pulses=[]
    owner=VirtualWTStopCycle(m.firmware.data,memory_read=cpu.mem_read,registers=lambda n:cpu.reg_read(REGS[n]),
        completed_stop_snapshots=tuple(lambda v=v:v for v in stops),completed_start_snapshots=tuple(lambda v=v:v for v in starts),
        initial_ack_snapshot=lambda:sources['ack'],afe_start_snapshot=lambda:sources['afe'],vbi_snapshot=lambda:sources['vbi'],
        analog_power_snapshot=lambda:sources['analog'],programming_snapshot=lambda:sources['program'],
        sherif_snapshot=lambda:authority,authored_word=lambda a:(words[a],0xFFFF),device_clock=lambda:clock['now'],
        on_irq=lambda:pulses.append(clock['now']))
    return SimpleNamespace(cpu=cpu,owner=owner,clock=clock,pulses=pulses,low=low,sram=sram,stops=stops,starts=starts,sources=sources)


def request(f):
    def code(uc,pc,size,user):
        if pc in (STOP_PC,STOP_COMMIT_PC):assert f.owner.observe_native_instruction(pc)
        if pc==STOP_COMMIT_PC:uc.emu_stop()
    def write(uc,kind,a,n,v,user):
        assert f.owner.observe_native_store(a,n,v,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]));f.clock['now']+=1
    hooks=(f.cpu.hook_add(UC_HOOK_CODE,code),f.cpu.hook_add(UC_HOOK_MEM_WRITE,write,begin=STOP_BYTE,end=STOP_BYTE))
    try:f.cpu.emu_start(0x080E90C4|1,0,count=4)
    finally:
        for hook in hooks:f.cpu.hook_del(hook)


def test_actual_shutdown_pre_store_commit_keeps_distinct_proved_frame_and_all_prior_budgets(f):
    before=deepcopy((f.stops,f.starts,f.sources));request(f)
    state=f.owner.snapshot()
    assert state['cycle_serial']==12 and state['recorded_native_stop_requests']==1
    assert state['request']['frame_sp']==0x27FEC and f.owner._pre['registers'][13]==0x27FEC
    assert state['request']['source']=='continuously-observed-native-stop-cycle'
    assert state['issued_notifications']==0 and not f.owner.advance() and f.pulses==[]
    expected=bytearray(f.low);expected[STOP_BYTE]=1
    assert bytes(f.cpu.mem_read(0,len(expected)))==expected
    assert bytes(f.cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    assert (f.stops,f.starts,f.sources)==before


@pytest.mark.parametrize('bad',['flag','screen','return','parent-return','frame','code','wood','prior-source'])
def test_new_shutdown_frame_does_not_admit_changed_flags_callers_code_or_old_sources(f,bad):
    if bad=='flag':a=0x96A3D
    elif bad=='screen':a=0x712C6
    elif bad=='return':a=0x27FEC+0x64
    elif bad=='parent-return':a=0x27FEC+0x24
    elif bad=='frame':
        f.cpu.reg_write(REGS[13],0x27FF4);a=None
    elif bad=='code':a=0x0810BE50
    elif bad=='wood':a=0x1C9EC
    else:
        f.starts[-1]['request']['frame_sha256']='0'*64;a=None
    if a is not None:f.cpu.mem_write(a,bytes([bytes(f.cpu.mem_read(a,1))[0]^1]))
    with pytest.raises(Trap):request(f)
    assert f.owner._request is None and f.owner.snapshot()['issued_notifications']==0 and f.pulses==[]
