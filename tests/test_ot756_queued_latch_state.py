"""One-deep queued IRQ latch archives preserve historical identity and owners.

The expected catalog digests were captured before the latch schema extension.
Controlled timer prerequisites do not claim a native phone boot.
"""
from copy import deepcopy
from hashlib import sha256
from itertools import product
from types import SimpleNamespace

import pytest
from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import _json,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_source0_timer import source0  # noqa:F401
from test_ot756_external_link_state import capture,write_fixture,protected
from test_ot756_queued_due_reload import reloading
from test_ot756_queued_timer_active import RETURN
from test_ot756_flash_execute import until
from ot756_queued_latch_state_helpers import legacy_queued_latch_projection
from ot756_source0_sample_state_helpers import before_source0_sample_variants

EXPECTED = {'0,0,0,0': {'count': 1, 'digest': '74fdf5a8cf4053fdb5c3b6004f60fd6bfc0303103163fae255a6609ccc823a3e', 'current': 'fc0d36bc81cbf4e5891eff6e490542a3df14fe205aa4e072608e71931be1026f'}, '0,0,0,1': {'count': 1, 'digest': '774900509db9d263896c9fa1a166f78cb9fc51946a336537ffd88dfffa736fed', 'current': '86942b586c2f6809359767335a808ccad0d72840f3bdc68f5ab615727ce4f46b'}, '0,0,1,0': {'count': 32, 'digest': '3b0e6b55179ee4d525bc6185f9e797a7653fb34784252f28f88a5cb564afa8e2', 'current': '957793573a805884ba7f5d5571e205a751e0e460fed1f639a6d3193771799fba'}, '0,0,1,1': {'count': 3, 'digest': '49d5c7687429a2a1fcf677c4e42fa8bf0346a012abd39d92252794eb3a7f5cc5', 'current': '218d17b419e06aef14222705556eb806b67af21b352d5935878823c1651d45a5'}, '0,1,0,0': {'count': 1, 'digest': '829be1be5e3c19e68ed9e22c6ab01b944a591a5af3d8f2859895c3b7b48fd195', 'current': '58ab2c3b234f5abc6d87b70236019bc68a69d00889fdc4521a3d3395669f37d1'}, '0,1,0,1': {'count': 1, 'digest': '47e845983876315df61aad48e02b8dedb7801cecc15dc68fb19de54479d4b3fc', 'current': 'e029bfd01b974478c65dfc8976bc725690673678899f6538babd6864a59d100d'}, '0,1,1,0': {'count': 32, 'digest': '735caa30e373d51df71380adb8538747aca6b1db42fa9f8b21d1de0544253d92', 'current': '0104f23a68e4645b06ed2db488c1be4ce24d9ce5f28976b61eb7879ff4c7b379'}, '0,1,1,1': {'count': 3, 'digest': 'a3f0c40e12f182df8ae82b9273493d5524639f730034f8ebabd06356727c32b0', 'current': 'ab46969e8ddfe8bca9e3e24fac895f2d3ed7de02ff96a65f212e5c513c94d4ee'}, '1,0,0,0': {'count': 2, 'digest': '66d1ad47d71b730a4676c4dd4c74fa24ccee1ebbc95e239068a095e9ca52b304', 'current': '9745a01c8b14b0dcf82caaf8b8631308a0ce1a5a3fd3d7119580acb9cd000df5'}, '1,0,0,1': {'count': 2, 'digest': '716cf322bb3a64862025988053ffa5d9e41b2c9e83fcb94286f13a7c2fe83f48', 'current': '4d8b16cfd1dfee1dca20519679a460fd637e4b737d2c098ae1feb7cc49d5c6b3'}, '1,0,1,0': {'count': 22, 'digest': '2199c4cf70ff75c11aabdcf946d73d393b1efa219ae35b4c051b527abc985d48', 'current': 'd0c992129805d67825a9945008076bae77b07b0e91aadd4426f9cb4f99d342c9'}, '1,0,1,1': {'count': 4, 'digest': 'c9d78c2d02d632191038cdebd72c99aa0bf44996db08403189aba5223dca71f0', 'current': 'e68fc9ac8046fa3c51f9f918dce247420bc27e10d76a42ee315dfcf318cf6f1d'}, '1,1,0,0': {'count': 2, 'digest': '3fac0cd486d4355769386bfbcc271f27e751f712fcff100b027f8a3f03e44a7d', 'current': 'f01b8a886d0ae0f0c78ffbc4a0ce79d65c39ccd5e7b949127726f4784001922f'}, '1,1,0,1': {'count': 2, 'digest': '8b6f14337ba70cdf536a25bcc9d403d1b5131dbfc83aa77d202262c8c8a72b03', 'current': 'ea72c106451f61c8631098b9c7452320a96cc5506787e3abfab041678c7bfb4b'}, '1,1,1,0': {'count': 22, 'digest': 'd2756ecceb09d86142a5e1a7c121d9adad10be5098cb224b092e86b96c240fc2', 'current': '678380e2ee02ce991c7766961a172def3faaae7105b8debc43de74e4a6d37326'}, '1,1,1,1': {'count': 4, 'digest': 'c25954551fc891dedcfb74e68d576fc16eeae962d32799910ee3aa95420a7378', 'current': '368ed7e52cd22561e634441dc415323a65ff1d90edc69b8194830fd0a14a7c50'}}


def queued(manifest):
    rows=[n for n in manifest['graph']['nodes']if n.get('cls')=='ot756.queued_timer.QueuedTimerCounter']
    assert len(rows)==1
    return rows[0]['attrs']


def previous_identity(machine,manifest):
    previous=state._before_queued_latch_configuration(state.configuration(machine))
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()


@pytest.mark.parametrize('flags',list(product((False,True),repeat=4)))
def test_catalog_retains_exact_previous_prefix_then_appends_previous_complete_core(flags):
    external,battery,sound,corrected=flags
    m=SimpleNamespace(profile=OT756Profile(virtual_external_port=external,virtual_full_battery=battery,
        virtual_sound=sound,virtual_frame_timebase='counter32768'if corrected else'legacy1024'))
    variants=before_source0_sample_variants(m)
    hashes=[sha256(_json(c)).hexdigest()for c in variants]
    before=EXPECTED[','.join(str(int(v))for v in flags)]
    assert len(variants)==before['count']+1
    assert sha256(_json(hashes[:-1])).hexdigest()==before['digest']
    assert hashes[-1]==before['current']
    assert len(set(hashes))==len(hashes)
    current=state._before_source0_sample_configuration(state.configuration(m))
    assert {k for k in current if current[k]!=variants[-1][k]}=={'queued_timer_policy'}


@pytest.mark.parametrize('due',(False,True))
def test_previous_complete_schema_adopts_only_redundant_old_latch(controlled_library,source0,tmp_path,due):
    # The source0 fixture is the same controlled machine after its real
    # component has latched one program. The dormant case uses a separate
    # fresh machine through the fixture's uninitialized component state.
    m=source0
    if not due:
        # Avoid erasing live modeled work: create the dormant source separately.
        from ot756.machine import OT756Machine
        m=OT756Machine(source0.firmware.path,source0.profile,output=tmp_path/'dormant',fresh=True)
    try:
        manifest,blobs=capture(m,tmp_path/'current.ppst')
        expected=deepcopy(m.board.queued_timer.counter_event)
        legacy_queued_latch_projection(m,manifest);previous_identity(m,manifest)
        path=tmp_path/'previous.ppst';write_fixture(path,manifest,blobs)
        before=protected(m);clone=load_state(m,path)
        try:
            assert clone is not m and clone.board.queued_timer.counter_event==expected
            assert clone.board.queued_timer.counter_event is not clone.board.queued_timer.active or expected is None
            assert clone.cpu.snapshot()==m.cpu.snapshot()
            assert clone.board.interrupts.snapshot()==m.board.interrupts.snapshot()
            assert clone.board.source0_timer.summary()==m.board.source0_timer.summary()
            clone.board.queued_timer.validate_state();clone.board.source0_timer.validate_state()
            again=save_state(clone,tmp_path/'adopted.ppst')
            assert again['identity']['configuration_sha256']==sha256(_json(state.configuration(m))).hexdigest()
            assert protected(m)==before
        finally:state.dispose(clone)
    finally:
        if m is not source0:state.dispose(m)


def test_current_archive_retains_separate_old_latch_and_new_program(source0,tmp_path):
    m=source0;old=reloading(m,5);until(m,RETURN,budget=100,quantum=8)
    q=m.board.queued_timer
    assert q.active['generation']==2 and q.counter_event==old and q.due['generation']==1
    path=tmp_path/'two-generations.ppst';before=protected(m);save_state(m,path);clone=load_state(m,path)
    try:
        assert protected(clone)==before
        assert clone.board.queued_timer.active==q.active
        assert clone.board.queued_timer.counter_event==old
        assert clone.board.queued_timer.counter_event is not clone.board.queued_timer.active
    finally:state.dispose(clone)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('missing-current','old-hidden','old-due-generation','old-due-time',
    'old-active-loaded','old-active-node','old-staged-write','orphan','alias','owner','marker'))
def test_latch_schema_rejects_forged_authority_before_memory(source0,tmp_path,monkeypatch,changed):
    m=source0;manifest,blobs=capture(m,tmp_path/'current.ppst')
    if changed=='missing-current':legacy_queued_latch_projection(m,manifest)
    elif changed=='old-hidden':previous_identity(m,manifest)
    elif changed.startswith('old-'):
        legacy_queued_latch_projection(m,manifest);previous_identity(m,manifest)
        attrs=queued(manifest);nodes=manifest['graph']['nodes']
        field='due'if changed.startswith('old-due')else'active'
        items=nodes[attrs[field]['ref']]['items']
        name={'old-due-generation':'generation','old-due-time':'due_ticks','old-active-loaded':'loaded',
              'old-active-node':'node'}.get(changed)
        if changed=='old-staged-write':attrs['pending']=attrs['active']
        else:
            pair=next(pair for pair in items if pair[0]==name);pair[1]+=1
    else:
        attrs=queued(manifest);nodes=manifest['graph']['nodes']
        if changed=='orphan':nodes.append(dict(kind='dict',path=state._QUEUED_LATCH_PATH+[['attr','counter_event'],['attr','extra']],items=[]))
        elif changed=='alias':attrs['active']=deepcopy(attrs['counter_event'])
        elif changed=='owner':attrs['machine']=None
        else:queued_node=next(n for n in nodes if n.get('cls')=='ot756.machine.OT756Machine');queued_node['attrs']['_legacy_queued_latch_restore']=True
    path=tmp_path/(changed+'.ppst');write_fixture(path,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Forged queued latch reached saved memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_previous_identity_cannot_claim_diverged_newer_active_program(source0,tmp_path,monkeypatch):
    m=source0;reloading(m,5);until(m,RETURN,budget=100,quantum=8)
    manifest,blobs=capture(m,tmp_path/'current.ppst');attrs=queued(manifest)
    # Drop new storage without changing either of the actually divergent
    # programs: the old schema cannot represent this history.
    from ot756_queued_latch_state_helpers import legacy_queued_latch_projection
    with pytest.raises((AssertionError,ValueError)):legacy_queued_latch_projection(m,deepcopy(manifest))
    graph=manifest['graph'];target=attrs.pop('counter_event')['ref']
    mapping={old:new for new,old in enumerate(i for i in range(len(graph['nodes']))if i!=target)}
    graph['nodes']=[node for i,node in enumerate(graph['nodes'])if i!=target]
    def renumber(value):
        if type(value)is dict:
            if set(value)=={'ref'}:value['ref']=mapping[value['ref']]
            else:
                for child in value.values():renumber(child)
        elif type(value)is list:
            for child in value:renumber(child)
    renumber(graph)
    previous_identity(m,manifest)
    path=tmp_path/'diverged-old.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Diverged old queued identity reached saved memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before
