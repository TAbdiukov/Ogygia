"""Reset-mode capability identities and unchanged raw Camera archive values."""
from hashlib import sha256
from itertools import product
from types import SimpleNamespace

import pytest

from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import _json,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link import link_machine  # noqa:F401
from test_ot756_camera import camera_machine  # noqa:F401
from test_ot756_external_link_state import capture,write_fixture,protected
from ot756_external_reset_state_helpers import reset_boundary,finish_reset_boundary
from ot756_external_shadow_state_helpers import before_external_shadow_variants
from ot756_jpeg_state_helpers import legacy_jpeg_projection

# Exact complete catalogs and cores from frozen023, before ExternalLink v2.
EXPECTED={
    '0,0,0,0':(5,'1bc5df964a47052cf61928862be2c363e304adb0ed4c68aa2c3e5b3e00524f59','64ba3b551b57e50f0a61e01c00e1359d6676ffd82395c55191475810a222da47'),
    '0,0,0,1':(5,'b3bd80a39ad60e0e356c54205eef790eb86f3546f53ab4041a89985a325c78f3','d4db371aead74bfd477d316a03df47e8edce5fab9ae04af9abd47c9d493ff0c6'),
    '0,0,1,0':(36,'746cfe058ee6970b84dfc08d085a5cd6fdb929fe20857ac5f5cae3ea8b34046e','683d3e23007c0c3e0320919bcfadeaa3fa2d7764993bb17324612ffaada1b6a5'),
    '0,0,1,1':(7,'e8de1ea44d0c0ab0f57f079ea524041a5fb0c26f69caa727dd26667fed9ac5c7','544fa046c6655fb73dd9b4a740a64676b8c0929b767c03b21bf961bce69b04ba'),
    '0,1,0,0':(5,'a51361703b7bd0570a75883f4f1a846a89eeac9f7f04c50d7e4bee63e593f9a5','533060d1171b44cf4ac8de36f0fee283ce4cca19ef2ef76baf62593787b73564'),
    '0,1,0,1':(5,'23d6de000570dc2d6abdc01b58bd819a90f18a9a8efce811a273bb22a5b49e53','5d0fa3c1fd31c2ba5e2fcbebf059f6ffdd90872e31017644dcb4a04008152fda'),
    '0,1,1,0':(36,'6bb2efd1c5b03a7ddff527bb064a29c0dc0599ece7f4809f32535c124fd56ec4','d8e8910f5b4e7ab3d924509196e84c1485a27b4b35e69598829444762d4c0ad8'),
    '0,1,1,1':(7,'853d65601186700e3b23c4c39bddd76f4373a719af85e1d11a14c2b181180d03','fd6a2b217e7add785f0281ac2dd97d93769cefac4b107e66b5428c5674b2eff2'),
    '1,0,0,0':(6,'3a57f1288f6dd6eb6982689d0a49cac1379ec60dc97e7c5570ed531cf9c13c6f','b087373d3dd1a1f2795200ffbd12750f1d364f1aacf63dc115c835dd2afa669d'),
    '1,0,0,1':(6,'3d7c164d620ab0091873255dd1384d0d4b3dfa29944cd445546c960af3044bea','d730ee69002f88f7435c65ca52c3571ccdac6e14f51a1ff76cf0cd0614924dbf'),
    '1,0,1,0':(26,'4effb765c206d6b2d24738803154e9a6b588e6b17a2460d6afb177c6e5bc23b1','80e656a9b9af5f0f071913f56b098f75b244ec875ee80365787f4fe5cb0c4101'),
    '1,0,1,1':(8,'43862f426cacebf2932d10de51bbcde7cd32f3feae21fa29bad6fba62b8c2602','2c119e7b79086aa0b0e9a45d0c5527927936be07f07f2023b84c6808ce01a6c1'),
    '1,1,0,0':(6,'28939c36d514b310493e7348605092530b5f377eff476479244d5696c6b349cd','1973a8d864d4194b5152f3d378863e74ab27abfe78e945a7e2a0b5cda4798b1d'),
    '1,1,0,1':(6,'9687aa20ca735189ee46fb69d8f240c6a23cea669abd7c1d15f79227b93f51e9','4e9d791733a8f84a419a9d527fff5973f8974f2eb60641afc6e9e58e206a59fd'),
    '1,1,1,0':(26,'b59c378f6b96165043f7dbfe91443292eb931e0ba6d840dbc6bc67d22697bc05','defc47986709924eec49bd515c3a89d1adb87c37a38c002d11f2d7a6e67d4ee6'),
    '1,1,1,1':(8,'79ae1bf1d872b6c53113e5a402c7178b26c9afce2e0e5d588477bd51d9525deb','8a65b5749a29eacb147d09a07431a15f26f162b8a488c15b15802aa6e81598be'),
}


@pytest.mark.parametrize('flags',list(product((False,True),repeat=4)))
def test_external_reset_keeps_exact_catalog_and_adds_only_available_previous_core(flags):
    external,battery,sound,corrected=flags
    m=SimpleNamespace(profile=OT756Profile(virtual_external_port=external,
        virtual_full_battery=battery,virtual_sound=sound,
        virtual_frame_timebase='counter32768'if corrected else'legacy1024'))
    variants=before_external_shadow_variants(m)
    hashes=[sha256(_json(v)).hexdigest()for v in variants]
    count,digest,current=EXPECTED[','.join(str(int(v))for v in flags)]
    assert len(set(hashes))==len(hashes)
    if external:
        assert len(variants)==count+1
        assert sha256(_json(hashes[:-1])).hexdigest()==digest
        assert hashes[-1]==current
        assert variants[-1]==state._before_external_reset_configuration(state.configuration(m))
        assert variants[-1]['external_link_policy']==state._EXTERNAL_RESET_PREVIOUS_POLICY
        assert state._before_external_shadow_configuration(state.configuration(m))[
            'external_link_policy']==state._EXTERNAL_RESET_CURRENT_POLICY
    else:
        assert len(variants)==count
        assert sha256(_json(hashes)).hexdigest()==digest
        assert sha256(_json(state._before_jpeg_configuration(state.configuration(m)))).hexdigest()==current
        assert 'external_link_policy'not in state.configuration(m)
        assert state._before_external_reset_configuration(state.configuration(m))==state._before_jpeg_configuration(state.configuration(m))


def previous_identity(m,manifest):
    legacy_jpeg_projection(m,manifest)
    manifest['identity']['configuration_sha256']=sha256(_json(
        state._before_external_reset_configuration(state.configuration(m)))).hexdigest()


@pytest.mark.parametrize('mode',('none','explicit62'))
def test_previous_policy_load_preserves_raw_camera_without_inferred_mode(
        link_machine,tmp_path,request,mode):
    m=link_machine if mode=='none'else request.getfixturevalue('camera_machine')
    chip=m.board.external_link.camera
    expected=(chip.mode,chip.phase,chip.opens)
    assert expected==((None,'closed',0)if mode=='none'else(1,'ready',1))
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    previous_identity(m,manifest)
    path=tmp_path/'v1.ppst'
    write_fixture(path,manifest,blobs)
    before=protected(m)
    clone=load_state(m,path)
    try:
        assert protected(clone)==before==protected(m)
        assert (clone.board.external_link.camera.mode,clone.board.external_link.camera.phase,
                clone.board.external_link.camera.opens)==expected
        saved=save_state(clone,tmp_path/'current-again.ppst')
        assert saved['identity']['configuration_sha256']==sha256(_json(state.configuration(m))).hexdigest()
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('old',(False,True),ids=('current','previous-v1'))
@pytest.mark.parametrize('stage',('pending','notified','irq-acked','partial-word',
    'payload-read','response-pending','before-response','completed'))
def test_reset_boundaries_preserve_raw_mode_and_complete_only_original_handshake(
        link_machine,tmp_path,old,stage):
    m=reset_boundary(link_machine,stage)
    chip=m.board.external_link.camera
    assert (chip.mode,chip.phase,chip.opens)==((1,'ready',1)if stage=='completed'else(None,'closed',0))
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    if old:previous_identity(m,manifest)
    path=tmp_path/'boundary.ppst'
    write_fixture(path,manifest,blobs)
    before=protected(m)
    clone=load_state(m,path)
    try:
        assert protected(clone)==before==protected(m)
        # Ordinary validation and a same-epoch readiness peek cannot infer mode.
        clone.board.external_link.validate_state()
        clone.board.external_link.observe_epoch()
        assert protected(clone)==before
        finish_reset_boundary(m,stage)
        finish_reset_boundary(clone,stage)
        assert (clone.board.external_link.camera.mode,clone.board.external_link.camera.phase,
                clone.board.external_link.camera.opens)==(1,'ready',1)
        assert protected(clone)==protected(m)
        save_state(clone,tmp_path/'completed-current.ppst')
    finally:
        state.dispose(clone)


def test_declared_v1_completed_reset_remains_raw_closed_after_new_policy_load(link_machine,tmp_path):
    m=reset_boundary(link_machine,'completed')
    assert (m.board.external_link.camera.mode,m.board.external_link.camera.opens)==(1,1)
    manifest,blobs=capture(m,tmp_path/'current-completed.ppst')
    previous_identity(m,manifest)
    camera=next(n['attrs']for n in manifest['graph']['nodes']
                if n.get('cls')=='ot756.camera.VirtualCamera')
    # Explicit historical fixture: v1 consumed the same real native handshake
    # but had no Camera-mode completion effect. Do not edit the live source,
    # guest bytes, native chronology or counters to synthesize that old input.
    camera.update(mode=None,phase='closed',opens=0)
    path=tmp_path/'declared-v1-completed-reset.ppst'
    write_fixture(path,manifest,blobs)
    source_before=protected(m)
    clone=load_state(m,path)
    try:
        chip=clone.board.external_link.camera
        assert (chip.mode,chip.phase,chip.opens)==(None,'closed',0)
        clone_before=protected(clone)
        clone.board.external_link.validate_state()
        clone.board.external_link.observe_epoch()
        assert protected(clone)==clone_before
        saved,new_blobs=capture(clone,tmp_path/'resaved-current.ppst')
        legacy_jpeg_projection(clone,saved)
        assert saved['cpu']==manifest['cpu']and saved['cpu_adapter']==manifest['cpu_adapter']
        assert saved['graph']==manifest['graph']and new_blobs==blobs
        assert protected(m)==source_before
    finally:
        state.dispose(clone)
