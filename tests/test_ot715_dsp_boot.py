"""Original reset, mailbox receiver, self-tests and startup barrier."""
import os
from pathlib import Path

import pytest

from ot715.machine import OT715Machine


def test_external_reset_completes_native_dsp_and_clock_checks(tmp_path):
    path = os.environ.get('OT715_FIRMWARE')
    if not path:
        pytest.skip('OT715_FIRMWARE is not set')
    firmware = Path(path)
    raw = firmware.read_bytes()
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path)
    results = {}

    def observe(uc, address, size, data):
        if address == 0x03C1C2F8:
            results['clock'] = machine.cpu.reg(0)
        elif address == 0x03C1C2FE:
            results['dsp'] = machine.cpu.reg(0)
        else:
            machine.pending = ('stop', 'native_startup_barrier')
            uc.emu_stop()

    for pc in (0x03C1C2F8, 0x03C1C2FE, 0x03C254DE):
        machine._code_hook(observe, pc)
    assert machine.run(3000) == 'native_startup_barrier'
    assert results == {'clock': 0, 'dsp': 0}
    mailbox = machine.dsp_mailbox
    assert (mailbox.published, mailbox.completed, mailbox.replies,
            mailbox.acknowledgements) == (3, 3, 2, 2)
    assert mailbox.selftest_started and mailbox.selftest_complete
    assert mailbox.active is None and mailbox.reply is None
    assert machine.read(0x03084DEC, 1) == b'\2'  # Original A1 callback.
    assert machine.read(0x03000583, 1) == b'\0'  # No deferred fatal flag.
    assert machine.milestones['MILESTONE_SCHEDULER_RUNNING']
    # The test does not replace any instruction, callback, packet queue or
    # result. Native MMIO reception and the original comparisons run in full.
    # Original filesystem writes may already alter its data partition.
    assert bytes(machine.flash.data[0xF0000:]) == raw[0xF0000:]
    assert machine.read(0x03C00000, 0x400000) == raw[0x200000:]
    assert firmware.read_bytes() == raw
