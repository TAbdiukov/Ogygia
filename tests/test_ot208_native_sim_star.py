"""Actual local TEST SIM editor glyph; released internal key, no OS input."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

from PIL import Image
import pytest

from ot208.lcd import decode_rgb565
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare

ARCHIVE_SHA='e05c3720097fa547e762a46f4d8e0d42972b4e1b8ef71e800b9ca0d26e8e7c5c'
RAW_SHA='7c7043adfad82e886450f2d4b57fc3931bf01c1cc9fef5f82e2d633725f7d900'
RGB_SHA='33c0332d7f083c3d33edc1d788a90bc6db680e4e549fddd37f144222f3432055'


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_NATIVE_SIM_STAR_RUN')
    if not fw or not value:pytest.skip('external image and genuine local TEST SIM rendered-Star capture required')
    root=Path(value);d=json.loads((root/'diagnostic.json').read_text())
    return dict(firmware=fw,root=root,diagnostic=d,profile=OT208Profile(**d['settings']),
        proof=json.loads((root/'proof.json').read_text()),verification=json.loads((root/'verification.json').read_text()),
        low=(root/'low-ram.bin').read_bytes(),sram=(root/'sram.bin').read_bytes())


def test_capture_has_complete_source_config_and_original_partial_frame_disposition(evidence):
    e=evidence;p=e['proof'];v=e['verification'];root=e['root']
    assert p['result']=='native_editor_body_pixels_changed' and p['error'] is None
    assert p['source_changes']==v['source_changes']==[]
    assert p['new_contacts'] is p['guest_patches'] is p['new_policy_selection'] is p['history_reconstruction'] is False
    assert p['hle_access']==dict(version=1,default='allow',denials=[])
    assert p['source_hashes']['src/ot208/retired_sim_dma_irq_fence.py']=='8c0e88c49a324abfe21fbe6f666f92d25551c97514c8dc8c6027a836bea279ab'
    assert p['source_hashes']['src/ot208/cold_first_tone_request.py']=='cfbe38aec4bca7cbc9fbd6d2384ddfbe8a5e6d835f09da7f9521c8bc1b906cb8'
    assert sha256((root/'native_editor_body_pixels_changed.ppst').read_bytes()).hexdigest()==ARCHIVE_SHA
    assert p['seed_sha256']=='fd957732e0f19fa955869eaa3f71a642edbcacdaa7abec0107ac982fe7478880'
    partial=Path(p['seed']).parent
    amendment=json.loads((partial/'disposition-amendment.json').read_text())
    assert amendment['rendered_star_acceptance'] is False and amendment['preserve_original_artifacts'] is True
    assert json.loads((partial/'verification.json').read_text())['dark_body']['count']==0


def test_native_callbacks_and_released_matrix_precede_the_rendered_glyph(evidence):
    e=evidence;d=e['diagnostic'];low=e['low']
    assert(d['instruction_admissions'],d['device_clock_ticks'])==(208107642,340088224)
    assert struct.unpack_from('<2H',low,0x712C6)==(0x2AFA,0x2AFA)
    assert low[0x735C:0x7360]==bytes.fromhex('2a000000')
    assert[(r['code'],r['kind'],r['handler'],r['instruction'])for r in d['native_key_events']]==[
        (18,0,0x08027E7D,206912924),(18,0,0x08065C6D,207707508)]
    key=d['keypad'];assert key['pressed']==[] and key['matrix']==[0xFFFF]*3 and key['edge_count']==4
    assert key['recent_edges']==[dict(contact=c,pressed=p,sequence=i)for i,(c,p)in enumerate(
        [(6,True),(6,False),(7,True),(7,False)],1)]
    assert d['pending_contact_irq'] is False and low[0x42DF0:0x42DF6]==b'\xFF'*6
    assert low[0x42E38:0x42E3A]==b'\x02\x02'  # Accepted glyph already drained the buffered release.
    rows=[json.loads(line)for line in(e['root']/'trace.jsonl').read_text().splitlines()]
    assert not any(row.get('event')in('host_scancode','matrix_contact','headless_probe_contact_pressed')for row in rows)
    assert any(row.get('event')=='native_frame'and row.get('frame')==56
        and row.get('native_key_event_count')==2 and row.get('canvas_sha256')==RAW_SHA for row in rows)


def test_actual_bounded_no_contact_continuation_keeps_release_drained(evidence):
    root=evidence['root'].parent/'native-sim-star-release-drain-20261104-160000'
    p=json.loads((root/'proof.json').read_text())
    assert p['error'] is None and p['source_changes']==[] and p['native_admissions']==100000
    assert p['seed_sha256']==ARCHIVE_SHA
    assert p['ring_before']==p['ring_after']=='0202'
    assert(p['cpu'],p['device'])==(208207642,346828783)
    assert p['editor_utf16'].startswith('2a000000') and p['native_keys']==2 and p['frames']==56
    assert p['sim_commands']==p['dma_starts']==139
    assert p['keypad']['pressed']==[] and p['keypad']['edge_count']==4 and p['pending_contact_irq'] is False
    assert p['new_contacts'] is p['guest_patches'] is p['new_policy_selection'] is p['history_reconstruction'] is False
    assert sha256((root/'after-release-window.ppst').read_bytes()).hexdigest()==p['archive_sha256']=='1f7f694eb9e36a01518ef9b26b894561fe92c27773665a467543cb3c17045f40'


def test_exported_star_pixels_are_actual_native_ram_not_only_utf16(evidence):
    e=evidence;root=e['root'];raw=(root/'last-frame.rgb565').read_bytes()
    assert raw==e['low'][0x59CE0:0x61CE0] and sha256(raw).hexdigest()==RAW_SHA
    rgb=decode_rgb565(raw,128,128);assert sha256(rgb).hexdigest()==RGB_SHA
    with Image.open(root/'last-frame.png')as im:
        assert im.size==(128,128) and im.convert('RGB').tobytes()==rgb
    points=[(x,y)for y in range(16,110)for x in range(2,126)if max(rgb[3*(128*y+x):3*(128*y+x)+3])<80]
    assert len(points)==64
    assert[min(x for x,y in points),min(y for x,y in points),max(x for x,y in points),max(y for x,y in points)]==[110,88,121,99]
    frame=e['diagnostic']['display']['last_frame']
    assert frame['frame']==56 and frame['source_address']==0x59CE0 and frame['source_stride']==256 and frame['control']==0
    assert frame['canvas_sha256']==RAW_SHA and frame['rgb_sha256']==RGB_SHA


def test_existing_finite_audio_budgets_and_all139_transfers_are_preserved(evidence):
    d=evidence['diagnostic'];tone=d['virtual_keytone_start'];stop=d['virtual_wt_stop_service']
    assert d['virtual_initial_playback_ack']['issued_test_inputs']==1
    assert stop['issued_notifications']==stop['completed_native_tick_events']==7 and len(stop['virtual_inputs'])==7
    assert stop['native_state2_observed'] is True
    assert(tone['issued_idle_inputs'],tone['issued_start_replies'],tone['issued_test_inputs'])==(1,1,2)
    assert tone['native_sleep_call']['kernel_clock']==1703 and tone['native_sleep_return']['kernel_clock']==1705
    assert tone['start_reply']['value']==2 and tone['start_reply']['request_write_ordinal']==tone['request']['write_ordinal']==51337
    assert d['virtual_second_wt_stop_service']['issued_notifications']==0 and d['virtual_second_keytone_start']['issued_test_inputs']==0
    assert d['virtual_receive_job_underflow']['issued_test_words']==8208 and d['dsp_runtime_request']['pending_request_count']==2740
    assert d['sim_dma']['accepted_starts']==d['virtual_sim_card']['t0_commands']==139
    assert d['opaque_retired_sim_dma_irq_fence']['completed_discards']==4


@pytest.fixture(scope='module')
def restored(evidence):
    e=evidence
    return load_state(OT208Machine(e['firmware'],e['profile']),e['root']/'native_editor_body_pixels_changed.ppst')


def test_normal_loader_restores_cpu_ram_native_pixels_and_complete_profile(evidence,restored):
    e=evidence;m=restored;d=e['diagnostic']
    assert m.profile.snapshot()==d['settings'] and m.cpu.snapshot()==d['registers']
    assert(m.instruction_clock(),m.device_clock())==(208107642,340088224)
    assert m.diagnostic_memory_read(0,0x100000)==e['low'] and m.diagnostic_memory_read(0x40000000,0xA000)==e['sram']
    assert m.display.last_frame.raw==(e['root']/'last-frame.rgb565').read_bytes()
    assert m.opaque_retired_sim_dma_irq_fence._tdma.__self__ is m.tdma_clock
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs']==2 and not m.keypad.pressed


def test_normal_save_reload_compares_all_cpu_graph_blob_and_alias_state(evidence,restored,tmp_path):
    e=evidence;path=tmp_path/'native-sim-star-roundtrip.ppst';save_state(restored,path)
    clone=load_state(OT208Machine(e['firmware'],e['profile']),path)
    result=compare(restored,clone);assert result['equal'],result['differences']
    assert result['graph_nodes_a']==result['graph_nodes_b']==109250
    assert e['verification']['comparison']['equal'] is True
