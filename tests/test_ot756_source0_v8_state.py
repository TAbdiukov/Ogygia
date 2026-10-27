"""Source0v7/v8 share one selected-event/ACK schema; no load-time reselection.

Original single-demand IRQ fragments establish selected states. Only the exact
complete preceding policy identity changes in these controlled old archives.
The new arbitration policy applies after a later unselected opportunity, never
by editing a saved selected event, cause, native receipt or guest time.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

from ot756_sound_state_helpers import before_sound_variants
from ot756_source0_power_state_helpers import legacy_power_expected

import pytest

from test_ot756_mailbox_rx_state import project_legacy_window

from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from ot756_sim_state_helpers import legacy_projection
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_mailbox_source0_generic import seed,request,enter,finish,native_to,advance,FIRST,POLL
from test_ot756_queued_ack_state import EXPECTED_CATALOG
from test_ot756_gif_state import PRIOR_CURRENT

V7='ot756-general-mailbox-source0-status-frame-v7'
SOURCE='ot756.source0_timer.Source0TimerIRQ'
PREVIOUS_GIF={'false':'875dadc915e56b9c6f4758c7fe77071ab266d60a298299718d2c6d0dfc286396',
              'true':'9ae829ddc29d8e759fd4f7251a1fc6f039189260f227fa38924faac1a310d016'}


def previous_identity(m,manifest):
    legacy_projection(m,manifest)
    config=dict(state._before_battery_configuration(state.configuration(m)),source0_timer_policy=V7,nor_property_policy=state._NOR_PROPERTY_PREVIOUS_POLICY)
    assert config==before_sound_variants(m)[:-1][-14]
    manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()
    project_legacy_window(manifest['graph'])


def selected(m,stage):
    if stage=='idle':return m
    seed(m);request(m)
    if stage!='due':enter(m,FIRST+2 if stage=='first' else POLL)
    if stage=='ack-ready':advance(m)
    # Retire only the controlled until() stop marker; the event is unchanged.
    m.pending=None
    owner=m.board.source0_timer
    # The ordinary run consumes a real board epoch even at the until() stop.
    # Its elapsed epoch makes ACK ready; native input progress remains partial.
    assert owner.phase==('due' if stage=='due' else 'ack-ready')
    if stage!='due':assert owner.last_epoch>owner.handler['first_epoch']
    return m


@pytest.mark.parametrize('stage',('idle','due','first','tail','ack-ready'))
def test_complete_v7_selected_owner_restores_exactly_and_continues_native_ack(controlled_library,tmp_path,stage):
    m=selected(controlled_library,stage);manifest,blobs=capture(m,tmp_path/'current.ppst')
    previous_identity(m,manifest);path=tmp_path/'CONTROLLED-v7.ppst';write_fixture(path,manifest,blobs)
    before=protected(m);event=deepcopy(m.board.source0_timer.event)
    clone=load_state(m,path)
    assert clone is not m and protected(clone)==legacy_power_expected(before) and protected(m)==before
    assert clone.board.source0_timer.event==event
    assert not hasattr(clone,'_legacy_queued_ack_restore')
    current=tmp_path/'current-v8.ppst';saved=save_state(clone,current)
    assert saved['identity']==_identity(clone,state)
    assert state.configuration(clone)['source0_timer_policy']==state._SOURCE0_POWER_CURRENT_POLICY
    current_clone=load_state(clone,current)
    assert protected(current_clone)==legacy_power_expected(before)
    if stage!='idle':
        if stage=='due':enter(current_clone)
        elif stage=='first':native_to(current_clone,POLL)
        finish(current_clone)
        assert current_clone.board.source0_timer.phase=='idle'
        assert current_clone.board.dsp_mailbox.ready_serviced==1
    assert protected(m)==before


@pytest.mark.parametrize('old',(False,True),ids=('current-v8','previous-v7'))
def test_both_policies_require_the_explicit_stable_queued_ack(controlled_library,tmp_path,old):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst')
    if old:previous_identity(m,manifest)
    del object_node(manifest['graph'],SOURCE)['attrs'][state._SOURCE0_QUEUED_ACK_FIELD]
    path=tmp_path/'CONTROLLED-missing-ACK.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_old_selected_event_corruption_is_not_reselected_or_adopted(controlled_library,tmp_path):
    m=selected(controlled_library,'due');manifest,blobs=capture(m,tmp_path/'current.ppst');previous_identity(m,manifest)
    source=object_node(manifest['graph'],SOURCE)['attrs']
    event=manifest['graph']['nodes'][source['event']['ref']]
    pair=next(p for p in event['items'] if p[0]=='generation');pair[1]+=1
    path=tmp_path/'CONTROLLED-invalid-selected-event.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('available',(False,True))
def test_previous15_or4_complete_compositions_and_order_are_unchanged(available):
    m=SimpleNamespace(profile=replace(OT756Profile(),virtual_external_port=available),
        firmware=SimpleNamespace(sha256='a'*64),cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    configs=before_sound_variants(m);key=str(available).lower()
    assert configs[-1]==state._before_bank2_configuration(state.configuration(m))
    configs=configs[:-1]  # Keep the exact pinned pre-bank2 catalog below.
    assert [sha256(_json(c)).hexdigest() for c in configs[:-13]]==[
        *EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key]]
    assert len(configs)==(18 if available else 29)
    assert configs[-14]['source0_timer_policy']==V7
    assert configs[-14]['gif_library_policy']==state.configuration(m)['gif_library_policy']


@pytest.mark.parametrize('mixed',('v8-without-GIF','v7-qv2','v6-qv3'))
def test_schema_compatible_policy_parts_do_not_create_identity_crossproducts(controlled_library,mixed):
    m=controlled_library;config=dict(state.configuration(m));identity=_identity(m,state)
    if mixed=='v8-without-GIF':del config['gif_library_policy']
    elif mixed=='v7-qv2':config.update(source0_timer_policy=V7,queued_timer_policy=state._QUEUED_ACK_OLD_POLICIES['queued_timer_policy'])
    else:config['source0_timer_policy']=state._QUEUED_ACK_OLD_POLICIES['source0_timer_policy']
    assert not _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(config)).hexdigest()))
