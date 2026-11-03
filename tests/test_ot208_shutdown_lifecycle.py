"""Passive observer fixtures are synthetic; no final-off runtime acceptance."""
from copy import deepcopy
import os
from types import SimpleNamespace
import struct

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm_const as a

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.rtc import RTCRegisters
from ot208.shutdown_lifecycle import (NativeShutdownLifecycle,HOOK_PCS,ENTRY_PC,BEFORE_DRIVER_PC,
    DRIVER_ENTRY_PC,PDN2,PDN2_PC,BBPU,BBPU_PC)


@pytest.fixture(scope='module')
def image():
    path=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:pytest.skip('external unlocked image required for original-code observer tests')
    return load_unlocked(path)[0].data


@pytest.fixture
def f(image):
    """Explicit metadata doubles; no native FS/NVRAM calls are executed."""
    f=SimpleNamespace(image=bytearray(image),low=bytearray(0x100000),sram=bytearray(0xA000),
        regs=[0]*16,tick=100,rtc=RTCRegisters(reset_values={0x80210050:0xA357,0x80210054:0x67D2,
            PDN2:0x10,BBPU:0x4307}))
    f.regs[4:12]=[4,5,6,7,8,9,10,11]
    f.regs[13:16]=[0x20800,0x08001235,ENTRY_PC]
    f.low[0x96A3D]=1
    struct.pack_into('<I',f.sram,0x6594,0x10000)
    struct.pack_into('<I',f.low,0x1000C,0x5441534B)
    f.low[0x10010:0x10018]=b'L4\0\0\0\0\0\0'
    struct.pack_into('<I',f.low,0x10024,0x20000)
    struct.pack_into('<I',f.low,0x10030,0x1000)
    f.storage=dict(nor_state='ARRAY',pending_flash_windows=0,nor_program_requests=123,nor_erase_requests=4,
        codec_pending=False,security_nvram_pending=False,security_source_pending=False,security_phase='complete',
        device_transaction_pending=False,fs_volume_sha256='a'*64,codec_registry_sha256='b'*64)
    def read(address,size):
        for base,b in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(b):return bytes(b[address-base:address-base+size])
        pytest.fail('observer attempted MMIO')
    f.kwargs=dict(memory_read=read,registers=lambda n:f.regs[n],device_clock=lambda:f.tick,
        rtc_snapshot=f.rtc.snapshot,storage_snapshot=lambda:deepcopy(f.storage))
    f.owner=NativeShutdownLifecycle(image,**f.kwargs)
    return f


def stages(f,through=6):
    f.owner.enabled=True
    for n,pc in enumerate(HOOK_PCS[:through+1]):
        f.regs[15]=pc
        if n==1:
            f.regs[13]-=8
            struct.pack_into('<2I',f.low,f.regs[13],f.regs[7],0x08001235)
        if pc==DRIVER_ENTRY_PC:f.regs[14]=0x080806C9
        f.tick+=1;f.owner.observe_instruction(pc)
    if through==6:
        f.regs[13]-=8
        struct.pack_into('<2I',f.low,f.regs[13],f.regs[7],0x080806C9)


def rtc_args(f,second=False):
    address,pc=(BBPU,BBPU_PC)if second else(PDN2,PDN2_PC)
    old=f.rtc.registers[address]
    value=((old|0x4308)&~6)if second else((old|0x80)&~0x10)
    f.regs[0],f.regs[1],f.regs[2],f.regs[15]=(BBPU if second else 0x80210040),value,4 if second else 0x10,pc
    f.tick+=1
    return dict(address=address,width=2,value=value,pc=pc,sp=f.regs[13])


def accepted(f,args):
    assert f.owner.preflight_rtc_write(**args)
    f.rtc.write(args['address'],args['width'],args['value'])
    f.owner.observe_rtc_write(**args)


def test_disabled_observer_is_inert_and_cannot_create_receipts(f):
    f.owner._read=f.owner._regs=f.owner._clock=f.owner._rtc=f.owner._storage=lambda *args:pytest.fail('disabled read')
    before=f.owner.snapshot()
    f.owner.observe_instruction(ENTRY_PC)
    assert not f.owner.preflight_rtc_write(PDN2,2,0x80,pc=PDN2_PC,sp=0x20800)
    f.owner.observe_rtc_write(PDN2,2,0x80,pc=PDN2_PC,sp=0x20800)
    assert f.owner.snapshot()==before
    f.owner.validate_state()


def test_synthetic_path_records_raw_returns_and_only_accepted_rtc_outputs(f):
    f.regs[0]=0xFFFFFFF8  # Deliberate raw error-like value; never a success verdict.
    stages(f)
    before=f.owner.snapshot()
    assert before['calls'][2]['raw_return_r0']==0xFFFFFFF8
    assert 'off' not in before and 'drained_success' not in before
    f.storage['device_transaction_pending']=True  # Normal active MMIO transaction.
    one=rtc_args(f);assert f.owner.preflight_rtc_write(**one)
    assert not f.owner.snapshot()['accepted_rtc_commands']
    with pytest.raises(ValueError):f.owner.validate_state()
    f.rtc.write(PDN2,2,one['value']);f.owner.observe_rtc_write(**one)
    accepted(f,rtc_args(f,True))
    state=f.owner.snapshot()
    assert len(state['accepted_rtc_commands'])==2
    assert state['accepted_rtc_commands'][0]['value']==0x80
    assert state['accepted_rtc_commands'][1]['value']==0x4309
    assert state['accepted_rtc_commands'][1]['key_bbpu']==0x43
    assert state['accepted_rtc_commands'][1]['storage']['device_transaction_pending'] is True
    f.owner.validate_state()
    state['calls'][0]['registers'][0]=0
    assert f.owner.snapshot()['calls'][0]['registers'][0]==0xFFFFFFF8


@pytest.mark.parametrize('bad',['flag','task','stack','caller','code','pc','order'])
def test_unproved_entry_or_missing_checkpoint_never_creates_receipts(f,bad):
    f.owner.enabled=True;pc=ENTRY_PC
    if bad=='flag':f.low[0x96A3D]=0
    elif bad=='task':f.low[0x1000C]^=1
    elif bad=='stack':f.regs[13]=0x22000
    elif bad=='caller':f.regs[14]=0x1234
    elif bad=='code':f.image[ENTRY_PC-0x08000000]^=1
    elif bad=='pc':f.regs[15]+=2
    else:pc=HOOK_PCS[2];f.regs[15]=pc
    before=f.owner.snapshot()
    with pytest.raises(Trap):f.owner.observe_instruction(pc)
    assert f.owner.snapshot()==before


@pytest.mark.parametrize('field,value',[('nor_state','STATUS'),('pending_flash_windows',1),('codec_pending',True),
    ('security_nvram_pending',True),('security_source_pending',True),('security_phase','requested'),('device_transaction_pending',True)])
def test_returned_calls_do_not_hide_busy_storage_before_driver(f,field,value):
    stages(f,through=4);f.storage[field]=value
    f.regs[15]=BEFORE_DRIVER_PC
    before=f.owner.snapshot()
    with pytest.raises(Trap):f.owner.observe_instruction(BEFORE_DRIVER_PC)
    assert f.owner.snapshot()==before


@pytest.mark.parametrize('bad',['width','bool-width','value','pc','sp','flag','frame','register','key','clock'])
def test_rtc_preflight_requires_native_rmw_task_frame_and_powerkeys(f,bad):
    stages(f);args=rtc_args(f)
    if bad=='width':args['width']=4
    elif bad=='bool-width':args['width']=True
    elif bad=='value':args['value']^=1
    elif bad=='pc':args['pc']=BBPU_PC
    elif bad=='sp':args['sp']+=4
    elif bad=='flag':f.low[0x96A3D]=0
    elif bad=='frame':f.low[f.regs[13]]^=1
    elif bad=='register':f.regs[2]=0
    elif bad=='key':f.rtc.registers[0x80210050]=0
    else:f.tick=0
    before=f.owner.snapshot(),f.rtc.snapshot()
    with pytest.raises(Trap):f.owner.preflight_rtc_write(**args)
    assert (f.owner.snapshot(),f.rtc.snapshot())==before


def test_late_rtc_without_native_entry_is_diagnostic_and_replay_cannot_reset_budget(f):
    f.owner.enabled=True;args=rtc_args(f)
    with pytest.raises(Trap):f.owner.preflight_rtc_write(**args)
    f.regs[13:16]=[0x20800,0x08001235,ENTRY_PC];stages(f)
    accepted(f,rtc_args(f));accepted(f,rtc_args(f,True))
    before=f.owner.snapshot()
    with pytest.raises(Trap):f.owner.preflight_rtc_write(**rtc_args(f,True))
    assert f.owner.snapshot()==before


@pytest.mark.parametrize('bad',['no-latch','other-latch','changed-value','task','clock'])
def test_only_normal_accepted_latch_publication_creates_a_receipt(f,bad):
    stages(f);args=rtc_args(f);assert f.owner.preflight_rtc_write(**args)
    if bad!='no-latch':f.rtc.write(PDN2,2,args['value'])
    if bad=='other-latch':f.rtc.registers[0x80210058]=1
    elif bad=='changed-value':args['value']^=1
    elif bad=='task':f.low[0x1000C]^=1
    elif bad=='clock':f.tick+=1
    with pytest.raises(Trap):f.owner.observe_rtc_write(**args)
    assert f.owner.snapshot()['accepted_rtc_commands']==[]


def test_original_rtc_instruction_window_emits_only_two_formula_checked_halfwords(f):
    stages(f)
    regs=[getattr(a,'UC_ARM_REG_R'+str(n))for n in range(13)]+[a.UC_ARM_REG_SP,a.UC_ARM_REG_LR,a.UC_ARM_REG_PC]
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in ((0,f.low),(0x08000000,f.image),(0x40000000,f.sram),(0x80210000,bytes(4096))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    for address,value in f.rtc.registers.items():cpu.mem_write(address,value.to_bytes(2,'little'))
    cpu.reg_write(a.UC_ARM_REG_CPSR,0x33)
    for r,v in zip(regs,f.regs):cpu.reg_write(r,v)
    writes=[]
    def code(u,pc,size,x):
        f.tick+=1;f.regs[:]=[u.reg_read(r)for r in regs]
    def write(u,access,address,width,value,x):
        args=dict(address=address,width=width,value=value,pc=u.reg_read(a.UC_ARM_REG_PC),sp=u.reg_read(a.UC_ARM_REG_SP))
        accepted(f,args);writes.append((address,width,value,args['pc']))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_WRITE,write)
    # Earlier library-call receipts above are synthetic metadata. Only this
    # untouched native RTC RMW window is executed; no FS call is stubbed.
    cpu.emu_start(0x080DC667,0x080DC688,count=30)
    assert writes==[(PDN2,2,0x80,PDN2_PC),(BBPU,2,0x4309,BBPU_PC)]
    assert bytes(cpu.mem_read(0,len(f.low)))==bytes(f.low)
    assert bytes(cpu.mem_read(0x08000000,len(f.image)))==bytes(f.image)
    f.owner.validate_state()


@pytest.mark.parametrize('bad',[None,0,1,'enabled'])
def test_constructor_enable_is_boolean(f,bad):
    with pytest.raises(ValueError):NativeShutdownLifecycle(bytes(f.image),**f.kwargs,enabled=bad)


@pytest.mark.parametrize('bad',['call-clock','frame','task','RTC-clock','RTC-value','RTC-source','RTC-width'])
def test_archives_cannot_drop_or_rewrite_observed_chronology_and_command_provenance(f,bad):
    stages(f);accepted(f,rtc_args(f));accepted(f,rtc_args(f,True))
    if bad=='call-clock':f.owner._calls[3]['device_tick']=0
    elif bad=='frame':f.owner._calls[2]['observed_frame_hex']='0'*16
    elif bad=='task':f.owner._task['stack_size']=True
    elif bad=='RTC-clock':f.owner._rtc_commands[1]['device_tick']=0
    elif bad=='RTC-value':f.owner._rtc_commands[1]['value']^=4
    elif bad=='RTC-source':f.owner._rtc_commands[0]['source_task_sha256']='0'*64
    else:f.owner._rtc_commands[0]['width']=4
    with pytest.raises(ValueError):f.owner.validate_state()
