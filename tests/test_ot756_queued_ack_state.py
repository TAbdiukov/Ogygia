"""Exact old queued-ACK schema completion; no archive, CPU or time repair.

Current saves lose only the new redundant scalar in these controlled legacy
projections. All existing CPU, RAM, NOR, clocks, causes and graph data survive
normal returned replacement and current resave. No ACK or event is invented.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

from ot756_sound_state_helpers import before_sound_variants

import pytest
from ot756_sim_state_helpers import legacy_projection

from test_ot756_mailbox_rx_state import project_legacy_window

from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node,remove_pristine_gif,DSP,SOURCE0
from test_ot756_mailbox_transport_state import protected
from test_ot756_queued_timer_mixed_ack import mixed_retirements

KEY='queued_acknowledged_generation'
QUEUED='ot756.queued_timer.QueuedTimerCounter'
# Complete composition hashes pinned from revision9f46cb6, before this policy
# bump, using default profile stubs only. The last item is that old current
# configuration; no emulator or runtime checkpoint supplied these identities.
EXPECTED_CATALOG = {'false': ['492b69d177698ae6f466ad0e432c9905bf096cdce659441fd77750afa582e764', '4c2ed5f5928529a91ef5a3adcdac41df462dd7e6b353717ce9c169693fc81afa', '78762ffc6a89aaf86f67a2ba887146b031ba1cfb2b59fc4a4c40baf085cc134c', 'a0283ecfe6375b4eff9b22d398e03e7fa503a257be389cb7abbd1320d3bfc1fe', '111f82dade9a0b4d278f96b37b4f5bab56134aef01554caf523eb20ac44a6b82', '6906f356390750c00774d3dcd2388cdbab138d73deed7ec35d365f7492942065', '31a5df49aba01994d5ee863ac74a8913632bbdd2d53b0c567e6ace1038f65419', '54ac5dbd5a2deae03e8998da5e34ed12382d3881e5652fb54f66bf65d037f5a1', '81477e19cddb4bed791b076550b84be1354a211421f3b246431ef9fd0f803835', 'bb7d3c8b4ba20e2ee59b80cd644463f3491cead60f2a4f6789757bf6cb925cb2', '0dd2b22461b825dc23bb8fed3b42cff19293a7cc32eba663c0663070d3dc1e71', 'f4f00c949aa39eb52de6450710db0508aa8a916f9dd69f2ea18aff34c01582d3', '3ff9c995395f2ff3663774cbe94a0d968bf2e7239ae1f7dc354fcd3313b2a96b', 'f926465a3f36bfbe020dc8d5e3b71b336004eaf13a33c2a4790839b39f2a8553'], 'true': ['987cebb888283b7af4d6d1f8c112f104e1bed9f7124dedfda34f1714c8d8fd8e', 'eb24ef5e6d0034c59fe3e4bc89f9a615cfd80db7fc57250910917c5ea1e08b35', '0e3dfcfe6bb2fbb42d637f1903e004fd734f733ee2db56700aa83e945085e6af']}


def old_identity(m,manifest):
    config=before_sound_variants(m)[:-1][-16]
    assert config['dsp_mailbox_policy']=='ot756-general-mailbox-transport-v4'
    assert all(config[k]==v for k,v in state._QUEUED_ACK_OLD_POLICIES.items())
    manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()
    project_legacy_window(manifest['graph'])


def project_old(m,manifest):
    legacy_projection(m,manifest)
    remove_pristine_gif(manifest['graph'])
    source=object_node(manifest['graph'],SOURCE0)['attrs']
    queued=object_node(manifest['graph'],QUEUED)['attrs']
    assert source[KEY]==state._legacy_queued_ack_value(source,queued)
    del source[KEY]
    # DSPv4's31 fields are current here, including bank and request proofs.
    assert state._DSP_TRANSPORT_FIELDS<=set(object_node(manifest['graph'],DSP)['attrs'])
    old_identity(m,manifest)


def future_program(m):
    from test_ot756_deadline18_active import queued_program_on_same_handler,finish_source1,advance_all
    from test_ot756_frame_clock import first_status
    clock=m.board.frame_clock
    advance_all(m,clock.arm['ticks']+(clock.frames+1)*1024-m.board.timers.elapsed_ticks)
    from ot756.sound import link_inactive
    assert m.board.sound.pristine() and link_inactive(getattr(m.board,'external_link',None))
    first_status(m);queued_program_on_same_handler(m,2);finish_source1(m)
    assert m.board.queued_timer.writes==3 and m.board.queued_timer.due is None
    assert m.board.queued_timer.active['generation']==3
    assert m.board.source0_timer.phase=='idle'
    return m


@pytest.mark.parametrize('stage',('pristine','mixed','future'))
def test_old_v6_closed_owners_restore_exact_scalar_and_resave_current(controlled_library,tmp_path,stage):
    m=controlled_library if stage=='pristine' else mixed_retirements(controlled_library)
    if stage=='future':future_program(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst');project_old(m,manifest)
    old=tmp_path/'CONTROLLED-v6-qv2.ppst';write_fixture(old,manifest,blobs)
    before=protected(m);ack=m.board.queued_timer.acknowledged_generation
    # The newly added inactive Sound provider is absent from this old graph. Its replacement
    # adopts the archived timer origin; all previous graph/CPU/blob data and
    # the still-live source remain exact. A pristine source may legitimately lag.
    expected=deepcopy(before)
    new_sound=object_node(expected[2],'ot756.sound.SoundChip')['attrs']
    new_sound.update(last_ticks=m.board.timers.elapsed_ticks,last_epoch=m.board.timers.epochs)
    clone=load_state(m,old)
    assert clone is not m and protected(clone)==expected and protected(m)==before
    assert clone.board.source0_timer.queued_acknowledged_generation==ack
    assert not hasattr(clone,'_legacy_queued_ack_restore')
    assert not hasattr(clone,'_legacy_dsp_restore')
    path=tmp_path/'current-resave.ppst';saved=save_state(clone,path)
    assert saved['identity']==_identity(clone,state)
    assert object_node(saved['graph'],SOURCE0)['attrs'][KEY]==ack
    assert protected(load_state(clone,path))==expected


@pytest.mark.parametrize('changed',('current-missing','old-field-present','old-active-source',
    'old-pending-queue','old-due-queue','old-ack-mismatch','old-serviced-zero','old-bool-ack',
    'old-q-backref-bool','old-source-field','host-marker','old-bus'))
def test_wrong_schema_or_unfinished_old_owner_rejects_without_live_adoption(controlled_library,tmp_path,changed):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst')
    graph=manifest['graph'];source=object_node(graph,SOURCE0)['attrs']
    queued=object_node(graph,QUEUED)['attrs'];root=object_node(graph,'ot756.machine.OT756Machine')['attrs']
    if changed=='current-missing':del source[KEY]
    elif changed=='host-marker':root['_legacy_queued_ack_restore']=True
    else:
        if changed!='old-field-present':project_old(m,manifest)
        else:
            legacy_projection(m,manifest)
            old_identity(m,manifest)
        if changed=='old-active-source':source['phase']='due'
        elif changed=='old-pending-queue':queued['pending']=True
        elif changed=='old-due-queue':queued['due']=True
        elif changed=='old-ack-mismatch':queued['acknowledged_generation']=queued['writes']=1
        elif changed=='old-serviced-zero':source['generation']=queued['acknowledged_generation']=queued['writes']=1
        elif changed=='old-bool-ack':source['generation']=queued['acknowledged_generation']=True;queued['writes']=1;source['serviced']=1
        elif changed=='old-q-backref-bool':queued['machine']={'ref':False}
        elif changed=='old-source-field':source['unexpected_old_field']=0
        elif changed=='old-bus':root['device_transaction']=True
    path=tmp_path/'CONTROLLED-invalid-ack-schema.ppst';write_fixture(path,manifest,blobs)
    before=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_current_ack_mirror_corruption_cannot_adopt_a_replacement(controlled_library,tmp_path):
    m=mixed_retirements(controlled_library);manifest,blobs=capture(m,tmp_path/'current.ppst')
    object_node(manifest['graph'],SOURCE0)['attrs'][KEY]=1
    path=tmp_path/'CONTROLLED-current-wrong-ack.ppst';write_fixture(path,manifest,blobs)
    before=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_pending_host_ack_completion_marker_is_unsaveable(controlled_library,tmp_path):
    m=controlled_library;m._legacy_queued_ack_restore=True;before=protected(m)
    path=tmp_path/'UNFINISHED-ACK-SCHEMA.ppst'
    with pytest.raises(ValueError,match='ACK schema migration'):save_state(m,path)
    assert not path.exists() and protected(m)==before and m._legacy_queued_ack_restore is True
    del m._legacy_queued_ack_restore


@pytest.mark.parametrize('available',(False,True))
def test_prior_catalog_values_order_and_single_append_are_exact(available):
    m=SimpleNamespace(profile=replace(OT756Profile(),virtual_external_port=available),
        firmware=SimpleNamespace(sha256='a'*64),cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    current=state.configuration(m);variants=before_sound_variants(m)
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    assert [sha256(_json(c)).hexdigest() for c in variants[:-15]]==EXPECTED_CATALOG[str(available).lower()]
    assert len(variants)==(18 if available else 29)
    identity=_identity(m,state)
    for key,value in state._QUEUED_ACK_OLD_POLICIES.items():
        mixed=deepcopy(current);mixed[key]=value
        assert not _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(mixed)).hexdigest()))


def test_derivation_is_scalar_pure_and_does_not_require_no_future_program():
    source=dict(phase='idle',event=None,handler=None,inputs=None,ack=None,kind=None,counter_program=None,generation=34,serviced=29)
    queued=dict(pending=None,due=None,writes=35,acknowledged_generation=34,active={'generation':35})
    before=deepcopy((source,queued))
    assert state._legacy_queued_ack_value(source,queued)==34 and (source,queued)==before
