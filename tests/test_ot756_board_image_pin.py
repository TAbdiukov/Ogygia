"""Storage-guard image authorization on pure host objects, no guest fixtures."""
from hashlib import sha256
from types import SimpleNamespace

import pytest

import ot756.board as board_module
from ot756.board import Board
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage


def board(monkeypatch):
    data = b'isolated immutable board image fixture'
    monkeypatch.setattr(board_module, 'IMAGE_SHA256', sha256(data).hexdigest())
    image = FirmwareImage(data, data, 0, 0, 'raw')
    owner = Board.__new__(Board)
    owner.machine = SimpleNamespace(firmware=image, context=lambda: {'fixture': 'no guest access'},
                                    pending=None, device_transaction=None)
    owner.configuration = {}
    return owner, image


def guard(owner, **kwargs):
    return owner._storage_guard(0x06000010, 2, **kwargs)


def reference(owner, address, width, *, write=False, value=None):
    """The preceding implementation, including short-circuit/error ordering."""
    context = owner.machine.context()
    firmware = getattr(owner.machine, 'firmware', None)
    if (type(address) is not int or type(width) is not int or width != 2
            or write and (type(value) is not int or not 0 <= value <= 0xFFFF)
            or firmware is None or firmware.sha256 != board_module.IMAGE_SHA256):
        raise Trap(f'OT756 configuration storage {address:#010x} width={width} '
                   f'value={value!r}; {context}')
    lease = getattr(owner.machine, 'device_transaction', None)
    if (getattr(owner.machine, 'pending', None) is not None or
            lease is not None and (not write or type(lease) is not tuple
                or len(lease) != 3 or lease[0] is not owner
                or type(lease[1]) is not int or type(lease[2]) is not int
                or lease[1:] != (address, address+width))):
        raise Trap(f'OT756 configuration storage conflicting transaction; {context}')
    if type(owner.configuration) is not dict:
        raise Trap(f'OT756 configuration storage invalid backing; {context}')


def outcome(call):
    try:
        return ('return', call())
    except Exception as error:
        return (type(error).__name__, str(error))


def test_actual_canonical_bytes_hash_once_without_trusting_sha_metadata(monkeypatch):
    owner, image = board(monkeypatch)
    calls = []
    monkeypatch.setattr(board_module, 'sha256', lambda data: calls.append(data) or sha256(data))
    monkeypatch.setattr(FirmwareImage, 'sha256', property(
        lambda _: pytest.fail('canonical owner must use actual bytes, not hash metadata')))
    before = dict(vars(owner)), dict(owner.configuration)
    for _ in range(101):
        guard(owner, write=True, value=4)
    assert calls == [image.file_data]
    assert (vars(owner), owner.configuration) == before
    assert board_module._STORAGE_IMAGE_PINS[owner] == (image, image.data, image.file_data)


@pytest.mark.parametrize('changed', ('image', 'data', 'raw', 'mutable-data', 'mutable-raw', 'fake'))
def test_successful_authorization_cannot_adopt_replacement_backing(monkeypatch, changed):
    owner, image = board(monkeypatch)
    guard(owner)
    if changed == 'image':
        owner.machine.firmware = FirmwareImage(image.data, image.data, 0, 0, 'raw')
    elif changed == 'data':
        data = bytes(bytearray(image.data))
        assert data is not image.data
        object.__setattr__(image, 'data', data)
        object.__setattr__(image, 'file_data', data)
    elif changed == 'raw':
        object.__setattr__(image, 'file_data', bytes(bytearray(image.data)))
    elif changed == 'mutable-data':
        object.__setattr__(image, 'data', bytearray(image.data))
    elif changed == 'mutable-raw':
        object.__setattr__(image, 'file_data', bytearray(image.file_data))
    else:
        owner.machine.firmware = SimpleNamespace(data=image.data, file_data=image.file_data,
                                                 sha256=board_module.IMAGE_SHA256)
    with pytest.raises(Trap, match='configuration storage'):
        guard(owner)


@pytest.mark.parametrize('changed', ('mutable-data', 'mutable-raw', 'raw-alias', 'bytes-subclass'))
def test_noncanonical_firmwareimage_backing_cannot_establish_authority(monkeypatch, changed):
    owner, image = board(monkeypatch)
    if changed == 'mutable-data':
        object.__setattr__(image, 'data', bytearray(image.data))
    elif changed == 'mutable-raw':
        object.__setattr__(image, 'file_data', bytearray(image.file_data))
    elif changed == 'raw-alias':
        object.__setattr__(image, 'file_data', bytes(bytearray(image.file_data)))
    else:
        class ForeignBytes(bytes):
            pass
        data = ForeignBytes(image.data)
        object.__setattr__(image, 'data', data)
        object.__setattr__(image, 'file_data', data)
    monkeypatch.setattr(board_module, 'sha256', lambda _: pytest.fail('noncanonical backing reached hashing'))
    with pytest.raises(Trap, match='configuration storage'):
        guard(owner)
    assert owner not in board_module._STORAGE_IMAGE_PINS


def test_forged_public_cache_and_spoofed_sha_property_do_not_authorize_actual_bytes(monkeypatch):
    owner, _ = board(monkeypatch)
    data = b'other coherent image with forged public cache'
    image = owner.machine.firmware = FirmwareImage(data, data, 0, 0, 'raw')
    owner.firmware = (image, data)
    owner._storage_image_pin = (image, data, data)
    monkeypatch.setattr(FirmwareImage, 'sha256', property(lambda _: board_module.IMAGE_SHA256))
    with pytest.raises(Trap, match='configuration storage'):
        guard(owner)
    assert owner not in board_module._STORAGE_IMAGE_PINS


def test_new_board_rehashes_same_immutable_image_and_archived_shape_is_unchanged(monkeypatch):
    owner, image = board(monkeypatch)
    calls = []
    monkeypatch.setattr(board_module, 'sha256', lambda data: calls.append(data) or sha256(data))
    guard(owner)
    restored = Board.__new__(Board)
    restored.machine, restored.configuration = owner.machine, {}
    guard(restored)
    assert calls == [image.data, image.data]
    assert set(vars(owner)) == set(vars(restored)) == {'machine', 'configuration'}


@pytest.mark.parametrize('changed', ('pending', 'foreign-lease', 'read-lease', 'bad-lease-end',
    'bad-lease-start', 'non-tuple-lease', 'foreign-configuration', 'valid-store-lease'))
def test_image_pin_never_bypasses_live_transaction_or_backing_checks(monkeypatch, changed):
    owner, _ = board(monkeypatch)
    guard(owner)
    write = True
    if changed == 'pending':
        owner.machine.pending = ('trap', 'fixture')
    elif changed == 'foreign-lease':
        owner.machine.device_transaction = (object(), 0x06000010, 0x06000012)
    elif changed == 'read-lease':
        owner.machine.device_transaction = (owner, 0x06000010, 0x06000012)
        write = False
    elif changed == 'bad-lease-end':
        owner.machine.device_transaction = (owner, 0x06000010, 0x06000014)
    elif changed == 'bad-lease-start':
        owner.machine.device_transaction = (owner, True, 0x06000012)
    elif changed == 'non-tuple-lease':
        owner.machine.device_transaction = [owner, 0x06000010, 0x06000012]
    elif changed == 'foreign-configuration':
        owner.configuration = []
    else:
        owner.machine.device_transaction = (owner, 0x06000010, 0x06000012)
    assert outcome(lambda: owner._storage_guard(0x06000010, 2, write=write, value=4)) == outcome(
        lambda: reference(owner, 0x06000010, 2, write=write, value=4))


@pytest.mark.parametrize('address,width,write,value', ((True, 2, False, None),
    (0x06000010, True, False, None), (0x06000010, 1, False, None),
    (0x06000010, 4, True, 4), (0x06000010, 2, True, True),
    (0x06000010, 2, True, -1), (0x06000010, 2, True, 0x10000)))
def test_invalid_bus_inputs_keep_original_failure_before_any_hash_callback(
        monkeypatch, address, width, write, value):
    owner, _ = board(monkeypatch)
    class ForeignImage:
        @property
        def sha256(self):
            pytest.fail('invalid bus input evaluated later image callback')
    owner.machine.firmware = ForeignImage()
    assert outcome(lambda: owner._storage_guard(address, width, write=write, value=value)) == outcome(
        lambda: reference(owner, address, width, write=write, value=value))


def test_unpinned_foreign_test_owner_retains_every_original_sha_callback(monkeypatch):
    owner, _ = board(monkeypatch)
    calls = []
    class ForeignImage:
        @property
        def sha256(self):
            calls.append('sha256')
            return board_module.IMAGE_SHA256
    owner.machine.firmware = ForeignImage()
    for _ in range(3):
        guard(owner)
    assert calls == ['sha256']*3 and owner not in board_module._STORAGE_IMAGE_PINS
    owner.machine.firmware = None
    assert outcome(lambda: guard(owner)) == outcome(lambda: reference(owner, 0x06000010, 2))
