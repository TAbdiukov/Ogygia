"""Portable storage is data, with device settings and no emulator-build lock."""
from hashlib import sha256
import json
import os
from types import SimpleNamespace
import zipfile

import pytest

from phoneemu import nvram
from w5200.config import load_config


def machine_at(tmp_path, device='lg-w5200'):
    firmware = tmp_path / 'external.bin'
    firmware.write_bytes(b'external firmware, never copied into the archive')
    config = load_config()
    config['nvram'].update(path=str(tmp_path / 'local.nv'), size=32, sector_size=16)
    config['battery']['full'] = False
    machine = SimpleNamespace(model_id=device, config=config,
        firmware=SimpleNamespace(path=firmware, sha256=sha256(firmware.read_bytes()).hexdigest()),
        flash=SimpleNamespace(path=tmp_path / 'local.nv', read_only=False,
                              size=32, data=bytearray(b'\xff' * 32)))
    if device == 'alcatel-ot715':
        from ot715.profile import OT715Profile
        machine.profile = OT715Profile(reset_cause=2)
        machine.flash.base = 0x03A00000
        machine.flash._baseline = b'original external firmware bytes'
        machine.flash.size = len(machine.flash._baseline)
        machine.flash.data = bytearray(machine.flash._baseline)
    elif device == 'alcatel-ot756':
        from ot756.profile import OT756Profile
        from ot756.flash import BANK_SIZE,NorFlash
        from types import MethodType
        machine.profile = OT756Profile(virtual_full_battery=False)
        machine.flash._baseline = b'\xaa' * BANK_SIZE
        machine.flash.sectors = {}
        machine.flash.valid_sector=MethodType(NorFlash.valid_sector,machine.flash)
        machine.flash.validate_array_bytes=MethodType(NorFlash.validate_array_bytes,machine.flash)
    return machine


def rewrite(path, edit_manifest=None, payload=None):
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        original = archive.read('nvram.bin')
    if edit_manifest:
        edit_manifest(manifest)
    if payload is not None:
        manifest['storage']['payload_sha256'] = sha256(payload).hexdigest()
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('manifest.json', json.dumps(manifest))
        archive.writestr('nvram.bin', original if payload is None else payload)


@pytest.mark.parametrize('device', ['lg-w5200', 'alcatel-ot715', 'alcatel-ot756'])
def test_round_trip_committed_memory_and_custom_device_config(tmp_path, device):
    machine = machine_at(tmp_path, device)
    if device == 'alcatel-ot756':
        from ot756.flash import SECTOR_SIZE
        machine.flash.sectors[1] = b'\x55' * SECTOR_SIZE
    else:
        machine.flash.data[4:8] = b'DATA'
    path = tmp_path / 'portable.ppnv'
    assert nvram.export_nvram(machine, path) == path.resolve()
    assert not machine.flash.path.exists()  # Export sees live committed data.
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert 'build' not in manifest
        assert 'path' not in manifest['config'].get('nvram', {})
        assert 'scale' not in manifest['config']
        if device == 'alcatel-ot715':
            assert archive.read('nvram.bin') == nvram._HEADER.pack(4, 4) + b'DATA'
    # A different producer label has no effect on storage compatibility.
    rewrite(path, lambda m: m.update(producer={'version': 'future-build'}))
    if device == 'lg-w5200':
        machine.config['battery']['full'] = True
        machine.config['display']['scale'] = 2
    bundle = nvram.read_nvram(machine, path)
    assert bundle.device_id == device
    if device == 'alcatel-ot756':
        assert bundle.data[SECTOR_SIZE:2 * SECTOR_SIZE] == b'\x55' * SECTOR_SIZE
        assert bundle.config['virtual_full_battery'] is False
    else:
        assert bundle.data == bytes(machine.flash.data)
    if device == 'lg-w5200':
        assert bundle.config['battery']['full'] is False
        assert bundle.config['display']['scale'] == 2
        assert bundle.config['nvram']['path'] == str(machine.flash.path)
    if device == 'alcatel-ot715':
        assert bundle.config['reset_cause'] == 2
        assert bundle.config['scale'] == machine.profile.scale


@pytest.mark.parametrize('field,value,message', [
    ('device_id', 'other-device', 'different device'),
    ('firmware_sha256', 'bad', 'external firmware'),
    ('version', True, 'format'),
    ('config', {'nvram': {'path': 'elsewhere.nv'}}, 'local configuration'),
    ('config', {'battery': {'full': 'yes'}}, 'must be bool'),
])
def test_invalid_metadata_never_changes_live_or_local_storage(tmp_path, field, value, message):
    machine = machine_at(tmp_path)
    machine.flash.path.write_bytes(b'LOCAL')
    original = bytes(machine.flash.data)
    path = tmp_path / 'portable.ppnv'
    nvram.export_nvram(machine, path)
    rewrite(path, lambda m: m.update({field: value}))
    with pytest.raises(ValueError, match=message):
        nvram.read_nvram(machine, path)
    assert bytes(machine.flash.data) == original
    assert machine.flash.path.read_bytes() == b'LOCAL'


def test_corrupt_payload_is_detected(tmp_path):
    machine = machine_at(tmp_path)
    path = tmp_path / 'portable.ppnv'
    nvram.export_nvram(machine, path)
    rewrite(path, lambda m: m['storage'].update(payload_sha256='bad'))
    with pytest.raises(ValueError, match='integrity'):
        nvram.read_nvram(machine, path)


@pytest.mark.parametrize('payload', [b'bad', nvram._HEADER.pack(0, 0),
    nvram._HEADER.pack(32, 1) + b'x', nvram._HEADER.pack(0, 2) + b'x',
    nvram._HEADER.pack(3, 2) + b'ab' + nvram._HEADER.pack(4, 1) + b'c'])
def test_invalid_delta_runs_are_rejected(tmp_path, payload):
    machine = machine_at(tmp_path, 'alcatel-ot715')
    path = tmp_path / 'portable.ppnv'
    nvram.export_nvram(machine, path)
    rewrite(path, payload=payload)
    with pytest.raises(ValueError, match='delta'):
        nvram.read_nvram(machine, path)


def test_ot756_protected_code_cannot_be_imported(tmp_path):
    from ot756.flash import SECTOR_COUNT, SECTOR_SIZE
    machine = machine_at(tmp_path, 'alcatel-ot756')
    path = tmp_path / 'portable.ppnv'
    nvram.export_nvram(machine, path)
    rewrite(path, payload=nvram._HEADER.pack(SECTOR_COUNT * SECTOR_SIZE, 1) + b'x')
    with pytest.raises(ValueError, match='protected'):
        nvram.read_nvram(machine, path)


def test_lg_custom_storage_geometry_is_part_of_the_archive(tmp_path):
    machine = machine_at(tmp_path)
    path = tmp_path / 'portable.ppnv'
    nvram.export_nvram(machine, path)
    machine.config['nvram'].update(size=64, sector_size=32)
    bundle = nvram.read_nvram(machine, path)
    assert bundle.config['nvram']['size'] == len(bundle.data) == 32
    assert bundle.config['nvram']['sector_size'] == 16


def test_read_only_allows_export_but_refuses_local_mutations(tmp_path):
    machine = machine_at(tmp_path)
    machine.flash.read_only = True
    nvram.export_nvram(machine, tmp_path / 'portable.ppnv')
    with pytest.raises(ValueError, match='read-only'):
        nvram.local_nvram_target(machine)


@pytest.mark.parametrize('source', ['firmware', 'nvram', 'config', 'hardlink'])
def test_export_protects_inputs_and_local_backing(tmp_path, source):
    machine = machine_at(tmp_path)
    config = tmp_path / 'config.json'
    config.write_text('{}')
    machine.flash.path.write_bytes(b'local')
    path = {'firmware': machine.firmware.path, 'nvram': machine.flash.path,
            'config': config}.get(source, tmp_path / 'alias.ppnv')
    if source == 'hardlink':
        os.link(machine.firmware.path, path)
    original = path.read_bytes()
    with pytest.raises(ValueError, match='protected'):
        nvram.export_nvram(machine, path, protected_inputs=(config,))
    assert path.read_bytes() == original


def test_failed_export_keeps_previous_archive_and_cleans_temporary_file(tmp_path, monkeypatch):
    machine = machine_at(tmp_path)
    path = tmp_path / 'portable.ppnv'
    path.write_bytes(b'previous archive')
    def fail(*args):
        raise OSError('disk failure')
    monkeypatch.setattr(nvram.os, 'replace', fail)
    with pytest.raises(OSError, match='disk failure'):
        nvram.export_nvram(machine, path)
    assert path.read_bytes() == b'previous archive'
    assert not list(tmp_path.glob('portable.ppnv.*.tmp'))


def test_duplicate_entries_or_non_archive_are_rejected(tmp_path):
    machine = machine_at(tmp_path)
    path = tmp_path / 'portable.ppnv'
    path.write_bytes(b'not an archive')
    with pytest.raises(ValueError, match='Invalid NVRAM archive'):
        nvram.read_nvram(machine, path)
    nvram.export_nvram(machine, path)
    with zipfile.ZipFile(path, 'a') as archive, pytest.warns(UserWarning):
        archive.writestr('nvram.bin', b'')
    with pytest.raises(ValueError, match='entries'):
        nvram.read_nvram(machine, path)
