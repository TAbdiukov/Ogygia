"""Exact v3 compatibility without load-time expiry, cause or ACK synthesis.

The retained helpers execute original timer/pair/handler fragments from their
explicit controlled prerequisites. These are archive contracts, not a boot or
native exception-delivery claim.
"""
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants
from ot756_source0_power_state_helpers import legacy_power_expected

import pytest

from ot756 import state
from phoneemu.savestates import _identity, _json, _matches_identity, load_state, save_state
from ot756_sim_state_helpers import legacy_projection
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture, write_fixture
from test_ot756_mailbox_transport_state import protected
from test_ot756_f804_state import (configured, EXPECTED_CATALOG, PRIOR_CURRENT, PREVIOUS_GIF,
    PREVIOUS_NOR, PRE_BATTERY, PREVIOUS_FULL)
from test_ot756_nested_irq_state import (PREVIOUS_WINDOW, PREVIOUS_COMPLETE,
    declared_dormant_card_origin)
from test_ot756_deadline18_active import enter_program, due, collect_original
from test_ot756_source0_nested import build_nested_source0
from test_ot756_mailbox_source0_generic import finish, POLL
from test_ot756_flash_execute import until


# Complete current identities pinned from 17e015c/state0e248151 before the
# Deadline policy edit; all other policy/profile fields retain their bytes.
PREVIOUS_LATCH = {
    (False,False): '77fe3ea4797669d1f2b2c0bbe0491e2c9315a886e4e09ecbc2a83172375777ea',
    (False,True): '2019347be77eab463c28bd6839975eac469c1b24bbdabf789a765844cb32cc8f',
    (True,False): 'd4f987df5efa68a79766699c5a0786e0d046300b7d9f063533847b386942ad81',
    (True,True): '32ce8219f2d8fd86b2039aecce0ba56ee65a2cd33afbbc7310d82647eda82741',
}


@pytest.mark.parametrize('available',(False,True))
@pytest.mark.parametrize('battery',(False,True))
def test_all_previous21_or10_complete_identities_keep_exact_order(available,battery):
    m=configured(available,battery);current=state._before_nor_lane_configuration(state._before_card_transport_configuration(state.configuration(m)))
    variants=before_sound_variants(m);key=str(available).lower()
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    expected=[*EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key],PREVIOUS_NOR[key],
        PRE_BATTERY[key],PREVIOUS_FULL[available,battery],PREVIOUS_WINDOW[available,battery],
        PREVIOUS_COMPLETE[available,battery]]
    assert [sha256(_json(c)).hexdigest() for c in variants[:-8]]==expected
    assert len(variants)==(18 if available else 29)
    assert sha256(_json(variants[-8])).hexdigest()==PREVIOUS_LATCH[available,battery]
    assert {k for k in current if current[k]!=variants[-8][k]}=={'deadline_timer_policy'}
    assert variants[-8]['deadline_timer_policy']==state._DEADLINE_LATCH_PREVIOUS_POLICY
    assert current['deadline_timer_policy']==state._DEADLINE_LATCH_CURRENT_POLICY
    identity=_identity(m,state)
    for previous in variants:
        assert _matches_identity(m,state,dict(identity,
            configuration_sha256=sha256(_json(previous)).hexdigest()))


@pytest.mark.parametrize('changed',('old-source0','old-window','old-ROM','foreign-deadline'))
def test_unknown_or_unoffered_policy_crossproducts_remain_incompatible(changed):
    m=configured();config=state.configuration(m)
    if changed=='old-source0':
        config['source0_timer_policy']=state._NESTED_IRQ_PREVIOUS_POLICIES['source0_timer_policy']
    elif changed=='old-window':config['window_config_policy']=state._WINDOW_PREVIOUS_POLICY
    elif changed=='old-ROM':config['rom_library_policy']=state._F804_PREVIOUS_POLICIES['rom_library_policy']
    else:config['deadline_timer_policy']+='-foreign'
    identity=dict(_identity(m,state),configuration_sha256=sha256(_json(config)).hexdigest())
    assert not _matches_identity(m,state,identity)


def old_valid_boundary(m,stage):
    if stage in ('source1-low','source1-high'):
        enter_program(m)
        until(m,0x176C0 if stage=='source1-low' else 0x176C2,budget=100,quantum=8)
        assert (m.board.deadline_timer.pending is not None)==(stage=='source1-low')
    elif stage in ('deadline-due','source0-collected'):
        due(m)
        if stage=='source0-collected':collect_original(m)
        assert m.board.deadline_timer.due is not None
    elif stage in ('nested-selected','nested-retired'):
        build_nested_source0(m,POLL)
        if stage=='nested-retired':finish(m)
        owner=(m.board.source0_timer.history[-1] if stage=='nested-retired'
            else m.board.source0_timer.handler)
        assert (owner['handler_sp'],owner['irq_depth'])==(0x3C294,2)
    else:assert stage=='idle'
    return m


@pytest.mark.parametrize('stage',('idle','source1-low','source1-high','deadline-due',
    'source0-collected','nested-selected','nested-retired'))
def test_old_v3_native_owner_and_latch_restore_resave_without_reobservation(
        controlled_library,tmp_path,monkeypatch,stage):
    m=old_valid_boundary(controlled_library,stage)
    if stage=='nested-retired':declared_dormant_card_origin(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    legacy_projection(m,manifest)
    previous=state._before_deadline_latch_configuration(state.configuration(m))
    assert previous==before_sound_variants(m)[:-1][-8]
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()
    path=tmp_path/'CONTROLLED-previous-deadline-v3.ppst';write_fixture(path,manifest,blobs)
    before=protected(m)
    # Restoration validates captured state. It must not evaluate device time or
    # latch/select a new cause as a side effect of accepting an older policy.
    def forbidden(*args):pytest.fail('archive restoration re-observed a device epoch')
    with monkeypatch.context() as patch:
        patch.setattr(type(m.board.deadline_timer),'observe_epoch',forbidden)
        patch.setattr(type(m.board.source0_timer),'observe_epoch',forbidden)
        replacement=load_state(m,path)
        assert replacement is not m and protected(replacement)==legacy_power_expected(before) and protected(m)==before
        current=tmp_path/'current-resave.ppst';saved=save_state(replacement,current)
        assert saved['identity']==_identity(replacement,state)
        resumed=load_state(replacement,current)
        assert protected(resumed)==legacy_power_expected(before)
    if stage=='source1-low':
        until(resumed,0x176C2,budget=10,quantum=8)
        assert resumed.board.deadline_timer.pending is None
    elif stage=='nested-selected':
        finish(resumed)
        assert resumed.board.source0_timer.phase=='idle'
    assert protected(m)==before


@pytest.mark.parametrize('stage',('new-program-first-latch','collected-new-expired','real-ack-same-epoch'))
def test_current_v4_retains_exact_latch_and_post_ack_boundary_on_replacement(
        controlled_library,tmp_path,monkeypatch,stage):
    from test_ot756_deadline_latch import (selected_due,reprogram_original,
        future_after_old_collection,real_ack)
    from test_ot756_external_link import advance_epoch
    m=controlled_library
    if stage=='new-program-first-latch':
        old,event=selected_due(m);future=reprogram_original(m)
    else:
        old,event,future=future_after_old_collection(m)
        advance_epoch(m,future['due_ticks']-m.board.timers.elapsed_ticks)
        if stage=='real-ack-same-epoch':real_ack(m)
    d=m.board.deadline_timer
    assert d.active==future and future['generation']>old['generation']
    if stage=='real-ack-same-epoch':
        assert d.due is d.counter_event is None and d.acknowledged_generation==old['generation']
    else:assert (d.due,d.counter_event)==(old,event)
    before=protected(m);path=tmp_path/'CONTROLLED-current-v4-latch.ppst';save_state(m,path)
    def forbidden(*args):pytest.fail('current archive restoration re-observed an epoch')
    with monkeypatch.context() as patch:
        patch.setattr(type(d),'observe_epoch',forbidden)
        patch.setattr(type(m.board.source0_timer),'observe_epoch',forbidden)
        replacement=load_state(m,path)
        assert replacement is not m and protected(replacement)==before==protected(m)
        resave=tmp_path/'current-resave.ppst';save_state(replacement,resave)
        resumed=load_state(replacement,resave)
        assert protected(resumed)==before
    if stage=='real-ack-same-epoch':
        advance_epoch(resumed)
        assert resumed.board.deadline_timer.due['generation']==future['generation']
        assert resumed.board.deadline_timer.counter_event==future
    assert protected(m)==before
