"""Run the startup preset against a copy of native ALNL1 settings storage."""
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace

import pytest

from ot208 import startup_settings
from ot208 import cli
from ot208.persistence import _unpack
from ot208.startup_settings import AUTO_KEYLOCK, CACHE, LANGUAGE, RECORD_SIZE
from ot208.variant import UNLOCKED_IMAGE_SHA256
from phoneemu import startup_settings as preferences


@pytest.mark.parametrize('device', ['ot208', 'ot715', 'ot756'])
def test_ogygia_prefers_new_preferences_and_reads_legacy_defaults(tmp_path, monkeypatch, device):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    path = preferences.preference_path(device)
    old_path = tmp_path / 'w5200emu' / device / 'startup-settings.json'
    assert path == tmp_path / 'ogygia' / device / 'startup-settings.json'
    assert preferences.load_preferences(path) == preferences.DEFAULT_MODE

    old_path.parent.mkdir(parents=True)
    old_path.write_text('{"mode": "no-action"}', encoding='utf8')
    assert preferences.load_preferences(path) == 'no-action'
    assert not path.exists()

    preferences.save_preferences(path, 'optimized-always')
    assert preferences.load_preferences(path) == 'optimized-always'
    assert preferences.load_preferences(old_path) == 'no-action'


@pytest.mark.parametrize(('mode', 'existing_storage', 'applies'), [
    ('no-action', False, False),
    ('optimized-first', False, True),
    ('optimized-first', True, False),
    ('optimized-always', True, True),
    ('original-always', True, True),
])
def test_startup_arming_respects_mode_and_existing_storage(monkeypatch, mode, existing_storage, applies):
    calls = []
    monkeypatch.setattr(startup_settings, 'StartupSettings', lambda machine, selected: calls.append(selected))
    machine = SimpleNamespace(firmware_sha256=UNLOCKED_IMAGE_SHA256,
                              profile=SimpleNamespace(variant='alnl1-unlocked', nvram_policy='virtual'))
    startup_settings.arm(machine, mode, existing_storage=existing_storage)
    assert calls == ([mode] if applies else [])


@pytest.mark.parametrize(('results', 'clock', 'expected_calls', 'expected_result'), [
    (['budget_exhausted'] * 4, [0, 0, 0, 0], 4, 'budget_exhausted'),
    (['budget_exhausted'], [0, 0.02], 1, 'budget_exhausted'),
    (['first_native_frame'], [0], 1, 'first_native_frame'),
])
def test_window_batch_preserves_vm_step_size_and_yields(monkeypatch, results, clock,
                                                        expected_calls, expected_result):
    polls = []
    calls = []
    pending = iter(results)
    monkeypatch.setattr(cli.time, 'monotonic', iter(clock).__next__)

    def run(quanta, *, quantum):
        calls.append((quanta, quantum))
        return next(pending)

    machine = SimpleNamespace(run=run)
    interfaces = SimpleNamespace(poll=lambda: polls.append(None))
    assert cli._run_window_batch(machine, interfaces, cli.INTERACTIVE_QUANTUM) == expected_result
    assert calls == [(1, 512)] * expected_calls
    assert len(polls) == expected_calls - 1


def test_native_settings_and_english_home_on_cold_start(tmp_path, capsys):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    seed = os.environ.get('OT208_OPTIMIZATION_STORAGE_SEED')
    profile = os.environ.get('OT208_OPTIMIZATION_PROFILE')
    if not firmware or not seed or not profile:
        pytest.skip('requires unlocked firmware and the matching Automatic-language storage and cold-boot profile')
    storage = tmp_path / 'native-settings.ppnv'
    copyfile(seed, storage)
    before = sha256(storage.read_bytes()).hexdigest()
    output = tmp_path / 'capture'
    assert cli.main([firmware, '--config', profile, '--no-sim', '--headless', '--startup-settings', 'optimized-always',
                 '--storage', str(storage), '--stop-at', 'no-sim-ready', '--max-quanta', '0',
                 '--trace', 'boot,lcd', '--capture-limit', '0', '--output', str(output)]) == 0

    diagnostic = json.loads((output / 'diagnostic.json').read_bytes())
    proof = diagnostic['no_sim_checkpoint']['proof']
    assert proof['baseline_raw_sha256'] == '0f0ffbc500fd13693e809fcbdee58e9ae30e933e029d32b0140cc384a19ff965'
    assert proof['native_key_event_count'] == 0
    ram = (output / 'low-ram.bin').read_bytes()
    record = ram[CACHE + 12:CACHE + 12 + RECORD_SIZE]
    assert record[LANGUAGE] == record[AUTO_KEYLOCK] == 0
    assert ram[0x727D3] == 0  # Native UI's live automatic keylock setting.
    events = (json.loads(line) for line in (output / 'trace.jsonl').read_bytes().splitlines())
    applied = [event for event in events if event['event'] == 'startup_settings_applied']
    assert len(applied) == 1 and applied[0]['previous'] == [255, 2] and applied[0]['value'] == [0, 0]
    prefix = '[OT208] Startup optimization (optimized defaults) | '
    assert [line.removeprefix(prefix) for line in capsys.readouterr().out.splitlines()
            if line.startswith(prefix)] == [
        'Language: Automatic (0xff) -> English (0x00)',
        'Auto keylock: 1 minute (0x02) -> Off (0x00)',
    ]
    assert diagnostic['persistent_storage']['durable_commits'] >= 1
    saved = json.loads(storage.read_bytes())
    assert any(record in _unpack(sector['data'], sector['size']) for sector in saved['sectors'])
    assert sha256(Path(seed).read_bytes()).hexdigest() == before
