"""Genuine standalone queued13; detached corruption cases are unit fixtures."""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.voice_dac_route_requests import PORT,STORE_PC,FRAME_SP,checked_analog_record
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_STANDALONE_VOICE13_RUN')
    if not fw or not run:pytest.skip('external firmware and genuine standalone13 pre-store archive required')
    run=Path(run);path=run/'pre-standalone-queued13.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='d7c64a68e482184b67660bb2ad5eaef309baa4e036ec3224aed95d62d79b3d00'
    p=json.loads((run/'proof.json').read_text());assert p['error']is None and p['source_changes']==[]
    profile=OT208Profile(**json.loads((run/'pre-standalone-queued13-diagnostic.json').read_text())['settings'])
    return fw,profile,path,load_state(OT208Machine(fw,profile),path)


@pytest.fixture
def f(actual):
    m=actual[3];f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        tick=m.device_clock(),sources=m.voice_dac_route_source_snapshot())
    f.authority=copy(m.analog_audio_power_request);f.authority.backing=deepcopy(f.authority.backing)
    f.owner=copy(m.voice_dac_route_requests);f.owner._route=deepcopy(f.owner._route);f.owner.backing=f.authority.backing
    def read(address,size):
        for base,buf in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(buf):return bytes(buf[address-base:address-base+size])
        pytest.fail('standalone13 source attempted functional MMIO')
    f.owner._read=read;f.owner._regs=lambda n:f.regs[n];f.owner._source=lambda:deepcopy(f.sources)
    f.owner._analog=f.authority.snapshot;f.owner._record=f.authority.record_voice_dac_route_request;f.owner._clock=lambda:f.tick
    return f


def write(f):return f.owner.write_override(PORT,2,0x13,pc=STORE_PC,sp=FRAME_SP)


def test_actual_metadata_uses_consumed_queue_preserves_first24_and_all_analog_histories(f):
    old=deepcopy(f.authority.snapshot());route=deepcopy(f.owner._route)
    assert write(f)is True and f.owner._route==route and f.owner.backing[PORT]==0x13
    state=f.authority.snapshot();record=f.owner._analog_request
    assert record==f.authority._voice_dac_route==state['captured_voice_dac_route_request']
    assert 'tone_request_sha256'not in record['proof']and 'stop_request_sha256'not in record['proof']
    assert record['proof']['register_queue'][:2]==(6,6)and record['proof']['am_queue'][:4]==(0x12,0,4,4)
    assert state['partial_control_word']==dict(representative=0x13,known_mask=0x1F,unknown_mask=0xFFE0)
    for k,v in old.items():
        if k not in('authored_configuration_word','partial_control_word'):assert state[k]==v
    f.owner.validate_state()
    with pytest.raises(Trap,match='readback'):f.owner.read_override(PORT,2)


@pytest.mark.parametrize('kind',['width','pc','reg','frame','queue','AM','flags','voice','limiter','route',
    'route-hash','analog','mask','vapdn','code','age'])
def test_changed_current_native_consumer_cannot_publish(f,kind):
    width,pc=2,STORE_PC
    if kind=='width':width=4
    elif kind=='pc':pc-=2
    elif kind=='reg':f.regs[4]=0
    elif kind=='frame':f.sram[FRAME_SP-0x40000000+0x44]^=1
    elif kind=='queue':f.low[0x45B80]-=1
    elif kind=='AM':f.low[0x45BAC]=0x10
    elif kind=='flags':f.low[0x45B74]=1
    elif kind=='voice':f.sources['voice']['captured_requests'][0]['value']=0
    elif kind=='limiter':f.sources['limiter']['published']=False
    elif kind=='route':f.owner._route=None
    elif kind=='route-hash':f.owner._route['proof']['source_analog_history_sha256']='0'*64
    elif kind=='analog':f.authority.backing[PORT]=0x1C
    elif kind=='mask':
        state=f.authority.snapshot();state['partial_control_word']['known_mask']=0xFFFF;f.owner._analog=lambda:state
    elif kind=='vapdn':f.owner.backing[0x8050010C]=0x20
    elif kind=='code':f.image=f.image[:0x18425E]+bytes([f.image[0x18425E]^1])+f.image[0x18425F:]
    else:f.tick=f.owner._route['proof']['device_tick']-1
    old=f.authority.snapshot();route=deepcopy(f.owner._route)
    with pytest.raises((Trap,ValueError)):f.owner.write_override(PORT,width,0x13,pc=pc,sp=FRAME_SP)
    assert f.owner._analog_request is None and f.authority.snapshot()==old and f.owner._route==route


def test_retained_actual_publication_survives_later_metadata_and_control_views_without_dead_frame_read(f):
    assert write(f);old=f.owner.snapshot();state=deepcopy(f.authority.snapshot())
    state.update(authored_configuration_word=0,later_metadata={'observed':True},
        partial_control_word=dict(representative=0,known_mask=0x1F,unknown_mask=0xFFE0))
    f.owner._analog=lambda:deepcopy(state);f.owner._read=lambda *a:pytest.fail('retained13 reread expired frame')
    f.owner.validate_state();assert f.owner.snapshot()==old
    state['partial_control_word']['unknown_mask']=0
    with pytest.raises(ValueError):f.owner.validate_state()


@pytest.mark.parametrize('kind',['tag','extra','route','source','frame','queue','mask'])
def test_retained_record_or_authority_corruption_rejects(f,kind):
    assert write(f);p=f.owner._analog_request['proof']
    if kind=='tag':p['standalone_voice_source']['tag']='other'
    elif kind=='extra':p['tone_request_sha256']='0'*64
    elif kind=='route':p['route_request_sha256']='0'*64
    elif kind=='source':p['source_analog_history_sha256']='0'*64
    elif kind=='frame':p['native_frame']=tuple(0 if n==17 else v for n,v in enumerate(p['native_frame']))
    elif kind=='queue':p['register_queue']=tuple(5 if n==1 else v for n,v in enumerate(p['register_queue']))
    else:
        state=f.authority.snapshot();state['partial_control_word']['known_mask']=0xFFFF;f.owner._analog=lambda:state
    with pytest.raises((Trap,ValueError)):f.owner.validate_state()


def test_actual_installed_strh13_then_whole_state_restore_preserves_every_prior_record(actual,tmp_path):
    fw,profile,path,_=actual;m=load_state(OT208Machine(fw,profile),path)
    route=deepcopy(m.voice_dac_route_requests._route);analog=deepcopy(m.analog_audio_power_request.snapshot())
    old=deepcopy((m.voice_afe_requests.snapshot(),m.opaque_voice_limiter_bit0.snapshot(),m.voice_analog_bias_request.snapshot(),
        [row.stop.snapshot()for row in m.audio_runtime_epochs.epochs],m.keypad.snapshot(),m.interrupts.snapshot()))
    ram=m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000);clock=m.instruction_clock(),m.device_clock()
    assert m.run(1,quantum=1)=='budget_exhausted'and m.cpu.reg(15)==STORE_PC+2
    assert (m.instruction_clock(),m.device_clock())==(clock[0]+1,clock[1]+1)
    assert m.voice_dac_route_requests._route==route and m.board.config[PORT]==0x13
    current=m.analog_audio_power_request.snapshot()
    for k,v in analog.items():
        if k not in('authored_configuration_word','partial_control_word'):assert current[k]==v
    assert old==(m.voice_afe_requests.snapshot(),m.opaque_voice_limiter_bit0.snapshot(),m.voice_analog_bias_request.snapshot(),
        [row.stop.snapshot()for row in m.audio_runtime_epochs.epochs],m.keypad.snapshot(),m.interrupts.snapshot())
    assert ram==m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    target=tmp_path/'actual-standalone13.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target);assert compare(m,clone)['equal']
    assert clone.voice_dac_route_requests._analog_request==clone.analog_audio_power_request._voice_dac_route


def test_actual_capture_returns_from_headset_popup_to_existing_star_without_new_contacts():
    root=os.environ.get('OT208_STANDALONE_VOICE13_ACCEPTANCE_RUN')
    if not root:pytest.skip('external standalone13 accepted output/native popup-return capture required')
    root=Path(root);p=json.loads((root/'proof.json').read_text());d=json.loads((root/'diagnostic.json').read_text())
    assert p['error']is None and p['source_changes']==[]and p['new_contacts']is False and p['new_policy']is False
    assert p['guest_patches']is False and p['history_reconstruction']is False
    expected=('ba8cab7723034126ef865dc9f3b101adb4231d93073c5b40fb99762d86810f81',
        '8cb558e77ad15e1860eb9196e862378c11204b6092e453a08be0c190a1cda828')
    assert len(p['archives'])==len(p['fullgraph_comparisons'])==2
    for n,(row,digest,nodes)in enumerate(zip(p['archives'],expected,(110030,110052))):
        assert row['sha256']==digest==sha256((root/(row['name']+'.ppst')).read_bytes()).hexdigest()
        proof=p['fullgraph_comparisons'][n]
        assert proof['equal']is True and proof['graph_nodes_a']==proof['graph_nodes_b']==nodes
    assert d['settings']['sim_policy']=='virtual-card'
    assert d['native_key_event_count']==2 and [row['code']for row in d['native_key_events']]==[18,18]
    assert d['keypad']['pressed']==[]and d['keypad']['edge_count']==4
    assert [(e['contact'],e['pressed'])for e in d['keypad']['recent_edges']]==[(6,True),(6,False),(7,True),(7,False)]
    assert (root/'low-ram.bin').read_bytes()[0x735C:0x7360]==bytes.fromhex('2a000000')
    assert(p['frame_count']==60 and sha256((root/'last-frame.rgb').read_bytes()).hexdigest()==
        '1415307c9997440fe662b1dc83e86a816e985f5434fc9eba772b9913f6e35507')
