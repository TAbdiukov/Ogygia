"""Optional external main-menu replay through physical contacts, headless."""
import hashlib
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot756.input import KEY_LOGICAL_CODES
from ot756.key_feedback import ROUTER, PRESS, RELEASE
from ot756.machine import OT756Machine
from ot756.profile import load_runtime_profile
from ot756.state import dispose
from ot756.window_gauges import _active_view
from phoneemu.savestates import load_state
from test_ot756_machine import firmware  # noqa: F401


def test_saved_main_menu_redraws_after_each_native_direction(firmware, tmp_path):
    source = os.environ.get('OT756_MENU_STATE')
    if not source:
        pytest.skip('Set OT756_MENU_STATE to an external released-contact main-menu state')
    assert Path(source).is_file(), 'OT756_MENU_STATE is missing'
    budget = int(os.environ.get('OT756_MENU_QUANTA_PER_KEY', '1000'))
    assert 1 <= budget <= 100000, 'OT756_MENU_QUANTA_PER_KEY requires 1..100000'
    profile = load_runtime_profile(os.environ.get('OT756_MENU_CONFIG'))
    seed = OT756Machine(firmware, profile, output=tmp_path, fresh=True,
                        audio_config={'playback': False})
    machine = None
    try:
        machine = load_state(seed, source)
        dispose(seed)
        seed = None
        assert not machine.board.keypad.contacts
        assert _active_view(machine.read) == 264
        routes = []
        def observe(uc, pc, width, data):
            routes.append((machine.cpu.reg(0), machine.cpu.reg(1)))
        hook = machine.uc.hook_add(UC_HOOK_CODE, observe, begin=ROUTER, end=ROUTER)
        try:
            for key in ('right', 'down', 'left', 'up'):
                previous = hashlib.sha256(machine.board.lcd.projection()['rgb']).digest()
                first = len(routes)
                code = KEY_LOGICAL_CODES[key]
                held = True
                machine.board.keypad.set_host_key(key, True)
                try:
                    for _ in range(budget):
                        assert machine.run(1) == 'budget_exhausted'
                        if held and (code, PRESS) in routes[first:]:
                            machine.board.keypad.set_host_key(key, False)
                            held = False
                finally:
                    if held:
                        machine.board.keypad.set_host_key(key, False)
                assert (code, PRESS) in routes[first:]
                assert (code, RELEASE) in routes[first:]
                assert _active_view(machine.read) == 264
                projection = machine.board.lcd.projection()
                assert projection['available']
                assert hashlib.sha256(projection['rgb']).digest() != previous, key
        finally:
            machine.uc.hook_del(hook)
    finally:
        for item in (machine, seed):
            if item is not None:
                dispose(item)
