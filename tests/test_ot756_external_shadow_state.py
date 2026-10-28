"""State-free zero-shadow capability with exact prior external-link catalogs."""
from hashlib import sha256
from itertools import product
from types import SimpleNamespace

import pytest

from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import _json,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link import link_machine,command_boundary,start,until,RETURN  # noqa:F401
from test_ot756_camera import camera_machine,consume_camera_reply,preview_metadata,drain_native  # noqa:F401
from test_ot756_external_link_state import capture,write_fixture,protected
from test_ot756_external_link_mode_completion import request as wire_request
from test_ot756_camera_shadow_zero import shadow_boundary,AFTER
from ot756_jpeg_state_helpers import before_jpeg_variants,legacy_jpeg_projection

# Complete pre-v3 catalogs and current cores, read from immutable runtime024.
EXPECTED={
    '0,0,0,0':(5,'1bc5df964a47052cf61928862be2c363e304adb0ed4c68aa2c3e5b3e00524f59','64ba3b551b57e50f0a61e01c00e1359d6676ffd82395c55191475810a222da47'),
    '0,0,0,1':(5,'b3bd80a39ad60e0e356c54205eef790eb86f3546f53ab4041a89985a325c78f3','d4db371aead74bfd477d316a03df47e8edce5fab9ae04af9abd47c9d493ff0c6'),
    '0,0,1,0':(36,'746cfe058ee6970b84dfc08d085a5cd6fdb929fe20857ac5f5cae3ea8b34046e','683d3e23007c0c3e0320919bcfadeaa3fa2d7764993bb17324612ffaada1b6a5'),
    '0,0,1,1':(7,'e8de1ea44d0c0ab0f57f079ea524041a5fb0c26f69caa727dd26667fed9ac5c7','544fa046c6655fb73dd9b4a740a64676b8c0929b767c03b21bf961bce69b04ba'),
    '0,1,0,0':(5,'a51361703b7bd0570a75883f4f1a846a89eeac9f7f04c50d7e4bee63e593f9a5','533060d1171b44cf4ac8de36f0fee283ce4cca19ef2ef76baf62593787b73564'),
    '0,1,0,1':(5,'23d6de000570dc2d6abdc01b58bd819a90f18a9a8efce811a273bb22a5b49e53','5d0fa3c1fd31c2ba5e2fcbebf059f6ffdd90872e31017644dcb4a04008152fda'),
    '0,1,1,0':(36,'6bb2efd1c5b03a7ddff527bb064a29c0dc0599ece7f4809f32535c124fd56ec4','d8e8910f5b4e7ab3d924509196e84c1485a27b4b35e69598829444762d4c0ad8'),
    '0,1,1,1':(7,'853d65601186700e3b23c4c39bddd76f4373a719af85e1d11a14c2b181180d03','fd6a2b217e7add785f0281ac2dd97d93769cefac4b107e66b5428c5674b2eff2'),
    '1,0,0,0':(7,'661e2cd429914a9d19a711f9b1a598702538b1fbd5cedeab0b8389595dd51c73','23b21bd569895ceb70ce5b8aefc8db5439724b5cb671e355840e199628a14712'),
    '1,0,0,1':(7,'40d5bdfdc58083d7bf1cb22b11d28ec17f46f4fc231cd5a7d43d796ca9c03df7','e8ec55daca846b3f3a9f7892b10f808005f9d452822c3c82ec94b7215effc489'),
    '1,0,1,0':(27,'505be49a72e3008f1840c7b800d2cb3ad0f8c8e15fd9774469e818d8a17211ef','754067531f3db05faa9e76ffd78339dabc31ede8edcf3f68cb1a77060cf9caa3'),
    '1,0,1,1':(9,'8c992a5d02436a5df711b166978b7e61adad0950fd145f03e2661c028209a545','29fe0cedb54b030bb12b581b85664b89f6f8b22b550efcdee34579d2372ea487'),
    '1,1,0,0':(7,'d4af7fea2af928291828703e36e4bac265c61bbdb67f8e6a60f7a90d536ba91b','562e165c9ad26c3f19aa2d7d4380cc765da7a3be005090d9d2f78ae8ec58061a'),
    '1,1,0,1':(7,'7d6706debfd7b62a7d3ce3950d86f2c499e66a44e16ba074ad0363be192b4cf1','2295fea89fcdeb3ba90e2ab3237127aed3d0e827adb0855723144b5353f13363'),
    '1,1,1,0':(27,'7ad7df03c7ee9c8b89d9c58d4a0253cac3d7b9520101120fcd91a2e0cbf4e832','0a4dfbf9b2f1a0c2bd7f7cb07837cf95527f83221e3066bc66e5ba27a686c95d'),
    '1,1,1,1':(9,'207d01a1003b237c7b49cfd70d96c8f40650acf7ca6677454cbc9d85ae3f7d0a','f105fa1bd039d4dfcc50eb3078cb72df9b16688a4a85c51188485621401c26e7'),
}


@pytest.mark.parametrize('flags',list(product((False,True),repeat=4)))
def test_zero_shadow_keeps_all_old_catalogs_and_only_appends_available_v2_core(flags):
    external,battery,sound,corrected=flags
    m=SimpleNamespace(profile=OT756Profile(virtual_external_port=external,
        virtual_full_battery=battery,virtual_sound=sound,
        virtual_frame_timebase='counter32768'if corrected else'legacy1024'))
    variants=before_jpeg_variants(m)
    hashes=[sha256(_json(v)).hexdigest()for v in variants]
    count,digest,current=EXPECTED[','.join(str(int(v))for v in flags)]
    assert len(set(hashes))==len(hashes)
    if external:
        assert len(variants)==count+1
        assert sha256(_json(hashes[:-1])).hexdigest()==digest and hashes[-1]==current
        assert variants[-1]==state._before_external_shadow_configuration(state.configuration(m))
        assert variants[-1]['external_link_policy']==state._EXTERNAL_SHADOW_PREVIOUS_POLICY
        assert state.configuration(m)['external_link_policy']==state._EXTERNAL_SHADOW_CURRENT_POLICY
    else:
        assert len(variants)==count and sha256(_json(hashes)).hexdigest()==digest
        assert sha256(_json(state._before_jpeg_configuration(state.configuration(m)))).hexdigest()==current
        assert 'external_link_policy'not in state.configuration(m)


def identity(m,manifest,version):
    current=state.configuration(m)
    projected=(state._before_external_reset_configuration(current)if version=='v1'else
               state._before_external_shadow_configuration(current)if version=='v2'else current)
    manifest['identity']['configuration_sha256']=sha256(_json(projected)).hexdigest()
    if version!='current':legacy_jpeg_projection(m,manifest)


@pytest.mark.parametrize('version',('v1','v2','current'))
@pytest.mark.parametrize('mode',('none','ready'))
def test_old_legal_3f03_read_selection_preserves_raw_mode_and_entire_archive(
        link_machine,tmp_path,request,version,mode):
    if mode=='ready':m=request.getfixturevalue('camera_machine')
    else:
        m=command_boundary(link_machine,0x66)
        start(m,0x03B25000)
        until(m,0x03B2502C)
    start(m,0x03BBA0C4,((0,0x3F03),))
    until(m,RETURN)
    assert m.cpu.reg(0)==256 and m.board.external_link.index==0x3F03
    assert 0x3F03 not in m.board.external_link.configuration
    chip=m.board.external_link.camera
    expected=(chip.mode,chip.phase,chip.opens)
    manifest,blobs=capture(m,tmp_path/'source.ppst')
    identity(m,manifest,version)
    path=tmp_path/'selected-3f03.ppst'
    write_fixture(path,manifest,blobs)
    before=protected(m)
    clone=load_state(m,path)
    try:
        assert protected(clone)==before==protected(m)
        assert (clone.board.external_link.camera.mode,clone.board.external_link.camera.phase,
                clone.board.external_link.camera.opens)==expected
        saved,new_blobs=capture(clone,tmp_path/'resaved-current.ppst')
        if version!='current':legacy_jpeg_projection(clone,saved)
        assert saved['cpu']==manifest['cpu']and saved['cpu_adapter']==manifest['cpu_adapter']
        assert saved['graph']==manifest['graph']and new_blobs==blobs
    finally:
        state.dispose(clone)


def idle_camera_phase(m,phase):
    """Controlled original fragments, preserving the actual frame boundary."""
    if phase=='ready':return m
    wire_request(m,0x20,[1,1,0,0])
    consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    if phase=='configured':return m
    wire_request(m,0x22,[])
    consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    if phase=='preview-pending':return m
    assert phase=='captured-drained'
    preview_metadata(m)
    drain_native(m)
    wire_request(m,0x25,[])
    consume_camera_reply(m,0x25,0x03B270D4,0x03B27102)
    from test_ot756_external_link import advance_epoch
    advance_epoch(m)
    start(m,0x03B24CE6)
    until(m,0x03B24D16)
    start(m,0x03B27524)
    until(m,0x03B6AFDC)
    drain_native(m)
    assert m.board.external_link.camera.phase=='captured'
    assert m.board.external_link.camera.frame_offset==m.board.external_link.camera.frame_size
    return m


@pytest.mark.parametrize('version',('v1','v2','current'))
@pytest.mark.parametrize('phase',('ready','configured','captured-drained','preview-pending'))
def test_zero_shadow_before_and_after_archive_keeps_complete_native_lifetime(
        camera_machine,tmp_path,version,phase):
    m=shadow_boundary(idle_camera_phase(camera_machine,phase))
    link=m.board.external_link
    assert link.index==0x3F03 and 0x3F03 not in link.configuration
    manifest,blobs=capture(m,tmp_path/'before-store.ppst')
    identity(m,manifest,version)
    path=tmp_path/'old-or-current-before-store.ppst'
    write_fixture(path,manifest,blobs)
    before=protected(m)
    clone=load_state(m,path)
    try:
        assert protected(clone)==before==protected(m)
        until(m,AFTER,budget=10,quantum=10)
        until(clone,AFTER,budget=10,quantum=10)
        assert protected(clone)==protected(m)
        assert 0x3F03 not in clone.board.external_link.configuration
        final=tmp_path/'after-store-current.ppst'
        save_state(clone,final)
        again=load_state(clone,final)
        try:
            assert protected(again)==protected(clone)==protected(m)
            assert again.board.external_link.camera.phase==phase.split('-')[0]
        finally:
            state.dispose(again)
    finally:
        state.dispose(clone)
