"""Actual visible first1 and released-ring state on the current58 core."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from PIL import Image

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_NATIVE_SIM_FIRST_ONE_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine current58 visible-first1 capture required')
    root=Path(value);p=json.loads((root/'proof.json').read_text());d=json.loads((root/'diagnostic.json').read_text())
    assert p['error'] is None and p['source_changes']==[] and p['no_new_contacts'] is True
    assert p['physical_keyboard_claim'] is False
    archive=root/'coherent-boundary.ppst'
    assert sha256(archive.read_bytes()).hexdigest()=='4c588737ee9db58172891d206327f4e894724a8e632d1259f033fb2b06ef9d26'
    return firmware,OT208Profile(**d['settings']),archive,root,p,d


def test_actual_native_pixels_buffer_handlers_and_release_history(evidence):
    firmware,profile,archive,root,p,d=evidence
    raw,rgb=(root/'lcd.raw').read_bytes(),(root/'lcd.rgb').read_bytes()
    assert sha256(raw).hexdigest()=='61eedcc75deeeed3c2a977bb2280777212a26ebd9b88cda9d22e393b62e7df6f'
    assert sha256(rgb).hexdigest()=='ae7d7561cb22c7a47e7c4c9848e689b7c967e2ada41b590d0d68c4013076fbbc'
    assert Image.open(root/'last-frame.png').convert('RGB').tobytes()==rgb
    points=[(x,y)for y in range(20,110)for x in range(128)
        if all(v<64 for v in rgb[(y*128+x)*3:(y*128+x)*3+3])]
    assert len(points)==84 and (min(x for x,y in points),min(y for x,y in points),
        max(x for x,y in points),max(y for x,y in points))==(110,80,118,102)
    assert p['ring']=='0606' and p['native_keys']==7 and p['editor_utf16'].startswith('31000000')
    assert p['sim_commands']==p['dma_starts']==139 and p['body_dark_pixels']==84
    assert p['keypad']['pressed']==[] and p['keypad']['edge_count']==8
    assert p['keypad']['recent_edges'][-2:]==[
        dict(contact=11,pressed=True,sequence=7),dict(contact=11,pressed=False,sequence=8)]
    keys=d['native_key_events'][-3:]
    assert [(k['code'],k['kind'],k['handler'])for k in keys]==[
        (1,0,0x08027E7D),(1,0,0x08031C65),(1,1,0x08031C71)]
    m=load_state(OT208Machine(firmware,profile),archive)
    assert (m.instruction_clock(),m.device_clock())==(212001638,392956600)
    assert m.display.last_frame.raw==raw and m.display.last_frame.rgb==rgb
    assert m.diagnostic_memory_read(0x59CE0,len(raw))==raw
    assert m.diagnostic_memory_read(0x735C,8)==bytes.fromhex('3100000000000000')
    assert m.diagnostic_memory_read(0x42E38,2)==b'\x06\x06'
    assert [getattr(m,n).snapshot()['issued_test_inputs']for n in
        ('virtual_initial_playback_ack','virtual_keytone_start','virtual_second_keytone_start','virtual_keytone_cycle')]==[1,2,2,2]


def test_complete_current_core_state_restores_and_resumes_identically_without_contacts(evidence,tmp_path):
    firmware,profile,archive,root,p,d=evidence
    m=load_state(OT208Machine(firmware,profile),archive)
    target=tmp_path/'visible-first1.ppst';save_state(m,target)
    restored=load_state(OT208Machine(firmware,profile),target)
    assert compare(m,restored)['equal']
    assert m.run(1,quantum=64)==restored.run(1,quantum=64)=='budget_exhausted'
    assert compare(m,restored)['equal']
    assert m.keypad.snapshot()['edge_count']==8 and not m.keypad.pressed
    assert m.virtual_sim_card.snapshot()['t0_commands']==m.sim_dma.snapshot()['accepted_starts']==139
