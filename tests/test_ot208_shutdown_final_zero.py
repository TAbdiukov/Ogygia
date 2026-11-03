"""Actual pre-store bytes plus a labelled isolated authority publisher fixture."""
from copy import deepcopy
import json,os,struct
from pathlib import Path
from types import SimpleNamespace
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm
from ot208.variant import load_unlocked
from ot208.shutdown_final_zero import AnalogShutdownFinalZero,checked_publication,retained_low2_view,PORT,STORE_PC,FRAME_SP
from phoneemu.errors import Trap

IDS=[getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13)]+[arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]


@pytest.fixture(scope='module')
def actual():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_FINAL_ZERO_STATE')
    if not fw or not path:pytest.skip('external image and genuine resource99 final-zero pre-store capture required')
    p=Path(path);d=json.loads(p.with_name('diagnostic.json').read_text())
    assert d['registers']['registers'][15]==STORE_PC and d['instruction_admissions']==217028190
    return SimpleNamespace(d=d,image=load_unlocked(fw)[0].data,
        low=(p.parent/'low-ram.bin').read_bytes(),sram=(p.parent/'sram.bin').read_bytes())


@pytest.fixture
def f(actual):
    a=actual;cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,a.low),(0x08000000,a.image),(0x40000000,a.sram)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,data)
    cpu.mem_map(0x80500000,0x1000);cpu.reg_write(arm.UC_ARM_REG_CPSR,a.d['registers']['cpsr'])
    for n,v in enumerate(a.d['registers']['registers']):cpu.reg_write(IDS[n],v)
    d=deepcopy(a.d)
    # Explicit isolated publisher double: it tests the output contract only.
    # The production authority field and complete Machine integration follow
    # the separate state-schema change; no runtime history is fabricated here.
    p=SimpleNamespace(state=d['analog_audio_power_request'],word=d['analog_audio_power_request']['authored_configuration_word'],calls=[])
    def publish(*,request):
        record=checked_publication(p.state,p.word,request);p.calls.append(record);p.word=0
        p.state.update(authored_configuration_word=0,mcu_shutdown_audio_final_zero_requests=1,
            captured_shutdown_audio_final_zero=record,partial_control_word=dict(representative=0,known_mask=31,unknown_mask=0xFFE0))
    queue=struct.pack('<10I',24,24,PORT,0,PORT,255,PORT,0,PORT,255)
    args=dict(memory_read=cpu.mem_read,registers=lambda n:cpu.reg_read(IDS[n]),
        stop_snapshot=lambda:d['virtual_shutdown_wt_stop'],off_snapshot=lambda:d['opaque_shutdown_audio_off_cycle'],
        low2_snapshot=lambda:d['opaque_shutdown_analog_low2'],analog_power_snapshot=lambda:deepcopy(p.state),
        afe_start_snapshot=lambda:d['afe_pending_audio_start'],stop_register_queue=lambda:queue,
        authored_power_word=lambda:p.word,record_output=publish,device_clock=lambda:d['device_clock_ticks'])
    return SimpleNamespace(cpu=cpu,pub=p,d=d,args=args,image=a.image,low=a.low,sram=a.sram,
        owner=AnalogShutdownFinalZero(a.image,enabled=True,**args))


def output(f,**overrides):
    return f.owner.write_override(**(dict(address=PORT,width=2,value=0,pc=STORE_PC,sp=FRAME_SP)|overrides))


def test_original_native_h16_store_publishes_one_zero_only_without_ram_or_input_changes(f):
    old=deepcopy((f.d['virtual_shutdown_wt_stop'],f.d['virtual_shutdown_audio_start'],f.d['analog_shutdown_audio_ff']))
    writes=[]
    def store(cpu,access,a,n,v,user):
        writes.append((a,n,v,cpu.reg_read(IDS[15])))
        assert output(f,address=a,width=n,value=v,pc=cpu.reg_read(IDS[15]),sp=cpu.reg_read(IDS[13]))
    h=f.cpu.hook_add(UC_HOOK_MEM_WRITE,store,begin=PORT,end=PORT+1)
    try:f.cpu.emu_start(STORE_PC|1,0,count=1)
    finally:f.cpu.hook_del(h)
    assert writes==[(PORT,2,0,STORE_PC)]and len(f.pub.calls)==1
    assert f.cpu.reg_read(IDS[15])==STORE_PC+2
    assert bytes(f.cpu.mem_read(0,len(f.low)))==f.low
    assert bytes(f.cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    assert bytes(f.cpu.mem_read(0x08000000,len(f.image)))==f.image
    assert (f.d['virtual_shutdown_wt_stop'],f.d['virtual_shutdown_audio_start'],f.d['analog_shutdown_audio_ff'])==old
    assert f.pub.state['partial_control_word']==dict(representative=0,known_mask=31,unknown_mask=0xFFE0)
    assert f.owner.read_override(PORT,2,pc=0x080D8EE8)is None
    f.owner.validate_state()
    assert not output(f)and len(f.pub.calls)==1


def test_default_disabled_and_early_unrelated_paths_never_query_or_publish(f):
    def forbidden(*a,**k):pytest.fail('disabled owner queried runtime')
    disabled=AnalogShutdownFinalZero(f.image,**{k:forbidden for k in f.args})
    assert not disabled.write_override(PORT,2,0,pc=STORE_PC,sp=FRAME_SP)
    assert disabled.read_override(PORT,2,pc=0x080D8EE8)is None
    assert not output(f,address=0x80500200)


@pytest.mark.parametrize('bad',['width','pc','sp','value','reg','flags','caller','code','queue','word','low2','stop'])
def test_unproved_context_or_source_never_changes_authority(f,bad):
    args={};ready=False
    if bad=='width':args['width']=4
    elif bad=='pc':args['pc']=STORE_PC+2
    elif bad=='sp':args['sp']=FRAME_SP+4
    elif bad=='value':args['value']=255
    elif bad=='reg':f.cpu.reg_write(IDS[0],1)
    elif bad in('flags','caller','code','queue'):
        a={'flags':0x96A3D,'caller':FRAME_SP+0x44,'code':0x080D8E20,'queue':0x45B80}[bad]
        f.cpu.mem_write(a,bytes([f.cpu.mem_read(a,1)[0]^1]))
    elif bad=='word':f.pub.word=31
    elif bad=='low2':f.d['opaque_shutdown_analog_low2']['completed']=False;ready=True
    else:f.d['virtual_shutdown_wt_stop']['native_state2_observed']=False;ready=True
    before=deepcopy(f.pub.state)
    if ready:assert not output(f,**args)
    else:
        with pytest.raises(Trap):output(f,**args)
    assert f.pub.state==before and f.pub.calls==[]


def test_historical_partial_view_requires_exact_later_publication_and_is_detached(f):
    source=deepcopy(f.pub.state);assert output(f)
    receipt=f.owner.historical_low2_authority()
    old,word=retained_low2_view(f.pub.state,0,receipt)
    assert old==source and word==28
    old['authored_configuration_word']=0
    assert f.owner._sources['analog']==source
    with pytest.raises(Trap):retained_low2_view(f.pub.state,28,receipt)
    malformed=deepcopy(receipt);malformed['captured_output']['proof']['source_analog_sha256']='0'*64
    with pytest.raises(Trap):retained_low2_view(f.pub.state,0,malformed)
