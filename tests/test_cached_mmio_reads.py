"""Repeated MMIO callbacks may be cached only for a finite exact CPU context."""
import ctypes
import gc
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R3

from phoneemu import native_hooks as module
from phoneemu.cpu import UnicornCPU


@pytest.fixture(params=['python', 'native'])
def helper(request, monkeypatch):
    if request.param == 'native':
        path = os.environ.get('PHONEEMU_TEST_NATIVE_DLL')
        if path:
            monkeypatch.setattr(module, '_candidate_paths', lambda: iter((Path(path),)))
        helper = module.NativeHooks('auto')
        if not helper.cached_mmio_available:
            pytest.skip('optional cached-MMIO extension has not been built')
        return helper
    return module.NativeHooks('python')


def engine():
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x1000, 0x1000)
    uc.mem_write(0x1000, struct.pack('<II', 0xE5901000, 0xEAFFFFFD))  # LDR; B loop
    uc.reg_write(UC_ARM_REG_R0, 0x4000)
    return uc


def test_original_loads_run_with_finite_callback_budget_and_count_survives_miss(helper):
    uc, reads = engine(), []
    cache = None

    def read(uc, offset, width, data):
        assert not cache.active
        reads.append((offset, width, cache._state.skipped))
        if len(reads) == 1:
            cache.arm(offset, width, 0xCAFE, uc.reg_read(UC_ARM_REG_PC), uc.reg_read(UC_ARM_REG_CPSR), 2,
                      address_register=UC_ARM_REG_R0)
        return 0xCAFE if len(reads) == 1 else 0xBEEF

    cache = helper.map_mmio(uc, 0x4000, 0x1000, read, lambda *args: None)
    assert cache.backend == ('native' if helper.cached_mmio_available else 'python')
    uc.emu_start(0x1000, 0x1008, count=8)
    assert reads == [(0, 4, 0), (0, 4, 2)]
    assert uc.reg_read(UC_ARM_REG_R1) == 0xBEEF
    assert not cache.active and cache.drain() == 2 and cache.drain() == 0
    cache.close()
    cache.close()
    with pytest.raises(RuntimeError, match='closed'):
        cache.arm(0, 4, 0, 0x1000, 0x13, 2, address_register=UC_ARM_REG_R0)


@pytest.mark.parametrize('mismatch', ['pc', 'cpsr_flags', 'cpsr_mode', 'width', 'offset'])
def test_any_context_or_transaction_mismatch_falls_back_and_disarms(helper, mismatch):
    uc, calls = engine(), []
    cache = helper.map_mmio(uc, 0x4000, 0x1000,
                           lambda *args: calls.append(args[1:3]) or 19, lambda *args: None)
    uc.reg_write(UC_ARM_REG_PC, 0x1000)
    cpsr = uc.reg_read(UC_ARM_REG_CPSR)
    cache.arm(0, 4, 7, 0x1000, cpsr, 20, address_register=UC_ARM_REG_R0)
    if mismatch == 'pc':
        uc.reg_write(UC_ARM_REG_PC, 0x1004)
    elif mismatch == 'cpsr_flags':
        uc.reg_write(UC_ARM_REG_CPSR, cpsr ^ 0x80000000)
    elif mismatch == 'cpsr_mode':
        uc.reg_write(UC_ARM_REG_CPSR, (cpsr & ~0x1F) | 0x12)
    width, offset = (2, 0) if mismatch == 'width' else (4, 4 if mismatch == 'offset' else 0)
    value = int.from_bytes(uc.mem_read(0x4000 + offset, width), 'little')
    assert value == 19 and calls == [(offset, width)]
    assert not cache.active and cache.drain() == 0
    cache.close()


def test_write_disarms_before_guarded_original_callback_but_retains_read_count(helper):
    uc, writes = engine(), []
    cache = None

    def write(uc, offset, width, value, data):
        writes.append((offset, width, value, cache.active, cache.drain()))

    cache = helper.cached_mmio_read(uc, 0x4000, 0x1000, lambda *args: 0, write)
    uc.reg_write(UC_ARM_REG_PC, 0x1000)
    cache.arm(0, 4, 9, 0x1000, uc.reg_read(UC_ARM_REG_CPSR), 10, address_register=UC_ARM_REG_R0)
    uc.emu_start(0x1000, 0x1008, count=4)
    uc.mem_write(0x4000, struct.pack('<I', 0x55))
    assert writes == [(0, 4, 0x55, False, 2)]
    assert not cache.active and cache.drain() == 0
    cache.close()


def test_rearm_preserves_undrained_count_and_can_run_thumb(helper):
    uc = engine()
    uc.mem_write(0x1000, bytes.fromhex('0168fde7'))  # Thumb LDR r1,[r0]; B loop
    uc.reg_write(UC_ARM_REG_PC, 0x1000)
    uc.reg_write(UC_ARM_REG_CPSR, uc.reg_read(UC_ARM_REG_CPSR) | 0x20)
    cache = helper.map_mmio(uc, 0x4000, 0x1000, lambda *args: 31, lambda *args: None)
    cpsr = uc.reg_read(UC_ARM_REG_CPSR)
    cache.arm(0, 4, 17, 0x1000, cpsr, 10, address_register=UC_ARM_REG_R0)
    uc.emu_start(0x1001, 0x1004, count=4)
    cache.arm(0, 4, 18, 0x1000, cpsr, 10, address_register=UC_ARM_REG_R0)
    uc.emu_start(0x1001, 0x1004, count=4)
    assert uc.reg_read(UC_ARM_REG_R1) == 18 and cache.drain() == 4
    cache.close()


@pytest.mark.parametrize('callback', ['read', 'write'])
@pytest.mark.parametrize('exception', [RuntimeError, KeyboardInterrupt])
def test_callback_exceptions_retain_unicorn_guard_and_stop(helper, callback, exception):
    uc = engine()
    uc.mem_write(0x1000, struct.pack('<II', 0xE5901000 if callback == 'read' else 0xE5801000, 0xE2811001))

    def failed(*args):
        raise exception('cached MMIO sentinel')

    cache = helper.map_mmio(uc, 0x4000, 0x1000,
                           failed if callback == 'read' else lambda *args: 0,
                           failed if callback == 'write' else lambda *args: None)
    uc.reg_write(UC_ARM_REG_R1, 5)
    with pytest.raises(exception, match='cached MMIO sentinel'):
        uc.emu_start(0x1000, 0x1008, count=2)
    assert not cache.active
    cache.close()


def test_armed_callback_state_survives_collection_until_mapping_is_removed(helper):
    uc = engine()
    cache = helper.map_mmio(uc, 0x4000, 0x1000, lambda *args: 5, lambda *args: None)
    uc.reg_write(UC_ARM_REG_PC, 0x1000)
    cache.arm(0, 4, 11, 0x1000, uc.reg_read(UC_ARM_REG_CPSR), 10, address_register=UC_ARM_REG_R0)
    del cache
    gc.collect()
    uc.emu_start(0x1000, 0x1008, count=4)
    assert uc.reg_read(UC_ARM_REG_R1) == 11
    uc.mem_unmap(0x4000, 0x1000)
    assert (0x4000, 0x5000) not in uc._mmio_callbacks


def test_old_native_helper_retains_full_python_cache_fallback():
    helper = module.NativeHooks('python')
    helper.library = SimpleNamespace()
    uc = engine()
    cache = helper.map_mmio(uc, 0x4000, 0x1000, lambda *args: 5, lambda *args: None)
    assert cache.backend == 'python' and helper.snapshot()['cached_mmio'] == 'python'
    uc.emu_start(0x1000, 0x1008, count=2)
    assert uc.reg_read(UC_ARM_REG_R1) == 5
    cache.close()


def test_non_arm_engine_cannot_use_fixed_width_arm_register_guards():
    from unicorn import UC_ARCH_X86, UC_MODE_64
    helper = module.NativeHooks('python')
    with pytest.raises(ValueError, match='ARM engine'):
        helper.map_mmio(Uc(UC_ARCH_X86, UC_MODE_64), 0x4000, 0x1000, lambda *args: 0, lambda *args: None)


def test_arm7_unaligned_backend_fragments_cannot_consume_cached_aligned_read(helper):
    cpu = UnicornCPU(native_hooks=helper.mode if helper.mode == 'python' else 'native')
    cpu.uc.mem_map(0x1000, 0x1000)
    cpu.uc.mem_write(0x1000, struct.pack('<I', 0xE5931008))  # Original LDR r1,[r3,#8].
    cpu.set_reg(3, 0x3FF9)
    reads = []
    cache = helper.map_mmio(cpu.uc, 0x4000, 0x1000,
        lambda uc, offset, width, data: reads.append((offset, width, cpu.suppress_mmio_read)) or
        (0 if cpu.suppress_mmio_read else 0x44332211), lambda *args: None)
    cpu.branch(0x1000)
    cache.arm(0, 4, 0xDEADBEEF, 0x1000, cpu.cpsr, 20,
              address_register=UC_ARM_REG_R3, address_addend=8)
    cpu.run(1)
    assert cpu.reg(1) == 0x11443322
    assert reads and cache.drain() == 0 and not cache.active
    assert cpu.unaligned_loads == 1
    cache.close()


@pytest.mark.parametrize('fields', [
    {'width':3}, {'width':True}, {'offset':1}, {'offset':0x1000}, {'value':-1},
    {'value':1 << 32}, {'pc':0x1002}, {'cpsr':1 << 32}, {'limit':0}, {'limit':True},
    {'address_register':None}, {'address_register':9999}, {'address_addend':1 << 32},
])
def test_invalid_authorization_is_rejected_without_arming(helper, fields):
    cache = helper.map_mmio(engine(), 0x4000, 0x1000, lambda *args: 0, lambda *args: None)
    values = dict(offset=0, width=4, value=7, pc=0x1000, cpsr=0x13, limit=3,
                  address_register=UC_ARM_REG_R0)
    values.update(fields)
    with pytest.raises(ValueError):
        cache.arm(**values)
    assert not cache.active
    cache.close()
