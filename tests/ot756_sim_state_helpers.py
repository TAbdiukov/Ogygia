"""Explicit test-only projection of a pristine dormant SIM provider.

No fixture imports or emulator construction at import time. The timer projection
requires an inactive bank before dropping its three new fields. Historical fixtures
must declare any old bank metadata separately and keep genuine current native
wire work intact. This helper never clears a live transport or card backend.
"""
from hashlib import sha256
import json
from ot756_keypad_state_helpers import legacy_keypad_projection


def _json(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('utf8')


TRANSPORT='ot756.card_channel_transport.CardChannelTransport'
CARD='phoneemu.sim_card.SimCard'
BOARD='ot756.board.Board'
PATH=[['attr','board'],['attr','card_channel_transport']]


def object_node(graph,cls):
    rows=[node for node in graph['nodes'] if node.get('cls')==cls]
    assert len(rows)==1
    return rows[0]


def closed_metadata(m):
    # Declared old closed scalar snapshot; no original initializer execution is
    # claimed by this archive-only prerequisite.
    from ot756.aux_serial_config import AuxSerialConfig,OPERATIONS,PRIMARY_SP,OUTER_SP
    from ot756.card_channel_transport import C300,C31C,CLOCK8
    a=m.board.aux_serial_config
    a.configuration=AuxSerialConfig.expected_configuration(len(OPERATIONS))
    a.step=len(OPERATIONS);a.owner=None
    a.retired_primary_sp=PRIMARY_SP;a.retired_outer_sp=OUTER_SP
    b=m.board.card_channel_config;b.initialized=True
    b.configuration={C300:0xA350,0x0600C30C:0xA200,0x0600C310:0x3000,
        C31C:0x031F,CLOCK8:0}
    return m


def legacy_projection(m,manifest):
    legacy_keypad_projection(m,manifest)
    from ot756 import state
    from ot756.card_channel_transport import CARD_CONFIG
    from phoneemu.sim_card import SimCard
    t=m.board.card_channel_transport
    t.validate_state()
    assert not t.powered and t.reset_phase=='off' and not t.irq_owned
    assert not t.tx and not t.tx_started and not t.history
    assert t.pending is t.event is t.receipt is None
    assert (t.reset_generation,t.tx_generation,t.serviced)==(0,0,0)
    baseline=SimCard(CARD_CONFIG)
    assert {k:v for k,v in vars(t.card).items() if k not in ('config','trace')}=={
        k:v for k,v in vars(baseline).items() if k not in ('config','trace')}
    # The old timer schema had no running bank state. This projection is
    # permitted only while the new bank is genuinely inactive; it never erases
    # accepted compare work, elapsed gated ticks, status, or IRQ ownership.
    timer=m.board.timers;timer.validate_state()
    assert (timer.bank_ticks,timer.bank_status)==(0,0) and timer.bank_programs=={}
    assert type(m.board.requested_clock_mask) is int and not m.board.requested_clock_mask & 0x20
    assert all(not timer.configuration.get(base,0) & 0x4800 for base in timer.BANKS)
    irq=m.board.interrupts
    assert not irq.causes & sum(1<<source for source in (21,22,23))
    assert all(source not in irq.owners for source in (21,22,23))
    graph=manifest['graph'];board=object_node(graph,BOARD)['attrs']
    timer_node=object_node(graph,'ot756.timers.Timers')
    timer_attrs=timer_node['attrs']
    assert set(timer_attrs)=={'service_word','service_payload','service_writes','counter',
        'elapsed_ticks','epochs','configuration','bank_ticks','bank_status','bank_programs'}
    assert timer_attrs['bank_ticks']==timer_attrs['bank_status']==0
    programs_ref=timer_attrs['bank_programs']
    assert type(programs_ref) is dict and set(programs_ref)=={'ref'}
    programs_index=programs_ref['ref'];programs=graph['nodes'][programs_index]
    assert programs=={'kind':'dict','path':[['attr','board'],['attr','timers'],
        ['attr','bank_programs']],'items':[]}
    for field in ('bank_ticks','bank_status','bank_programs'):del timer_attrs[field]
    assert 'card_channel_transport' in board
    del board['card_channel_transport']
    nodes=graph['nodes']
    removed={i for i,n in enumerate(nodes) if n.get('cls') in (TRANSPORT,CARD)
        or type(n.get('path')) is list and n['path'][:len(PATH)]==PATH}
    assert removed
    assert programs_index not in removed
    removed.add(programs_index)
    mapping={old:new for new,old in enumerate(i for i in range(len(nodes)) if i not in removed)}
    graph['nodes']=[n for i,n in enumerate(nodes) if i not in removed]
    def renumber(value):
        if type(value) is dict:
            if set(value)=={'ref'}:value['ref']=mapping[value['ref']]
            else:
                for child in value.values():renumber(child)
        elif type(value) is list:
            for child in value:renumber(child)
    renumber(graph)
    previous=state._before_card_transport_configuration(state.configuration(m))
    from ot756_sound_state_helpers import before_sound_variants
    assert previous==before_sound_variants(m)[:-1][-6]
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()

