"""Genuine post-virtual-off storage, fresh reset lineage and exact native Home."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

from PIL import Image
import pytest

from ot208.checkpoints import SETUP_START,SETUP_SIZE,SETUP_SHA256
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu import savestates
from tests.ot208_state_comparison import compare

STATE='394f821c636659bc87691f052f4dfdd2580536e7bfd70e116ea7da8783460388'
RAW='b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
RGB='723ab9a92cf111cb722d0fcadbfd6325f212fef15d115a93cfb06e9ecd21b290'
STORAGE='09e60d602323f9bd0fa5d46d7209a4bd0b7457d1ed9efd0ede63184c4bf70006'


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value=os.environ.get('OT208_POST_SHUTDOWN_COLD_HOME_RUN')
    if not firmware or not value:pytest.skip('external image and genuine post-shutdown cold Home lineage required')
    root=Path(value)
    assert sha256((root/'cold-home-ready.ppst').read_bytes()).hexdigest()==STATE
    proof=json.loads((root/'proof.json').read_text())
    assert proof['result']=='no_sim_ready' and proof['error'] is None
    assert proof['old_histories_unchanged'] is proof['first12_retained'] is proof['first_credit_retained'] is True
    assert proof['guest_patches'] is proof['reconstructed_history'] is proof['new_contacts'] is proof['stopped_or_skipped_jobs'] is False
    assert json.loads((root/'execution-source-manifest.json').read_text())['source_changes_during_execution']==[]
    return root,firmware,OT208Profile(**json.loads((root/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    return savestates.load_state(OT208Machine(evidence[1],evidence[2]),evidence[0]/'cold-home-ready.ppst')


def test_fresh_post_shutdown_storage_lineage_and_all17_native_home_guards(evidence,actual):
    root=evidence[0];boot=root.parent/'post-shutdown-pre-deferred-traced-20261104-070500'
    start=json.loads((boot/'proof.json').read_text())
    assert start['accepted_storage_sha256']==STORAGE and start['accepted_storage_unchanged'] is True
    assert start['initial']['cpu_clock']==start['initial']['device_clock']==0
    assert start['initial']['full_container_matches_accepted'] is True
    assert start['initial']['records']==4 and start['initial']['paths']==2
    assert start['guest_patches'] is start['history_reconstruction'] is start['desktop_automation'] is False
    assert start['manually_injected_contacts']==[] and start['source_changes']==[]
    seed=root.parent/'native-virtual-power-off-20261104-061500/native-storage.json'
    assert sha256(seed.read_bytes()).hexdigest()==STORAGE
    ready=json.loads((root/'no-sim-ready.json').read_text())
    assert ready['ready'] is True and ready['rejection'] is None and ready['closed'] is True
    p=ready['proof'];assert len(p['guards'])==17 and all(v is True for v in p['guards'].values())
    assert p['guest_writes'] is p['supplied_input'] is p['forced_irq'] is p['advanced_ticks'] is False
    assert (actual.instruction_clock(),actual.device_clock(),actual.cpu.reg(15))==(85199092,146931997,0x0801C642)
    assert actual.read(0x712C6,4)==bytes.fromhex('e536e536')
    assert sha256(actual.read(SETUP_START,SETUP_SIZE)).hexdigest()==SETUP_SHA256
    assert int.from_bytes(actual.read(0x71450,4),'little')==0x08027EC1
    assert actual.native_key_event_count==0 and actual.keypad.edge_count==2 and not actual.keypad.pressed
    assert actual.read(0x42E38,2)==b'\0\0' and actual.read(0x42DF0,6)==b'\xFF'*6


def test_native_ram_rgb565_decoded_rgb_and_png_are_the_same_home_pixels(evidence,actual):
    root=evidence[0];frame=actual.display.last_frame
    assert frame.width==frame.height==128 and frame.metadata['frame']==8
    assert frame.metadata['source_address']==0x59CE0 and frame.metadata['native_key_event_count']==0
    assert actual.read(0x59CE0,32768)==frame.raw==(root/'native-frame.raw').read_bytes()
    assert sha256(frame.raw).hexdigest()==RAW==frame.metadata['native_sha256']
    assert sha256(frame.rgb).hexdigest()==RGB==frame.metadata['rgb_sha256']
    assert frame.rgb==(root/'native-frame.rgb').read_bytes()==Image.open(root/'native-frame.png').convert('RGB').tobytes()


def test_native_protected_file_calls_complete_with_the_labelled_virtual_codec(evidence):
    d=json.loads((evidence[0]/'diagnostic.json').read_text());codec=d['security']['virtual_nvram']['codec']
    assert codec['completed_decryptions']==codec['completed_encryptions']==2
    assert codec['registry_blocks']==4 and codec['registry_bytes']==15200 and codec['hardware_cipher']=='UNKNOWN'
    calls=[r for r in d['native_security_calls'] if r.get('nvram_provenance',{}).get('kind')=='native-nvram']
    assert [(r['operation'],r['nvram_provenance']['basename']) for r in calls]==[
        ('decrypt','ST33A000'),('decrypt','ST33B000'),('encrypt','ST33A000'),('encrypt','ST33B000')]
    assert all(r['nvram_provenance']['validated'] is True and r['length']==1900 for r in calls)
    assert d['flash']['state']=='ARRAY' and d['flash']['erased_sectors']==0


def test_background_requests_stay_pending_and_both_native_cpu_credits_remain_recorded(actual):
    o=actual.dsp_runtime_request_epoch;s=o.snapshot()
    assert o._input_words==3369 and len(o._requests)==len(o._commits)==1128
    assert s['pending_request_count']==1128 and s['pending'] is True and s['completed'] is False
    assert all(row['state']=='pending; DSP execution unsupported' for row in o._requests)
    first=o._input_last_job['native_credit_release']
    assert first['returned']['value']==1096
    assert first['pre']['empty_input_progress']['job']['exhausted_interval_source']['latest']['job_logical_serial']==547
    assert o._input_last_job['native_credit_releases'][0]['returned']['value']==1644
    assert actual.dsp_runtime_request.snapshot()['pending_request_count']==164
    assert actual.virtual_receive_job_underflow.snapshot()['issued_test_words']==480
    assert actual.virtual_initial_playback_ack.snapshot()['issued_test_inputs']==1


def test_complete_archive_roundtrip_and_256_native_no_contact_steps(evidence,tmp_path):
    m=savestates.load_state(OT208Machine(evidence[1],evidence[2]),evidence[0]/'cold-home-ready.ppst')
    o=m.dsp_runtime_request_epoch
    old=deepcopy((m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        o._input_context,o._native_end,o._input_last_job['native_credit_release'],o._input_last_job['native_credit_releases']))
    target=tmp_path/'complete-post-shutdown-cold-home.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[1],m.profile),target)
    assert compare(m,clone)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==clone.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,clone)['equal'] and m.native_key_event_count==0 and not m.keypad.pressed
    assert (m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        o._input_context,o._native_end,o._input_last_job['native_credit_release'],o._input_last_job['native_credit_releases'])==old


def test_shared_adapter_presents_the_native_frame_without_running_guest_or_contacts(evidence,monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER','dummy');monkeypatch.setenv('SDL_AUDIODRIVER','dummy')
    from ot208.shared_window import OT208SharedWindow
    from ot208.receive_job2_policy_upgrade import fingerprint
    m=savestates.load_state(OT208Machine(evidence[1],evidence[2]),evidence[0]/'cold-home-ready.ppst')
    def forbidden(*args,**kwargs):pytest.fail('presentation must not execute firmware or publish contacts')
    monkeypatch.setattr(OT208Machine,'run',forbidden);monkeypatch.setattr(OT208Machine,'set_contact',forbidden)
    monkeypatch.setattr(OT208Machine,'drain_frames',forbidden)
    before=fingerprint(m);ui=OT208SharedWindow(m,scale=2)
    try:
        ui.pg.event.clear();ui.present();frame=m.display.last_frame
        expected=Image.frombytes('RGB',(128,128),frame.rgb).resize(ui.lcd_rect.size,Image.Resampling.NEAREST)
        assert ui.pg.image.tobytes(ui.screen.subsurface(ui.lcd_rect),'RGB')==expected.tobytes()
        assert not ui.has_held_host_contacts and fingerprint(m)==before
    finally:ui.close()
