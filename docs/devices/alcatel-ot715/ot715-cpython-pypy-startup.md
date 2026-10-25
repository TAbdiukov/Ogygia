# OT-715 CPython/PyPy headless startup, 26 October 2026

The current CPython setup starts OT-715 faster than the supplied PyPy setup in
this experiment. Median reset-to-visible-Home time is **60.941 s on CPython**
versus **97.714 s on PyPy**: PyPy takes **1.603x as long**, or 60.3% more time.
With the optional CPython LCD companion disabled in both, CPython's median is
**56.287 s** and PyPy takes **1.736x as long**. These measurements do not support
switching this backend to PyPy for faster startup.

## Results

Exactly **nine firmware runs** were made, three per setup, all headless and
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

All runs select deterministic headless timing explicitly, `-O`, hash seed 0,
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
medians and ratios. This is a bounded nine-attempt experiment, with no extra
firmware smoke tests or profiling runs.
