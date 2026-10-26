"""Live cached-owner grammar; no CPU, mapped flash or guest execution.

The small cached units explicitly start in a prevalidated branch, as in the
retained sector-key tests. The mutable fallback uses the external image bytes.
"""
from types import SimpleNamespace
import pytest

from ot756 import flash_execute as module
from ot756.flash import NorFlash, BANK_SIZE, SECTOR_COUNT
from ot756.flash_execute import FlashExecute
from phoneemu.errors import Trap
from test_ot756_flash_image_keys import cached_view
from test_ot756_machine import firmware  # noqa:F401


class ForeignTuple(tuple):
    def __len__(self):pytest.fail('cache subclass length was consulted')


class ForeignOwner:
    def __eq__(self,other):pytest.fail('identity proof called foreign equality')


def protected(view):
    m=view.machine
    return (view.firmware,view._canonical,view._mapped_flash,
            m.firmware,m.flash,m.flash_execute,m.flash.sectors)


def unchanged(view,before):
    assert all(a is b for a,b in zip(protected(view),before))


@pytest.mark.parametrize('slot',range(6))
def test_each_cached_owner_or_immutable_flag_is_reproved_by_identity(slot):
    view=cached_view({0:object()});cache=list(view.firmware)
    cache[slot]=ForeignOwner();view.firmware=tuple(cache);before=protected(view)
    with pytest.raises(Trap,match='image/physical NOR backing identity changed'):
        view._image()
    unchanged(view,before)


@pytest.mark.parametrize('shape',('list','short','long','subclass'))
def test_cache_shape_rejects_before_indexing_or_foreign_length(shape):
    view=cached_view({});cache=view.firmware
    view.firmware={'list':list(cache),'short':cache[:-1],
        'long':cache+(None,),'subclass':ForeignTuple(cache)}[shape]
    before=protected(view)
    with pytest.raises(Trap,match='image/physical NOR backing identity changed'):
        view._image()
    unchanged(view,before)


@pytest.mark.parametrize('owner',('image','data','raw','flash','baseline','mapped','view'))
def test_current_live_owners_cannot_inherit_the_prior_cache(owner):
    view=cached_view({});m=view.machine
    if owner=='image':m.firmware=SimpleNamespace(data=m.firmware.data,file_data=m.firmware.file_data)
    elif owner in ('data','raw'):
        key='data' if owner=='data' else 'file_data'
        object.__setattr__(m.firmware,key,bytes(bytearray(getattr(m.firmware,key))))
    elif owner=='flash':
        other=NorFlash.__new__(NorFlash);other._baseline=view._canonical;other.sectors={};m.flash=other
    elif owner=='baseline':m.flash._baseline=bytes(bytearray(m.flash._baseline))
    elif owner=='mapped':view._mapped_flash=ForeignOwner()
    else:m.flash_execute=ForeignOwner()
    before=protected(view)
    with pytest.raises(Trap):view._image()
    unchanged(view,before)


@pytest.mark.parametrize('key',(False,SECTOR_COUNT))
def test_warm_cache_rechecks_a_later_live_sector_corruption(key):
    view=cached_view({});view._image();view.machine.flash.sectors[key]=object()
    before=protected(view)
    with pytest.raises(Trap,match='foreign execute view or protected sector delta'):
        view._image()
    unchanged(view,before)


def test_valid_cached_owner_check_leaves_every_owner_and_byte_container_unchanged():
    view=cached_view(dict.fromkeys(range(SECTOR_COUNT),object()))
    before=protected(view)
    for _ in range(3):view._image()
    unchanged(view,before)


def test_mutable_image_still_rehashes_each_call_and_rejects_changed_file_bytes(firmware,monkeypatch):
    raw=bytearray(firmware.read_bytes())
    image=SimpleNamespace(data=raw,file_data=raw,sha256=module.IMAGE_SHA256)
    flash=NorFlash.__new__(NorFlash);flash._baseline=bytes(raw[:BANK_SIZE])
    flash.firmware_sha256=module.IMAGE_SHA256;flash.sectors={}
    view=FlashExecute.__new__(FlashExecute)
    view.machine=SimpleNamespace(firmware=image,flash=flash,flash_execute=view,
        context=lambda:'controlled mutable-image owner unit; no CPU')
    view.firmware=None;view._canonical=None;view._mapped_flash=flash
    view._factory_bytes=None
    flash._commit_observer=view._committed
    flash._commit_owner=view
    real=module.sha256;calls=[]
    def count(data):calls.append(data);return real(data)
    monkeypatch.setattr(module,'sha256',count)
    view._image();first=view.firmware
    view._image();assert view.firmware is not first
    raw[-1]^=1;before=protected(view)
    with pytest.raises(Trap,match='unsupported actual image/protected lower-bank identity'):
        view._image()
    assert len(calls)==3 and all(data is raw for data in calls)
    unchanged(view,before)
