"""Current camera ownership and additive dormant archive adoption."""
from copy import deepcopy
from hashlib import sha256

import pytest
from ot756 import state
from phoneemu.savestates import load_state,save_state,_json,StateGraph
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link import link_machine,start,until,advance_epoch,RETURN
from test_ot756_camera import camera_machine,consume_camera_reply,preview_metadata,drain_native,PAYLOAD
from test_ot756_external_link_state import capture,write_fixture
from ot756_camera_state_helpers import legacy_camera_projection,before_camera_variants
from ot756_factory_state_helpers import before_factory_variants


@pytest.mark.parametrize('stage',('ready','pending23','event23','partial-read','consumed-frame','pending26',
                                  'cancel-half','retry-queued'))
def test_real_camera_wire_boundaries_restore_owned_protocol(camera_machine,tmp_path,stage):
    m=camera_machine
    if stage!='ready':
        from test_ot756_external_link_mode_completion import request
        request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
        request(m,0x22,[])
        if stage not in('pending23',):
            consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
            if stage=='event23':advance_epoch(m)
            elif stage in('cancel-half','retry-queued'):
                advance_epoch(m)
                start(m,0x03B24CE6);until(m,0x03B24D16)
                m.write(0x0315F7E0,b'\1')  # Original consumer inhibit input.
                start(m,0x03B27484)
                until(m,0x03B2751C if stage=='cancel-half' else RETURN)
                assert m.board.external_link.camera.cancel_mask==(1 if stage=='cancel-half' else None)
            else:
                preview_metadata(m)
                if stage=='partial-read':
                    start(m,0x03BBA336,((0,PAYLOAD),(1,0x1000),(2,16)));until(m,RETURN)
                else:
                    drain_native(m)
                    if stage=='pending26':request(m,0x25,[])
    before=deepcopy(m.board.external_link.summary()),m.cpu.snapshot(),m.board.timers.elapsed_ticks
    path=tmp_path/(stage+'.ppst');save_state(m,path);clone=load_state(m,path)
    try:
        assert clone is not m
        assert (clone.board.external_link.summary(),clone.cpu.snapshot(),clone.board.timers.elapsed_ticks)==before
        assert clone.board.external_link.camera.machine is clone
        clone.board.external_link.validate_state()
        save_state(clone,tmp_path/(stage+'-again.ppst'))
        assert (m.board.external_link.summary(),m.cpu.snapshot(),m.board.timers.elapsed_ticks)==before
    finally:state.dispose(clone)


def test_previous_complete_identity_adopts_only_dormant_camera(link_machine,tmp_path):
    m=link_machine;path=tmp_path/'current.ppst';manifest,blobs=capture(m,path)
    current=state.configuration(m);previous=state._before_factory_configuration(current);previous.pop('camera_policy')
    assert before_factory_variants(m)[-1]==previous
    assert before_factory_variants(m)[:-1]==before_camera_variants(m)
    legacy_camera_projection(m,manifest)
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()
    old=tmp_path/'pre-camera.ppst';write_fixture(old,manifest,blobs)
    before=deepcopy(m.board.external_link.summary())
    clone=load_state(m,old)
    try:
        assert clone.board.external_link.summary()==before
        again=save_state(clone,tmp_path/'adopted.ppst')
        assert again['identity']['configuration_sha256']==sha256(_json(current)).hexdigest()
    finally:state.dispose(clone)


@pytest.mark.parametrize('changed',('current-omission','legacy-hidden','offset','alias','foreign-owner'))
def test_camera_archive_does_not_hide_or_authorize_new_work(link_machine,tmp_path,changed):
    m=link_machine;manifest,blobs=capture(m,tmp_path/'current.ppst')
    if changed=='current-omission':legacy_camera_projection(m,manifest)
    elif changed=='legacy-hidden':
        previous=state._before_factory_configuration(state.configuration(m));previous.pop('camera_policy')
        manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()
    else:
        nodes=manifest['graph']['nodes']
        camera=next(n for n in nodes if n.get('cls')==state._CAMERA_CLASS)['attrs']
        if changed=='offset':camera['frame_offset']=2
        elif changed=='alias':camera['response_words']=next(n for n in nodes if n.get('cls')=='ot756.external_link.ExternalLink')['attrs']['arguments']
        else:camera['machine']=next(n for n in nodes if n.get('cls')=='ot756.external_link.ExternalLink')['attrs']['camera']
    target=tmp_path/(changed+'.ppst');write_fixture(target,manifest,blobs)
    before=deepcopy(m.board.external_link.summary()),m.cpu.snapshot()
    with pytest.raises(ValueError):load_state(m,target)
    assert (m.board.external_link.summary(),m.cpu.snapshot())==before


@pytest.mark.parametrize('activity',('reply','pending','event','response','history','read-selector'))
def test_old_identity_without_camera_nodes_rejects_new_wire_provenance_before_mapping(
        link_machine,tmp_path,monkeypatch,activity):
    m=link_machine;manifest,blobs=capture(m,tmp_path/'current.ppst')
    previous=state._before_factory_configuration(state.configuration(m));previous.pop('camera_policy')
    legacy_camera_projection(m,manifest)
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()
    nodes=manifest['graph']['nodes']
    link=next(n for n in nodes if n.get('cls')=='ot756.external_link.ExternalLink')['attrs']
    base=[['attr','board'],['attr','external_link']]
    def encode(value,path):
        graph=StateGraph(state);encoded=graph.encode(value,path);offset=len(nodes)
        def adjust(value):
            if type(value)is dict:
                if set(value)=={'ref'}:value['ref']+=offset
                else:
                    for child in value.values():adjust(child)
            elif type(value)is list:
                for child in value:adjust(child)
        adjust(encoded)
        for node in graph.nodes:adjust(node)
        nodes.extend(graph.nodes)
        return encoded
    packet=dict(code=0x20,words=[0],cursor=0,ticks=0,epoch=0)
    if activity=='reply':link['reply']=encode(packet,base+[['attr','reply']])
    elif activity=='event':
        packet.update(code=0x23,words=[0,12288,0,0])
        link['event']=encode(packet,base+[['attr','event']])
    elif activity=='pending':
        pending=nodes[link['pending']['ref']]['items']
        pending.append(encode(dict(kind='reply',code=0x20,words=[0],ticks=0,epoch=0,entries=0,pc=0x03BBA3D4),
                              base+[['attr','pending'],['index',0]]))
    elif activity=='history':
        rows=nodes[link['history']['ref']]['items']
        rows.append(encode(dict(kind='command',opcode=0x20,arguments=[1,1,0,0],ticks=0,epoch=0),
                           base+[['attr','history'],['index',len(rows)]]))
    elif activity=='read-selector':link['index']=0x1000
    else:link['response_code']=0x23
    target=tmp_path/(activity+'.ppst');write_fixture(target,manifest,blobs)
    before=deepcopy(m.board.external_link.summary()),m.cpu.snapshot()
    def forbidden(*args,**kwargs):pytest.fail('Old camera activity reached saved-memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError,match='camera activity'):load_state(m,target)
    assert (m.board.external_link.summary(),m.cpu.snapshot())==before
