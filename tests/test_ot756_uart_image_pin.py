"""Cryptographic image pinning; isolated synthetic bytes, no guest access."""
from hashlib import sha256
from types import SimpleNamespace

import pytest

import ot756.uart as uart_module
from ot756.uart import UartChannels
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage


def controller(monkeypatch, data=b'isolated immutable image fixture'):
    monkeypatch.setattr(uart_module, 'IMAGE_SHA256', sha256(data).hexdigest())
    image = FirmwareImage(data, data, 0, 0, 'raw')
    m = SimpleNamespace(firmware=image, context=lambda: {'fixture': 'no guest execution'})
    return UartChannels(m), image


def test_actual_immutable_bytes_are_hashed_once_and_every_later_owner_is_checked(monkeypatch):
    u, image = controller(monkeypatch)
    calls = []
    monkeypatch.setattr(uart_module, 'sha256', lambda data: calls.append(data) or sha256(data))
    monkeypatch.setattr(FirmwareImage, 'sha256', property(
        lambda _: pytest.fail('do not trust/recompute the image hash property')))
    u._image()
    pin = u.firmware
    for _ in range(100):
        u._image()
    assert calls == [image.data] and u.firmware is pin
    assert pin == (image, image.data)


@pytest.mark.parametrize('changed', ('image', 'data', 'raw', 'mutable', 'fake'))
def test_replacement_and_mutable_owners_fail_after_a_successful_pin(monkeypatch, changed):
    u, image = controller(monkeypatch)
    u._image()
    if changed == 'image':
        u.machine.firmware = FirmwareImage(image.data, image.data, 0, 0, 'raw')
    elif changed == 'data':
        different_owner = bytes(bytearray(image.data))
        assert different_owner == image.data and different_owner is not image.data
        object.__setattr__(image, 'data', different_owner)
        object.__setattr__(image, 'file_data', different_owner)
    elif changed == 'raw':
        object.__setattr__(image, 'file_data', bytes(bytearray(image.data)))
    elif changed == 'mutable':
        object.__setattr__(image, 'data', bytearray(image.data))
    else:
        u.machine.firmware = SimpleNamespace(data=image.data, file_data=image.data,
                                             sha256=uart_module.IMAGE_SHA256)
    with pytest.raises(Trap, match='image'):
        u._image()


@pytest.mark.parametrize('pin', (False, (), [], [None, None], (None,), (None, None, None),
    (None, None), ('image', b'bytes')))
def test_malformed_retained_pin_fails_closed(monkeypatch, pin):
    u, _ = controller(monkeypatch)
    u.firmware = pin
    with pytest.raises(Trap, match='image ownership changed'):
        u._image()


def test_spoofed_sha_property_cannot_authorize_other_actual_bytes(monkeypatch):
    u, _ = controller(monkeypatch)
    data = b'other actual immutable bytes'
    u.machine.firmware = FirmwareImage(data, data, 0, 0, 'raw')
    monkeypatch.setattr(FirmwareImage, 'sha256', property(lambda _: uart_module.IMAGE_SHA256))
    with pytest.raises(Trap, match='original image bytes'):
        u._image()
    assert u.firmware is None


@pytest.mark.parametrize('valid_bytes', (False, True))
def test_coherently_forged_public_tuple_is_not_cryptographic_authorization(monkeypatch, valid_bytes):
    u, image = controller(monkeypatch)
    if not valid_bytes:
        data = b'other coherent image and public tuple'
        image = FirmwareImage(data, data, 0, 0, 'raw')
        u.machine.firmware = image
    u.firmware = (image, image.data)
    with pytest.raises(Trap, match='image ownership changed'):
        u._image()
    assert u not in uart_module._IMAGE_PINS


def test_replaced_public_tuple_and_lost_host_pin_cannot_reuse_authorization(monkeypatch):
    u, image = controller(monkeypatch)
    u._image()
    trusted = u.firmware
    u.firmware = (image, image.data)
    assert u.firmware is not trusted
    with pytest.raises(Trap, match='image ownership changed'):
        u._image()
    u.firmware = trusted
    uart_module._IMAGE_PINS.pop(u)
    with pytest.raises(Trap, match='image ownership changed'):
        u._image()


def test_fresh_or_restored_controller_rehashes_even_the_same_immutable_image(monkeypatch):
    u, image = controller(monkeypatch)
    calls = []
    monkeypatch.setattr(uart_module, 'sha256', lambda data: calls.append(data) or sha256(data))
    u._image()
    restored = UartChannels(u.machine)
    assert restored.firmware is None and restored not in uart_module._IMAGE_PINS
    restored._image()
    assert calls == [image.data, image.data]
    assert restored.firmware is not u.firmware


@pytest.mark.parametrize('changed', ('mutable', 'bytes-subclass', 'raw-alias', 'fake'))
def test_unpinned_noncanonical_backing_never_reaches_hash_or_pin(monkeypatch, changed):
    u, image = controller(monkeypatch)
    if changed == 'mutable':
        object.__setattr__(image, 'data', bytearray(image.data))
    elif changed == 'bytes-subclass':
        class ForeignBytes(bytes):
            pass
        data = ForeignBytes(image.data)
        object.__setattr__(image, 'data', data)
        object.__setattr__(image, 'file_data', data)
    elif changed == 'raw-alias':
        object.__setattr__(image, 'file_data', bytes(bytearray(image.data)))
    else:
        u.machine.firmware = SimpleNamespace(data=image.data, file_data=image.data,
                                             sha256=uart_module.IMAGE_SHA256)
    monkeypatch.setattr(uart_module, 'sha256', lambda _: pytest.fail('foreign image reached hashing'))
    with pytest.raises(Trap, match='supported immutable original image'):
        u._image()
    assert u.firmware is None
