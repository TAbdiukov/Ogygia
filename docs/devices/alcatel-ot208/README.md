# Alcatel OT-208

## Status and scope

OT-208 bring-up began with the locked image. The emulator intentionally stops
that image after displaying its native startup logo. Development moved to the
unlocked ALNL1 package to continue past protected startup.

The runner executes the supplied external image from reset through its own
bootstrap and renders the authentic 128x128 ALCATEL startup logo. Native RAM
copies/clears, panel commands and framebuffer hashes are asserted. The
terminal identifies the locked image at launch. After the native logo appears,
the window keeps it visible and reports the support limit. The unlocked run completes
all five encoded frames of its [native startup animation](post-logo-animation.md)
and reaches the [native no-SIM standby screen](no-sim-standby.md), “Plaats SIM”
with Opties/SOS. Internal contacts reach normal native key preprocessing;
startup-melody stop completes through [native cleanup](native-audio-stop-runtime.md),
followed by [native keypad-tone setup and its bounded audio contracts](virtual-keytone-start-proposal.md).
The normal profile now runs from reset through one internal Star contact to
the [native number editor with a visible `*`](native-star-ui-transition.md).
The complete run preserves identical source hashes and uses no model upgrades,
guest patches or reused runtime storage.
The [shared UI](shared-host-window.md) also confirms an actual user's on-screen
Star press opening that native editor. Its five save slots use
[complete resumable states](save-states.md). Matching-profile standby and Home
archives remain outside the repository. Earlier archives are preserved with
their historical policy identities; selecting later inputs is an explicit
prospective operation.
The user separately approved the [second finite audio-stop service](virtual-second-wt-stop-proposal.md):
its seven notifications/42 test reads run the native buffer drain,
control3/839 outputs and [second unknown-preserving control clear](second-audio-off-control-evidence.md)
through the firmware's own second state2. Subsequent native analog cleanup,
coefficient/configuration stores and a separately selected second tone start
now produce [native `*1`](native-star-one-transition.md), frame30, with both
new digit callbacks and matching text/framebuffer. Continuing a short internal
End press runs a separate third stop's seven notifications/42 test reads;
the native third control clear, software state2 and
[analog shutdown proofs](analog-shutdown-output-cycle.md) now complete.
The [fourth native programming job](fourth-audio-programming-evidence.md) and
separately selected third tone start now let the original End handler return
to **native no-SIM Home/standby**, “Plaats SIM,” with Opties/SOS. Its frame31,
native handlers and code17 callback agree; another million admissions remain
stable at Home with the released contact ring drained. This is an internal
headless End transition. Further fresh-request audio epochs now support native
`*#06#`: frame47 renders the labelled virtual identity `135790246811222` after
original secret handler `0804395C` and response callback `08069020`.
Use `profiles/ot208-unlocked-interactive.toml` for this explicit interactive
policy; the historical profile and archive identities remain unchanged.
[Request-cycle evidence](request-audio-cycles.md) and
[the milestone backlog](runtime-feature-milestones.md) distinguish these native
results from the still-open physical keyboard and further SIM-present key/audio routes.
[External persistence](persistent-storage.md),
[approximate host MIDI audio](host-midi-audio.md) and
[native Wired AT and raw serial endpoints](serial-interfaces.md) are implemented with their stated
limits. See [the native return evidence](native-end-home-return.md).
The [standalone MIDI command](host-midi-audio.md#play-a-local-midi-file)
plays an external score with the same approximate voices used by the
[native ringtone preview](host-midi-audio.md#incoming-ringtone-preview-and-back).

From the checked no-SIM saved state, native keys reach the original outgoing
“Alarmnummer” screen with Handsf./Annul. controls. Pressing and releasing its
left softkey displays “Luidspreker is aan” and changes the native speaker
flags and route command. Further coefficient output, cancellation and the
SIM/headset combinations remain in the [SOS test matrix](sos-test-matrix.md).
These local UI results do not establish network connection or physical speech.
See [outgoing evidence](voice-analog-native13-repeated.md) and
[speakerphone evidence](no-sim-speakerphone-native.md).
Use `--sim` with the unlocked launch profile to insert the shared **NTS**
test SIM. A `[sim]` section or `--operator-name` selects a custom identity.
See [virtual SIM profiles](virtual-sim-card.md#selection-and-complete-states).
With the local TEST SIM, Clear returns to Idle and the
[first digit1](native-sim-first-one-transition.md) now renders in the native
number editor with its key released. Further digits and SIM call setup remain
under investigation.

The accepted warm Home also opens the original
[Menu-opties, Settings and Display pages](native-menu-settings.md) through
internal OK/Down contacts, retaining the firmware's own callbacks and pixels.
The native Languages list selects English and renders English labels, with
changed native data exported atomically. A continuous fresh cold boot consumes
that container and reaches original **Insert SIM / Options / SOS**, proving
the selected language survives reset.

The observed long-End shutdown route now executes its native NV/disk/FS
returns and RTC power-down stores, followed by a separately labelled
[virtual board cut](virtual-rtc-power-off.md). The powered-off state restores
exactly and remains frozen, with Reset available in the shared window. Its
completed NOR/virtual-record pair commits atomically and restores identical
data at a fresh reset. The [TEST SIM standby route](virtual-rtc-power-off.md#test-sim-shutdown)
also shuts down after the native driver deactivates the virtual card.
`profiles/ot208-unlocked-shutdown.toml` selects the bounded shutdown inputs.
Other shutdown sequences remain unverified.

A separate [persisted cold boot](persistent-cold-boot-evidence.md#confirmed-native-cold-home)
also reaches the exact native Home checkpoint and its original pixels. Its
background RF requests remain pending; they are not marked complete to reach
Home. The first key after this cold boot uses a
[native allocated audio player](cold-first-wt-allocation.md); its seven stop
notifications and guarded receive overlaps execute. The
[sealed first-tone request](cold-first-tone-programming.md) now qualifies the
native FIR/MED programming, operation handshake and838 output. Its first tone
idle input now qualifies a [fresh native start and Sleep2 call](cold-first-keytone-start.md).
Further [native receive callbacks](receive-active-first-tone.md) let Sleep2 return
and consume its original single start reply. Further
[post-reply receive callbacks](receive-first-tone-after-reply.md) now render the
[native cold-key Star editor](persisted-cold-star-frame.md). Its
[complete354133-object archive](persisted-cold-star-archive.md) now restores
and continues identically. Rebooting the exact later
[post-shutdown container](post-shutdown-cold-home.md) now has a confirmed native
cold-reset lineage to Home through normal complete-state resumptions. An
independent single-source reset→Home run confirms the same native result.
The separate English selection also survives a fresh cold boot. A virtual
TEST SIM passes139 native transactions through the
[pending-card IRQ fence](pending-sim-dma-irq-fence.md) and a separate
[prospectively observed response IRQ](sim-t0-publication-receipts.md), then
renders its original [Idle/Searching screen](sim-native-standby.md) with Radio/Dir.
and installed digit handlers. It continues to123 native LCD transfers without
new virtual inputs or network registration. Complete histories beyond100,000
objects use the [trusted save-state capacity](save-state-graph-capacity.md).
The first SIM-present key also passes the separate
[fully cleaned DMA status/IDLE check](sim-dma-retired-emi-fence.md), retaining
all139 native transfers. Its following
[interrupt-wake check](sim-dma-retired-irq-fence.md) now qualifies through the
real TDMA wake and original discarded-read instructions. The following
[IDLE status context](sim-dma-native-status-scratch-registers.md) also succeeds:
the original code overwrites incoming scratch registers before using them.
Both [observed timer wake sources](sim-dma-observed-ctirq-causes.md) now pass
native discard and complete-state checks. A
[packet-padding correction](cold-first-tone-packet-padding.md) and the correct
[TDMA enable-bit mapping](sim-dma-ctirq-enable-bits.md) now let the pending Star
render its [native SIM-present editor](native-sim-star-transition.md), with
Save/Clear and a complete109250-object state. Physical keyboard and further
SIM-present key routes remain separate acceptance work.
[Grouped validation](cold-home-validation.md)
records these scopes.

It never compiles the
decompiler C or embeds the image. Unknown services and essential MMIO trap.
Implemented [HLE services use a global default-allow caller policy](hle-access.md).
Only documented misuse can justify an explicit blacklist entry; the blacklist
is currently empty. Service arguments and device-state requirements still apply.

The separately supplied [ALNL1 unlocked scatter variant](unlocked-variant.md)
also renders its own native startup frame through explicit hash-guarded intake.
Active bring-up uses the supplied clear-data provisioning and virtual runtime
storage policies approved by the user. Native protected-file initialization,
bounded flash erase/program, native task dispatch, keypad-worker entry and a
successful L4-to-MMI queue exchange continue beyond the logo. DSP/peripheral
behavior and audio inputs remain explicitly bounded; the hardware cipher
remains unimplemented. See [active unlocked progress](unlocked-progress.md).

The [virtual SOS test matrix](sos-test-matrix.md) covers SIM present/absent,
speakerphone off/on and a wired headset disconnected/connected. Native no-SIM
SOS confirmation, outgoing UI and Cancel are reached. The
[speakerphone-off UI cycle returns to native Home](no-sim-speaker-off-cancel.md)
with all keys released. Connected calls, speech and the remaining matrix
cells stay open. The headset input follows native EINT, debounce and AUX;
its virtual sensor input reaches classification, microphone configuration
and a natural return to the existing editor. Call audio remains separate.

## Run and configuration

From the source environment:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\ot208.bin --headless --stop-at first-frame --output C:\captures\ot208
```

The Python and Windows EXE launchers identify the original image, unlocked
scatter folder, and original ALNL1 `.7z` by SHA-256. `--machine alcatel-ot208` or
`--profile alcatel-ot208` selects it explicitly; conflicting known devices fail.
`--config` may contain validated `machine="alcatel-ot208"`.
`run.py --machine alcatel-ot208 --at-list-channels` lists `wired`, `uart0`
and `uart1` without loading firmware. [Serial interfaces](serial-interfaces.md)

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

Pass the extracted folder or its original `.7z` directly. Both select the
bundled unlocked compatibility profile when no explicit profile is supplied.
Automatic unlocked launches also select the request-scoped virtual audio
cycles needed for repeated keypad and menu input. The automatic launcher
accepts both the new and previous save-state profiles and keeps the saved
audio policy when restoring.
Use `--config profiles/ot208-unlocked.toml` to select its historical strict
audio-cycle policy explicitly. Add `--set audio_cycle_policy=virtual-request-cycles`
to enable repeated audio requests with that explicit configuration.

```powershell
python run.py "C:\firmware\OT208_ALNL1_Unlocked" --sim
.\w5200emu-release.exe "C:\firmware\OT208_ALNL1_Unlocked.7z" --sim
```

The shared phone window opens by default with either firmware variant.
`--window` requests it explicitly and `--headless` runs without it.
With the recognized locked image, the terminal lists and ignores
`--sim`, `--no-sim`, `--operator-name`, durable-storage options, and
`--stop-at no-sim-ready` when supplied. Boot proceeds to the native logo.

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

**Phone → Start without SIM…** explains the unlocked **Insert SIM → Enter**
menu route; no code is required. Directly below it, **Change language…** shows
the concise [English instructions](language-instructions.md). See also the
[no-SIM guide](no-sim-instructions.md).

The [shared phone host interface](shared-host-window.md) opens by default,
showing original RGB pixels with the native contact map.
For the unlocked variant, Enter=OK, F5/F6=softkeys, F7=Star, F8=Hash,
F10/F11=Send/End, arrows=navigation, Escape=End and number-row scancodes=digits. The
[composed native map](unlocked-keypad-mapping.md) includes the driver-to-MMI
conversion; the original image retains its separate mapping. Internal contact
transport, native dispatch and visible Star insertion are confirmed. Follow the
[historical physical F3 procedure](physical-star-acceptance.md) records the
separate diagnostic-window test; physical keyboard acceptance remains open.
F2/F3/F4 are reserved for the shared save/select-slot/load controls.
Host preferences use `--host-config` and `--host-set`; `--scale auto` fits the
desktop using integer scaling. The authentic frame remains visible when stopped,
with no further guest contact forwarding. Reset starts a fresh native boot;
explicitly configured [external storage](persistent-storage.md) preserves its
committed NOR and virtual records. Choose the test SIM at launch and use
the shared Interfacing menu for Wired AT. Direct typing and portable NVRAM
operations remain unavailable. Close normally, or use
`--exit-on-stop` for automation.

PNG and raw RGB565 captures are saved under a unique `frames` subdirectory.
Only native frame 1 produces the first-frame announcement and `first-frame.*`
files. A restored session keeps the firmware's frame numbering and continues
saving numbered captures, metadata and `last-frame.*`. `--capture-limit`
bounds numbered PNGs (default64). `--stop-at first-frame` returns0 after the
actual guest store completes; a later unsupported access returns1 with the
already-rendered frame retained. The default headless budget is1000quanta;
`--max-quanta 0` runs without a budget. Windowed runs have no default budget.
The exact locked image is automatically capped at its first frame, with
`automatic_logo_cap` and `support_limit` recorded in its diagnostic. Its retained
window displays "Locked: startup logo is the support limit".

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
Console lines headed `[OT-208 queue transfer]` give the send sequence,
zero-padded to at least six digits, and the SHA-256 of the message payload.
The full transfer record remains in `trace.jsonl`.
The [example override profile](../../../profiles/ot208-bringup.toml) lists
the current virtual-board identity and deterministic seed inputs.

## Evidence index

- [Bring-up policy and virtual input limits](bring-up-policy.md)
- [M0/M1 backlog](backlog.md)
- [Current feature milestones and remaining acceptance](runtime-feature-milestones.md)
- [Native IRQ/SIM execution preserving unknown FM saved lanes](fm-irq-spill-evidence.md)
- [Resource99 shutdown stop and partial analog-control clear](shutdown-analog-low2.md)
- [Bounded host work and measured performance scope](performance.md)
- [Authentic startup-frame acceptance](first-frame.md)
- [Locked and unlocked firmware boot comparison](locked-unlocked-boot-report.md)
- [Verified native post-logo animation image](post-logo-animation.md)
- [Native no-SIM standby and input-readiness evidence](no-sim-standby.md)
- [Verified native keypad routing](keypad-route-and-native-buffer-evidence.md)
- [Key preprocessing blocked on native audio stop](keypad-down-up-native-audio-stop-evidence.md)
- [Approved bounded first audio-stop test policy](virtual-wt-stop-service-proposal.md)
- [Second playing-stop binary and matching-source evidence](second-wt-stop-binary-evidence.md)
- [Separately approved bounded second audio-stop test policy](virtual-second-wt-stop-proposal.md)
- [Unknown-preserving native audio-off register clear](opaque-audio-off-control.md)
- [Second native audio-off clear and actual software state2](second-audio-off-control-evidence.md)
- [Actual native audio-stop cleanup and state2](native-audio-stop-runtime.md)
- [Known control bits with unknown analog reserved bits](opaque-analog-audio-power-read-evidence.md)
- [Same-word analog control clear with unknown upper bits](opaque-analog-audio-power-low2-clear-evidence.md)
- [Native shutdown task and queued power request](analog-shutdown-task-evidence.md)
- [Second native coefficient copy for the keypad tone](second-upsampling-fir-copy-evidence.md)
- [Key-down tone identity and later start boundaries](second-keytone-audio-start-evidence.md)
- [Second MED configuration cycle](second-med-afe-configuration-evidence.md)
- [Second native MCU838 output without a new DSP input](second-vbi-audio-notification-evidence.md)
- [Approved bounded first keypad-tone start inputs](virtual-keytone-start-proposal.md)
- [Native queued analog-zero output](queued-analog-zero-request-evidence.md)
- [Third native queued analog-FF output](third-queued-analog-ff-evidence.md)
- [Unlocked matrix, driver and UI-key composition](unlocked-keypad-mapping.md)
- [Native mode4 paired gain44 configuration](native-audio-gain44-evidence.md)
- [Native Star contact and visible number-editor transition](native-star-ui-transition.md)
- [Fresh-reset internal Star transition probe](headless-star-transition-probe.md)
- [Physical host-key acceptance procedure](physical-star-acceptance.md)
- [Unified host window and controls](shared-host-window.md)
- [Complete save states and verified warm continuation](save-states.md)
- [Read-only no-SIM-ready development checkpoint](no-sim-ready-checkpoint.md)
- [MMIO register-observation performance and invariance checks](mmio-register-observation-cache.md)
- [Pending-FF keytone ordering evidence](pending-ff-keytone-start-evidence.md)
- [Pending-FF operation reassertion](pending-ff-operation-reassert-evidence.md)
- [Pending-FF second VBI output](pending-ff-second-vbi-evidence.md)
- [Distinct pending-FF restart output](pending-ff-restart-output-evidence.md)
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
- [Native sequential `*1` transition](native-star-one-transition.md),
  [third stop](third-wt-stop-evidence.md) and [measured performance work](performance.md)
- [Native End return to no-SIM Home](native-end-home-return.md),
  [fourth audio programming](fourth-audio-programming-evidence.md) and
  [third-tone queued CPU outputs](keytone-cycle3-power-output-evidence.md)
- [Evidence ledger](evidence-ledger.csv) and [memory map](memory-map.csv)
- [Current runtime feature milestones](runtime-feature-milestones.md),
  [reusable native audio requests](request-audio-cycles.md),
  [epoch state histories](audio-epoch-states.md), [host MIDI sound](host-midi-audio.md),
  [persistent phone storage](persistent-storage.md) and [native AT and raw UARTs](serial-interfaces.md)
- [Persisted cold-boot evidence](persistent-cold-boot-evidence.md) and
  [independent replacement scan-job receipts](receive-job-epochs.md)
- [Later native SIM setup](sim-native-command-setup.md),
  [third SELECT transport](sim-later-select.md) and
  [fourth GET RESPONSE transport](sim-later-receive.md)
- [Registered native SIM task frames](sim-native-task-frames.md),
  [new-reset BCCH fixture](sim-bcch-fixture.md) and
  [cold STOP/ACK routing](sim-cold-quiet-routing.md)
- [Native shutdown progress](native-shutdown-progress.md),
  [Feeling_Off programming](shutdown-audio-programming.md),
  [separate shutdown audio start](shutdown-audio-start.md) and
  [passive final-shutdown receipts](native-shutdown-lifecycle-receipts.md)
- [Native shutdown-audio FF and wait return](shutdown-audio-queued-ff.md)
- [Final native analog-zero and AFE shutdown cleanup](shutdown-final-cleanup.md)
- [Native RTC request, virtual board power-off and durable commit](virtual-rtc-power-off.md)
- [Completed SIM DMA, observed status and the separate IDLE fence](sim-dma-completed-emi-fence.md)
- [First completed-transfer IRQ discard](sim-dma-irq-recovery-fence.md) and
  [later shutdown SIM mask](shutdown-sim-off-probe.md)
- [Debug/release packaging](packaging.md)
- [SOS and both hands-free modes](sos-test-matrix.md),
  [no-SIM outgoing/Cancel/Home UI cycle](no-sim-speaker-off-cancel.md),
  [native TEST SIM `11` with released keys](native-sim-second-one-transition.md),
  [SIM Clear returning visibly to Idle](native-sim-clear-idle-transition.md),
  [native pending ToneOn](wt-stop-pending-native-tone.md),
  [voice request](voice-afe-requests.md), [headset transport](virtual-headset.md)
  and [observed GPT wake](retired-sim-gpt-irq-recovery.md)
- [Reconnaissance log](../../../recon/runtime-discoveries.md)
