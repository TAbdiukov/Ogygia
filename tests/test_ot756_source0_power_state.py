"""Native-v10 byte provenance and unchanged active-v9 packet restoration."""
from copy import deepcopy
from hashlib import sha256
from itertools import product
from types import SimpleNamespace
import pytest
from ot756 import state,source0_timer as source
from ot756.profile import OT756Profile
from phoneemu.savestates import _json,save_state,load_state
from test_ot756_machine import firmware
from test_ot756_rom_library import controlled_library
from test_ot756_external_link_state import capture,write_fixture,protected
from test_ot756_source0_timer import seed_due,original_entry
from test_ot756_flash_execute import until
from ot756_source0_power_state_helpers import legacy_source0_power_projection,legacy_power_expected
from ot756_board_request_state_helpers import before_board_request_variants

EXPECTED = {'0,0,0,0': {'count': 3, 'digest': '63ac78185566d936bf937fbb2f64cf78f271c4033a4bd264f7ef2e73aa1c0495', 'current': 'a04c70f058052cde2409851421aa60f5fb73416a7547466ef9d7ca3890e148c7'}, '0,0,0,1': {'count': 3, 'digest': '479525da55878cf096f79083a590f9378b4489800b3a50d169a050783966cec1', 'current': '1464e2795e6564e9d94bdbf051918b7d160af74f2a5c865c755e50b90430ab1c'}, '0,0,1,0': {'count': 34, 'digest': 'e77bebb206baaf33907d7c953710eab3d928d3ac2784eceefb605f76ca3adbe3', 'current': '354568d50f7d40cc0995756363e24c71fa61e396f5d37c3fa5838870ac3f03ea'}, '0,0,1,1': {'count': 5, 'digest': 'c8999483b72704ec32400f76cc72f6df40fce8fea3ed078eb074da1730ed2679', 'current': '03a4bb62636bac2e3482fb59c91488e268a12abea2d3f9d73b29ca946a09e4d5'}, '0,1,0,0': {'count': 3, 'digest': 'c486fbe98b6ddb66ed3fcd0f9ca38c1809993e4c0e34b76dfecd111df024b2ad', 'current': '99d2f2097125c7f83b9c33fb009c6c2e9082a4b01eb756f580f4dfe001452d0f'}, '0,1,0,1': {'count': 3, 'digest': '894c6c37cb58ef201ee968be29304f4427606a4f3958312e2a5c1c16951ed03b', 'current': 'b11f2f959fa2f1cab8490a3c4725d43e6df83ceac6c572e218df0f93b43d55b3'}, '0,1,1,0': {'count': 34, 'digest': 'c5223e4a8b5ea2d9278fed109c3895212bdc1a1e761db1eb77cb78066007f87a', 'current': 'c4c12e06ca27bcb9fa57fda6217a4c544a10e2636f786b9b000a108095aaefa0'}, '0,1,1,1': {'count': 5, 'digest': '83802a79c83ef23d2a9c256586a1a30ebb11835765bf4a7686cb77d1d5dd839b', 'current': 'eae003169b5f77ed25cba25a31ddec0e61fab594b8f5efd165bc7feccdd5ff58'}, '1,0,0,0': {'count': 4, 'digest': '1c4c65fce74fd60f3a4556536123f823b097a21cae342e3df585656fede261b3', 'current': '4d9aa0a1db695437c56aa7e8883e09c96236b0caf7b896bb324198061102376e'}, '1,0,0,1': {'count': 4, 'digest': '33f3d11093f2d22e4051f4d8645afc63dfdd4876b23455c60c999d29ee1a86f6', 'current': '2d74864583776f534523248cc54b165a8974de343c884110af7a23febf713c0d'}, '1,0,1,0': {'count': 24, 'digest': '38f6cea8a15c82d15a34e63bbcbfcfe71b3cb180af849eaffe225f23a72f3d23', 'current': 'f691e0117cd36e4b9397fb3da7cb6c26fb853ca701e00aa0ca1e406bd9a678ce'}, '1,0,1,1': {'count': 6, 'digest': 'b0c1f63649bdfc3bc1e01a777d9ffcf6fa04dff0b400b0053fc2fd8bb67d8943', 'current': '912d29b7c58ecc95d9dbf6f162249ee51a27379e8314963be1b51a13557bf875'}, '1,1,0,0': {'count': 4, 'digest': 'fe55d9196e935a2ba8c48b88c87ce704647e7639bc4159c0c80d3fb9e8fe113a', 'current': '009cc3cbd9b66a6ef46b50d37a4cf323741b45eb4233fd4400efd879cbb0b616'}, '1,1,0,1': {'count': 4, 'digest': '278384eb3c6571e962039f84f5ce3384919b70b1d598366d0a0994c9ccca0a55', 'current': '5807455d0deb4d7a44bd15e93b155434a4d8a0e5456adfd1a647806ab56c7d52'}, '1,1,1,0': {'count': 24, 'digest': '82ea43ec50faa6be2bcb60f4ce5e2a4f3504f184b9035bf0660582b5a672f864', 'current': '265f0d49cbe87812edaf2b301ef7e07742113cc9ff01dc9944f7e7f79251ec4a'}, '1,1,1,1': {'count': 6, 'digest': '6bff00bd0282a81d7b6e62579c1a3455ac01fd8c35cb5cdd51609fabc858c2e1', 'current': 'ce185394a7172493a28fbb26b5164665cc3dc2a5b828b6ef16d94abf6d28b739'}}

@pytest.mark.parametrize('flags',list(product((False,True),repeat=4)))
def test_v10_retains_every_preceding_catalog_then_the_complete_v9_sample_core(flags):
    e,b,s,c=flags
    m=SimpleNamespace(profile=OT756Profile(virtual_external_port=e,virtual_full_battery=b,virtual_sound=s,
        virtual_frame_timebase='counter32768'if c else'legacy1024'))
    variants=before_board_request_variants(m);hashes=[sha256(_json(v)).hexdigest()for v in variants]
    old=EXPECTED[','.join(str(int(x))for x in flags)]
    assert len(variants)==old['count']+1 and len(hashes)==len(set(hashes))
    assert sha256(_json(hashes[:-1])).hexdigest()==old['digest']and hashes[-1]==old['current']
    previous=state._before_source0_power_configuration(state.configuration(m))
    assert variants[-1]==previous and previous['source0_timer_policy']==state._SOURCE0_POWER_PREVIOUS_POLICY
    assert state.configuration(m)['source0_timer_policy']==state._SOURCE0_POWER_CURRENT_POLICY


def at_body(m,native=0,legacy=0):
    seed_due(m);m.write(source.NATIVE_POWER_FLAG,bytes((native,)));m.write(source.POWER_FLAG,bytes((legacy,)))
    original_entry(m);until(m,0x16C48,quantum=1000)
    assert m.board.source0_timer.handler['power_native_before']==native
    assert m.board.source0_timer.handler['power_before']==legacy
    return m


def previous_identity(m,manifest):
    manifest['identity']['configuration_sha256']=sha256(_json(
        state._before_source0_power_configuration(state.configuration(m)))).hexdigest()


def handler(manifest):
    nodes=manifest['graph']['nodes'];s=next(n['attrs']for n in nodes if n.get('cls')=='ot756.source0_timer.Source0TimerIRQ')
    return nodes[s['handler']['ref']]['items']


def test_current_distinct_native_byte_keeps_full_cpu_all_blobs_and_resumed_instruction(controlled_library,tmp_path):
    m=at_body(controlled_library,0x0E,0xB7);path=tmp_path/'native.ppst';before=protected(m);save_state(m,path)
    clone=load_state(m,path)
    try:
        assert protected(clone)==before==protected(m)
        assert clone.board.source0_timer.handler['power_native_before']==0x0E
        assert clone.board.source0_timer.handler['power_before']==0xB7
        m.cpu.run(1);clone.cpu.run(1)
        assert m.board.source0_timer.inputs['first30']and protected(clone)==protected(m)
        save_state(clone,tmp_path/'native-again.ppst')
    finally:state.dispose(clone)


def test_active_v9_packet_stays_absent_not_filled_then_resaves_and_resumes_exactly(controlled_library,tmp_path):
    m=at_body(controlled_library);manifest,blobs=capture(m,tmp_path/'new.ppst');before=protected(m)
    legacy_source0_power_projection(m,manifest);previous_identity(m,manifest)
    path=tmp_path/'v9.ppst';write_fixture(path,manifest,blobs);clone=load_state(m,path)
    try:
        assert 'power_native_before'not in clone.board.source0_timer.handler
        assert clone.board.source0_timer.handler['power_before']==0
        assert protected(clone)==legacy_power_expected(before)and protected(m)==before
        resaved=tmp_path/'v10-retained-legacy.ppst';result=save_state(clone,resaved)
        assert result['identity']['configuration_sha256']==sha256(_json(state.configuration(m))).hexdigest()
        again=load_state(clone,resaved)
        try:assert protected(again)==protected(clone)and 'power_native_before'not in again.board.source0_timer.handler
        finally:state.dispose(again)
        m.cpu.run(1);clone.cpu.run(1)
        assert clone.board.source0_timer.inputs['first30']and protected(clone)==legacy_power_expected(protected(m))
    finally:state.dispose(clone)


@pytest.mark.parametrize('change',['old-hidden','none','bool','negative','overflow','foreign-field','old-orphan'])
def test_new_power_witness_cannot_hide_under_old_identity_or_change_type_before_memory(controlled_library,tmp_path,monkeypatch,change):
    m=at_body(controlled_library);manifest,blobs=capture(m,tmp_path/'new.ppst');items=handler(manifest)
    if change=='old-hidden':previous_identity(m,manifest)
    elif change=='old-orphan':
        legacy_source0_power_projection(m,manifest);previous_identity(m,manifest)
        manifest['graph']['nodes'].append(dict(kind='dict',path=[['attr','board'],['attr','source0_timer'],['attr','extra']],items=[['power_native_before',0]]))
    elif change=='foreign-field':items.append(['power_native_unknown',0])
    else:next(p for p in items if p[0]=='power_native_before')[1]={'none':None,'bool':True,'negative':-1,'overflow':256}[change]
    path=tmp_path/(change+'.ppst');write_fixture(path,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Invalid native power witness reached memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_predecessor_fixture_projection_refuses_inequivalent_native_and_legacy_paths(controlled_library,tmp_path):
    m=at_body(controlled_library,0x0E,0xB7);manifest,blobs=capture(m,tmp_path/'current.ppst');before=deepcopy(manifest)
    with pytest.raises(AssertionError,match='equivalent inactive power paths'):legacy_source0_power_projection(m,manifest)
    assert manifest==before


@pytest.mark.parametrize('stage',['pending','ready'])
def test_old_sample_copy_and_live_handler_remain_the_same_unfilled_legacy_shape(controlled_library,tmp_path,stage):
    from test_ot756_source0_sample_state import native_boundary
    from ot756_source0_sample_helpers import complete
    m=native_boundary(controlled_library,stage);manifest,blobs=capture(m,tmp_path/'native-copy.ppst')
    before=protected(m);legacy_source0_power_projection(m,manifest);previous_identity(m,manifest)
    path=tmp_path/'v9-copy.ppst';write_fixture(path,manifest,blobs);clone=load_state(m,path)
    try:
        assert protected(clone)==legacy_power_expected(before)and protected(m)==before
        assert 'power_native_before'not in clone.board.source0_timer.handler
        assert 'power_native_before'not in clone.board.source0_sample.owner['source0_handler']
        save_state(clone,tmp_path/'legacy-copy-resaved.ppst')
        complete(m);complete(clone)
        assert protected(clone)==legacy_power_expected(protected(m))
    finally:state.dispose(clone)


@pytest.mark.parametrize('target',['live','copy'])
def test_sample_copy_and_live_packet_cannot_disagree_about_byte_provenance(controlled_library,tmp_path,monkeypatch,target):
    from test_ot756_source0_sample_state import native_boundary
    m=native_boundary(controlled_library,'pending');manifest,blobs=capture(m,tmp_path/'pair.ppst')
    nodes=manifest['graph']['nodes'];items=handler(manifest)
    if target=='copy':
        a=next(n['attrs']for n in nodes if n.get('cls')=='ot756.source0_sample.Source0Sample')
        owner=dict(nodes[a['owner']['ref']]['items']);items=nodes[owner['source0_handler']['ref']]['items']
    items[:]=[pair for pair in items if pair[0]!='power_native_before']
    path=tmp_path/(target+'.ppst');write_fixture(path,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Mixed Source0 byte provenance reached memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before
