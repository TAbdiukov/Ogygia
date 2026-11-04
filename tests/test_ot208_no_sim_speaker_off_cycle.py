"""Native no-SIM speaker-off UI/control cycle; not a connected call."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

from PIL import Image
import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.lcd import decode_rgb565
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    cancel=os.environ.get('OT208_NOSIM_SPEAKER_OFF_CANCEL_RUN')
    home=os.environ.get('OT208_NOSIM_SPEAKER_OFF_HOME_RUN')
    if not firmware or not cancel or not home:
        pytest.skip('external firmware and genuine speaker-off Cancel/Home captures required')
    return firmware,Path(cancel),Path(home)


def pixels(m,root,png,raw,rgb):
    frame=m.display.last_frame
    assert frame.width==frame.height==128
    assert frame.raw==(root/raw).read_bytes()
    assert frame.rgb==(root/rgb).read_bytes()==decode_rgb565(frame.raw,128,128)
    assert m.diagnostic_memory_read(frame.metadata['source_address'],32768)==frame.raw
    assert Image.open(root/png).convert('RGB').tobytes()==frame.rgb
    return frame


def test_native_speaker_off_rsk_cancel_uses_actual_driver_and_firmware_popup(evidence):
    firmware,root,_=evidence;p=json.loads((root/'proof.json').read_text())
    assert p['error']is None and p['source_changes']==[] and p['result']=='cancel_native_frame'
    assert p['seed_sha256']=='22293f711c60ec390e4110c917af9d6685a52f76caf0d3f3bd9cc5d7e522edb1'
    assert p['original_matrix_edges']==26 and p['current_matrix']['edge_count']==28
    assert p['current_matrix']['pressed']==[] and p['native_keys']==24
    assert p['current_matrix']['recent_edges'][-2:]==[
        dict(contact=24,pressed=True,sequence=27),dict(contact=24,pressed=False,sequence=28)]
    ready=[e for e in p['events']if e['name']=='native_cancel_callback_ready']
    entry=[e for e in p['events']if e['name']=='actual_cancel_callback_entry']
    assert len(ready)==len(entry)==1 and ready[0]['softkeys'][4]==0x0800E319
    assert entry[0]['pc']==0x0800E318 and entry[0]['cpu']==208617643
    assert all(c['equal']for c in p['fullgraph_comparisons'])
    path=root/'cancel_native_frame.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='14e8417024ea418c8d6ac3727548a1eee90bddf018de35274747b634426f8b4f'
    profile=OT208Profile(**json.loads((root/'cancel_native_frame-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(209799770,473934316,0x081A2AD4)
    assert m.display.frame_count==63 and m.native_key_event_count==24
    assert[(e['code'],e['kind'],e['handler'])for e in list(m.native_key_events)[-2:]]==[
        (11,0,0x080B24B9),(11,1,0x080B24E5)]
    assert m.diagnostic_memory_read(0x96012,2)==bytes(2)and m.diagnostic_memory_read(0x9807A,2)==bytes(2)
    frame=pixels(m,root,'last-frame.png','last-frame.raw','last-frame.rgb')
    assert frame.metadata['native_key_event_count']==24
    assert m.board.dsp_runtime_audio_copy._profile_copy is None


def test_native_home_reentry_is_drained_complete_and_preserves_current_outputs(evidence,tmp_path):
    firmware,_,root=evidence;p=json.loads((root/'home-ready.json').read_text())
    assert p['error']is None and p['source_changes']==[] and all(p['guards'].values())
    assert p['result']=='native_no_sim_home_reentry_ready'and p['ring']==[26,26]
    assert p['archive']['roundtrip']['equal']and p['archive']['roundtrip']['graph_nodes_a']==22918
    path=root/'home-ready.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='43af978710bee1d941991a109aa377aa6ae402b1139937b65da5573a491a6707'
    profile=OT208Profile(**json.loads((root/'home-ready-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(212257460,541742793,0x0801C642)
    assert m.diagnostic_memory_read(0x712C6,4)==bytes.fromhex('e536e536')
    assert struct.unpack('<2I',m.diagnostic_memory_read(0x712D0,8))==(0x0801C53D,0x08021995)
    assert int.from_bytes(m.diagnostic_memory_read(0xA0300,4),'little')==0x0801C259
    assert int.from_bytes(m.diagnostic_memory_read(0xA030C,4),'little')==0x08051E65
    assert m.diagnostic_memory_read(0x42E38,2)==bytes([26,26])and not m._pending_contact_irq
    assert m.native_key_event_count==24 and m.keypad.edge_count==28 and not m.keypad.pressed
    assert m.diagnostic_memory_read(0x96012,2)==bytes(2)and m.diagnostic_memory_read(0x9807A,2)==bytes(2)
    frame=pixels(m,root,'native-frame.png','native-frame.raw','native-frame.rgb')
    assert sha256(frame.raw).hexdigest()=='b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
    copy=m.board.dsp_runtime_audio_copy;before=copy.snapshot()
    assert copy.total_writes==90 and copy.completed_copies==1 and copy._profile_copy is None and copy._profile_copies is None
    saved=tmp_path/'normal-home.ppst';save_state(m,saved);clone=load_state(OT208Machine(firmware,profile),saved)
    assert compare(m,clone)['equal']
    start=m.instruction_clock()
    while m.instruction_clock()-start<256:
        remaining=256-(m.instruction_clock()-start)
        assert m.run(1,quantum=remaining)=='budget_exhausted'
    assert m.instruction_clock()==start+256 and copy.snapshot()==before
    assert m.native_key_event_count==24 and m.keypad.edge_count==28 and not m.keypad.pressed
    assert m.diagnostic_memory_read(0x42E38,2)==bytes([26,26])and m.diagnostic_memory_read(0x96012,2)==bytes(2)
