"""Fresh Source1 RAM extents; no successful permission survives a call."""
from types import SimpleNamespace

import pytest

from ot756.frame_clock import Source1PeriodicClock
import ot756.machine as layout
from phoneemu.memory import MemoryRegion


def reference(c, address, size):
    return (type(address) is int and type(size) is int and size>0
        and any(start<=address<address+size<=end for start,end in
            ((0,layout.LOW_RAM_END),(0x03000000,layout.MAIN_RAM_END)))
        and any(r.base<=address and address+size<=r.base+r.size
            and 'r' in r.permissions and 'w' in r.permissions
            for r in c.machine.memory.descriptors)
        and not any(address<start+count and start<address+size
            for start,_,count in layout.COPY_RANGES))


def clock(regions=None):
    if regions is None:
        regions=[MemoryRegion(0x1000,0x5F000),MemoryRegion(0x03000000,0x3CEBB8)]
    return Source1PeriodicClock(SimpleNamespace(memory=SimpleNamespace(descriptors=regions)))


def outcome(call):
    try:return ('value',call())
    except Exception as error:return (type(error).__name__,str(error))


@pytest.mark.parametrize('address,size', ((0x2D30,4),(0x3C2E8,16),(0x0315BF00,52),
    (0x5FFFF,1),(0x5FFFF,2),(0x033CEBB7,1),(0x033CEBB7,2),(0,4),(0x3200,4),
    (0xD0C7,2),(0xD0C7,1),(0x033C9958,1),(0x06000000,4),(-1,1),(0x1000,0),
    (0x1000,-1),(True,4),(0x1000,True),(0x1000,4.0),((1<<80),4)))
def test_canonical_boundaries_and_copied_code_exclusion_match_original(address,size):
    c=clock()
    assert outcome(lambda:c._ram(address,size))==outcome(lambda:reference(c,address,size))


@pytest.mark.parametrize('field,value', (('base',None),('base',0.5),('size','invalid'),
    ('size',0),('permissions',None),('permissions','r'),('permissions','w')))
def test_malformed_or_readonly_descriptor_keeps_original_outcome(field,value):
    r=MemoryRegion(0x1000,0x5F000);object.__setattr__(r,field,value)
    c=clock([r])
    assert outcome(lambda:c._ram(0x2D30,4))==outcome(lambda:reference(c,0x2D30,4))


def test_current_descriptors_and_module_extents_are_read_afresh(monkeypatch):
    c=clock();assert c._ram(0x2D30,4)
    c.machine.memory.descriptors[0]=MemoryRegion(0x1000,0x5F000,permissions='r')
    assert not c._ram(0x2D30,4)
    c.machine.memory.descriptors[0]=MemoryRegion(0x1000,0x5F000)
    assert c._ram(0x2D30,4)
    with monkeypatch.context() as patch:
        patch.setattr(layout,'LOW_RAM_END',0x2000)
        assert not c._ram(0x2D30,4)
    with monkeypatch.context() as patch:
        patch.setattr(layout,'COPY_RANGES',(*layout.COPY_RANGES,(0x2D30,0,4)))
        assert not c._ram(0x2D30,4)
    with monkeypatch.context() as patch:
        patch.setattr(layout,'MAIN_RAM_END',0x03001000)
        assert not c._ram(0x0315BF00,4)
    assert c._ram(0x2D30,4)


@pytest.mark.parametrize('collection', (list,tuple))
def test_custom_descriptor_callbacks_retain_original_lazy_order(collection):
    accesses=[]
    class Custom:
        @property
        def base(self):accesses.append('base');return 0x1000
        @property
        def size(self):accesses.append('size');return 0x5F000
        @property
        def permissions(self):accesses.append('permissions');return 'rw'
    c=clock(collection([Custom()]))
    assert c._ram(0x2D30,4)
    actual=list(accesses);accesses.clear()
    assert reference(c,0x2D30,4)
    assert accesses==actual==['base','base','size','permissions','permissions']


def test_changed_canonical_descriptor_accessor_uses_original_callback_path(monkeypatch):
    c=clock();accesses=[]
    def permissions(region):accesses.append(region.base);return 'rw'
    with monkeypatch.context() as patch:
        patch.setattr(MemoryRegion,'permissions',property(permissions))
        assert c._ram(0x2D30,4)
        actual=list(accesses);accesses.clear()
        assert reference(c,0x2D30,4)
        assert accesses==actual==[0x1000,0x1000]


def test_later_custom_descriptor_is_not_observed_after_an_earlier_match():
    class Unused:
        @property
        def base(self):raise AssertionError('unused descriptor callback')
    c=clock([MemoryRegion(0x1000,0x5F000),Unused()])
    assert c._ram(0x2D30,4) and reference(c,0x2D30,4)


def test_replaced_region_getattribute_keeps_original_accessor_sequence(monkeypatch):
    c=clock();accesses=[]
    def custom(region,name):
        accesses.append(name)
        return object.__getattribute__(region,name)
    with monkeypatch.context() as patch:
        patch.setattr(MemoryRegion,'__getattribute__',custom)
        assert c._ram(0x2D30,4)
        actual=list(accesses);accesses.clear()
        assert reference(c,0x2D30,4)
        assert accesses==actual==['base','base','size','permissions','permissions']
