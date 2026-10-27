"""Joint Source1-family compatibility; no load-time IRQ, time or frame repair.

Controlled native PUSH/FIRST/POLL/POP helpers provide current nested owners.
Old labels keep canonical active records; malformed old sibling rows below are
archive-only negative inputs, not fabricated successful device transactions.
"""
from hashlib import sha256
from ot756_keypad_state_helpers import legacy_keypad_projection

from ot756_sound_state_helpers import before_sound_variants
from ot756_source0_power_state_helpers import legacy_power_expected

import pytest

from ot756 import state
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_sim_state import (configured,EXPECTED_CATALOG,PRIOR_CURRENT,PREVIOUS_GIF,
    PREVIOUS_NOR,PRE_BATTERY,PREVIOUS_FULL,PREVIOUS_WINDOW,PREVIOUS_COMPLETE,
    PREVIOUS_LATCH,PREVIOUS_CORE,PREVIOUS_SIM,forbid_load_work)
from test_ot756_timer_bank0_state import PREVIOUS_BANK
from test_ot756_frame_clock import seed,due,first_status,retire
from test_ot756_source1_nested import build_nested_source1,post_housekeeping,finish,native_pop,FIRST,POLL
from test_ot756_card_channel_transport import reset_pending
from test_ot756_deadline_latch_state import old_valid_boundary

CLOCK='ot756.frame_clock.Source1PeriodicClock'
PREVIOUS_FAMILY={
    (False,False):'b471175f7b57da5d0cd3474c1864a5882efae0181e945b508180be56ab21efc5',
    (False,True):'16249f39716769bc25492bf8ae1446029080644214f92a7a240b982e4b12ebd6',
    (True,False):'418552b81f483eb1f0097553f5d8abc24a87f5089f5fcadf64482ace5c65d2eb',
    (True,True):'6893e30208f43a65fb5583473069a5032e95d4f676afa2273a2e1f8d47ffeab2',
}


@pytest.mark.parametrize('available',(False,True))
@pytest.mark.parametrize('battery',(False,True))
def test_exact25_or14_preceding_complete_catalog_and_one_family_append(available,battery):
    m=configured(available,battery);variants=before_sound_variants(m);key=str(available).lower()
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    expected=[*EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key],PREVIOUS_NOR[key],
        PRE_BATTERY[key],PREVIOUS_FULL[available,battery],PREVIOUS_WINDOW[available,battery],
        PREVIOUS_COMPLETE[available,battery],PREVIOUS_LATCH[available,battery],
        PREVIOUS_CORE[available,battery],PREVIOUS_SIM[available,battery],PREVIOUS_BANK[available,battery]]
    assert [sha256(_json(c)).hexdigest() for c in variants[:-4]]==expected
    assert len(variants)==(18 if available else 29)
    assert sha256(_json(variants[-4])).hexdigest()==PREVIOUS_FAMILY[available,battery]
    current=state._before_keypad_configuration(state.configuration(m))
    assert {k for k in current if current[k]!=variants[-4][k]}==set(state._SOURCE1_FAMILY_CURRENT_POLICIES)
    for previous in variants:
        assert _matches_identity(m,state,dict(_identity(m,state),
            configuration_sha256=sha256(_json(previous)).hexdigest()))


@pytest.mark.parametrize('key',tuple(state._SOURCE1_FAMILY_CURRENT_POLICIES))
def test_partial_old_family_is_never_an_identity_crossproduct(key):
    m=configured();config=state.configuration(m);config[key]=state._SOURCE1_FAMILY_PREVIOUS_POLICIES[key]
    assert not _matches_identity(m,state,dict(_identity(m,state),configuration_sha256=sha256(_json(config)).hexdigest()))


def old_identity(m,manifest):
    legacy_keypad_projection(m,manifest)
    previous=state._before_source1_family_configuration(state.configuration(m))
    assert previous==before_sound_variants(m)[:-1][-4]
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()


def forbid_load(monkeypatch,m):
    patch=forbid_load_work(monkeypatch,m)
    monkeypatch.setattr(type(m.board.frame_clock),'observe_epoch',lambda *a:pytest.fail('load observed Source1 epoch'))
    monkeypatch.setattr(type(m.board.source0_timer),'observe_epoch',lambda *a:pytest.fail('load observed Source0 epoch'))
    monkeypatch.setattr(type(m.board.timers),'advance',lambda *a:pytest.fail('load advanced timer'))
    return patch


@pytest.mark.parametrize('stage',('pristine','flat-active','flat-retired','source0-nested','SIM-pending'))
def test_old_complete_family_preserves_canonical_active_and_other_owners(controlled_library,tmp_path,monkeypatch,stage):
    m=controlled_library
    if stage.startswith('flat-'):
        seed(m);due(m);first_status(m)
        if stage=='flat-retired':retire(m)
    elif stage=='source0-nested':old_valid_boundary(m,'nested-selected')
    elif stage=='SIM-pending':reset_pending(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst');old_identity(m,manifest)
    path=tmp_path/'CONTROLLED-old-source1-family.ppst';write_fixture(path,manifest,blobs)
    before=protected(m);patch=forbid_load(monkeypatch,m)
    try:
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==legacy_power_expected(before) and protected(m)==before
        saved=save_state(clone,tmp_path/'resaved.ppst')
        assert saved['identity']==_identity(clone,state)
        assert protected(load_state(clone,tmp_path/'resaved.ppst'))==legacy_power_expected(before)
    finally:patch.__exit__(None,None,None)


@pytest.mark.parametrize('boundary',(FIRST+2,POLL,POLL+2))
def test_nested_current_owner_or_scalar_retirement_roundtrip_without_load_work(controlled_library,tmp_path,monkeypatch,boundary):
    m=build_nested_source1(controlled_library,boundary);before=protected(m)
    path=tmp_path/'CONTROLLED-nested-current.ppst';save_state(m,path)
    patch=forbid_load(monkeypatch,m)
    try:
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==before==protected(m)
        save_state(clone,tmp_path/'resaved.ppst')
        assert protected(load_state(clone,tmp_path/'resaved.ppst'))==before
    finally:patch.__exit__(None,None,None)
    # Allow actual later device epochs only after the load-work prohibition ends.
    monkeypatch.undo()
    if boundary==FIRST+2:post_housekeeping(clone)
    if boundary!=POLL+2:finish(clone)
    native_pop(clone)
    assert clone.cpu.reg(13)==0x3C28C and protected(m)==before


@pytest.mark.parametrize('retired',(False,True))
def test_actual_nested_clock_cannot_be_mislabeled_with_old_complete_family(controlled_library,tmp_path,monkeypatch,retired):
    m=build_nested_source1(controlled_library,POLL)
    if retired:finish(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst');old_identity(m,manifest)
    path=tmp_path/'CONTROLLED-mislabeled-nested.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *a:pytest.fail('old nested Source1 reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('which',('clock-shift','snapshot','power','sample-owner','sample-receipt','queued','deadline','source0-selected-program'))
def test_old_identity_rejects_new_sibling_geometry_before_memory(controlled_library,tmp_path,monkeypatch,which):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst');old_identity(m,manifest);g=manifest['graph']
    classes={'clock-shift':CLOCK,'snapshot':'ot756.frame_snapshot.Source1FrameSnapshot',
        'power':'ot756.frame_power.Source1PowerCommand','sample-owner':'ot756.source1_sample.Source1Sample',
        'sample-receipt':'ot756.source1_sample.Source1Sample','queued':'ot756.queued_timer.QueuedTimerCounter',
        'deadline':'ot756.deadline_timer.DeadlineTimerCounter18','source0-selected-program':'ot756.source0_timer.Source0TimerIRQ'}
    node=object_node(g,classes[which]);a=node['attrs'];field='handler' if which=='clock-shift' else 'counter_program' if which=='source0-selected-program' else 'owner' if which=='sample-owner' else 'receipt' if which in ('power','sample-receipt') else 'pending'
    # These deliberately malformed archive rows isolate the old-policy grammar
    # fence before any live-frame or transaction validator can run.
    items=[['sp',0x3C26C],['irq_depth',2]]
    if which in ('deadline','source0-selected-program'):items.append(['origin','source1'])
    index=len(g['nodes']);g['nodes'].append(dict(kind='dict',path=node['path']+[['attr',field]],items=items));a[field]={'ref':index}
    path=tmp_path/'CONTROLLED-old-new-geometry.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *a:pytest.fail('translated old sibling reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('kind',('snapshot','power','sample','deadline','active18','queued','active25'))
def test_actual_nested_sibling_boundary_restores_and_continues_native_protocol(controlled_library,tmp_path,monkeypatch,kind):
    from test_ot756_source1_siblings_nested import prepare,at_boundary,complete,component
    m=at_boundary(prepare(controlled_library,kind),kind)
    before=protected(m);path=tmp_path/'CONTROLLED-nested-sibling.ppst';save_state(m,path)
    patch=forbid_load(monkeypatch,m)
    try:
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==before==protected(m)
        save_state(clone,tmp_path/'resaved.ppst')
        assert protected(load_state(clone,tmp_path/'resaved.ppst'))==before
    finally:patch.__exit__(None,None,None)
    monkeypatch.undo()
    completed=complete(clone,kind)
    assert completed is component(clone,kind) and completed.history[-1]['irq_depth']==2
    assert protected(m)==before
