# Optional native CPU observers

Windows packages built with a local MSVC x64 toolchain or explicitly selected
Zig include a small DLL built from `src/w5200/native/hooks.c`. Builds without a
toolchain use the supported Python observer fallback; each release identifies
which backend it includes.
It reduces Python callback overhead without replacing guest instructions or
changing ARM7 load behavior:

- The memory-read filter enters Python only when `size > 1` and the guest address
  is not a multiple of that size. All unaligned decoding, rotation, scoped
  halfword validation, MMIO cancellation and traps remain in `phoneemu.cpu`.
- The block observer retains the last 32 `[address, size]` records in their
  original order. A snapshot is read on the emulation thread while the CPU is
  stopped. This removes the Python call for every translated block.

The native filter calls Unicorn's existing exception-guarded callback wrapper.
Callback exceptions still stop the CPU and propagate from `emu_start`. The DLL,
callback and ring storage stay alive until Unicorn removes the associated hook.
Neither observer reads or mutates guest registers, memory, firmware, or devices.

## Optional host audio arithmetic

The same ABI1 library may provide `phoneemu_audio_mix_segment` and
`phoneemu_audio_quantize`. `phoneemu.audio.additive` supplies bounded oscillator
records, recomputes phase/envelope origins every 2,048 samples and at each
transition, mixes in double precision, and saturates signed16 with ties-to-even
rounding. This is generic host computation: no device defaults, guest memory,
clock, IRQ or completion response enters the helper. The original observer
exports and ABI remain unchanged; an older/missing DLL uses the complete Python
renderer. Device-level instruments and resource authorization remain in OT code.

All 24 original OT SEQ scores are compared against their Python renderer within
one signed16 unit. Selected full scores are byte-identical. Short program8 and
startup rendering continue through their original implementation. Pure synthesis
benchmarks and whole-phone measurements are reported separately in
[OT host audio evidence](../devices/alcatel-ot715/ot715-melody-host-output.md).

## Building

From the project directory:

```powershell
.\.venv\Scripts\python.exe scripts/build_native_hooks.py
.\scripts\build.ps1 debug
```

The default build script discovers an existing MSVC x64 compiler and linker.
Alternatively, supply an already downloaded/extracted Zig executable explicitly.
The recorded portable build used Zig 0.14.1. The builder targets
`x86_64-windows-msvc` with `zig cc` and its `lld-link` subcommand:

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

The packaging script's `-Zig` option selects the independent OT VOX decoder
compiler. It does not pass that path to this observer builder; build the
observer DLL explicitly first when using Zig for it. The VOX codec has its own
library, ABI and source/output metadata; see [package builds](build-packages.md).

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

## Explicit exact-address dispatch

`CoreMachine(sparse_code_hooks=True)` optionally installs one native code
observer before later ordinary code observers. Exact `UC_HOOK_CODE` registrations
with equal integer `begin`/`end` addresses use a sorted native address table,
preserving the original Python callbacks, user data and registration order at
each PC. Other ranges and hook types still use Unicorn. OT-715 opts in;
LG W5200 and bare cores retain the default separate registrations. OT's
`sparse_code_hooks=False` constructor option permits a controlled comparison.
Older helpers and the Python backend retain separate registrations.

This is an explicit ordering contract: matching exact-address callbacks run
before later ordinary code observers. It does not preserve arbitrary
interleaving with range hooks. Callbacks may delete their own or later exact
registrations and add a callback at the current PC; active flags and linked
nodes preserve those live changes. Returned tokens belong to the engine and
are deleted through its public `hook_del`, rather than passed to native FFI.
The adapter retains Unicorn's public `hook_add` argument validation.

Stops must use the live supplied `uc.emu_stop`, with the same bounded stop
contract described for pending groups above. Cached/class/direct-native stops,
or a replacement called before the callback returns, bypass the dispatcher
marker. Recursive `emu_start` and whole-dispatcher close during callbacks are
rejected. Exceptions suppress later matching callbacks and propagate through
Unicorn's existing guarded wrapper; persistent method replacements survive
temporary-wrapper cleanup. Registrations retain callback storage until close;
limits are 1,024 distinct addresses and 4,096 callbacks per dispatcher lifetime.
Complete states reconstruct fresh host hooks; no dispatcher state is serialized.

The optional instruction meter is disabled by default. It records admissions
after matching callbacks, plus the last seen PC/size and whether that instruction
was admitted. A pending-group stop before the sparse observer publishes a
non-admitted boundary. Admissions are still pre-instruction events: later MMIO
aborts and CPU compatibility corrections require separate reconciliation and
must not be reported blindly as committed instructions. Metering adds no
Python callback for ordinary instructions.

The optional `WorkMeter` reconciles final aborted attempts and completed CPU
compatibility operations separately. A scoped Thumb BX PC completes without a
native admission; its completion-counter delta supplies that one retirement.
An admitted, software-completed unaligned LDR PC remains completed even when
it branches back to its own address. These counters are diagnostic only and
neither change CPU execution nor determine a phone's timing budget.

## Verification

The counts and timings below describe the initial observer implementation
checkpoint. They do not report a new test of the current checkout. Later OT
observer, polling, audio and work-meter checks are recorded with their
[device evidence](../devices/alcatel-ot715/README.md).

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
