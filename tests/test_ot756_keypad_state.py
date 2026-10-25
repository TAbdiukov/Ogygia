"""Keypad archive ownership and exact old polling-only compatibility.

Original three-instruction status reads below prove snapshot consumption only;
they do not claim complete IRQ2 delivery, scanning, messages or GUI actions.
"""
from contextlib import contextmanager
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants

import pytest

from ot756 import state
from ot756.keypad import STATUS,DRIVE
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from ot756_keypad_state_helpers import legacy_keypad_projection
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_f804_state import configured
from test_ot756_sim_state import forbid_load_work
from test_ot756_keypad_irq2 import wire,latch,native_status,install_wiring_original_tail

KEYPAD='ot756.keypad.Keypad'
IRQ='ot756.interrupts.InterruptController'
BOARD='ot756.board.Board'
PREVIOUS_KEYPAD={
    (False,False):'a573daa03d642d9aaf8186d78e133b2b3bb72110fae963ab6222dec83a93182b',
    (False,True):'6cc75ca201d5dbc8bb8e881374b0b3edf467fe2fead5170ecb9fc6f1af6457e6',
    (True,False):'2369c20fc6f5ea258d4a02b993c991adf3bdc534500fb982be5b3b15547fef26',
    (True,True):'03cbb56948704c024c36054a032b5c55ddfeb08ebe8ad5c1063041f9278f21a6'}
CATALOG_PREFIX={
    (False,False):'39064566dcfa27731762f9c0cabd12a8d3e4b60535874c5fb5723d9c743fb46a',
    (False,True):'f8be4d43b7ff7fdb659326d829410cab36a4a5d1bbb57513bb046bf9ad0e6aaa',
    (True,False):'a45639d834c64ec6edbdbefcaf5126a23e5066d328d1d7377786acf9eb3b2974',
    (True,True):'1f4ec557efb4c741d106a5cd44984c160235b11b1c0e63bb36ae466ce5df3503'}


@pytest.mark.parametrize('available',(False,True))
@pytest.mark.parametrize('battery',(False,True))
def test_all26_or15_previous_complete_identities_and_order_remain_exact(available,battery):
    m=configured(available,battery);variants=before_sound_variants(m)
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    assert len(variants)==(18 if available else 29)
    assert sha256(_json(variants[:-3])).hexdigest()==CATALOG_PREFIX[available,battery]
    assert sha256(_json(variants[-3])).hexdigest()==PREVIOUS_KEYPAD[available,battery]
    current=state._before_ui_leaf_type_configuration(state.configuration(m))
    assert {k for k in current if current.get(k)!=variants[-3].get(k)}=={'keypad_policy'}
    assert variants[-3]==state._before_keypad_configuration(current)
    assert all(c['keypad_policy']==state._KEYPAD_PREVIOUS_POLICY for c in variants[:-2])
    for previous in variants:
        assert _matches_identity(m,state,dict(_identity(m,state),configuration_sha256=sha256(_json(previous)).hexdigest()))


def test_new_keypad_cannot_cross_with_a_partial_old_family_identity():
    m=configured();config=state.configuration(m)
    config.update(state._SOURCE1_FAMILY_PREVIOUS_POLICIES)
    assert not _matches_identity(m,state,dict(_identity(m,state),configuration_sha256=sha256(_json(config)).hexdigest()))


@contextmanager
def no_load_work(monkeypatch,m):
    with monkeypatch.context() as p:
        guard=forbid_load_work(p,m)
        def forbidden(*args,**kwargs):pytest.fail('loading generated keypad input or consumed status')
        for name in ('set_contact','set_host_contact','_edge_plan','_commit_contacts','read','write'):
            p.setattr(type(m.board.keypad),name,forbidden)
        try:yield
        finally:guard.__exit__(None,None,None)


def old_identity(m,manifest):
    legacy_keypad_projection(m,manifest)
    manifest['identity']['configuration_sha256']=sha256(_json(
        state._before_keypad_configuration(state.configuration(m)))).hexdigest()


@pytest.mark.parametrize('stage',('empty','held','multiple-held','installed-empty','installed-held','full-drive'))
def test_old_contacts_restore_without_arming_or_replaying_an_edge(controlled_library,tmp_path,monkeypatch,stage):
    m=controlled_library;k=m.board.keypad
    if stage in ('held','multiple-held','installed-held'):k.set_contact(0,0,True)
    if stage=='multiple-held':k.set_contact(1,1,True)
    if stage.startswith('installed-'):install_wiring_original_tail(m)
    if stage=='full-drive':k.write(DRIVE,2,0xFFFF)
    assert k.irq_armed is False and k.irq_latch==0
    manifest,blobs=capture(m,tmp_path/'current.ppst');old_identity(m,manifest)
    path=tmp_path/'CONTROLLED-polling-keypad.ppst';write_fixture(path,manifest,blobs)
    before=protected(m)
    with no_load_work(monkeypatch,m):
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==before==protected(m)
        assert clone.board.keypad.irq_armed is False and clone.board.keypad.irq_latch==0
        assert 2 not in clone.board.interrupts.owners and not clone.board.interrupts.causes&4
        saved=save_state(clone,tmp_path/'current-resave.ppst')
        assert saved['identity']==_identity(clone,state)
        assert protected(load_state(clone,tmp_path/'current-resave.ppst'))==before
    if stage.startswith('installed-'):
        assert native_status(clone)==0x8000
        # Installed wiring alone did nothing. This later effective edge arms.
        clone.board.keypad.set_contact(0,0,stage=='installed-empty')
        assert native_status(clone)==(2 if stage=='installed-empty' else 1)
    assert protected(m)==before


def current_stage(m,stage):
    wire(m);k=m.board.keypad
    if type(stage)is int:latch(m,stage)
    elif stage=='consumed':latch(m,2);assert k.read(STATUS,2)==2
    elif stage=='manual-host-release':
        k.set_contact(0,0,True);k.set_host_contact(0,0,True);k.set_host_contact(0,0,False)
        assert k.contacts==[0] and k.irq_latch==2 and not k._host_contacts
    else:assert stage=='idle'
    return m


@pytest.mark.parametrize('stage',('idle',1,2,3,'consumed','manual-host-release'))
def test_current_pending_or_consumed_snapshot_restores_without_replay(controlled_library,tmp_path,monkeypatch,stage):
    m=current_stage(controlled_library,stage);before=protected(m);expected=m.board.keypad.irq_latch or 0x8000
    path=tmp_path/'CONTROLLED-current-keypad.ppst';save_state(m,path)
    with no_load_work(monkeypatch,m):
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==before==protected(m)
        save_state(clone,tmp_path/'resave.ppst')
        assert protected(load_state(clone,tmp_path/'resave.ppst'))==before
    assert native_status(clone)==expected
    assert clone.board.keypad.irq_latch==0 and not clone.board.interrupts.causes&4
    assert protected(m)==before


def write_rejects_before_memory(m,manifest,blobs,path,monkeypatch):
    write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *a:pytest.fail('malformed keypad reached memory preparation'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('which',('missing-armed','missing-latch','firmware','host-contacts',
    'foreign-machine','alias-contacts','hidden-contacts','unsorted','duplicate','bool-contact','out-of-range',
    'drive-bool','drive-large','armed-int','latch-bool','latch-negative','latch-large','unarmed-latch',
    'missing-owner','foreign-owner','missing-cause'))
def test_current_schema_and_irq_mismatches_reject_before_memory(controlled_library,tmp_path,monkeypatch,which):
    m=current_stage(controlled_library,2);manifest,blobs=capture(m,tmp_path/'current.ppst');g=manifest['graph']
    node=object_node(g,KEYPAD);a=node['attrs'];contacts=g['nodes'][a['contacts']['ref']]
    irq=object_node(g,IRQ)['attrs'];owners=g['nodes'][irq['owners']['ref']]['items']
    if which.startswith('missing-') and which in ('missing-armed','missing-latch'):
        del a['irq_armed' if which=='missing-armed' else 'irq_latch']
    elif which=='firmware':a['firmware']=None
    elif which=='host-contacts':a['_host_contacts']=a['contacts']
    elif which=='foreign-machine':a['machine']=object_node(g,BOARD)['attrs']['keypad']
    elif which=='alias-contacts':object_node(g,BOARD)['attrs']['configuration']=a['contacts']
    elif which=='hidden-contacts':g['nodes'].append(dict(kind='list',path=node['path']+[['attr','hidden']],items=[]))
    elif which=='unsorted':contacts['items']=[2,1]
    elif which=='duplicate':contacts['items']=[0,0]
    elif which=='bool-contact':contacts['items']=[True]
    elif which=='out-of-range':contacts['items']=[25]
    elif which=='drive-bool':a['drive_latch']=True
    elif which=='drive-large':a['drive_latch']=0x10000
    elif which=='armed-int':a['irq_armed']=1
    elif which=='latch-bool':a['irq_latch']=True
    elif which=='latch-negative':a['irq_latch']=-1
    elif which=='latch-large':a['irq_latch']=4
    elif which=='unarmed-latch':a['irq_armed']=False;owners[:]=[p for p in owners if p[0]!=2]
    elif which=='missing-owner':owners[:]=[p for p in owners if p[0]!=2]
    elif which=='foreign-owner':next(p for p in owners if p[0]==2)[1]='foreign'
    elif which=='missing-cause':irq['causes']&=~4
    else:raise AssertionError(which)
    write_rejects_before_memory(m,manifest,blobs,tmp_path/'CONTROLLED-invalid.ppst',monkeypatch)


@pytest.mark.parametrize('which',('new-fields','owner','cause'))
def test_old_policy_cannot_carry_current_keypad_ownership(controlled_library,tmp_path,monkeypatch,which):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst')
    from ot756_uart_state_helpers import legacy_uart_projection
    legacy_uart_projection(m,manifest)
    if which!='new-fields':legacy_keypad_projection(m,manifest)
    manifest['identity']['configuration_sha256']=sha256(_json(
        state._before_keypad_configuration(state.configuration(m)))).hexdigest()
    irq=object_node(manifest['graph'],IRQ)['attrs']
    if which=='owner':manifest['graph']['nodes'][irq['owners']['ref']]['items'].append([2,'contact-matrix'])
    elif which=='cause':irq['causes']|=4
    write_rejects_before_memory(m,manifest,blobs,tmp_path/'CONTROLLED-old-invalid.ppst',monkeypatch)


def test_held_host_owner_stays_unsaveable_and_final_release_keeps_latched_edge(controlled_library,tmp_path,monkeypatch):
    m=wire(controlled_library);k=m.board.keypad;k.set_host_contact(0,0,True)
    before=protected(m);path=tmp_path/'held-host.ppst'
    with pytest.raises(ValueError,match='Release OT756 host keys'):save_state(m,path)
    assert not path.exists() and protected(m)==before
    k.release_host_contacts();assert not k.contacts and k.irq_latch==3
    before=protected(m);path=tmp_path/'released-host.ppst';save_state(m,path)
    with no_load_work(monkeypatch,m):
        clone=load_state(m,path)
        assert protected(clone)==before==protected(m)
        assert not getattr(clone.board.keypad,'_host_contacts',{})
    assert native_status(clone)==3
