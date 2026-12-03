"""Raw hardware ADC inputs and state identity; no native frame/CPU injection."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import pytest

from ot756 import state
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile, load_profile
from ot756.serial_adc import BASE, SerialAdc, enabled, samples
from phoneemu.savestates import _identity, _json, _matches_identity, load_state, save_state
from test_ot756_external_link import advance_epoch, architecture
from test_ot756_machine import firmware  # noqa:F401


@pytest.mark.parametrize('sample', (0, 128, 500, 771, 1023))
def test_raw_sample_profile_roundtrips_and_default_is_omitted(sample, tmp_path):
    import json
    p = OT756Profile(virtual_full_battery=False, virtual_voltage_adc=sample)
    path = tmp_path / 'sample.json'
    path.write_text(json.dumps(p.snapshot()), encoding='utf-8')
    assert load_profile(path) == p
    assert p.snapshot()['virtual_voltage_adc'] == sample
    assert 'virtual_voltage_adc' not in OT756Profile().snapshot()


@pytest.mark.parametrize('sample', (False, True, -1, 1024, 500.0, '500', [], {}))
def test_raw_sample_rejects_non_ten_bit_integer_inputs(sample):
    with pytest.raises(ValueError, match='virtual_voltage_adc'):
        OT756Profile(virtual_voltage_adc=sample)


@pytest.mark.parametrize('full,sample,active,voltage', (
    (False, None, False, 771), (True, None, True, 771),
    (False, 0, True, 0), (False, 500, True, 500), (True, 500, True, 500)))
def test_hardware_adc_selection_is_independent_of_factory_policy(full, sample, active, voltage):
    p = OT756Profile(virtual_full_battery=full, virtual_voltage_adc=sample)
    assert enabled(p) is active and samples(p) == {0: voltage, 2: 128}
    assert samples(p) is not samples(p)


@pytest.mark.parametrize('full', (False, True))
def test_explicit_sample_has_exact_state_identity_without_historical_adoption(full):
    p = OT756Profile(virtual_full_battery=full, virtual_voltage_adc=500)
    m = SimpleNamespace(profile=p, firmware=SimpleNamespace(sha256='a' * 64),
                        cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    config = state.configuration(m)
    assert 'serial_adc_policy' in config
    assert ('battery_factory_policy' in config) is full
    previous, = state.configuration_variants(m)
    assert previous == state._before_baseline_jpeg_configuration(config)
    assert previous['profile'] == config['profile']
    for compatible in (config, previous):
        for other in (None, 501):
            altered = dict(compatible, profile=replace(p, virtual_voltage_adc=other).snapshot())
            identity = dict(_identity(m, state), configuration_sha256=sha256(_json(altered)).hexdigest())
            assert not _matches_identity(m, state, identity)


def test_retained_wire_records_bind_to_configured_samples():
    m = SimpleNamespace(profile=OT756Profile(virtual_full_battery=False, virtual_voltage_adc=500))
    adc = SerialAdc(m, SimpleNamespace(elapsed_ticks=0, epochs=0))
    assert adc._wire_record((0xA8, 0, 0), (None, 1, 244), False)
    assert adc._wire_record((0xA8, 0, 0), (None, 0, 128), False)
    assert not adc._wire_record((0xA8, 0, 0), (None, 3, 3), False)
    assert not adc._wire_record((0xA8, 0, 0), (None, 1, 245), False)


@pytest.fixture
def voltage_machine(firmware, tmp_path):
    # The untouched reset constructor supplies no native stack, descriptor,
    # calibration/report byte, copied-code fixture or arbitrary CPU call.
    return OT756Machine(firmware, OT756Profile(virtual_full_battery=False, virtual_voltage_adc=500),
                        output=tmp_path / 'raw-hardware-input', fresh=True, read_only=True)


def exchange(m, tx):
    serial = m.board.serial
    m.board.requested_clock_mask |= 0x10  # Declared hardware-unit clock input.
    serial.write(BASE, 2, 0)
    for value in tx:
        serial.write(BASE + 8, 2, value)
    serial.write(BASE, 2, 1)
    advance_epoch(m)
    count = serial.read(BASE + 4, 2) & 7
    result = bytes(serial.read(BASE + 0x14, 1) for _ in range(count))
    serial.write(BASE, 2, 0x200)
    return result


@pytest.mark.parametrize('channel,expected', ((0, b'\0\x01\xF4'), (2, b'\0\0\x80')))
def test_hardware_spi_returns_configured_input_and_preserves_cpu_and_original_factory(voltage_machine, channel, expected):
    m = voltage_machine
    original = m.firmware.data
    cpu = architecture(m)
    assert m.flash._factory_overlay == ()
    assert m.flash._baseline == original[:0x800000]
    assert exchange(m, (0xCE, 0x10 | channel)) == b'\0\0'
    advance_epoch(m, 2)
    assert exchange(m, (0xEA, 0)) == b'\0\1'
    assert exchange(m, (0xA8, 0, 0)) == expected
    m.board.serial.validate_state()
    state._battery_live_state(m)
    assert architecture(m) == cpu and m.firmware.data is original
    assert m.flash._factory_overlay == () and m.flash._baseline == original[:0x800000]
    assert not m.flash.sectors and not m.flash.path.exists()


def test_explicit_sample_roundtrips_conversion_state_and_rejects_other_input(voltage_machine, tmp_path):
    m = voltage_machine
    exchange(m, (0xCE, 0x10))
    path = tmp_path / 'raw-conversion.ppst'
    saved = save_state(m, path)
    cpu = architecture(m)
    before = deepcopy(m.board.serial.adc.summary())
    clone = load_state(m, path)
    assert architecture(m) == architecture(clone) == cpu
    assert clone.profile.virtual_voltage_adc == 500 and clone.flash._factory_overlay == ()
    assert clone.board.serial.adc.summary() == m.board.serial.adc.summary() == before
    assert saved['identity'] == _identity(clone, state)
    receiver = OT756Machine(m.firmware.path, replace(m.profile, virtual_voltage_adc=501),
                           output=tmp_path / 'different-input', fresh=True, read_only=True)
    with pytest.raises(ValueError, match='configuration'):
        load_state(receiver, path)


def test_conversion_cannot_retain_a_different_profile_sample(voltage_machine):
    m = voltage_machine
    exchange(m, (0xCE, 0x10))
    m.board.serial.adc.conversion['sample'] = 771  # Host-model corruption test.
    with pytest.raises(ValueError, match='ADC conversion'):
        m.board.serial.adc.validate_state()
