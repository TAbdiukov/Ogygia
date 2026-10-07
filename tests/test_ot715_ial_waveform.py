"""Structural constraints for an explicitly approximate IAL pulse family.

These functional checks use generated oscillator cycles, never field WAVs.
They verify the selected model's invariants, not exact hardware amplitudes.
"""
from dataclasses import replace
import cmath
import math
import struct

import pytest

from ot715.tone import WAVEFORM_POLICY, register_cycle, register_frequency
from test_ot715_factory_resources import firmware  # noqa: F401


def partial(cycle, harmonic):
    count = len(cycle)
    return abs(sum(value * cmath.exp(-2j * math.pi * harmonic * index / count)
                   for index, value in enumerate(cycle))) / count


@pytest.mark.parametrize('rate', [8000, 22050, 48000, 96000])
@pytest.mark.parametrize('register', [0x9E95, 0x8891, 0x8000 | 14773])
def test_pulse_has_shared_even_partials_fourfold_nulls_and_nyquist_limit(rate, register):
    frequency = register_frequency(register)
    cycle = struct.unpack('<2048h', register_cycle(register, rate))
    fundamental = partial(cycle, 1)
    assert fundamental > 1000
    assert abs(sum(cycle) / len(cycle)) < 0.02
    assert max(abs(value) for value in cycle) <= round(32767 * 0.8)
    for harmonic in range(2, 33):
        amplitude = partial(cycle, harmonic)
        if harmonic % 4 == 0 or harmonic * frequency >= rate / 2 or harmonic > 31:
            assert amplitude / fundamental < 0.00005
        elif harmonic == 2:
            # Same 2nd/1st ratio across pitch/rate; no per-note gain or EQ fit.
            assert amplitude / fundamental == pytest.approx(1 / math.sqrt(2), abs=0.00005)


def test_waveform_archive_identity_also_applies_without_factory_fallback(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.state import configuration, dispose

    machine = OT715Machine(firmware, output_dir=tmp_path, fresh_nvram=True,
                          audio_config={'enabled': False})
    try:
        assert configuration(machine)['ial_waveform_policy'] == WAVEFORM_POLICY
        machine.profile = replace(machine.profile, factory_resource_fallback=False)
        assert configuration(machine)['ial_waveform_policy'] == WAVEFORM_POLICY
    finally:
        dispose(machine)
