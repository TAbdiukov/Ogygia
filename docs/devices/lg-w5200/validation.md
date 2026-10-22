# LG W5200 validation evidence

This is a record of scoped development checkpoints, not a current aggregate
test report. Counts, executable hashes, durations and local artifact paths below
belong to the named revisions. Later sections extend the early baseline; the
[device guide](README.md) summarizes current supported behavior and known limits.
Firmware-dependent checks require external `W5200_FIRMWARE` and skip when it is
unset. Skipped checks are not passes, and retained local artifacts are neither
tracked inputs nor downloadable package contents.

## Timer and AT scheduling correction (2026-10-23)

The [scheduling-stall investigation](scheduling-stalls.md) distinguishes a
captured native critical-section sampling alias from independent starvation
under sustained raw AT input. Both have negative controls and production
corrections. Exact `ATTHISDOESNOTEXIST` input retains the original `ERROR`;
later native AT, time and physical input must continue working.

With the supplied external LG image, the focused sampling/AT suite passed
38 checks, the callback/timing/save-state/endpoint/device regressions passed
248 checks, and the native boot-chord, Direct typing toggle/SMS and local
network checks passed five cases. Seven separate OT715 firmware cases skipped
because `OT715_FIRMWARE` was unset; no LG firmware check in these runs skipped.
The fresh Home/malformed-AT/digit liveness case then passed with eight original
key callbacks and a new native `AT` response after every malformed input.
These are 292 passing checks and seven skips across the four named runs.
Direct typing remained outside the stall baseline, and its existing editor
functionality was separately verified.

Four additional seeded random overlapping-key runs (cold/no-SIM seeds 40/41
and WELCOME/SIM seeds 42/43, 128 random changes each) passed on the corrected
source. Each allowed up to nine held host keys, required two responsive later
digits, and observed no more than one held native matrix key.

The release was built from an isolated clean checkout plus the validated LG
change, preserving concurrent unrelated development files. Runtime self-tests
passed with native hooks. Its external-firmware 800-quantum check completed
79 native ticks, 26 key callbacks and all six original AT responses (including
both unknown-command errors), with no pending callbacks, no held native key
and ten bounded safe-point probes. The dedicated local package is
`dist/w5200emu-lg-scheduling/w5200emu-release.exe`; its executable SHA-256 is
`ad549b315699430a4bf9d15a9e86bff07f9c8fe5fa8a787746b7952bae1faa6f`.
The package audit found no supplied firmware, NVRAM or save-state inputs.

The OT715 optimization assessment and LG profiling/A/B results are also
recorded in the investigation. A faster isolated shared-storage read did not
establish an overall emulator gain; production RAM mapping and device timing
remain unchanged by that experiment.

## Keyboard rollover correction (2026-10-21)

The [boot key rollover investigation](boot-key-rollover.md) records original
scanner evidence, the host correction and its limits. The final focused suite
passed **312 checks** in 129.50 seconds with the external LG image; **five OT-715
firmware checks skipped** because their separate image variable was unset.
Both cold/no-SIM and WELCOME/SIM scenarios require responsive later digit input;
the SIM case also requires the original Home render and native readiness.

The rebuilt release passed runtime self-tests and a 500-quantum/49-tick native
overlap/digit check with all 15 baseline milestones, exactly 12 ordered key
callbacks, no remaining held input or callbacks, and the established digit-1
frame hash. A clean-package audit found no firmware or runtime captures among
1,036 files. The source Names and native Stone Axe input routes also passed.
The precise intermittent reported freeze was not consistently reproduced; the
confirmed scanner-selection defect and the validated scenarios are distinct.

The [random boot follow-up](random-boot-stress.md) then passed 21 physical-key
runs (2,552 random transitions, up to nine concurrent host keys, two responsive
later digits each) and 255 focused host/validator checks. The separate native
Direct typing on/off/toggle/SMS checks passed twice. Three old-input controls
also remained responsive, so these passes do not causally prove elimination of
the original intermittent stall. Hack-enabled boot-fuzz budget failures were
excluded, without calling them passes or changing firmware, at the user's
direction. The follow-up adds validation tools/tests and evidence only.

## Recorded bootstrap and input baseline

At the bootstrap/input checkpoint, both Windows x86-64 executables were rebuilt and executed against the external original BIF. Each completed 400 deterministic CPU quanta and 39 virtual ticks, with all 15 reported milestones passing, two completed key callbacks, no active/pending callback, eight main LCD flushes and four changed main frames. The bounded run intentionally returns `budget_exhausted` (CLI status 2); it did not encounter a diagnostic trap.

| Observation | Result |
|---|---|
| Original bootstrap/CPSR/banked stacks | PASS |
| Original scatterload, BSS clears, vectors and reset branch | PASS |
| Original copied RTOS and all 50 application descriptors | PASS |
| Native GUI task64 entry and receive loop | PASS |
| Original 128x128 LCD frame and normal Insert SIM UI | PASS |
| Numpad7 down/up through physical key mapping | PASS |
| Original event 0x1A01 to GUI 64, payloads 06000100 /06000000 | PASS |
| Both original key callbacks returned | PASS |
| Original number-entry frame containing digit 1 | PASS |

The baseline raw framebuffer digest is `a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`. It has 4096 original framebuffer bytes and four displayed grayscale values. No frame is generated by replacement GUI logic.

The earlier bootstrap/input milestone suite passed 227 tests with the supplied external firmware. The performance revision passed 465 checks together with the external firmware, including native/Python CPU equivalence, real-time timer accounting, bootstrap observer boundaries and framebuffer decoding. The causal regression used independent fresh writable NVRAM for both 400-quantum/39-tick runs. The input run completed two callbacks and displayed digit 1; its no-key control retained the Insert SIM frame. Evidence is retained in `artifacts/devices/lg-w5200/key-causality/validation.json` and `key-causality-summary.json`.

## Reproduce with an external image

```powershell
.\scripts\build.ps1 debug
.\scripts\build.ps1 release
.\dist\w5200emu-release\w5200emu-release.exe C:\path\to\firmware.bif --headless --fresh-nvram --nvram artifacts/devices/lg-w5200/verify/phone.nv --input-script examples/dial-1.json --max-quanta 400 --output artifacts/devices/lg-w5200/verify
$env:W5200_FIRMWARE='C:\path\to\firmware.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q
```

For an interactive window, omit `--headless` and `--input-script`, and use `--max-quanta 0`. Allow the original Insert SIM screen to appear, then press physical Numpad7 to enter phone digit 1. Normal launch accepts the firmware path at runtime.

## Retained local evidence

- `artifacts/devices/lg-w5200/debug-interactive` and `artifacts/devices/lg-w5200/release-interactive`: compiled-run summary, complete diagnostic snapshot, sampled trace, raw/PNG frames, NVRAM state and package-verification report.
- `artifacts/devices/lg-w5200/key-control-291/causality-comparison.json`: matching-time no-key control retained Insert SIM while input changed 1,610 framebuffer bytes.
- `tests/test_key_firmware.py`: full 400-quantum press/release run against an independent no-key control, requiring both original GUI messages, callback returns and different raw/displayed frames.
- `artifacts/devices/lg-w5200/host-ui-interactive/host-window.png`: actual SDL host surface with the final firmware frame, verified integer scaling and the then-current 27 controls visible. Host input tests simulate SDL events; no person physically pressing a keyboard is claimed.
- `artifacts/devices/lg-w5200/key-runtime-trap`: preserved evidence of the null text-wrapper store that was found by continuing after the first changed frame.

Package checks verify that no supplied BIF, reference C or handoff archive, or firmware-derived frames/NVRAM/snapshots, are distributed. Local validation artifacts are separate and are not included in the executables.

## Limits of this validation

This early baseline establishes bootstrap/GUI/frame and key-driven UI milestones. Later sections record additional menu, local-service and Composer coverage. It does not validate every menu or game, live RF/network service, complete music/speech, camera, USB, DMA, complete hardware interrupt routing, cycle timing or other firmware images. Two particularly narrow compatibility policies execute the original inactive-channel audio worker and tolerate one instruction-and-callsite-verified low-bus store; their hardware interpretation remains explicitly limited in [runtime discoveries](runtime-discoveries.md). Unknown genuine external FFFE services retain strict diagnostics.


## Recorded startup, SIM, sound and AT extension

- LG kaleidoscope startup: 45 UI checks, including first-flush replacement and physical F9 routing; artifacts/devices/lg-w5200/startup-logo.
- SIM: original 3403 readiness, EF-SPN read, native CPIN READY/CIMI identity, and F1-triggered original Messages menu. Default boot timing then explicitly accelerated virtual time; artifacts/devices/lg-w5200/sim-ui-probe and docs/devices/lg-w5200/sim.md describe the boundary.
- Live insertion/removal: production SDL F9 to original detector/UART and native GUI removal, all callbacks restored, zero phone key events; artifacts/devices/lg-w5200/sim-hotkeys-complete.
- Sound: real WASAPI output and headless WAV capture, supported original mono SMAF/Yamaha ADPCM plus host key tones; docs/devices/lg-w5200/audio.md distinguishes unsupported sequencing.
- AT: all 5 basic commands return through the original parser, including expected ERROR for unknown input. No-card CPIN/CIMI give original CME ERROR 10; ready-card queries return the configured test identity.

The full run initially read the audio WAV before its writer was finalized. The test now closes the capture first; the corrected external-firmware test passed independently. This was capture-test ordering, not a firmware decode failure. Fast final validation reports 322 passed/8 external-image skips; the original-image checks were executed separately.


## Recorded packaged extension check

Both final debug and release executables passed all 15 baseline milestones, completed both physical key callbacks, and produced matching 128x128 frames and matching 6488-frame mono audio captures. Each completed 5 original AT commands with 4 OK responses and the expected unknown-command ERROR; no command remained pending. The final compiled debug SIM run reached original 3403 readiness at quantum 3847 after 47 APDUs. The source SIM/menu and production F9 tests above exercise the longer paths.

`artifacts/devices/lg-w5200/final-packaged-features.json` records these results. `scripts/verify_packages.py debug release --features --require-runtime-pass` also passed the supplied-input exclusion, runtime-artifact exclusion, launcher integrity, and shipped documentation/profile/example consistency checks for both builds. No firmware image or reference C is embedded.

## Recorded performance revision

The unchanged 400-quantum original-firmware workload took 86.02 seconds before optimization and 5.92 seconds afterward. Every original main-frame hash occurred at the same quantum; all observed milestones, key/timer completions, alignment corrections and audio bytes matched. `artifacts/devices/lg-w5200/performance/comparison.json` records these comparisons.

The actual default CLI window path, exercised with SDL dummy and a simulated physical Numpad7 event, showed Insert SIM at 2.54 seconds, the first changed original frame after 213 ms, and the complete digit 1 frame after 518 ms. The real-time SIM run used unchanged production settings: READY at 2.51 seconds, configured provider read, original CPIN/CIMI replies and F1-to-Messages frame in 205 ms. It required no timer acceleration or guest UI changes. See [performance.md](performance.md) for scope and reproducible commands.

Both performance rebuilds also passed frozen runtime self-tests and repeated the 15-milestone/key/frame/audio and five-command AT checks. Each selected native alignment and block history from its packaged DLL. Whole-process 400-quantum input runs took 8.76 seconds (debug) and 8.26 seconds (release), including process startup/shutdown and snapshots. See `artifacts/devices/lg-w5200/perf-native-final-validation.json`; the matching package-verification reports pass all exclusion and integrity checks.

## Recorded English language selection and reboot

At the language-persistence checkpoint, the complete suite passed 542 tests with the external firmware, including the original Menu -> Settings 4 -> Phone settings 3 -> Language 4 -> Down/OK English flow and a separate saved-NVRAM boot. Both original language bytes restore 1; the original English Settings screens were inspected. All 16 selection/navigation key callbacks returned, and both unsupported score requests followed original reset/mute/amplifier-off cleanup back to their native caller. The packed NOR writer leading-byte branch now has a separate instruction/predicate-checked compatibility regression. See [language-settings.md](language-settings.md) for scope, artifacts and commands.


## Recorded local phone state validation

The updated firmware-enabled suite passed **642 tests**, with no skips. New
coverage includes native registration and search timer cancellation, an alternate
operator name, original unavailable-call handling, SIM removal, full battery ADC
completion/averaging, and bounded recovery from fixed-quantum safe-point aliasing.
Network and operator contract tests also cover unknown-message passthrough,
modified contracts, native message ownership, full CPU/stack restoration and
bounded name fields. Original key tests compare initialized semantic bytes;
the fourth message byte is native allocator padding.

`scripts/validate_local_phone.py` ran the actual SDL window loop using real-time
timers and an isolated copy of the user's English NVRAM. It captured the native
operator/full-battery idle screen, returned original CREG/COPS, rejected an AT
call and observed ten seconds with no repeated mobility requests. The firmware
retains its original 11-character idle label limit and ADC averaging warmup.

`scripts/validate_local_network.py` additionally checks all four original search
timer handles, 1,600 ticks without another search, native call failure cause and
empty CLCC, registration after the failed call, and removal clearing SIM/operator
state. Its round 10,000-instruction quantum exercises the formerly stalled
safe-point sampling path. Hot reinsertion remains a separately reproduced prior
SIM-transport limitation, including with local registration disabled.


Both final Windows builds passed the 400-quantum bootstrap/GUI/key checks, all
five original AT commands, audio capture, runtime self-test, and input-exclusion
package audit. The updated verifier additionally checks the observed empty-name
COPS response only for an explicitly absent SIM with local mode enabled;
six new state-guard cases passed alongside its five existing checks.

`scripts/validate_local_package.py` ran each actual executable for 6,000 quanta
with real-time timing and an isolated copy of English NVRAM. Debug ran 52.68 s;
release ran 50.68 s. Both registered, closed the original startup dialog, stopped
all four search timers and retained the full operator record and battery gauge 3
in guest RAM. Both native idle LCDs were inspected. Source NVRAM hashes remained
unchanged. Reports are in artifacts/devices/lg-w5200/package-local-debug and
artifacts/devices/lg-w5200/package-local-release. The executable takes its image path from the
public CLI; neither firmware nor its runtime captures are in either package.


## Recorded Composer score playback

The final composer revision passed 225 affected checks with the external BIF,
including actual preview, continuous audition rollover, Stop and two identical
Listen replays. The initial full suite had 989 passes and one Names validator
startup timeout; the validator was corrected to wait for original home rendering
and passed its nine-step, 18-callback route. This is separate from emulator faults.
Both final EXEs passed Composer playback, native cleanup, the 15-milestone
baseline and five-command AT checks. See [composer audio](composer-audio.md)
for exact scope, evidence paths, hashes and the approximate-voice limitation.


## Recorded shared-core extraction and W5200 model

The architecture refactor passed **1,145 tests** in 371.13 seconds with the
external BIF configured through W5200_FIRMWARE; no firmware tests skipped.
Evidence: `artifacts/shared/architecture-full-pytest-final.log`. New isolation checks
execute a non-LG raw program with W5200 imports forbidden, along with endian,
reset-before-parser, executable RAM, code invalidation, exact memory boundaries,
independent PCM/codecs and alternate-screen tests. Existing W5200 functionality
continues through the same original firmware paths.

Both final debug/release builds passed runtime self-test and the 400-quantum
baseline: 39 ticks, all 15 milestones, 11,237,334 native blocks for the key run,
and 11,117,120 for the five-command AT run. Their key frame is
`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`;
the AT frame is
`fd399a68d94c5e6646e8437c6d7820884a5619379c5536e242395eb98d567f05`.
The counts and hashes match the previous release. See
`artifacts/shared/architecture-package-baseline-final.log`.

Each actual EXE also ran its window, rendered firmware pixels and received a
normal close event targeted only at its own SDL window. Both exited 0, saved
NOR/NVRAM, retained diagnostic captures and printed the brief successful close
message. Reports: `artifacts/devices/lg-w5200/architecture-close-debug` and
`artifacts/devices/lg-w5200/architecture-close-release`.

Executable SHA-256 values for this shared-core checkpoint:

| Build | SHA-256 |
|---|---|
| debug | `db950652e41059e3d1c5d691a62b2617b87e680bb18a35b2d13443c7c1edf5d4` |
| release | `a545c9a6ccb901cca15054cb2ab790a4f4a5f0e64358277150096f23a602aa2d` |

See [architecture](../../shared/architecture.md) for the reusable APIs and explicit limits.


The release executable from this shared-core checkpoint also passed the real-firmware Composer
input and Listen route, nonzero firmware-score PCM, native completion
and freed handles, with no host-key fallback or audio errors. Evidence:
`artifacts/devices/lg-w5200/architecture-composer-release-final`.
