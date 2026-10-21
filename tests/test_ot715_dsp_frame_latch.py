"""Optional native snapshot storage retains the existing DSP device behaviour."""
import ctypes
from types import SimpleNamespace

import pytest

from ot715.dsp import DspControl
from phoneemu.errors import Trap


class NativeFields(ctypes.Structure):
    _fields_ = [('requested',ctypes.c_uint32),('word',ctypes.c_uint32),
                ('due_valid',ctypes.c_uint32),('due',ctypes.c_uint64)]


@pytest.fixture(params=['namespace','ctypes'])
def values(request):
    if request.param == 'ctypes':
        return NativeFields(9,0x5555,1,999)
    return SimpleNamespace(requested=9,word=0x5555,due_valid=1,due=999)


def fields(values):
    return values.requested,values.word,values.due_valid,values.due


@pytest.mark.parametrize('phase',['idle','pending','ready'])
def test_initial_binding_preserves_current_python_device_state(values,phase):
    device = DspControl(offline=True,snapshot_ticks=3,phase_ticks=2)
    device.advance(4)
    if phase != 'idle':
        device.write(device.FRAME_REQUEST,2,1)
    if phase == 'ready':
        device.advance(3)
    before = device.snapshot()
    assert device.bind_frame_latch(values)
    assert device.snapshot() == before
    assert fields(values) == (int(before['frame_requested']),before['frame_word'],
                             int(before['frame_due'] is not None),before['frame_due'] or 0)


def test_native_updates_are_immediately_visible_to_reads_properties_and_snapshots(values):
    device = DspControl(offline=True)
    device.bind_frame_latch(values)
    values.requested,values.word,values.due_valid,values.due = 1,0,1,17
    assert device.frame_requested is True and device.frame_due == 17 and device.frame_word == 0
    assert device.read(device.FRAME_REQUEST,2) == 1
    assert device.read(device.FRAME_STATUS,2) == 0
    assert device.snapshot()['frame_due'] == 17
    values.word,values.due_valid = 0xA123,0
    assert device.frame_due is None and device.read(device.FRAME_STATUS,2) == 0xA123
    device.sync_frame_latch()
    assert device.__dict__['frame_requested'] is True
    assert device.__dict__['frame_word'] == 0xA123
    assert device.__dict__['frame_due'] is None


@pytest.mark.parametrize('delay,phase_ticks',[(1,1),(3,2),(9,4)])
def test_python_programming_deadlines_release_and_traces_match_without_binding(values,delay,phase_ticks):
    events = [[],[]]
    slow = DspControl(offline=True,snapshot_ticks=delay,phase_ticks=phase_ticks,
        trace=lambda category,event,**fields: events[0].append((category,event,fields)))
    bound = DspControl(offline=True,snapshot_ticks=delay,phase_ticks=phase_ticks,
        trace=lambda category,event,**fields: events[1].append((category,event,fields)))
    bound.bind_frame_latch(values)
    for operation in ('request','before','complete','release','request','abort'):
        for device in (slow,bound):
            if operation == 'request':
                device.write(device.FRAME_REQUEST,2,1)
            elif operation == 'before':
                device.advance(delay-1)
            elif operation == 'complete':
                device.advance(1)
            else:
                device.write(device.FRAME_REQUEST,2,0)
        assert bound.snapshot() == slow.snapshot()
        assert events[0] == events[1]
        bound.sync_frame_latch()
        assert fields(values) == (int(slow.frame_requested),slow.frame_word,
            int(slow.frame_due is not None),slow.frame_due or 0)
    assert bound.frame_snapshots == 1 and not bound.frame_requested


def test_native_pending_request_is_completed_by_the_original_advance_deadline(values):
    bound = DspControl(offline=True,snapshot_ticks=3,phase_ticks=2)
    slow = DspControl(offline=True,snapshot_ticks=3,phase_ticks=2)
    bound.bind_frame_latch(values)
    values.requested,values.word,values.due_valid,values.due = 1,0,1,3
    slow.write(slow.FRAME_REQUEST,2,1)
    for ticks in (2,1,8):
        for device in (bound,slow):
            device.advance(ticks)
        assert bound.snapshot() == slow.snapshot()
    assert values.due_valid == 0 and values.word == slow.frame_word
    assert bound.frame_snapshots == 1


def test_bulk_and_split_advance_preserve_the_same_shared_snapshot(values):
    bound = DspControl(offline=True,snapshot_ticks=3,phase_ticks=2)
    slow = DspControl(offline=True,snapshot_ticks=3,phase_ticks=2)
    bound.bind_frame_latch(values)
    for device in (bound,slow):
        device.write(device.FRAME_REQUEST,2,1)
    bound.advance(20)
    for ticks in (2,1,17):
        slow.advance(ticks)
    assert bound.snapshot() == slow.snapshot()
    assert values.word == slow.frame_word and values.due_valid == 0


def test_rebinding_and_unbinding_revoke_old_storage_once_and_preserve_live_state(values):
    calls = []
    device = DspControl(offline=True)
    device.bind_frame_latch(values,revoke=lambda: calls.append('first'))
    values.requested,values.word,values.due_valid,values.due = 1,0x9234,1,8
    replacement = SimpleNamespace()
    device.bind_frame_latch(replacement,revoke=lambda: calls.append('second'))
    assert calls == ['first'] and fields(replacement) == (1,0x9234,1,8)
    values.word = 0xFFFF
    assert device.frame_word == 0x9234
    replacement.due_valid = 0
    device.bind_frame_latch(None)
    assert calls == ['first','second']
    assert device.frame_requested is True and device.frame_word == 0x9234 and device.frame_due is None
    replacement.word = 0
    assert device.frame_word == 0x9234
    device.bind_frame_latch(None)
    assert calls == ['first','second']


def test_restore_rebind_uses_saved_dictionary_instead_of_constructor_native_values(values):
    device = DspControl(offline=True)
    calls = []
    device.bind_frame_latch(values,revoke=lambda: calls.append('constructor'))
    values.requested,values.word,values.due_valid,values.due = 0,0,0,0
    # StateGraph restores existing primitive fields directly, then the adapter
    # rebinds fresh host storage. No native handle comes from the archive.
    device.__dict__.update(frame_requested=True,frame_word=0,frame_due=37)
    restored = SimpleNamespace()
    assert device.bind_frame_latch(restored,restored=True)
    assert calls == ['constructor'] and fields(restored) == (1,0,1,37)
    assert device.snapshot()['frame_due'] == 37
    values.due = 999
    assert device.frame_due == 37


@pytest.mark.parametrize('name,value',[('frame_requested',1),('frame_requested',None),
    ('frame_word',True),('frame_word',-1),('frame_word',65536),
    ('frame_due',True),('frame_due',-1),('frame_due',1 << 64)])
def test_unrepresentable_diagnostic_setter_revokes_binding_without_coercing_original_value(name,value):
    device = DspControl(offline=True)
    values = SimpleNamespace()
    calls = []
    device.bind_frame_latch(values,revoke=lambda: calls.append('revoked'))
    values.requested,values.word,values.due_valid,values.due = 1,0x9123,1,12
    setattr(device,name,value)
    assert calls == ['revoked'] and getattr(device,name) is value
    assert device._frame_latch is None
    for field,expected in (('frame_requested',True),('frame_word',0x9123),('frame_due',12)):
        if field != name:
            assert getattr(device,field) == expected
    assert not device.bind_frame_latch(SimpleNamespace())
    assert getattr(device,name) is value


@pytest.mark.parametrize('due',[None,0,(1 << 64)-1])
def test_representable_deadline_assignment_retains_binding_without_truncation(values,due):
    device = DspControl(offline=True)
    device.bind_frame_latch(values)
    device.frame_due = due
    assert device._frame_latch is values and device.frame_due == due
    assert values.due_valid == int(due is not None)
    assert values.due == (due or 0)


def test_bound_storage_does_not_bypass_original_offline_or_repeat_request_guards(values):
    device = DspControl(offline=False)
    device.bind_frame_latch(values)
    with pytest.raises(Trap,match='requires explicit offline'):
        device.read(device.FRAME_STATUS,2)
    with pytest.raises(Trap,match='requires explicit offline'):
        device.write(device.FRAME_REQUEST,2,1)
    device.offline = True
    values.requested,values.due_valid,values.due = 1,1,5
    before = device.snapshot()
    with pytest.raises(Trap,match='before prior release'):
        device.write(device.FRAME_REQUEST,2,1)
    assert device.snapshot() == before
