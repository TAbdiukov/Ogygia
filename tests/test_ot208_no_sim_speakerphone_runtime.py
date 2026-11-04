"""Actual internal-key speakerphone UI/state; no physical audio acceptance."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest


def capture(name):
    path=os.environ.get(name)
    if not path:pytest.skip(name+' external native capture required')
    root=Path(path);proof=json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes']==[]
    return root,proof


def test_actual_lsk_release_dispatches_native_speakerphone_popup():
    root,p=capture('OT208_NOSIM_HANDSFREE_RUN')
    assert p['seed_sha256']=='22293f711c60ec390e4110c917af9d6685a52f76caf0d3f3bd9cc5d7e522edb1'
    assert p['result']=='handsfree_native_frame' and p['native_keys']==24 and p['frame_count']==63
    assert p['original_matrix_edges']==26 and p['current_matrix']['edge_count']==28
    assert p['current_matrix']['pressed']==[]
    assert p['current_matrix']['recent_edges'][-2:]==[
        dict(contact=18,pressed=True,sequence=27),dict(contact=18,pressed=False,sequence=28)]
    entries=[e for e in p['events'] if e['name']=='actual_handsfree_callback_entry']
    assert len(entries)==1 and entries[0]['pc']==0x08031128
    entry=entries[0];assert entry['cpu']==208625205
    assert [(e['sequence'],e['code'],e['kind'],e['handler'])for e in entry['callbacks'][-2:]]==[
        (23,10,0,0x08080B9D),(24,10,1,0x08080BCD)]
    assert all(row['equal'] for row in p['fullgraph_comparisons'])
    assert p['fullgraph_comparisons'][-1]['graph_nodes_a']==21640
    assert sha256((root/'handsfree_native_frame.ppst').read_bytes()).hexdigest()=='058357c9f61a0b80fcb83608548c81e54df9503cd5e294437f042236188534f4'
    assert sha256((root/'frame-63.raw').read_bytes()).hexdigest()=='9d70226d517915f461a229b29c794a8ad714ed89bb0f0b347027c37a566f8353'
    rgb=(root/'frame-63.rgb').read_bytes()
    assert sha256(rgb).hexdigest()=='16b3dd07655ecbbe76848e3fc3b5baa9c9ed43503c3c16cbf60dc4a0ac481bdf'
    from PIL import Image
    assert Image.open(root/'frame-63.png').convert('RGB').tobytes()==rgb
    memory=(root/'low-ram.bin').read_bytes()
    assert struct.unpack_from('<2H',memory,0x712C6)==(0x272F,0x272F)


def test_original_native_stores_toggle_flags_and_select_route2():
    _,p=capture('OT208_NOSIM_SPEAKER_STATE_RUN')
    assert p['result']=='native_speaker_state_stores' and p['contacts_unchanged'] is True
    assert p['new_contacts'] is False and p['new_external_inputs'] is False and p['guest_patches'] is False
    assert p['seed_sha256']=='38c3488390108d35a132d81a7e73f5475f3aa6359f8e06e3306003e6d5645cb7'
    assert p['initial']==dict(context=0x6FE58,hfree_address=0x703B7,hfree=0,route=0,loud=0,analog=0x13)
    assert p['final']==dict(context=0x6FE58,hfree_address=0x703B7,hfree=1,route=2,loud=1,analog=0x13)
    rows=p['events'];assert [r['pc']for r in rows]==[0x080482DE,0x080482E0,0x0800EC92,0x0800EC94,0x08048E8E,0x08048E90]
    for before,after,key,value in ((rows[0],rows[1],'hfree',1),(rows[2],rows[3],'route',2),(rows[4],rows[5],'loud',1)):
        expected=dict(before['state'],**{key:value});assert after['state']==expected
        assert after['cpu']==before['cpu']+1 and after['device']==before['device']+1
    assert p['fullgraph_comparison']['equal'] is True and p['fullgraph_comparison']['graph_nodes_a']==21608
    assert [row['serial']for row in p['old_budgets']]==list(range(4,14))
    assert all(row['stop']==7 for row in p['old_budgets'])
    assert p['old_budgets'][-1]==dict(serial=13,stop=7,idle=0,reply=0)


def test_next_native_speaker_profile2_is_captured_before_output_without_cancel_input():
    root,p=capture('OT208_NOSIM_SPEAKER_COPY2_RUN')
    assert p['result']=='pre-speaker-profile2-store' and p['pc']=='0x81854fc'
    assert p['new_contacts'] is False and p['native_keys']==24
    assert p['fullgraph_comparisons'][0]['equal'] is True
    assert sha256((root/'pre-speaker-profile2-store.ppst').read_bytes()).hexdigest()=='d4c6a5e11facc3abbf2b5fe822f394da902eee2986030cf27d5ad809cd4217bc'
    event=p['events'][0];regs=event['registers']
    assert regs[0]==0x6248E+180+2 and regs[1]==0x626AA+180
    assert regs[2:4]==[0,0x68107E94] and regs[13]==0x28014
    memory=(root/'low-ram.bin').read_bytes()
    assert struct.unpack_from('<3I',memory,regs[13])==(2,2,2)
    diagnostic=json.loads((root/'diagnostic.json').read_text())
    copy=diagnostic['dsp_runtime_audio_copy']
    assert copy['writes']==copy['total_writes']==90 and copy['completed_copies']==1
    assert 'profile_copy' not in copy
    assert diagnostic['keypad']['pressed']==[] and diagnostic['keypad']['edge_count']==28
