"""OT-311 raw and 7z identity, independent of filename."""
import os
from pathlib import Path

import pytest

from ot311.firmware import ARCHIVE_SHA256, IMAGE_SHA256, is_ot311, load_image_bytes
from phoneemu.device_definition import get_device_definition, select_firmware_device


def _firmware():
    for variable in ('OT311_FIRMWARE', 'OT311_ARCHIVE'):
        value = os.environ.get(variable)
        if value:
            return Path(value)
    pytest.skip('Set OT311_FIRMWARE or OT311_ARCHIVE to the external OT-311 image')


def test_definition_omits_invented_media_and_selects_the_shared_palette():
    contract = get_device_definition('alcatel-ot311')
    assert contract.media_extensions == ()
    assert contract.host_defaults['screen_palette'] == 'ot311'
    assert contract.snapshot()['cpu']['backend'] == 'TI925T'
    assert contract.snapshot()['firmware']['compatibility_sha256'] == IMAGE_SHA256


def test_raw_and_archive_inputs_share_the_runtime_image():
    path = _firmware()
    data, identity = load_image_bytes(path)
    assert identity['image_sha256'] == IMAGE_SHA256
    assert is_ot311(path)
    selected, detected = select_firmware_device(path)
    assert selected == 'alcatel-ot311' and detected
    if path.suffix.lower() == '.7z':
        assert identity['source_sha256'] == ARCHIVE_SHA256
        assert identity['container'] == '7z'
    else:
        assert identity['container'] == 'raw'
        assert identity['source_sha256'] == IMAGE_SHA256
    assert data[:4] == bytes.fromhex('18f09fe5')


def test_unrelated_file_is_not_claimed(tmp_path):
    other = tmp_path / 'noise.bin'
    other.write_bytes(b'\x00' * 4096)
    assert not is_ot311(other)
