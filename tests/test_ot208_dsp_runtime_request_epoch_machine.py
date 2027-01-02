"""Complete archives retain replacement outputs and every older pending owner."""
from copy import deepcopy
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.dsp_runtime_request_epoch import COMMIT_PC
from ot208.state import configuration,POLICY
from phoneemu import savestates
from tests.ot208_state_comparison import compare
from tests.test_ot208_savestates import rewrite
from tests.test_ot208_dsp_runtime_request_epoch import evidence


def load(evidence):return savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])


def complete(evidence):
    m=load(evidence)
    def stop(uc,pc,width,user):
        if m.dsp_runtime_request_epoch.snapshot()['completed']:
            m.pending=('stop','actual_job2_output_batch');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=COMMIT_PC,end=COMMIT_PC)
    try:assert m.run(1,quantum=10000)=='actual_job2_output_batch'
    finally:m.uc.hook_del(hook)
    return m


def test_old_genuine_boundary_load_adds_only_unissued_epoch_and_full_new_batch_roundtrips(evidence,tmp_path):
    m=load(evidence)
    assert m.dsp_runtime_request_epoch.snapshot()['request_count']==0
    assert m.bpi.output==0 and m.virtual_receive_underflow._cold_context is not None
    old=deepcopy((m.dsp_runtime_request.snapshot(),m.native_receive_job_cancellation.snapshot(),
        m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot(),m.virtual_receive_job_underflow.snapshot()))
    m=complete(evidence)
    assert (m.dsp_runtime_request.snapshot(),m.native_receive_job_cancellation.snapshot(),
        m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot(),m.virtual_receive_job_underflow.snapshot())==old
    assert configuration(m)['state_policy']==POLICY
    target=tmp_path/'native-job2-four-outputs.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],evidence[2]),target)
    assert compare(m,restored)['equal']
    assert restored.dsp_runtime_request_epoch.snapshot()==m.dsp_runtime_request_epoch.snapshot()
    for _ in range(256):
        assert m.run(1,quantum=1)==restored.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,restored)['equal']
    assert restored.dsp_runtime_request_epoch.snapshot()['issued_test_words']==0


def test_actual_accepted_store_without_next_pc_commit_stays_partial_through_load(evidence,tmp_path):
    m=load(evidence);assert m.run(1,quantum=1)=='budget_exhausted'
    state=m.dsp_runtime_request_epoch.snapshot()
    assert state['request_count']==1 and state['pending_commit']==0 and state['native_commits']==[]
    assert m.cpu.reg(15)==COMMIT_PC
    target=tmp_path/'accepted-before-commit.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],evidence[2]),target)
    assert compare(m,restored)['equal'] and restored.dsp_runtime_request_epoch.snapshot()==state
    assert restored.run(1,quantum=1)=='budget_exhausted'
    assert len(restored.dsp_runtime_request_epoch.snapshot()['native_commits'])==1
    assert restored.dsp_runtime_request_epoch.snapshot()['request_count']==1


@pytest.mark.parametrize('kind',['missing-root','missing-records','missing-pre-stores','missing-commits','partial-commit','new-input'])
def test_new_archives_cannot_omit_or_reconstruct_a_native_output_stage(evidence,tmp_path,kind):
    m=complete(evidence);source=tmp_path/'good.ppst';bad=tmp_path/'bad.ppst';savestates.save_state(m,source)
    def change(manifest):
        nodes=manifest['graph']['nodes']
        if kind=='missing-root':nodes[manifest['graph']['root']['ref']]['attrs'].pop('dsp_runtime_request_epoch');return
        node=next(n for n in nodes if n.get('cls')=='ot208.dsp_runtime_request_epoch.DSPRuntimeRequestEpoch')
        field={'missing-records':'_requests','missing-pre-stores':'_pre_stores','missing-commits':'_commits',
               'partial-commit':'_pending_commit','new-input':'_input_words'}[kind]
        if kind.startswith('missing-'):node['attrs'].pop(field)
        else:node['attrs'][field]=3 if kind=='partial-commit' else 1
    rewrite(source,bad,change)
    with pytest.raises(ValueError,match='Incomplete|replacement'):savestates.load_state(OT208Machine(evidence[0],evidence[2]),bad)


def load_refresh_checkpoint(checkpoint):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_SIM_MENU_TRAPS_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked image and late TEST SIM standby checkpoint required')
    seed = Path(directory) / checkpoint
    profile = OT208Profile(**json.loads(seed.with_suffix('.json').read_bytes()))
    return firmware, profile, savestates.load_state(OT208Machine(firmware, profile), seed.with_suffix('.ppst'))


def advance_refresh(machine, ticks, *, quantum=65000):
    end = machine.device_clock() + ticks
    while machine.device_clock() < end:
        assert machine.run(1, quantum=quantum) == 'budget_exhausted'


def test_completed_scan_refresh_keeps_its_own_native_commands_and_inputs(tmp_path):
    firmware, profile, machine = load_refresh_checkpoint('receive-refresh/post-01-idle')
    original = machine.dsp_runtime_request.snapshot()
    original_input = machine.virtual_receive_job_underflow.snapshot()
    assert original['request_count'] == 2740
    assert original_input['next_logical_serial'] == 2741
    assert machine.dsp_runtime_request_epoch.snapshot()['request_count'] == 0
    card_before = machine.virtual_sim_card.snapshot()

    advance_refresh(machine, 16000000)

    restart = machine.dsp_runtime_request_epoch.snapshot()
    assert restart['global_output_base'] == 2740 and restart['job_address'] == 0x44590
    assert restart['requests'][0]['logical_serial'] == 2741
    assert restart['requests'][0]['queue_consumer'] == 2741
    assert restart['requests'][0]['native_job']['consumed'] == 0
    assert restart['request_count'] >= 256 and restart['issued_test_words'] >= 750
    assert len(restart['native_commits']) == restart['request_count']
    assert machine.dsp_runtime_request.snapshot()['requests'] == original['requests']
    assert machine.virtual_receive_job_underflow.snapshot() == original_input
    assert machine.read(0x712C6, 4) == bytes.fromhex('f92af92a')
    assert machine.virtual_sim_card.snapshot() == card_before
    saved = tmp_path / 'completed-scan-refresh.ppst'
    savestates.save_state(machine, saved)
    restored = savestates.load_state(OT208Machine(firmware, profile), saved)
    assert restored.dsp_runtime_request_epoch.snapshot() == restart


def test_completed_scan_refresh_continues_during_native_keytone_transition(tmp_path):
    firmware, profile, machine = load_refresh_checkpoint('receive-with-keys/pre-02-left_soft')
    before = machine.dsp_runtime_request_epoch.snapshot()['issued_test_words']
    previous_frame = machine.display.last_frame.raw

    machine.set_contact(18, True)
    advance_refresh(machine, 500000, quantum=4096)
    machine.set_contact(18, False)
    advance_refresh(machine, 6000000, quantum=4096)

    assert machine.virtual_keytone_start.snapshot()['issued_start_replies'] == 1
    assert machine.virtual_wt_stop_service.snapshot()['native_state2_observed']
    assert machine.read(0x42E38, 2) == b'\x04\x04' and not machine.keypad.pressed
    assert machine.display.last_frame.raw != previous_frame
    assert machine.dsp_runtime_request_epoch.snapshot()['issued_test_words'] > before
    target = tmp_path / 'refresh-keytone.ppst'
    savestates.save_state(machine, target)
    restored = savestates.load_state(OT208Machine(firmware, profile), target)
    assert restored.display.last_frame.raw == machine.display.last_frame.raw


def test_completed_scan_refresh_drains_last_native_batch():
    _, _, machine = load_refresh_checkpoint('receive-refresh-long/post-18-idle')
    advance_refresh(machine, 32000000)
    restart = machine.dsp_runtime_request_epoch.snapshot()
    assert restart['completed'] and restart['request_count'] == 2740
    assert restart['issued_test_words'] == 8220 and restart['next_job_logical_serial'] == 2741
    assert machine.read(0xBB620, 8) == (5480).to_bytes(4, 'little') * 2
    assert machine.read(0x712C6, 4) == bytes.fromhex('f92af92a')


def test_next_refresh_reuses_protocol_with_new_native_descriptor(tmp_path):
    firmware, profile, machine = load_refresh_checkpoint('third-refresh/post-01-idle')
    owner = machine.dsp_runtime_request_epoch
    assert owner.snapshot()['completed'] and owner.snapshot()['job_address'] == 0x44590
    first_refresh_end = owner._commits[-1]['request_sha256']
    advance_refresh(machine, 8000000)

    restart = owner.snapshot()
    assert restart['global_output_base'] == 5480 and restart['job_address'] == 0x44654
    assert restart['requests'][0]['job_serial'] == 3 and restart['requests'][0]['logical_serial'] == 5481
    assert restart['issued_test_words'] > 0 and restart['request_count'] == len(restart['native_commits'])
    summary, = restart['completed_refreshes']
    assert summary['final_request_sha256'] == first_refresh_end and summary['input_words'] == 8220
    assert machine.read(0x712C6, 4) == bytes.fromhex('f92af92a')

    path = tmp_path / 'next-native-refresh.ppst'
    savestates.save_state(machine, path)
    restored = savestates.load_state(OT208Machine(firmware, profile), path)
    assert restored.dsp_runtime_request_epoch.snapshot() == restart


def test_no_sim_rollover_after_completed_168_handoff(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    state = os.environ.get('OT208_NO_SIM_RECEIVE_ROLLOVER_STATE')
    if not firmware or not state:
        pytest.skip('external unlocked image and native no-SIM idle rollover checkpoint required')
    path = Path(state)
    diagnostic = json.loads((path.parent / 'pre-third' / 'diagnostic.json').read_bytes())
    profile = OT208Profile(**diagnostic['settings'])
    machine = savestates.load_state(OT208Machine(firmware, profile), path)
    owner = machine.dsp_runtime_request_epoch
    original_input = machine.virtual_receive_job_underflow.snapshot()
    cancelled_handoff = owner.initial_output_snapshot()
    completed = owner._commits[-1]['request_sha256']
    assert machine.cpu.reg(15) == 0x080EE04E
    assert struct.unpack('<2I', machine.diagnostic_memory_read(0xBB620, 8)) == (2912, 2909)
    assert (owner._output_base(), len(owner._commits), owner._input_words) == (168, 2740, 8220)

    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert machine.cpu.reg(15) == COMMIT_PC
    assert len(owner._requests) == 1 and not owner._commits
    first = owner._requests[0]
    assert (first['logical_serial'], first['job_logical_serial'], first['native_job']['address']) == (2909, 1, 0x44654)
    assert first['bpi_prefix_proof']['intervening_data_writes'] == 1
    summary, = owner._scan_history
    assert summary['final_request_sha256'] == completed and summary['input_words'] == 8220
    assert owner.initial_output_snapshot() == cancelled_handoff

    advance_refresh(machine, 1600000, quantum=4096)
    assert owner._input_words > 12
    assert machine.virtual_receive_job_underflow.snapshot() == original_input
    assert machine.native_key_event_count == 0
    saved = tmp_path / 'no-sim-after-rollover.ppst'
    savestates.save_state(machine, saved)
    restored = savestates.load_state(OT208Machine(firmware, profile), saved)
    assert restored.dsp_runtime_request_epoch.snapshot() == owner.snapshot()
    assert restored.dsp_runtime_request_epoch.initial_output_snapshot() == cancelled_handoff
