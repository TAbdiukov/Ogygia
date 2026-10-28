# OT-715 IRQ-mask reassessment, 29 October 2026

**Verdict: regression in the measured Cow batch.** The preserved experiment
passes the existing controlled Cow comparison but increases median wall time by
29.28%, process CPU time by 29.37% and inserted gap samples by 80.38%. The earlier
workload-affected measurements remain inconclusive and are not used as evidence
for this result. The experiment remains outside main.

The [compact evidence record](irq-mask-reassessment-2026-10-29.json) retains exact
inputs, settings, native source/output identities, individual results, host
summaries and hashes of the ignored raw records. This is evidence for one
bounded Cow scenario, not a general performance or compatibility guarantee.

## Results

Each measured span covers first-to-last native DATA: 2.5015384615384617 guest
seconds. Gap samples measure inserted silence between exact nonsilent chunks at
22,050 Hz; startup padding is excluded.

| Capture | Wall seconds | Process CPU seconds | Exact captured chunks | Gaps / samples |
| --- | ---: | ---: | ---: | ---: |
| abba1-1-main-cow | 3.943085 | 3.890625 | 126/126 | 109 / 30,891 |
| abba1-2-experiment-cow | 5.297460 | 5.250000 | 126/126 | 124 / 60,843 |
| abba1-3-experiment-cow | 4.943601 | 4.937500 | 126/126 | 123 / 52,907 |
| abba1-4-main-cow | 3.978502 | 3.984375 | 126/126 | 120 / 32,171 |

Main median wall/process CPU is 3.960793/3.937500 seconds; experiment is
5.120530/5.093750 seconds. Both experiment captures are slower than both main
captures. Within-variant wall ranges are 0.9% of the main median and 6.9% of the
experiment median, smaller than the observed increase. A second ABBA sequence
was not needed to reject a benefit in this sample.

## Correctness, processing cost and continuity

- **Correctness:** the existing policy-equivalence comparison passes with no
  changed CPU/memory, device/DSP, clock/work, raw/host PCM or complete LCD fields.
  Both controlled captures deliver all 126 Cow frames. This does not cover
  arbitrary method overrides or a broader regression suite.
- **Processing cost:** the matching native helper loads in both runtimes. Each
  measured experiment capture records 4,706 accepted native IRQ-mask writes;
  warmup also records 4,706 and the controlled capture 5,554. The optimization
  executes; this is not a silent Python-fallback comparison. Counts include
  original selection contacts plus playback, rather than only the DATA span.
  The artifact wrapper reads retained objects after the unchanged tool returns,
  without profiling or adding callback replacements.
- **Continuity:** every measured capture contains all 126 exact chunks, reaches
  natural EOF and idle/cleanup with one START, zero cancellation and no audio
  or output error. All four nevertheless contain inserted silence and have
  `validation_passed=false`. Tool exit code 1 reflects failed realtime and
  continuity acceptance. Exact submitted PCM alone does not prove gap-free
  playback.

All measured captures share raw PCM SHA256
`18afca50c1732576bbfd98320bd681830bea6aacd0da59d9537f8505daff09f3`
and submitted host PCM SHA256
`fab54aa47eb7ca4667df6465d72c6f0c84f39e7f12f882a6cbc9e50239f94bdd`.
Postmix captures differ because their inserted output silence differs.

## Host conditions

Two earlier qualification attempts stopped without captures. The user then
explicitly accepted current host conditions and requested proceeding. One agent
ran the evaluation serially; no unrelated process was terminated and no power,
priority or affinity setting changed. No other evaluation build, test or worker
ran concurrently. The unchanged tool compiles its tiny postmix capture DLL
during startup, before its timed playback loop.

An external PowerShell process sampled Windows total CPU, processor queue and
processor performance every nominal second, with three-second before/after
brackets around each full capture process. The JSON record includes every
bracket summary. During-capture summaries are:

| Capture | CPU mean % | Performance mean % nominal | Queue range |
| --- | ---: | ---: | ---: |
| abba1-1-main-cow | 32.55 | 132.41 | 0-1 |
| abba1-2-experiment-cow | 33.99 | 130.17 | 0-0 |
| abba1-3-experiment-cow | 32.77 | 131.84 | 0-0 |
| abba1-4-main-cow | 32.61 | 134.08 | 0-0 |

Comparable per-capture averages and closely agreeing main timings support the
large observed regression in this bounded sample. Individual load/frequency
samples still vary. Total CPU includes the emulator, and the during interval
includes setup, contact selection and reporting, not only native DATA. Queue
is sampled instantaneously; an isolated queue value of 14 occurred in the last
main pre-bracket, while that capture's during queue was zero. These limits
prevent treating the percentages as a general speed estimate.

## Exact variants and configuration

- Pinned main: `68141e35caee8f1a47f833fe16837009654a2256`.
- Pinned experiment branch: `786c272dbf14882b18e2cf0da8ed0ce2898958a3`.
- Original experiment base: `f84c1f51794b5f473ab22a16d84823b9582b4797`.
- Both isolated runtime HEADs are pinned main. Only the original experiment
  delta was applied to the experiment worktree; it applied cleanly without
  integration edits or a new commit. Exact patch SHA256:
  `c7650e889211bf2124046e3344e51760b48c0aa8bb6a34115dd4edab4329b6e2`.
- External KK188451 (BF51G-1CALCN1) firmware SHA256:
  `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
- Original-contact Sounds checkpoint SHA256:
  `b41169982951bf9ec41a557bcd59c3fb9b60730bd2b7689c569d2dd21d32e24d`.
  This is the default-sound_diagnostics original reset/Home/physical-contact
  checkpoint from the [observer review](observer-performance-review.md#fresh-firmware-comparison-and-live-continuity).
  Every capture loads it through normal compatibility checks; no bypass.
- Default profile plus inserted SIM: quantum 1000, work scale `1/2`, slice
  divisor 1, ticks/quantum 1, timer0 board clock true, NOR deadline clock false
  and `sound_diagnostics=true`. Full profile and configuration identity are
  retained in the JSON record.
- Production Trace categories `bootstrap,assertion,cpu,poll`, realtime timing,
  `native_poll_cache=true`, headless display and unchanged frame-dump defaults.
- `pygame.mixer` WASAPI output with native PCM FIFO, 8000 Hz native input,
  22050 Hz signed16 mono mixer, `buffer_frames=256`, `volume=0.25`,
  `keyclick_fallback=false`, `wav_dump=false`. Settings match across captures.
  Earlier stopped reports listed an unexecuted 512-frame plan; measured runs
  used the unchanged product default of 256.
- CPython 3.14.7, existing Zig 0.14.1. Hooks, LCD companion and VOX decoder were
  built separately per variant. Complete source/native identities were checked
  before and after the batch; exact hashes are in the JSON record.
- One full realtime Cow warmup per variant, then one 8000-phase controlled Cow
  capture per variant, then measured main/experiment/experiment/main. No run
  was profiled. Warmup/control timings are excluded from the results table.

## Scope and retained evidence

Stopped after Cow because no benefit was demonstrated. Yeah, Cuckoo, Bird and
actual-window Cow were not attempted. The documented
`InterruptController._access` canonical-method guard gap remains unchanged and
outside this evaluation. Hardware timing, sample rates, buffering, decoding and
waveform processing were not changed. No broader regression suite was run.

The original evaluation changed no implementation and made no merge or commit.
This publication adds only the report and compact evidence. Unrelated modified
OT-756 tests remain outside this change.

Raw reports, traces, process snapshots, postmix WAV files, checkpoint inputs,
compiled helpers and isolated worktrees remain ignored under
`artifacts/devices/alcatel-ot715/irq-reassessment-20261029-measured/` and the
preceding `irq-reassessment-20261029/` preparation directory. The compact record
preserves relative locations and SHA256 identities without publishing firmware,
guest state, captures, binaries, credentials or host-specific process details.

Publication validation checked the recorded numbers and provenance against the
ignored measurements, the controlled CPU/device/LCD/PCM comparison, local
Markdown links, JSON parsing, whitespace, staged scope and artifact ignore rules.
It does not rerun firmware or performance measurements.
