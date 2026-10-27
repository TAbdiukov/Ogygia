"""Exact IRQ-policy identities and old/native nested geometry separation.

Controlled original handler/collector helpers retain their explicitly declared
saved-frame prerequisites. They do not claim full IRQ delivery or a boot.
"""
from copy import deepcopy
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants
from ot756_source0_power_state_helpers import legacy_power_expected

import pytest

from ot756 import state
from phoneemu.savestates import _identity, _json, _matches_identity, load_state, save_state
from ot756_sim_state_helpers import legacy_projection
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture, write_fixture, object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_f804_state import (configured, EXPECTED_CATALOG, PRIOR_CURRENT, PREVIOUS_GIF,
    PREVIOUS_NOR, PRE_BATTERY, PREVIOUS_FULL)
from test_ot756_source0_v8_state import selected
from test_ot756_mailbox_source0_generic import native_to, enter, finish, POLL
from test_ot756_source0_nested import build_nested_source0
from test_ot756_deadline_nested import nested_entry, HIGH_PC
from test_ot756_flash_execute import until

SOURCE = 'ot756.source0_timer.Source0TimerIRQ'
DEADLINE = 'ot756.deadline_timer.DeadlineTimerCounter18'
PREVIOUS_WINDOW = {
    (False,False): 'dffbc34558d02274f16d94a6a209a407870ecef4cdb5687d02662d1e8c1fb9ef',
    (False,True): '2b1aeec55cb535b0572eb3b62d1fe52d21292a51b068c02a23f73b1f2f5b1672',
    (True,False): 'a7ef674628e71b105d1f54316ef9c9cadcbdda61466d0a4a21b3d8beeaedd01d',
    (True,True): '0b125b6d6919e27b4ad50a734b1df3ad88ea11623c75bd413dc372b10771fcba',
}
PREVIOUS_COMPLETE = {
    (False,False): 'c3d83fb9dc2733bcc0f2b3e8445958cfe41462a096e2c24e653ec168f9c87420',
    (False,True): 'a8e39b0e5487ab4a49e3ff145a6533d7780f0b1586605d12fc62a5de44adfee3',
    (True,False): 'abdfa32185bbc3a1074dfc424af58c830ec4ae94512721e590b5e13b0ca5ea99',
    (True,True): '248156d6888e56904c3f9ece40ab00c146c3725b3c86b76cefbf6a7d444d8dc9',
}


def previous_identity(m, manifest):
    legacy_projection(m,manifest)
    previous=state._before_nested_irq_configuration(state.configuration(m))
    assert previous==before_sound_variants(m)[:-1][-9]
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()


def declared_dormant_card_origin(m):
    """An omitted old provider is reconstructed at the restored core origin."""
    t=m.board.card_channel_transport
    t.validate_state()
    assert not t.powered and t.reset_phase=='off' and not t.irq_owned
    assert not t.tx and not t.tx_started and not t.history
    assert t.pending is t.event is t.receipt is None
    assert (t.reset_generation,t.tx_generation,t.serviced)==(0,0,0)
    assert (t.last_ticks,t.last_epoch)==(m.board.timers.elapsed_ticks,m.board.timers.epochs)
    assert 0<=t.last_entry<=m.instruction_entries
    assert 8 not in m.board.interrupts.owners and not m.board.interrupts.causes&(1<<8)
    # The controlled fragment's final CPU instruction follows its last board
    # epoch. Declare the unused new provider's replacement origin before the
    # baseline capture; no old wire work or CPU/RAM/time is changed.
    t.last_entry=m.instruction_entries
    t.validate_state()


@pytest.mark.parametrize('available',(False,True))
@pytest.mark.parametrize('battery',(False,True))
def test_all_previous20_or9_complete_policies_and_order_are_exact(available,battery):
    m=configured(available,battery);current=state._before_deadline_latch_configuration(state._before_card_transport_configuration(state.configuration(m)));variants=before_sound_variants(m)
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    key=str(available).lower()
    expected=[*EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key],PREVIOUS_NOR[key],
              PRE_BATTERY[key],PREVIOUS_FULL[available,battery],PREVIOUS_WINDOW[available,battery]]
    assert [sha256(_json(c)).hexdigest() for c in variants[:-9]]==expected
    assert len(variants)==(18 if available else 29)
    assert sha256(_json(variants[-9])).hexdigest()==PREVIOUS_COMPLETE[available,battery]
    assert {k for k in current if current[k]!=variants[-9][k]}==set(state._NESTED_IRQ_CURRENT_POLICIES)
    for previous in variants:
        assert _matches_identity(m,state,dict(_identity(m,state),configuration_sha256=sha256(_json(previous)).hexdigest()))


@pytest.mark.parametrize('changed',('source0-only','deadline-only','new-pair-old-window','foreign-source0'))
def test_partial_or_foreign_geometry_policy_pairs_are_not_compatible(changed):
    m=configured();config=state.configuration(m)
    if changed=='source0-only':config['deadline_timer_policy']=state._NESTED_IRQ_PREVIOUS_POLICIES['deadline_timer_policy']
    elif changed=='deadline-only':config['source0_timer_policy']=state._NESTED_IRQ_PREVIOUS_POLICIES['source0_timer_policy']
    elif changed=='new-pair-old-window':config['window_config_policy']=state._WINDOW_PREVIOUS_POLICY
    else:config['source0_timer_policy']+='-foreign'
    assert not _matches_identity(m,state,dict(_identity(m,state),configuration_sha256=sha256(_json(config)).hexdigest()))


@pytest.mark.parametrize('stage',('idle','due','first','tail','ack-ready','retired'))
def test_exact_old_v8_flat_owner_replacement_resaves_and_continues_without_defaults(controlled_library,tmp_path,stage):
    m=selected(controlled_library,'tail' if stage=='retired' else stage)
    if stage=='retired':
        finish(m)
        declared_dormant_card_origin(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst');previous_identity(m,manifest)
    source=object_node(manifest['graph'],SOURCE)['attrs']
    if source['handler'] is not None:
        keys={pair[0] for pair in manifest['graph']['nodes'][source['handler']['ref']]['items']}
        assert keys==state._SOURCE0_LEGACY_HANDLER_FIELDS
    before=protected(m);path=tmp_path/'CONTROLLED-old-flat-owner.ppst';write_fixture(path,manifest,blobs)
    clone=load_state(m,path)
    assert clone is not m and protected(clone)==legacy_power_expected(before) and protected(m)==before
    resave=tmp_path/'current-resave.ppst';saved=save_state(clone,resave)
    assert saved['identity']==_identity(clone,state)
    resumed=load_state(clone,resave);assert protected(resumed)==legacy_power_expected(before)
    if stage not in ('idle','retired'):
        if stage=='due':enter(resumed)
        elif stage=='first':native_to(resumed,POLL)
        finish(resumed)
        assert resumed.board.source0_timer.phase=='idle'
    assert protected(m)==before


@pytest.mark.parametrize('retired',(False,True))
def test_current_nested_owner_or_retired_geometry_roundtrips_exactly(controlled_library,tmp_path,retired):
    m=build_nested_source0(controlled_library,POLL)
    if retired:finish(m)
    before=protected(m);path=tmp_path/'CONTROLLED-current-nested.ppst';save_state(m,path)
    clone=load_state(m,path)
    assert clone is not m and protected(clone)==before==protected(m)
    owner=clone.board.source0_timer.history[-1] if retired else clone.board.source0_timer.handler
    assert (owner['handler_sp'],owner['irq_depth'])==(0x3C294,2)
    if not retired:finish(clone)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('active-handler','retired-history','shifted-receipt','deadline-completed','deadline-pending'))
def test_old_identity_cannot_admit_new_geometry_before_memory_adoption(controlled_library,tmp_path,monkeypatch,changed):
    m=controlled_library
    if changed in ('deadline-completed','deadline-pending'):
        nested_entry(m,future=changed=='deadline-completed')
        until(m,HIGH_PC if changed=='deadline-pending' else HIGH_PC+2,budget=30,quantum=1000)
    elif changed=='shifted-receipt':selected(m,'first')
    else:
        build_nested_source0(m,POLL)
        if changed=='retired-history':finish(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    # The unmodified current archive must be valid; only the old identity is
    # incompatible with the new native provenance (receipt case below excepted).
    assert protected(load_state(m,tmp_path/'current.ppst'))==protected(m)
    previous_identity(m,manifest)
    if changed=='shifted-receipt':
        a=object_node(manifest['graph'],SOURCE)['attrs']
        pairs=manifest['graph']['nodes'][a['receipt']['ref']]['items']
        next(pair for pair in pairs if pair[0]=='sp')[1]-=4
    path=tmp_path/'CONTROLLED-old-label-new-geometry.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *args:pytest.fail('old label admitted new IRQ geometry to mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before
