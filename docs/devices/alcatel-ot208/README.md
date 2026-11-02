# Alcatel OT-208

## Status and scope

The runner executes the supplied external image from reset through its own
bootstrap and renders the authentic 128x128 ALCATEL startup logo. Native RAM
copies/clears, panel commands and framebuffer hashes are asserted. Normal locked
image launches intentionally stop at that logo and show its current support
limit. Further locked-image bring-up is shelved. The unlocked run completes
all five encoded frames of its [native startup animation](post-logo-animation.md)
and reaches the [native no-SIM standby screen](no-sim-standby.md), “Plaats SIM”
with Opties/SOS. Internal contacts reach normal native key preprocessing;
startup-melody stop completes through [native cleanup](native-audio-stop-runtime.md),
followed by the current analog audio-control boundary. A physical host-key UI
transition, SIM-present Home and persistence remain open.
It never compiles the
decompiler C or embeds the image. Unknown services and essential MMIO trap.

The separately supplied [ALNL1 unlocked scatter variant](unlocked-variant.md)
also renders its own native startup frame through explicit hash-guarded intake.
Active bring-up uses the supplied clear-data provisioning and virtual runtime
storage policies approved by the user. Native protected-file initialization,
bounded flash erase/program, native task dispatch, keypad-worker entry and a
successful L4-to-MMI queue exchange continue beyond the logo. DSP/peripheral
initialization and startup-audio shutdown remain bounded; the hardware cipher
remains unimplemented. See [active unlocked progress](unlocked-progress.md).

## Run and configuration

From the source environment:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\ot208.bin --headless --stop-at first-frame --output C:\captures\ot208
```

The shared `run.py` launcher also recognizes the exact supported image by
hash, independent of its filename. `--machine alcatel-ot208` or
`--profile alcatel-ot208` selects it explicitly; conflicting known devices fail.
`--config` may contain validated `machine="alcatel-ot208"`. AT channel discovery
reports that none are implemented, without loading firmware.

Pass `--config FILE.json` or `FILE.toml`, then repeated `--set key=value`.
Unknown settings are errors. The built-in ARM926 backend is an emulator policy
for evidenced ARMv5+ code; exact historical core and physical clock are unknown.
`--set mode=ui-first` does not relax unknown service/MMIO traps. Outputs default
outside the repository under `%LOCALAPPDATA%\w5200emu\ot208\latest`.
`--set remap=false` reproduces the initial strict controller-read blocker.
An [explicit external Security Engine replay experiment](security-engine.md)
is retained only as a `ui-first` transport fixture. Its clear-feature-flag
configuration is disproved for normal boot and it does not resolve mode2 or
establish authentic decryption. First startup-frame acceptance needs no replay.

Continue the unlocked package with its explicit compatibility profile:

```powershell
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --config profiles/ot208-unlocked.toml --headless --output C:\captures\ot208-unlocked --max-quanta 2000
```

Its clear SECRO data comes only from the supplied external package. Virtual
storage supports firmware-created records and a native-validated virtual test
identity; it does not decrypt imported ciphertext or recover factory data.
The active profile also uses an explicitly approved virtual analog revision0
and a guarded DSP boot-control peer. Both are labelled compatibility policies;
the real analog revision and DSP instruction execution remain unestablished.
Its explicit GPT/TDMA ratio follows the documented nominal clock rates:
34667 admissions per GPT prescale4 tick and32 per TDMA qbit. This is rounded
virtual timing, not physical CPU calibration. Earlier captures used32 for both;
`--set instructions_per_tick=32` reproduces that historical clock policy.
See [clock-domain evidence](clock-domain-evidence.md).

The active profile also selects the approved virtual calibration-failure,
frame-control and battery/temperature inputs. Native code handles their failure
cleanup, ADC conversions and messages. Cold execution reaches native IDLE
sleep/wake, startup-timer expiry, NVRAM startup messages and runtime audio
parameter copies. The selected virtual SIM policies let native code handle one
no-response failure and the separately approved
[first shutdown](virtual-sim-deactivation-candidate.md), including its FIFO
cleanup. A separately approved
[bounded extension](virtual-sim-initial-retries-candidate.md) covers the three
remaining initial request pairs. Controlled runtime completes all three and
their native cleanup. MMI startup continues through the approved
[unresponsive FM interface](gpio46-serial-evidence.md), using native failure
returns and retry loops. The normal profile reaches native no-SIM standby;
physical-key UI-transition acceptance remains open.
Command readback and timing
are test policies; physical card presence and electrical completion remain
unestablished. Intrinsic defaults remain strict. SIM-present Home and physical
interactive key acceptance remain open. See [unlocked continuation](unlocked-progress.md).

Rerun the supplied scanner with explicit external input and output paths:

```powershell
.\.venv\Scripts\python.exe scripts/recon_ot208.py --scanner C:\handoff\ot208_recon_scan.py --firmware C:\firmware\ot208.bin --c C:\reference\ot208.bin.c --output C:\captures\ot208-recon
```

This verifies hashes before/after scanning, validates the scanner manifest,
and reviews every generated inventory into an external metadata report. Input
references and extracted inventories stay outside Git.

## Controls and host features

`--window` shows original RGB pixels with an evidence-backed keypad shell;
Enter=OK, F1/F2=softkeys, Left/Right=navigation, Escape=End and number-row
scancodes=digits. Labels come from the firmware factory test. Up/Down/# have
no established contact. Host contact transport is tested; the native key-event
and visible UI-transition milestone remains open during unlocked bring-up.
The window fits the desktop using integer scaling and retains the authentic
frame when stopped. Close it normally, or use `--exit-on-stop` for automation.

First/last PNG and raw RGB565 frames, numbered captures and frame metadata are
saved under a unique `frames` subdirectory of the output. `--capture-limit`
bounds numbered PNGs (default64). `--stop-at first-frame` returns0 after the
actual guest store completes; a later unsupported access returns1 with the
already-rendered frame retained. The default headless budget is1000quanta;
`--max-quanta 0` runs without a budget. Windowed runs have no default budget.
The exact locked image is automatically capped at its first frame, with
`automatic_logo_cap` and `support_limit` recorded in its diagnostic. Its retained
window displays "Locked firmware: startup logo is the current support limit".

## Validation and limitations

Build standalone Windows diagnostic executables with the source environment:

```powershell
.\scripts\build_ot208.ps1 -Mode both -Firmware C:\firmware\ot208.bin -FirmwareStopAt first-frame
```

Packages and their source/file-hash manifests go to unique directories outside
the repository under `%LOCALAPPDATA%\w5200emu\ot208\packages`. Each built
executable accepts the external image path. The build runs help and firmware
smoke checks; a captured diagnostic is recorded separately from boot acceptance.
No firmware or C reference is included. [Packaging evidence](packaging.md)
records the demonstrated checkpoint.

```powershell
$env:OT208_FIRMWARE='C:\firmware\ot208.bin'
.\.venv\Scripts\python.exe -m pytest -q -p no:faulthandler tests/test_ot208_backend.py tests/test_ot208_machine.py
```

An unset image skips the firmware check; a configured missing image fails.
Exit 1 means a diagnostic stop, 2 means budget exhausted; neither means booted.
`diagnostic.json`, `trace.jsonl`, `reset-window.bin`, `low-ram.bin` and
`sram.bin` retain the stopped state (RAM dumps appear after remap).
The [example override profile](../../../profiles/ot208-bringup.toml) lists
the current virtual-board identity and deterministic seed inputs.

## Evidence index

- [M0/M1 backlog](backlog.md)
- [Authentic startup-frame acceptance](first-frame.md)
- [Verified native post-logo animation image](post-logo-animation.md)
- [Native no-SIM standby and input-readiness evidence](no-sim-standby.md)
- [Verified native keypad routing](keypad-route-and-native-buffer-evidence.md)
- [Key preprocessing blocked on native audio stop](keypad-down-up-native-audio-stop-evidence.md)
- [Approved bounded first audio-stop test policy](virtual-wt-stop-service-proposal.md)
- [Unknown-preserving native audio-off register clear](opaque-audio-off-control.md)
- [Actual native audio-stop cleanup and state2](native-audio-stop-runtime.md)
- [Known control bits with unknown analog reserved bits](opaque-analog-audio-power-read-evidence.md)
- [Security Engine boundary and external replay limits](security-engine.md)
- [Key labels and native input observation](input-evidence.md)
- [Timer countdown, status and interrupt evidence](timer-evidence.md)
- [Native power-on timer and MMI indication](power-on-timer-evidence.md)
- [Approved virtual ADC inputs](virtual-auxadc-candidate.md) and [native conversions](adc-descriptor-evidence.md)
- [DMA idle status](dma-idle-evidence.md), [clock controls](clock-control-evidence.md), [IDLE EMI fence](idle-emi-fence-evidence.md), [IRQ recovery fence](irq-emi-recovery-evidence.md) and [native sleep/wake](idle-sleep-evidence.md)
- [SIM startup configuration](sim-startup-evidence.md), [discarded status reads](opaque-sim-second-status-evidence.md) and [approved virtual no-response input](virtual-sim-no-atr-candidate.md)
- [Approved first virtual SIM shutdown test policy](virtual-sim-deactivation-candidate.md) and [native FIFO cleanup](sim-shutdown-cleanup-evidence.md)
- [Approved bounded initial SIM retries](virtual-sim-initial-retries-candidate.md), [native parameter history](sim-retry-configuration-evidence.md) and [discarded retry status](opaque-sim-retry-status-evidence.md)
- [Native FM serial failure paths](gpio46-serial-evidence.md) and [partially known DSP control echo](opaque-dsp-bit0-control-evidence.md)
- [Explicit unlocked scatter variant](unlocked-variant.md)
- [Active unlocked continuation and approved profiles](unlocked-progress.md)
- [Native NVRAM record evidence](nvram-evidence.md)
- [NOR program and filesystem-region evidence](flash-evidence.md)
- [TDMA instruction clock](tdma-evidence.md), [BSI configuration](bsi-evidence.md) and [power gates](power-gates-evidence.md)
- [Guarded CPU-authored BSI output after timed programming](bsi-post-timed-immediate-evidence.md)
- [Passive DSP patch configuration](dsp-patch-evidence.md) and [AFE configuration](afe-config-evidence.md)
- [Bounded pending runtime DSP requests and fresh MCU mode data](dsp-runtime-request-evidence.md)
- [Exact BPI output and receive-prefix provenance across bounded credit gaps](dsp-runtime-bpi-prefix-evidence.md)
- [Passive native audio FIR configuration copy](dsp-upsample-fir-copy-evidence.md)
- [Guarded pending audio-operation request, without DSP completion](afe-pending-audio-start-evidence.md)
- [Pending native MCU-to-DSP audio notification](vbi-pending-audio-notification-evidence.md)
- [Guarded queued analog-audio power request](analog-audio-power-request-evidence.md)
- [Approved single initial playback test reply and provenance limits](virtual-initial-playback-ack-candidate.md)
- [Remaining startup route and Home acceptance risks](home-lookahead.md)
- [Approved bounded receive test continuation for one identified job](virtual-receive-job-underflow-proposal.md)
- [Receive callbacks alongside native MCU audio-active bookkeeping](receive-job-audio-state-evidence.md)
- [Exact omitted-marker and later native consumption accounting](receive-job-audio-marker-history-evidence.md)
- [Final approved receive triplet in empty audio scheduling](receive-job-terminal-audio-evidence.md)
- [Frozen complete OT-208 regression, 2026-11-03](validation-2026-11-03.md)
- [Read-only native MMI queue observation](queue-evidence.md)
- [Security research and disproved alternatives](security-research.md)
- [Runtime discoveries and contradictions](runtime-discoveries.md)
- [Evidence ledger](evidence-ledger.csv) and [memory map](memory-map.csv)
- [Debug/release packaging](packaging.md)
- [Reconnaissance log](../../../recon/runtime-discoveries.md)
