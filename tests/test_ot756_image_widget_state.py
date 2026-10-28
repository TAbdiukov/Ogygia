"""Stateless shared image-layout policy keeps every preceding archive identity."""
from dataclasses import replace
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import pytest

from ot756 import state
from ot756.image_widget import POLICY
from ot756.profile import OT756Profile
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from test_ot756_external_link_state import capture,write_fixture,protected
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from ot756_jpeg_state_helpers import before_camera_video_variants,legacy_camera_video_projection

# Captured before the stateless layout extension; all earlier JPEG-v2 cores.
PREVIOUS={(False, False, False): (7,
                         '3c098782b58487df502fa4070545061b7a570b3a18162d0e9ef6b56062cbc8f5',
                         '75586ea2194f50c02b402a0911483e247e4cd2830575cb84f58adcabd2240d35'),
 (False, False, True): (38,
                        '071f20e442c014efa15419817dbd8e5fbdf10f7e208d21f74f8907166e3c65b6',
                        'dcb310c180254640cd957bb52ed92f7b139a744b966b5a66be8c86dfe36d16db'),
 (False, True, False): (7,
                        '50894320065bf2c1f7610ec35f4a8338425156d75bfc8ef3bea85ef53d7e9463',
                        '89e57fe4f28a949d023b07010f214de9eb1021bb5d1d78f368981553795eef76'),
 (False, True, True): (9,
                       '7900297120333efd7c46d5adc26fd4e038e38b652036d0778561c15f6b11c777',
                       '4f7b6090eba1ca314c281acf8c5473327beb70cdb36dff02ca898c184ec358f2'),
 (True, False, False): (10,
                        '65f886d873bd5491f53201c32033287c8b0ebca2e71decaaf079f203d7348c23',
                        '89f2cd6ab6be02ef1a087ef8c0b9a1c5afbcc90aa526316a0c7ccf68ffcb64a7'),
 (True, False, True): (30,
                       'c637c06d2d710685a6bfe720affb4898ec93d10136572113ba937db84cbafc0d',
                       'b0a92f9611a79f725089bbc74f865ff9d82a9275a5dd3b4d1a91cbf04309f921'),
 (True, True, False): (10,
                       'c34b2fc6b6195926de034bec83fdb67e9a95583172d7c37e14c8520d0649ae16',
                       'bf2f7efb4d46a45fb496e8919f54af9c3211ea25714b559d82298edc0f9dcaca'),
 (True, True, True): (12,
                      '945587971e2a70354c97821b8fb95ba5dd08a34306f0da21624dfa393545b548',
                      'c51cfd233022da7e20b8309d06918a5b1a68878cd2b4a9b90e923710e2edf25b')}


@pytest.mark.parametrize('external',(False,True))
@pytest.mark.parametrize('corrected',(False,True))
@pytest.mark.parametrize('sound',(False,True))
def test_exact_complete_preceding_catalog_and_core_are_retained(external,corrected,sound):
    profile=replace(OT756Profile(),virtual_external_port=external,virtual_sound=sound,
        virtual_frame_timebase='counter32768'if corrected else'legacy1024',
        virtual_epoch_policy='instruction-budget'if corrected else'legacy-yields')
    machine=SimpleNamespace(profile=profile,firmware=SimpleNamespace(sha256='a'*64),
        cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    current=state._before_camera_video_configuration(state.configuration(machine))
    variants=before_camera_video_variants(machine)
    count,catalog,core=PREVIOUS[external,corrected,sound]
    assert current['image_widget_layout_policy']==POLICY
    assert len(variants)==count+1
    assert sha256(_json(variants[:-1])).hexdigest()==catalog
    assert sha256(_json(variants[-1])).hexdigest()==core
    assert variants[-1]==state._before_image_widget_layout_configuration(current)
    assert all('image_widget_layout_policy'not in value for value in variants)
    identity=_identity(machine,state)
    for config in variants:
        assert _matches_identity(machine,state,dict(identity,configuration_sha256=sha256(_json(config)).hexdigest()))


def predecessor(machine,manifest):
    legacy_camera_video_projection(machine,manifest)
    previous=state._before_image_widget_layout_configuration(state.configuration(machine))
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()


@pytest.mark.parametrize('legacy',(False,True))
def test_stateless_current_and_preceding_archive_roundtrip_keeps_cpu_graph_blobs(controlled_library,tmp_path,legacy):
    machine=controlled_library;manifest,blobs=capture(machine,tmp_path/'source.ppst')
    current_graph=deepcopy(manifest['graph'])
    if legacy:predecessor(machine,manifest)
    source=tmp_path/'input.ppst';write_fixture(source,manifest,blobs)
    before=protected(machine);clone=load_state(machine,source)
    try:
        assert protected(clone)==before==protected(machine)
        saved,again=capture(clone,tmp_path/'again.ppst')
        assert saved['cpu']==manifest['cpu']and saved['cpu_adapter']==manifest['cpu_adapter']
        assert saved['graph']==current_graph and again==blobs
        assert saved['identity']==_identity(clone,state)
    finally:state.dispose(clone)


@pytest.mark.parametrize('legacy',(False,True))
def test_pending_layout_assist_rejects_before_memory_preparation(controlled_library,tmp_path,monkeypatch,legacy):
    machine=controlled_library;manifest,blobs=capture(machine,tmp_path/'source.ppst')
    if legacy:predecessor(machine,manifest)
    graph=manifest['graph'];root=graph['nodes'][graph['root']['ref']]['attrs']
    root['pending']={'ref':len(graph['nodes'])}
    graph['nodes'].append(dict(kind='tuple',path=[['attr','pending']],items=['image_widget_layout',None]))
    source=tmp_path/'unfinished.ppst';write_fixture(source,manifest,blobs)
    before=protected(machine)
    def forbidden(*args,**kwargs):pytest.fail('Pending layout assist reached memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError,match='unfinished.*image-widget'):load_state(machine,source)
    assert protected(machine)==before


def test_pending_layout_assist_is_unsaveable(controlled_library,tmp_path):
    machine=controlled_library;machine.pending=('image_widget_layout',{'widget':0x50000})
    before=protected(machine);target=tmp_path/'unfinished.ppst'
    with pytest.raises(ValueError,match='unfinished'):save_state(machine,target)
    assert not target.exists()and protected(machine)==before
