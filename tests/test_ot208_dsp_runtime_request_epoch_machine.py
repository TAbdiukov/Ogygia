"""Complete archives retain replacement outputs and every older pending owner."""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.dsp_runtime_request_epoch import COMMIT_PC
from ot208.state import configuration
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
    assert configuration(m)['state_policy'].endswith('-v33')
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
