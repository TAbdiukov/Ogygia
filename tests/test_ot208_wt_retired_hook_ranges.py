"""Synthetic host-hook tests; these supply no guest requests or hardware input."""
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.wt_stop_hook_ranges import retired_ranges


def rows(*addresses):
    return [SimpleNamespace(stop=SimpleNamespace(_request=dict(address=a))) for a in addresses]


@pytest.mark.parametrize('addresses,active',[
    ((0x127D9,),0x12749),
    ((0x127D9,0x127D9),0x127D9),
    ((0x127D9,0x12749,0x127C9),0x127E0),
    ((0x127D9,0x12749,0x127C9),None),
    ((1,2,64),1),
])
def test_ranges_cover_every_start_once_including_overlaps(addresses,active):
    intervals=retired_ranges(rows(*addresses),active)
    active_range=[] if active is None else [(max(0,active-63),active)]
    all_ranges=[*intervals,*active_range]
    for start in range(max(0,min(addresses)-64),max(*addresses,active or 0)+2):
        count=sum(lo<=start<=hi for lo,hi in all_ranges)
        needed=any(max(0,a-63)<=start<=a for a in (*addresses,*(() if active is None else (active,))))
        assert count==int(needed)


@pytest.mark.parametrize('address',[None,True,0,-1,0x100000,'127D9'])
def test_missing_or_unbounded_captured_byte_is_diagnostic(address):
    with pytest.raises(ValueError,match='captured bounded'):
        retired_ranges(rows(address),0x12749)


class Hooks:
    def __init__(self):self.hooks={};self.ordinal=0;self.deleted=[]
    def hook_add(self,kind,callback,*,begin,end):
        self.ordinal+=1;self.hooks[self.ordinal]=(begin,end,callback);return self.ordinal
    def hook_del(self,handle):self.deleted.append(handle);del self.hooks[handle]


def test_rebinding_retains_old_byte_without_duplicate_callbacks_or_guest_reads():
    uc=Hooks();delivered=[]
    active=SimpleNamespace(_pre=dict(actual=True),_request=None,_object_address=lambda:0x12748)
    m=SimpleNamespace(uc=uc,virtual_wt_stop_cycle=active,
        audio_runtime_epochs=SimpleNamespace(epochs=[*rows(0x127D9),SimpleNamespace(stop=active)]),
        _wt_stop_cycle_stop_hook=None,_wt_stop_cycle_retired_stop_hooks={},
        observe_wt_stop_cycle_store=lambda *args:delivered.append(args))
    bind=lambda:OT208Machine.rebind_wt_stop_cycle_write_hook(m)
    bind();before=dict(uc.hooks);bind();assert uc.hooks==before
    assert m._wt_stop_cycle_stop_hook[0]==0x12749
    assert tuple(m._wt_stop_cycle_retired_stop_hooks)==((0x1279A,0x127D9),)
    # Move the active hook beside the retired byte. Its covered prefix is
    # subtracted from retained ranges, so overlapping wide stores arrive once.
    active._object_address=lambda:0x127DF
    bind();assert len(uc.deleted)==2
    assert tuple(m._wt_stop_cycle_retired_stop_hooks)==((0x1279A,0x127A0),)
    for start in (0x1279A,0x127A0,0x127A1,0x127D9):
        delivered.clear()
        for lo,hi,callback in uc.hooks.values():
            if lo<=start<=hi:callback(start,64)
        assert delivered==[(start,64)]
    before=dict(uc.hooks);bind();assert uc.hooks==before
