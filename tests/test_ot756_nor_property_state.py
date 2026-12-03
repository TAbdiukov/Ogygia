"""NOR-propertyv1/v2 share one scalar service graph and fixed virtual input.

Only the complete historical configuration identity is projected. Controlled
old wrapper history, active Source0 and completed GIF sessions must survive the
normal returned replacement without a field default, phase ban or guest change.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

from ot756_sound_state_helpers import before_sound_variants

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
from test_ot756_nor_property import seed,SITE
from test_ot756_gif_state import controlled_session,PRIOR_CURRENT
from test_ot756_queued_ack_state import EXPECTED_CATALOG
from test_ot756_source0_v8_state import selected,PREVIOUS_GIF
from test_ot756_mailbox_source0_generic import native_to,finish,POLL

NOR='ot756.nor_property.NorPropertyService'
PREVIOUS_NOR={'false':'0b818a1bf3c148251a2a053450108d363948714ffd06c04a158c2a969add39ce',
              'true':'2b9f16d1301332c6040e9f0f6e2a26a7962dd44a1d43789f4726ec9f4bcfcd1d'}


def previous_identity(m,manifest):
    legacy_projection(m,manifest)
    config=dict(state._before_battery_configuration(state.configuration(m)),nor_property_policy=state._NOR_PROPERTY_PREVIOUS_POLICY)
    assert config==before_sound_variants(m)[:-1][-13]
    manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()
    project_legacy_window(manifest['graph'])


def retired_wrapper(m):
    seed(m)
    endpoint=m.nor_property
    endpoint.finish(endpoint.prepare(SITE,2))
    assert endpoint.calls==1 and len(endpoint.history)==1
    return m


@pytest.mark.parametrize('stage',('pristine','old-wrapper-record','active-source0','completed-GIF'))
def test_complete_previous_policy_loads_without_migration_or_lifetime_repair(controlled_library,tmp_path,stage):
    m=controlled_library
    if stage=='old-wrapper-record':retired_wrapper(m)
    elif stage=='active-source0':
        selected(m,'first')
        # This historical handler predates the separate native power-byte sample.
        del m.board.source0_timer.handler['power_native_before']
    elif stage=='completed-GIF':controlled_session(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst');previous_identity(m,manifest)
    path=tmp_path/'CONTROLLED-NORv1.ppst';write_fixture(path,manifest,blobs)
    before=protected(m);clone=load_state(m,path)
    assert clone is not m and protected(clone)==before and protected(m)==before
    assert vars(clone.nor_property)==dict(machine=clone,calls=m.nor_property.calls,history=clone.nor_property.history)
    assert clone.nor_property.history==m.nor_property.history
    assert not hasattr(clone,'_legacy_queued_ack_restore') and not hasattr(clone,'_legacy_dsp_restore')
    current=tmp_path/'current-NORv2.ppst';saved=save_state(clone,current)
    assert saved['identity']==_identity(clone,state)
    assert state.configuration(clone)['nor_property_policy']==state._NOR_PROPERTY_GENERAL_POLICY
    current_clone=load_state(clone,current)
    assert protected(current_clone)==before
    if stage=='active-source0':
        native_to(current_clone,POLL);finish(current_clone)
        assert current_clone.board.source0_timer.phase=='idle'
    assert protected(m)==before


@pytest.mark.parametrize('changed',('bool-count','overlapping-output'))
def test_old_retired_record_corruption_remains_a_pure_failed_replacement(controlled_library,tmp_path,changed):
    m=retired_wrapper(controlled_library);manifest,blobs=capture(m,tmp_path/'current.ppst');previous_identity(m,manifest)
    attrs=object_node(manifest['graph'],NOR)['attrs']
    if changed=='bool-count':attrs['calls']=True
    else:
        nodes=manifest['graph']['nodes'];history=nodes[attrs['history']['ref']]
        record=nodes[history['items'][0]['ref']]
        sp=next(pair[1] for pair in record['items'] if pair[0]=='sp')
        next(pair for pair in record['items'] if pair[0]=='material')[1]=sp
    path=tmp_path/'CONTROLLED-invalid-NOR-record.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('available',(False,True))
def test_all_previous_complete16_or5_configurations_are_byte_exact_and_ordered(available):
    m=SimpleNamespace(profile=replace(OT756Profile(),virtual_external_port=available),
        firmware=SimpleNamespace(sha256='a'*64),cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    configs=before_sound_variants(m);key=str(available).lower()
    assert configs[-1]==state._before_bank2_configuration(state.configuration(m))
    configs=configs[:-1]  # Keep the exact pinned pre-bank2 catalog below.
    assert [sha256(_json(c)).hexdigest() for c in configs[:-12]]==[
        *EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key],PREVIOUS_NOR[key]]
    assert len(configs)==(18 if available else 29)
    assert all(c['nor_property_policy']==state._NOR_PROPERTY_PREVIOUS_POLICY for c in configs[:-12])
    assert configs[-13]['source0_timer_policy']==state._SOURCE0_MULTIPLEX_CURRENT_POLICIES['source0_timer_policy']


@pytest.mark.parametrize('mixed',('new-NOR-old-source0','new-NOR-no-GIF','foreign-policy'))
def test_new_policy_does_not_create_historical_crossproducts(controlled_library,mixed):
    m=controlled_library;config=dict(state.configuration(m));identity=_identity(m,state)
    if mixed=='new-NOR-old-source0':config.update(state._QUEUED_ACK_CURRENT_POLICIES)
    elif mixed=='new-NOR-no-GIF':del config['gif_library_policy']
    else:config['nor_property_policy']='foreign-NOR-property'
    assert not _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(config)).hexdigest()))
