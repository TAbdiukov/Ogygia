"""Generic pending instruction callbacks preserve ordering, lifetime and errors."""
import ctypes
import gc
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_MEM_WRITE

from phoneemu import native_hooks as module
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


@pytest.fixture(params=['python', 'native'])
def pending_backend(request, monkeypatch):
    if request.param == 'native':
        # A staged build lets tests verify a new optional export while another
        # emulator process still has the old Windows DLL loaded.
        path = os.environ.get('PHONEEMU_TEST_NATIVE_DLL')
        if path:
            monkeypatch.setattr(module, '_candidate_paths', lambda: iter((Path(path),)))
        helper = module.NativeHooks('auto')
        if not helper.pending_code_available:
            pytest.skip('optional native pending-code export has not been built')
    return request.param


def core(backend):
    machine = CoreMachine(native_hooks=backend)
    machine.memory.map(MemoryRegion(0x1000, 0x2000, 'pending-hook fixture', 'rwx', 0))
    machine.write(0x1000, bytes.fromhex('010080e2010080e2feffffea'))  # ADD; ADD; B .
    return machine


def test_only_armed_instructions_call_python_and_rearm_is_not_lost(pending_backend):
    machine = core(pending_backend)
    calls = []
    gate = None

    def consume(uc, address, size, data):
        calls.append(address)
        gate.disarm()
        if len(calls) == 1: gate.arm()  # Work published while draining.

    gate = machine.cpu.native_hooks.pending_code_hook(machine.uc, consume)
    assert gate.backend == pending_backend
    machine.cpu.set_reg(0, 0)
    machine.cpu.branch(0x1000)
    machine.cpu.run(2)
    assert not calls and machine.cpu.reg(0) == 2
    gate.arm()
    machine.cpu.branch(0x1000)
    machine.cpu.run(3)
    assert calls == [0x1000, 0x1004]
    assert not gate.active and machine.cpu.reg(0) == 4
    gate.close()
    gate.close()
    with pytest.raises(RuntimeError, match='closed'): gate.arm()


@pytest.mark.parametrize('thumb', [False, True])
def test_store_arms_before_already_translated_actual_successor(pending_backend, thumb):
    machine = core(pending_backend)
    # ARM STR r1,[r0]; BX r2, or Thumb STR r1,[r0]; BX r2.
    machine.write(0x1000, bytes.fromhex('001080e512ff2fe1') if not thumb else bytes.fromhex('01601047'))
    machine.write(0x1100, bytes.fromhex('2a30a0e3') if not thumb else bytes.fromhex('2a23'))
    seen = []
    gate = None

    def consume(uc, address, size, data):
        seen.append((address, machine.u32(0x2000)))
        gate.disarm()

    gate = machine.cpu.native_hooks.pending_code_hook(machine.uc, consume)
    # Translate and run once before the memory write callback is installed.
    for _ in range(2):
        machine.cpu.set_reg(0, 0x2000)
        machine.cpu.set_reg(1, 17)
        machine.cpu.set_reg(2, 0x1100 | thumb)
        machine.cpu.branch(0x1000 | thumb)
        machine.cpu.run(3)
    machine.uc.hook_add(UC_HOOK_MEM_WRITE, lambda *args: gate.arm(), begin=0x2000, end=0x2003)
    machine.cpu.set_reg(1, 42)
    machine.cpu.branch(0x1000 | thumb)
    machine.cpu.run(3)
    assert seen == [(0x1002 if thumb else 0x1004, 42)]
    assert machine.cpu.reg(3) == 42
    gate.close()


@pytest.mark.parametrize('exception', [RuntimeError, KeyboardInterrupt])
def test_pending_callback_exception_uses_guarded_binding_and_stops(pending_backend, exception):
    machine = core(pending_backend)

    def failed(*args): raise exception('pending sentinel')

    gate = machine.cpu.native_hooks.pending_code_hook(machine.uc, failed)
    machine.cpu.set_reg(0, 0)
    machine.cpu.branch(0x1000)
    gate.arm()
    with pytest.raises(exception, match='pending sentinel'): machine.cpu.run(3)
    assert machine.cpu.reg(0) == 0
    gate.close()


def test_pending_callback_state_and_closure_survive_collection(pending_backend):
    machine = core(pending_backend)
    calls = []
    gate = machine.cpu.native_hooks.pending_code_hook(machine.uc,
        lambda uc, address, size, data: (calls.append(address), uc.emu_stop()))
    gate.arm()
    handle = gate.hook
    del gate
    gc.collect()
    machine.cpu.branch(0x1000)
    machine.cpu.run(3)
    assert calls == [0x1000]
    machine.uc.hook_del(handle)
    assert handle not in machine.uc._callbacks


def test_old_native_library_keeps_python_pending_fallback(monkeypatch):
    helper = module.NativeHooks('python')
    helper.library = SimpleNamespace()  # Existing ABI1 library without extension.
    machine = core('python')
    calls = []
    gate = helper.pending_code_hook(machine.uc, lambda *args: calls.append(args[1]))
    assert gate.backend == 'python'
    assert helper.snapshot()['pending_code'] == 'python'
    gate.arm()
    machine.cpu.branch(0x1000)
    machine.cpu.run(1)
    assert calls == [0x1000]
    gate.close()


def test_native_pending_layout_and_disabled_flag(pending_backend):
    helper = module.NativeHooks(pending_backend)
    if pending_backend == 'python':
        assert not helper.pending_code_available
        return
    assert helper.library.phoneemu_pending_code_size() == ctypes.sizeof(module._PendingCodeState)
    calls = []

    @module.binding.HOOK_CODE_CFUNC
    def callback(uc, address, width, data): calls.append((address, width))

    state = module._PendingCodeState(ctypes.cast(callback, ctypes.c_void_p), 0)
    helper.library.phoneemu_pending_code_filter(None, 0x123456789, 4, ctypes.byref(state))
    assert not calls
    state.active = 1
    helper.library.phoneemu_pending_code_filter(None, 0x123456789, 2, ctypes.byref(state))
    assert calls == [(0x123456789, 2)]
