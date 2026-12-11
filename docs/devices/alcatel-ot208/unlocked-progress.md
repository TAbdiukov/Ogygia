# Unlocked firmware continuation

The external ALNL1 package reaches native no-SIM Home with the unlocked
compatibility profile. The locked image reaches its native logo and encounters
the original Security Engine boundary during strict continuation.
[Locked and unlocked boot comparison](locked-unlocked-boot-report.md)

The launcher recognizes the verified scatter directory or original `.7z` and
selects the unlocked profile, including bounded request-scoped audio cycles.
An explicit `profiles/ot208-unlocked.toml` selects the finite bring-up
profile. Both use the same external firmware package.

## Current GUI and input boundary

The profile completes the [native startup animation](post-logo-animation.md)
and enters [no-SIM standby](no-sim-standby.md). The firmware registers its
softkeys and renders “Plaats SIM” with Opties/SOS. Clean reset and warm
restoration are verified through the same native
[no-SIM-ready boundary](no-sim-ready-checkpoint.md).

Native contacts reach the keypad worker and MMI. Headless probes verify Star
to the `*` editor, digit 1 to `*1`, and a released End back to native Home.
An on-screen Star press in the shared window also reaches the editor. Physical
keyboard acceptance depends on a separate captured host-key input.
[Star evidence](native-star-ui-transition.md) · [Star and digit 1](native-star-one-transition.md) · [End back to Home](native-end-home-return.md) · [Shared window](shared-host-window.md)

The finite audio-stop services supply seven guarded notifications and 42
halfword test reads per accepted request. Firmware drains its buffers and
performs its own cleanup and state transitions. Controlled keytone start
requires a fresh native request and the corresponding wait. With the
request-scoped audio profile, continued native contacts include `*#06#` and
additional keypad and menu routes. The native down/up records identify
contact 7 as Star and contact 18 as LSK.
[First stop](virtual-wt-stop-service-proposal.md) · [Keytone start](virtual-keytone-start-proposal.md) · [Request-scoped audio](request-audio-cycles.md) · [Key mapping](unlocked-keypad-mapping.md)

Native routes also reach the no-SIM options, menu, settings and language
selection. The English setting survives a fresh cold boot using exported
native data. The documented shutdown route commits the NOR/virtual-record
pair and reaches a frozen powered-off state after the firmware's own
RTC power-off request. **Phone → Reboot phone** can boot that persisted data to Home.
[Menu and settings](native-menu-settings.md) · [Shutdown](virtual-rtc-power-off.md) · [Persisted reset to Home](post-shutdown-cold-home.md)

Matching-profile [save states](save-states.md) preserve complete
CPU, memory, device and request histories. They retain consumed input budgets
and cannot be reconstructed from diagnostic RAM and JSON dumps. See
[runtime feature milestones](runtime-feature-milestones.md) for the verified
routes and separate unresolved limits.

## Current SIM checkpoint

With the local TEST SIM selected, native startup completes 139 transactions
and reaches Idle/Searching with Radio/Dir. and native digit handlers. Complete
states retain the SIM and DMA history and continue through a native Star
editor transition. This is virtual SIM operation. Physical card timing,
RF/network registration and further input routes require their own evidence.
[TEST SIM standby](sim-native-standby.md) · [SIM-present Star](native-sim-star-transition.md)

The silent-card path consumes one guarded virtual no-ATR input after the
native command and mapped interrupt. Native code stores result FD and status
20 and resumes its own task. The bounded shutdown policy then models the observed
read conventions and fixed deadline for the first virtual SIMOFF40 input. The
next three startup attempts use fresh request and cleanup histories. The
selected delays are emulator timing policies. Unknown lanes in status,
diagnostic and deactivation reads retain their guards.
[SIM startup](sim-startup-evidence.md) · [No-ATR policy](virtual-sim-no-atr-candidate.md) · [Shutdown](virtual-sim-deactivation-candidate.md) · [Retry limits](virtual-sim-initial-retries-candidate.md)

## Approved clear provisioning policy

The explicit `provided-clear` policy requires the verified ALNL1 image,
matching `SECURE_RO` hash, expected native wrapper and ABI, mode, seed and
ordered source words. It supplies 514 words from the external package once.
The guest performs every destination store at `0x1E5A8` and returns through
native code. The complete 2,056-byte destination equals the external
`SECURE_RO` input. Strict profiles, mismatched requests and unsupported
Security Engine outputs remain diagnostic.
[Boot comparison](locked-unlocked-boot-report.md) · [Native call-chain evidence](security-engine.md#unlocked-package-still-requests-mode14)

## RTC alarm fields

The native alarm reader loads the seven second, minute, hour, day, month,
weekday and year fields through exact halfword registers, starting at
`0x80210030`. The model retains the alarm independently of the calendar
using zero-reset, immediate-write and fixed-clock semantics. Alarm interrupts
remain unsupported.
[MediaTek MT6223 datasheet, RTC register definitions](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=173)

## Approved virtual runtime storage

Virtual NVRAM requires the unlocked UI-first profile and the clear
provisioning policy. Its bounded runtime registry only decodes completed
records issued by the emulator for the same native path and seed. Each
transaction checks the live native caller, record size, checksum, padding,
ordered source words and output port. An odd word count also requires the
native source-only trailer writes before enrollment. Firmware performs its
own output stores and filesystem calls.

Native initialization completes the `ST33A000` and `ST33B000` records
with 475 virtual output words each and the two source-only trailer writes.
The reversible storage encoding is an emulator policy. Imported hardware
ciphertext remains unsupported. The persistence layer can export eligible
native NOR/virtual-record pairs and restore them at reset.
[Persistent storage](persistent-storage.md)

## UART gate no-op

The native channel 2 UART gate path leaves its selected mask clear. Its
halfword zero store to the write-one-to-set register `0x80000314` preserves
the retained gate state. The model requires the documented width.
[Power gates](power-gates-evidence.md) · [Serial interfaces](serial-interfaces.md)

## Security-sector identity and native validation

The native flash helper reads the ten-byte NVRAM LID0050 identity through the
SecSi view at offsets `0x100` through `0x109`. The unlocked storage profile
uses a labelled virtual identity derived from the external image's native
default at `0x082321B6`. It preserves the first seven and last two bytes and
derives byte 7 from the native checksum. The checksum sums the low nibble and
the decimal digit sum of twice the high nibble for each of the first seven
bytes, then takes the negative total modulo ten. Independent native
execution verifies the rule. The physical flash-sector mapping and factory
identity remain unknown. [Flash evidence](flash-evidence.md)

## Native interrupts, timing and task dispatch

The unlocked board retains documented timer and configuration fields,
bounded flash erase/program, and shared-width DMA/ACIF writes. The IRQ
profiling loop uses TDMA quarter-bit time. The relevant native wait crosses
the `0..4999` counter wrap under the selected clock ratio. Unknown or
unvisited device completions remain diagnostic.
[TDMA evidence](tdma-evidence.md) · [Clock domains](clock-domain-evidence.md)

The native task observers verify 24 creation returns, a validated scheduler
dispatch and keypad-worker entry. Matching successful native send/receive
returns, FIFO provenance and distinct task contexts establish the L4-to-MMI
message exchange. These checks observe native execution and preserve firmware
queue ownership. [Native queue evidence](queue-evidence.md#native-cold-run-acceptance)

## Passive DSP setup and canonical clock gates

PATCH1 retains native word and halfword descriptor writes at their verified
widths. AFE retains documented configuration, and the canonical halfword
power-down states support the write-one-to-set and write-one-to-clear aliases.
PLL configuration reads return the actual retained write, with unsupported
readiness and completion outputs guarded.
[PATCH1](dsp-patch-evidence.md) · [AFE configuration](afe-config-evidence.md) · [Canonical power gates](power-gates-evidence.md)

## BSI, power-control configuration and explicit DSP peer

The native startup configures BSI slot banks and passive controls. APC
supports verified passive modes and AFC retains its documented passive fields
and bounded native digital-output copy. These models supply no physical RF
measurement or analog readiness result.
[BSI](bsi-evidence.md) · [APC](apc-evidence.md) · [AFC](afc-evidence.md)

The explicit `dsp_policy=boot-peer` requires the unlocked image, UI-first
mode and startup configuration. It validates the reset/release sequence, live
code and PATCH1/table state before accepting native patch records and the
guest-computed trailer. Ready and chunk acknowledgements are scoped emulator
inputs. The verified native exchange contains 44 records, three chunk
acknowledgements, eight native trailer halfwords and 129 MCU-authored
post-ready entries. DSP instruction execution and arbitrary mailbox outputs
remain unsupported. [DSP boot-peer evidence](dsp-boot-peer-evidence.md)

## Analog initialization and revision policy

The BFE/MIXED opaque read guard covers only the proved nonessential CALRCOUT
lanes and exact live-code context. Raw native execution verifies that all
eight combinations of the unknown high bits preserve branches, final
registers and writable outputs. An essential use stays diagnostic.

The profile selects virtual analog revision `0`. Only the verified native
readers can consume it. Physical analog revision, calibration and measurement
outputs remain unknown. Battery/temperature inputs are also explicit virtual
values, interpreted by the guest's native defaults.
[Analog revision evidence](analog-revision-evidence.md) · [ADC evidence](auxadc-evidence.md)

## Digital output initialization and guarded unused DSP data

Native coefficient writes retain their documented ten-bit payloads. AFC and
BPI retain MCU-authored digital output fields, including the observed paired
CON2-to-CON4 echo. Physical RF and analog effects remain unknown.
[BFE evidence](bfe-config-evidence.md)

The DSP boot-word guard permits an opaque representative only after the
verified table exchange and native register-discard proof. Its stored bytes
remain guarded against guest reads, instruction fetches and functional model
reads until a known overwrite. All 65,536 source halfwords follow the same
native return tail, with output variation confined to the guarded RAM slot.
[Opaque DSP word](opaque-dsp-word-evidence.md) · [Native MCU/DSP shared words](sherif-evidence.md)
