"""Clock policy archives from untouched reset constructors; no guest fixtures."""
from dataclasses import replace

import pytest

from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401


@pytest.mark.parametrize('factor', (1, 16, 64))
def test_fresh_clock_policy_roundtrips_and_other_profile_cannot_adopt(firmware, tmp_path, factor):
    profile = OT756Profile(virtual_uart_clock_multiplier=factor)
    m = OT756Machine(firmware, profile, output=tmp_path/'fresh', fresh=True, read_only=True)
    path = tmp_path/'clock.ppst'
    saved = save_state(m, path)
    clone = load_state(m, path)
    assert clone.profile == profile
    assert clone.board.uart.summary() == m.board.uart.summary()
    assert saved['identity']['configuration_sha256']
    assert clone.board.uart.firmware is None
    other = OT756Machine(firmware, replace(profile, virtual_uart_clock_multiplier=2),
                         output=tmp_path/'different-clock', fresh=True, read_only=True)
    with pytest.raises(ValueError, match='configuration'):
        load_state(other, path)
