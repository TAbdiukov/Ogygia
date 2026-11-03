"""Real final-zero consumer; explicitly labelled isolated virtual0 fixture."""
from copy import copy,deepcopy
import json,os
from pathlib import Path
from types import SimpleNamespace
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.shutdown_final_cleanup import VirtualShutdownFinalOffInput,OpaqueAFEFinalShutdownClear,retained_afe_view
from phoneemu.savestates import load_state
from phoneemu.errors import Trap

IDS=[getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13)]+[arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]


@pytest.fixture(scope='module')
def actual():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_FINAL_READ_STATE')
    if not fw or not path:pytest.skip('external image and actual post-final-zero pre-read state required')
    p=Path(path);d=json.loads(p.with_name('diagnostic.json').read_text())
    m=load_state(OT208Machine(fw,OT208Profile(**d['settings'])),p)
    assert m.cpu.reg(15)==0x080D8EE8 and m.instruction_clock()==217028203
    assert not m.virtual_shutdown_final_off.enabled and m.virtual_shutdown_final_off._input is None
    return m


@pytest.fixture
def f(actual):
    m=actual;cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    for base,data in((0,low),(0x40000000,sram),(0x08000000,m.firmware.data)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,data)
    for a in(0x80000000,0x80400000,0x80500000):cpu.mem_map(a,0x1000)
    cpu.reg_write(arm.UC_ARM_REG_CPSR,m.cpu.cpsr)
    for n in range(16):cpu.reg_write(IDS[n],m.cpu.reg(n))
    backing=dict(m.board.config);power=copy(m.board.power_gates)
    for k,v in vars(power).copy().items():
        if not callable(v):setattr(power,k,deepcopy(v))
    afe_state=deepcopy(m.afe_pending_audio_start.snapshot());program_state=deepcopy(m.shutdown_audio_programming.snapshot())
    def afe():return afe_state|dict(shared_operation_bus_word=backing[0x80400020])
    clear_ref=[]
    def program():
        result=deepcopy(program_state)
        result['med']['shared_pending_operation_word']=(1 if clear_ref and clear_ref[0]._completed else backing[0x80400020])
        return result
    zero=deepcopy(m.analog_shutdown_final_zero.snapshot());analog=deepcopy(m.analog_audio_power_request.snapshot())
    args=dict(memory_read=cpu.mem_read,registers=lambda n:cpu.reg_read(IDS[n]),
        final_zero_snapshot=lambda:zero,zero_registers=lambda:m.analog_shutdown_final_zero._entry,
        stop_snapshot=m.virtual_shutdown_wt_stop.snapshot,off_snapshot=m.opaque_shutdown_audio_off_cycle.snapshot,
        low2_snapshot=m.opaque_shutdown_analog_low2.snapshot,operation_snapshot=program,
        analog_power_snapshot=lambda:analog,authored_power_word=lambda:backing[0x80500208],
        afe_start_snapshot=afe,power_snapshot=power.snapshot,device_clock=lambda:m.device_clock())
    test=VirtualShutdownFinalOffInput(m.firmware.data,enabled=True,**args)
    clear=OpaqueAFEFinalShutdownClear(m.firmware.data,backing,memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(IDS[n]),virtual_off_snapshot=test.snapshot,
        latest_operation_snapshot=program,analog_power_snapshot=lambda:analog,afe_start_snapshot=afe,enabled=True)
    clear_ref.append(clear)
    return SimpleNamespace(cpu=cpu,backing=backing,power=power,test=test,clear=clear,args=args,
        zero=zero,analog=analog,low=low,sram=sram,image=m.firmware.data,program_state=program_state)


def run(f):
    reads=[];writes=[]
    def code(cpu,pc,n,user):
        if f.clear.sequence_pending:
            f.clear.observe_instruction(pc,r0=cpu.reg_read(IDS[0]),r1=cpu.reg_read(IDS[1]),r2=cpu.reg_read(IDS[2]),
                cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR),sp=cpu.reg_read(IDS[13]))
            if f.clear.snapshot()['completed']:cpu.emu_stop()
    def read(cpu,access,a,n,v,user):
        pc,sp=cpu.reg_read(IDS[15]),cpu.reg_read(IDS[13])
        if a==0x80500208:value=f.test.read_override(a,n,pc=pc,sp=sp,r2=cpu.reg_read(IDS[2]))
        elif a==0x80400020:value=f.clear.read_override(a,n,pc=pc,sp=sp,r2=cpu.reg_read(IDS[2]))
        else:pytest.fail('unproved device read')
        assert value is not None;reads.append((a,n,value,pc));cpu.mem_write(a,value.to_bytes(n,'little'))
    def write(cpu,access,a,n,v,user):
        pc,sp=cpu.reg_read(IDS[15]),cpu.reg_read(IDS[13]);writes.append((a,n,v,pc))
        if a==0x80000318:
            assert f.test.preflight_native_power_output(a,n,v,pc=pc,sp=sp)
            assert f.power.write_override(a,n,v,pc=pc)
            f.test.observe_native_power_output(a,n,v,pc=pc,sp=sp)
        elif a==0x80400020:
            assert f.clear.write_override(a,n,v,pc=pc,sp=sp);f.clear.observe_guest_write(a,n,v,pc=pc)
        else:f.clear.observe_guest_write(a,n,v,pc=pc)
    hooks=[f.cpu.hook_add(UC_HOOK_CODE,code),f.cpu.hook_add(UC_HOOK_MEM_WRITE,write)]
    for a in(0x80400020,0x80500208):hooks.append(f.cpu.hook_add(UC_HOOK_MEM_READ,read,begin=a,end=a+1))
    try:f.cpu.emu_start(0x080D8EE9,0,count=50)
    finally:
        for h in hooks:f.cpu.hook_del(h)
    return reads,writes


def test_isolated_deliberate_final_test0_executes_native_w1s_and_unknown_preserving_bit0_clear(f):
    """Explicit virtual fixture; the real archived phone still selected strict."""
    before=deepcopy((f.zero,f.analog))
    reads,writes=run(f)
    assert reads==[(0x80500208,2,0,0x080D8EE8),(0x80400020,2,1,0x080D8EF8)]
    assert writes==[(0x80000318,2,0x1000,0x080D8EF2),(0x80400020,2,0,0x080D8EFE),(0x45B78,1,0,0x080D8F00)]
    assert f.cpu.reg_read(IDS[15])==0x080D978A and f.clear.snapshot()['completed']
    assert f.test.snapshot()['issued_test_inputs']==1 and f.backing[0x80400020]==0
    expected=bytearray(f.low);expected[0x45B78]=0
    assert bytes(f.cpu.mem_read(0,len(expected)))==expected
    assert bytes(f.cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    assert (f.zero,f.analog)==before
    assert f.clear.snapshot()['operation_partial_word']==dict(representative=0,known_mask=1,unknown_mask=0xFFFE)
    f.test.validate_state();f.clear.validate_state()
    receipt=f.clear.retirement_receipt()
    past,word=retained_afe_view(f.args['afe_start_snapshot'](),0,receipt)
    assert past['shared_operation_bus_word']==word==1


def test_default_strict_and_unissued_final_zero_cannot_supply_test0(f):
    test=VirtualShutdownFinalOffInput(f.image,**f.args)
    assert test.read_override(0x80500208,2,pc=0x080D8EE8,sp=0x40005C14)is None
    f.zero['mcu_final_zero_requests']=0
    assert f.test.read_override(0x80500208,2,pc=0x080D8EE8,sp=0x40005C14)is None


@pytest.mark.parametrize('bad',['width','pc','before','after','time','source'])
def test_accepted_input_and_power_records_cannot_be_rewritten(f,bad):
    run(f)
    if bad=='source':f.zero['captured_request']['proof']['device_tick']+=1
    else:
        field={'width':'width','pc':'pc','before':'before_power_sha256',
            'after':'after_power_sha256','time':'device_tick'}[bad]
        f.test._power_output[field]=0 if bad!='after' and bad!='before' else '0'*64
    with pytest.raises(ValueError):f.test.validate_state()


def test_completed_leaf_retains_original_program_while_passive_write_cursor_advances(f):
    """Constructed host metadata progression, without issuing any device input."""
    run(f)
    original=deepcopy((f.test._sources,f.clear._source_afe,f.test.snapshot(),f.clear.snapshot()))
    f.program_state['observed_absolute_writes']+=3843
    f.test.validate_state();f.clear.validate_state()
    assert f.clear.retirement_receipt()['source_afe']['shared_operation_bus_word']==1
    assert original==(f.test._sources,f.clear._source_afe,f.test.snapshot(),f.clear.snapshot())


@pytest.mark.parametrize('bad',['rollback','boolean','request'])
def test_passive_cursor_progression_cannot_rebase_or_replace_the_completed_program(f,bad):
    run(f)
    if bad=='request':f.program_state['phase']='unissued'
    else:f.program_state['observed_absolute_writes']=False if bad=='boolean'else 0
    with pytest.raises((ValueError,Trap)):f.test.validate_state()
    with pytest.raises((ValueError,Trap)):f.clear.validate_state()


def test_all_32768_compatible_afe_words_echo_unknown_lanes_and_converge_in_native_code(f):
    """Mathematical alternate words; not replayed live peripheral responses."""
    def first_read(cpu,access,a,n,v,user):
        value=f.test.read_override(a,n,pc=cpu.reg_read(IDS[15]),sp=cpu.reg_read(IDS[13]),r2=cpu.reg_read(IDS[2]))
        assert value==0;cpu.mem_write(a,b'\0\0')
    def power(cpu,access,a,n,v,user):
        assert a==0x80000318
        pc,sp=cpu.reg_read(IDS[15]),cpu.reg_read(IDS[13])
        assert f.test.preflight_native_power_output(a,n,v,pc=pc,sp=sp)
        assert f.power.write_override(a,n,v,pc=pc)
        f.test.observe_native_power_output(a,n,v,pc=pc,sp=sp)
    def at_read(cpu,pc,n,user):cpu.emu_stop()
    hooks=[f.cpu.hook_add(UC_HOOK_MEM_READ,first_read,begin=0x80500208,end=0x80500209),
        f.cpu.hook_add(UC_HOOK_MEM_WRITE,power),f.cpu.hook_add(UC_HOOK_CODE,at_read,begin=0x080D8EF8,end=0x080D8EF8)]
    try:f.cpu.emu_start(0x080D8EE9,0,count=15)
    finally:
        for h in hooks:f.cpu.hook_del(h)
    assert f.cpu.reg_read(IDS[15])==0x080D8EF8
    context=f.cpu.context_save();stores=[]
    def store(cpu,access,a,n,v,user):stores.append((a,n,v))
    def end(cpu,pc,n,user):cpu.emu_stop()
    hooks=[f.cpu.hook_add(UC_HOOK_MEM_WRITE,store),f.cpu.hook_add(UC_HOOK_CODE,end,begin=0x080D978A,end=0x080D978A)]
    golden=None
    try:
        for word in range(1,0x10000,2):
            f.cpu.context_restore(context);f.cpu.mem_write(0x45B78,b'\1')
            f.cpu.mem_write(0x80400020,word.to_bytes(2,'little'));stores.clear()
            f.cpu.emu_start(0x080D8EF9,0,count=20)
            assert stores==[(0x80400020,2,word&0xFFFE),(0x45B78,1,0)]
            current=tuple(f.cpu.reg_read(r)for r in IDS)+(f.cpu.reg_read(arm.UC_ARM_REG_CPSR),)
            if golden is None:golden=current
            assert current==golden and current[15]==0x080D978A
    finally:
        for h in hooks:f.cpu.hook_del(h)


@pytest.mark.parametrize('bad',['width','pc','sp','frame','queue','zero','low-authority'])
def test_unproved_final_consumer_never_issues_a_reply(f,bad):
    args=dict(address=0x80500208,width=2,pc=0x080D8EE8,sp=0x40005C14)
    if bad=='width':args['width']=4
    elif bad=='pc':args['pc']+=2
    elif bad=='sp':args['sp']+=4
    elif bad in('frame','queue'):
        a=0x40005C14+0x44 if bad=='frame'else 0x45B80;f.cpu.mem_write(a,bytes([f.cpu.mem_read(a,1)[0]^1]))
    elif bad=='zero':f.zero['captured_request']['proof']['stop_request_sha256']='0'*64
    else:f.analog['partial_control_word']['known_mask']=0xFFFF
    with pytest.raises(Trap):f.test.read_override(**args)
    assert f.test.snapshot()['issued_test_inputs']==0
