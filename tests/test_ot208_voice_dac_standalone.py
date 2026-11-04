"""Actual standalone24 metadata; no fabricated MIDI or queued13 consumer."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.voice_dac_route_requests import VoiceDACRouteRequests,VAPDN,ROUTE_PC,PORT,STORE_PC
from ot208.voice_dac_standalone import TAG,KEY
from ot208.virtual_wt_stop_service import _digest
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_STANDALONE_VOICE_DAC_RUN')
    if not fw or not run:pytest.skip('external firmware and genuine standalone24 pre-store state required')
    run=Path(run);path=run/'pre-standalone-vapdn24.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='9831c180dc3c0779b87fb3aad5bec94575d6e72bbc50ce544f56f30d72700853'
    p=json.loads((run/'proof.json').read_text());assert p['error']is None and p['source_changes']==[]and p['new_contacts']is False
    profile=OT208Profile(**json.loads((run/'pre-standalone-vapdn24-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path)
    assert m.cpu.reg(15)==ROUTE_PC and m.instruction_clock()==209819801
    return m


@pytest.fixture
def f(actual):
    m=actual
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        flags=m.cpu.cpsr,backing=deepcopy(m.analog_audio_power_request.backing),
        sources=dict(voice=m.voice_afe_requests.snapshot(),limiter=m.opaque_voice_limiter_bit0.snapshot()),
        analog=m.analog_audio_power_request.snapshot(),tick=m.device_clock(),calls=0)
    def read(address,size):
        for base,buf in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(buf):return bytes(buf[address-base:address-base+size])
        pytest.fail('standalone source attempted functional MMIO')
    def source():f.calls+=1;return deepcopy(f.sources)
    f.owner=VoiceDACRouteRequests(f.image,f.backing,memory_read=read,registers=lambda n:f.regs[n],
        source_snapshot=source,analog_power_snapshot=lambda:deepcopy(f.analog),
        record_analog_request=lambda **k:pytest.fail('first24 attempted queued13 publication'),
        device_clock=lambda:f.tick,enabled=True)
    return f


def route(f):return f.owner.write_override(VAPDN,2,0x24,pc=ROUTE_PC,sp=f.regs[13])


def test_actual_standalone24_retains_only_voice_limiter_and_native_output(f):
    old=deepcopy((f.sources,f.analog));assert route(f)
    p=f.owner._route['proof'];assert p[KEY]['tag']==TAG
    assert not any(k in p for k in('tone_request_sha256','stop_request_sha256','native_sleep_call_sha256'))
    assert p['register_queue'][:2]==(6,5)and p['am_queue'][:4]==(0x12,0,4,4)
    assert f.owner._analog_request is None and f.backing[VAPDN]==0x24 and f.backing[PORT]==0xFF
    assert (f.sources,f.analog)==old;f.owner.validate_state()
    with pytest.raises(Trap,match='readback'):f.owner.read_override(VAPDN,2)


def test_original_standalone24_strh_is_executed_without_any_ram_write(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,buf in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000))):
        cpu.mem_map(base,len(buf));cpu.mem_write(base,bytes(buf))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
    for reg,v in zip(REGS,f.regs):cpu.reg_write(reg,v)
    f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(REGS[n]);writes=[]
    def write(uc,k,a,w,v,u):
        writes.append((a,w,v,uc.reg_read(REGS[15])))
        assert f.owner.write_override(a,w,v,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]))
    cpu.hook_add(UC_HOOK_MEM_WRITE,write);cpu.emu_start(ROUTE_PC|1,0,count=1)
    assert writes==[(VAPDN,2,0x24,ROUTE_PC)]and f.owner._route is not None
    assert cpu.mem_read(0,len(f.low))==f.low and cpu.mem_read(0x40000000,len(f.sram))==f.sram


@pytest.mark.parametrize('kind',['width','pc','reg','frame','task','queue','am','flags','code','voice',
    'voice-type','limiter','limiter-unknown','limiter-frame','issued-stop','source-keys','analog','mask','vapdn','buffer','age'])
def test_synthetic_changed_standalone_source_never_mutates_shared_word(f,kind):
    width,pc=2,ROUTE_PC
    if kind=='width':width=4
    elif kind=='pc':pc-=2
    elif kind=='reg':f.regs[5]=0x20
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+28]^=1
    elif kind=='task':f.low[int.from_bytes(f.sram[0x6594:0x6598],'little')+12]^=1
    elif kind=='queue':f.low[0x45B7C]^=1
    elif kind=='am':f.low[0x45BAC]=0x10
    elif kind=='flags':f.low[0x45B74]=1
    elif kind=='code':f.owner._image=f.image[:0x18425E]+bytes([f.image[0x18425E]^1])+f.image[0x18425F:]
    elif kind=='voice':f.sources['voice']['captured_requests'][0]['value']=0
    elif kind=='voice-type':f.sources['voice']['mcu_voice_requests']=True
    elif kind=='limiter':f.sources['limiter']['completed']=False
    elif kind=='limiter-unknown':f.sources['limiter']['unknown_mask']=0
    elif kind=='limiter-frame':f.sources['limiter']['captured_source']['frame_sha256']='0'*64
    elif kind=='issued-stop':
        p=f.sources['limiter']['captured_source'][KEY]
        p['unissued_stop_source']['request']={};p['evidence_sha256']=_digest({k:v for k,v in p.items()if k!='evidence_sha256'})
    elif kind=='source-keys':f.sources['stop']={}
    elif kind=='analog':f.analog['authored_configuration_word']=0x1C
    elif kind=='mask':f.analog['partial_control_word']['known_mask']=0xFFFF
    elif kind=='vapdn':f.backing[VAPDN]=0x20
    elif kind=='buffer':f.backing[0x80500204]=0x1120
    else:f.tick=f.sources['voice']['captured_requests'][0]['device_tick']
    before=deepcopy(f.backing)
    with pytest.raises((Trap,ValueError)):f.owner.write_override(VAPDN,width,0x24,pc=pc,sp=f.regs[13])
    assert f.backing==before and f.owner._route is None and f.owner._analog_request is None


def test_standalone13_is_not_enabled_by_a_predicted_consumer(f):
    assert route(f);old=deepcopy(f.owner.snapshot()),deepcopy(f.backing)
    f.regs[15]=STORE_PC
    with pytest.raises(Trap,match='observed native consumer'):
        f.owner.write_override(PORT,2,0x13,pc=STORE_PC)
    assert (f.owner.snapshot(),f.backing)==old


def test_retained_route_uses_owned_sources_without_rereading_dead_frames(f):
    assert route(f);before=f.owner.snapshot()
    f.owner._read=lambda *a:pytest.fail('historical standalone24 reread an expired frame')
    f.owner.validate_state();assert f.owner.snapshot()==before


@pytest.mark.parametrize('kind',['identity','source','authority','frame','age','extra-parent'])
def test_retained_source_or_receipt_corruption_is_rejected(f,kind):
    assert route(f);p=f.owner._route['proof']
    if kind=='identity':p[KEY]['limiter_source_sha256']='0'*64
    elif kind=='source':f.sources['limiter']['published']=False
    elif kind=='authority':f.analog['partial_control_word']['unknown_mask']=0
    elif kind=='frame':p['native_frame']=tuple(0 if n==7 else v for n,v in enumerate(p['native_frame']))
    elif kind=='age':p['device_tick']=f.tick+1
    else:p['tone_request_sha256']='0'*64
    with pytest.raises(ValueError):f.owner.validate_state()


def test_unrelated_traffic_uses_no_snapshot_or_cpu_query(f):
    f.owner._source=lambda:pytest.fail('unrelated traffic queried a full source')
    f.owner._regs=lambda n:pytest.fail('unrelated traffic queried CPU')
    assert f.owner.write_override(PORT,2,0xFF,pc=0)is False
