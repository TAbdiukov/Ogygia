"""Original reset, mailbox receiver, self-tests and startup barrier."""
import os
from pathlib import Path

import pytest

from ot715.machine import OT715Machine
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import firmware  # noqa: F401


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
    assert_virtual_nor_views(machine)
    assert firmware.read_bytes() == raw


def test_external_reset_action_irq_runs_setup_callback_and_receives_selector_reply(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path)
    received = []

    def original_command_ring(uc, address, size, data):
        # R0 is an array of packet pointers, R1 is the number of packets.
        packet = machine.read(machine.u32(machine.cpu.reg(0)), 4)
        if packet[0] != 0xA8:
            return
        received.append(packet)
        machine.pending = ('stop', 'native selector response reached command ring')
        uc.emu_stop()

    hook = machine._code_hook(original_command_ring, 0x03C1A1C4)
    try:
        # Default work rate may change phase count; the original reply, not a
        # historical tick budget, is the condition this fresh-reset test proves.
        assert machine.run(3000) == 'native selector response reached command ring'
        assert received == [b'\xa8\x02\x06\0']
        assert machine.frame_timer.action_arms == machine.frame_timer.action_expirations == 1
        mailbox = machine.dsp_mailbox
        assert (mailbox.published, mailbox.completed, mailbox.replies,
                mailbox.acknowledgements) == (5, 5, 3, 3)
        assert mailbox.resource_setup == (4, 0x03FE, 0xA000) and mailbox.selector == 6
        assert mailbox.reply is None and mailbox.active is None
        # Only original callback CC7CD8 can make this queue ready. No test or
        # compatibility device writes its flag or invokes the callback.
        assert machine.read(0x0308159C, 1) == b'\1'
        assert machine.milestones['MILESTONE_SCHEDULER_RUNNING']
        assert bytes(machine.flash.data[0xF0000:]) == machine.firmware.data[0xF0000:]
    finally:
        machine.uc.hook_del(hook)
        machine.flash_bus.close()
