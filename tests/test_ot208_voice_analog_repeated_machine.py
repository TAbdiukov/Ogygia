"""Installed repeat proof from the normal saved third-read frontier."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.opaque_voice_analog_nonzero_read import PATH
from phoneemu.savestates import save_state, load_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_voice_analog_repeated_read import actual_third


@pytest.fixture(scope='module')
def completed(actual_third, tmp_path_factory):
    m=actual_third;owner=m.opaque_voice_analog_nonzero_read
    original=deepcopy((owner._entry,owner._frame,owner._parents,owner._last_pc,
        {k:v for k,v in owner._receipt.items() if k!='repeated_reads'}))
    earlier=deepcopy(owner._receipt['repeated_reads'])
    sources=deepcopy(m.voice_analog_nonzero_source_snapshot())
    memory=m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    host=deepcopy((m.interrupts.snapshot(),m.keypad.snapshot()))
    clocks=m.instruction_clock(),m.device_clock()
    def boundary(uc,pc,width,user):
        if m.pending is None and not owner.sequence_pending and len(owner._receipt['repeated_reads'])==len(earlier)+1:
            m.pending=('stop','actual_repeated13_clobber');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,boundary,begin=PATH[-1],end=PATH[-1])
    try:assert m.run(1,quantum=32)=='actual_repeated13_clobber'
    finally:m.uc.hook_del(hook)
    assert original==(owner._entry,owner._frame,owner._parents,owner._last_pc,
        {k:v for k,v in owner._receipt.items() if k!='repeated_reads'})
    assert owner._receipt['repeated_reads'][:-1]==earlier and len(owner._receipt['repeated_reads'])==2
    assert m.voice_analog_nonzero_source_snapshot()==sources
    assert memory==m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    assert host==(m.interrupts.snapshot(),m.keypad.snapshot())
    assert (m.instruction_clock(),m.device_clock())==(clocks[0]+8,clocks[1]+8)
    assert m.cpu.reg(15)==PATH[-1] and m.cpu.reg(1)==2 and m.cpu.cpsr==0x20000033
    path=tmp_path_factory.mktemp('native13repeat')/'closed.ppst';save_state(m,path)
    return m,path


def test_actual_third_read_then_normal_full_graph_restore(completed):
    m,path=completed
    clone=load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),path)
    assert compare(m,clone)['equal']
    clone.opaque_voice_analog_nonzero_read.validate_state()
    assert clone.analog_audio_power_request.backing[0x80500208]==0x13


@pytest.mark.parametrize('kind',['first','earlier','latest'])
def test_creator_checks_original_and_all_repeat_history(completed,tmp_path,kind):
    m,_=completed;owner=m.opaque_voice_analog_nonzero_read
    old=owner._entry,deepcopy(owner._receipt)
    try:
        if kind=='first':owner._entry=(0,*owner._entry[1:])
        elif kind=='earlier':owner._receipt['repeated_reads'][0]['register_queue'][5]=0x13
        else:owner._receipt['repeated_reads'][-1]['completed']=False
        with pytest.raises(ValueError):save_state(m,tmp_path/(kind+'.ppst'))
    finally:owner._entry,owner._receipt=old
    owner.validate_state()


def test_clean_captured_native_outgoing_screen_keeps_original_input_history():
    run=os.environ.get('OT208_NOSIM_OUTGOING_RUN')
    if not run:pytest.skip('external clean native outgoing-screen capture required')
    run=Path(run);proof=json.loads((run/'proof.json').read_text())
    assert proof['result']=='actual_native_next_frame' and proof['error'] is None and proof['source_changes']==[]
    assert proof['new_contacts'] is False and proof['new_policy'] is False
    assert proof['guest_patches'] is False and proof['history_reconstruction'] is False
    assert proof['seed_sha256']=='91060ae7f8740e8d9a65a2df7c6537b4e63f4ac0ac57ed450264f0dc8e9fbe4b'
    assert proof['cpu']==208390114 and proof['device']==472524660 and proof['frame_count']==59
    assert proof['native_keys']==22 and all(row['equal'] for row in proof['fullgraph_comparisons'])
    assert proof['fullgraph_comparisons'][-1]['graph_nodes_a']==21564
    archive=run/'actual_native_next_frame.ppst'
    assert sha256(archive.read_bytes()).hexdigest()=='22293f711c60ec390e4110c917af9d6685a52f76caf0d3f3bd9cc5d7e522edb1'
    raw,rgb=(run/'frame-59.raw').read_bytes(),(run/'frame-59.rgb').read_bytes()
    assert len(raw)==128*128*2 and sha256(raw).hexdigest()=='7e08ba524c7e4bec0410e72ac35f64fe0c1884a5a795b3e721607e38b65ead2b'
    assert len(rgb)==128*128*3 and sha256(rgb).hexdigest()=='bb6aee79fc505bbcd2d449f115039910dd80f126b1fc6bc8c123f398f503872c'
    from PIL import Image
    assert Image.open(run/'frame-59.png').convert('RGB').tobytes()==rgb
    diagnostic=json.loads((run/'diagnostic.json').read_text())
    assert diagnostic['keypad']['pressed']==[] and diagnostic['keypad']['edge_count']==26
    assert diagnostic['native_key_events'][-1]['code']==10 and diagnostic['native_key_events'][-1]['kind']==1
    assert diagnostic['native_key_events'][-1]['handler']==0x08080BCD
    memory=(run/'low-ram.bin').read_bytes()
    assert struct.unpack_from('<2H',memory,0x712C6)==(0x2722,0x2722)
    assert memory[0x735C:0x7364]=='112\0'.encode('utf-16le')
    assert proof['nonzero']['unknown_mask']==0xFFE0
    assert len(proof['nonzero']['captured_source']['repeated_reads'])==7
