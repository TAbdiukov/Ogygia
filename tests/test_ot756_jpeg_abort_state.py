"""Retain the complete v1 JPEG identity and its unchanged saved object shape."""
from dataclasses import replace
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import pytest

from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import _json,load_state,save_state
from ot756_jpeg_state_helpers import before_jpeg_abort_variants,before_image_widget_variants,legacy_camera_video_projection
from test_ot756_external_link_state import capture,write_fixture,protected
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401

V1_CURRENT={
    (False,False):'5cbc0c19a30896123c502d99853ffb7378af07f1a313dd485464cfee343d90e5',
    (False,True):'39a08d53e483fb9aa4aa5480867cebcbd62f1d3245a1a53789dad60d92f14fc8',
    (True,False):'a9b6691e2937cf87aca2c2774e9db4c2f4e43a1958ce07de401db2fcd54252d8',
    (True,True):'423bdceaa34beae1a13984a1d1cabfde401f7774f82653451070f0dfdcf13595',
}


@pytest.mark.parametrize('external',(False,True))
@pytest.mark.parametrize('corrected',(False,True))
def test_v2_appends_exact_complete_v1_core_after_the_unchanged_catalog(external,corrected):
    profile=replace(OT756Profile(),virtual_external_port=external,
        virtual_frame_timebase='counter32768'if corrected else'legacy1024',
        virtual_epoch_policy='instruction-budget'if corrected else'legacy-yields')
    machine=SimpleNamespace(profile=profile)
    current=state._before_baseline_jpeg_configuration(state.configuration(machine))
    variants=before_image_widget_variants(machine)
    assert current['jpeg_library_policy']==state._JPEG_ABORT_POLICY
    assert variants[:-1]==before_jpeg_abort_variants(machine)
    assert variants[-1]==state._before_jpeg_abort_configuration(current)
    assert variants[-1]['jpeg_library_policy']==state._JPEG_PREVIOUS_POLICY
    assert sha256(_json(variants[-1])).hexdigest()==V1_CURRENT[external,corrected]
    assert all('jpeg_library_policy'not in value for value in variants[:-1])


@pytest.mark.parametrize('phase',('dormant','header','scanning','legacy-finished'))
def test_v1_archive_retains_raw_component_cpu_clock_and_all_blobs(controlled_library,tmp_path,phase):
    # Session/allocator metadata are declared controlled prerequisites. Legacy
    # finished is an explicit old-v1 input, never an invented current return.
    from test_ot756_rom_jpeg import session,call,CINFO,ROWS,ROW
    machine=controlled_library
    if phase!='dormant':
        session(machine);machine.w32(ROWS,ROW)
        if phase!='header':
            call(machine,'start',CINFO)
            for _ in range(128 if phase=='legacy-finished'else 1):
                call(machine,'scanlines',CINFO,ROWS,1)
        if phase=='legacy-finished':
            machine.jpeg_library.sessions[CINFO]['phase']='finished'
            machine.w32(CINFO+20,200)
            machine.jpeg_library.calls+=1
            machine.jpeg_library.history.append(dict(operation='finish',result=1,pointer=CINFO))
    manifest,blobs=capture(machine,tmp_path/'current.ppst')
    current_graph=deepcopy(manifest['graph'])
    legacy_camera_video_projection(machine,manifest)
    previous=state._before_jpeg_abort_configuration(state.configuration(machine))
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()
    old=tmp_path/(phase+'-v1.ppst');write_fixture(old,manifest,blobs)
    before=protected(machine);clone=load_state(machine,old)
    try:
        assert protected(clone)==before==protected(machine)
        assert clone.jpeg_library.sessions==machine.jpeg_library.sessions
        assert clone.jpeg_library.history==machine.jpeg_library.history
        saved,again=capture(clone,tmp_path/(phase+'-v2.ppst'))
        assert saved['cpu']==manifest['cpu']and saved['cpu_adapter']==manifest['cpu_adapter']
        assert saved['graph']==current_graph and again==blobs
        assert saved['identity']['configuration_sha256']==sha256(_json(state.configuration(machine))).hexdigest()
        replacement=load_state(clone,tmp_path/(phase+'-v2.ppst'))
        try:assert protected(replacement)==before
        finally:state.dispose(replacement)
    finally:state.dispose(clone)


def test_v1_identity_cannot_retain_new_abort_receipt_before_memory_preparation(
        controlled_library,tmp_path,monkeypatch):
    from test_ot756_rom_jpeg import session,call,discard_controlled_image_pool,CINFO
    machine=session(controlled_library)
    discard_controlled_image_pool(machine)
    assert call(machine,'abort',CINFO)==0
    manifest,blobs=capture(machine,tmp_path/'current-abort.ppst')
    legacy_camera_video_projection(machine,manifest)
    previous=state._before_jpeg_abort_configuration(state.configuration(machine))
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()
    old=tmp_path/'forged-v1-abort.ppst';write_fixture(old,manifest,blobs)
    before=protected(machine)
    def forbidden(*args,**kwargs):pytest.fail('v1 abort provenance reached memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError,match='v1.*abort'):
            load_state(machine,old)
    assert protected(machine)==before
