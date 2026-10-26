"""Finite Source0 cleanup sample; controlled native fragments, not phone boot."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from ot756 import source0_sample as sample
from phoneemu.errors import Trap
from phoneemu.savestates import export_context
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from ot756_source0_sample_helpers import seed_source,begin_request,complete,native_to,cpu_to


@pytest.fixture
def source(controlled_library):return seed_source(controlled_library)


def architecture(m):return export_context(m.cpu.save(),m.cpu)


def protected(m):
    def fields(obj):return deepcopy({k:v for k,v in vars(obj).items()if k not in('machine','firmware')})
    return(architecture(m),m.read(sample.SP,sample.FRAME_SIZE),m.read(sample.MODE,2),
        fields(m.board.source0_sample),fields(m.board.source0_timer),fields(m.board.frame_clock),
        fields(m.board.startup_sample),fields(m.board.source1_sample),m.board.interrupts.snapshot(),
        m.board.timers.elapsed_ticks,m.board.timers.epochs,m.flash.snapshot(),m.device_transaction)


def test_five_native_pushes_request_wait_clear_decode_and_returns(source):
    m=source;c=m.board.source0_sample
    assert c.calls==0 and c.owner is None
    begin_request(m)
    assert c.owner['generation']==m.board.source0_timer.mailbox_generation
    assert c.owner['frame']==m.read(sample.SP,sample.FRAME_SIZE)
    assert c.owner['source0_handler']==m.board.source0_timer.handler
    assert c.owner['source0_handler'] is not m.board.source0_timer.handler
    complete(m)
    assert c.history[-1]['word']==sample.WORD and c.history[-1]['type']==c.history[-1]['payload']==0
    assert c.history[-1]['started_ticks']<c.history[-1]['ready_ticks']
    assert c.history[-1]['started_epoch']<c.history[-1]['ready_epoch']
    assert m.board.startup_sample.phase=='done' and m.board.startup_sample.completed_count==1
    assert m.board.source1_sample.calls==0
    c.validate_state()


def test_native_polls_wait_for_existing_positive_epoch_without_irq_or_output(source):
    m=source;c=m.board.source0_sample;begin_request(m)
    clocks=m.board.timers.elapsed_ticks,m.board.timers.epochs
    before=m.read(sample.SP,sample.FRAME_SIZE),m.board.interrupts.snapshot()
    cpu_to(m,sample.POLL+2)
    assert m.cpu.reg(1)==0 and not c.observed and c.phase=='pending'
    cpu_to(m,sample.POLL);cpu_to(m,sample.POLL+2)
    c.observe_epoch()
    assert(m.board.timers.elapsed_ticks,m.board.timers.epochs)==clocks
    assert(m.read(sample.SP,sample.FRAME_SIZE),m.board.interrupts.snapshot())==before
    assert m.run(1,quantum=20)=='budget_exhausted'
    assert c.phase=='ready' and not c.observed
    cpu_to(m,sample.POLL)
    cpu_to(m,sample.POLL+2)
    assert m.cpu.reg(1)==sample.WORD and c.observed
    complete(m)


@pytest.mark.parametrize('change',('pc','lr','sp','r10','r2','r4','r8','gate','mode','flags',
    'shadow','tcb','stack-size','stack-entry','caller-return','sample-code','bridge-code',
    'inservice-mask','foreign-lease','source-kind','source-phase','source-generation',
    'source-event','body-progress','header','source1-owner','startup-active','power-active',
    'sample-off','periodic-off','dsp-off'))
def test_unknown_owner_or_live_context_rejects_without_effect(source,change):
    m=source;c=m.board.source0_sample;s=m.board.source0_timer
    if change=='pc':m.cpu.branch((sample.START+2)|1)
    elif change=='lr':m.cpu.set_reg(14,sample.LR+2)
    elif change=='sp':m.cpu.set_reg(13,sample.SP+4)
    elif change.startswith('r')and change[1:].isdigit():m.cpu.set_reg(int(change[1:]),0)
    elif change=='gate':m.board.interrupts.depth=1
    elif change=='mode':m.write(sample.MODE,b'\2')
    elif change=='flags':m.write(sample.FLAGS,b'\1')
    elif change=='shadow':m.write(sample.SHADOW,b'\0\0')
    elif change=='tcb':m.w32(0x2D30,sample.TCB+0x40)
    elif change=='stack-size':m.w32(sample.TCB+0x1C,sample.STACK_SIZE+4)
    elif change=='stack-entry':m.w32(sample.STACK_BASE,sample.ENTRY+2)
    elif change=='caller-return':m.w32(sample.SP+0x34,0x1C915)
    elif change=='sample-code':m.memory.write_code(0x03B72358,b'\0\0')
    elif change=='bridge-code':m.memory.write_code(0x1252C,b'\0\0')
    elif change=='inservice-mask':m.board.interrupts.mask&=~1
    elif change=='foreign-lease':m.device_transaction=(m.board,sample.REQUEST,sample.REQUEST+4)
    elif change=='source-kind':s.kind='queued25'
    elif change=='source-phase':s.phase='ack-pending'
    elif change=='source-generation':s.mailbox_generation+=1
    elif change=='source-event':s.event['due_ticks']+=1
    elif change=='body-progress':s.inputs['body_done']=False
    elif change=='header':s.inputs['header']=2
    elif change=='source1-owner':m.board.source1_sample.owner={}
    elif change=='startup-active':m.board.startup_sample.phase='sample-pending'
    elif change=='power-active':m.board.power.phase='preparing'
    elif change=='sample-off':m.profile=replace(m.profile,virtual_startup_sample=False)
    elif change=='periodic-off':m.profile=replace(m.profile,virtual_periodic_clock=False)
    else:m.profile=replace(m.profile,virtual_dsp_mailbox=False)
    before=protected(m)
    with pytest.raises(Trap):c.write(sample.REQUEST,2,1)
    assert protected(m)==before


@pytest.mark.parametrize('address,width,value',((sample.REQUEST,4,1),(sample.REQUEST,1,1),
    (sample.REQUEST,2,True),(sample.REQUEST,2,2),(sample.REQUEST+2,2,1)))
def test_only_exact_halfword_request_is_owned(source,address,width,value):
    before=protected(source)
    with pytest.raises(Trap):source.board.source0_sample.write(address,width,value)
    assert protected(source)==before


@pytest.mark.parametrize('ready',(False,True))
def test_forged_word_receipt_cannot_claim_unobserved_completion(source,ready):
    m=source;begin_request(m);c=m.board.source0_sample
    if ready:assert m.run(1,quantum=5)=='budget_exhausted'
    assert c.phase==('ready'if ready else'pending') and not c.observed
    c.receipt.update(pc=sample.POLL,value=sample.WORD)
    before=protected(m)
    with pytest.raises(Trap,match='observed word'):c._structure()
    assert protected(m)==before


@pytest.mark.parametrize('change',('handler-bool','handler-frame','handler-kind','event-bool'))
def test_owner_snapshots_require_exact_primitive_shapes(source,change):
    m=source;begin_request(m);c=m.board.source0_sample
    if change=='handler-bool':c.owner['source0_handler']['first_epoch']=True
    elif change=='handler-frame':c.owner['source0_handler']['frame']=bytearray(16)
    elif change=='handler-kind':c.owner['source0_handler']['stack_kind']=1
    else:c.owner['source0_event']['generation']=True
    before=protected(m)
    with pytest.raises(Trap):c._structure()
    assert protected(m)==before


def test_current_sample_never_reopens_source0_body_or_expired_header(source,monkeypatch):
    m=source;read=m.read
    def no_expired(address,size):
        assert not(address<0x3C2E8 and 0x3C2A0<address+size),'expired Source0 body/header read'
        return read(address,size)
    monkeypatch.setattr(m,'read',no_expired)
    begin_request(m);complete(m)


def test_retired_sample_validation_never_reopens_its_popped_frame(source,monkeypatch):
    m=source;begin_request(m);complete(m);c=m.board.source0_sample
    m.memory.write_code(0x50000,b'\xC0\x46'*4);m.cpu.branch(0x50001);m.cpu.run(3)
    m.write(sample.SP,b'R'*sample.FRAME_SIZE);read=m.read
    def no_expired(address,size):
        assert not(address<sample.SP+sample.FRAME_SIZE and sample.SP<address+size),'retired sample frame read'
        return read(address,size)
    monkeypatch.setattr(m,'read',no_expired);c.validate_state();c.summary()


@pytest.mark.parametrize('foreign',(False,True))
def test_retired_sample_requires_typed_attached_source0_causal_owner(source,foreign):
    m=source;begin_request(m);complete(m);c=m.board.source0_sample
    if foreign:
        s=m.board.source0_timer
        m.board.source0_timer=SimpleNamespace(machine=m,mailbox_generation=s.mailbox_generation,
            last_ticks=s.last_ticks,last_epoch=s.last_epoch)
    else:m.board.source0_timer.machine=object()
    with pytest.raises(ValueError,match='foreign Source0 owner'):c.validate_state()


@pytest.mark.parametrize('address',(0x0600D01C,0x0600604C,0,None,True,'06006048'))
def test_other_addresses_decline_before_any_owner_or_cpu_read(controlled_library,address):
    c=controlled_library.board.source0_sample
    class Unreadable:
        def __getattribute__(self,name):pytest.fail('nonowned address accessed machine/CPU')
    c.machine=Unreadable()
    assert c.owns_site(address) is False


def test_foreign_cleanup_predicate_keeps_every_real_ft17_service_store(controlled_library,monkeypatch):
    from ot756 import nor_poll_yield as poll
    from test_ot756_nor_poll_yield import busy
    m=busy(controlled_library);calls=[]
    def foreign(self,address):
        if address==0x0600D01C:
            calls.append(address);m.w32(0x50008,m.u32(0x50008)+1)
        return False
    monkeypatch.setattr(sample.Source0Sample,'owns_site',foreign)
    before=m.instruction_entries;writes=m.board.timers.service_writes
    m._frame_poll_run=(144,m.instruction_entries)
    try:m.cpu.run(144)
    finally:m._frame_poll_run=None
    assert m.instruction_entries-before==144
    assert len(calls)==m.board.timers.service_writes-writes==4


@pytest.mark.parametrize('stage',('pending','ready','observed'))
def test_nested_source1_same_low_sp_keeps_its_native_owner_and_roundtrip(controlled_library,tmp_path,stage):
    from test_ot756_source1_siblings_nested import prepare,complete as complete_sibling
    from test_ot756_source1_sample import cpu_until
    from test_ot756_external_link import advance_epoch
    from test_ot756_external_link_state import protected as full_state
    from phoneemu.savestates import save_state,load_state
    from ot756.state import dispose
    m=prepare(controlled_library,'sample',h=0x3C288,depth=2)
    cpu_until(m,sample.START)
    assert m.cpu.reg(13)==sample.SP and m.cpu.reg(14)==sample.LR
    assert m.board.interrupts.depth==1 and m.board.frame_clock.handler is not None
    assert m.board.source1_sample.owns_site(sample.REQUEST)
    assert not m.board.source0_sample.owns_site(sample.REQUEST)
    m.cpu.run(1)  # Original STRH belongs only to Source1.
    assert m.pending is None,m.pending
    assert m.cpu.reg(15)==sample.START+2
    if stage!='pending':advance_epoch(m,1)
    if stage=='observed':cpu_until(m,sample.POLL+2)
    q=m.board.source1_sample
    assert q.owner is not None and q.owner['sp']==sample.SP and q.calls==0
    assert q.phase==('pending'if stage=='pending'else'ready')
    assert q.observed is(stage=='observed')
    m.board.source0_sample.validate_state()
    before=full_state(m);path=tmp_path/(stage+'-nested-source1.ppst')
    save_state(m,path);clone=load_state(m,path)
    try:
        assert full_state(clone)==before==full_state(m)
        assert clone.board.source1_sample.owner['sp']==sample.SP
        assert clone.board.source0_sample.owner is None and clone.board.source0_sample.calls==0
        complete_sibling(clone,'sample')
        assert clone.board.source1_sample.calls==1 and clone.board.source0_sample.calls==0
        assert clone.read(sample.OUTPUT,4)==b'\0\xA5\0\0'
        assert full_state(m)==before
    finally:dispose(clone)
