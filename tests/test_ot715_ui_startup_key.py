"""Run the original UI power-key decision through its native timer helper."""

import pytest

from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware  # noqa: F401


UI_KEY_CHECK = 0x03DB4C76
KEY_CHECK_RETURN = 0x03DB4C7A
STARTUP_CONTINUES = 0x03DB4C92
SHUTDOWN_STATE_REQUEST = 0x03DB4D42
STARTUP_KEY = 0x03080010
STARTUP_TIMER = 0x03084118
UI_DATA = 0x0309DD74
STACK = 0x00100FC0


@pytest.mark.parametrize(
    'held,data,query_flags,boundary,return_value,boundary_value',
    [
        pytest.param(1, b'\x03\x00', 0, STARTUP_CONTINUES, 0, 0,
                     id='held-key-accepted-by-native-check'),
        pytest.param(0, b'\x03\x00', 0, SHUTDOWN_STATE_REQUEST,
                     0x10003C00, 0, id='released-key-requests-shutdown-state'),
        pytest.param(0, b'\x03\x01', 0, STARTUP_CONTINUES,
                     0x10003C00, 1, id='original-data-byte-one-alternative'),
        pytest.param(0, b'\x0f\x00', 0, STARTUP_CONTINUES,
                     0x10003C00, 0x0F, id='original-data-byte-zero-alternative'),
        pytest.param(0, b'\x03\x00', 0x20, STARTUP_CONTINUES,
                     0x10003C00, 0x80000000, id='original-query-flag-alternative'),
    ],
)
def test_external_native_ui_startup_key_decision(
        abi, held, data, query_flags, boundary, return_value, boundary_value):
    # Enter immediately before the original BL to A5D6. Only the caller's RAM,
    # register inputs and an inactive native timer handle need initialization.
    # No code/return stubs supply the decision or the timer helper's result.
    key = bytes((held, 9, 0, 0)) + b'\xff' * 8 + b'\x01\x19\x00\x00'
    abi.write(STARTUP_KEY, key)
    abi.write(STARTUP_TIMER, b'\xff\xff')
    abi.write(UI_DATA, data)
    abi.write(STACK + 0x14, bytes((query_flags, 0, 0, 0)))
    abi.cpu.set_reg(13, STACK)
    abi.cpu.set_reg(4, UI_DATA)
    abi.cpu.set_reg(5, 0)
    abi.cpu.branch(UI_KEY_CHECK | 1)
    visited = []
    returned = []
    reached = []

    def observe(uc, address, size, user_data):
        visited.append(address)

    def native_return(uc, address, size, user_data):
        returned.append((abi.cpu.reg(0), abi.cpu.reg(13)))

    def stop(uc, address, size, user_data):
        reached.append(address)
        abi.pending = ('stop', 'native UI startup decision')
        uc.emu_stop()

    def forbidden_cancel(uc, address, size, user_data):
        raise AssertionError('The original inactive-timer branch must skip cancellation')

    hooks = [abi._code_hook(observe, pc) for pc in (0x03C0A5D6, 0x03C1F3B8)]
    hooks += [abi._code_hook(native_return, KEY_CHECK_RETURN),
              abi._code_hook(forbidden_cancel, 0x03C41480)]
    hooks += [abi._code_hook(stop, pc)
              for pc in (STARTUP_CONTINUES, SHUTDOWN_STATE_REQUEST)]
    try:
        assert abi.run(1, quantum=1000) == 'native UI startup decision'
    finally:
        for hook in hooks:
            abi.uc.hook_del(hook)

    assert visited == [0x03C0A5D6, 0x03C1F3B8]
    assert returned == [(return_value, STACK)]
    assert reached == [boundary]
    assert abi.cpu.reg(15) == boundary
    assert abi.cpu.reg(0) == boundary_value
    assert abi.cpu.reg(13) == STACK
    assert abi.cpu.cpsr & 0x3F == 0x33
    # A5D6 itself resets the counter; it preserves the held bit and cached key.
    assert abi.read(STARTUP_KEY, len(key)) == key[:1] + b'\x00' + key[2:]
    assert abi.read(STARTUP_TIMER, 2) == b'\xff\xff'
    assert abi.read(UI_DATA, len(data)) == data
    assert abi.read(STACK + 0x14, 4) == bytes((query_flags, 0, 0, 0))
    assert_virtual_nor_views(abi)
