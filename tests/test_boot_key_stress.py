"""Check reproducible, balanced stress inputs and genuine native admission."""
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def stress(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import stress_boot_keys
    return stress_boot_keys


@pytest.mark.parametrize('keyset', ['navigation', 'mixed'])
@pytest.mark.parametrize('seed', [0, 1, 7, 42, 109])
def test_seeded_keyboard_schedule_is_balanced_and_really_overlaps(stress, keyset, seed):
    events = stress.keyboard_schedule(seed, keyset)
    assert events == stress.keyboard_schedule(seed, keyset)
    assert events != stress.keyboard_schedule(seed + 1, keyset)
    assert [event['ms'] for event in events] == sorted(event['ms'] for event in events)
    held = set()
    peak = 0
    for event in events:
        if event['action']:
            assert event['key'] not in held
            held.add(event['key'])
        else:
            assert event['key'] in held
            held.remove(event['key'])
        peak = max(peak, len(held))
    assert peak >= 6
    assert not held
    # Shutdown, unsupported Voice Memo and host reset/SIM controls are not
    # random phone contacts; they have separate semantics and checks.
    assert not {event['key'] for event in events} & {'Escape', 'Backspace', 'F2', 'F3', 'F4', 'F9'}


@pytest.mark.parametrize('created,pointer,code,expected', [
    (False, 0xa5a5a5a5, 26, False),
    (True, 0xa5a5a5a5, 26, False),
    (True, 0, 26, False),
    (True, 0x08001000, 27, False),
    (True, 0x08001000, 26, True),
    (True, 0x01000000, 26, True),
])
def test_poisoned_or_unrelated_ram_is_not_an_installed_key_resource(stress, created, pointer, code, expected):
    machine = SimpleNamespace(milestones={'gui_loop': created},
        config={'memory': {'ram_base': 0x08000000, 'ram_size': 0x10000}},
        firmware=SimpleNamespace(base=0x01000000, data=bytes(64)),
        u32=lambda address: pointer, read=lambda address, size: code.to_bytes(2, 'little'))
    assert stress.has_key_resource(machine, 26) is expected
