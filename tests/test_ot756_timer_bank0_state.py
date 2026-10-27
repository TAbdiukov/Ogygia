"""Timer-bank schema compatibility without load-time ticks, IRQs or defaults.

Original native initializer/programmer/handler fragments come from the retained
controlled bank fixture. Old projected archives lose only three demonstrably
pristine timer fields; current SIM and source0 activity remains intact.
"""
from copy import deepcopy
from hashlib import sha256
from ot756_keypad_state_helpers import legacy_keypad_projection

from ot756_sound_state_helpers import before_sound_variants
from ot756_source0_power_state_helpers import legacy_power_expected

import pytest

from ot756 import state
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_sim_state import (configured,EXPECTED_CATALOG,PRIOR_CURRENT,PREVIOUS_GIF,
    PREVIOUS_NOR,PRE_BATTERY,PREVIOUS_FULL,PREVIOUS_WINDOW,PREVIOUS_COMPLETE,
    PREVIOUS_LATCH,PREVIOUS_CORE,PREVIOUS_SIM,forbid_load_work)
from test_ot756_card_channel_transport import reset_pending,setup
from test_ot756_deadline_latch_state import old_valid_boundary
from test_ot756_timer_bank0 import seed,fragment,arm,retired_entry,epoch,write,status

TIMER='ot756.timers.Timers'
BOARD='ot756.board.Board'
IRQ='ot756.interrupts.InterruptController'
PATH=[['attr','board'],['attr','timers']]
PREVIOUS_BANK={
    (False,False):'766176b33212d8843eeda9cd00863464e5fa9a3a99d4b1eaa2678de2ca7e2fd8',
    (False,True):'00bff6986d840830da78d029f7dc88bc67fd8f1523bb71dda2becc28d9f606c3',
    (True,False):'e5c5e1d7ef932edb73c4c98c076414af12c25ee894f735faea5438b2200db01a',
    (True,True):'860c080228058b8c9b44b0841a1dd532b613f3ea6414117a66761b6df21f5852',
}


@pytest.mark.parametrize('available',(False,True))
@pytest.mark.parametrize('battery',(False,True))
def test_all24_or13_prior_complete_identities_are_exact_before_single_append(available,battery):
    m=configured(available,battery);variants=before_sound_variants(m);key=str(available).lower()
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    expected=[*EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key],PREVIOUS_NOR[key],
        PRE_BATTERY[key],PREVIOUS_FULL[available,battery],PREVIOUS_WINDOW[available,battery],
        PREVIOUS_COMPLETE[available,battery],PREVIOUS_LATCH[available,battery],
        PREVIOUS_CORE[available,battery],PREVIOUS_SIM[available,battery]]
    assert [sha256(_json(c)).hexdigest() for c in variants[:-5]]==expected
    assert len(variants)==(18 if available else 29)
    assert sha256(_json(variants[-5])).hexdigest()==PREVIOUS_BANK[available,battery]
    current=state._before_source1_family_configuration(state.configuration(m))
    assert {k for k in current if current[k]!=variants[-5][k]}=={'timer_policy'}
    for previous in variants:
        assert _matches_identity(m,state,dict(_identity(m,state),
            configuration_sha256=sha256(_json(previous)).hexdigest()))


@pytest.mark.parametrize('changed',('foreign-timer','old-timer-foreign-card','new-timer-old-card'))
def test_timer_policy_does_not_create_new_crossproducts(changed):
    m=configured();config=state.configuration(m)
    if changed=='foreign-timer':config['timer_policy']+='-foreign'
    elif changed=='old-timer-foreign-card':
        config=state._before_bank_timer_configuration(config);config['card_channel_transport_policy']+='-foreign'
    else:config['card_channel_config_policy']=state._SIM_OLD_BANK_POLICY
    assert not _matches_identity(m,state,dict(_identity(m,state),
        configuration_sha256=sha256(_json(config)).hexdigest()))


def project_old_timer(m,manifest):
    legacy_keypad_projection(m,manifest)
    t=m.board.timers;t.validate_state()
    assert (t.bank_ticks,t.bank_status,t.bank_programs)==(0,0,{})
    assert not m.board.requested_clock_mask&0x20
    assert all(not t.configuration.get(base,0)&0x4800 for base in t.BANKS)
    irq=m.board.interrupts
    assert all(s not in irq.owners and not irq.causes&(1<<s) for s in (21,22,23))
    g=manifest['graph'];a=object_node(g,TIMER)['attrs'];index=a['bank_programs']['ref']
    assert g['nodes'][index]=={'kind':'dict','path':PATH+[['attr','bank_programs']],'items':[]}
    for field in ('bank_ticks','bank_status','bank_programs'):del a[field]
    del g['nodes'][index]
    def renumber(value):
        if type(value)is dict:
            if set(value)=={'ref'}:
                assert value['ref']!=index
                if value['ref']>index:value['ref']-=1
            else:
                for child in value.values():renumber(child)
        elif type(value)is list:
            for child in value:renumber(child)
    renumber(g)
    previous=state._before_bank_timer_configuration(state.configuration(m))
    assert previous==before_sound_variants(m)[:-1][-5]
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()


@pytest.mark.parametrize('stage',('pristine','source1-low','nested-selected','nested-retired','SIM-reset-pending','SIM-event'))
def test_old_inactive_timer_restores_without_changing_other_active_owners(controlled_library,tmp_path,monkeypatch,stage):
    m=controlled_library
    if stage=='SIM-reset-pending':reset_pending(m)
    elif stage=='SIM-event':setup(m)
    elif stage!='pristine':old_valid_boundary(m,stage)
    manifest,blobs=capture(m,tmp_path/'current.ppst');project_old_timer(m,manifest)
    path=tmp_path/'CONTROLLED-old-inactive-timer.ppst';write_fixture(path,manifest,blobs)
    before=protected(m);patch=forbid_load_work(monkeypatch,m)
    try:
        monkeypatch.setattr(type(m.board.timers),'advance',lambda *a:pytest.fail('load advanced timer'))
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==legacy_power_expected(before) and protected(m)==before
        assert clone.board.timers._machine is clone
        assert (clone.board.timers.bank_ticks,clone.board.timers.bank_status,clone.board.timers.bank_programs)==(0,0,{})
        saved=save_state(clone,tmp_path/'current-resave.ppst')
        assert set(object_node(saved['graph'],TIMER)['attrs'])==state._BANK_TIMER_FIELDS
        assert protected(load_state(clone,tmp_path/'current-resave.ppst'))==legacy_power_expected(before)
    finally:patch.__exit__(None,None,None)


@pytest.mark.parametrize('stage',('fraction','armed','latched-both','native-retired'))
def test_current_bank_receipts_roundtrip_without_reasserting_or_observing(controlled_library,tmp_path,monkeypatch,stage):
    m=seed(controlled_library)
    if stage=='fraction':m.board.requested_clock_mask|=0x20;epoch(m,10)
    else:
        arm(m,a=0xFFFF if stage=='latched-both' else None,b=0xFFFF)
        retired_entry(m)
        if stage!='armed':epoch(m,11)
        if stage=='native-retired':fragment(m,0x03B420B0)
    before=protected(m);path=tmp_path/'current.ppst';save_state(m,path)
    with monkeypatch.context() as patch:
        patch.setattr(type(m.board.timers),'advance',lambda *a:pytest.fail('load advanced timer'))
        patch.setattr(type(m.board.interrupts),'set_source',lambda *a,**kw:pytest.fail('load changed IRQ cause'))
        clone=load_state(m,path)
    assert clone is not m and protected(clone)==before==protected(m)
    assert clone.board.timers._machine is clone
    save_state(clone,tmp_path/'resaved.ppst')
    if stage=='latched-both':
        assert status(clone)==6
        fragment(clone,0x03B420B0)
        assert status(clone)==0 and not clone.board.interrupts.causes&(1<<21)


@pytest.mark.parametrize('changed',('missing','host-ref','bool-ticks','status-without-owner',
    'config-alias','program-alias','hidden-node','receipt-entry','receipt-bool',
    'clocked-bank1','clocked-unknown-mode','clocked-reload','latched-entry-equality'))
def test_current_timer_schema_rejects_before_mapping_without_live_changes(controlled_library,tmp_path,monkeypatch,changed):
    m=seed(controlled_library)
    if changed.startswith('clocked-'):m.board.requested_clock_mask|=0x20
    else:arm(m,b=0xFFFF)
    if changed=='latched-entry-equality':retired_entry(m);epoch(m,11)
    manifest,blobs=capture(m,tmp_path/'current.ppst');g=manifest['graph'];a=object_node(g,TIMER)['attrs']
    if changed=='missing':del a['bank_ticks']
    elif changed=='host-ref':a['_machine']=g['root']
    elif changed=='bool-ticks':a['bank_ticks']=False
    elif changed=='status-without-owner':a['bank_status']=4
    elif changed=='config-alias':a['bank_programs']=a['configuration']
    elif changed=='hidden-node':g['nodes'].append(dict(kind='dict',path=PATH+[['attr','hidden']],items=[]))
    elif changed.startswith('clocked-'):
        configuration=g['nodes'][a['configuration']['ref']]['items']
        if changed=='clocked-bank1':
            next(pair for pair in configuration if pair[0]==0x06009100)[1]|=0x4800
        elif changed=='clocked-unknown-mode':
            next(pair for pair in configuration if pair[0]==0x06009000)[1]^=1
        else:configuration.append([0x06009008,0xFFFF])
    else:
        programs=g['nodes'][a['bank_programs']['ref']]
        record=g['nodes'][programs['items'][0][1]['ref']]
        if changed=='program-alias':programs['items'].append([0x10,programs['items'][0][1]])
        else:
            field='entry' if changed in ('receipt-entry','latched-entry-equality') else 'epoch'
            value=m.instruction_entries+int(changed=='receipt-entry') if field=='entry' else False
            next(pair for pair in record['items'] if pair[0]==field)[1]=value
    path=tmp_path/'CONTROLLED-invalid-timer.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *a:pytest.fail('invalid timer reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('clock5','bank-enable','source21-owner','source21-cause','new-field','new-node'))
def test_old_timer_refuses_unknown_active_state_before_mapping(controlled_library,tmp_path,monkeypatch,changed):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst');project_old_timer(m,manifest)
    g=manifest['graph'];board=object_node(g,BOARD)['attrs'];a=object_node(g,TIMER)['attrs'];irq=object_node(g,IRQ)['attrs']
    if changed=='clock5':board['requested_clock_mask']|=0x20
    elif changed=='bank-enable':g['nodes'][a['configuration']['ref']]['items'].append([0x06009000,0x7083])
    elif changed=='source21-owner':g['nodes'][irq['owners']['ref']]['items'].append([21,'bank0-comparator'])
    elif changed=='source21-cause':irq['causes']|=1<<21
    elif changed=='new-field':a['bank_ticks']=0
    else:g['nodes'].append(dict(kind='dict',path=PATH+[['attr','bank_programs']],items=[]))
    path=tmp_path/'CONTROLLED-ambiguous-old-timer.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *a:pytest.fail('ambiguous old timer reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before
