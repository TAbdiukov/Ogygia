"""One frozen-source clocks0-to-native-Home run, without warm state inputs."""
from hashlib import sha256
import json
import os
from pathlib import Path

from PIL import Image
import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu import savestates
from tests.ot208_state_comparison import compare,fingerprint


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value=os.environ.get('OT208_POST_SHUTDOWN_CONTINUOUS_COLD_RUN')
    if not firmware or not value:pytest.skip('external image and frozen-source continuous post-off reset required')
    root=Path(value)
    assert sha256((root/'cold-home-ready.ppst').read_bytes()).hexdigest()=='70d9c937b0f2a87b18f52eca89cfa0f21ef74063eec2147815f51572f51cb48d'
    profile=OT208Profile(**json.loads((root/'selected-profile.json').read_text()))
    return root,firmware,profile


def test_final_frozen_code_restores_only_storage_at_zero_then_reaches_native_home(evidence):
    root=evidence[0];p=json.loads((root/'proof.json').read_text());initial=p['initial']
    assert p['result']=='no_sim_ready' and p['error'] is None and p['source_stable_full_reset'] is True
    assert p['warm_state_input'] is p['new_contacts'] is p['guest_patches'] is p['history_reconstruction'] is False
    assert (initial['cpu'],initial['device'],initial['remap'])==(0,0,0)
    assert initial['sectors']==9 and initial['registry_blocks']==4 and initial['full_container_matches_accepted'] is True
    assert p['accepted_storage_unchanged'] is True and p['copied_storage_committed_after_cpu'] is False
    assert sha256(Path(p['accepted_storage']).read_bytes()).hexdigest()==initial['storage_sha256']==p['accepted_storage_sha256']
    source=json.loads((root/'execution-source-manifest.json').read_text())
    assert source['source_changes_during_copy']==source['source_changes_during_execution']==[]
    ready=json.loads((root/'no-sim-ready.json').read_text())
    assert ready['ready'] is True and ready['rejection'] is None
    assert len(ready['proof']['guards'])==17 and all(ready['proof']['guards'].values())
    assert (p['cpu'],p['device'],p['pc'])==(85199092,146931997,0x0801C642)
    assert p['own_words']==3369 and p['own_requests']==1128 and p['native_key_event_count']==0 and p['pressed']==[]


def test_continuous_and_lineage_match_except_the_explicit_run_batch_counter(evidence):
    root,firmware,profile=evidence
    m=savestates.load_state(OT208Machine(firmware,profile),root/'cold-home-ready.ppst')
    earlier=root.parent/'post-shutdown-cold-home-after-credit-20261104-100500/cold-home-ready.ppst'
    lineage=savestates.load_state(OT208Machine(firmware,profile),earlier)
    # The lineage uses extra single-instruction run calls. Preserve and report
    # that scalar; every other graph field, alias and ordered history agrees.
    left,right=fingerprint(m),fingerprint(lineage);report=compare(left,right)
    index=next(i for i,row in enumerate(left['graph']['nodes'][0]['attrs']) if row[0]=='quanta')
    assert (m.quanta,lineage.quanta)==(26677,26731)
    assert report['graph_nodes_a']==report['graph_nodes_b']==52599
    assert {row['path'] for row in report['differences']}=={
        f'$.graph.nodes[0].attrs[{index}][1]','$.graph_sha256'}
    assert report['differences'][0]['a']==26677 and report['differences'][0]['b']==26731
    frame=m.display.last_frame
    assert m.read(0x59CE0,32768)==frame.raw==(root/'native-frame.raw').read_bytes()
    assert sha256(frame.raw).hexdigest()=='b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
    assert Image.open(root/'native-frame.png').convert('RGB').tobytes()==frame.rgb==lineage.display.last_frame.rgb


def test_continuous_home_normal_roundtrip_and_native256_remain_equal(evidence,tmp_path):
    root,firmware,profile=evidence
    m=savestates.load_state(OT208Machine(firmware,profile),root/'cold-home-ready.ppst')
    target=tmp_path/'continuous-cold-home.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(firmware,profile),target)
    assert compare(m,clone)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==clone.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,clone)['equal']
    assert m.dsp_runtime_request.snapshot()['pending_request_count']==164
    assert m.dsp_runtime_request_epoch.snapshot()['pending_request_count']==1128
    assert m.native_key_event_count==0 and not m.keypad.pressed
