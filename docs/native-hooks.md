# Optional native CPU observers

The Windows packages include a small DLL built from `src/w5200/native/hooks.c`.
It reduces Python callback overhead without replacing guest instructions or
changing ARM7 load behavior:

- The memory-read filter enters Python only when `size > 1` and the guest address
  is not a multiple of that size. All unaligned decoding, rotation, scoped
  halfword validation, MMIO cancellation and traps remain in `cpu.py`.
- The block observer retains the last 32 `[address, size]` records in their
  original order. A snapshot is read on the emulation thread while the CPU is
  stopped. This removes the Python call for every translated block.

The native filter calls Unicorn's existing exception-guarded callback wrapper.
Callback exceptions still stop the CPU and propagate from `emu_start`. The DLL,
callback and ring storage stay alive until Unicorn removes the associated hook.
Neither observer reads or mutates guest registers, memory, firmware, or devices.

## Building

From the project directory:

```powershell
.\.venv\Scripts\python.exe scripts/build_native_hooks.py
.\scripts\build.ps1 debug
```

The build script discovers an existing MSVC x64 compiler and linker. It does not
install a toolchain. The DLL needs no C runtime, Python headers, Windows SDK
libraries or Unicorn import library. `build/native/build.json` records compiler
paths, exact arguments, and source/DLL hashes. `/Brepro` enables deterministic
compiler and linker output. A matching ABI, source hash, DLL hash and DLL size
allow reuse of the existing build, including while another emulator process
has it loaded. Changed or incomplete artifacts are rebuilt. The packaged DLL resides under
`_internal/w5200/native/w5200_native.dll`.

Source runs find the generated helper in `build/native`. On other platforms or
when it is missing/incompatible, `native_hooks="auto"` preserves the complete
Python implementation. `native_hooks="python"` explicitly selects that path;
`native_hooks="native"` requires the DLL and reports an actionable failure when
it cannot be loaded. Runtime snapshots report the selected backend and any
fallback reason. Architectural CPU snapshots remain unchanged.

## Verification

`tests/test_cpu.py` runs the existing 50 CPU regressions under each available
backend. Additional tests verify fallback, alignment filtering, exceptions,
callback lifetime, ring wrap order, 64-bit addresses, and equality with actual
Unicorn block callbacks. Together these checks passed 114 tests on this host.

The initial isolated 6-million-instruction ARM load/store loop took a median
2.088 seconds with the Python alignment filter and 0.313 seconds with the native
filter (6.68 times faster for that workload). This synthetic result measures the
alignment hook only; end-to-end phone performance also depends on RTOS observers,
MMIO and rendering. The prototype and its benchmark are retained under
`scripts/perf-native` for comparison.
