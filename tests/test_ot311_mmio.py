"""Unknown OT-311 MMIO reads stay diagnostic."""
import os
from pathlib import Path

import pytest

from ot311.devices import Devices
from ot311.machine import OT311Machine
from phoneemu.errors import Trap


class _CPU:
    def execution_position(self):
        return 0x03C0140C, 0xF3

    def reg(self, index):
        return 0x03C0140C


class _Machine:
    cpu = _CPU()

    def trace(self, *args, **kwargs):
        pass


def test_unknown_mmio_read_traps_without_a_zero_fallback():
    devices = Devices(_Machine(), trace_mmio=False)
    devices.write(0x06000000, 2, 0x10)
    assert devices.read(0x06000000, 2) == 0x10
    with pytest.raises(Trap, match='Unknown OT311 MMIO read'):
        devices.read(0x06000020, 2)


def test_firmware_config_reads_use_labelled_virtual_inputs():
    path = os.environ.get('OT311_FIRMWARE') or os.environ.get('OT311_ARCHIVE')
    if not path:
        pytest.skip('Set OT311_FIRMWARE or OT311_ARCHIVE to the external OT-311 image')
    machine = OT311Machine(Path(path))
    seen = []
    for _ in range(80):
        machine.run(1)
        seen = [(row['address'], row['width'], row['value'])
                for row in machine.devices.recent if row['operation'] == 'read']
        if len(seen) >= 3:
            break
    assert seen[:3] == [
        (0x06000818, 2, 1),
        (0x0600080C, 2, 0),
        (0x060080D4, 2, 0),
    ]
