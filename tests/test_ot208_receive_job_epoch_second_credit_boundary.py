"""The genuine second exhausted interval restores without inventing credit."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    path=os.environ.get('OT208_JOB2_SECOND_CREDIT_STATE')
    if not firmware or not path:
        pytest.skip('external image and actual second exhausted native interval required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='5694d9a6942eba354f0037d046d62dda0f6e68e34ec86447c79506008b1ac2d2'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    proof=json.loads((path.parent/'proof.json').read_text())
    assert proof['old_histories_unchanged'] is True
    assert proof['guest_patches'] is proof['reconstructed_history'] is proof['new_contacts'] is False
    profile=OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))
    return firmware,path,profile


def test_actual_1096_boundary_complete_archive_roundtrip_retains_all_pending_requests(evidence,tmp_path):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    owner=m.dsp_runtime_request_epoch
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(84068045,145388586,0x0818365E)
    assert (owner._input_words,owner._input_serial,owner._input_stage)==(3285,1096,0)
    assert len(owner._requests)==len(owner._pre_stores)==len(owner._commits)==1096
    assert owner._pending_commit is None
    assert all(row['state']=='pending; DSP execution unsupported' for row in owner._requests)
    assert struct.unpack('<11I',m.read(0x44590,44))[3:]==(548,2740,1096,1095,1096,0,547,0)
    assert struct.unpack('<2I',m.read(0xBB620,8))==(1260,1260)
    assert struct.unpack('<2I',m.read(0xB9E3C,8))==(1674,1673)
    assert owner._input_last_job['native_credit_release']['returned']['value']==1096
    assert owner._input_triplet['audio_transition']['normal_after_omission']['first_normal_serial']==608
    assert m.virtual_initial_playback_ack.snapshot()['issued_test_inputs']==1
    assert m.afe_pending_audio_start.snapshot()['pending_engine_request'] is True
    assert m.vbi_pending_audio_notification.snapshot()['pending_notification'] is True
    target=tmp_path/'actual-second-empty-interval.ppst'
    savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']


def test_disabled_later_empty_policy_cannot_borrow_the_first_credit_receipt(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    owner=m.dsp_runtime_request_epoch
    before=deepcopy((owner._requests,owner._pre_stores,owner._commits,owner._native_end,
        owner._input_context,owner._input_last_job,owner._input_latest,owner._input_triplet))
    from ot208.receive_job_epoch_empty_credit import read_empty_credit_input
    assert read_empty_credit_input(owner,0x50000110,2,pc=0x0818365E,sp=m.cpu.reg(13),
        timing_snapshot=m.tdma_clock.snapshot,marker_snapshot=m.virtual_frame_marker.snapshot) is None
    assert (owner._input_words,owner._input_serial,owner._input_stage)==(3285,1096,0)
    assert (owner._requests,owner._pre_stores,owner._commits,owner._native_end,
        owner._input_context,owner._input_last_job,owner._input_latest,owner._input_triplet)==before
