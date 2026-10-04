"""Pacing preserves one native frame callback until its POP really returns."""
from collections import deque
from types import SimpleNamespace

import pytest

from ot715.frame_timer import FrameTimer
from ot715.machine import OT715Machine
from ot715.pacing import bounded_board_ticks
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import firmware  # noqa: F401


class FrameHandlerMachine(CoreMachine):
    _code_hook = OT715Machine._code_hook
    _frame_handler_enter = OT715Machine._frame_handler_enter
    _frame_handler_exit = OT715Machine._frame_handler_exit
    _frame_handler_returned = OT715Machine._frame_handler_returned


@pytest.fixture(params=['python', 'auto'])
def handler(firmware, request):
    raw = firmware.read_bytes()
    machine = FrameHandlerMachine(CPUModel('TI925T'),
        reset_state=ResetState(cpsr=0xD3), native_hooks=request.param)
    machine.memory.map(MemoryRegion(0x6000, 0x1000, 'copied native frame code', 'rx'))
    # Actual original scatterload source, including the handler's literal pool.
    machine.write(0x6000, raw[0x507188 + 0x6000:0x507188 + 0x7000])
    assert machine.read(0x61CC, 2) == b'\xb0\xb5'
    assert machine.read(0x61F8, 2) == b'\xb0\xbd'
    original_handler = machine.read(0x61CC, 0x2E)
    machine.memory.map(MemoryRegion(0x2E000, 0x1000, 'isolated fixture callees', 'rx'))
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'handler stack and globals', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture caller', 'rx'))
    machine.write(0x00100000, bytes.fromhex('c046fee7'))  # Thumb NOP, then loop.
    # Only external calls are replaced. The full 61CC..61F8 handler is original.
    for entry in (0x6186, 0x2ED28, 0x2EDD8):
        machine.write(entry, b'\x70\x47')  # Thumb BX LR.
    machine.frame_timer = FrameTimer(offline=True)
    machine.map_device(0x06004000, 0x1000, machine.frame_timer)
    machine.frame_timer.write(FrameTimer.CONTROL, 2, 1)
    machine.frame_timer.write(FrameTimer.FRAME_CONFIG, 2, 0x60)
    machine.dsp = SimpleNamespace(ticks=0, frame_due=None, power_due=None, aux_power_due=None)
    machine.serial = SimpleNamespace(ticks=0, due=None,
                                    endpoint=SimpleNamespace(ticks=0, adc_due=None))
    machine.aux_serial = SimpleNamespace(ticks=0, tx_due=None, rx_due=None,
                                        pending_events=0, rx=deque())
    machine.dsp_mailbox = None
    machine.flash = SimpleNamespace(pending=None)
    machine._frame_service_depth = 0
    machine._frame_return_pending = False
    machine._frame_return_gate = machine.cpu.native_hooks.pending_code_hook(
        machine.uc, machine._frame_handler_returned)
    machine._code_hook(machine._frame_handler_enter, 0x61CC)
    machine._code_hook(machine._frame_handler_exit, 0x61F8)
    callbacks = []
    machine._code_hook(lambda *args: callbacks.append(machine.frame_timer.ticks), 0x6186)
    machine.callbacks = callbacks
    yield machine
    assert machine.read(0x61CC, 0x2E) == original_handler
    machine._frame_return_gate.close()


def step_until(machine, pc):
    for _ in range(100):
        if machine.cpu.reg(15) == pc:
            return
        assert machine.run(1, quantum=1) == 'budget_exhausted'
    raise AssertionError(f'Native frame handler never reached {pc:#x}')


def enter(machine):
    machine.cpu.set_reg(13, 0x03070000)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.branch(0x61CD)


def test_original_handler_drains_a_new_coalesced_frame_before_committed_return(handler):
    timer = handler.frame_timer
    timer.advance(8)
    assert timer.frame_pending and timer.frame_events == 1
    enter(handler)
    step_until(handler, 0x61D6)  # Original initial status LDRH has consumed cause1.
    assert not timer.frame_pending and handler._frame_service_depth == 1
    allowed = bounded_board_ticks(handler, 100)
    assert allowed == 8
    timer.advance(allowed)
    assert timer.ticks == 16 and timer.frame_pending
    assert timer.frame_events == 2 and bounded_board_ticks(handler, 100) == 7
    step_until(handler, 0x61F8)
    # Original61F2 drains until8000 after its single6186 callback. Fresh
    # causes coalesce here; there is no invented queue or second callback.
    assert handler.callbacks == [16] and not timer.frame_pending
    handler.run(1, quantum=1)  # Commit original POP, pause before caller executes.
    assert handler.cpu.reg(15) == 0x00100000
    assert handler._frame_return_pending and handler._frame_service_depth == 1
    assert bounded_board_ticks(handler, 100) == 8
    handler.run(1, quantum=1)  # The committed successor disarms the observer.
    assert not handler._frame_return_pending and handler._frame_service_depth == 0
    assert bounded_board_ticks(handler, 100) == 8
    timer.advance(8)
    assert timer.frame_pending and timer.frame_events == 3
    enter(handler)
    step_until(handler, 0x00100000)
    handler.run(1, quantum=1)
    assert handler.callbacks == [16, 24]
    assert not timer.frame_pending and handler._frame_service_depth == 0


def test_same_pop_observers_do_not_mistake_an_uncommitted_return_for_the_successor(handler):
    timer = handler.frame_timer
    timer.advance(8)
    enter(handler)
    observed = []
    def later_observer(uc, address, size, data):
        # Another observer for the same instruction may run after exit arms it.
        handler._frame_handler_returned(uc, address, size, data)
        observed.append((handler._frame_service_depth, handler._frame_return_pending))
    hook = handler._code_hook(later_observer, 0x61F8)
    try:
        step_until(handler, 0x00100000)
        assert observed == [(1, True)]
        assert handler._frame_service_depth == 1
        handler.run(1, quantum=1)
        assert handler._frame_service_depth == 0
    finally:
        handler.uc.hook_del(hook)
