"""Actual pre-store source; isolated publisher double is not runtime acceptance."""
from copy import deepcopy
import json,os,struct
from pathlib import Path
from types import SimpleNamespace
import pytest
from phoneemu.errors import Trap
from ot208.analog_shutdown_audio_ff import AnalogShutdownAudioFF,PORT,STORE_PC,FRAME_SP
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state


@pytest.fixture(scope='module')
def actual():
    fw,filename=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_AUDIO_FF_STATE')
    if not fw or not filename:pytest.skip('external firmware and genuine Feeling_Off pre-FF archive required')
    p=Path(filename);profile=OT208Profile(**json.loads(p.with_name('diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),p)
    assert(m.instruction_clock(),m.cpu.reg(15))==(210625048,STORE_PC)
    return m


@pytest.fixture
def f(actual):
    m=actual;c=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        cpsr=m.cpu.cpsr,tick=m.device_clock(),word=0,published=[],start=deepcopy(m.virtual_shutdown_audio_start.snapshot()),
        program=deepcopy(m.shutdown_audio_programming.snapshot()),analog=deepcopy(m.analog_audio_power_request.snapshot()),
        zero=deepcopy(m.analog_shutdown_queued_zero.snapshot()),afe=deepcopy(m.afe_pending_audio_start.snapshot()))
    def read(a,n):
        if 0x08000000<=a<a+n<=0x08400000:return c.image[a-0x08000000:a-0x08000000+n]
        b,i=(c.sram,a-0x40000000)if a>=0x40000000 else(c.low,a)
        return bytes(b[i:i+n])
    def record(*,request):
        # Explicit synthetic authority transport, used only for this isolated
        # output model proof. Real authority/Board/state integration is separate.
        c.published.append(deepcopy(request));c.word=0xFF
        c.analog.update(authored_configuration_word=0xFF,mcu_shutdown_audio_ff_requests=1,
            captured_shutdown_audio_ff=deepcopy(request),partial_control_word=dict(representative=31,known_mask=31,unknown_mask=0xFFE0))
    c.kwargs=dict(memory_read=read,registers=lambda n:c.regs[n],start_snapshot=lambda:c.start,
        programming_snapshot=lambda:c.program,analog_power_snapshot=lambda:c.analog,
        shutdown_zero_snapshot=lambda:c.zero,afe_start_snapshot=lambda:c.afe,authored_power_word=lambda:c.word,
        record_output=record,device_clock=lambda:c.tick)
    c.owner=AnalogShutdownAudioFF(c.image,**c.kwargs)
    return c


def store(f,**changes):return f.owner.write_override(**(dict(address=PORT,width=2,value=255,pc=STORE_PC,sp=FRAME_SP)|changes))


def test_intrinsic_off_does_not_inspect_or_publish(f):
    f.owner._read=lambda *args:pytest.fail('disabled owner inspected guest')
    assert not store(f)and not f.published


def test_actual_request_wait_and_queue_admit_one_mcu_output_only(f):
    f.owner.enabled=True
    old=deepcopy((f.start,f.program,f.zero,f.afe,f.analog))
    low,sram=bytes(f.low),bytes(f.sram)
    assert store(f)
    state=f.owner.snapshot();p=state['captured_request']['proof']
    assert p['program_serial']==13 and p['resource_id']==0x99
    assert p['native_register_queue_before'][:2]==[23,23]and p['native_register_queue_after'][:2]==[24,24]
    assert p['kernel_clock']==2851 and p['native_timer_entry']==0x2F548
    assert state['known_mask']==31 and state['unknown_mask']==0xFFE0 and f.word==0xFF
    assert(f.start,f.program,f.zero,f.afe)==old[:4]and(bytes(f.low),bytes(f.sram))==(low,sram)
    assert f.start['issued_test_inputs']==1 and f.start['native_sleep_return']is None
    f.owner.validate_state()
    assert not store(f)and len(f.published)==1


@pytest.mark.parametrize('bad',['width','value','pc','sp','regs','asset','flags','queue','timer','sleeping','current-task',
    'am','frame','code','old-analog','zero','request','commit','sleep','already-returned','reply','cursor','program','kernel','tick'])
def test_mixed_context_or_missing_native_provenance_never_publishes(f,bad):
    f.owner.enabled=True;changes={}
    if bad in('width','value','pc','sp'):changes[bad]=dict(width=4,value=0,pc=STORE_PC+2,sp=FRAME_SP+4)[bad]
    elif bad=='regs':f.regs[8]^=1
    elif bad in('asset','flags','queue','timer','sleeping','am','frame'):
        a=dict(asset=0x1C9EC,flags=0x45B74,queue=0x45B7C,timer=0x280AC+0x84,
            sleeping=0x280AC+0x18,am=0x45BAC,frame=FRAME_SP+0x10)[bad]
        if a>=0x40000000:f.sram[a-0x40000000]^=1
        else:f.low[a]^=1
    elif bad=='current-task':f.sram[0x6594]^=1
    elif bad=='code':
        a=STORE_PC-0x08000000;f.image=f.image[:a]+bytes([f.image[a]^1])+f.image[a+1:]
    elif bad=='old-analog':f.analog['partial_control_word']['known_mask']=0xFFFF
    elif bad=='zero':f.zero['mcu_shutdown_zero_requests']=0
    elif bad=='request':f.start['request']['resource_id']=0x98
    elif bad=='commit':f.start['native_request_commit']=None
    elif bad=='sleep':f.start['native_sleep_call']=None
    elif bad=='already-returned':f.start['native_sleep_return']={}
    elif bad=='reply':f.start['issued_start_replies']=1
    elif bad=='cursor':f.program['observed_absolute_writes']-=1
    elif bad=='program':f.program['shutdown_asset']['asset_address']=0x082929AC
    elif bad=='kernel':struct.pack_into('<I',f.sram,0x5ED8,2850)
    else:f.tick=f.start['native_sleep_call']['device_tick']
    if bad=='reply':assert not store(f,**changes)
    else:
        with pytest.raises(Trap):store(f,**changes)
    assert not f.published and f.owner.snapshot()['captured_request']is None


def test_unchanged_original_strh_executes_with_isolated_publication_double(f):
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM
    from unicorn import arm_const as arm
    rs=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(
        arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for r,v in zip(rs,f.regs):cpu.reg_write(r,v)
    f.owner=AnalogShutdownAudioFF(f.image,**(f.kwargs|dict(memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(rs[n]),enabled=True)))
    def write(cpu,offset,width,value,user):
        assert(offset,width,value)==(0x208,2,255)
        assert f.owner.write_override(PORT,width,value,pc=cpu.reg_read(rs[15]),sp=cpu.reg_read(rs[13]))
    cpu.mmio_map(0x80500000,0x10000,None,None,write,None)
    cpu.emu_start(STORE_PC|1,0,count=1)
    assert cpu.reg_read(rs[15])==STORE_PC+2 and len(f.published)==1
    assert bytes(cpu.mem_read(0,len(f.low)))==bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000,len(f.sram)))==bytes(f.sram)
    f.owner.validate_state()


def test_historical_zero_view_is_detached_and_requires_the_exact_later_publication(f):
    from ot208.analog_shutdown_audio_ff import retained_zero_view
    old=deepcopy(f.analog)
    assert retained_zero_view(f.analog,f.word,None)==(old,0)
    f.owner.enabled=True;assert store(f)
    receipt=f.owner.retained_zero_authority()
    assert retained_zero_view(f.analog,f.word,receipt)==(old,255)
    with pytest.raises(Trap):retained_zero_view(f.analog,f.word,None)
    changed=deepcopy(f.analog);changed['partial_control_word']['unknown_mask']=0
    with pytest.raises(Trap):retained_zero_view(changed,f.word,receipt)
    receipt['source_analog']['authored_configuration_word']=255
    with pytest.raises(Trap):retained_zero_view(f.analog,f.word,receipt)
    assert f.owner.retained_zero_authority()['source_analog']==old
    published=f.owner.snapshot();f.start['native_sleep_call']['kernel_clock']+=1
    assert f.owner.snapshot()==published
    f.owner.validate_state()


@pytest.mark.parametrize('bad',['queue','timer','kernel','cursor'])
def test_changed_saved_output_receipt_is_not_a_renewable_or_rebased_history(f,bad):
    f.owner.enabled=True;assert store(f)
    proof=f.owner._request['proof']
    if bad=='queue':proof['native_register_queue_after'][1]=23
    elif bad=='timer':proof['native_timer_entry']=0
    elif bad=='kernel':proof['kernel_clock']-=1
    else:proof['observed_write_count']-=1
    f.analog['captured_shutdown_audio_ff']=deepcopy(f.owner._request)
    with pytest.raises(ValueError):f.owner.validate_state()


@pytest.mark.parametrize('bad',[None,'source','kind','counter','queue','timer','bool','missing'])
def test_authority_publication_is_additive_typed_and_bound_to_real_delayed_zero(f,bad):
    from ot208.analog_shutdown_audio_ff import checked_publication
    old=deepcopy(f.analog);f.owner.enabled=True;assert store(f)
    request=deepcopy(f.owner._request)
    if bad=='source':request['proof']['source_analog_history_sha256']='0'*64
    elif bad=='kind':request['value']=0
    elif bad=='counter':request['proof']['native_register_queue_after'][0]=25
    elif bad=='queue':request['proof']['native_register_queue_before'][2]=0
    elif bad=='timer':request['proof']['native_timer_entry']=0
    elif bad=='bool':request['proof']['kernel_clock']=True
    elif bad=='missing':del request['proof']['programming_history_sha256']
    if bad is None:
        detached=checked_publication(old,0,request)
        assert detached==request and detached is not request
        detached['proof']['resource_id']=0
        assert request['proof']['resource_id']==0x99
    else:
        with pytest.raises(Trap):checked_publication(old,0,request)
