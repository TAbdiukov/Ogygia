"""Cold-start and NOR readback of the native settings behind the slider."""
import json
import os
from types import SimpleNamespace

import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715 import startup_settings as settings
from ot715.startup_settings import FACTORY_HOMEPAGE, WAP_HOMEPAGE, arm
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


def test_wap_preset_changes_only_managed_profile_one_fields_and_preserves_custom_urls(capsys):
    records = {
        0x910A: bytearray(b'\x03'),
        0x9108: bytearray(FACTORY_HOMEPAGE + b'U' * 400),
        0x910E: bytearray(b'R' * (495 * 5)),
        0x910F: bytearray(settings.FACTORY_GATEWAY + b'G' * 52),
    }
    records[0x910E][1] = records[0x910E][0x13F] = 1
    initial = {key: bytes(value) for key, value in records.items()}
    buffer = bytearray(104)
    changes = []
    machine = SimpleNamespace(
        read=lambda address, size: bytes(buffer[:size]),
        write=lambda address, value: buffer.__setitem__(slice(0, len(value)), value),
        trace=lambda category, event, **fields: changes.append(fields))
    preset = settings.StartupSettings.__new__(settings.StartupSettings)
    preset.machine, preset.scratch, preset.original = machine, 0x03010000, False

    def apply():
        work = preset.apply_wap()
        operation = next(work)
        while True:
            pc, (selector, address, size, offset) = operation
            assert address == preset.scratch
            if pc == settings.READ_PART:
                buffer[:size] = records[selector][offset:offset + size]
            else:
                assert pc == settings.WRITE_PART
                records[selector][offset:offset + size] = buffer[:size]
            try:
                operation = work.send(0)
            except StopIteration:
                break

    apply()
    assert records[0x910A] == b'\0'
    assert records[0x9108][:100] == WAP_HOMEPAGE
    assert records[0x910F][:13] == settings.WAP_GATEWAY
    assert records[0x910E][1] == 0 and records[0x910E][0x13F] == 1
    for selector, current in records.items():
        managed = {i for key, offset, _, original, _ in settings.WAP_SETTINGS
                   if key == selector for i in range(offset, offset + len(original))}
        assert all(value == initial[selector][i] for i, value in enumerate(current) if i not in managed)
    changes.clear()
    apply()
    assert changes == []  # Repeated optimized startup does not queue writes.
    records[0x9108][:100] = b'http://custom.test/'.ljust(100, b'\0')
    records[0x910F][:13] = bytes.fromhex('0223f1c000020123f1c0000202')
    custom = {key: bytes(value) for key, value in records.items()}
    apply()
    assert records == custom
    preset.original = True
    apply()
    for selector, offset, _, original, _ in settings.WAP_SETTINGS:
        assert records[selector][offset:offset + len(original)] == original
    assert records[0x9108][100:] == initial[0x9108][100:]
    assert records[0x910F][13:] == initial[0x910F][13:]


@pytest.mark.parametrize('operation', ('read', 'write'))
def test_wap_preset_reports_native_record_failure(operation):
    preset = settings.StartupSettings.__new__(settings.StartupSettings)
    preset.scratch, preset.original = 0x03010000, False
    preset.machine = SimpleNamespace(read=lambda address, size: b'\3' * size,
                                     write=lambda address, value: None)
    work = preset.apply_wap()
    pc, _ = next(work)
    if operation == 'write':
        while pc == settings.READ_PART:
            pc, _ = work.send(0)
        assert pc == settings.WRITE_PART
    with pytest.raises(settings.Trap, match=f'{operation} returned 0x7'):
        work.send(7)


@pytest.mark.parametrize('url', ('', 'http://', 'http://wap.monternet.com', 'http://custom.test/'))
@pytest.mark.parametrize('wide', (False, True))
def test_wap_homepage_handles_native_narrow_and_wide_fields(url, wide):
    current = ((b'\x80' + url.encode('utf-16-be')) if wide else url.encode('ascii')).ljust(100, b'\0')
    target = settings.wap_target(0x9108, current, FACTORY_HOMEPAGE, WAP_HOMEPAGE, False)
    assert target == (current if url == 'http://custom.test/' else WAP_HOMEPAGE)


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
        return {(row['selector'], row['offset']) if 'offset' in row else row['selector']:
                (row['previous'], row['value']) for row in rows
                if row['event'] == 'startup_setting_queued'}

    changes = boot(load_preferences(tmp_path / 'startup-settings.json'), 11500, b'\x00')
    assert changes[0x6205] == ('90', '04')
    assert changes[0x6277] == ('01', '00')
    assert changes[0x62C5] == ('00', '01')
    assert changes[0x62C6] == ('01', '00')
    assert changes[0xB100] == ('0f0d0b110e', '0b110d0f0e')
    assert changes[0x910E, 1] == ('01', '00')
    assert changes[0x9108, 0] == (FACTORY_HOMEPAGE.hex(), WAP_HOMEPAGE.hex())
    assert changes[0x910F, 0] == ('0223f10a0000ac23f10a0000ac', '0223f17f00000123f17f000001')
    assert 0xB103 not in changes  # Games Sound remains a guest preference.
    prefix = '[OT715] Startup optimization (optimized defaults) | '
    assert [line.removeprefix(prefix) for line in capsys.readouterr().out.splitlines()
            if line.startswith(prefix)] == [
        'Language (0x6205): Simplified Chinese (0x90) -> English (0x04)',
        'Keypad lock (0x6277): Automatic (0x01) -> Manual (0x00)',
        'Games keypad (Up / Down / Left / Right / Action) (0xb100): '
        '6 / 4 / 2 / 8 / 5 (0x0f0d0b110e) -> 2 / 8 / 4 / 6 / 5 (0x0b110d0f0e)',
        'Input mode (0x62c5-0x62c7): PinYin (0x000100) -> Latin (0x010000)',
        'WAP Profile 1 GSM bearer: On (0x01) -> Off (0x00)',
        'WAP Profile 1 homepage: http://wap.monternet.com '
        '(0x687474703a2f2f7761702e6d6f6e7465726e65742e636f6d) -> '
        'http://gtrxac.fi/ (0x687474703a2f2f6774727861632e66692f)',
        'WAP Profile 1 gateway: Carrier 10.0.0.172:9201 (0x0223f10a0000ac23f10a0000ac) -> '
        'Virtual gateway 127.0.0.1:9201 (0x0223f17f00000123f17f000001)',
    ]
    # Original defaults must observe the preceding bytes via the genuine
    # reader after opening only the committed NOR file from the first boot.
    assert boot('original-always', 2900, b'\x01') == {
        selector: (optimized, original) for selector, (original, optimized) in changes.items()
    }
    assert ('[OT715] Startup optimization (original defaults) | '
            'Input mode (0x62c5-0x62c7): Latin (0x010000) -> PinYin (0x000100)'
            in capsys.readouterr().out)
