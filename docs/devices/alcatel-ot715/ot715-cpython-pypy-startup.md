# OT-715 CPython/PyPy headless startup, 26 October 2026

The current CPython setup starts OT-715 faster than the supplied PyPy setup in
this experiment. Median reset-to-visible-Home time is **60.941 s on CPython**
versus **97.714 s on PyPy**: PyPy takes **1.603x as long**, or 60.3% more time.
With the optional CPython LCD companion disabled in both, CPython's median is
**56.287 s** and PyPy takes **1.736x as long**. These measurements do not support
switching this backend to PyPy for faster startup.

## Results

The quiet comparison uses **nine firmware runs**, three per setup, all headless and
sequential. All nine returned exit code 0 and `native_boot_complete`; there were
no failed, timed-out, discarded or additional warm-up firmware runs. Seconds:

| Run | Setup | Home wall | Home process CPU |
| ---: | --- | ---: | ---: |
| 1 | CPython, current LCD companion | 64.512 | 61.891 |
| 2 | CPython, LCD fallback | 56.287 | 55.703 |
| 3 | PyPy, LCD fallback | 99.043 | 97.172 |
| 4 | CPython, LCD fallback | 52.581 | 52.062 |
| 5 | PyPy, LCD fallback | 96.541 | 95.203 |
| 6 | CPython, current LCD companion | 52.504 | 52.078 |
| 7 | PyPy, LCD fallback | 97.714 | 96.359 |
| 8 | CPython, current LCD companion | 60.941 | 58.438 |
| 9 | CPython, LCD fallback | 60.181 | 58.484 |

| Setup | Median Home wall | Home wall range | Median Home CPU | Median loading | Median whole process |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPython, current LCD companion | 60.941 | 52.504–64.512 | 58.438 | 0.857 | 63.742 |
| CPython, LCD fallback | 56.287 | 52.581–60.181 | 55.703 | 0.716 | 59.127 |
| PyPy, LCD fallback | 97.714 | 96.541–99.043 | 96.359 | 4.223 | 104.107 |

The CPython fallback median is 7.6% lower than current CPython in this sample,
but their ranges overlap substantially. Three samples per setup with uncontrolled
host variation do not establish a reliable companion speedup or slowdown.
The slow initial CPython run is retained. Every PyPy sample takes longer than
every CPython sample in either group; PyPy's higher process CPU time accompanies
its higher wall time. This remains a bounded startup comparison, without a
claim of statistical significance or performance on other workloads/hosts.

## Completion and equivalence checks

All nine Home observations occur at **11,008 quanta / 11,008 device ticks**,
**1,231 frame events**, or **6.350769 compatibility seconds**. This modeled
time is identical across setups and is not recovered physical handset timing.

The analysis passes exact equality checks for complete saved CPU banks, every
mapped-memory hash and NOR hash. All recorded final-state fields also match
after removing only the three per-run output paths `flash.path`,
`host_audio.wav_path` and `sound_diagnostics.log`. The entire startup-stage
record, including selector history, native calibration and terminal view,
matches after removing host wall/process-CPU timestamps. Configurations,
firmware/source/helper identities and unchanged-source checks match throughout.

The complete LCD-port byte stream has SHA-256
`3103ac47d095f0f57d728bb3600814940362a03356996f02256a850506350984`.
All nine startup WAVs contain 67,294 frames and have SHA-256
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`.
Each run retains eight startup packets and one acknowledgement, STOP, release
and cleanup completion. Equivalence covers the recorded startup endpoint;
it does not establish all future emulator behavior or GUI compatibility.

## Follow-up CPython startup profile

The subsequent bottleneck investigation uses **one additional headless boot**,
bringing the session total to **ten firmware attempts**. It runs the same frozen
current-CPython setup with `--profile-stage all`; all other configuration is
unchanged. It completes successfully and matches the quiet boot's complete
CPU/RAM/NOR identity, normalized final state, guest-stage record and startup WAV.
No PyPy profiling run or further firmware run was made.

This instrumented run takes 123.672 s to Home / 120.141 process CPU seconds;
the profile accounts for 123.446 s and 91,736,793 function calls. Profiling adds
substantial overhead, especially to function-dense validation code. These are
attribution figures, not replacement startup timings or percentages of the
quiet 60.941 s result. Cumulative entries below overlap and must not be added.

| Profiled path | Calls | Cumulative seconds |
| --- | ---: | ---: |
| Unicorn-to-Python callback wrapper, including its children | 429,355 | 101.693 |
| IRQ-mask native-store permission renewal (`IRQMaskWrites._publish`) | 163,021 | 36.528 |
| OT-715 MMIO read path (`OT715Machine.device_read`) | 186,244 | 23.878 |
| Scalar-read rule learning (`learn_scalar_read`) | 73,176 | 8.631 |
| NOR mapped-byte restoration (`FlashBus.restore`) | 80,512 | 6.113 |
| CPU PC/CPSR access (`execution_position`) | 510,745 | 3.337 |

The largest current lead is **repeated validation around native accelerators**.
After eligible callbacks, `IRQMaskWrites` rechecks owners, method/property
identity, device routes, 28 routing entries and live scalar bounds. Its `_valid`
function runs 163,030 times, with 19.968 cumulative / 7.921 self seconds.
`NativeBitMaskStores.publish` then rechecks source types, pointer distinctness,
shadow-pointer aliasing and scalar bounds: 162,854 calls / 13.347 cumulative
seconds. Across the whole profile, `getattr` is called 16.23 million times and
`ctypes.addressof` 11.57 million times. These counts include other paths too.

**Read-cache rule discovery is another avoidable host cost candidate.** The
linear existing-poll-slot search inside `learn_scalar_read` alone takes 5.848 self
seconds. MMIO read handling also invokes DSP read-cache observation (11.407
cumulative seconds), polling/journal flushes and diagnostic history recording
(4.736 cumulative seconds). Detailed tracing is off; retaining the normal
bounded history still costs host work.

**Fresh NOR initialization remains material.** The guest completes 6,933 NOR
operations. Flash command writes and status reads can change mapped data and then
restore committed bytes before the next instruction. Restoration, alias
synchronization and translation invalidation account for the measured restore
path; its nested `write_code` path runs 69,513 times / 4.308 cumulative seconds.
The restore-call count is not a count of actual flash operations.

Unicorn's `emu_start` has 113.050 cumulative seconds, including callbacks, but
only 11.357 self seconds. That self bucket includes native ARM execution,
native filters and foreign-call overhead which this Python profiler cannot
separate. It must not be labelled pure ARM execution time. Display surface
refresh takes 0.436 cumulative seconds, and startup sequence synthesis 0.570;
those routines are much smaller leads in this headless profile.

## Interpreting PyPy's slowdown

Both interpreters use the same native ARM engine. PyPy changes the Python board
and binding layer, with frequent `ctypes` calls and C-to-Python callbacks.
PyPy's [performance guidance](https://pypy.org/performance.html#insider-s-point-of-view)
explicitly identifies slower `ctypes` execution and recommends CFFI/HPy paths
with JIT support. Its [FAQ](https://doc.pypy.org/faq.html#how-fast-is-pypy)
also describes JIT warm-up cost and the limited benefit to work already running
inside native libraries. The measured callback-heavy workload makes foreign
interface overhead a strong explanation; these sources do not measure this
emulator's exact cost split.

Fresh-process JIT warm-up can contribute, but its share was not measured.
The slowdown persists late in startup: median animation-end-to-Home time is
28.742 s on PyPy versus 16.796 s on current CPython. Constructor/import cost is
outside the measured Home interval. Disabling the CPython-only LCD companion
also leaves PyPy slower than CPython, so that helper alone does not explain the
gap. Pillow versions and Python language versions still differ. No per-function
PyPy attribution, GC/JIT-time split or isolated Pillow-cost claim is established.

The first optimization candidates are to amortize unchanged ownership/type/
pointer proofs with explicit invalidation, avoid repeated linear rule/poll searches,
and reduce callback and register/memory crossings. Live IRQ routing, original
instruction proofs, architectural ordering, error paths and observation
boundaries must remain enforced. No such implementation change is made here.

## Workload and measurement

The host is Windows 11 build 26200, Intel Core i7-8665U, four cores/eight
logical CPUs. Each sample is a new interpreter process executing the original
external KK188451 image from reset, with fresh isolated baseline NOR, the local
test SIM inserted and no input. This experiment launched no additional emulator,
test or build worker alongside the sequential measurements. Ordinary background
Windows activity and clock/thermal variation were not controlled.

The existing `scripts/measure_ot715_boot.py` measures from first PC0 execution
after loading to `home_visible`: the original Home routine must return to its
caller, its native view descriptor must be initialized, and LCD writes/pixels
must change from the live GRAM at Home entry. `native_boot_complete` also
requires startup sound completion, acknowledgement, cleanup and stream release.
Physical key acceptance is outside this benchmark.

All nine quiet runs select deterministic headless timing explicitly, `-O`, hash seed 0,
quantum 1000, work scale `1/2`, slice divisor 1, independent timer0, normal sound
diagnostics, guarded factory fallback and the existing native IRQ/read/store
filters. NOR deadline timing remains off. No window, host sound playback,
instruction meter, causal tracing, profiling, frame dumps, saved state restore
or warm-up boot is used. Startup PCM is still generated and captured headlessly.
Fresh-process PyPy JIT warm-up is part of the measured startup workload.

Loading is the tool's separately recorded constructor interval; it excludes
earlier module imports. Whole-process time includes imports, loading, execution,
final state hashing, output and teardown. Neither is added to the Home time.
The tool's final `stages.last` timestamp includes post-Home evidence work and
is not used as reset-to-Home time.

## Interpreter and helper scope

CPython uses the existing project environment, Python 3.14.7 and Pillow 12.3.0.
PyPy is the requested `C:\pypy3.12-v8.0.1-win64` distribution, version 8.0.1 /
Python 3.12.15, through the existing isolated environment
`artifacts/shared/ot756-pypy-20261025/venv/`. Its executable and runtime DLL
hashes match that base distribution. It uses Pillow 13.0.0 and has no pygame-ce;
see the [earlier environment evidence](../alcatel-ot756/pypy-and-performance.md).
No dependency pins or installed environments were changed for this experiment.

Both use Unicorn 2.1.4 with byte-identical Python ctypes bindings and engine
DLL. The experimental PyPy environment contains the earlier manual copy of
those bindings/DLL, rather than a new claim of ordinary `pip install .`
compatibility. No firmware, reference C or CPython extension module is copied
into that environment.

The optional OT-715 LCD replay companion uses CPython's object API through
`ctypes.PyDLL` and links `python3.lib`; the current loader has no interpreter
guard. It is enabled in the current-CPython group and deliberately unavailable
in both fallback groups by setting `OT715_LCD_OBSERVER_LIBRARY` to a nonexistent
file. PyPy never loads that CPython companion. The common C-ABI native CPU/MMIO
helper remains enabled for all groups. Separate-process preflight records and
checks these selections and identical Unicorn files without executing firmware.

The fallback groups reduce the companion difference, but Pillow participates
in image updates during startup and differs between environments. Python
language versions also differ. These are measurements of the available runtime
setups, not an isolated attribution to interpreter implementation, a steady-state
throughput result, a GUI/audio-output acceptance, or a physical clock estimate.

## Source and evidence identity

The measured backend is a frozen copy of the supplied working tree, including
pre-existing uncommitted OT-715/native-helper work. A detached worktree based on
`55ec90eb6e16331fc93debb3a253849448542843` receives those sources and the existing
helper builds before any run. The base commit alone does **not** describe the
measured code. The unrelated working-tree edits are preserved and are not part
of this documentation change.

| Input | SHA-256 |
| --- | --- |
| Frozen source tree, as hashed by the existing boot tool | `8cb1a4c0edfd37fdef6ff5841e52eb80a268cc4e014c864978997d2e6af2e0f5` |
| Tracked source diff against the base revision | `0915440c0ab85eb34fe8dcf4dd8bb8993e91efcfa02adb46c74af4f13903f6c3` |
| External 6 MiB firmware | `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462` |
| Common `w5200_native.dll` | `2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0` |
| CPython LCD companion | `e42c15bb78e064e9792fa693999473345ddc03ecf680f9f84cf6bc06a37eeabc` |

Both native builds' source hashes match their copied build metadata. A manifest
and the frozen source files also preserve the new, untracked source modules;
the tracked diff alone is insufficient. Reports verify identical source and
common helper identities before/after every run.

Ignored local evidence is under
`artifacts/devices/alcatel-ot715/cpython-pypy-startup-20261026/`: `compare.py`,
`analyze.py`, `preflight.json`, `host.json`, `pypy-base-identity.json`, `snapshot.json`,
`source.patch`, `source-manifest.json`, the frozen `runtime/`, ordered
`runs.json`, each numbered run's `measurement.json`/`audio.wav` and process
logs, and `comparison.json`. Firmware remains at its external path. These
runtime inputs, captures, builds and environments are not committed.
The separate tenth run is recorded by `attribution-plan.json` and
`10-cpython-current-profile/measurement.json` / `profile.prof`;
`analyze_profile.py` validates its guest equivalence and writes
`profile-analysis.json` with function counts and attribution tables.

## Reproduction

Use the frozen snapshot above to reproduce this exact source identity, or
record a new source identity when measuring later code. Each invocation must
use a new output directory; omit `--window` and `--initial-nor`. In PowerShell,
set `$runtime` to the frozen runtime directory, `$interpreter` to the selected
CPython or PyPy environment executable, and `$trial` to a fresh output path:

```powershell
$env:OT715_FIRMWARE = 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
$env:PYTHONHASHSEED = '0'
$env:PYTHONUTF8 = '1'
$env:SDL_VIDEODRIVER = 'dummy'
$env:SDL_AUDIODRIVER = 'dummy'
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
# Current CPython group: clear any inherited companion override.
Remove-Item Env:OT715_LCD_OBSERVER_LIBRARY -ErrorAction SilentlyContinue
# Both fallback groups instead set an absent file; required for this PyPy trial.
# $env:OT715_LCD_OBSERVER_LIBRARY = 'C:\absent\ot715_lcd_observer.dll'
& $interpreter -X utf8 -O "$runtime\scripts\measure_ot715_boot.py" `
  --firmware $env:OT715_FIRMWARE --output $trial `
  --timing deterministic --max-wall 600 --max-quanta 200000
```

The local driver rotates groups D/F/P, F/P/D, P/D/F, where D is current
CPython, F is CPython fallback and P is PyPy fallback. It records each attempt
before launch, refuses a restart over its run log and stops on a failed attempt.
The analysis checks completion, identity and equivalence before calculating
medians and ratios. The quiet comparison uses nine attempts. The subsequent
single attribution boot adds `--profile-stage all`, bringing the total to ten;
there are no extra firmware smoke tests or further profiling runs.
