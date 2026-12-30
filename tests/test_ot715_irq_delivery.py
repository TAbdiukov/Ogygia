"""OT-715 machine-loop interrupt arbitration against the real ARM core."""
from types import SimpleNamespace

import pytest

from ot715.interrupts import InterruptController
from ot715.async_serial import AsyncSerialPort
from ot715.machine import OT715Machine
from ot715.timers import Timers
from ot715.dsp import DspControl
from ot715.frame_timer import FrameTimer
from phoneemu.cpu import ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


@pytest.mark.parametrize("cpsr,expected,vector,source", [
    (0x13, "fiq", 0x1C, 22),  # FIQ wins when both exceptions are allowed.
    (0x53, "irq", 0x18, 21),  # Masked FIQ does not starve unmasked IRQ.
    (0x93, "fiq", 0x1C, 22),  # IRQ mask does not inhibit FIQ.
    (0xD3, None, 0x1004, None),
])
def test_machine_delivers_highest_priority_cpu_eligible_interrupt(cpsr, expected, vector, source):
    events = []
    # Exercise the production OT715Machine.run loop with real CPU, controller
    # and timers. Inert display/flash endpoints isolate this from firmware boot
    # and unrelated storage/rendering; no exception decision is mocked.
    machine = OT715Machine.__new__(OT715Machine)
    CoreMachine.__init__(machine, reset_state=ResetState(cpsr=cpsr),
                         native_hooks="python",
                         trace=lambda category, event, **fields: events.append((category, event, fields)))
    machine.profile = SimpleNamespace(quantum=1, ticks_per_quantum=1, frame_interval=32,
                                      factory_resource_fallback=False, nor_deadline_clock=False)
    machine.timing_mode, machine.host_clock = 'deterministic', None
    machine.at_interfaces = None
    machine.file_transfer = None
    machine.elapsed_work_pacing = False
    # This isolated arbitration fixture has no firmware/editor. The normal
    # machine now owns a text adapter, disabled here without guest injection.
    machine.text_input = SimpleNamespace(maybe_start=lambda: None, active=False)
    machine.poll_reads = SimpleNamespace(flush=lambda: None,
                                         begin_slice=lambda **kwargs: None,
                                         before_cpu=lambda: None,
                                         finish_cpu=lambda: None)
    machine.nor_poll_wait = SimpleNamespace(begin_slice=lambda **kwargs: None,
                                            flush=lambda: None)
    machine.board_poll = SimpleNamespace(begin_slice=lambda **kwargs: None,
                                         finish_cpu=lambda: None)
    machine.time = 0
    machine._audio_resume_pending = False
    # This isolated phone has no sounds or host mixer to service. Keep that
    # unrelated endpoint inert while exercising native interrupt arbitration.
    machine.host_audio = SimpleNamespace(service=lambda: None)
    machine.power_idle = None
    machine.virtual_clock = None
    machine.dsp_mailbox = None
    machine.irq = InterruptController()
    machine.timers = Timers(irq=machine.irq)
    machine.flash_bus = SimpleNamespace(restore=lambda: None)
    machine.flash = SimpleNamespace(advance=lambda ticks: None, pending=None)
    machine.serial = SimpleNamespace(advance=lambda ticks: None)
    machine.aux_serial = SimpleNamespace(advance=lambda ticks: None)
    machine.async_serial = AsyncSerialPort(offline=True)
    machine.wired_serial = AsyncSerialPort(offline=True, base=0x0600A000)
    machine.dsp = DspControl()
    machine.frame_timer = FrameTimer()
    machine.display = SimpleNamespace(refresh_surface=lambda: None)
    machine.memory.map(MemoryRegion(0x1000, 0x1000, "test instruction", "rx"))
    machine.write(0x1000, bytes.fromhex("0000a0e1"))  # Synthetic ARM MOV r0,r0.
    machine.cpu.branch(0x1000)
    irq = machine.irq
    irq.write(irq.BASE + 4 * 22, 2, 0x20)
    irq.write(irq.BASE + 0x94, 2, (1 << 5) | (1 << 6))
    irq.raise_irq(21)
    irq.raise_irq(22)
    assert irq.irq_asserted and irq.fiq_asserted

    assert machine.run(1) == "budget_exhausted"
    assert machine.dsp.ticks == 1
    assert machine.async_serial.ticks == machine.wired_serial.ticks == 1
    assert machine.cpu.reg(15) == vector
    delivered = [fields for category, event, fields in events
                 if category == "irq" and event == "delivered"]
    if expected is None:
        assert machine.cpu.last_exception is None
        assert delivered == []
    else:
        assert machine.cpu.last_exception["kind"] == expected
        assert len(delivered) == 1 and delivered[0]["sources"] == 1 << source
    # Exception entry is not acknowledgement; both hardware conditions remain.
    assert irq.pending == (1 << 21) | (1 << 22)
