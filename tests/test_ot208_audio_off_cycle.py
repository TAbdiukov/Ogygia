"""Real fourth-stop RAM/code, with explicitly malformed host-history fixtures."""
from collections import deque
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208 import opaque_audio_off_control as original
from ot208.opaque_audio_off_cycle import OpaqueDSPAudioOffCycle, _digest
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw, path = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_OFF_CYCLE_STATE')
    if not fw or not path:
        pytest.skip('external image and genuine fourth-stop pre-audio-off archive required')
    diagnostic = Path(path).with_name('pre-audio-off-diagnostic.json')
    profile = OT208Profile(**json.loads(diagnostic.read_text())['settings'])
    m = load_state(OT208Machine(fw, profile), path)
    assert m.cpu.reg(15) == original.READ_PC and m.instruction_clock() == 200757299
    assert m.device_clock() == 436109179
    return m


@pytest.fixture
def f(actual):
    m = actual
    result = SimpleNamespace(image=m.firmware.data,
        low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)], cpsr=m.cpu.cpsr,
        prior=[copy.deepcopy(owner.snapshot()) for owner in (m.opaque_audio_off_control,
            m.opaque_second_audio_off_control,m.opaque_third_audio_off_control)],
        stop=copy.deepcopy(m.virtual_wt_stop_cycle.snapshot()))
    result.authority=copy.copy(m.board.sherif)
    for name in ('_words','_known_masks','counts','seed_sources'):
        setattr(result.authority,name,copy.deepcopy(getattr(m.board.sherif,name)))
    result.authority.recent=deque(copy.deepcopy(m.board.sherif.recent),maxlen=m.board.sherif.recent.maxlen)
    def read(address,size):
        if 0x08000000<=address<0x08400000:
            return result.image[address-0x08000000:address-0x08000000+size]
        data,offset=(result.sram,address-0x40000000) if address>=0x40000000 else (result.low,address)
        return bytes(data[offset:offset+size])
    result.read=read
    result.kwargs=dict(cycle_serial=4,memory_read=read,registers=lambda n:result.regs[n],
        sherif_snapshot=result.authority.snapshot,word_known_mask=result.authority.word_known_mask,
        record_partial=lambda value,pc:result.authority.record_audio_ctrl2_cycle_clear(
            value,pc=pc,cycle_serial=4,request_sha256=_digest(result.stop['request'])),
        stop_snapshot=lambda:result.stop,prior_clear_snapshots=tuple(
            lambda index=index:result.prior[index] for index in range(3)))
    result.owner=OpaqueDSPAudioOffCycle(result.image,**result.kwargs)
    return result


def issue(f,**changes):
    return f.owner.read_override(**(dict(address=original.ADDRESS,width=2,pc=original.READ_PC,
        sp=f.regs[13],r2=f.regs[2])|changes))


def test_disabled_and_earlier_phase_do_not_read_guest(f):
    f.owner._read=lambda *args:pytest.fail('inactive observer inspected guest RAM')
    before=f.owner.snapshot()
    assert issue(f) is None and f.owner.snapshot()==before
    f.owner.enabled=True
    f.stop['issued_notifications']=0
    assert issue(f) is None and not f.owner.snapshot()['issued']


@pytest.mark.parametrize('kind',['width','pc','serial','request-source','queue','enqueue','dequeue',
    'prior','event','flag','known-mask','counter','code'])
def test_wrong_context_or_history_remains_diagnostic(f,kind):
    f.owner.enabled=True
    changes={}
    if kind=='width':changes['width']=4
    elif kind=='pc':changes['pc']=original.READ_PC+2
    elif kind=='serial':f.stop['cycle_serial']=5
    elif kind=='request-source':f.stop['request']['source']='reconstructed'
    elif kind=='queue':f.low[0x45BB8]^=1
    elif kind=='enqueue':f.stop['native_shutdown_enqueue']['request_sha256']='0'*64
    elif kind=='dequeue':f.stop['native_shutdown_dequeue']['cursor']=7
    elif kind=='prior':f.prior[1]['known_mask']=0xFFFF
    elif kind=='event':f.stop['virtual_inputs'][6]['control']=2
    elif kind=='flag':f.low[0x45B78]=0
    elif kind=='known-mask':f.authority._known_masks[original.ADDRESS]=0xFFFF
    elif kind=='counter':f.authority.counts['audio_ctrl2_cycle_clears']=1
    else:f.image=f.image[:0xD9858]+bytes([f.image[0xD9858]^1])+f.image[0xD9859:]
    if kind=='serial':assert issue(f,**changes) is None
    else:
        with pytest.raises(Trap):issue(f,**changes)


@pytest.mark.parametrize('global_first',[False,True])
def test_actual_native_nine_instruction_clear_keeps_unknown14_and_all_previous_epochs(f,global_first):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x58000000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    owner=OpaqueDSPAudioOffCycle(f.image,**(f.kwargs|dict(enabled=True,memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(REGS[n]))))
    old=copy.deepcopy((f.prior,f.stop));authority=copy.deepcopy(f.authority.snapshot());writes=[]
    def read(cpu,kind,address,size,value,user):
        result=owner.read_override(address,size,pc=cpu.reg_read(REGS[15]),sp=cpu.reg_read(REGS[13]),r2=cpu.reg_read(REGS[2]))
        assert result==0
        cpu.mem_write(address,result.to_bytes(size,'little'))
    def write(cpu,kind,address,size,value,user):
        pc=cpu.reg_read(REGS[15]);writes.append((address,size,value,pc))
        board=lambda:owner.write_override(address,size,value,pc=pc,sp=cpu.reg_read(REGS[13]))
        observer=lambda:owner.observe_guest_write(address,size,value,pc=pc)
        if global_first:observer();assert board()
        else:assert board();observer()
    def code(cpu,pc,size,user):
        if owner.sequence_pending:
            owner.observe_instruction(pc,r0=cpu.reg_read(REGS[0]),r1=cpu.reg_read(REGS[1]),r2=cpu.reg_read(REGS[2]),
                cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR),sp=cpu.reg_read(REGS[13]))
        if pc==original.PATH[-1]:cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ,read,begin=original.ADDRESS,end=original.ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE,write);cpu.hook_add(UC_HOOK_CODE,code)
    cpu.emu_start(original.READ_PC|1,0,count=20)
    assert owner.snapshot()['completed'] and writes==[(original.ADDRESS,2,0,original.STORE_PC)]
    assert owner.snapshot()['stop_request_sha256']==_digest(f.stop['request'])
    assert bytes(cpu.mem_read(0,len(f.low)))==bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000,len(f.sram)))==bytes(f.sram)
    assert (f.prior,f.stop)==old
    after=f.authority.snapshot()
    assert after['counts']['audio_ctrl2_cycle_clears']==1
    assert after['partial_words']==authority['partial_words']
    assert after['full_known_words_sha256']==authority['full_known_words_sha256']
    assert f.authority.word_known_mask(original.ADDRESS)==3
    with pytest.raises(Trap,match='unknown bits'):f.authority.read_override(original.ADDRESS,2)
    assert owner.read_override(original.ADDRESS,2,pc=original.READ_PC,sp=f.regs[13]) is None
