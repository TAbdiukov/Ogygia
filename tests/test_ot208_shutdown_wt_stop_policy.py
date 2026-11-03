"""Actual resource99 pre-stop bytes; disabled fresh native producer only."""
from copy import deepcopy
import json,os
from pathlib import Path
from types import SimpleNamespace
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_shutdown_wt_stop import VirtualShutdownWTStop,FRAME_SP
from ot208.virtual_wt_stop_service import STOP_PC,STOP_COMMIT_PC,STOP_BYTE,CONTROL
from phoneemu.savestates import load_state
from phoneemu.errors import Trap

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_AUDIO_STOP_STATE')
    if not fw or not path:pytest.skip('external image and actual Feeling_Off pre-table branch required')
    p=Path(path);profile=OT208Profile(**json.loads(p.with_name('diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),p)
    assert(m.instruction_clock(),m.cpu.reg(15))==(216853369,0x080E90C4)
    return m


@pytest.fixture
def f(actual):
    m=actual;cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    for a,b in((0,low),(0x08000000,m.firmware.data),(0x40000000,sram)):
        cpu.mem_map(a,len(b));cpu.mem_write(a,b)
    cpu.reg_write(arm.UC_ARM_REG_CPSR,m.cpu.cpsr)
    for r,v in zip(REGS,[m.cpu.reg(n)for n in range(16)]):cpu.reg_write(r,v)
    history=m.shutdown_audio_histories()
    stops=deepcopy(history['stops']);starts=deepcopy(history['starts'])+[deepcopy(m.virtual_shutdown_audio_start.snapshot())]
    c=SimpleNamespace(cpu=cpu,low=low,sram=sram,stops=stops,starts=starts,
        words=dict(m.board.sherif.known_words),authority=deepcopy(m.board.sherif.snapshot()),clock=m.device_clock(),pulses=[],
        ff=deepcopy(m.analog_shutdown_audio_ff.snapshot()),program=deepcopy(m.shutdown_audio_programming.snapshot()),
        analog=deepcopy(m.analog_audio_power_request.snapshot()),afe=deepcopy(m.afe_pending_audio_start.snapshot()),
        vbi=deepcopy(m.vbi_pending_audio_notification.snapshot()),ack=deepcopy(m.virtual_initial_playback_ack.snapshot()))
    c.kwargs=dict(memory_read=cpu.mem_read,registers=lambda n:cpu.reg_read(REGS[n]),
        completed_stop_snapshots=tuple((lambda s=s:s)for s in c.stops),
        completed_start_snapshots=tuple((lambda s=s:s)for s in c.starts),
        initial_ack_snapshot=lambda:c.ack,programming_snapshot=lambda:c.program,
        analog_power_snapshot=lambda:c.analog,afe_start_snapshot=lambda:c.afe,vbi_snapshot=lambda:c.vbi,
        sherif_snapshot=lambda:c.authority,authored_word=lambda a:(c.words[a],0xFFFF),
        device_clock=lambda:c.clock,on_irq=lambda:c.pulses.append(c.clock),shutdown_power_snapshot=lambda:c.ff)
    c.owner=VirtualShutdownWTStop(m.firmware.data,**c.kwargs)
    return c


def producer(f):
    writes=[]
    def code(cpu,pc,width,user):
        if pc==STOP_PC:assert f.owner.observe_native_instruction(pc)
        if pc==STOP_COMMIT_PC:
            f.clock+=1;assert f.owner.observe_native_instruction(pc);cpu.emu_stop()
    def store(cpu,access,a,n,v,user):
        writes.append((a,n,v,cpu.reg_read(REGS[15])))
        assert f.owner.observe_native_store(a,n,v,pc=cpu.reg_read(REGS[15]),sp=cpu.reg_read(REGS[13]))
    hooks=(f.cpu.hook_add(UC_HOOK_CODE,code,begin=STOP_PC,end=STOP_COMMIT_PC),
        f.cpu.hook_add(UC_HOOK_MEM_WRITE,store,begin=STOP_BYTE,end=STOP_BYTE))
    try:f.cpu.emu_start(0x080E90C5,0,count=4)
    finally:
        for h in hooks:f.cpu.hook_del(h)
    return writes


def test_actual_original_table_jump_strb_and_commit_create_only_a_disabled_new_token(f):
    old=deepcopy((f.stops,f.starts,f.ff,f.program,f.analog))
    assert producer(f)==[(STOP_BYTE,1,1,STOP_PC)]
    state=f.owner.snapshot();request=state['request']
    assert request['frame_sp']==FRAME_SP and request['cycle_serial']==13
    assert state['recorded_native_stop_requests']==1 and state['previous_stop_count']==12 and state['previous_start_count']==12
    assert state['issued_notifications']==0 and state['virtual_inputs']==[]and not state['enabled']
    expected=bytearray(f.low);expected[STOP_BYTE]=1
    assert bytes(f.cpu.mem_read(0,len(expected)))==expected
    assert bytes(f.cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    assert(f.stops,f.starts,f.ff,f.program,f.analog)==old
    f.clock+=10000;assert not f.owner.advance()and not f.pulses
    assert f.owner.next_deadline()is None and f.owner.read_override(CONTROL,2,pc=0x080DCBB6)is None


@pytest.mark.parametrize('bad',['asset','channels','caller','flags','queue','ring','old-stop','new-start','ff','code'])
def test_wrong_asset_or_history_never_admits_a_fresh_request(f,bad):
    if bad in('asset','channels','caller','flags','queue','ring'):
        a=dict(asset=0x1C9EC,channels=0x1C54C+0x234,caller=FRAME_SP+0x64,flags=0x96A3D,queue=0x45B7C,ring=0x6B63C)[bad]
        f.cpu.mem_write(a,bytes([f.cpu.mem_read(a,1)[0]^1]))
    elif bad=='old-stop':f.stops[0]['issued_notifications']=6
    elif bad=='new-start':f.starts[-1]['issued_start_replies']=0
    elif bad=='ff':f.ff['captured_request']['proof']['start_request_sha256']='0'*64
    else:f.cpu.mem_write(0x0810BD80,b'\0\0')
    if bad in('old-stop','new-start'):
        f.cpu.reg_write(REGS[15],STOP_PC)
        assert not f.owner.observe_native_instruction(STOP_PC)
    else:
        with pytest.raises(Trap):producer(f)
    assert f.owner.snapshot()['recorded_native_stop_requests']==0 and not f.pulses


def test_retained_stop_flag_cannot_bootstrap_pre_store_history(f):
    f.cpu.mem_write(STOP_BYTE,b'\1');f.cpu.reg_write(REGS[15],STOP_COMMIT_PC)
    assert not f.owner.observe_native_instruction(STOP_COMMIT_PC)
    assert f.owner.snapshot()['recorded_native_stop_requests']==0 and not f.pulses

def test_seven_explicit_virtual_events_execute_original_resource99_irq_hisr_task_and_queue(f,actual):
    """Isolated IRQ-bank/timing fixture; no live hardware or off acceptance."""
    from ot208.interrupts import InterruptController
    from ot208.sherif import DATA_SLICES
    cpu=f.cpu;m=actual;controller=InterruptController(reset_mask=m.interrupts.mask,reset_mode=m.interrupts.mode)
    controller.config=dict(m.interrupts.config);pulses=[]
    def irq():pulses.append(f.clock);controller.request(31)
    f.owner=VirtualShutdownWTStop(m.firmware.data,**(f.kwargs|dict(on_irq=irq)))
    producer(f);f.owner.enabled=True  # Explicit isolated proposed input policy.
    backing,accesses,hits=dict(m.board.config),[],[]
    run=dict(predicate=lambda:False,interrupted=False,stopped=False)
    def read(cpu,offset,width,base):
        a,pc=base+offset,cpu.reg_read(REGS[15])
        value=f.owner.read_override(a,width,pc=pc,sp=cpu.reg_read(REGS[13]))
        if value is None:
            if base==0x80020000:value=controller.read(a,width)
            elif(a,width)==(0x80000114,2):value=backing[a]
            elif(a,width)==(0x80200000,2):value=m.tdma_clock.counter
            else:raise AssertionError(f'unowned fixture read {a:08X}/{width}@{pc:08X}')
        accesses.append(('read',a,width,value,pc));return value
    def write(cpu,offset,width,value,base):
        a,pc=base+offset,cpu.reg_read(REGS[15]);accesses.append(('write',a,width,value,pc))
        if f.owner.write_override(a,width,value,pc=pc,sp=cpu.reg_read(REGS[13])):return
        if base==0x80020000:controller.write(a,width,value)
        elif(a,width,value)==(0x80000114,2,0):backing[a]=value
        elif(a,width,value)==(0x80040008,2,0x1971):pass  # Existing native watchdog output.
        elif width==2 and any(lo<=a<hi for lo,hi in DATA_SLICES):
            f.words[a]=value;f.authority['counts']['writes']+=1
            f.program['observed_absolute_writes']+=1
            for start in f.starts:start['observed_absolute_writes']+=1
            if a==CONTROL:
                row=dict(address=a,width=width,value=value,pc=pc)
                f.ack['invalidating_native_write']=dict(row)
                for start in f.starts:start['invalidating_native_write']=dict(row)
        else:raise AssertionError(f'unowned fixture write {a:08X}/{width}={value:X}@{pc:08X}')
    for base in(0x80000000,0x80020000,0x80040000,0x80200000,0x80320000,0x50000000,0x58000000):
        cpu.mmio_map(base,0x1000,read,base,write,base)
    def observe(cpu,pc,width,user):
        f.clock+=1
        if pc in f.owner.hook_pcs:f.owner.observe_native_instruction(pc)
        if pc in(0x080E9BAC,0x080F1090,0x080DCBB0,0x080DCD14,0x0813D36C):hits.append(pc)
        if run['predicate']():run['stopped']=True;cpu.emu_stop()
        elif controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR)&0x80:
            run['interrupted']=True;cpu.emu_stop()
    def store(cpu,access,a,n,v,user):
        f.owner.observe_native_store(a,n,v,pc=cpu.reg_read(REGS[15]),sp=cpu.reg_read(REGS[13]))
    cpu.hook_add(UC_HOOK_CODE,observe);cpu.hook_add(UC_HOOK_MEM_WRITE,store,
        begin=0x12749,end=0x12749)
    # The real owner also watches the native AM word producer/consumer stores.
    cpu.hook_add(UC_HOOK_MEM_WRITE,store,begin=0x45B70,end=0x45BFB)
    cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR)
    cpu.reg_write(arm.UC_ARM_REG_CPSR,0x92);cpu.reg_write(arm.UC_ARM_REG_SP,0x400053AC)
    cpu.reg_write(arm.UC_ARM_REG_CPSR,cpsr)
    def until(predicate):
        run.update(predicate=predicate,stopped=False)
        for _ in range(64):
            if controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR)&0x80:
                flags,pc=cpu.reg_read(arm.UC_ARM_REG_CPSR),cpu.reg_read(REGS[15])
                cpu.reg_write(arm.UC_ARM_REG_CPSR,(flags&~0x3F)|0x92)
                cpu.reg_write(arm.UC_ARM_REG_SPSR,flags);cpu.reg_write(arm.UC_ARM_REG_LR,pc+4)
                cpu.reg_write(REGS[15],0x40000D78)
            run['interrupted']=False;pc=cpu.reg_read(REGS[15]);flags=cpu.reg_read(arm.UC_ARM_REG_CPSR)
            cpu.emu_start(pc|(1 if flags&0x20 else 0),0,count=100000)
            if run['stopped']:return
            assert run['interrupted'],'unexpected isolated native boundary'
        pytest.fail('finite native resource99 fixture exhausted')
    progress=[]
    for event in range(1,8):
        f.clock=max(f.clock+1,f.owner.next_deadline());assert f.owner.advance()
        until(lambda event=event:f.owner._completed==event)
        progress.append((bytes(cpu.mem_read(0x12748,2)),bytes(cpu.mem_read(0x6B63C,2))))
    until(lambda:cpu.reg_read(REGS[15])==0x080D9FE8 and bytes(cpu.mem_read(0x45BB4,8))==
        (26).to_bytes(4,'little')+(25).to_bytes(4,'little'))
    assert len(pulses)==7 and progress==[(b'\x05\0',bytes((head,4)))for head in(0,1,2,3,4,4,4)]
    assert hits.count(0x080E9BAC)==hits.count(0x080F1090)==hits.count(0x080DCBB0)==7
    assert[r[3]for r in accesses if r[0]=='read'and r[1]==CONTROL]==[2]*6+[0]
    assert len([r for r in accesses if r[0]=='read'and r[1]in(0x80320010,0x58000004,0x58000008,0x5800000A,0x5800000C,CONTROL)])==42
    assert f.words[CONTROL]==3 and f.owner.snapshot()['native_state2_observed']is False
    assert all(s['issued_notifications']==7 for s in f.stops)
    assert all(s['issued_test_inputs']==2 for s in f.starts)
