"""Window v1 metadata is controlled archive input, never replayed guest work."""
from copy import deepcopy
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants

import pytest

from ot756 import state
from ot756.window_config import CONTROL, ENABLE, RANGE_STORES, WindowConfig
from phoneemu.savestates import StateGraph, _identity, _json, _matches_identity, load_state, save_state
from ot756_sim_state_helpers import legacy_projection
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture, write_fixture, object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_f804_state import (configured, EXPECTED_CATALOG, PRIOR_CURRENT, PREVIOUS_GIF,
    PREVIOUS_NOR, PRE_BATTERY, PREVIOUS_FULL)

WINDOW = 'ot756.window_config.WindowConfig'
PATH = [['attr','board'],['attr','window_config']]


def old_fields(stage):
    """Explicit old scalar inputs; these do not claim native startup execution."""
    phase, step = ('control',0) if stage == 'control' else ('done',5) if stage == 'done' else ('range',int(stage[-1]))
    config = {ENABLE:1 if phase == 'done' else 0}
    if phase != 'control':
        config[CONTROL] = 0x11
        config.update((a,v) for a,v,_ in RANGE_STORES[:min(step,4)])
    return dict(configuration=config,phase=phase,step=step,
        pending={'old':0} if stage == 'pending4' else None,
        owner=dict(sp=0x2A10,frame=bytes(0x50),outer=bytes(0x10),token=0)
              if phase == 'range' and step else None,
        control_token=None if phase == 'control' else 0,
        retired_control_sp=None if phase == 'control' else 0x2A00,
        retired_range_sp=0x2A10 if phase == 'done' else None)


def declare_old(manifest, blobs, machine, fields=None):
    legacy_projection(machine,manifest)
    values=old_fields('control') if fields is None else fields
    attrs=object_node(manifest['graph'],WINDOW)['attrs']
    assert set(attrs)=={'machine','configuration'}
    # Retain the captured current dictionary node and its exact item order.
    bank=manifest['graph']['nodes'][attrs['configuration']['ref']]
    assert dict(bank['items'])==values['configuration']
    encoder=StateGraph(state);encoder.nodes=manifest['graph']['nodes'];encoder.blobs=blobs
    for key,value in values.items():
        if key!='configuration':attrs[key]=encoder.encode(value,(*PATH,['attr',key]))
    manifest['blobs']={name:dict(bytes=len(data),sha256=sha256(data).hexdigest()) for name,data in blobs.items()}
    manifest['identity']['configuration_sha256']=sha256(_json(state._before_window_configuration(state.configuration(machine)))).hexdigest()


@pytest.mark.parametrize('available',(False,True))
@pytest.mark.parametrize('battery',(False,True))
def test_all_previous19_or8_complete_identities_are_exact_and_one_is_appended(available,battery):
    m=configured(available,battery);current=state._before_nested_irq_configuration(state._before_card_transport_configuration(state.configuration(m)));variants=before_sound_variants(m)
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    key=str(available).lower()
    expected=[*EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key],PREVIOUS_NOR[key],
              PRE_BATTERY[key],PREVIOUS_FULL[available,battery]]
    assert [sha256(_json(c)).hexdigest() for c in variants[:-10]]==expected
    assert len(variants)==(18 if available else 29)
    assert variants[-10]==state._before_window_configuration(current)
    assert {k for k in current if current[k]!=variants[-10][k]}=={'window_config_policy'}
    for c in variants:
        assert _matches_identity(m,state,dict(_identity(m,state),configuration_sha256=sha256(_json(c)).hexdigest()))


@pytest.mark.parametrize('stage',('control','range0','range2','range4','pending4','done'))
def test_typed_old_stage_preserves_every_stored_word_and_all_guest_state(controlled_library,tmp_path,stage):
    m=controlled_library;fields=old_fields(stage);m.board.window_config.configuration=deepcopy(fields['configuration'])
    manifest,blobs=capture(m,tmp_path/'current.ppst');declare_old(manifest,blobs,m,fields)
    path=tmp_path/'CONTROLLED-old-window.ppst';write_fixture(path,manifest,blobs)
    before=protected(m);clone=load_state(m,path)
    assert clone is not m and protected(clone)==before==protected(m)
    assert vars(clone.board.window_config).keys()=={'machine','firmware','configuration'}
    assert clone.board.window_config.configuration==fields['configuration']
    assert not hasattr(clone,'_legacy_window_restore')
    current=tmp_path/'current-resave.ppst';saved=save_state(clone,current)
    assert saved['identity']==_identity(clone,state)
    assert protected(load_state(clone,current))==before


def test_old_metadata_validation_reads_no_expired_frame_or_code(controlled_library,tmp_path,monkeypatch):
    m=controlled_library;fields=old_fields('pending4');m.board.window_config.configuration=deepcopy(fields['configuration'])
    manifest,blobs=capture(m,tmp_path/'current.ppst');declare_old(manifest,blobs,m,fields)
    replacement=state.construct(m)
    monkeypatch.setattr(replacement,'read',lambda *args:pytest.fail('legacy scalar validation reopened RAM'))
    state._window_saved_schema(replacement,manifest,blobs,old=True)
    assert replacement._legacy_window_restore is True
    assert replacement.board.window_config.configuration=={ENABLE:0}


@pytest.mark.parametrize('changed',('missing-config','old-field','machine-bool','foreign-machine','duplicate-object',
    'config-alias','foreign-config-path','hidden-data','missing-enable','unknown-field','bool-value','wide-value',
    'float-key','duplicate-key','excluded-marker'))
def test_current_schema_rejects_before_mapping_and_preserves_live_state(controlled_library,tmp_path,monkeypatch,changed):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst');nodes=manifest['graph']['nodes']
    a=object_node(manifest['graph'],WINDOW)['attrs'];bank=nodes[a['configuration']['ref']]
    if changed=='missing-config':del a['configuration']
    elif changed=='old-field':a['phase']='control'
    elif changed=='machine-bool':a['machine']={'ref':False}
    elif changed=='foreign-machine':a['machine']=object_node(manifest['graph'],'ot756.machine.OT756Machine')['attrs']['board']
    elif changed=='duplicate-object':nodes.append(deepcopy(object_node(manifest['graph'],WINDOW)))
    elif changed=='config-alias':object_node(manifest['graph'],'ot756.board.Board')['attrs']['configuration']=a['configuration']
    elif changed=='foreign-config-path':bank['path']=[['attr','unowned']]
    elif changed=='hidden-data':nodes.append(dict(kind='dict',path=PATH+[['attr','hidden']],items=[]))
    elif changed=='missing-enable':bank['items']=[]
    elif changed=='unknown-field':bank['items'].append([0x06004848,0])
    elif changed=='bool-value':bank['items'][0][1]=False
    elif changed=='wide-value':bank['items'][0][1]=0x10000
    elif changed=='float-key':bank['items'][0][0]=float(ENABLE)
    elif changed=='duplicate-key':bank['items'].append(deepcopy(bank['items'][0]))
    else:object_node(manifest['graph'],'ot756.machine.OT756Machine')['attrs']['_legacy_window_restore']=True
    path=tmp_path/'CONTROLLED-invalid-current.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *args:pytest.fail('bad window schema reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('missing-phase','extra-field','step-bool','wrong-backing','token-bool','owner-sp-bool','bad-retired-sp','bad-captured-bytes'))
def test_old_metadata_is_validated_before_it_can_be_discarded(controlled_library,tmp_path,monkeypatch,changed):
    m=controlled_library;fields=old_fields('range2');m.board.window_config.configuration=deepcopy(fields['configuration'])
    manifest,blobs=capture(m,tmp_path/'current.ppst');declare_old(manifest,blobs,m,fields)
    nodes=manifest['graph']['nodes'];a=object_node(manifest['graph'],WINDOW)['attrs'];owner=nodes[a['owner']['ref']]
    if changed=='missing-phase':del a['phase']
    elif changed=='extra-field':a['extra']=0
    elif changed=='step-bool':a['step']=True
    elif changed=='wrong-backing':nodes[a['configuration']['ref']]['items'][-1][1]^=1
    elif changed=='token-bool':a['control_token']=False
    elif changed=='owner-sp-bool':next(pair for pair in owner['items'] if pair[0]=='sp')[1]=False
    elif changed=='bad-retired-sp':a['retired_range_sp']=0x2A10
    else:next(pair for pair in owner['items'] if pair[0]=='frame')[1]={'blob':'missing','mutable':False}
    path=tmp_path/'CONTROLLED-invalid-old.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *args:pytest.fail('bad old metadata reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_replacement_marker_is_excluded_and_unsaveable(controlled_library,tmp_path):
    m=controlled_library;m._legacy_window_restore=True
    graph=StateGraph(state).capture(m)
    assert '_legacy_window_restore' not in object_node(graph,'ot756.machine.OT756Machine')['attrs']
    with pytest.raises(ValueError,match='address-field schema migration'):save_state(m,tmp_path/'blocked.ppst')
    assert not (tmp_path/'blocked.ppst').exists()
    del m._legacy_window_restore
