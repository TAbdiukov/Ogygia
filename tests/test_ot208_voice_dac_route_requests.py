"""Detached genuine route metadata; future13 fixtures explicitly synthetic."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.voice_dac_route_requests import VoiceDACRouteRequests,VAPDN,ROUTE_PC,PORT,STORE_PC,FRAME_SP
from ot208.analog_audio_power_request import AnalogAudioPowerRequest
from ot208.variant import load_unlocked
from phoneemu.errors import Trap

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


def unpack(value):
    if type(value)is dict and set(value)=={'$tuple'}:return tuple(unpack(v)for v in value['$tuple'])
    if type(value)is dict and set(value)=={'$dict'}:return {unpack(k):unpack(v)for k,v in value['$dict']}
    if type(value)is list:return [unpack(v)for v in value]
    return value


@pytest.fixture(scope='module')
def actual():
    fw,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_DAC_TEST_CONTEXT')
    if not fw or not root:pytest.skip('external image and detached normal-loader route metadata required')
    root=Path(root);p=json.loads((root/'proof.json').read_text())
    assert p['archive_sha256']=='68a2814deeaa341c30c03fdfcb3e977cc7c812929eb547e2ecd05dd973ff283e'
    assert sha256(Path(p['archive']).read_bytes()).hexdigest()==p['archive_sha256']
    assert p['execution']is False and p['context_sha256']==sha256((root/'context.json').read_bytes()).hexdigest()
    return load_unlocked(fw)[0].data,unpack(json.loads((root/'context.json').read_text())),


@pytest.fixture
def f(actual):
    image,data=actual;root=Path(os.environ['OT208_VOICE_DAC_TEST_CONTEXT'])
    f=SimpleNamespace(image=image,low=bytearray((root/'low-ram.bin').read_bytes()),sram=bytearray((root/'sram.bin').read_bytes()),
        regs=data['registers'][:],sources=deepcopy(data['source']),tick=data['tick'],backing=deepcopy(data['backing']),source_calls=0)
    def read(address,size):
        for base,buf in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(buf):return bytes(buf[address-base:address-base+size])
        pytest.fail('ordinary proof attempted functional MMIO')
    def sources():f.source_calls+=1;return deepcopy(f.sources)
    f.authority=AnalogAudioPowerRequest(image,f.backing,memory_read=read,registers=lambda n:f.regs[n],
        afe_start_snapshot=lambda:{},vbi_snapshot=lambda:{},enabled=True)
    # Exact typed data from the normal loader, only in a detached unit fixture.
    # No emulator is hydrated or stepped from these exported bookkeeping values.
    for name,value in data['authority'].items():setattr(f.authority,name,deepcopy(value))
    assert f.authority.snapshot()==data['analog']
    f.owner=VoiceDACRouteRequests(image,f.backing,memory_read=read,registers=lambda n:f.regs[n],
        source_snapshot=sources,analog_power_snapshot=f.authority.snapshot,
        record_analog_request=f.authority.record_voice_dac_route_request,device_clock=lambda:f.tick,enabled=True)
    return f


def route(f):return f.owner.write_override(VAPDN,2,0x24,pc=ROUTE_PC,sp=f.regs[13])


def test_actual_route_metadata_captures_only_native24_without_old_authority_or_inputs(f):
    old=deepcopy((f.authority.snapshot(),f.sources))
    assert route(f)is True and f.backing[VAPDN]==0x24
    assert f.owner.snapshot()['mcu_vapdn_requests']==1 and f.owner.snapshot()['mcu_analog_requests']==0
    assert (f.authority.snapshot(),f.sources)==old
    f.owner.validate_state()
    with pytest.raises(Trap):route(f)
    with pytest.raises(Trap,match='readback'):f.owner.read_override(VAPDN,2)


def test_original_native_route_strh_executes_in_isolation(f):
    """Original instruction; captured metadata clock is fixed, not runtime timing."""
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,0x60000033)
    for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(REGS[n]);writes=[]
    def store(uc,kind,address,width,value,user):
        writes.append((address,width,value,uc.reg_read(REGS[15])))
        assert f.owner.write_override(address,width,value,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]))
    cpu.hook_add(UC_HOOK_MEM_WRITE,store)
    cpu.emu_start(ROUTE_PC|1,0,count=1)
    assert writes==[(VAPDN,2,0x24,ROUTE_PC)]and f.owner._route is not None
    assert bytes(cpu.mem_read(0,len(f.low)))==f.low and bytes(cpu.mem_read(0x40000000,len(f.sram)))==f.sram


@pytest.mark.parametrize('address,value',[(0x5800041C,1),(VAPDN,0),(VAPDN,0x20),(PORT,0),(PORT,0xFF),(0x80500204,0x1240)])
def test_unrelated_traffic_never_builds_full_source_snapshots(f,address,value):
    f.owner._source=lambda:pytest.fail('unrelated traffic built a source snapshot')
    f.owner._regs=lambda n:pytest.fail('unrelated traffic read CPU registers')
    assert f.owner.write_override(address,2,value,pc=0)is False


def test_intrinsic_disabled_actor_does_not_inspect_interesting_native_output(f):
    f.owner.enabled=False;f.owner._source=lambda:pytest.fail('disabled actor inspected source')
    f.owner._regs=lambda n:pytest.fail('disabled actor inspected CPU')
    assert route(f)is False and f.owner._route is None


@pytest.mark.parametrize('kind',['width','pc','register','frame','queue','task','code','sleep','reply','program',
    'program-med','program-hash','stop','off','shutdown','voice','limiter','analog','analog-mask','old-vapdn','old-buffer'])
def test_synthetic_changed_native_route_source_cannot_create_a_receipt(f,kind):
    width,pc=2,ROUTE_PC
    if kind=='width':width=4
    elif kind=='pc':pc-=2
    elif kind=='register':f.regs[5]=0x20
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x1C]^=1
    elif kind=='queue':f.low[0x45B7C]^=1
    elif kind=='task':f.low[0x296E4+12]^=1
    elif kind=='code':f.image=f.image[:0x18425E]+bytes([f.image[0x18425E]^1])+f.image[0x18425F:]
    elif kind=='sleep':f.sources['tone']['native_sleep_call']=None
    elif kind=='reply':f.sources['tone']['start_reply']={}
    elif kind=='program':f.sources['program']['completed']=False
    elif kind=='program-med':f.sources['program']['med']['captured_accesses'][0]['value']=0x900
    elif kind=='program-hash':f.sources['program']['captured_notification']['proof']['request_sha256']='0'*64
    elif kind=='stop':f.sources['stop']['native_state2_observed']=False
    elif kind=='off':f.sources['off']['completed']=False
    elif kind=='shutdown':f.sources['shutdown']['low2_clear']['issued']=True
    elif kind=='voice':f.sources['voice']['captured_requests'][0]['value']=0
    elif kind=='limiter':f.sources['limiter']['unknown_mask']=0
    elif kind=='analog':f.authority.backing[PORT]=0x1C
    elif kind=='analog-mask':
        altered=f.authority.snapshot();altered['partial_control_word']['known_mask']=0xFFFF
        f.owner._analog=lambda:altered
    elif kind=='old-vapdn':f.backing[VAPDN]=0x20
    else:f.backing[0x80500204]=0x1120
    before=deepcopy(f.backing)
    with pytest.raises((Trap,ValueError)):
        f.owner.write_override(VAPDN,width,0x24,pc=pc,sp=f.regs[13])
    assert f.owner._route is None and f.owner._analog_request is None and f.backing==before


def synthetic_consumer13(f):
    """Unit contract only: predicted copier metadata, not native acceptance."""
    assert route(f)
    f.tick+=1
    f.regs[0:2]=[0x13,PORT];f.regs[3:7]=[FRAME_SP,0x45B24,0x45B64,0]
    f.regs[13:16]=[FRAME_SP,0x080D9785,STORE_PC]
    struct.pack_into('<I',f.low,0x45B80,23)
    start=FRAME_SP-0x40000000
    struct.pack_into('<6I',f.sram,start+16,PORT,0x13,0x45BAC,1,0x580002A4,0x080D9785)
    struct.pack_into('<I',f.sram,start+68,0x40003255)


def test_synthetic_consumer13_keeps_upper11_unknown_and_all_original_ledgers(f):
    synthetic_consumer13(f);before=deepcopy(f.authority.snapshot())
    assert f.owner.write_override(PORT,2,0x13,pc=STORE_PC,sp=FRAME_SP)
    after=f.authority.snapshot();record=f.owner._analog_request
    assert record==f.authority._voice_dac_route and record==after['captured_voice_dac_route_request']
    assert after['authored_configuration_word']==0x13
    assert after['partial_control_word']==dict(representative=0x13,known_mask=0x1F,unknown_mask=0xFFE0)
    for key,value in before.items():
        if key not in('authored_configuration_word','partial_control_word'):assert after[key]==value
    f.owner.validate_state()
    with pytest.raises(Trap):f.owner.read_override(PORT,2)


def test_synthetic_later_authority_metadata_and_output_view_preserve_historical_receipt(f):
    synthetic_consumer13(f);assert f.owner.write_override(PORT,2,0x13,pc=STORE_PC,sp=FRAME_SP)
    current=deepcopy(f.authority.snapshot());old=deepcopy(f.owner.snapshot())
    # Read-only future-view fixture: no guest store, extra input or acceptance.
    current.update(authored_configuration_word=0,diagnostic_extension={'later':True},
        partial_control_word=dict(representative=0,known_mask=0x1F,unknown_mask=0xFFE0))
    f.owner._analog=lambda:deepcopy(current)
    f.owner._read=lambda *args:pytest.fail('historical validation reread an expired native frame')
    f.owner.validate_state();assert f.owner.snapshot()==old
    current['partial_control_word']['known_mask']=0xFFFF
    with pytest.raises(ValueError):f.owner.validate_state()


@pytest.mark.parametrize('field',['_route','_analog_request'])
def test_synthetic_published_source_cannot_be_dropped(f,field):
    synthetic_consumer13(f);assert f.owner.write_override(PORT,2,0x13,pc=STORE_PC,sp=FRAME_SP)
    if field=='_route':f.owner._route=None
    else:f.owner._analog_request['proof']['route_request_sha256']='0'*64
    with pytest.raises(ValueError):f.owner.validate_state()
