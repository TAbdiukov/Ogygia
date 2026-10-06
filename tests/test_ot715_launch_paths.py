"""Accumulated captures must not repeat protected-path resolution or lose guards."""
import os
from pathlib import Path

import pytest

from ot715.cli import _validate_paths


@pytest.mark.parametrize('role', ['firmware', 'nvram', 'profile', 'host'])
@pytest.mark.parametrize('capture', ['main-000001.raw', 'main-9999999.png'])
def test_historical_capture_hard_link_protects_every_input(tmp_path, role, capture):
    output = tmp_path / 'output'
    output.mkdir()
    protected = tmp_path / 'protected'
    protected.write_bytes(b'keep unchanged')
    os.link(protected, output / capture)
    firmware = protected if role == 'firmware' else tmp_path / 'firmware.dat'
    nvram = protected if role == 'nvram' else tmp_path / 'phone.nv'
    profile = protected if role == 'profile' else None
    host = protected if role == 'host' else None
    with pytest.raises(ValueError, match='conflicts with generated output'):
        _validate_paths(firmware, nvram, output, profile, host)
    assert protected.read_bytes() == b'keep unchanged'


def symlink(link, target, *, directory=False):
    try:
        link.symlink_to(target, target_is_directory=directory)
    except OSError as error:
        pytest.skip(f'Host cannot create symlinks: {error}')


def test_dangling_capture_symlink_protects_not_yet_created_nvram(tmp_path):
    output = tmp_path / 'output'
    output.mkdir()
    nvram = tmp_path / 'new-phone.nv'
    symlink(output / 'main-000001.png', nvram)
    with pytest.raises(ValueError, match='NVRAM state conflicts with generated output'):
        _validate_paths(tmp_path / 'firmware.dat', nvram, output)
    assert not nvram.exists()


def test_output_directory_symlink_retains_capture_alias_guard(tmp_path):
    real = tmp_path / 'real'
    real.mkdir()
    output = tmp_path / 'output'
    symlink(output, real, directory=True)
    protected = tmp_path / 'firmware.dat'
    protected.write_bytes(b'keep unchanged')
    os.link(protected, real / 'main-000002.raw')
    with pytest.raises(ValueError, match='firmware input conflicts with generated output'):
        _validate_paths(protected, tmp_path / 'phone.nv', output)
    assert protected.read_bytes() == b'keep unchanged'


@pytest.mark.parametrize('count', [0, 500])
def test_protected_path_resolution_is_independent_of_capture_count(tmp_path, monkeypatch, count):
    output = tmp_path / 'output'
    output.mkdir()
    firmware = tmp_path / 'firmware.dat'
    firmware.write_bytes(b'original image')
    nvram = tmp_path / 'phone.nv'
    nvram.write_bytes(b'phone state')
    for number in range(1, count + 1):
        (output / f'main-{number:06d}.raw').write_bytes(b'capture')
    original = Path.resolve
    resolved = []

    def observe(path, *args, **kwargs):
        resolved.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'resolve', observe)
    _validate_paths(firmware, nvram, output)
    assert resolved.count(firmware) == resolved.count(nvram) == resolved.count(output) == 1
    assert len(resolved) == 13  # Two protected paths, parent and ten fixed outputs.
    assert firmware.read_bytes() == b'original image' and nvram.read_bytes() == b'phone state'


def test_ordinary_inputs_inside_output_are_retained(tmp_path):
    firmware, nvram = tmp_path / 'phone.dat', tmp_path / 'phone.nv'
    firmware.write_bytes(b'original image')
    nvram.write_bytes(b'phone state')
    _validate_paths(firmware, nvram, tmp_path)
    assert firmware.read_bytes() == b'original image' and nvram.read_bytes() == b'phone state'
