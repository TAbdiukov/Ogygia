"""Cold-start and NOR readback of the native settings behind the slider."""
import json
import os
from types import SimpleNamespace

import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.startup_settings import arm
from ot715.state import dispose
from phoneemu.startup_settings import load_preferences
from phoneemu.trace import Trace


def test_first_startup_default_skips_unrecognized_firmware(tmp_path):
    machine = SimpleNamespace(flash=SimpleNamespace(data=b'', _baseline=b'', read_only=False),
                              firmware=SimpleNamespace(sha256='unrecognized'),
                              _startup_settings=None)
    arm(machine, load_preferences(tmp_path / 'startup-settings.json'))
    assert machine.startup_optimization_mode == 'optimized-first'
    assert machine._startup_settings is None


def test_external_ot715_startup_defaults_round_trip_through_native_nor(tmp_path, capsys):
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware:
        pytest.skip('Set OT715_FIRMWARE to the external raw image')
    storage = tmp_path / 'phone.nv'

    def boot(mode, ticks, input_flag):
        directory = tmp_path / mode
        trace = Trace(directory, 'host')
        machine = OT715Machine(firmware, profile=OT715Profile(sim_inserted=True), trace=trace,
                               output_dir=directory, nvram=storage,
                               audio_config={'enabled': True, 'playback': False})
        try:
            machine.display.dump_frames = False
            assert machine.cpu.reg(15) == machine.time == 0
            arm(machine, mode)
            assert machine.run(ticks) == 'budget_exhausted'
            assert machine._startup_settings is None
            assert machine.read(0x030D51D1, 1) == input_flag
            assert machine.flash.save()
        finally:
            dispose(machine)
            trace.close()
        rows = map(json.loads, (directory / 'trace.jsonl').read_text(encoding='utf8').splitlines())
        return {row['selector']: (row['previous'], row['value']) for row in rows
                if row['event'] == 'startup_setting_queued'}

    changes = boot(load_preferences(tmp_path / 'startup-settings.json'), 11500, b'\x00')
    assert changes[0x6205] == ('90', '04')
    assert changes[0x6277] == ('01', '00')
    assert changes[0x62C5] == ('00', '01')
    assert changes[0x62C6] == ('01', '00')
    assert changes[0xB100] == ('0f0d0b110e', '0b110d0f0e')
    assert 0xB103 not in changes  # Games Sound remains a guest preference.
    prefix = '[OT715] Startup optimization (optimized defaults) | '
    assert [line.removeprefix(prefix) for line in capsys.readouterr().out.splitlines()
            if line.startswith(prefix)] == [
        'Language (0x6205): Simplified Chinese (0x90) -> English (0x04)',
        'Keypad lock (0x6277): Automatic (0x01) -> Manual (0x00)',
        'Games keypad (Up / Down / Left / Right / Action) (0xb100): '
        '6 / 4 / 2 / 8 / 5 (0x0f0d0b110e) -> 2 / 8 / 4 / 6 / 5 (0x0b110d0f0e)',
        'Input mode (0x62c5-0x62c7): PinYin (0x000100) -> Latin (0x010000)',
    ]
    # Original defaults must observe the preceding bytes via the genuine
    # reader after opening only the committed NOR file from the first boot.
    assert boot('original-always', 2900, b'\x01') == {
        selector: (optimized, original) for selector, (original, optimized) in changes.items()
    }
    assert ('[OT715] Startup optimization (original defaults) | '
            'Input mode (0x62c5-0x62c7): Latin (0x010000) -> PinYin (0x000100)'
            in capsys.readouterr().out)
