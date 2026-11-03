"""Feeling_Off policy preparation; synthetic wait metadata is labelled below."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_shutdown_audio_start import VirtualShutdownAudioStart
from ot208.virtual_keytone_start import ADDRESS,IDLE_PC,REQUEST_PC,POLL_PC,SLEEP_CALL,SLEEP_RETURN,FRAME_SP,MED_TCB
from phoneemu.savestates import load_state
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def actual():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_IDLE_STATE')
    if not fw or not path:pytest.skip('external image and genuine Feeling_Off pre-idle archive required')
    p=Path(path);profile=OT208Profile(**json.loads(p.with_name('diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),p)
    assert (m.instruction_clock(),m.cpu.reg(15))==(210599845,IDLE_PC)
    return m


@pytest.fixture
def f(actual):
    m=actual
    stops=[m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,m.virtual_third_wt_stop_service,
           *[row.stop for row in m.audio_runtime_epochs.epochs]]
    starts=[m.virtual_keytone_start,m.virtual_second_keytone_start,m.virtual_keytone_cycle,
            *[row.tone for row in m.audio_runtime_epochs.epochs[:-1]]]
    c=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        cpsr=m.cpu.cpsr,clock=m.device_clock(),word=3,program=deepcopy(m.shutdown_audio_programming.snapshot()),
        prior=dict(stops=[deepcopy(o.snapshot())for o in stops],starts=[deepcopy(o.snapshot())for o in starts],
                   pending_start=deepcopy(m.audio_runtime_epochs.active.tone.snapshot())),
        analog=deepcopy(m.analog_audio_power_request.snapshot()),zero=deepcopy(m.analog_shutdown_queued_zero.snapshot()),
        off=deepcopy(m.virtual_commanded_off.snapshot()),clear=deepcopy(m.opaque_afe_shutdown_clear.snapshot()),
        initial=deepcopy(m.virtual_initial_playback_ack.snapshot()),afe=deepcopy(m.afe_pending_audio_start.snapshot()),
        sherif=deepcopy(m.board.sherif.snapshot()))
    def read(a,n):
        if 0x08000000 <= a < a+n <= 0x08400000:
            offset=a-0x08000000;return c.image[offset:offset+n]
        data,offset=(c.sram,a-0x40000000)if a>=0x40000000 else(c.low,a)
        return bytes(data[offset:offset+n])
    c.kwargs=dict(memory_read=read,registers=lambda n:c.regs[n],authored_word=lambda:(c.word,0xFFFF),
        sherif_snapshot=lambda:c.sherif,sherif_write_count=lambda:c.sherif['counts']['writes'],
        programming_snapshot=lambda:c.program,prior_histories=lambda:c.prior,analog_power_snapshot=lambda:c.analog,
        shutdown_zero_snapshot=lambda:c.zero,virtual_off_snapshot=lambda:c.off,afe_clear_snapshot=lambda:c.clear,
        initial_ack_snapshot=lambda:c.initial,afe_start_snapshot=lambda:c.afe,device_clock=lambda:c.clock)
    c.owner=VirtualShutdownAudioStart(c.image,**c.kwargs)
    return c


def idle(f,**changes):return f.owner.read_override(**(dict(address=ADDRESS,width=2,pc=IDLE_PC,sp=FRAME_SP)|changes))


def test_default_off_does_not_inspect_guest_or_grant_any_input(f):
    f.owner._read=lambda *args:pytest.fail('disabled input owner inspected guest')
    assert idle(f) is None and f.owner.snapshot()['issued_test_inputs']==0
    f.owner.validate_state()


def test_exact_native_resource99_idle_supplies_one_test0_without_changing_authored3(f):
    f.owner.enabled=True
    before=deepcopy((f.program,f.prior,f.analog,f.zero,f.off,f.clear,f.initial,f.afe,f.sherif))
    assert idle(f)==0 and f.word==3
    assert f.owner.snapshot()['issued_idle_inputs']==1 and f.owner.snapshot()['issued_start_replies']==0
    assert (f.program,f.prior,f.analog,f.zero,f.off,f.clear,f.initial,f.afe,f.sherif)==before
    f.owner.validate_state()
    with pytest.raises(Trap):idle(f)


@pytest.mark.parametrize('bad',['width','pc','sp','asset','caller','flag','screen','am','queue','program',
    'notification','old-stop','old-start','pending-start','analog-mask','initial','map','suffix','code'])
def test_missing_or_mixed_source_never_grants_idle_credit(f,bad):
    f.owner.enabled=True;changes={}
    if bad in ('width','pc','sp'):changes[bad]=dict(width=4,pc=POLL_PC,sp=FRAME_SP+4)[bad]
    elif bad in ('asset','caller','flag','screen','am','queue'):
        at=dict(asset=0x1C9EC,caller=FRAME_SP+0x8C,flag=0x96A3D,screen=0x712C6,am=0x45BB4,queue=0x45B7C)[bad]
        f.low[at]^=1
    elif bad=='program':f.program['phase']='prefix'
    elif bad=='notification':f.program['captured_notification']['proof']['request_sha256']='0'*64
    elif bad=='old-stop':f.prior['stops'][0]['issued_notifications']=6
    elif bad=='old-start':f.prior['starts'][0]['issued_test_inputs']=1
    elif bad=='pending-start':f.prior['pending_start']['issued_test_inputs']=1
    elif bad=='analog-mask':f.analog['partial_control_word']['unknown_mask']=0
    elif bad=='initial':f.initial['issued_test_inputs']=0
    elif bad=='map':f.sherif['full_known_words_sha256']='0'*64
    elif bad=='suffix':f.sherif['recent'][-1]['pc']^=2
    else:
        at=IDLE_PC-0x08000000;f.image=f.image[:at]+bytes([f.image[at]^1])+f.image[at+1:]
    if bad == 'program':
        assert idle(f,**changes) is None  # An unvisited producer leaves ordinary owners strict.
    else:
        with pytest.raises(Trap):idle(f,**changes)
    assert f.owner.snapshot()['issued_test_inputs']==0 and f.word==3


def native_prefix(f):
    """Original code; explicitly synthetic transport/old-observer metadata.

    This isolated test does not claim a real Board request or native sleep
    return. A normal installed-Machine regression follows during integration.
    """
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
    from unicorn import arm_const as arm
    registers=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(
        arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in ((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for register,value in zip(registers,f.regs):cpu.reg_write(register,value)
    owner=VirtualShutdownAudioStart(f.image,**(f.kwargs|dict(enabled=True,
        memory_read=cpu.mem_read,registers=lambda n:cpu.reg_read(registers[n]))))
    def read(cpu,offset,width,user):
        assert offset==0x41C and width==2
        return owner.read_override(ADDRESS,width,pc=cpu.reg_read(registers[15]),sp=cpu.reg_read(registers[13]))
    def write(cpu,offset,width,value,user):
        pc=cpu.reg_read(registers[15]);sp=cpu.reg_read(registers[13])
        assert offset==0x41C and width==2 and value==1 and pc==REQUEST_PC
        assert owner.preflight_native_request(ADDRESS,width,value,pc=pc,sp=sp)
        f.word=1;f.sherif['counts']['writes']+=1
        f.sherif['recent'].append(dict(operation='write',address=ADDRESS,width=2,pc=pc))
        f.program['observed_absolute_writes']=f.sherif['counts']['writes']
        invalid=dict(address=ADDRESS,width=2,value=1,pc=pc)
        f.initial['invalidating_native_write']=dict(invalid)
        for old in f.prior['starts']:
            old['invalidating_native_write']=dict(invalid);old['observed_absolute_writes']=f.sherif['counts']['writes']
        f.prior['pending_start']['observed_absolute_writes']=f.sherif['counts']['writes']
        assert owner.observe_native_request(ADDRESS,width,value,pc=pc,sp=sp)
    cpu.mmio_map(0x58000000,0x10000,read,None,write,None)
    def observe(cpu,pc,width,user):
        f.clock+=1
        if pc in owner.hook_pcs:owner.observe_native_instruction(pc)
        if pc==SLEEP_CALL:cpu.emu_stop()
    cpu.hook_add(UC_HOOK_CODE,observe)
    cpu.emu_start(IDLE_PC|1,0,count=100)
    f.regs[:]=[cpu.reg_read(register)for register in registers]
    # Continue component protocol tests with this explicitly synthetic fixture.
    owner._read=f.kwargs['memory_read'];owner._regs=lambda n:f.regs[n]
    f.owner=owner
    return owner


def test_isolated_original_idle_store_commit_poll_and_sleep_call_have_separate_receipts(f):
    owner=native_prefix(f);state=owner.snapshot()
    assert state['issued_test_inputs']==1 and state['recorded_native_requests']==1
    assert state['initial_authored_polls']==1 and state['native_sleep_call']['pc']==SLEEP_CALL
    assert state['native_sleep_return'] is state['start_reply'] is None
    assert state['native_request_pre'] and state['accepted_native_store'] and state['native_request_commit']
    assert state['request']['source']=='continuously-observed-native-feeling-off-start-store'
    assert f.word==1
    owner.validate_state()


def synthetic_return(f,advance):
    """Explicit test doubles for future post-native-wait validation only."""
    owner=f.owner;call=owner._sleep_call
    f.clock+=200;kernel=(call['kernel_clock']+advance)&0xFFFFFFFF
    struct.pack_into('<I',f.sram,0x5ED8,kernel)
    f.low[MED_TCB+0x18]=0
    for at,value in ((MED_TCB+0x74,0),(MED_TCB+0x7C,0),(MED_TCB+0x80,MED_TCB)):
        struct.pack_into('<I',f.low,at,value)
    f.regs[0]=0;f.regs[15]=SLEEP_RETURN
    owner.observe_native_instruction(SLEEP_RETURN)


def test_synthetic_first_wait_protocol_supplies_one_labelled2_and_preserves_mcu1(f):
    native_prefix(f);synthetic_return(f,2)
    f.regs[0],f.regs[5],f.regs[15]=0x58000400,1,POLL_PC
    assert f.owner.read_override(ADDRESS,2,pc=POLL_PC,sp=FRAME_SP)==2 and f.word==1
    assert f.owner.snapshot()['issued_test_inputs']==2
    f.owner.validate_state()
    with pytest.raises(Trap):f.owner.read_override(ADDRESS,2,pc=POLL_PC,sp=FRAME_SP)


def test_synthetic_short_wait_and_missing_commit_never_grant_second_input(f):
    native_prefix(f)
    with pytest.raises(Trap):synthetic_return(f,1)
    assert f.owner.snapshot()['issued_start_replies']==0
    f.owner._request_commit=None
    with pytest.raises(ValueError):f.owner.validate_state()
