"""Actual cold Star pixels/dispatch; final archive capacity failure stays visible."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from PIL import Image


@pytest.fixture(scope='module')
def capture():
    value=os.environ.get('OT208_PERSISTED_COLD_STAR_RUN')
    if not value:pytest.skip('external immutable cold Star frame capture required')
    root=Path(value);proof=json.loads((root/'proof.json').read_text())
    assert sha256((root/'proof.json').read_bytes()).hexdigest()=='67d5b3e53a4a5f49f89d46f9c4eb1280591f7b41c6b59f8c443e5cf6f76b4c8a'
    selected=json.loads((root/'milestone-selected-metadata.json').read_text())
    assert sha256((root/'milestone-selected-metadata.json').read_bytes()).hexdigest()=='deb67fea7c95c1d57e5c3a1037a01f64629f51a769f85bf4d932d7e88b99e87c'
    assert selected['source_file']=='diagnostic.json'
    assert selected['source_sha256']==sha256((root/'diagnostic.json').read_bytes()).hexdigest()=='6cbef23049951308f917b430615f30e94faab5d961e35c211badc22a22b34d31'
    return root,proof,selected['selected']


def test_native_cold_star_pixels_and_ram_are_the_exact_editor_without_host_projection(capture):
    root,p,s=capture;visible=p['visible'];raw=(root/'frame-000013.rgb565').read_bytes()
    with Image.open(root/'frame-000013.png')as im:
        assert im.size==(128,128);rgb=im.convert('RGB').tobytes()
    assert sha256(raw).hexdigest()==visible['raw_sha256']=='a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a'
    assert sha256(rgb).hexdigest()==visible['rgb_sha256']=='1ae677e82fd4eb5d885b095747dead75f05bb421eea145427873b08f0f49c024'
    assert (visible['cpu'],visible['device'],visible['frame'],visible['text'])==(87045111,152005985,13,'*')
    assert visible['screens']==[0x36ED,0x36ED] and visible['changed']==1632 and visible['dark_pixels']==64
    low=(root/'low-ram.bin').read_bytes()
    assert low[0x735C:0x7360]==b'*\0\0\0'
    assert low[0x712C6:0x712CA]==b'\xED\x36\xED\x36'
    dark=sum(max(rgb[3*(y*128+x):3*(y*128+x)+3])<80 for y in range(16,110)for x in range(2,126))
    assert dark==64 and s['display']['frame_count']==13


def test_actual_native_key_chain_and_released_internal_contacts_do_not_claim_physical_keyboard(capture):
    root,p,s=capture
    assert [(r['code'],r['kind'],r['handler'])for r in p['native_keys']]==[
        (18,1,0x08027EC1),(18,0,0x08065C6D)]
    assert [r['instruction']for r in p['native_keys']]==[85686984,86533943]
    assert s['native_key_event_count']==2 and s['native_key_events']==p['native_keys']
    keypad=s['keypad'];assert keypad['pressed']==[] and keypad['matrix']==[0xFFFF]*3
    assert keypad['edge_count']==4 and [(r['contact'],r['pressed'])for r in keypad['recent_edges']]==[
        (6,True),(6,False),(7,True),(7,False)]
    rows=[json.loads(line)for line in(root/'trace.jsonl').read_text().splitlines()]
    assert not any(r.get('event')in('host_scancode','contact')for r in rows)
    assert not any(r.get('passed')is False for r in rows)
    assert p['new_contacts']is p['guest_patches']is p['history_reconstruction']is False


def test_original_audio_budgets_and_pending_rf_outputs_remain_separate_from_display_success(capture):
    _,p,s=capture;tone=p['keytone']
    assert (tone['issued_idle_inputs'],tone['issued_start_replies'],tone['issued_test_inputs'])==(1,1,2)
    assert tone['request']['write_ordinal']==22896 and tone['start_reply']['request_write_ordinal']==22896
    assert s['virtual_initial_playback_ack']['issued_test_inputs']==1
    first=s['virtual_wt_stop_service'];assert first['issued_notifications']==7 and len(first['virtual_inputs'])==7
    assert first['completed_native_tick_events']==first['event_stage']==7
    assert [event['ordinal']for event in first['virtual_inputs']]==list(range(1,8))
    assert [event['control']for event in first['virtual_inputs']]==[2]*6+[0]
    assert s['analog_queued_zero_request']['mcu_zero_requests']==s['analog_third_queued_ff_request']['mcu_ff_requests']==1
    assert (p['words'],p['next_serial'],p['pending_commands'])==(3741,1248,1252)


def test_immutable_source_manifest_and_harness_provenance_are_unchanged(capture):
    root,p,_=capture;manifest=json.loads((root/'source-manifest.json').read_text());source=Path(manifest['source'])
    assert p['source_changes']==[]
    actual={f.relative_to(source).as_posix():sha256(f.read_bytes()).hexdigest()for f in source.rglob('*')
        if f.is_file()and'__pycache__'not in f.parts and'.pytest_cache'not in f.parts}
    assert actual==manifest['source_files']
    assert sha256((root/'run.py').read_bytes()).hexdigest()=='78585bcd7ba90316653fab2bdf33cbbc16c4d57ece4c503476924bbbe7c75b17'
    host=json.loads((root/'host-process-observations.json').read_text())
    assert host['worker_pid']==33332 and host['worker_exited']is True
    assert host['input_archive_sha256']=='3ea0ad241e144135ba778b07352622233c783b7e2867a7457e9bb15bb36f2101'


def test_visible_frame_is_not_misreported_as_final_archive_acceptance(capture):
    root,p,_=capture
    assert p['visible']is not None and p['result']=='exception'
    assert p['error']=='State graph exceeds supported size'
    assert not(root/'last-state.ppst').exists()
    host=json.loads((root/'host-process-observations.json').read_text())
    assert host['final_archive_created']is False and host['graph_nodes_recorded']is None
    assert host['graph_node_lower_bound']==200001
    archive=Path(host['closest_later_full_checkpoint'])
    assert sha256(archive.read_bytes()).hexdigest()==host['closest_checkpoint_sha256']=='bcaa37637178ef22b31b1340c3e2285dc47190dc5c8f44bb522133ce2758cd79'
