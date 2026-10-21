"""Independent rollover evidence from the external LG firmware's scanner.

The native logical scanner executes unchanged. This isolated fixture supplies
the low-level MMIO scanner's stable bitmap and observes the original logical
key callback ABI before its allocator runs. It does not exercise native queue
delivery; the full callback/boot tests cover that separate integration.
"""
import os

import pytest
from unicorn import UC_HOOK_CODE

from w5200.config import load_config
from w5200.machine import Machine
from w5200.trace import Trace


pytestmark = pytest.mark.skipif(
    not os.environ.get('W5200_FIRMWARE'),
    reason='Pass runtime image through W5200_FIRMWARE',
)

KEY_MAP = 0x08007D14
SELECTED_KEY = KEY_MAP + 0x1E
SAMPLED_BITMAP = KEY_MAP + 0x20
DISPATCHED_BITMAP = KEY_MAP + 0x24
NO_KEY = 30


@pytest.fixture(scope='module')
def native_scanner(tmp_path_factory):
    output = tmp_path_factory.mktemp('native-key-scanner')
    config = load_config()
    config['nvram'].update(path=None, fresh=True)
    config['audio']['playback'] = False
    trace = Trace(output, 'key')
    machine = Machine(os.environ['W5200_FIRMWARE'], config, trace)
    try:
        # Original bootstrap installs the live identity map; no key table,
        # scheduler object or firmware opcode is fabricated by this fixture.
        machine.run(max_quanta=50)
        assert machine.read(KEY_MAP, 30) == bytes(range(30))
        yield machine
    finally:
        machine.audio.close()
        trace.close()


@pytest.mark.parametrize('old, previous, current, expected, selected', [
    pytest.param(NO_KEY, 0, 1 << 16, [(16, 1)], 16, id='first-key'),
    pytest.param(16, 1 << 16, (1 << 6) | (1 << 16),
                 [(16, 0), (6, 1)], 6, id='lower-key-takes-priority'),
    pytest.param(6, (1 << 6) | (1 << 16), 1 << 16,
                 [(6, 0), (16, 1)], 16, id='release-restores-still-held-key'),
    pytest.param(6, 1 << 6, (1 << 6) | (1 << 16),
                 [(6, 0), (6, 1)], 6, id='adding-nonselected-key-restarts-selected'),
    pytest.param(6, (1 << 6) | (1 << 16), 1 << 6,
                 [(6, 0), (6, 1)], 6, id='releasing-nonselected-key-restarts-selected'),
    pytest.param(16, 1 << 16, 1 << 16,
                 [], 16, id='unchanged-bitmap-has-no-events'),
    pytest.param(6, 1 << 6, 0,
                 [(6, 0)], NO_KEY, id='release-last-key'),
    pytest.param(NO_KEY, 0, 0,
                 [], NO_KEY, id='empty-bitmap-ignores-sentinel-release'),
    pytest.param(6, 1 << 6, (1 << 0) | (1 << 6),
                 [(6, 0), (0, 1)], 0, id='power-is-matrix-bit-zero'),
    pytest.param(6, 1 << 6, (1 << 5) | (1 << 6),
                 [(6, 0), (5, 1)], 5, id='volume-is-a-matrix-key'),
    pytest.param(29, 1 << 29, (1 << 26) | (1 << 29),
                 [(29, 0), (26, 1)], 26, id='navigation-shares-matrix-priority'),
])
def test_original_scanner_selects_one_key_and_releases_before_down(
        native_scanner, old, previous, current, expected, selected):
    machine = native_scanner
    cpu = machine.cpu
    saved_context = cpu.save()
    saved_state = machine.read(KEY_MAP, 0x28)
    events = []
    raw_calls = []
    hooks = []
    base = machine.code_base

    def hardware_scan(uc, address, size, data):
        # Only the hardware-facing bitmap read is supplied. The caller's
        # stability check, priority loop and state stores execute natively.
        cpu.return_call(current)

    def logical_callback(uc, address, size, data):
        code, action = cpu.reg(0), cpu.reg(1)
        raw_calls.append((code, action))
        if code != NO_KEY:
            events.append((code, action))
            cpu.return_call(0)
        # For sentinel 30, execute the original helper's comparison/return at
        # 0104C678..0104C6A6, which emits no message and never allocates.

    def state_stored(uc, address, size, data):
        uc.emu_stop()

    def unexpected_allocation(uc, address, size, data):
        pytest.fail('Isolated scanner unexpectedly entered message allocation')

    try:
        for offset, observer in (
                (0x4C6BC, hardware_scan), (0x4C678, logical_callback),
                (0x4C852, state_stored), (0x29740, unexpected_allocation)):
            address = base + offset
            hooks.append(machine.uc.hook_add(
                UC_HOOK_CODE, observer, begin=address, end=address))
        machine.write(SELECTED_KEY, bytes([old]))
        machine.write(SAMPLED_BITMAP, current.to_bytes(4, 'little'))
        machine.write(DISPATCHED_BITMAP, previous.to_bytes(4, 'little'))
        cpu.set_reg(0, 0)  # Original scanner's stable-sample mode.
        cpu.branch((base + 0x4C7C4) | 1)
        cpu.run(1000)

        # Stop after the original stores at runtime 0104C846/0104C848,
        # before its hardware scan rearm and timer calls.
        assert cpu.reg(15) == base + 0x4C852
        assert events == expected
        assert machine.read(SELECTED_KEY, 1) == bytes([selected])
        assert machine.u32(DISPATCHED_BITMAP) == current
        if old == NO_KEY:
            assert (NO_KEY, 0) in raw_calls
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
        machine.write(KEY_MAP, saved_state)
        cpu.restore(saved_context)
