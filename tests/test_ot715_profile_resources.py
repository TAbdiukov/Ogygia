import json
from pathlib import Path

import pytest

from ot715.profile import OT715Profile, load_profile
from ot715.resources import inspect_directory, ROOT, FLASH_BASE
from ot715.devices import Devices


def test_supplied_profile_matches_defaults():
    profile = Path(__file__).resolve().parents[1] / 'profiles' / 'alcatel-ot715.json'
    assert load_profile(profile) == OT715Profile()
    assert load_profile(profile).flash_writable_ranges is None
    assert load_profile(profile).flash_sector_size is None
    assert load_profile(profile).factory_resource_fallback is True
    assert load_profile(profile).nor_deadline_clock is False


@pytest.mark.parametrize('enabled', [False, True])
def test_profile_honors_explicit_factory_resource_setting(tmp_path, enabled):
    path = tmp_path / 'profile.json'
    path.write_text(json.dumps({'machine': 'alcatel-ot715',
                               'factory_resource_fallback': enabled}), encoding='utf8')
    assert load_profile(path).factory_resource_fallback is enabled


@pytest.mark.parametrize('enabled', [False, True])
def test_profile_nor_deadline_clock_is_an_explicit_experiment(tmp_path, enabled):
    path = tmp_path / 'profile.json'
    path.write_text(json.dumps({'nor_deadline_clock': enabled}), encoding='utf8')
    assert load_profile(path).nor_deadline_clock is enabled


@pytest.mark.parametrize('value', [None, 0, 1, 'true', 'false'])
def test_profile_rejects_nonboolean_nor_deadline_selection(value):
    with pytest.raises(ValueError, match='nor_deadline_clock.*boolean'):
        OT715Profile(nor_deadline_clock=value)


@pytest.mark.parametrize('enabled', [False, True])
def test_cyberpoint_is_an_explicit_model_profile_option(tmp_path, enabled):
    path = tmp_path / 'profile.json'
    path.write_text(json.dumps({'enable_cyberpoint': enabled}), encoding='utf8')
    assert load_profile(path).enable_cyberpoint is enabled
    assert not OT715Profile().enable_cyberpoint


@pytest.mark.parametrize('value', [None, 0, 1, 'true', 'false'])
def test_cyberpoint_profile_rejects_nonboolean_values(value):
    with pytest.raises(ValueError, match='enable_cyberpoint.*boolean'):
        OT715Profile(enable_cyberpoint=value)


@pytest.mark.parametrize('ranges,expected', [(None, None), ([], ()),
    ([[0x03A00000, 0x03AF0000]], ((0x03A00000, 0x03AF0000),))])
def test_storage_policy_distinguishes_automatic_from_explicit_protection(tmp_path, ranges, expected):
    path = tmp_path / 'profile.json'
    path.write_text(json.dumps({'flash_writable_ranges': ranges}), encoding='utf8')
    assert load_profile(path).flash_writable_ranges == expected


@pytest.mark.parametrize('field,value', [('quantum', 0), ('ticks_per_quantum', False),
    ('frame_interval', -1), ('scale', 13), ('reset_cause', 65536),
    ('cold_memory_flags', -1), ('clock_control_reset', 65536), ('flash_sector_size', 5000),
    ('flash_writable_ranges', [[0, 0x10000]]), ('factory_resource_fallback', 1)])
def test_invalid_profile_fails_explicitly(field, value):
    with pytest.raises(ValueError):
        OT715Profile(**{field: value})


def test_profile_rejects_lg_fields(tmp_path):
    path = tmp_path / 'profile.json'
    path.write_text(json.dumps({'sim': {'inserted': True}}))
    with pytest.raises(ValueError):
        load_profile(path)


def test_resource_directory_reports_erased_record_without_repair():
    data = bytearray(b'\xff' * 0x200000)
    offset = ROOT - FLASH_BASE
    target = ROOT + 0x40
    data[offset:offset+8] = target.to_bytes(4, 'little') + b'\x70\x00\x00\x10'
    before = bytes(data)
    report = inspect_directory(data)
    assert report['reason'] == 'erased linked record'
    assert report['stop_address'] == target
    assert report['missing_boot_tags'] == [0x10, 0x11, 0x12, 0x13, 0x17, 0x1A, 0x14, 0x19]
    assert bytes(data) == before


def test_shadow_bytes_override_only_corresponding_established_reset_bytes():
    class Machine:
        def context(self):
            return dict(pc=0x1234)
        def trace(self, *args, **kwargs):
            pass
    device = Devices(Machine())
    device.reset_values[0x0600080C] = (0x12345678, 4)
    device.write(0x0600080D, 1, 0xAA)
    assert device.read(0x0600080C, 4) == 0x1234AA78
