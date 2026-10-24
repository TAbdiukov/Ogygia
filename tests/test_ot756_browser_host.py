"""Declared native returns exercise host ownership; these are not guest runs."""
from copy import deepcopy
import pytest
from ot756 import text_input as t
from phoneemu.errors import Trap
from test_ot756_text_input import host  # noqa:F401


def browser(h):
    h.target.update(kind='native_browser',content=b'http://',cursor=7,count=7,
        read_only=False,insert_mode=True,lock_depth=0,encoding_is_numeric=False,
        owned_extents=((0x03300000,0x30000),),allocated_bytes=160)
    return h


def return_post(h):
    encoded=h.a.active['encoded'];h.put(t.BROWSER_PRIORITY_QUEUE,1,2)
    h.put(t.BROWSER_PRIORITY_QUEUE+4,encoded)
    h.m.cpu.set_reg(15,t.BOUNDARY);h.m.cpu.set_reg(0,0)
    h.m.quanta+=1;h.a.on_return()


def test_original_browser_event_abi_and_single_outstanding_character(host):
    h=browser(host);origin=h.m.cpu.save();before=dict(h.memory)
    assert h.a.queue_text('A\u0416')['accepted']==[65,0x416]
    assert h.a.encode_browser('\u0416')==bytes.fromhex('0200000096d00000')
    assert h.a.begin();assert h.m.cpu.reg(15)==t.BROWSER_POST
    assert (h.m.cpu.reg(0),h.m.cpu.reg(1))==(2,65)
    assert h.a.active['encoded']==bytes.fromhex('0200000041000000')
    return_post(h);assert vars(h.m.cpu)==origin and h.a.counts['browser_posted']==1
    assert h.a.counts['completed']==0 and h.a.browser_outstanding is not None
    assert not h.a.begin() and len(h.a.pending)==1
    assert all(a==h.sp-8 for a,_ in h.writes)
    assert all(h.memory.get(a)==v for a,v in before.items())


@pytest.mark.parametrize('busy',('queue','dispatch','pins','readonly','overlap'))
def test_queue_ownership_and_field_eligibility_refuse_before_effect(host,busy):
    h=browser(host);h.a.queue_text('A')
    if busy=='queue':h.put(t.BROWSER_PRIORITY_QUEUE,1,2)
    elif busy=='dispatch':h.put(t.BROWSER_DISPATCH_BUSY,1)
    elif busy=='pins':h.target['lock_depth']=1
    elif busy=='readonly':h.target['read_only']=True
    elif busy=='overlap':h.target['owned_extents']=((h.sp-8,8),)
    before=(dict(h.memory),deepcopy(vars(h.m.cpu)))
    if busy=='overlap':
        with pytest.raises(Trap,match='browser ownership'):h.a.begin()
    else:assert h.a.begin()is False
    assert before==(h.memory,vars(h.m.cpu)) and not h.writes and h.a.active is None


def test_save_and_detach_cancel_only_host_text_preserving_accepted_guest_queue(host):
    h=browser(host);h.a.queue_text('AB');assert h.a.begin();return_post(h)
    event=h.m.read(t.BROWSER_PRIORITY_QUEUE,12);before=dict(h.memory)
    t.before_save(h.m)
    assert not h.a.pending and h.a.browser_outstanding is None
    assert h.memory==before and h.m.read(t.BROWSER_PRIORITY_QUEUE,12)==event
    assert h.a.active is None and h.m not in t._borrowed


def test_disabling_during_native_post_finishes_real_return_without_requeue(host):
    h=browser(host);h.a.queue_text('AB');assert h.a.begin();h.a.set_enabled(False)
    return_post(h)
    assert h.a.counts['browser_posted']==1 and not h.a.pending and h.a.browser_outstanding is None
    assert h.m.read(t.BROWSER_PRIORITY_QUEUE+4,8)==bytes.fromhex('0200000041000000')


def test_only_native_consumption_and_matching_field_change_completes_character(host):
    h=browser(host);h.a.queue_text('AB');assert h.a.begin();return_post(h)
    h.a.after_run('budget_exhausted');assert h.a.counts['completed']==0
    h.put(t.BROWSER_PRIORITY_QUEUE,0,2);h.target.update(content=b'http://A',cursor=8,count=8)
    h.a.after_run('budget_exhausted')
    assert h.a.counts['completed']==1 and h.a.browser_outstanding is None
    assert h.a.begin();assert h.a.active['target']['content']==b'http://A'


def test_native_rejection_never_duplicates_a_consumed_character(host):
    h=browser(host);h.a.queue_text('AB');assert h.a.begin();return_post(h)
    h.put(t.BROWSER_PRIORITY_QUEUE,0,2);h.a.after_run('budget_exhausted')
    assert not h.a.pending and h.a.browser_outstanding is None
    assert h.a.counts['native_rejected']==1 and h.a.counts['browser_posted']==1
    assert h.a.counts['completed']==0


def test_transient_target_unknown_does_not_retarget_or_cancel_guest_event(host,monkeypatch):
    h=browser(host);h.a.queue_text('AB');assert h.a.begin();return_post(h)
    h.put(t.BROWSER_PRIORITY_QUEUE,0,2)
    monkeypatch.setattr(t,'focused_text_target',lambda m:None)
    h.a.after_run('budget_exhausted')
    assert len(h.a.pending)==1 and h.a.browser_outstanding is not None
    assert h.a.counts['browser_posted']==1 and h.a.counts['completed']==0


@pytest.mark.parametrize('site',(0x03EC27EC,0x03EC2688,0x03EC2760))
def test_foreign_browser_queue_use_during_post_is_terminal_before_instruction(host,site):
    h=browser(host);h.a.queue_text('A');assert h.a.begin()
    h.put(t.TCB_CURRENT,h.tcb+0x40);before=dict(h.memory)
    with pytest.raises(Trap,match='browser queue'):h.a._browser_post_guard(h.m.uc,site,2,None)
    assert h.memory==before and h.m.halted is not None
    with pytest.raises(ValueError):t.before_save(h.m)


def test_changed_native_post_receipt_does_not_fake_cpu_restore(host):
    h=browser(host);h.a.queue_text('A');assert h.a.begin()
    h.m.cpu.set_reg(15,t.BOUNDARY);h.m.cpu.set_reg(0,0)
    before=deepcopy(vars(h.m.cpu))
    with pytest.raises(Trap,match='exact native event'):h.a.on_return()
    assert vars(h.m.cpu)==before and h.a.active is not None
    with pytest.raises(ValueError):t.before_save(h.m)
