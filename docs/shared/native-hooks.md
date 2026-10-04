# Optional native CPU observers

Windows packages built with a local MSVC x64 toolchain or explicitly selected
Zig include a small DLL built from `src/w5200/native/hooks.c`. Builds without a
toolchain use the supported Python observer fallback; each release identifies
which backend it includes.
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

The default build script discovers an existing MSVC x64 compiler and linker.
Alternatively, supply an already downloaded/extracted Zig executable explicitly.
The portable build uses Zig 0.14.1, targeting `x86_64-windows-msvc` with `zig cc`
and its `lld-link` subcommand:

```powershell
.\.venv\Scripts\python.exe scripts/build_native_hooks.py --zig .\build\tools\zig-0.14.1\ziglang\zig.exe
.\scripts\build.ps1 debug
.\scripts\build.ps1 release
```

Download or extract the compiler separately; neither build script downloads or
installs a toolchain. The example path is an ignored local tool directory, not
a compiler bundled with the emulator. An invalid explicit `--zig` path is an
error even with `--optional`. Omitting `--zig` keeps MSVC discovery as the default;
the packaging script can reuse a verified DLL previously built with either compiler.

The DLL needs no C runtime, Python headers, Windows SDK headers/libraries or
Unicorn import library. Zig compilation explicitly disables standard include
and library paths; linking uses `/NOENTRY` and `/NODEFAULTLIB`.
`build/native/build.json` records compiler paths, selected target, exact
arguments, source/DLL hashes and the Zig version when selected. MSVC compilation
and both linkers use `/Brepro`. A matching ABI, source hash, DLL hash and DLL size
allow reuse of the existing build, including while another emulator process
has it loaded. Changed or incomplete artifacts are rebuilt. The packaged DLL resides under
`_internal/w5200/native/w5200_native.dll`.

Source runs find the generated helper in `build/native`. On other platforms or
when it is missing/incompatible, `native_hooks="auto"` preserves the complete
Python implementation. `native_hooks="python"` explicitly selects that path;
`native_hooks="native"` requires the DLL and reports an actionable failure when
it cannot be loaded. Runtime snapshots report the selected backend and any
fallback reason. Architectural CPU snapshots remain unchanged.

## Explicit pending-consumer groups

`CoreMachine(grouped_pending_hooks=True)` optionally installs one native
instruction observer before the memory bus and later code observers. Its
independently armed consumers run in registration order; each checks the live
mask, so an earlier consumer can arm or disarm a later consumer for the same
instruction. The default is separate observers. The OT-715 opts in; LG W5200
and bare cores retain their existing default. Older DLLs and the Python backend
use separate observers even when a group is requested.

This API has an explicit stop contract: **a consumer must call the live
`uc.emu_stop` supplied during its callback**. Cached pre-dispatch or class-level
methods, direct native stops, and a replacement method called before the
callback returns bypass the group marker. Universal stop equivalence to
separate hooks is not provided. The four OT consumers satisfy this contract.
Callback errors suppress later consumers and retain Unicorn's original
exception propagation. Recursive `emu_start` and nested grouped dispatch are
rejected. Temporary method wrappers restore class or instance lookup exactly;
a persistent replacement installed by the consumer is retained afterward.

Groups permit 32 registrations for their lifetime. Closed slots are not reused,
and callback storage remains retained until the whole group is closed. Member
registration and whole-group close require execution to be paused. Native
handles, active flags and callback storage are transient; complete save-state
loading constructs fresh observers and rearms work from restored device state.
No instruction, peripheral deadline, IRQ, or guest clock is advanced by grouping.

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
