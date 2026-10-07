"""Native command conversion for the independently constrained IAL octave.

Approximate acoustic tolerances are separate from exact duration/protocol
checks. Reference recordings are never read by these functional tests.
"""
from hashlib import sha256
import json
import zipfile

import pytest

from ot715.tone import CONTEXT, register_frequency
from test_ot715_tone import ial_native  # noqa: F401
from test_ot715_factory_resources import abi, firmware  # noqa: F401


@pytest.mark.parametrize('command,field_partial', [
    (0x48, 830.3), (0x66, 2966), (0x68, 3323.3),
    (0x62, 2351), (0x64, 2637),
])
def test_original_ial_pitch_commands_match_shared_field_octave_without_retiming(
        ial_native, command, field_partial):
    machine, _, score = ial_native
    before = machine.read(0x03A00000, len(machine.firmware.data))
    machine.call(0x03C25F9E, command, 3 + 8, 1)
    register = int.from_bytes(machine.read(CONTEXT + 0x36, 2), 'little')
    # +/-8 cents accommodates approximate short field windows, integer
    # factory rounding, original prescaler/divider truncation and modulation.
    # This is not a claim of sample-identical hardware or exact calibration.
    import math
    assert abs(1200 * math.log2(register_frequency(register) / field_partial)) < 8
    count = int.from_bytes(machine.read(CONTEXT + 0x34, 2), 'little')
    assert count == int(int((240000 // (score.tempo_bpm << 3)) * 1.5) / 9.23)
    assert machine.read(0x03A00000, len(machine.firmware.data)) == before


@pytest.mark.parametrize('policy', ['ial_factory_tuning_policy', 'melodic_reset_policy',
                                    'ial_waveform_policy', 'percussion_synthesis_policy'])
def test_tuning_identity_rejects_previous_cached_state_before_mixer_change(
        firmware, tmp_path, policy):
    from ot715.machine import OT715Machine
    from ot715.state import configuration, dispose
    from phoneemu import savestates

    machine = OT715Machine(firmware, output_dir=tmp_path / 'phone', fresh_nvram=True,
        audio_config={'enabled': True, 'playback': False})
    try:
        current = configuration(machine)
        assert current['ial_factory_tuning_policy'] == 'ot715-ial1707-field-octave-v1'
        assert current['melodic_reset_policy'] == 'mseq-melodic-reset-piano-rom-kit-v2'
        assert current['ial_waveform_policy'] == 'ot715-ial-quarter-pulse-field-v1'
        assert current['percussion_synthesis_policy'] == 'ot715-rom-kit-compact-generators-v1'
        path = tmp_path / 'previous-tuning.ppst'
        manifest = savestates.save_state(machine, path)
        previous = dict(current)
        previous.pop(policy)
        manifest['identity']['configuration_sha256'] = sha256(savestates._json(previous)).hexdigest()
        with zipfile.ZipFile(path) as archive:
            entries = {name: archive.read(name) for name in archive.namelist()}
        entries['manifest.json'] = json.dumps(manifest).encode('utf8')
        with zipfile.ZipFile(path, 'w') as archive:
            for name, data in entries.items():
                archive.writestr(name, data)
        before, audio = machine.cpu.snapshot(), machine.host_audio
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            savestates.load_state(machine, path)
        assert machine.cpu.snapshot() == before and machine.host_audio is audio
        assert not audio.closed
    finally:
        dispose(machine)
