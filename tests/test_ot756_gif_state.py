"""GIF graph ownership and exact pre-component replacement compatibility.

Controlled scalar sessions below model a completed GIF descriptor, not a native
allocation, callback, boot or display. All CPU/RAM/NOR/work remains protected
through the ordinary returned replacement and current resave APIs.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import struct
from types import SimpleNamespace

from ot756_sound_state_helpers import before_sound_variants

import pytest

from test_ot756_mailbox_rx_state import project_legacy_window

from ot756 import state
from ot756.profile import OT756Profile
from ot756.rom_gif import ARENA_SIZE,SESSION_FIELDS
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from ot756_sim_state_helpers import legacy_projection
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import (capture,write_fixture,object_node,
    remove_pristine_gif,before_gif_configuration)
from test_ot756_mailbox_transport_state import protected
from test_ot756_queued_ack_state import EXPECTED_CATALOG
from test_ot756_queued_timer_mixed_ack import mixed_retirements

GIF='ot756.rom_gif.GifLibrary'
MACHINE='ot756.machine.OT756Machine'
PRIOR_CURRENT={'false':'4748026b6ee4e9b0fe0ccb66b482863ced1f280dd6381921f5ecf2ee21f4576e',
               'true':'f1c32ce62dc6f10e7301340719809f64f829294faf1f27937d0fd5df3314e903'}


def old_identity(m,manifest):
    legacy_projection(m,manifest)
    config=before_gif_configuration(m)
    assert config==before_sound_variants(m)[:-1][-15]
    manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()
    project_legacy_window(manifest['graph'])


def controlled_session(m):
    """Explicit scalar/parser and ordinary RAM inputs; no allocator is claimed."""
    pointer,user,error=0x50000,0x51000,0x51004
    colors=b'\x00\x00\x00\xff\xff\xff'
    data=b'GIF89a\x01\x00\x01\x00\x80\x00\x00'+colors
    # Controlled native allocator metadata: live tag/size, page/class, used-list
    # backlink and trailer. This exercises the real lease validator, without
    # mocking it or claiming that the guest allocator ran in this fixture.
    header=pointer-0x14;page=header&~0xFFF;cls,previous=0x53000,0x53100
    m.write(page,bytes(0x10));m.write(page,b'\xAA\x3B')
    m.write(page+0xC,struct.pack('<I',cls));m.write(cls,bytes(0x28))
    m.write(cls+0x20,struct.pack('<I',ARENA_SIZE+2));m.write(previous,bytes(8))
    m.write(previous+4,struct.pack('<I',header))
    m.write(header,struct.pack('<HH4I',0x3CBC,ARENA_SIZE,0,previous,0,0))
    m.write(pointer,bytes(ARENA_SIZE));m.write(pointer+ARENA_SIZE,b'\xBC\x3C');m.write(user,bytes(8))
    m.write(pointer,struct.pack('<5I',1,1,1,0,pointer+0x40))
    m.write(pointer+0x34,struct.pack('<I',user))
    m.write(pointer+0x40,struct.pack('<3I',2,1,pointer+0x4C)+colors)
    session=dict(pointer=pointer,user_data=user,callback=0x03B756D9,error_pointer=error,
        data=data,position=len(data),phase='record',descriptor=None,descriptor_offset=None,
        raster=b'',raster_cursor=0,header=dict(width=1,height=1,packed=0x80,background=0,aspect=0,colors=colors),freed_maps=[])
    assert set(session)==SESSION_FIELDS
    box=m.gif_library;box.sessions[pointer]=session;box.calls=1;box.bytes_read=len(data)
    box.history.append(dict(operation='DGifOpen',result=pointer,error=0,pointer=pointer))
    m.rom_library._image();box.validate_state()
    return m


@pytest.mark.parametrize('stage',('pristine','mixed'))
def test_exact_pre_gif_archive_keeps_all_guest_state_and_empty_constructor(controlled_library,tmp_path,stage):
    m=controlled_library if stage=='pristine' else mixed_retirements(controlled_library)
    manifest,blobs=capture(m,tmp_path/'current.ppst');remove_pristine_gif(manifest['graph']);old_identity(m,manifest)
    path=tmp_path/'CONTROLLED-pre-GIF.ppst';write_fixture(path,manifest,blobs)
    before=protected(m);clone=load_state(m,path)
    assert clone is not m and protected(clone)==before and protected(m)==before
    assert clone.gif_library.machine is clone and vars(clone.gif_library)==dict(
        machine=clone,calls=0,bytes_read=0,sessions={},active=None,history=clone.gif_library.history)
    assert not clone.gif_library.history and clone.gif_library.history.maxlen==32
    saved=save_state(clone,tmp_path/'current-resave.ppst')
    assert saved['identity']==_identity(clone,state)
    assert object_node(saved['graph'],GIF)['attrs']['active'] is None
    assert protected(load_state(clone,tmp_path/'current-resave.ppst'))==before


@pytest.mark.parametrize('session',(False,True),ids=('empty','controlled-completed-session'))
def test_current_complete_component_roundtrip_preserves_every_graph_value(controlled_library,tmp_path,session):
    m=controlled_session(controlled_library) if session else controlled_library
    before=protected(m);path=tmp_path/'current-GIF.ppst';manifest=save_state(m,path)
    assert set(object_node(manifest['graph'],GIF)['attrs'])==state._GIF_FIELDS
    clone=load_state(m,path)
    assert clone is not m and protected(clone)==before and protected(m)==before
    assert clone.gif_library.sessions==m.gif_library.sessions


@pytest.mark.parametrize('changed',('missing-component','missing-field','extra-field','bool-counter',
    'backref-bool','foreign-backref','sessions-alias','history-shape','active','hidden-node',
    'old-component-present','old-hidden-node','foreign-policy','context-data'))
def test_foreign_or_unfinished_gif_schema_rejects_before_memory_and_adoption(controlled_library,tmp_path,changed):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst');graph=manifest['graph']
    root=object_node(graph,MACHINE)['attrs'];box=object_node(graph,GIF);values=box['attrs']
    if changed=='missing-component':del root['gif_library']
    elif changed=='missing-field':del values['active']
    elif changed=='extra-field':values['firmware_cache']=None
    elif changed=='bool-counter':values['calls']=False
    elif changed=='backref-bool':values['machine']={'ref':False}
    elif changed=='foreign-backref':values['machine']=deepcopy(root['board'])
    elif changed=='sessions-alias':values['sessions']=deepcopy(object_node(graph,'ot756.board.Board')['attrs']['configuration'])
    elif changed=='history-shape':graph['nodes'][values['history']['ref']]['maxlen']=31
    elif changed=='active':values['active']=True
    elif changed=='hidden-node':graph['nodes'].append(deepcopy(box))
    elif changed=='old-component-present':old_identity(m,manifest)
    elif changed=='old-hidden-node':
        hidden=deepcopy(box);remove_pristine_gif(graph);graph['nodes'].append(hidden);old_identity(m,manifest)
    elif changed=='foreign-policy':
        config=state.configuration(m);config['gif_library_policy']='foreign-GIF'
        manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()
        project_legacy_window(manifest['graph'])
    else:
        graph['nodes'][values['sessions']['ref']]['items']=[[0x50000,{'context':manifest['cpu']}]]
    path=tmp_path/'CONTROLLED-invalid-GIF.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    original=deepcopy(manifest)
    with pytest.raises(ValueError):state._mailbox_prepare_schema(m,manifest)
    assert manifest==original and protected(m)==before
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('pending',(False,True),ids=('active-native-callback','pending-import'))
def test_native_roundtrip_is_intentionally_unsaveable(controlled_library,tmp_path,pending):
    m=controlled_library
    if pending:m.pending=('rom_gif',{'address':0x03C01670})
    else:m.gif_library.active={'stage':'read'}
    before=protected(m);path=tmp_path/'UNFINISHED-GIF.ppst'
    with pytest.raises(ValueError,match='GIF|unfinished'):save_state(m,path)
    assert not path.exists() and protected(m)==before


@pytest.mark.parametrize('field',('calls','sessions'))
def test_old_schema_cannot_retain_nonpristine_constructor_state(controlled_library,tmp_path,field):
    m=controlled_library;manifest,_=capture(m,tmp_path/'current.ppst')
    remove_pristine_gif(manifest['graph']);old_identity(m,manifest)
    if field=='calls':m.gif_library.calls=1
    else:m.gif_library.sessions[0x50000]={}
    before=protected(m)
    with pytest.raises(ValueError,match='pristine'):state._gif_saved_schema(m,manifest,old=True)
    assert protected(m)==before


@pytest.mark.parametrize('available',(False,True))
def test_complete_previous_catalog_is_byte_exact_and_only_one_core_is_appended(available):
    m=SimpleNamespace(profile=replace(OT756Profile(),virtual_external_port=available),
        firmware=SimpleNamespace(sha256='a'*64),cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    variants=before_sound_variants(m);key=str(available).lower()
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    assert [sha256(_json(c)).hexdigest() for c in variants[:-14]]==[*EXPECTED_CATALOG[key],PRIOR_CURRENT[key]]
    assert len(variants)==(18 if available else 29)
    assert all('gif_library_policy' not in c for c in variants[:-14])
    assert variants[-11]['gif_library_policy']==state.configuration(m)['gif_library_policy']
    identity=_identity(m,state)
    for candidate in variants:
        assert _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(candidate)).hexdigest()))
    wrong=before_gif_configuration(m);wrong['source0_timer_policy']=state._QUEUED_ACK_OLD_POLICIES['source0_timer_policy']
    assert not _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(wrong)).hexdigest()))
