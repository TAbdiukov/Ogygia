"""Actual unissued V49 producer keeps its mandatory fields on V50 load."""
from hashlib import sha256
import json
import os
from pathlib import Path
import zipfile

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare,fingerprint
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    supplied=os.environ.get('OT208_V49_UNISSUED_SCHEMA_RUN')
    if not firmware or not supplied:pytest.skip('actual external unissued V49 producer archive and unlocked image required')
    root=Path(supplied);path=root/'unissued-v49.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='16ceff4c4400a693a1618d5868b57491c42012516830cd81d5be18b1fa3c286b'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['policy']=='coherent-native-boundary-prospective-retired-sim-dma-status-v49'
    assert proof['cpu']==proof['device']==0 and proof['graph_nodes']==524 and proof['new50_root'] is False
    with zipfile.ZipFile(path)as archive:
        manifest=json.loads(archive.read('manifest.json'))
    nodes=manifest['graph']['nodes'];attrs=nodes[manifest['graph']['root']['ref']]['attrs']
    assert 'opaque_retired_sim_dma_irq_fence'not in attrs
    assert 'retired_sim_dma_status_receipt'in attrs and 'opaque_retired_sim_dma_fence'in attrs
    return firmware,path,OT208Profile(**json.loads((root/'profile.json').read_text()))


@pytest.fixture(autouse=True)
def no_guest_execution(monkeypatch):
    monkeypatch.setattr(OT208Machine,'run',lambda *a,**k:pytest.fail('schema migration must not execute guest instructions'))


def test_genuine_v49_load_adds_only_unissued_irq_proof_and_preserves_nullable_cold_history(evidence,tmp_path):
    image,path,profile=evidence
    m=load_state(OT208Machine(image,profile),path)
    assert m.instruction_clock()==m.device_clock()==0
    assert m.dsp_second_upsample_fir_copy._cold_followup_request is None
    assert m.retired_sim_dma_status_receipt._observed==0 and m.retired_sim_dma_status_receipt._receipt is None
    assert m.opaque_retired_sim_dma_fence.admitted_reads==0
    o=m.opaque_retired_sim_dma_irq_fence
    assert not o._records and o._frame is None and o.admitted_reads==o.completed_discards==0
    assert o._status.__self__ is m.retired_sim_dma_status_receipt and o._idle.__self__ is m.opaque_retired_sim_dma_fence
    target=tmp_path/'current-v50.ppst';save_state(m,target)
    clone=load_state(OT208Machine(image,profile),target)
    result=compare(m,clone);assert result['equal'],result['differences']


@pytest.mark.parametrize('bad',['required-cold-none','future50-null','required49-root','required49-none-field'])
def test_real_v49_cannot_drop_its_own_history_or_supply_future_irq_fields(evidence,tmp_path,bad):
    image,path,profile=evidence
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='required-cold-none':
            node=nodes[root['dsp_second_upsample_fir_copy']['ref']]['attrs']
            assert node.pop('_cold_followup_request') is None
        elif bad=='future50-null':
            assert 'opaque_retired_sim_dma_irq_fence'not in root
            root['opaque_retired_sim_dma_irq_fence']=None
        elif bad=='required49-root':root.pop('retired_sim_dma_status_receipt')
        else:
            node=nodes[root['retired_sim_dma_status_receipt']['ref']]['attrs']
            assert node.pop('_receipt') is None
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    m=OT208Machine(image,profile);before=fingerprint(m)
    with pytest.raises(ValueError):load_state(m,target)
    assert fingerprint(m)==before
