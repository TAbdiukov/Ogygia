"""Genuine persisted reset reaches native Home with background RF still pending."""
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

RAW='b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
RGB='723ab9a92cf111cb722d0fcadbfd6325f212fef15d115a93cfb06e9ecd21b290'


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_PERSISTENT_COLD_HOME_RUN')
    if not firmware or not value:pytest.skip('external image and genuine persisted cold Home capture required')
    root=Path(value);path=root/'cold-home-ready.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='3fad602662a7ce7ba40888fa70efd5d97cce6dd531f342b80c8685c67a6a2e59'
    manifest=json.loads((root/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    proof=json.loads((root/'proof.json').read_text())
    assert proof['result']=='no_sim_ready' and proof['error'] is None and proof['old_histories_unchanged'] is True
    assert proof['guest_patches'] is proof['reconstructed_history'] is proof['new_contacts'] is proof['stopped_or_skipped_jobs'] is False
    return root,firmware,OT208Profile(**json.loads((root/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    return savestates.load_state(OT208Machine(evidence[1],evidence[2]),evidence[0]/'cold-home-ready.ppst')


def test_exact_original_native_no_sim_setup_observer_passes_every_guard(evidence,actual):
    m=actual;proof=json.loads((evidence[0]/'no-sim-ready.json').read_text())
    assert proof['ready'] is True and proof['rejection'] is None and proof['closed'] is True
    p=proof['proof'];assert len(p['guards'])==17 and all(v is True for v in p['guards'].values())
    assert p['guest_writes'] is p['supplied_input'] is p['forced_irq'] is p['advanced_ticks'] is False
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85606503,146927044,0x0801C642)
    assert m.read(0x712C6,4)==bytes.fromhex('e536e536')
    assert sha256(m.read(SETUP_START,SETUP_SIZE)).hexdigest()==SETUP_SHA256==p['native_setup_sha256']
    assert int.from_bytes(m.read(0x71450,4),'little')==0x08027EC1
    assert m.native_key_event_count==0 and m.keypad.edge_count==2 and not m.keypad.pressed
    assert m.read(0x42E38,2)==b'\0\0' and m.read(0x42DF0,6)==b'\xFF'*6 and not m._pending_contact_irq


def test_native_ram_frame_png_and_shared_dimensions_are_the_same_firmware_pixels(evidence,actual):
    root=evidence[0];frame=actual.display.last_frame
    assert frame.width==frame.height==128 and frame.metadata['source_address']==0x59CE0
    assert frame.metadata['frame']==8 and frame.metadata['native_key_event_count']==0
    assert actual.read(0x59CE0,32768)==frame.raw==(root/'native-frame.raw').read_bytes()
    assert sha256(frame.raw).hexdigest()==RAW==frame.metadata['native_sha256']
    assert sha256(frame.rgb).hexdigest()==RGB==frame.metadata['rgb_sha256']
    assert Image.open(root/'native-frame.png').convert('RGB').tobytes()==frame.rgb==(root/'native-frame.rgb').read_bytes()


def test_native_protected_record_reads_and_updates_remain_labelled_virtual_encoding(evidence,actual):
    d=json.loads((evidence[0]/'diagnostic.json').read_text());codec=d['security']['virtual_nvram']['codec']
    assert codec['completed_decryptions']==codec['completed_encryptions']==2
    assert codec['registry_blocks']==4 and codec['registry_bytes']==15200 and codec['hardware_cipher']=='UNKNOWN'
    calls=[r for r in d['native_security_calls'] if r.get('nvram_provenance',{}).get('kind')=='native-nvram']
    assert [(r['operation'],r['nvram_provenance']['basename']) for r in calls]==[
        ('decrypt','ST33A000'),('decrypt','ST33B000'),('encrypt','ST33A000'),('encrypt','ST33B000')]
    assert all(r['nvram_provenance']['validated'] is True and r['length']==1900 for r in calls)
    assert d['flash']['state']=='ARRAY' and d['flash']['erased_sectors']==0
    # These are actual virtual-codec completions, not a claim that the chip cipher is known.
    assert d['security']['compatibility_not_authenticity']


def test_background_receive_job_is_not_required_to_complete_for_native_home(actual):
    o=actual.dsp_runtime_request_epoch;s=o.snapshot()
    assert o._input_words==3357 and len(o._requests)==len(o._commits)==1124
    assert s['pending_request_count']==1124 and s['pending'] is True and s['completed'] is False
    assert all(r['state']=='pending; DSP execution unsupported' for r in o._requests)
    assert o._input_last_job['native_credit_release']['returned']['value']==1096
    assert o._input_last_job['native_credit_releases'][0]['returned']['value']==1644
    assert actual.dsp_runtime_request.snapshot()['pending_request_count']==164
    assert actual.virtual_receive_job_underflow.snapshot()['issued_test_words']==480
    assert actual.virtual_initial_playback_ack.snapshot()['issued_test_inputs']==1


def test_complete_cold_home_archive_roundtrip_and_native_no_contact_continuation(evidence,tmp_path):
    m=savestates.load_state(OT208Machine(evidence[1],evidence[2]),evidence[0]/'cold-home-ready.ppst')
    protected=deepcopy((m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        m.dsp_runtime_request_epoch._input_context,m.dsp_runtime_request_epoch._native_end,
        m.dsp_runtime_request_epoch._input_last_job['native_credit_release'],
        m.dsp_runtime_request_epoch._input_last_job['native_credit_releases']))
    target=tmp_path/'complete-persisted-cold-home.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[1],m.profile),target);assert compare(m,clone)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==clone.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,clone)['equal'] and m.native_key_event_count==0 and not m.keypad.pressed
    assert (m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        m.dsp_runtime_request_epoch._input_context,m.dsp_runtime_request_epoch._native_end,
        m.dsp_runtime_request_epoch._input_last_job['native_credit_release'],
        m.dsp_runtime_request_epoch._input_last_job['native_credit_releases'])==protected


def test_shared_adapter_presents_native_cold_home_without_running_guest_or_contacts(evidence,monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER','dummy');monkeypatch.setenv('SDL_AUDIODRIVER','dummy')
    from ot208.shared_window import OT208SharedWindow
    from ot208.receive_job2_policy_upgrade import fingerprint
    m=savestates.load_state(OT208Machine(evidence[1],evidence[2]),evidence[0]/'cold-home-ready.ppst')
    def forbidden(*args,**kwargs):pytest.fail('Home presentation must not execute firmware or publish a contact')
    monkeypatch.setattr(OT208Machine,'run',forbidden);monkeypatch.setattr(OT208Machine,'set_contact',forbidden)
    monkeypatch.setattr(OT208Machine,'drain_frames',forbidden)
    before=fingerprint(m);ui=OT208SharedWindow(m,scale=2)
    try:
        ui.pg.event.clear();ui.present();frame=m.display.last_frame
        expected=Image.frombytes('RGB',(128,128),frame.rgb).resize(ui.lcd_rect.size,Image.Resampling.NEAREST)
        assert ui.pg.image.tobytes(ui.screen.subsurface(ui.lcd_rect),'RGB')==expected.tobytes()
        assert not ui.has_held_host_contacts and fingerprint(m)==before
    finally:ui.close()
