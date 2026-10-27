"""Dedicated Source0 sample archives and unchanged predecessor identities."""
from copy import deepcopy
from hashlib import sha256
from itertools import product
from types import SimpleNamespace

import pytest
from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import _json,load_state,save_state
from test_ot756_machine import firmware
from test_ot756_rom_library import controlled_library
from test_ot756_external_link_state import capture,write_fixture,protected
from ot756_source0_sample_state_helpers import legacy_source0_sample_projection
from ot756_source0_power_state_helpers import before_source0_power_variants,legacy_power_expected

EXPECTED = {'0,0,0,0': {'count': 2, 'digest': '830c3361195c5980e0a74eadef8c529b60d8638e94b3c1e4b3ddca2acc664b61', 'current': '45ccb9ba0b2f738e8f59c14466bc38c71aeb9d8670cec1a5571e0cf84bf6b1a7'}, '0,0,0,1': {'count': 2, 'digest': '48902c7749920b712fa023ba21ce74c9c173c52f4caf165f9e47ce486c459075', 'current': '76be772a7ddb5894b8500f5adfa3c1ab8dc227d632b2e6ec1839471a0052bf82'}, '0,0,1,0': {'count': 33, 'digest': 'fc87dcca48c4f11a9f427bf2bfd061c90ddb45482ac27788573e93e238fb979e', 'current': '23ebfbe072d0fd99a6499ca64c8bbd2642f6d4841fa3824ec42d8b22ceb6ac85'}, '0,0,1,1': {'count': 4, 'digest': '753b5732e83076718594a3477f97b28aad9e20eb97ea7b45fccc800ae98e6c92', 'current': 'db3783fdbe0299f0407876f1e0dd7bcf8f25ef0172a1aaa607b1426a30a40958'}, '0,1,0,0': {'count': 2, 'digest': '77db88919c2035d7e18befe9aa9823ed49f9be8e6245ffe57fdcd519017f6667', 'current': '721176a2a4ab338cb629dd40135f43c048328ac1f47c632d1ffe09012c8aff9c'}, '0,1,0,1': {'count': 2, 'digest': '18c6d67e3493d886c3e935ac59d8a98a4a4d4b8f190b6b614b96bd80d54f1088', 'current': '012da6ad6d7045271d4f5e546df38c750f2abaf03013c06a56566af044456b8c'}, '0,1,1,0': {'count': 33, 'digest': 'fefc0a2e293748e033f356c4836be8e910f0312c75eab426923465b2ef27b187', 'current': 'b0ba2088666d6b35703afba0a16d498cda9109c7beff5271349f78eedb4e64b7'}, '0,1,1,1': {'count': 4, 'digest': '9ffbb46062aa17683ecd0b9cba48da29644c576a611db2f75f54f5effb9d0d71', 'current': 'cac022798eea07839ccd51b3dc9fe3596870df9ec1d39dfd30cf46340f65c344'}, '1,0,0,0': {'count': 3, 'digest': '023cd528811f1881a4373f5661bb7bbcbb895165ebd2c7654eae4389d623ed90', 'current': 'cccce45eeeae43c1f6f07770c6cffb6f71e26f7ea29b416f072b571126ccb51d'}, '1,0,0,1': {'count': 3, 'digest': '1abdeb0bd2075e952136f41448372d6105c6cf1a098d4a27d77768095fa48e91', 'current': '5484c8f5a7d14f96d80a7934e15a24ed892cd34c5e721f498d4fb7108e4f7823'}, '1,0,1,0': {'count': 23, 'digest': 'b3e7c22829141c35bd4d7b2545e769172a0c6697cc7187ab743ae45d34a34fac', 'current': '5b5a07d62d56eefaee759f14fb31a38595a30316cf4c4c34495764182d00de4f'}, '1,0,1,1': {'count': 5, 'digest': 'ed66052fcde3b2bd0eb237c2134bd804f41e817eb4f3d689b12195c8d0ce1876', 'current': '23583698443263f6d2ffc1d99f15d85b8c45841ab8d085fd469429b488a11e46'}, '1,1,0,0': {'count': 3, 'digest': '1ad44266040df0b460156c2666eea1cf41d57a10c2989909b67e665d9d069631', 'current': 'd3d450afc00e3e1e962cf8a1e4886fd62ba22f53365097b021e959e2f3120194'}, '1,1,0,1': {'count': 3, 'digest': '47cb0d0dd4abbd759dd270e0e068d37be1329f4fa55ad78725d3f2a6a1d2c1ff', 'current': 'c30246d44927318c1bb288afeaf7fd5b4b029647fec07570f74cbd914810f146'}, '1,1,1,0': {'count': 23, 'digest': '1dbcec1c11b8959a5b0395d3fb2bec28c68af7089fbf1da750ea627fc92ce2dd', 'current': 'ed72082ff7f0c22618556e1d9d2b3aa784d52ce5a222aa89184241ddd68ea47f'}, '1,1,1,1': {'count': 5, 'digest': '070a2586825e2732854d58dc3a098ffbbedde587d1e48a78c4eb5d3e7d8342c1', 'current': '7e45b0e56b6b98461bb72de066f8a8d382c40a6c8b79a89a27e6e1257511c6a0'}}


@pytest.mark.parametrize('flags',list(product((False,True),repeat=4)))
def test_all16_predecessor_catalogs_and_complete_core_hashes_are_exact(flags):
    external,battery,sound,corrected=flags
    m=SimpleNamespace(profile=OT756Profile(virtual_external_port=external,virtual_full_battery=battery,
        virtual_sound=sound,virtual_frame_timebase='counter32768'if corrected else'legacy1024'))
    variants=before_source0_power_variants(m);hashes=[sha256(_json(c)).hexdigest()for c in variants]
    old=EXPECTED[','.join(str(int(v))for v in flags)]
    assert len(variants)==old['count']+1 and len(set(hashes))==len(hashes)
    assert sha256(_json(hashes[:-1])).hexdigest()==old['digest']and hashes[-1]==old['current']
    current=state._before_source0_power_configuration(state.configuration(m));previous=state._before_source0_sample_configuration(current)
    assert variants[-1]==previous and set(current)-set(previous)=={'source0_sample_policy'}
    assert all('source0_sample_policy'not in c for c in variants)


def old_identity(m,manifest):
    manifest['identity']['configuration_sha256']=sha256(_json(
        state._before_source0_sample_configuration(state.configuration(m)))).hexdigest()


def sample(manifest):
    rows=[n for n in manifest['graph']['nodes']if n.get('cls')==state._SOURCE0_SAMPLE_CLASS]
    assert len(rows)==1
    return rows[0]['attrs']


@pytest.mark.parametrize('stage',['pristine','source0-pre-request'])
def test_previous_complete_core_adopts_only_empty_owner_without_guest_execution(controlled_library,tmp_path,stage):
    m=controlled_library
    if stage=='source0-pre-request':
        from ot756_source0_sample_helpers import seed_source
        seed_source(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    legacy_source0_sample_projection(m,manifest);old_identity(m,manifest)
    path=tmp_path/'previous.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    clone=load_state(m,path)
    try:
        assert protected(clone)==legacy_power_expected(before)
        assert clone.board.source0_sample.machine is clone
        assert clone.board.source0_sample.phase=='idle'and clone.board.source0_sample.calls==0
        assert (clone.board.source0_sample.last_ticks,clone.board.source0_sample.last_epoch)==(
            clone.board.timers.elapsed_ticks,clone.board.timers.epochs)
        clone.board.source0_sample.validate_state()
        result=save_state(clone,tmp_path/'adopted.ppst')
        assert result['identity']['configuration_sha256']==sha256(_json(state.configuration(m))).hexdigest()
    finally:state.dispose(clone)
    assert protected(m)==before


@pytest.mark.parametrize('change',['current-missing','old-hidden','old-hidden-field','old-hidden-path',
    'old-post-request','foreign-owner','alias-history','clock','bool-calls','history-bound','extra-field'])
def test_sample_authority_and_dedicated_storage_reject_before_memory(controlled_library,tmp_path,monkeypatch,change):
    m=controlled_library
    if change=='old-post-request':
        from ot756_source0_sample_helpers import seed_source
        seed_source(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst');nodes=manifest['graph']['nodes']
    attrs=sample(manifest)
    if change=='current-missing':legacy_source0_sample_projection(m,manifest)
    elif change=='old-hidden':old_identity(m,manifest)
    elif change.startswith('old-'):
        legacy_source0_sample_projection(m,manifest);old_identity(m,manifest);nodes=manifest['graph']['nodes']
        board=next(n['attrs']for n in nodes if n.get('cls')=='ot756.board.Board')
        if change=='old-hidden-field':board['source0_sample']=None
        elif change=='old-hidden-path':nodes.append(dict(kind='dict',path=state._SOURCE0_SAMPLE_PATH+[['attr','pending']],items=[]))
        else:
            from ot756.source0_sample import SP,LR,START
            cpu=manifest['cpu'];assert 'registers'not in cpu
            registers=cpu['banks']['19']['registers'];registers[5]=SP;registers[6]=LR
            cpu['pc']=START+2;cpu['cpsr']=0x33
    elif change=='foreign-owner':attrs['machine']=next(n['attrs']['board']for n in nodes if n.get('cls')=='ot756.machine.OT756Machine')
    elif change=='alias-history':
        attrs['history']=next(n['attrs']['transactions']for n in nodes if n.get('cls')=='ot756.board.Board')
    elif change=='clock':attrs['last_ticks']=1
    elif change=='bool-calls':attrs['calls']=True
    elif change=='history-bound':nodes[attrs['history']['ref']]['maxlen']=64
    elif change=='extra-field':attrs['hidden_receipt']=None
    path=tmp_path/(change+'.ppst');write_fixture(path,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Malformed Source0 sample reached memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def native_boundary(m,stage):
    from ot756 import source0_sample as sample
    from ot756_source0_sample_helpers import seed_source,begin_request,cpu_to,complete
    seed_source(m)
    if stage=='pre-request':return m
    begin_request(m)
    if stage=='pending':return m
    cpu_to(m,sample.POLL)
    assert m.run(1,quantum=1,device_ticks=1)=='budget_exhausted'
    assert m.board.source0_sample.phase=='ready'
    if stage=='ready':return m
    cpu_to(m,sample.POLL);cpu_to(m,sample.POLL+2)
    assert m.board.source0_sample.observed is True
    if stage=='observed':return m
    cpu_to(m,sample.CLEAR+2)
    assert m.board.source0_sample.calls==1 and m.board.source0_sample.phase=='idle'
    return complete(m)if stage=='returned'else m


@pytest.mark.parametrize('stage',['pre-request','pending','ready','observed','cleared','returned'])
def test_native_sample_boundary_full_cpu_blobs_replacement_and_resumed_work(controlled_library,tmp_path,stage):
    from ot756 import source0_sample as sample
    from ot756_source0_sample_helpers import complete
    m=native_boundary(controlled_library,stage);before=protected(m)
    path=tmp_path/(stage+'.ppst');save_state(m,path);clone=load_state(m,path)
    try:
        assert protected(clone)==before and protected(m)==before
        assert clone.board.source0_sample.machine is clone
        if clone.board.source0_sample.owner is not None:
            assert clone.board.source0_sample.owner['source0_handler'] is not clone.board.source0_timer.handler
            assert clone.board.source0_sample.owner['source0_event'] is not clone.board.source0_timer.event
        save_state(clone,tmp_path/(stage+'-again.ppst'))
        assert protected(clone)==before
        if stage not in('pre-request','returned'):
            complete(m);complete(clone)
            assert protected(m)==protected(clone)
            assert m.board.source0_sample.calls==1 and m.read(sample.OUTPUT,4)==b'\0\xA5\0\0'
    finally:state.dispose(clone)


@pytest.mark.parametrize('field',['source0_handler','source0_event'])
def test_active_packet_cannot_alias_live_source0_owner_before_memory(controlled_library,tmp_path,monkeypatch,field):
    m=native_boundary(controlled_library,'pending');manifest,blobs=capture(m,tmp_path/'active.ppst')
    nodes=manifest['graph']['nodes'];attrs=sample(manifest)
    owner=nodes[attrs['owner']['ref']]['items']
    source=next(n['attrs']for n in nodes if n.get('cls')=='ot756.source0_timer.Source0TimerIRQ')
    next(pair for pair in owner if pair[0]==field)[1]=deepcopy(source['handler'if field=='source0_handler'else'event'])
    path=tmp_path/(field+'.ppst');write_fixture(path,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Aliased sample packet reached memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('stage',['pending','ready','observed'])
def test_old_nested_source1_sample_at_same_leaf_stack_remains_its_own_owner(controlled_library,tmp_path,stage):
    from ot756 import source0_sample as source0
    from test_ot756_source1_siblings_nested import prepare,at_boundary,complete
    from test_ot756_source1_sample import cpu_until
    m=prepare(controlled_library,'sample',h=0x3C288,depth=2);at_boundary(m,'sample')
    assert m.cpu.reg(13)==source0.SP and m.cpu.reg(14)==source0.LR
    assert m.board.source1_sample.owner is not None and m.board.frame_clock.handler is not None
    if stage!='pending':
        cpu_until(m,source0.POLL)
        assert m.run(1,quantum=1,device_ticks=1)=='budget_exhausted'
        assert m.board.source1_sample.phase=='ready'
        if stage=='observed':cpu_until(m,source0.POLL);cpu_until(m,source0.POLL+2)
    assert not m.board.source0_sample.owns_site(source0.STATUS)
    manifest,blobs=capture(m,tmp_path/'nested-source1.ppst')
    legacy_source0_sample_projection(m,manifest);old_identity(m,manifest)
    path=tmp_path/'before-source0-sample.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    clone=load_state(m,path)
    try:
        assert protected(clone)==before==protected(m)
        complete(m,'sample');complete(clone,'sample')
        assert protected(m)==protected(clone)
        assert m.board.source1_sample.calls==1 and m.board.source0_sample.calls==0
    finally:state.dispose(clone)
