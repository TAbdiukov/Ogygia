"""Native reply/async-mode consumers under declared post-upload prerequisites.

The retained helper performs real startup wire retirement and declares the
completed second image. These fragments do not run native boot, a wait or GUI.
The mode callback runs up to its original kernel signal call, not through an
uninitialized test event group. No firmware result or guest wake is supplied.
"""
from copy import deepcopy

import pytest

from ot756.external_link import SOURCE,DATA,FIRMWARE_WORDS
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link import (link_machine,start,until,half,protected,
    command_boundary,launched,advance_epoch,RETURN,PACKET,STACK)
from test_ot756_external_link_state import (capture,write_fixture,node,
    protected as protected_graph,LINK_CLASS)


def reply_consumer(m):
    start(m,0x03B251BE)
    until(m,0x03BBA414,budget=20,quantum=100)
    assert m.board.external_link.reply['cursor']==1
    return m


def consume_reply(m):
    reply_consumer(m);until(m,0x03B251EA,budget=20,quantum=100)
    assert m.board.external_link.reply is None
    return m


def publish_mode(m):
    advance_epoch(m)
    assert m.board.external_link.event is not None
    return m


def consume_mode(m,mode):
    link=m.board.external_link
    assert link.event['code']==0x63 and link.event['words']==[0,mode]
    start(m,0x03B24CE6);until(m,0x03B24D16,budget=10,quantum=50)
    # Original callback reads and ACKs both words, records native result/mode,
    # and prepares the genuine event-group signal. Stop before that BL.
    start(m,0x03B253C0);until(m,0x03B25444,budget=30,quantum=100)
    base=m.u32(0x03B25398)
    assert m.u32(base)==0 and int.from_bytes(m.read(base+0x36,2),'little')==mode
    assert (m.cpu.reg(0),m.cpu.reg(1))==(base+0xC,1)
    assert link.event is None and link.response_code is None
    assert link.history[-1]['kind']=='notification' or any(
        r['kind']=='notification' and r.get('channel')=='event' and r.get('words')==[0,mode]
        for r in link.history)
    link.validate_state()


@pytest.mark.parametrize('mode',(1,2,3))
def test_original_mode_reply_then_later_completion_native_consumer(link_machine,mode):
    m=command_boundary(link_machine,0x62,mode);link=m.board.external_link
    assert link.reply['words']==[0]
    assert [(p['kind'],p['code'],p['words']) for p in link.pending]==[('event',0x63,[0,mode])]
    reply_consumer(m)
    until(m,0x03BBA416,budget=10,quantum=10)
    pending=deepcopy(link.pending)
    assert pending[0]['ticks']==m.board.timers.elapsed_ticks
    assert pending[0]['epoch']==m.board.timers.epochs
    until(m,0x03B251EA,budget=20,quantum=100)
    before=protected(m);link.observe_epoch()
    assert protected(m)==before and link.pending==pending and link.event is None
    # Success reply alone executes no group signal and does not set the mode.
    until(m,RETURN,budget=20,quantum=100)
    publish_mode(m);consume_mode(m,mode)


@pytest.mark.parametrize('delivered',(False,True),ids=('pending63','active63-irq'))
def test_native_parent_duplicate_clear_preserves_independent_completion(link_machine,delivered):
    m=reply_consumer(command_boundary(link_machine,0x62,2));link=m.board.external_link
    until(m,0x03B251E8,budget=20,quantum=100)
    if delivered:publish_mode(m)
    before=(deepcopy(link.pending),deepcopy(link.event),link.irq_asserted,
            deepcopy(m.board.interrupts.snapshot()),link.notifications)
    until(m,0x03B251EA,budget=10,quantum=10)
    assert (link.pending,link.event,link.irq_asserted,m.board.interrupts.snapshot(),link.notifications)==before
    assert bool(m.board.interrupts.causes&(1<<SOURCE))==delivered
    assert link.reply is None
    link.validate_state()


@pytest.mark.parametrize('stage',('reply-live','reply-consumed','event-live','event-retired'))
def test_mode_causal_boundaries_restore_returned_replacement(link_machine,tmp_path,stage):
    m=command_boundary(link_machine,0x62,2)
    if stage!='reply-live':consume_reply(m)
    if stage in ('event-live','event-retired'):publish_mode(m)
    if stage=='event-retired':consume_mode(m,2)
    old=m;before=protected(old);path=tmp_path/f'CONTROLLED-mode-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    if stage=='reply-live':consume_reply(m)
    if stage in ('reply-live','reply-consumed'):publish_mode(m)
    if stage!='event-retired':consume_mode(m,2)
    assert protected(old)==before


def request(m,opcode,arguments,stop=RETURN):
    half(m,PACKET,opcode);half(m,PACKET+2,0);half(m,PACKET+0x40,len(arguments))
    for i,value in enumerate(arguments):half(m,PACKET+4+2*i,value)
    start(m,0x03BBA394,((0,PACKET),));until(m,stop,budget=20,quantum=100)


def test_mode_batch_capacity_rejects_before_either_completion_is_queued(link_machine):
    m=command_boundary(link_machine,0x66);link=m.board.external_link
    start(m,0x03B25000);until(m,0x03B2502C,budget=20,quantum=100)
    assert not link.pending and link.reply is None and link.firmware_words==FIRMWARE_WORDS
    for _ in range(7):request(m,0x66,[])
    request(m,0x62,[2],stop=0x03BBA3D4)
    assert len(link.pending)==7
    before=protected(m)
    with pytest.raises(Trap,match='whole command batch'):link.write(DATA,2,0x62)
    assert protected(m)==before


@pytest.mark.parametrize('mode',(2,3),ids=('same-mode','different-mode'))
def test_second_mode_request_rejects_before_ambiguous_reply_or_completion(link_machine,mode):
    m=command_boundary(link_machine,0x66);link=m.board.external_link
    start(m,0x03B25000);until(m,0x03B2502C,budget=20,quantum=100)
    request(m,0x62,[2])
    assert [(p['kind'],p['words']) for p in link.pending]==[('reply',[0]),('event',[0,2])]
    request(m,0x62,[mode],stop=0x03BBA3D4)
    before=protected(m)
    with pytest.raises(Trap,match='previous mode completion'):link.write(DATA,2,0x62)
    assert protected(m)==before


def test_parent_clear_preserves_genuinely_queued_unrelated_command(link_machine):
    m=command_boundary(link_machine,0x66);link=m.board.external_link
    start(m,0x03B25000);until(m,0x03B2502C,budget=20,quantum=100)
    request(m,0x62,[2]);request(m,0x66,[])
    advance_epoch(m)
    start(m,0x03B24CE6);until(m,0x03B24D16,budget=10,quantum=50)
    reply_consumer(m);until(m,0x03B251E8,budget=20,quantum=100)
    assert [(p['kind'],p['code']) for p in link.pending]==[('event',0x63),('reply',0x66)]
    before=(deepcopy(link.pending),deepcopy(link.event),link.irq_asserted,link.notifications)
    until(m,0x03B251EA,budget=10,quantum=10)
    assert (link.pending,link.event,link.irq_asserted,link.notifications)==before


@pytest.mark.parametrize('changed',('missing-receipt','wrong-receipt'))
def test_empty_parent_clear_still_requires_matching_consumed_reply_receipt(link_machine,changed):
    m=reply_consumer(command_boundary(link_machine,0x62,2));link=m.board.external_link
    until(m,0x03B251E8,budget=20,quantum=100)
    receipt=next(r for r in reversed(link.history) if r['kind']=='reply_consumed')
    if changed=='missing-receipt':link.history.remove(receipt)
    else:receipt['code']=0x66
    before=protected(m)
    with pytest.raises(Trap):link.write(DATA,2,0)
    assert protected(m)==before


def prune_graph(graph):
    """Reindex only unreachable synthetic-fixture nodes after list projection."""
    nodes=graph['nodes'];seen=set()
    def visit(value):
        if type(value) is dict:
            if set(value)=={'ref'}:
                i=value['ref']
                if i not in seen:seen.add(i);visit(nodes[i])
            else:
                for v in value.values():visit(v)
        elif type(value) is list:
            for v in value:visit(v)
    visit(graph['root']);order=sorted(seen);mapping={old:new for new,old in enumerate(order)}
    def remap(value):
        if type(value) is dict:
            return {'ref':mapping[value['ref']]} if set(value)=={'ref'} else {k:remap(v) for k,v in value.items()}
        if type(value) is list:return [remap(v) for v in value]
        return value
    graph['root']=remap(graph['root']);graph['nodes']=[remap(nodes[i]) for i in order]


@pytest.mark.parametrize('changed',('old-reply-only','missing-request','missing-completion','wrong-mode'))
def test_incomplete_old_mode_archive_rejects_without_live_adoption(link_machine,tmp_path,changed):
    m=command_boundary(link_machine,0x62,2)
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    nodes=manifest['graph']['nodes'];attrs=node(manifest,LINK_CLASS)['attrs']
    pending=nodes[attrs['pending']['ref']]['items'];history=nodes[attrs['history']['ref']]['items']
    if changed in ('old-reply-only','missing-request'):
        history[:]=[ref for ref in history if dict(nodes[ref['ref']]['items'])['kind']!='mode_request']
    if changed in ('old-reply-only','missing-completion'):pending.clear()
    elif changed=='wrong-mode':
        packet=dict(nodes[pending[0]['ref']]['items'])
        nodes[packet['words']['ref']]['items']=[0,3]
    prune_graph(manifest['graph'])
    bad=tmp_path/f'CONTROLLED-{changed}.ppst';write_fixture(bad,manifest,blobs)
    before=protected_graph(m)
    with pytest.raises(ValueError):load_state(m,bad)
    assert protected_graph(m)==before


def test_pre62_archive_without_new_causal_history_remains_compatible(link_machine,tmp_path):
    m=launched(link_machine)
    assert not any(r['kind'] in ('mode_request','reply_consumed') for r in m.board.external_link.history)
    before=protected(m);path=tmp_path/'CONTROLLED-pre62.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==protected(m)==before


def test_pre62_mid02_archive_without_new_receipt_resumes_original_parent_clear(link_machine,tmp_path):
    m=command_boundary(link_machine,2)
    half(m,STACK+0x48,2);start(m,0x03B25324,((7,FIRMWARE_WORDS),))
    until(m,0x03B2534C,budget=20,quantum=100)
    assert m.board.external_link.reply is None
    manifest,blobs=capture(m,tmp_path/'current-mid02.ppst')
    nodes=manifest['graph']['nodes'];attrs=node(manifest,LINK_CLASS)['attrs']
    history=nodes[attrs['history']['ref']]['items']
    # Only the new host receipt is absent in this declared legacy fixture.
    # Native PC/registers/frame, all bytes and the protocol counters are kept.
    history[:]=[ref for ref in history if dict(nodes[ref['ref']]['items'])['kind']!='reply_consumed']
    prune_graph(manifest['graph'])
    old=tmp_path/'CONTROLLED-pre62-mid02.ppst';write_fixture(old,manifest,blobs)
    before=protected_graph(m);restored=load_state(m,old)
    assert restored is not m and protected_graph(m)==before
    link=restored.board.external_link
    assert not any(r['kind']=='reply_consumed' for r in link.history)
    native=(deepcopy(link.summary()),deepcopy(restored.board.interrupts.snapshot()))
    until(restored,0x03B2534E,budget=10,quantum=10)
    assert (link.summary(),restored.board.interrupts.snapshot())==native
    assert protected_graph(m)==before
