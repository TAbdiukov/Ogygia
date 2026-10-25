"""OT756-owned card state and exact old omission, without load-time wire work.

Native-fragment helpers declare task, dispatcher and byte-controller inputs.
Closed legacy-bank and durable-file examples below are explicitly controlled
metadata. These archive checks do not claim IRQ8 dispatch or inserted boot.
"""
from copy import deepcopy
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants

import pytest

from ot756 import state
from ot756.card_channel_transport import CARD_CONFIG,C300,CLOCK8,STATUS,RX,C31C
from ot756.aux_serial_config import AuxSerialConfig,OPERATIONS,PRIMARY_SP,OUTER_SP
from phoneemu.sim_card import SimCard
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from ot756_sim_state_helpers import legacy_projection,closed_metadata
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_f804_state import (configured,EXPECTED_CATALOG,PRIOR_CURRENT,PREVIOUS_GIF,
    PREVIOUS_NOR,PRE_BATTERY,PREVIOUS_FULL)
from test_ot756_nested_irq_state import PREVIOUS_WINDOW,PREVIOUS_COMPLETE
from test_ot756_deadline_latch_state import PREVIOUS_LATCH
from test_ot756_nor_tail_general_state import PREVIOUS_CORE
from test_ot756_card_channel_transport import (setup,reset_pending,epoch,read,write,
    fragment,native_drain,native_send,installed)
from test_ot756_aux_serial_config import seed as seed_aux,stop as aux_stop
from test_ot756_flash_execute import until

TRANSPORT='ot756.card_channel_transport.CardChannelTransport'
CARD='phoneemu.sim_card.SimCard'
BOARD='ot756.board.Board'
BANK='ot756.card_channel_config.CardChannelConfig'
IRQ='ot756.interrupts.InterruptController'
PATH=[['attr','board'],['attr','card_channel_transport']]
PREVIOUS_SIM={
    (False,False):'fc7e410c976c8ddfaecbbd1e5140da5bdb7845dfc308b4aed674326f6d3e995b',
    (False,True):'2d0d3bf4512c06d9e68ed80d17a5fe0f65af4c7aa48d29b5cae7b9c90c0ebeef',
    (True,False):'bd5eec10cdf9979506aac84bad217fb6ad917cb8130658ec226ee8c5c39a6099',
    (True,True):'ee3a668eb6864b59b2a3045f7c57891f3e17c58ff5ea25963c9e6b82c96250e7',
}


@pytest.mark.parametrize('available',(False,True))
@pytest.mark.parametrize('battery',(False,True))
def test_previous23_or12_complete_identities_remain_exact_before_one_append(available,battery):
    m=configured(available,battery);variants=before_sound_variants(m);key=str(available).lower()
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    expected=[*EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key],PREVIOUS_NOR[key],
        PRE_BATTERY[key],PREVIOUS_FULL[available,battery],PREVIOUS_WINDOW[available,battery],
        PREVIOUS_COMPLETE[available,battery],PREVIOUS_LATCH[available,battery],PREVIOUS_CORE[available,battery]]
    assert [sha256(_json(c)).hexdigest() for c in variants[:-6]]==expected
    assert len(variants)==(18 if available else 29)
    assert sha256(_json(variants[-6])).hexdigest()==PREVIOUS_SIM[available,battery]
    current=state._before_bank_timer_configuration(state.configuration(m))
    assert {k for k in current if current.get(k)!=variants[-6].get(k)}==set(state._SIM_POLICIES)
    for previous in variants:
        assert _matches_identity(m,state,dict(_identity(m,state),
            configuration_sha256=sha256(_json(previous)).hexdigest()))


@pytest.mark.parametrize('key',tuple(state._SIM_POLICIES))
def test_partial_card_policy_tuple_is_never_an_identity_crossproduct(key):
    m=configured();config=state.configuration(m);config[key]+='-foreign'
    assert not _matches_identity(m,state,dict(_identity(m,state),
        configuration_sha256=sha256(_json(config)).hexdigest()))






def forbid_load_work(monkeypatch,m):
    def forbidden(*args,**kwargs):pytest.fail('state loading executed card/clock/IRQ work')
    patch=monkeypatch.context();p=patch.__enter__()
    t=m.board.card_channel_transport
    original_set_inserted=type(t).set_inserted
    def absent_constructor_noop(owner,value):
        # Machine's fresh constructor requests absent=False before hydration.
        # Permit only that existing no-op, never a restored presence change.
        assert value is False and owner.card.inserted is False
        assert owner.machine.instruction_entries==0 and owner.reset_phase=='off'
        assert not owner.powered and not owner.irq_owned and not owner.tx and not owner.tx_started
        assert owner.pending is owner.event is owner.receipt is None and not owner.history
        assert not any((owner.last_ticks,owner.last_epoch,owner.last_entry,
            owner.reset_generation,owner.tx_generation,owner.serviced))
        return original_set_inserted(owner,value)
    p.setattr(type(t),'set_inserted',absent_constructor_noop)
    irq=m.board.interrupts;original_register=type(irq).register_source
    expected={7:'free-counter-alarm',1:'periodic-frame-clock',0:'queued-timer-expiry',10:'external-link'}
    def constructor_registration(owner,source,name):
        # Existing Board construction establishes its ordinary owner map.
        # Restoration must not lazily register SIM source8 or alter a cause.
        assert owner is not irq and source in expected and name==expected[source]
        assert source not in owner.owners and owner.causes==0 and owner.depth==0
        assert owner.initialization_control is None and owner.fiq_selection==0
        assert owner.mask==(1<<28)-1 and owner.configuration==[None]*28
        return original_register(owner,source,name)
    p.setattr(type(irq),'register_source',constructor_registration)
    for cls,methods in ((type(t),('advance','adopt_durable')),
                        (SimCard,('reset','transmit','set_inserted')),
                        (type(irq),('set_source',))):
        for name in methods:p.setattr(cls,name,forbidden)
    return patch


@pytest.mark.parametrize('stage',('pristine','closed-bank',0x03BB93A0,0x03BB93A2,
    0x03B4601A,0x03B4601C))
def test_legacy_omission_restores_clock_origin_and_preserves_native_aux_owner(
        controlled_library,tmp_path,monkeypatch,stage):
    m=controlled_library
    if stage=='closed-bank':closed_metadata(m)
    elif type(stage) is int:
        seed_aux(m);aux_stop(m,stage)
        assert not m.board.card_channel_config.initialized
    else:assert stage=='pristine'
    # A real positive observer opportunity establishes a nonzero origin for
    # otherwise pristine state without creating any card event.
    if type(stage) is not int:epoch(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst');legacy_projection(m,manifest)
    path=tmp_path/'CONTROLLED-no-transport.ppst';write_fixture(path,manifest,blobs)
    before=protected(m);patch=forbid_load_work(monkeypatch,m)
    try:
        r=load_state(m,path)
        assert r is not m and protected(r)==before==protected(m)
        t=r.board.card_channel_transport
        assert (t.last_ticks,t.last_epoch,t.last_entry)==(
            r.board.timers.elapsed_ticks,r.board.timers.epochs,r.instruction_entries)
        assert not hasattr(r,'_legacy_card_transport_restore')
        saved=tmp_path/'current-resave.ppst';save_state(r,saved)
        assert protected(load_state(r,saved))==before
    finally:patch.__exit__(None,None,None)
    if type(stage) is int:
        until(r,0x03B3D768,budget=500,quantum=20)
        assert r.board.aux_serial_config.step==len(OPERATIONS)
        assert r.board.aux_serial_config.owner is None
        assert not t.powered and t.card.resets==0 and not t.history and t.event is None
    assert protected(m)==before


def current_stage(m,stage):
    if stage=='reset-pending':return reset_pending(m)
    setup(m)
    if stage=='rx-consumed':
        assert read(m,STATUS)==1 and read(m,RX)==0x3B
    elif stage=='retired':
        assert read(m,STATUS)==1 and read(m,RX)==0x3B and read(m,STATUS)==0x8000
    elif stage in ('tx-pending','partial-apdu'):
        assert native_drain(m)==b'\x3B\0'
        if stage=='partial-apdu':native_send(m,b'\xA0\xA4')
        else:
            m.write(0x50100,b'\xA0\xA4')
            fragment(m,0x03BB96F8,0x50000,r0=0,r1=0x50100,r2=2,r13=0x58000,r14=0x50001)
            assert m.board.card_channel_transport.pending['kind']=='tx'
    elif stage=='masked-rx':
        installed(m);write(m,C31C,0x31C)
        assert not m.board.interrupts.causes&(1<<8)
    else:assert stage=='rx-visible'
    return m


@pytest.mark.parametrize('stage',('reset-pending','rx-visible','rx-consumed','retired',
    'tx-pending','partial-apdu','masked-rx'))
def test_current_wire_and_partial_apdu_replacement_never_replays_card_work(
        controlled_library,tmp_path,monkeypatch,stage):
    m=current_stage(controlled_library,stage)
    before=protected(m);path=tmp_path/'CONTROLLED-SIM-wire.ppst';save_state(m,path)
    patch=forbid_load_work(monkeypatch,m)
    try:
        r=load_state(m,path)
        assert r is not m and protected(r)==before==protected(m)
        saved=tmp_path/'current-resave.ppst';save_state(r,saved)
        assert protected(load_state(r,saved))==before
    finally:patch.__exit__(None,None,None)
    t=r.board.card_channel_transport
    if stage=='reset-pending':
        assert t.card.resets==0;epoch(r);assert t.card.resets==1 and t.event['value']==0x3B
    elif stage=='rx-visible':assert read(r,STATUS)==1 and read(r,RX)==0x3B
    elif stage=='rx-consumed':assert read(r,STATUS)==0x8000 and t.event is None
    elif stage=='retired':
        assert t.event is None;epoch(r);assert t.event['value']==0
    elif stage=='tx-pending':
        epoch(r);assert t.tx_generation==1 and t.card.header==bytearray(b'\xA0\xA4')
    elif stage=='partial-apdu':
        assert t.card.header==bytearray(b'\xA0\xA4')
        native_send(r,b'\0\0\2');assert len(t.card.header)==5 and t.card.pending_data==2
    assert protected(m)==before


def test_current_explicit_durable_files_and_pin_policy_restore_without_wire_work(
        controlled_library,tmp_path,monkeypatch):
    # Declared host-side persistent-card prerequisite, not native UPDATE/VERIFY.
    m=controlled_library;t=m.board.card_channel_transport
    durable=t.durable_state();ef=0x6F05
    durable['files'][ef]=bytes([durable['files'][ef][0]^1])+durable['files'][ef][1:]
    durable.update(inserted=True,invalidated={ef},pin_required=True,retries=2)
    t.adopt_durable(durable)
    assert t.durable_state()==durable and not t.card.pin_verified
    path=tmp_path/'CONTROLLED-durable-card.ppst';save_state(m,path);before=protected(m)
    patch=forbid_load_work(monkeypatch,m)
    try:
        r=load_state(m,path)
        assert r is not m and protected(r)==before==protected(m)
        assert r.sim_card is r.board.card_channel_transport.card
        assert r.board.card_channel_transport.durable_state()==durable
        assert r.sim_card.files is not t.card.files and r.sim_card.invalidated is not t.card.invalidated
        assert not r.sim_card.pin_verified and r.sim_card.retries==2
        assert r.sim_card.resets==r.sim_card.transactions==0 and not r.sim_card.rx
        saved=tmp_path/'durable-resave.ppst';save_state(r,saved)
        assert protected(load_state(r,saved))==before
    finally:patch.__exit__(None,None,None)


def dict_field(graph,token,key):
    n=graph['nodes'][token['ref']];assert n['kind']=='dict'
    pairs=[p for p in n['items'] if p[0]==key];assert len(pairs)==1
    return pairs[0]


def replace_blob(manifest,blobs,token,data):
    name=token['blob'];blobs[name]=data
    manifest['blobs'][name]=dict(bytes=len(data),sha256=sha256(data).hexdigest())


@pytest.mark.parametrize('changed',('missing-transport','missing-card','missing-field','extra-field',
    'foreign-machine','foreign-bank','tx-alias','history-alias','hidden-node','host-card-config',
    'file-size','header-type','event-type','clock','entry','owner','cause','old-label'))
def test_current_saved_card_graph_rejects_corruption_before_memory_and_live_adoption(
        controlled_library,tmp_path,monkeypatch,changed):
    m=setup(controlled_library);manifest,blobs=capture(m,tmp_path/'valid.ppst');g=manifest['graph']
    b=object_node(g,BOARD)['attrs'];t=object_node(g,TRANSPORT)['attrs'];c=object_node(g,CARD)['attrs']
    irq=object_node(g,IRQ)['attrs'];root=object_node(g,'ot756.machine.OT756Machine')['attrs']
    if changed=='missing-transport':del b['card_channel_transport']
    elif changed=='missing-card':del t['card']
    elif changed=='missing-field':del t['last_entry']
    elif changed=='extra-field':t['unproved']=0
    elif changed=='foreign-machine':t['machine']={'ref':False}
    elif changed=='foreign-bank':t['bank']=b['window_config']
    elif changed=='tx-alias':t['tx']=c['rx']
    elif changed=='history-alias':t['history']=object_node(g,'ot756.source0_timer.Source0TimerIRQ')['attrs']['history']
    elif changed=='hidden-node':g['nodes'].append(dict(kind='dict',path=PATH+[['attr','hidden']],items=[]))
    elif changed=='host-card-config':c['config']=b['configuration']
    elif changed=='file-size':
        token=dict_field(g,c['files'],0x6F05)[1];replace_blob(manifest,blobs,token,b'\0')
    elif changed=='header-type':c['header']['mutable']=False
    elif changed=='event-type':dict_field(g,t['event'],'generation')[1]=True
    elif changed=='clock':t['last_epoch']-=1
    elif changed=='entry':t['last_entry']=root['instruction_entries']+1
    elif changed=='owner':t['irq_owned']=True
    elif changed=='cause':irq['causes']|=1<<8
    else:
        from ot756_uart_state_helpers import legacy_uart_projection
        legacy_uart_projection(m,manifest)
        previous=state._before_card_transport_configuration(state.configuration(m))
        manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()
    bad=tmp_path/'CONTROLLED-invalid-SIM.ppst';write_fixture(bad,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *args:pytest.fail('invalid SIM data reached memory mapping'))
    with pytest.raises(ValueError):load_state(m,bad)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('clock-on','reset-released','irq-owner','irq-cause',
    'new-pin','host-marker','hidden-card','aux-step'))
def test_old_omission_refuses_ambiguous_or_new_only_data_before_memory(
        controlled_library,tmp_path,monkeypatch,changed):
    m=closed_metadata(controlled_library);epoch(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst');legacy_projection(m,manifest);g=manifest['graph']
    bank=object_node(g,BANK)['attrs'];board=object_node(g,BOARD)['attrs'];irq=object_node(g,IRQ)['attrs']
    if changed=='clock-on':dict_field(g,bank['configuration'],CLOCK8)[1]=0x8000
    elif changed=='reset-released':dict_field(g,bank['configuration'],C300)[1]|=3
    elif changed=='irq-owner':g['nodes'][irq['owners']['ref']]['items'].append([8,'card-byte-transport'])
    elif changed=='irq-cause':irq['causes']|=1<<8
    elif changed=='new-pin':g['nodes'][board['configuration']['ref']]['items'].append([0x0600081C,8])
    elif changed=='host-marker':object_node(g,'ot756.machine.OT756Machine')['attrs']['_legacy_card_transport_restore']=True
    elif changed=='hidden-card':g['nodes'].append(dict(kind='object',cls=CARD,path=[['attr','hidden']],attrs={}))
    else:object_node(g,'ot756.aux_serial_config.AuxSerialConfig')['attrs']['step']=28
    bad=tmp_path/'CONTROLLED-ambiguous-omission.ppst';write_fixture(bad,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *args:pytest.fail('ambiguous old SIM omission reached mapping'))
    with pytest.raises(ValueError):load_state(m,bad)
    assert protected(m)==before


def test_old_active_aux_full_ram_lease_still_rejects_before_live_adoption(controlled_library,tmp_path):
    m=controlled_library;seed_aux(m);aux_stop(m,0x03BB93A2)
    manifest,blobs=capture(m,tmp_path/'current.ppst');legacy_projection(m,manifest)
    aux=m.board.aux_serial_config;address=aux.owner['outer_sp']+0xC
    region=next(r for r in manifest['memory'] if r['base']<=address<r['base']+r['size'])
    data=bytearray(blobs[region['blob']]);data[address-region['base']]^=1
    replace_blob(manifest,blobs,{'blob':region['blob']},bytes(data))
    bad=tmp_path/'CONTROLLED-broken-active-Aux.ppst';write_fixture(bad,manifest,blobs);before=protected(m)
    with pytest.raises(ValueError):load_state(m,bad)
    assert protected(m)==before
