"""Isolated prototype. Does not modify emulator production modules."""
import ctypes
import json
from pathlib import Path
import statistics
import struct
import sys
import time
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from unicorn import UcError, UC_HOOK_MEM_READ
from unicorn.unicorn_py3 import unicorn as binding
from w5200.cpu import UnicornCPU

LIBRARY = ROOT / "build" / "perf-native" / "alignment_filter.dll"

def replace_alignment(cpu):
    lib = ctypes.CDLL(str(LIBRARY))
    lib.w5200_alignment_abi.restype = ctypes.c_uint
    assert lib.w5200_alignment_abi() == 1
    lib.w5200_alignment_filter.restype = None
    lib.w5200_alignment_filter.argtypes = [ctypes.c_void_p, ctypes.c_int,
        ctypes.c_uint64, ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
    uc = cpu.uc
    old_handle = cpu.alignment_hook
    old_wrapper = uc._callbacks[old_handle]
    handle = binding.uc_hook_h()
    status = binding.uclib.uc_hook_add(uc._uch, ctypes.byref(handle),
        UC_HOOK_MEM_READ, lib.w5200_alignment_filter,
        ctypes.cast(old_wrapper, ctypes.c_void_p),
        ctypes.c_uint64(1), ctypes.c_uint64(0))
    if status:
        raise UcError(status)
    # Keep the DLL and the existing exception-guarded Python wrapper alive.
    uc._callbacks[handle.value] = (lib, old_wrapper)
    uc.hook_del(old_handle)
    cpu.alignment_hook = handle.value
    return cpu

def make_cpu(native=False, compatible=True):
    cpu = UnicornCPU(arm7_unaligned=compatible, native_hooks="python")
    cpu.uc.mem_map(0x1000, 0x2000)
    cpu.uc.mem_write(0x1000, struct.pack('<IIII',
        0xE5901000, 0xE2811001, 0xE5801000, 0xEAFFFFFB))
    cpu.uc.mem_write(0x2000, bytes.fromhex('1122334455667788'))
    cpu.set_reg(0, 0x2000)
    cpu.branch(0x1000)
    if native:
        replace_alignment(cpu)
    return cpu

def verify():
    for offset in (1, 2, 3):
        reference = make_cpu()
        native = make_cpu(True)
        for cpu in (reference, native):
            cpu.set_reg(0, 0x2000+offset)
            cpu.run(1)
        assert reference.snapshot() == native.snapshot()
        assert reference.last_compatibility_event == native.last_compatibility_event
    # An exception raised through the native wrapper must emerge from emu_start.
    reference = make_cpu()
    old = reference.alignment_hook
    reference.uc.hook_del(old)
    def fail(*args):
        raise RuntimeError('sentinel callback error')
    reference.alignment_hook = reference.uc.hook_add(UC_HOOK_MEM_READ, fail)
    replace_alignment(reference)
    reference.set_reg(0, 0x2001)
    try:
        reference.run(1)
    except RuntimeError as e:
        assert str(e) == 'sentinel callback error'
    else:
        raise AssertionError('callback exception was swallowed')

def benchmark():
    verify()
    cases = {'python_filter': (False, True), 'native_filter': (True, True),
             'no_hook_control': (False, False)}
    results = {}
    for name, (native, compatible) in cases.items():
        samples=[]
        for _ in range(3):
            cpu = make_cpu(native, compatible)
            start=time.perf_counter()
            cpu.run(6000000)
            samples.append(time.perf_counter()-start)
            assert int.from_bytes(cpu.uc.mem_read(0x2000,4),'little') == 0x44332211 + 1500000
        results[name]={'seconds':samples,'median_seconds':statistics.median(samples)}
    results['speedup'] = results['python_filter']['median_seconds']/results['native_filter']['median_seconds']
    print(json.dumps(results,indent=2))
    output = ROOT / 'artifacts' / 'shared' / 'perf-native-alignment'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'benchmark.json').write_text(json.dumps(results,indent=2))
if __name__ == '__main__':
    benchmark()
