import ctypes
from collections import deque
import gc
import struct
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_BLOCK
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1
from w5200.cpu import UnicornCPU
from w5200 import native_hooks as module


@pytest.fixture
def native():
    helper = module.NativeHooks("auto")
    if not helper.available:
        pytest.skip("optional native hook DLL has not been built on this host")
    return helper


def engine():
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x1000, 0x2000)
    uc.mem_write(0x1000, struct.pack('<III', 0xE5901000, 0xE2811001, 0xEAFFFFFC))
    uc.mem_write(0x2000, bytes.fromhex('1122334455667788'))
    uc.reg_write(UC_ARM_REG_R0, 0x2000)
    return uc


@pytest.mark.parametrize("mode", ["wrong", None, "AUTO"])
def test_invalid_backend_selection(mode):
    with pytest.raises(ValueError, match="native_hooks"):
        module.NativeHooks(mode)


def test_explicit_python_does_not_load_library(monkeypatch):
    def unexpected():
        raise AssertionError("Python backend tried to load a DLL")
    monkeypatch.setattr(module, "_load_library", unexpected)
    cpu = UnicornCPU(native_hooks="python")
    assert cpu.native_hooks.snapshot()["alignment"] == "python"
    assert cpu.native_hooks.block_history(cpu.uc) is None


@pytest.mark.parametrize("error", [OSError("missing library"), ValueError("wrong ABI"), AttributeError("missing export")])
def test_auto_fallback_preserves_arm7_rotation(monkeypatch, error):
    def unavailable():
        raise error
    monkeypatch.setattr(module, "_load_library", unavailable)
    cpu = UnicornCPU(native_hooks="auto")
    cpu.uc.mem_map(0x1000, 0x2000)
    cpu.uc.mem_write(0x1000, struct.pack('<I', 0xE5901000))
    cpu.uc.mem_write(0x2000, bytes.fromhex('1122334455667788'))
    cpu.set_reg(0, 0x2001)
    cpu.branch(0x1000)
    cpu.run(1)
    assert cpu.reg(1) == 0x11443322
    assert cpu.native_hooks.snapshot()["fallback_reason"] == str(error)
    with pytest.raises(RuntimeError, match="Native hooks required but unavailable"):
        module.NativeHooks("native")


def test_disabled_alignment_is_reported(native):
    cpu = UnicornCPU(arm7_unaligned=False, native_hooks="native")
    assert cpu.alignment_hook is None
    assert cpu.native_hooks.snapshot()["alignment"] == "disabled"


def test_filter_forwards_only_misaligned_reads(native):
    calls = []
    @module.binding.HOOK_MEM_ACCESS_CFUNC
    def callback(uc, access, address, size, value, user):
        calls.append((access, address, size, value))
    cases = [(address, size) for address in range(0x2000, 0x2010)
             for size in (-1, 0, 1, 2, 3, 4, 8)]
    for address, size in cases:
        native.library.w5200_alignment_filter(None, 16, address, size, 123,
            ctypes.cast(callback, ctypes.c_void_p))
    assert calls == [(16, address, size, 123) for address, size in cases
                     if size > 1 and address % size]


@pytest.mark.parametrize("exception", [RuntimeError, KeyboardInterrupt])
def test_native_callback_exception_propagates_and_stops(native, exception):
    uc = engine()
    uc.reg_write(UC_ARM_REG_R0, 0x2001)
    def callback(*args):
        raise exception("hook sentinel")
    native.alignment_hook(uc, callback)
    with pytest.raises(exception, match="hook sentinel"):
        uc.emu_start(0x1000, 0, count=10)
    assert uc.reg_read(UC_ARM_REG_R1) == 0


def test_native_callback_lifetime_survives_collection(native):
    uc = engine()
    uc.reg_write(UC_ARM_REG_R0, 0x2001)
    calls = []
    def callback(*args):
        calls.append(args[2])
        args[0].emu_stop()
    handle = native.alignment_hook(uc, callback)
    del callback
    gc.collect()
    uc.emu_start(0x1000, 0, count=1)
    assert calls == [0x2001]
    uc.hook_del(handle)
    assert handle not in uc._callbacks


def test_ring_empty_wrap_order_and_64_bit_addresses(native):
    history = module.NativeBlockHistory()
    expected = deque(maxlen=32)
    assert list(history) == []
    for i in range(103):
        address, size = 0x100000000 + i * 8, 4 + i % 4
        native.library.w5200_block_history(None, address, size, ctypes.byref(history._ring))
        expected.append([address, size])
        assert list(history) == list(expected)
        assert len(history) == min(i + 1, 32)
        assert history.total_blocks == i + 1


def test_native_and_python_block_history_match_actual_execution(native):
    uc = engine()
    expected = deque(maxlen=32)
    seen = []
    def callback(uc, address, size, user):
        expected.append([address, size])
        seen.append(address)
    uc.hook_add(UC_HOOK_BLOCK, callback)
    history = native.block_history(uc)
    gc.collect()
    uc.emu_start(0x1000, 0, count=300)
    assert len(history) == 32
    assert list(history) == list(expected)
    assert history.total_blocks == len(seen)
    assert native.snapshot()["block_history"] == "native"
    assert native.snapshot()["total_blocks"] == len(seen)
    with pytest.raises(RuntimeError, match="already installed"):
        native.block_history(uc)
    before = list(history)
    uc.hook_del(history.hook)
    uc.emu_start(0x1000, 0, count=100)
    assert list(history) == before
