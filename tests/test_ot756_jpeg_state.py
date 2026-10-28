"""JPEG ownership, dormant predecessor adoption and strict current archives."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import pytest

from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from ot756_jpeg_state_helpers import legacy_jpeg_projection,before_jpeg_abort_variants
from test_ot756_external_link_state import capture,write_fixture,protected
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401

# Read before the JPEG extension. These catalog hashes include all preceding
# complete v3 external-link cores and retain their original order.
PREVIOUS={
    (False,False):(36,'6663d1be03e8743b8816c774eca4ed1c4fa9e4d336b45782ac2635bd1c200185',
                   'd8e8910f5b4e7ab3d924509196e84c1485a27b4b35e69598829444762d4c0ad8'),
    (False,True):(7,'9631616aff1a8e515861c58f423be9a03761b6b1d1ec013aeaa7b3df03d4c6cb',
                  '0e5b3370984f24110c9d66b5aef5184f8b9be7f5368863bd8ae68a9195fd5c62'),
    (True,False):(28,'41e66c57dc9621dfb61c28ef938dcb8de605ae5f60345b9ba906ad6656983daf',
                  '0cd1ebb7ddb3216623a0d14a9d59627c098279489a5f28f5de12a3c545f87ce7'),
    (True,True):(10,'a7012b4761f38381145763c3199cd19e3783613f471ba61dde2ec604511c6cb8',
                 '40d1d99215f89ea873a74690aa65b4b4e5f4e50f878b1104e74ed244f9b76fb0'),
}


def node(manifest,cls):
    rows=[n for n in manifest['graph']['nodes']if n.get('cls')==cls]
    assert len(rows)==1
    return rows[0]


def predecessor(machine,manifest):
    legacy_jpeg_projection(machine,manifest)
    config=state._before_jpeg_configuration(state.configuration(machine))
    manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()


@pytest.mark.parametrize('external',(False,True))
@pytest.mark.parametrize('corrected',(False,True))
def test_catalog_retains_every_complete_predecessor_and_appends_one_exact_core(external,corrected):
    profile=replace(OT756Profile(),virtual_external_port=external,
        virtual_frame_timebase='counter32768'if corrected else'legacy1024',
        virtual_epoch_policy='instruction-budget'if corrected else'legacy-yields')
    machine=SimpleNamespace(profile=profile,firmware=SimpleNamespace(sha256='a'*64),
        cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    variants=before_jpeg_abort_variants(machine);count,catalog,core=PREVIOUS[external,corrected]
    assert len(variants)==count+1
    assert sha256(_json(variants[:-1])).hexdigest()==catalog
    assert sha256(_json(variants[-1])).hexdigest()==core
    assert all('jpeg_library_policy'not in c for c in variants)
    assert variants[-1]==state._before_jpeg_configuration(state.configuration(machine))
    identity=_identity(machine,state)
    for config in variants:
        old=dict(identity,configuration_sha256=sha256(_json(config)).hexdigest())
        assert _matches_identity(machine,state,old)


def test_dormant_preceding_core_loads_as_constructor_without_any_guest_change(controlled_library,tmp_path):
    machine=controlled_library;manifest,blobs=capture(machine,tmp_path/'current.ppst')
    predecessor(machine,manifest)
    target=tmp_path/'pre-JPEG.ppst';write_fixture(target,manifest,blobs)
    before=protected(machine);clone=load_state(machine,target)
    try:
        assert protected(clone)==before==protected(machine)
        assert clone.jpeg_library.machine is clone
        assert not clone.jpeg_library.calls and not clone.jpeg_library.bytes_read
        assert not clone.jpeg_library.sessions and not clone.jpeg_library.history
        assert clone.jpeg_library.active is None
        saved=save_state(clone,tmp_path/'adopted-current.ppst')
        assert saved['identity']==_identity(clone,state)
        assert node(saved,state._JPEG_CLASS)['attrs']['active']is None
    finally:state.dispose(clone)


def test_current_explicit_component_roundtrip_keeps_entire_cpu_graph_and_blobs(controlled_library,tmp_path):
    machine=controlled_library;before=protected(machine);target=tmp_path/'current.ppst'
    manifest,blobs=capture(machine,target)
    assert set(node(manifest,state._JPEG_CLASS)['attrs'])==state._JPEG_FIELDS
    clone=load_state(machine,target)
    try:
        assert protected(clone)==before==protected(machine)
        saved,again=capture(clone,tmp_path/'again.ppst')
        assert saved['graph']==manifest['graph']and saved['cpu']==manifest['cpu']
        assert saved['cpu_adapter']==manifest['cpu_adapter']and again==blobs
    finally:state.dispose(clone)


@pytest.mark.parametrize('phase',('header','scanning','aborted'))
def test_controlled_native_pool_session_roundtrip_and_resumed_import(controlled_library,tmp_path,phase):
    # These leases are declared synthetic prerequisites. The original import,
    # native term_source and state replacement execute; actual native heap/file
    # ownership has separate application-continuation evidence.
    from test_ot756_rom_jpeg import session,call,discard_controlled_image_pool,CINFO,ROWS,ROW
    machine=session(controlled_library)
    machine.w32(ROWS,ROW)
    if phase!='header':
        call(machine,'start',CINFO)
        for _ in range(128 if phase=='aborted'else 1):
            call(machine,'scanlines',CINFO,ROWS,1)
        if phase=='aborted':
            discard_controlled_image_pool(machine)
            call(machine,'abort',CINFO)
    before=protected(machine);target=tmp_path/(phase+'.ppst')
    manifest,blobs=capture(machine,target);clone=load_state(machine,target)
    try:
        assert protected(clone)==before==protected(machine)
        assert clone.jpeg_library.sessions==machine.jpeg_library.sessions
        saved,again=capture(clone,tmp_path/(phase+'-again.ppst'))
        assert saved['graph']==manifest['graph']and saved['cpu']==manifest['cpu']
        assert saved['cpu_adapter']==manifest['cpu_adapter']and again==blobs
        if phase in('header','scanning'):
            operation='start'if phase=='header'else'scanlines'
            args=(CINFO,)if phase=='header'else(CINFO,ROWS,1)
            assert call(machine,operation,*args)==call(clone,operation,*args)==1
            assert protected(clone)==protected(machine)
    finally:state.dispose(clone)


@pytest.mark.parametrize('change',('missing-component','missing-field','extra-field','bool-counter',
    'foreign-backref','sessions-alias','history-shape','active','hidden-node','old-component',
    'old-hidden-node','foreign-policy','context-payload','pending-import'))
def test_foreign_or_unfinished_archive_rejects_before_memory_preparation(
        controlled_library,tmp_path,monkeypatch,change):
    machine=controlled_library;manifest,blobs=capture(machine,tmp_path/'source.ppst')
    graph=manifest['graph'];root=node(manifest,'ot756.machine.OT756Machine')['attrs']
    box=node(manifest,state._JPEG_CLASS);values=box['attrs']
    if change=='missing-component':del root['jpeg_library']
    elif change=='missing-field':del values['active']
    elif change=='extra-field':values['firmware_cache']=None
    elif change=='bool-counter':values['calls']=False
    elif change=='foreign-backref':values['machine']=deepcopy(root['board'])
    elif change=='sessions-alias':values['sessions']=deepcopy(node(manifest,'ot756.board.Board')['attrs']['configuration'])
    elif change=='history-shape':graph['nodes'][values['history']['ref']]['maxlen']=31
    elif change=='active':values['active']=True
    elif change=='hidden-node':graph['nodes'].append(deepcopy(box))
    elif change=='old-component':
        config=state._before_jpeg_configuration(state.configuration(machine))
        manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()
    elif change=='old-hidden-node':
        hidden=deepcopy(box);predecessor(machine,manifest)
        graph['nodes'].append(hidden)
    elif change=='foreign-policy':
        config=state.configuration(machine);config['jpeg_library_policy']='foreign-JPEG'
        manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()
    elif change=='context-payload':
        graph['nodes'][values['sessions']['ref']]['items']=[[0x50000,{'context':manifest['cpu']}]]
    else:
        root['pending']={'ref':len(graph['nodes'])}
        graph['nodes'].append(dict(kind='tuple',path=[['attr','pending']],items=['rom_jpeg',None]))
    target=tmp_path/(change+'.ppst');write_fixture(target,manifest,blobs)
    before=protected(machine)
    def forbidden(*args,**kwargs):pytest.fail('Invalid JPEG state reached memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError):load_state(machine,target)
    assert protected(machine)==before


@pytest.mark.parametrize('pending',(False,True))
def test_native_continuation_and_pending_import_are_unsaveable(controlled_library,tmp_path,pending):
    machine=controlled_library
    if pending:machine.pending=('rom_jpeg',{'address':0x03C01820})
    else:machine.jpeg_library.active={'stage':'source_fill'}
    before=protected(machine);target=tmp_path/'unfinished.ppst'
    with pytest.raises(ValueError,match='JPEG|unfinished'):save_state(machine,target)
    assert not target.exists()and protected(machine)==before


@pytest.mark.parametrize('field',('calls','bytes_read','sessions','history'))
def test_old_identity_requires_a_pristine_replacement_constructor(controlled_library,tmp_path,field):
    machine=controlled_library;manifest,_=capture(machine,tmp_path/'source.ppst')
    predecessor(machine,manifest)
    box=machine.jpeg_library
    if field in('calls','bytes_read'):setattr(box,field,1)
    elif field=='sessions':box.sessions[0x50000]={}
    else:box.history.append({})
    before=protected(machine)
    with pytest.raises(ValueError,match='pristine'):
        state._jpeg_saved_schema(machine,manifest,old=True)
    assert protected(machine)==before
