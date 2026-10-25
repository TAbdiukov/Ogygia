"""Portable storage applies at a native reset and keeps the local destination."""
from dataclasses import replace
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from phoneemu.nvram import export_nvram, read_nvram


def raw_storage(machine):
    flash = machine.flash
    if hasattr(flash, 'data'):
        return bytes(flash.data)
    from ot756.flash import SECTOR_SIZE
    data = bytearray(flash._baseline)
    for index, sector in flash.sectors.items():
        data[index * SECTOR_SIZE:(index + 1) * SECTOR_SIZE] = sector
    return bytes(data)


def set_storage(machine, marker):
    flash = machine.flash
    if hasattr(flash, 'data'):
        flash.data[0x200:0x208] = marker
        flash.dirty = True
        flash.save()
    else:
        from ot756.flash import SECTOR_SIZE
        sector = bytearray(flash.sectors.get(0, flash._baseline[:SECTOR_SIZE]))
        sector[0x200:0x208] = marker
        flash.sectors[0] = bytes(sector)
        flash._persist(flash.sectors)


@pytest.fixture(params=['lg-w5200', 'alcatel-ot715', 'alcatel-ot756'])
def phone(request, tmp_path):
    device = request.param
    variable = {'lg-w5200': 'W5200_FIRMWARE', 'alcatel-ot715': 'OT715_FIRMWARE',
                'alcatel-ot756': 'OT756_FIRMWARE'}[device]
    firmware = os.environ.get(variable)
    if not firmware:
        pytest.skip(f'Set {variable} to the external original image')
    assert Path(firmware).is_file()
    path = tmp_path / 'local.nv'
    runtime = None
    if device == 'lg-w5200':
        from w5200.config import load_config
        from w5200.session import RuntimeSession
        config = load_config()
        config['nvram'].update(path=str(path), fresh=True)
        config['audio']['playback'] = False
        runtime = RuntimeSession(firmware, config, tmp_path / 'output')
        machine = runtime.machine
    elif device == 'alcatel-ot715':
        from ot715.machine import OT715Machine
        from ot715.profile import OT715Profile
        machine = OT715Machine(firmware, output_dir=tmp_path / 'output', nvram=path,
            fresh_nvram=True, native_hooks='python',
            profile=OT715Profile(auto_power_on=False), audio_config={'playback': False})
    else:
        from ot756.machine import OT756Machine
        machine = OT756Machine(firmware, output=tmp_path / 'output', nvram=path, fresh=True)
    harness = SimpleNamespace(machine=machine, path=path, runtime=runtime, device=device,
                              reset_pc=machine.cpu.reg(15))

    def restart(bundle=None):
        if runtime is not None:
            action = 'delete_nvram_requested' if bundle is None else 'import_nvram_requested'
            if not runtime.restart(action, nvram_bundle=bundle):
                raise ValueError('LG NVRAM restart refused')
            harness.machine = runtime.machine
        else:
            if device == 'alcatel-ot715':
                from ot715.session import restart_with_nvram
            else:
                from ot756.session import restart_with_nvram
            harness.machine = restart_with_nvram(harness.machine, bundle)
        return harness.machine

    harness.restart = restart
    try:
        yield harness
    finally:
        if runtime is not None:
            runtime.close('portable_nvram_test_complete')
        elif device == 'alcatel-ot715':
            from ot715.state import dispose
            dispose(harness.machine)


def test_import_restores_packaged_bytes_custom_config_and_local_destination(phone, tmp_path):
    machine = phone.machine
    if phone.device == 'lg-w5200':
        original_quantum = machine.config['scheduler']['quantum']
        machine.config['scheduler']['quantum'] = original_quantum + 7
    else:
        original_quantum = machine.profile.quantum
        machine.profile = replace(machine.profile, quantum=original_quantum + 7)
    set_storage(machine, b'PACKAGED')
    expected = raw_storage(machine)
    bundle_path = tmp_path / 'portable.ppnv'
    export_nvram(machine, bundle_path)
    set_storage(machine, b'CURRENT!')
    if phone.device == 'lg-w5200':
        machine.config['scheduler']['quantum'] = original_quantum
    else:
        machine.profile = replace(machine.profile, quantum=original_quantum)
    bundle = read_nvram(machine, bundle_path)
    current = phone.restart(bundle)
    assert current is not machine and current.cpu.reg(15) == phone.reset_pc
    assert current.flash.path == phone.path
    assert raw_storage(current) == expected
    assert phone.path.is_file()  # Import is durable before the first guest instruction.
    quantum = (current.config['scheduler']['quantum'] if phone.device == 'lg-w5200'
               else current.profile.quantum)
    assert quantum == original_quantum + 7
    flash = current.flash
    if phone.device == 'lg-w5200':
        assert phone.path.read_bytes() == expected
    elif phone.device == 'alcatel-ot715':
        from ot715.flash import NorFlash
        saved = NorFlash(flash.base, flash.size, initial=flash._baseline, path=phone.path,
                         sector_sizes=flash.sector_sizes, sector_regions=flash.sector_regions,
                         writable_ranges=flash.writable_ranges)
        assert bytes(saved.data) == expected
    else:
        from ot756.flash import NorFlash
        saved = NorFlash(current.firmware.data, path=phone.path,
                         factory_overlay=flash._factory_overlay)
        assert raw_storage(SimpleNamespace(flash=saved)) == expected


def test_reset_discards_only_local_nvram_and_starts_original_reset(phone, tmp_path):
    old = phone.machine
    set_storage(old, b'OLD DATA')
    adjacent = tmp_path / 'other.nv'
    adjacent.write_bytes(b'UNRELATED')
    baseline = (b'\xff' * old.flash.size if phone.device == 'lg-w5200'
                else old.flash._baseline)
    current = phone.restart()
    assert current is not old and current.cpu.reg(15) == phone.reset_pc
    assert raw_storage(current) == baseline
    assert not phone.path.exists()
    assert adjacent.read_bytes() == b'UNRELATED'
    assert Path(current.firmware.path).is_file()
    result = (current.run(1) if phone.device == 'lg-w5200' else current.run(1, quantum=2))
    assert result == 'budget_exhausted'
    assert current.cpu.reg(15) != phone.reset_pc


def test_failed_import_persistence_preserves_live_phone_and_previous_local_data(phone, tmp_path,
                                                                               monkeypatch):
    old = phone.machine
    set_storage(old, b'PACKAGED')
    path = tmp_path / 'portable.ppnv'
    export_nvram(old, path)
    bundle = read_nvram(old, path)
    set_storage(old, b'CURRENT!')
    expected, backing = raw_storage(old), phone.path.read_bytes()
    method = '_persist' if phone.device == 'alcatel-ot756' else 'save'
    original = getattr(type(old.flash), method)

    def refuse(*args, **kwargs):
        raise OSError('simulated storage failure')

    monkeypatch.setattr(type(old.flash), method, refuse)
    with pytest.raises((ValueError, OSError)):
        phone.restart(bundle)
    assert phone.machine is old
    assert raw_storage(old) == expected and phone.path.read_bytes() == backing
    assert old.cpu.reg(15) == phone.reset_pc
    if phone.device == 'alcatel-ot715':
        assert not old.host_audio.closed
        assert old.poll_reads._wait_gate.hook is not None
    monkeypatch.setattr(type(old.flash), method, original)


def test_read_only_storage_refuses_import_and_reset(phone, tmp_path):
    old = phone.machine
    set_storage(old, b'PACKAGED')
    path = tmp_path / 'portable.ppnv'
    export_nvram(old, path)
    bundle = read_nvram(old, path)
    expected = phone.path.read_bytes()
    old.flash.read_only = True
    for value in (bundle, None):
        with pytest.raises(ValueError):
            phone.restart(value)
        assert phone.machine is old and phone.path.read_bytes() == expected


def test_lg_import_replaces_existing_file_when_packaged_geometry_differs(tmp_path):
    from w5200.config import load_config
    from w5200.session import RuntimeSession
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to the external original image')
    config = load_config()
    config['audio']['playback'] = False
    config['nvram'].update(path=str(tmp_path / 'source.nv'), fresh=True)
    config['nvram']['size'] //= 2
    source = RuntimeSession(firmware, config, tmp_path / 'source')
    path = tmp_path / 'custom.ppnv'
    try:
        set_storage(source.machine, b'CUSTOM!!')
        expected = raw_storage(source.machine)
        export_nvram(source.machine, path)
    finally:
        source.close('portable_nvram_geometry_source')
    config = load_config()
    config['audio']['playback'] = False
    target = tmp_path / 'local.nv'
    config['nvram'].update(path=str(target), fresh=True)
    runtime = RuntimeSession(firmware, config, tmp_path / 'target')
    try:
        runtime.machine.flash.save()
        assert target.stat().st_size != len(expected)
        bundle = read_nvram(runtime.machine, path)
        assert runtime.restart('import_nvram_requested', nvram_bundle=bundle)
        assert runtime.machine.flash.size == len(expected)
        assert raw_storage(runtime.machine) == target.read_bytes() == expected
        assert runtime.machine.flash.path == target
    finally:
        runtime.close('portable_nvram_geometry_target')
