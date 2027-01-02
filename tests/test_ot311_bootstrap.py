"""Native OT-311 bootstrap copies and the first high-window HLE."""
import os
from pathlib import Path

import pytest

from ot311.hardware import IMAGE_BASE
from ot311.machine import OT311Machine
def _firmware():
    for variable in ('OT311_FIRMWARE', 'OT311_ARCHIVE'):
        value = os.environ.get(variable)
        if value:
            return Path(value)
    pytest.skip('Set OT311_FIRMWARE or OT311_ARCHIVE to the external OT-311 image')


def test_native_scatter_copies_then_high_window_hle():
    machine = OT311Machine(_firmware())
    machine.run(80)
    copies = (
        (0x458, 0x00000000, 0x03C00000),
        (0x9F0, 0x03060000, 0x03C01550),
        (0x0E8, 0x00002B00, 0x03C00458),
        (0xB44, 0x00003200, 0x03C00540),
    )
    for size, dest, src in copies:
        source = machine.firmware.data[src - IMAGE_BASE:src - IMAGE_BASE + size]
        assert machine.read(dest, size) == source
    assert machine.remaps == 1
    assert machine.milestones['bootstrap']
    assert machine.hle.calls > 0
    assert (machine.cpu.reg(15) & ~1) != 0x03DFC248
