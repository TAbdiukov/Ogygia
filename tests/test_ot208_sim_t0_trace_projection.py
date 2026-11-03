"""Bounded developer traces; full SIM/T0 ownership and archives stay complete."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_sim_t0_diagnostics import OpaqueSIMT0Diagnostics, project_trace_snapshot
from phoneemu.savestates import load_state
from tests.test_ot208_opaque_sim_t0_diagnostics import actual, f, native


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'))


@pytest.fixture(scope='module')
def many():
    root=os.environ.get('OT208_SIM_T0_TRACE_STATE');firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not root or not firmware:pytest.skip('external image and genuine many-epoch SIM state required')
    root=Path(root);d=json.loads((root/'next-boundary-diagnostic.json').read_text())
    m=load_state(OT208Machine(firmware,OT208Profile(**d['settings'])),root/'next-boundary.ppst')
    assert m.opaque_sim_t0_diagnostics._epoch_id==76
    return m,d


def metadata_copy(owner):
    """Detached component shell for trace-only metadata mutations, never run."""
    result=OpaqueSIMT0Diagnostics.__new__(OpaqueSIMT0Diagnostics)
    result.__dict__=dict(owner.__dict__)
    return result


def test_actual_full_snapshot_is_byte_equivalent_to_historical_diagnostic(many):
    m,d=many;o=m.opaque_sim_t0_diagnostics
    assert canonical(o.snapshot())==canonical(d['opaque_sim_t0_diagnostics'])
    assert o.trace_snapshot()==project_trace_snapshot(o.snapshot())
    assert canonical(o.trace_snapshot())==canonical(project_trace_snapshot(json.loads(canonical(o.snapshot()))))
    view=o.trace_snapshot()
    assert view['previous_epoch_count']==76 and 'previous_epochs'not in view
    assert set(view['last_previous_epoch'])=={'entry','frame','writes','reads','stores','completed',
        'unknown_bytes_at_archive','known_overwrite_bytes','card_history_sha256','dma_history_sha256'}
    assert 'card_proof'not in view['last_previous_epoch'] and 'dma_proof'not in view['last_previous_epoch']
    assert len(canonical(view))<8000


def test_unissued_first_native_logger_and_completed_views_match_old_projection(f):
    assert f.owner.trace_snapshot()==project_trace_snapshot(f.owner.snapshot())
    native(f)
    assert f.owner.trace_snapshot()==project_trace_snapshot(f.owner.snapshot())
    assert f.owner.trace_snapshot()['previous_epoch_count']==0
    assert f.owner.trace_snapshot()['last_previous_epoch']is None


def test_trace_view_is_fully_detached_and_keeps_all_old_private_history(many):
    m,_=many;o=m.opaque_sim_t0_diagnostics
    before=o.snapshot()
    view=o.trace_snapshot();view['unknown_bytes'].append(0)
    view['last_previous_epoch']['writes']=((0,0,0,-1),)
    view['last_previous_epoch']['unknown_bytes_at_archive'].append(0)
    assert o.snapshot()==before
    assert o.trace_snapshot()==project_trace_snapshot(before)


def test_trace_does_not_call_full_snapshot_or_walk_the_history(many):
    o=metadata_copy(many[0].opaque_sim_t0_diagnostics)
    expected=project_trace_snapshot(o.snapshot())
    class LatestOnly(list):
        def __iter__(self):pytest.fail('bounded trace iterated all prior epochs')
        def __getitem__(self,key):
            assert key==-1,'bounded trace consulted a nonlatest epoch'
            return super().__getitem__(key)
    o._epoch_records=LatestOnly(o._epoch_records)
    o.snapshot=lambda:pytest.fail('bounded trace constructed the full snapshot')
    assert o.trace_snapshot()==expected


@pytest.mark.parametrize('field',['enabled','_issued','_completed','_step','_total_reads','_total_writes',
    '_known_overwrite_bytes','_sp','_unknown','_proof','_virtual_proof'])
def test_each_current_metadata_value_and_proof_hash_is_fresh(many,field):
    o=metadata_copy(many[0].opaque_sim_t0_diagnostics);old=o.trace_snapshot()
    if field=='enabled':o._enabled=not o.enabled
    elif field in('_issued','_completed'):setattr(o,field,not getattr(o,field))
    elif field=='_step':o._step=0  # Labelled partial metadata fixture, not a native boundary.
    elif field in('_total_reads','_total_writes','_known_overwrite_bytes','_sp'):
        setattr(o,field,getattr(o,field)+1)
    elif field=='_unknown':o._unknown=set(o._unknown)|{o._sp+4}
    else:
        data=deepcopy(getattr(o,field));data['trace_test_mutation']=True;setattr(o,field,data)
    assert o.trace_snapshot()!=old
    assert o.trace_snapshot()==project_trace_snapshot(o.snapshot())


def test_latest_history_and_source_hashes_are_fresh_without_exposing_older_rows(many):
    o=metadata_copy(many[0].opaque_sim_t0_diagnostics);before=o.trace_snapshot()
    o._epoch_records=list(o._epoch_records);o._epoch_records[-1]=deepcopy(o._epoch_records[-1])
    o._epoch_records[-1]['card_proof']['trace_test_mutation']=True
    changed=o.trace_snapshot()
    assert changed!=before and changed==project_trace_snapshot(o.snapshot())
    assert changed['last_previous_epoch']['card_history_sha256']!=before['last_previous_epoch']['card_history_sha256']


def test_same_metadata_size_is_bounded_when_older_history_grows(many):
    o=metadata_copy(many[0].opaque_sim_t0_diagnostics);before=o.trace_snapshot()
    o._epoch_records=[*o._epoch_records[:-1],*o._epoch_records[:-1],o._epoch_records[-1]]
    after=o.trace_snapshot()
    assert after['previous_epoch_count']>before['previous_epoch_count']
    assert after['last_previous_epoch']==before['last_previous_epoch']
    before.pop('previous_epoch_count');after.pop('previous_epoch_count')
    assert after==before
