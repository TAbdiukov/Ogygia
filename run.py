"""Ogygia launcher and native runtime packaging self-test."""
import sys
from pathlib import Path


def windows_cfg_enabled():
    if sys.platform != 'win32':
        return False
    import ctypes
    policy=ctypes.c_uint32()
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    kernel.GetProcessMitigationPolicy.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p,ctypes.c_size_t]
    kernel.GetProcessMitigationPolicy.restype=ctypes.c_int
    if not kernel.GetProcessMitigationPolicy(kernel.GetCurrentProcess(),7,ctypes.byref(policy),ctypes.sizeof(policy)):
        raise OSError(ctypes.get_last_error(),'Cannot query Windows process CFG policy')
    return bool(policy.value & 1)


def python_jit_probe():
    if not sys._jit.is_enabled():
        return False
    is_active = sys._jit.is_active
    seen = False
    # Keep the hot loop branch independent of whether the JIT has compiled it.
    for _ in range(100_000):
        seen |= is_active()
    return seen


def runtime_self_test(require_python_jit=False):
    jit_active = python_jit_probe()
    if require_python_jit and not jit_active:
        print('The CPython JIT did not execute the runtime self-test loop.', file=sys.stderr)
        return 1
    # Source self-tests run before launch() adds src. Frozen imports use the
    # collected package; do not depend on the caller's cwd or PYTHONPATH.
    if not getattr(sys, 'frozen', False):
        source = str(Path(__file__).resolve().parent / 'src')
        if source not in sys.path:
            sys.path.insert(0, source)
    import json
    import struct
    import unicorn
    from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R3,UC_ARM_REG_PC,UC_CPU_ARM_TI925T
    engine=unicorn.Uc(unicorn.UC_ARCH_ARM,unicorn.UC_MODE_ARM)
    engine.ctl_set_cpu_model(UC_CPU_ARM_TI925T)
    engine.mem_map(0x1000,0x1000)
    engine.mem_map(0x1000000,0x100000)
    engine.mem_map(0x8000000,0x100000)
    engine.mem_write(0x1000,struct.pack('<5I',0xE4912004,0xE4802004,0xE1500003,0x3AFFFFFB,0xEAFFFFFE))
    expected=b'abcdefgh'*(0x100000//8)
    engine.mem_write(0x1000000,expected)
    for register,value in [(UC_ARM_REG_R0,0x8000000),(UC_ARM_REG_R1,0x1000000),(UC_ARM_REG_R3,0x8100000),(UC_ARM_REG_PC,0x1000)]:
        engine.reg_write(register,value)
    engine.hook_add(unicorn.UC_HOOK_MEM_READ,lambda *args:None)
    engine.hook_add(unicorn.UC_HOOK_BLOCK,lambda *args:None)
    for _ in range(12):
        engine.emu_start(engine.reg_read(UC_ARM_REG_PC),0,count=100000)
    if bytes(engine.mem_read(0x8000000,len(expected))) != expected:
        raise RuntimeError('Native runtime copy self-test failed')
    from ot715.vox_codec import decode, ENGINE_POLICY, PACKING
    # One valid no-DTX good-speech HR frame exercises the generated library,
    # ABI, original packing and PCM extent without a phone or firmware image.
    vox = decode((bytes(14),), (0x0200,))
    if (vox.sample_rate != 8000 or vox.sample_count != 160 or len(vox.pcm) != 320
            or vox.engine_policy != ENGINE_POLICY or vox.packing != PACKING):
        raise RuntimeError('Native VOX decoder self-test failed')
    print(json.dumps(dict(runtime_self_test='passed',frozen=bool(getattr(sys,'frozen',False)),
                          python=sys.version.split()[0],unicorn=unicorn.__version__,windows_cfg=windows_cfg_enabled(),
                          python_jit_available=sys._jit.is_available(),python_jit_enabled=sys._jit.is_enabled(),
                          python_jit_active=jit_active,
                          quanta=12,instructions=1200000,copied_bytes=len(expected),
                          vox_decoder=vox.metadata())))
    return 0


def launch():
    if sys.implementation.name != 'cpython' or sys.version_info[:2] != (3, 15):
        print('Ogygia requires CPython 3.15.', file=sys.stderr)
        return 1
    if windows_cfg_enabled():
        print("Unicorn 2.1.4 is incompatible with the Ogygia launcher's Windows Control Flow Guard policy. "
              "Rebuild with scripts/build.ps1 without changing system-wide protection settings.", file=sys.stderr)
        return 1
    args = sys.argv[1:]
    if args in (['--runtime-self-test'], ['--runtime-self-test', '--require-python-jit']):
        return runtime_self_test(require_python_jit='--require-python-jit' in args)
    sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
    from w5200.cli import main
    return main()


if __name__=='__main__':
    raise SystemExit(launch())
