"""Second observed CPU output after Bias3; no ADC or analog input credit."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.headset_route_analog_ff_request import FOLLOWUP_QUEUE
from tests.test_ot208_headset_route_analog_ff import (
    image, transport_fixture, f, refresh, refresh_write, ff, write, PORT, STORE_PC, FRAME_SP)


@pytest.fixture
def followup(ff):
    g = ff
    assert write(g)
    g.b.tick = g.tick + 1; g.b.regs[5] = 0; g.b.t.ram[0x45B2D] = 0
    assert refresh_write(g.b, value=0)
    g.tick = g.b.tick + 1
    g.b.t.ram[0x45B7C:0x45BA4] = struct.pack('<10I', *FOLLOWUP_QUEUE)
    g.b.t.ram[0x29490+0x0C:0x29490+0x18] = b'KSATMMI\0MMI '
    old = g.read
    g.read = lambda a,n: (0x29490).to_bytes(4,'little') if (a,n)==(0x40006594,4) else old(a,n)
    g.regs[8:13] = [1,42,0x40007130,0x2948C,0x080D9651]
    return g


def test_followup_is_separate_and_keeps_first_snapshot_keys_exact(followup):
    g = followup; first = deepcopy(g.owner._request); old = g.owner.snapshot()
    other = deepcopy((g.analog,g.backing,g.b.owner.snapshot(),g.b.t.owner.snapshot(),bytes(g.b.t.ram)))
    assert write(g)
    assert g.owner._request == first and g.owner._followup_request is not None
    assert (g.analog,g.backing,g.b.owner.snapshot(),g.b.t.owner.snapshot(),bytes(g.b.t.ram)) == other
    view = g.owner.snapshot()
    assert set(view)-set(old) == {'mcu_followup_ff_requests','captured_followup_request'}
    assert {k:view[k] for k in old} == old
    assert view['mcu_ff_requests'] == view['mcu_followup_ff_requests'] == 1
    assert g.owner._followup_request['proof']['native_register_queue'] == FOLLOWUP_QUEUE
    assert 'adc' not in g.owner._followup_request['proof'] and 'bias' not in g.owner._followup_request['proof']
    g.owner.validate_state()
    with pytest.raises(Trap,match='already captured'): write(g)
    with pytest.raises(Trap,match='readback'): g.owner.read_override(PORT,2)


@pytest.mark.parametrize('bad',['width','width-bool','value','pc','sp','r0','r1','r4',
    'queue','queue-slot','am','flag','frame','task','tag','termination','code','bias',
    'bias-count','missing-clear','headset','changed-plug','analog','mask','unknown','clock','first'])
def test_followup_admission_requires_its_actual_sources_atomically(followup,bad):
    g = followup; args = {}
    if bad=='width': args['width']=4
    elif bad=='width-bool': args['width']=True
    elif bad=='value': args['value']=0
    elif bad=='pc': args['pc']=STORE_PC+2
    elif bad=='sp': args['sp']=FRAME_SP+4
    elif bad in ('r0','r1','r4'): g.regs[int(bad[1:])]^=1
    elif bad=='queue': g.b.t.ram[0x45B7C]=4
    elif bad=='queue-slot': g.b.t.ram[0x45B98]^=1
    elif bad=='am': g.b.t.ram[0x45BB4]=4
    elif bad=='flag': g.b.t.ram[0x45B74]=1
    elif bad=='frame': g.frame=bytes(0x48)
    elif bad=='task': g.b.t.ram[0x29490+0x10]=0
    elif bad=='tag': g.b.t.ram[0x29490+0x0C]^=1
    elif bad=='termination': g.b.t.ram[0x29490+0x13]=1
    elif bad=='code': g.read=lambda a,n:bytes(n)
    elif bad=='bias': g.bias=lambda:dict(enabled=True,mcu_bias_requests=3,captured_requests=[])
    elif bad=='bias-count':
        source=g.bias();source['mcu_bias_requests']=2;g.bias=lambda:deepcopy(source)
    elif bad=='missing-clear': g.b.owner._requests.pop();g.b.backing[0x8050010C]=0x20
    elif bad=='headset': g.headset=lambda:None
    elif bad=='changed-plug': g.b.t.owner.set_connected(False)
    elif bad=='analog': g.analog['authored_configuration_word']=0
    elif bad=='mask': g.analog['partial_control_word']['known_mask']=0xFFFF
    elif bad=='unknown': g.analog['partial_control_word']['unknown_mask']=0
    elif bad=='clock': g.tick=g.b.owner._requests[2]['device_tick']
    else: g.owner._request['proof']['native_code_sha256'][0]='0'*64
    before=g.owner.snapshot(),deepcopy(g.analog),dict(g.backing)
    with pytest.raises(Trap): write(g,**args)
    assert (g.owner.snapshot(),g.analog,g.backing)==before


@pytest.mark.parametrize('bad',['queue','frame','context','code','parent','clear','prefix',
    'headset','source','mask','unknown','extra','clock','current-clear'])
def test_retained_followup_has_closed_scalar_source_joins(followup,bad):
    g=followup;assert write(g);p=g.owner._followup_request['proof']
    if bad=='queue':p['native_register_queue']=(4,4)
    elif bad=='frame':p['native_frame']=()
    elif bad=='context':p['current_tcb']+=4
    elif bad=='code':p['native_code_sha256'][0]='0'*64
    elif bad=='parent':p['parent_request_sha256']='0'*64
    elif bad=='clear':p['bias_clear_sha256']='0'*64
    elif bad=='prefix':p['bias_prefix_sha256']='0'*64
    elif bad=='headset':p['headset_prefix_sha256']='0'*64
    elif bad=='source':p['predecessor_history_sha256']='0'*64
    elif bad=='mask':p['known_mask']=0xFFFF
    elif bad=='unknown':p['unknown_mask']=0
    elif bad=='extra':p['physical_power_ready']=True
    elif bad=='clock':p['device_tick']=g.b.owner._requests[2]['device_tick']
    else:g.b.owner._requests[2]['parent_request_sha256']='0'*64
    with pytest.raises(ValueError):g.owner.validate_state()


def test_followup_retains_raw_task_padding_and_ignores_expired_live_frame(followup):
    g=followup
    g.b.t.ram[0x29490+0x14:0x29490+0x18]=b'\xFF\x81\x00\x7F'
    assert write(g)
    before=g.owner.snapshot();view=g.owner.snapshot()
    view['captured_followup_request']['proof']['analog'].clear()
    g.frame=bytes(0x48);g.read=lambda a,n:bytes(n)
    g.analog['authored_configuration_word']=0;g.analog['partial_control_word']['representative']=0
    g.b.t.owner.set_connected(False)
    g.owner.validate_state()
    assert g.owner.snapshot()==before
    raw=b''.join(v.to_bytes(4,'little')for v in g.owner._followup_request['proof']['native_task_header'])
    assert raw==b'KSATMMI\0\xFF\x81\x00\x7F'


def test_no_original_receipt_cannot_import_a_followup(ff):
    ff.owner._followup_request={}
    with pytest.raises(ValueError):ff.owner.validate_state()


def test_original_followup_strh_executes_one_ff_and_no_authority_change(followup):
    g=followup;uc=Uc(UC_ARCH_ARM,UC_MODE_ARM);uc.mem_map(0x080D8000,0x1000)
    uc.mem_write(0x080D8000,g.b.image[0xD8000:0xD9000]);uc.mem_map(0x80500000,0x1000)
    ids=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)
    uc.reg_write(arm.UC_ARM_REG_CPSR,0x33)
    for ident,value in zip(ids,g.regs):uc.reg_write(ident,value)
    g.owner._regs=lambda n:uc.reg_read(ids[n]);writes=[];other=deepcopy(g.analog),dict(g.backing)
    def observe(u,kind,address,width,value,user):
        writes.append((address,width,value))
        assert g.owner.write_override(address,width,value,pc=u.reg_read(arm.UC_ARM_REG_PC),sp=u.reg_read(arm.UC_ARM_REG_SP))
    uc.hook_add(UC_HOOK_MEM_WRITE,observe);uc.emu_start(STORE_PC|1,STORE_PC+2,count=1)
    assert getattr(uc,'_hook_exception',None)is None
    assert writes==[(PORT,2,0xFF)] and uc.reg_read(arm.UC_ARM_REG_PC)==STORE_PC+2
    assert (g.analog,g.backing)==other
    g.owner.validate_state()


@pytest.fixture(scope='module')
def genuine_followup(tmp_path_factory):
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_HEADSET_ROUTE_FOLLOWUP_RUN')
    if not firmware or not value:pytest.skip('external firmware and genuine b441 pre-followup archive required')
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state,save_state
    root=Path(value);seed=root/'pre-second-route-ff.ppst'
    assert sha256(seed.read_bytes()).hexdigest()=='b4415c605c444b09484aa4e16adbbe1142168ab7c6e5e0276daa435bc1a3dea6'
    profile=OT208Profile(**json.loads((root/'proof-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),seed)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(208890859,364909053,STORE_PC)
    assert m.headset_route_analog_ff_request._followup_request is None
    first=deepcopy(m.headset_route_analog_ff_request._request)
    owners=(m.analog_audio_power_request,m.voice_analog_bias_request,m.virtual_headset_adc_input,
            m.virtual_headset,m.virtual_sim_card,m.keypad,m.interrupts)
    old=deepcopy(tuple(o.snapshot()for o in owners));ram=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.run(1,quantum=1)=='budget_exhausted' and m.cpu.reg(15)==STORE_PC+2
    assert m.headset_route_analog_ff_request._request==first
    assert tuple(o.snapshot()for o in owners)==old
    assert m.diagnostic_memory_read(0,len(ram))==ram and m.diagnostic_memory_read(0x40000000,len(sram))==sram
    path=tmp_path_factory.mktemp('genuine-headset-second-ff')/'after-followup.ppst';save_state(m,path)
    return firmware,profile,m,path


def test_genuine_second_store_keeps_first_ff_bias3_and_adc1(genuine_followup):
    _,_,m,_=genuine_followup
    assert (m.instruction_clock(),m.device_clock())==(208890860,364909054)
    assert m.headset_route_analog_ff_request._followup_request['proof']['native_register_queue']==FOLLOWUP_QUEUE
    assert len(m.voice_analog_bias_request._requests)==3 and len(m.virtual_headset_adc_input._sample_reads)==1


def test_genuine_followup_complete_state_and_sources_restore(genuine_followup):
    from ot208.machine import OT208Machine
    from phoneemu.savestates import load_state
    from tests.ot208_state_comparison import compare
    firmware,profile,m,path=genuine_followup;clone=load_state(OT208Machine(firmware,profile),path)
    assert compare(m,clone)['equal']
    assert clone.headset_route_analog_ff_request._bias.__self__ is clone.voice_analog_bias_request
    assert clone.virtual_headset_adc_input._route.__self__ is clone.headset_route_analog_ff_request


def test_genuine_native_popup_pixels_and_single_input_budget():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_HEADSET_NATIVE_POPUP_RUN')
    if not firmware or not value:pytest.skip('external image and genuine native earphone popup capture required')
    from PIL import Image
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state
    root=Path(value);path=root/'next-boundary.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='f53e8e6103de1365a4c448aab5955d5cebe71882ba11cd71991d349295a44265'
    diagnostic=json.loads((root/'next-frontier-diagnostic.json').read_text())
    proof=json.loads((root/'next-frontier.json').read_text())
    assert proof['error'] is None and proof['source_changes']==[] and proof['seen']==[]
    assert proof['archive']['roundtrip']['equal'] is True
    m=load_state(OT208Machine(firmware,OT208Profile(**diagnostic['settings'])),path)
    assert (m.instruction_clock(),m.device_clock())==(209597838,365616032)
    frame=m.display.last_frame
    assert m.display.frame_count==58 and (frame.width,frame.height)==(128,128)
    assert frame.metadata['source_address']==0x59CE0 and frame.metadata['native_key_event_count']==2
    assert sha256(frame.raw).hexdigest()=='01ac097b1109943877b738518261c9594e70ac05eed748f10361ba043434f59c'
    assert sha256(frame.rgb).hexdigest()=='1470920ed33741114815e0f648b570a7f8a634d1a5b83ea7e7826feb16a0ccb0'
    assert m.read(0x59CE0,len(frame.raw))==frame.raw==(root/'native-frame.raw').read_bytes()
    assert Image.open(root/'native-frame.png').convert('RGB').tobytes()==frame.rgb
    assert len(m.virtual_headset_adc_input._sample_reads)==1
    assert m.virtual_headset_adc_input._publication['value']==400
    assert [r['value']for r in m.voice_analog_bias_request._requests]==[0x20,0x20,0]
    assert m.headset_route_analog_ff_request._request is not None
    assert m.headset_route_analog_ff_request._followup_request is not None
    assert int.from_bytes(m.read(0x2A424,4),'little')==2
    headset=m.virtual_headset.snapshot()
    assert headset['requested_connected'] is headset['virtual_connected'] is True
    assert len(headset['host_actions'])==len(headset['events'])==1
    assert headset['events'][0]['native_completion'] is not None
    assert not m.keypad.pressed and m.virtual_sim_card.snapshot()['t0_commands']==139
