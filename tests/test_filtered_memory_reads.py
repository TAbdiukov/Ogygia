"""Clean backing-array observers can avoid Python without replacing a load."""
import ctypes
import gc
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2

from phoneemu import native_hooks as module
from phoneemu.cpu import UnicornCPU


@pytest.fixture(params=['python', 'native'])
def helper(request, monkeypatch):
    if request.param == 'native':
        filename = os.environ.get('PHONEEMU_TEST_NATIVE_DLL')
        if filename:
            monkeypatch.setattr(module, '_candidate_paths', lambda: iter((Path(filename),)))
        helper = module.NativeHooks('auto')
        if not helper.filtered_read_available:
            pytest.skip('optional filtered-read native extension has not been built')
        return helper
    return module.NativeHooks('python')


def engine():
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x1000, 0x2000)
    uc.mem_write(0x1000, struct.pack('<II', 0xE5901000, 0xEAFFFFFD))
    uc.mem_write(0x2000, struct.pack('<II', 0x44332211, 0x88776655))
    uc.reg_write(UC_ARM_REG_R0, 0x2000)
    return uc


def test_arm_skips_only_native_observer_original_load_and_dynamic_disarm_survive(helper):
    uc, calls = engine(), []
    marker = object()
    gate = helper.filtered_read_hook(uc, lambda *args: calls.append(args[2:]),
                                     begin=0x2000, end=0x2007, user_data=marker)
    assert not gate.active
    gate.arm()
    uc.emu_start(0x1000, 0x1008, count=6)
    assert uc.reg_read(UC_ARM_REG_R1) == 0x44332211
    assert len(calls) == (0 if gate.backend == 'native' else 3)
    gate.disarm()
    uc.emu_start(0x1000, 0x1008, count=2)
    assert len(calls) == (1 if gate.backend == 'native' else 4)
    assert calls[-1] == (0x2000, 4, 0, marker)
    gate.arm()
    uc.emu_start(0x1000, 0x1008, count=2)
    assert len(calls) == (1 if gate.backend == 'native' else 5)
    gate.close()
    gate.close()
    with pytest.raises(RuntimeError, match='closed'):
        gate.arm()


def test_write_producer_can_disarm_before_next_actual_array_load(helper):
    uc, calls = engine(), []
    # Synthetic transaction: STR r2,[r0]; LDR r1,[r0]. The device publishes its
    # dirty state before Unicorn's mapped store and following original load.
    uc.mem_write(0x1000, struct.pack('<II', 0xE5802000, 0xE5901000))
    gate = helper.filtered_read_hook(uc, lambda *args: calls.append(args[2]),
                                     begin=0x2000, end=0x2007)
    uc.hook_add(UC_HOOK_MEM_WRITE, lambda *args: gate.disarm(), begin=0x2000, end=0x2007)
    gate.arm()
    uc.reg_write(UC_ARM_REG_R2, 0xAABBCCDD)
    uc.emu_start(0x1000, 0x1008, count=2)
    assert not gate.active and calls == [0x2000]
    assert uc.reg_read(UC_ARM_REG_R1) == 0xAABBCCDD
    gate.close()


@pytest.mark.parametrize('callback_exception', [RuntimeError, KeyboardInterrupt])
def test_guarded_callback_exceptions_stop_without_losing_original_exception(helper, callback_exception):
    uc = engine()

    def failed(*args):
        raise callback_exception('filtered read sentinel')

    gate = helper.filtered_read_hook(uc, failed, begin=0x2000, end=0x2007)
    with pytest.raises(callback_exception, match='filtered read sentinel'):
        uc.emu_start(0x1000, 0x1008, count=2)
    gate.close()


def test_hook_callback_userdata_and_native_state_survive_collection(helper):
    uc, calls = engine(), []
    gate = helper.filtered_memory_read_hook(uc, lambda *args: calls.append(args[-1]),
                                            begin=0x2000, end=0x2007, user_data='retained')
    handle = gate.hook
    del gate
    gc.collect()
    uc.emu_start(0x1000, 0x1008, count=2)
    assert calls == ['retained']
    uc.hook_del(handle)
    assert handle not in uc._callbacks


def test_old_abi_library_keeps_complete_python_observer_even_while_armed():
    helper, uc, calls = module.NativeHooks('python'), engine(), []
    helper.library = SimpleNamespace()
    gate = helper.filtered_read_hook(uc, lambda *args: calls.append(args[2]), begin=0x2000, end=0x2007)
    assert gate.backend == helper.snapshot()['filtered_read'] == 'python'
    gate.arm()
    uc.emu_start(0x1000, 0x1008, count=6)
    assert calls == [0x2000] * 3
    gate.close()


@pytest.mark.parametrize('crossing', [False, True])
def test_armed_filter_preserves_independent_arm7_unaligned_load_correction(helper, crossing):
    cpu = UnicornCPU(native_hooks='python' if helper.mode == 'python' else 'native')
    cpu.uc.mem_map(0x1000, 0x2000)
    cpu.uc.mem_write(0x1000, struct.pack('<I', 0xE5901000))
    cpu.uc.mem_write(0x2000, bytes.fromhex('1122334455667788'))
    cpu.set_reg(0, 0x2001)
    calls = []
    gate = helper.filtered_read_hook(cpu.uc, lambda *args: calls.append((args[2], args[3])),
                                     begin=0x2000, end=0x2003 if crossing else 0x2007)
    gate.arm()
    cpu.branch(0x1000)
    cpu.run(1)
    assert cpu.reg(1) == 0x11443322 and cpu.unaligned_loads == 1
    # The CPU's independent alignment observer stops this access before later
    # observers run, then completes the architectural rotated load itself.
    assert not calls
    gate.close()


def test_native_whole_span_and_width_checks_keep_boundaries_and_unsigned_overflow_safe(helper):
    if not helper.filtered_read_available:
        return
    assert helper.library.phoneemu_filtered_memory_read_size() == ctypes.sizeof(module._FilteredMemoryReadState)
    calls = []

    @module.binding.HOOK_MEM_ACCESS_CFUNC
    def callback(uc, access, address, width, value, data):
        calls.append((address, width))

    state = module._FilteredMemoryReadState(ctypes.cast(callback, ctypes.c_void_p),
                                            0x2000, 0x2007, (1 << 1) | (1 << 2) | (1 << 4), 1)
    cases = [(0x2000, 1, True), (0x2000, 2, True), (0x2000, 4, True),
             (0x2001, 4, True), (0x2004, 4, True), (0x2005, 4, False),
             (0x2007, 1, True), (0x2007, 2, False), (0x1FFF, 2, False),
             (0x2008, 1, False), (0x2000, 3, False), (0x2000, 8, False),
             (0x2000, 0, False), (0x2000, -1, False), (0x2000, 32, False)]
    for address, width, skipped in cases:
        previous = len(calls)
        helper.library.phoneemu_filtered_memory_read(None, 16, address, width, 0, ctypes.byref(state))
        assert len(calls) == previous + (not skipped)
    state.begin, state.end = 0xFFFFFFFFFFFFFFF8, 0xFFFFFFFFFFFFFFFF
    for address, skipped in [(0xFFFFFFFFFFFFFFFC, True), (0xFFFFFFFFFFFFFFFE, False)]:
        previous = len(calls)
        helper.library.phoneemu_filtered_memory_read(None, 16, address, 4, 0, ctypes.byref(state))
        assert len(calls) == previous + (not skipped)
    state.active = 0
    previous = len(calls)
    helper.library.phoneemu_filtered_memory_read(None, 16, state.begin, 4, 0, ctypes.byref(state))
    assert len(calls) == previous + 1


@pytest.mark.parametrize('fields', [
    {'begin':-1}, {'end':1 << 64}, {'begin':3, 'end':2}, {'begin':True},
    {'widths':None}, {'widths':()}, {'widths':(1,1)}, {'widths':(3,)},
    {'widths':(True,)}, {'widths':([1],)},
])
def test_bad_filter_authorization_is_rejected(helper, fields):
    values = dict(begin=0x2000, end=0x2007)
    values.update(fields)
    with pytest.raises(ValueError):
        helper.filtered_read_hook(engine(), lambda *args: None, **values)
