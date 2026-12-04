"""Actual queued first Wood packet through unchanged native receive reads."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu import savestates


@pytest.fixture(scope='module')
def source():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_PENDING_FIRST_TONE_RUN')
    if not image or not root:pytest.skip('external image and genuine pending first Wood callback required')
    root=Path(root);archive=root/'pre-pending-receive.ppst'
    assert sha256(archive.read_bytes()).hexdigest()=='7e7c3c37c4d1e2fed81664d3a4027fb680e1156d0c7e2a53605055f1e1a3ebb7'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error'] is None
    return image,OT208Profile(**proof['profile']),archive


def test_actual_deferred_three_reads_preserve_all_previous_histories_and_restore_full_graph(source,tmp_path):
    from tests.ot208_state_comparison import compare
    image,profile,archive=source;m=savestates.load_state(OT208Machine(image,profile),archive)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85658514,147308660,0x0818365E)
    e=m.dsp_runtime_request_epoch
    assert e._input_words==3381 and len(e._requests)==1132
    before=deepcopy((e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot(),
        m.virtual_keytone_start.snapshot(),m.dsp_second_upsample_fir_copy.snapshot(),m.afe_med_configuration_cycle.snapshot()))
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','pending_first_tone_deferred_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x400018D0,end=0x400018D0)
    try:assert m.run(1,quantum=20000)=='pending_first_tone_deferred_return'
    finally:m.uc.hook_del(hook)
    assert (e._input_words,e._input_serial,e._input_stage)==(3384,1129,0)
    assert (e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot(),
        m.virtual_keytone_start.snapshot(),m.dsp_second_upsample_fir_copy.snapshot(),m.afe_med_configuration_cycle.snapshot())==before
    proof=e._input_triplet['pending_audio_proof']
    assert proof==e._input_last_job['pending_audio_proof']
    assert proof['logical_serial']==proof['first_serial']==1128
    assert proof['stopped_latest']['job_logical_serial']==1127
    assert proof['source']['fir']['cold_first_tone_request']==proof['source']['med']['cold_first_tone_request']
    assert e._input_triplet['coexisting_audio_request'] is True
    assert e._input_triplet['coexisting_active_audio_state'] is False
    assert e._input_triplet['audio_marker_omitted'] is False
    assert int.from_bytes(m.diagnostic_memory_read(0x458AC,4),'little')==164+1128
    assert m.opaque_afe_audio_operation_reassert.snapshot()['issued'] is False
    assert m.vbi_second_audio_notification.snapshot()['mcu_notification_requests']==0
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs']==0 and m.native_key_event_count==0
    path=tmp_path/'pending-first-wood-native-three.ppst';savestates.save_state(m,path)
    clone=savestates.load_state(OT208Machine(image,profile),path)
    assert compare(m,clone)['equal']
    assert clone.dsp_runtime_request_epoch._audio_program.__self__ is clone


def test_fixed_allocation_first_fir_owns_the_packet_through_native_receive(tmp_path):
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_FIXED_FIRST_TONE_FIR_STATE')
    if not image or not value:
        pytest.skip('external unlocked image and genuine fixed-allocation pre-FIR state required')
    archive = Path(value)
    assert sha256(archive.read_bytes()).hexdigest() == (
        '4b0a7255a96893e0f5e84d195857cee9403820bf421ad15821676100b56f8a74'
    )
    profile = OT208Profile(**json.loads(archive.with_suffix('.json').read_text()))
    m = savestates.load_state(OT208Machine(image, profile), archive)
    assert m.cpu.reg(15) == 0x080D97C4
    fir = m.dsp_second_upsample_fir_copy
    assert fir._cold_followup_request is None and not fir._copy._writes
    packet = m.diagnostic_memory_read(0x127D8, 36)
    ilm = m.diagnostic_memory_read(0x28078, 16)
    assert ilm == bytes.fromhex('252441007a150000d827010000000000')

    assert m.run(1, quantum=1) == 'budget_exhausted'
    descriptor = fir.snapshot()['cold_first_tone_request']
    assert descriptor['handle_address'] == 0x12748
    assert b''.join(word.to_bytes(4, 'little') for word in descriptor['request_words']) == packet
    assert b''.join(word.to_bytes(4, 'little') for word in descriptor['ilm_words']) == ilm

    epoch = m.dsp_runtime_request_epoch
    assert (epoch._input_serial, epoch._input_words) == (756, 2265)

    while m.device_clock() < 948088224:
        assert m.run(1, quantum=8192) == 'budget_exhausted'
    assert epoch._input_words > 2268
    assert m.afe_med_configuration_cycle.snapshot()['cold_first_tone_request'] == descriptor
    assert not m.keypad.pressed and m.native_key_event_count == 2
    assert m.read(0x712C6, 4) == bytes.fromhex('e436e436')
    assert sha256(m.display.last_frame.raw).hexdigest() == (
        '54a3bb9f6b44c9cc762483252ffe3bc2913fa3fb2d5404acac47de6eca671163'
    )

    target = tmp_path / 'fixed-first-tone-receive.ppst'
    savestates.save_state(m, target)
    restored = savestates.load_state(OT208Machine(image, profile), target)
    assert restored.dsp_runtime_request_epoch._input_triplet == epoch._input_triplet
    assert restored.dsp_second_upsample_fir_copy.snapshot() == fir.snapshot()
    assert restored.display.last_frame.raw == m.display.last_frame.raw


@pytest.fixture(scope='module')
def main_source():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_PENDING_FIRST_TONE_MAIN_RUN')
    if not image or not root:pytest.skip('external image and actual next pending first-tone main archive required')
    root=Path(root);archive=root/'pre-pending-main.ppst'
    assert sha256(archive.read_bytes()).hexdigest()=='0f68c612bbe83655297395e2337d732da5daba1a3505433d3639ba2a2046f16e'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error'] is None and proof['old_histories_unchanged'] is True
    return image,OT208Profile(**proof['profile']),archive


def test_actual_next_main_nine_reads_retain_one_pending_origin_and_no_tone_input(main_source,tmp_path):
    from tests.ot208_state_comparison import compare
    image,profile,archive=main_source;m=savestates.load_state(OT208Machine(image,profile),archive)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85658792,147308938,0x081835CE)
    e=m.dsp_runtime_request_epoch;origin=deepcopy(e._input_triplet['pending_audio_proof'])
    before=deepcopy((e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot(),
        m.dsp_second_upsample_fir_copy.snapshot(),m.afe_med_configuration_cycle.snapshot()))
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','pending_first_tone_main_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x400018D0,end=0x400018D0)
    try:assert m.run(1,quantum=20000)=='pending_first_tone_main_return'
    finally:m.uc.hook_del(hook)
    assert (e._input_words,e._input_serial,e._input_stage)==(3393,1132,0)
    assert (e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot(),
        m.dsp_second_upsample_fir_copy.snapshot(),m.afe_med_configuration_cycle.snapshot())==before
    proof=e._input_triplet['pending_audio_proof']
    assert proof['logical_serial']==1131 and proof['deferred_origin']==origin
    assert proof['first_serial']==1128 and proof['stopped_latest']['job_logical_serial']==1127
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs']==0
    assert m.opaque_afe_audio_operation_reassert.snapshot()['issued'] is False
    assert m.vbi_second_audio_notification.snapshot()['mcu_notification_requests']==0
    path=tmp_path/'pending-first-wood-main-nine.ppst';savestates.save_state(m,path)
    clone=savestates.load_state(OT208Machine(image,profile),path)
    assert compare(m,clone)['equal']
