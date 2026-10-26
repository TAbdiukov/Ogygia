"""Bounded factory NOR migration and archive ownership, without native boot."""
from dataclasses import replace
from hashlib import sha256

import pytest

from ot756 import state
from ot756.flash import (BASE,FACTORY_START,FACTORY_END,FACTORY_SLOT_SIZE,
                         FACTORY_SECTOR,SECTOR_SIZE,PROGRAM_TICKS,ERASE_TICKS)
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.savestates import load_state,save_state,_json,StateGraph
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link_state import capture,write_fixture,protected
from ot756_factory_state_helpers import before_factory_variants
from ot756_queued_latch_state_helpers import before_queued_latch_variants,legacy_queued_latch_projection


@pytest.fixture
def factory_phone(firmware,tmp_path):
    m=OT756Machine(firmware,OT756Profile(virtual_external_port=True),
                   output=tmp_path/'phone',fresh=True)
    try:yield m
    finally:state.dispose(m)


def old_identity(m,manifest):
    legacy_queued_latch_projection(m,manifest)
    previous=state._before_factory_configuration(state.configuration(m))
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()


def append_value(manifest,value,path):
    nodes=manifest['graph']['nodes'];graph=StateGraph(state)
    encoded=graph.encode(value,path);offset=len(nodes)
    def adjust(item):
        if type(item)is dict:
            if set(item)=={'ref'}:item['ref']+=offset
            else:
                for child in item.values():adjust(child)
        elif type(item)is list:
            for child in item:adjust(child)
    adjust(encoded)
    for node in graph.nodes:adjust(node)
    assert not graph.blobs
    nodes.extend(graph.nodes)
    return encoded


@pytest.mark.parametrize('corrected', (False,True))
def test_factory_identity_appends_only_the_complete_previous_core(factory_phone,corrected):
    m=factory_phone
    m.profile=replace(m.profile,virtual_frame_timebase='counter32768'if corrected else'legacy1024')
    current=state._before_queued_latch_configuration(state.configuration(m));previous=state._before_factory_configuration(current)
    variants=before_queued_latch_variants(m)
    assert variants[-1]==previous and variants[:-1]==before_factory_variants(m)
    assert {k for k in current if current[k]!=previous[k]}==set(state._FACTORY_CURRENT_POLICIES)
    assert all(all(c.get(k)==v for k,v in state._FACTORY_PREVIOUS_POLICIES.items()) for c in variants)
    assert len({sha256(_json(c)).hexdigest()for c in variants})==len(variants)


def test_previous_factory_identity_adopts_protected_error_status_without_mutation(factory_phone,tmp_path):
    m=factory_phone
    m.flash.read_only=True
    m.flash.write(FACTORY_START,2,0x40);m.flash.write(FACTORY_START,2,0)
    m.flash.read_only=False
    assert m.flash.status==0x92 and m.flash.pending is None and not m.flash.unlocked
    manifest,blobs=capture(m,tmp_path/'current.ppst');old_identity(m,manifest)
    path=tmp_path/'previous.ppst';write_fixture(path,manifest,blobs)
    before=protected(m);clone=load_state(m,path)
    try:
        assert clone.flash.snapshot()==m.flash.snapshot()
        assert clone.cpu.snapshot()==m.cpu.snapshot()
        assert clone.flash._commit_observer.__self__ is clone.flash_execute
        clone.flash_execute.assert_clean()
        saved=save_state(clone,tmp_path/'adopted.ppst')
        assert saved['identity']['configuration_sha256']==sha256(_json(state.configuration(m))).hexdigest()
        assert protected(m)==before
    finally:state.dispose(clone)


@pytest.mark.parametrize('activity',('sector','unlock64','unlock65','phase','pending','array-alias'))
def test_old_factory_identity_rejects_factory_activity_before_memory_preparation(
        factory_phone,tmp_path,monkeypatch,activity):
    m=factory_phone;manifest,blobs=capture(m,tmp_path/'current.ppst');old_identity(m,manifest)
    nodes=manifest['graph']['nodes'];attrs=next(n for n in nodes if n.get('cls')=='ot756.flash.NorFlash')['attrs']
    if activity=='sector':
        start=FACTORY_SECTOR*SECTOR_SIZE;data=bytearray(m.flash._baseline[start:start+SECTOR_SIZE])
        data[FACTORY_START-BASE-start]^=1;name='blobs/factory-fixture.bin';blobs[name]=bytes(data)
        manifest['blobs'][name]=dict(bytes=len(data),sha256=sha256(data).hexdigest())
        nodes[attrs['sectors']['ref']]['items'].append([FACTORY_SECTOR,dict(blob=name,mutable=False)])
    elif activity.startswith('unlock'):
        nodes[attrs['unlocked']['ref']]['items'].append(int(activity[-2:]))
    elif activity=='phase':attrs.update(phase='program',phase_address=FACTORY_START)
    elif activity=='pending':
        attrs['pending']=append_value(manifest,dict(kind='program',address=FACTORY_START,
            value=0,remaining=PROGRAM_TICKS,suspended=False),[['attr','flash'],['attr','pending']])
    else:
        region=next(r for r in manifest['memory']if r['base']<=FACTORY_START<r['base']+r['size'])
        name=region['blob'];data=bytearray(blobs[name]);data[FACTORY_START-region['base']]^=1
        blobs[name]=bytes(data);manifest['blobs'][name]['sha256']=sha256(data).hexdigest()
    path=tmp_path/(activity+'.ppst');write_fixture(path,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Old factory activity reached saved-memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError,match='factory activity'):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('stage',('program-phase','program-pending','erase-suspended','committed'))
def test_current_factory_archive_retains_owned_work_and_fresh_projection(factory_phone,tmp_path,stage):
    m=factory_phone;target=FACTORY_START
    for value in(0x60,0xD0,0xFF):m.flash.write(target,2,value)
    if stage=='erase-suspended':
        m.flash.write(target,2,0x20);m.flash.write(target,2,0xD0);m.flash.write(target,2,0xB0)
    else:
        m.flash.write(target,2,0x40)
        if stage!='program-phase':m.flash.write(target,2,0)
        if stage=='committed':m.flash.advance(PROGRAM_TICKS);m.flash.write(target,2,0xFF)
    path=tmp_path/(stage+'.ppst');before=protected(m);save_state(m,path);clone=load_state(m,path)
    try:
        # A replacement normally retains the user's durable destination. This
        # controlled continuation uses an independent file so its real commits
        # do not change the source machine's shared local backing.
        clone.flash.path=tmp_path/(stage+'-clone.nv')
        assert clone.flash.snapshot()==m.flash.snapshot()
        assert clone.cpu.snapshot()==m.cpu.snapshot()
        assert clone.flash._commit_observer.__self__ is clone.flash_execute
        clone.flash_execute.assert_clean()
        if stage=='program-phase':clone.flash.write(target,2,0)
        elif stage=='erase-suspended':clone.flash.write(target,2,0xD0)
        clone.flash.advance(ERASE_TICKS if stage=='erase-suspended'else PROGRAM_TICKS)
        clone.flash.write(target,2,0xFF)
        clone.flash_execute.assert_clean()
        assert clone.read(target,2)==clone.flash._array(target,2)
        save_state(clone,tmp_path/(stage+'-again.ppst'))
        assert protected(m)==before
    finally:state.dispose(clone)


@pytest.mark.parametrize('old',(False,True))
@pytest.mark.parametrize('field',('_commit_observer','_commit_owner'))
def test_factory_archive_rejects_host_commit_attachments_before_memory(
        factory_phone,tmp_path,monkeypatch,old,field):
    m=factory_phone;manifest,blobs=capture(m,tmp_path/'current.ppst')
    if old:old_identity(m,manifest)
    attrs=next(n for n in manifest['graph']['nodes']if n.get('cls')=='ot756.flash.NorFlash')['attrs']
    attrs[field]=None
    path=tmp_path/'host-attachment.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('Excluded NOR host attachment reached memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError,match='excluded NOR commit attachment'):load_state(m,path)
    assert protected(m)==before
