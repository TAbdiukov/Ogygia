"""Camera video grammar state, strict RGB-only provenance and unchanged raw adoption.

Wire fragments use declared post-upload fixture prerequisites, not a native
Video application claim. Original command/read/callback code executes.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import pytest
from ot756 import state,camera
from ot756.profile import OT756Profile
from phoneemu.savestates import _json,_identity,_matches_identity,load_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link import link_machine,start,until,advance_epoch,RETURN  # noqa:F401
from test_ot756_camera import camera_machine,consume_camera_reply,preview_metadata,drain_native,PAYLOAD  # noqa:F401
from test_ot756_external_link_mode_completion import request
from test_ot756_external_link_state import capture,write_fixture,protected
from ot756_jpeg_state_helpers import before_baseline_jpeg_variants

# Exact complete f3e71ed catalogs before the camera video grammar extension.
PREVIOUS={(False, False, False): (8,
                         '933758300a4dc9043759ad50fee6953ff2ba62b19ff0543e31fe65d536b39b9a',
                         '77e30ec57c96633313807850b6ee97f0f675fc24abb6bfadc849d54611ef1b6a'),
 (False, False, True): (39,
                        '70b6c65b9a0a10a371ea554c562981825dbbcd346526c05afc81e4868700bbe0',
                        '24b0332faac0e08f5b7f98c2928cb740b2d8c673f789143e818ec1021b228256'),
 (False, True, False): (8,
                        'eab0fc0c9b7530eb5ab90847495f117b4aa0d1a824ddd9f5cfe4456af3ac0c32',
                        '5fb7dea43b4c5454eaa8fdc95b336521e245eb2a423ad5d786c1dbc9f2f017a2'),
 (False, True, True): (10,
                       'f16d3e17faa6a536789a89e446d1abf2b4c920b69cfab90e113da8882c5f87af',
                       '6247f3af657c0e20190f7850964f0ab265fa247c77663ff53cdde24f46611992'),
 (True, False, False): (11,
                        '455974064aea3b69acec8278d3e615556b2ade20133cf5b85108c193ec348664',
                        'a2cbb1b5d538ed54efaf1e137e7cf4f82104628aeb37c4b02a69d8a5c3aee995'),
 (True, False, True): (31,
                       '29e8f8beecd7c9b7c4f2df1191677619929344cbefc182e609a6a6c31a63fd50',
                       '26f4c4bf36f5f8db6b76f05d806fe5bd255be0eb63c623b9ddaee9d21d668f2c'),
 (True, True, False): (11,
                       'e8b2bd6efbfcbcfd9da966a02379012b05390e5492b83f3a9afd4d899f0f3bcf',
                       '8f291b1be94062ef6764e8920a5b018dd1b97ac0996c42b740fd30b06f8b8210'),
 (True, True, True): (13,
                      '8b8c44cf733be42abde8c96c2975da3516497e5cb4bf99e4059646ed3add858e',
                      '5b576402b09f3587663491722190320be03c88442ae548d614a1c1fcb5655f80')}


@pytest.mark.parametrize('external',(False,True))
@pytest.mark.parametrize('corrected',(False,True))
@pytest.mark.parametrize('sound',(False,True))
def test_camera_v2_keeps_exact_prior_catalog_and_complete_rgb_core(external,corrected,sound):
    profile=replace(OT756Profile(),virtual_external_port=external,virtual_sound=sound,
        virtual_frame_timebase='counter32768'if corrected else'legacy1024',
        virtual_epoch_policy='instruction-budget'if corrected else'legacy-yields')
    m=SimpleNamespace(profile=profile,firmware=SimpleNamespace(sha256='a'*64),
        cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    current=state._before_baseline_jpeg_configuration(state.configuration(m))
    variants=before_baseline_jpeg_variants(m)
    count,catalog,core=PREVIOUS[external,corrected,sound]
    assert len(variants)==count+external
    retained=variants[:-1]if external else variants
    assert sha256(_json(retained)).hexdigest()==catalog
    previous=state._before_camera_video_configuration(current)
    assert sha256(_json(previous)).hexdigest()==core
    if external:
        assert variants[-1]==previous
        assert current['camera_policy']==camera.POLICY==state._CAMERA_VIDEO_CURRENT_POLICY
        assert variants[-1]['camera_policy']==state._CAMERA_VIDEO_PREVIOUS_POLICY
    else:assert current==previous
    identity=_identity(m,state)
    for config in variants:
        assert _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(config)).hexdigest()))


def set_identity(m,manifest,*,keep_deadline=False):
    previous=state._before_camera_video_configuration(state.configuration(m))
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()
    if not keep_deadline:
        next(n for n in manifest['graph']['nodes']if n.get('cls')==state._CAMERA_CLASS)['attrs'].pop('next_frame_ticks')


def frame(m,output,stage):
    request(m,0x20,[1,1,output,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x22,[])
    if stage=='pending':return
    consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    preview_metadata(m,size=24576 if output==0 else 18432,output=output)
    if stage=='partial':
        start(m,0x03BBA336,((0,PAYLOAD),(1,0x1000),(2,16)));until(m,RETURN)
    elif stage=='consumed':drain_native(m)


@pytest.mark.parametrize('output',(0,2))
@pytest.mark.parametrize('stage',('pending','partial','consumed'))
def test_current_video_or_rgb_owned_wire_roundtrip_keeps_cpu_graph_and_every_blob(camera_machine,tmp_path,output,stage):
    m=camera_machine;frame(m,output,stage)
    manifest,blobs=capture(m,tmp_path/'source.ppst');before=protected(m)
    clone=load_state(m,tmp_path/'source.ppst')
    try:
        saved,again=capture(clone,tmp_path/'again.ppst')
        assert protected(clone)==protected(m)==before
        assert saved['cpu']==manifest['cpu']and saved['cpu_adapter']==manifest['cpu_adapter']
        assert saved['graph']==manifest['graph']and again==blobs
    finally:state.dispose(clone)


@pytest.mark.parametrize('stage',('ready','pending','partial','consumed'))
def test_rgb_only_preceding_identity_adopts_without_guest_or_protocol_change(camera_machine,tmp_path,stage):
    m=camera_machine
    if stage!='ready':frame(m,0,stage)
    manifest,blobs=capture(m,tmp_path/'source.ppst')
    expected=deepcopy(manifest['graph'])
    expected_deadline=state._camera_adoption_deadline(vars(m.board.external_link.camera),m.board.timers.elapsed_ticks)
    next(n for n in expected['nodes']if n.get('cls')==state._CAMERA_CLASS)['attrs']['next_frame_ticks']=expected_deadline
    set_identity(m,manifest)
    source=tmp_path/'v1.ppst';write_fixture(source,manifest,blobs);before=protected(m)
    clone=load_state(m,source)
    try:
        saved,again=capture(clone,tmp_path/'again.ppst')
        actual=protected(clone)
        assert protected(m)==before
        assert actual[:2]==before[:2]and actual[3:]==before[3:]
        assert actual[2]==expected
        assert saved['cpu']==manifest['cpu']and saved['cpu_adapter']==manifest['cpu_adapter']
        assert saved['graph']==expected and again==blobs
        assert saved['identity']==_identity(clone,state)
    finally:state.dispose(clone)


@pytest.mark.parametrize('stage',('pending','partial','consumed'))
def test_rgb_only_identity_rejects_yuv_frame_before_memory_preparation(camera_machine,tmp_path,monkeypatch,stage):
    m=camera_machine;frame(m,2,stage)
    manifest,blobs=capture(m,tmp_path/'source.ppst');set_identity(m,manifest)
    source=tmp_path/'forged-v1.ppst';write_fixture(source,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Old RGB identity reached saved-memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError,match='RGB-only.*YUV'):load_state(m,source)
    assert protected(m)==before


@pytest.mark.parametrize('kind',('command','notification'))
def test_rgb_only_identity_rejects_retained_yuv_provenance_even_without_live_frame(camera_machine,tmp_path,monkeypatch,kind):
    m=camera_machine;link=m.board.external_link
    ticks,epoch=m.board.timers.elapsed_ticks,m.board.timers.epochs
    if kind=='command':receipt=dict(kind='command',ticks=ticks,epoch=epoch,opcode=0x20,arguments=[1,1,2,0])
    else:receipt=dict(kind='notification',ticks=ticks,epoch=epoch,channel='event',code=0x23,words=[0,9216,2,0])
    link.history.append(receipt)
    manifest,blobs=capture(m,tmp_path/'current.ppst');set_identity(m,manifest)
    source=tmp_path/'forged-v1.ppst';write_fixture(source,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Old YUV provenance reached saved-memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError,match='RGB-only.*YUV.*provenance'):load_state(m,source)
    assert protected(m)==before


@pytest.mark.parametrize('change',('missing','none','bool','future','v1-new-field'))
def test_deadline_schema_and_clock_join_reject_before_memory_preparation(camera_machine,tmp_path,monkeypatch,change):
    m=camera_machine;frame(m,0,'consumed')
    manifest,blobs=capture(m,tmp_path/'source.ppst')
    attrs=next(n for n in manifest['graph']['nodes']if n.get('cls')==state._CAMERA_CLASS)['attrs']
    if change=='missing':del attrs['next_frame_ticks']
    elif change=='none':attrs['next_frame_ticks']=None
    elif change=='bool':attrs['next_frame_ticks']=False
    elif change=='future':attrs['next_frame_ticks']=m.board.timers.elapsed_ticks+camera.PREVIEW_PERIOD_TICKS+1
    else:set_identity(m,manifest,keep_deadline=True)
    source=tmp_path/'invalid.ppst';write_fixture(source,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Invalid camera deadline reached saved-memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError):load_state(m,source)
    assert protected(m)==before


def test_live_deadline_clock_join_and_unfinished_adoption_are_unsaveable(camera_machine,tmp_path):
    from phoneemu.savestates import save_state
    m=camera_machine;frame(m,0,'consumed')
    m.board.external_link.camera.next_frame_ticks=m.board.timers.elapsed_ticks+camera.PREVIEW_PERIOD_TICKS+1
    before=protected(m);target=tmp_path/'future.ppst'
    with pytest.raises(ValueError,match='deadline'):save_state(m,target)
    assert not target.exists()and protected(m)==before
    m._legacy_camera_video_restore=True
    with pytest.raises(ValueError,match='unfinished camera'):save_state(m,tmp_path/'unfinished.ppst')


def test_overdue_deadline_is_allowed_while_original_bus_owns_work():
    # The live link retains overdue work while busy. Only a future deadline
    # beyond one period exceeds the saved clock; this helper has no effects.
    box=SimpleNamespace(next_frame_ticks=3280)
    state._camera_clock(box,6560)
    assert box.next_frame_ticks==3280
