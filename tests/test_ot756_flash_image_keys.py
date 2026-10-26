"""Live ownership/key grammar on an explicitly prevalidated immutable cache.

No CPU or firmware execution is constructed. Native bank fetch/read/write and
image validation remain covered by the retained flash-execute suites.
"""
from types import SimpleNamespace

import pytest

from ot756.flash import NorFlash, SECTOR_COUNT
from ot756.flash_execute import FlashExecute
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage


class IntegerSubclass(int):
    pass


class ForeignMeta(type):
    def __hash__(cls):
        pytest.fail('exact key validation called a foreign metaclass hash')

    def __eq__(cls, other):
        pytest.fail('exact key validation called a foreign metaclass equality')


class ForeignInteger(int, metaclass=ForeignMeta):
    pass


class ForeignDictionary(dict):
    def __iter__(self):
        pytest.fail('an invalid dictionary subclass was iterated')


def cached_view(sectors):
    # This unit explicitly declares the already-validated immutable-image
    # branch; it does not claim that these small bytes are a supported ROM.
    image = FirmwareImage.__new__(FirmwareImage)
    raw = b'isolated cached identity'
    object.__setattr__(image, 'data', raw)
    object.__setattr__(image, 'file_data', raw)
    flash = NorFlash.__new__(NorFlash)
    flash._baseline = raw
    flash.sectors = sectors
    view = FlashExecute.__new__(FlashExecute)
    machine = SimpleNamespace(firmware=image, flash=flash, flash_execute=view,
                              context=lambda: 'controlled host-only key unit')
    view.machine = machine
    view._canonical = raw
    view._factory_bytes = None
    view._mapped_flash = flash
    flash._commit_observer = view._committed
    flash._commit_owner = view
    view.firmware = (image, raw, raw, flash, raw, True)
    return view


@pytest.mark.parametrize('indices', ((), (0,), (SECTOR_COUNT-1,),
    (49,21,1,23,13,11,39,8,50,30,14,0), tuple(range(SECTOR_COUNT))))
def test_exact_supported_delta_indices_preserve_cached_owners_and_values(indices):
    sectors = dict.fromkeys(indices, object())
    view = cached_view(sectors)
    before = (view.firmware, view._canonical, view._mapped_flash,
              view.machine.flash, dict(sectors))
    view._image()
    assert (view.firmware, view._canonical, view._mapped_flash,
            view.machine.flash, sectors) == before
    assert view.machine.flash.sectors is sectors


@pytest.mark.parametrize('key', (False, True, 0.0, 1.0, -1, SECTOR_COUNT,
    1 << 300, '0', None, IntegerSubclass(0), ForeignInteger(0)))
def test_invalid_delta_keys_reject_atomically_without_foreign_type_methods(key):
    sectors = {key: object()}
    view = cached_view(sectors)
    cached = view.firmware
    with pytest.raises(Trap, match='foreign execute view or protected sector delta'):
        view._image()
    assert view.firmware is cached and view.machine.flash.sectors is sectors
    assert len(sectors) == 1 and next(iter(sectors)) is key


@pytest.mark.parametrize('sectors', ([], (), None, ForeignDictionary()))
def test_foreign_delta_container_rejects_before_iteration(sectors):
    view = cached_view(sectors)
    cached = view.firmware
    with pytest.raises(Trap, match='foreign execute view or protected sector delta'):
        view._image()
    assert view.firmware is cached and view.machine.flash.sectors is sectors
