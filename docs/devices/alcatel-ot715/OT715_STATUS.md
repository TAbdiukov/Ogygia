# Alcatel OT-715 current status

The supported KK188451 image executes its original ARM/Thumb bootstrap, RTOS,
menus, graphics, input and storage routines with an OT-specific board model.
Guarded compatibility HLE supplies the missing factory data and bounded offline
peripheral endpoints. This is a usable compatibility implementation with the
limits below, rather than a claim of complete handset fidelity.

This page describes the current policy. The [device guide](README.md)
contains launch instructions and controls; the [evidence catalog](EVIDENCE.md)
separates operating guidance, implemented policies and historical investigations.
Firmware, reference recordings and runtime captures remain external. Compatibility
evidence is tied to the supported image SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.

## Implemented and validated behavior

| Area | Supported behavior and evidence | Limit |
| --- | --- | --- |
| Boot and UI | Original SIM/no-SIM startup, menus, LCD rendering, physical keypad, [queued rapid on-screen taps](../../shared/rapid-keypad-clicks.md) and optional [direct typing](ot715-direct-typing.md) | Local test SIM and guarded factory fallback; full peripheral coverage is unproven |
| Games | Native Killer Expo initialization, update/render and physical 6/4/2/8/5 controls; Run Run Run input/exit under [bounded elapsed pacing](ot715-game-responsiveness.md) | Complete game-event coverage and saved scores remain unproven |
| Cyberpoint | Optional visible Games choice and native menu/Training route; [controls and evidence](ot715-cyberpoint.md) | Off by default; a compatibility hack, not an original exposed Games entry |
| Phone storage | Delayed native NOR writes and English language persistence across a cold process restart; [milestone validation](ot715-milestone-validation.md) | Other setting/application save paths require their own evidence |
| File import | Native creation, writes, close and readback with shared progress; [transfer evidence](file-transfer.md) | OT-715 media extensions, standby and writable NOR required |
| WAP | Native WSP 1.0 and compiled WML over the opt-in GPRS UDP bridge; Optimization Slider profile setup and NOR persistence; [Internet setup](README.md#internet), [startup validation](wap-startup-validation.md) | Internet starts off; a WAP gateway must compile text WML; cellular data and full WTP segmentation are outside coverage |
| Identity and battery | Original packed identity conversion and display; native factory checksum, ADC filtering and 100%/4200 mV reporting from a coherent [virtual factory container](ot715-virtual-battery.md) | Identity and calibration are explicit synthetic board policy; physical OTP/calibration are unknown |
| SEQ sound | Original startup sequence and all 24 catalogue SEQ synthesis plans with native request/transport/stop/cleanup; [preview evidence](ot715-ringtone-previews.md) | Approximate instruments; exact DSP synthesis and launch/prebuffer behavior remain unverified |
| IAL sound | All ten assets use the original ARM interpreter, note countdown and tone register; [tone evidence](ot715-ial-tone.md) | Provisional factory tuning/gain and a shared pulse approximation |
| VOX and Games sound | Thirty recovered resources (12 catalogue, 18 Games), 3,007 encoded frames match the original PC Suite preview; guarded native stream1 playback and retained-state replay; incremental decoding, exact native host PCM transport and guarded ARM/MMIO/LCD dispatch reduce host overhead; [distortion evidence](ot715-vox-distortion.md), [VOX evidence](ot715-vox-playback.md) | Continuous realtime playback remains unresolved: the final Cow capture retains every chunk but has 76 ms of gaps; exact handset DSP timing, amplifier response and physical gain/filter calibration remain unknown |
| Held C and shutdown | Finite approximate menu C cue through native DATA/acknowledgement/cleanup; original final transaction, bounded wait and power removal; [shutdown evidence](ot715-shutdown.md) | Home's later file request cancels the immediate cue before DATA; real handset Home timing remains unresolved |
| Infrared and wired AT | Native UART/SIR initialization and Infrared activation/deactivation; separate optional wired UART0 [AT interface](ot715-infrared-at.md) | Optical IrDA/IrCOMM negotiation is unsupported; wired cable and Infrared are exclusive |

The sound models use the supplied firmware's commands and resources. The
[field investigation](ot715-ringtone-field-evidence.md)
supports inferred melodic reset program 0, original ROM channel 9 kit selection,
the corrected IAL octave and its harmonic-family approximation. Recovered
lookup/parameter bytes and remaining acoustic fits are distinguished in the
[kit synthesis evidence](ot715-percussion-rendering.md).
Recordings and original PC Suite binaries are development evidence, never runtime
playback assets.

The offline [virtual RF profile](ot715-virtual-radio-profile.md)
allows native initialization and reference-counted resource teardown. This fixes
the cached-zero-handle fatal route; it provides no cellular service. Native
power-off also completes after [Killer Expo audio](ot715-game-exit-shutdown.md)
and after [Infrared followed by a second C hold from Home](ot715-infrared-shutdown.md).
The first Infrared C hold completes its cue and returns Home. Powered-off
save/load remains stopped with no replayed PCM, and the host window keeps **Reboot phone**
available.

## Defaults and compatibility boundaries

The validated JSON model profile is [profiles/alcatel-ot715.json](../../../profiles/alcatel-ot715.json).
Shared host settings use `--host-config` and `--host-set`; model fields use
`--config`. The principal defaults are:

| Selection | Default and meaning |
| --- | --- |
| `factory_resource_fallback` / `auto_power_on` | `true` / `true`: hash-guarded missing factory resources and native virtual power-key startup |
| `sim_inserted` / `serial_cable` / `enable_cyberpoint` | `false` / `false` / `false`: optional local SIM, virtual wired accessory and Games hack |
| `quantum` / `cpu_work_scale` / `cpu_slice_divisor` | `1000` / `"1/2"` / `1`: 500/3,000 requested instructions per low/high selector board phase |
| `free_counter_ratio` / `timer0_board_clock` | `"6144/325"` / `true`: independent board-time Timer0; Timer1 calibration and Timer2 retain work-domain policies |
| `nor_deadline_clock` | `false`: deadline-only NOR remains an uncalibrated diagnostic experiment; elapsed startup audio was not preserved in its recorded trials |
| `sound_diagnostics` | `true`: supported startup/SEQ/IAL/VOX paths run; unsupported requests from checked callers take original error paths and are logged; unproved callers and structural errors remain strict |
| Host `timing_mode` | `auto`: elapsed time in a window, deterministic progression headlessly |
| Host `native_poll_cache` | `true`: guarded DSP/IRQ-read and repeated-store acceleration; `false` selects the diagnostic reference path |
| Host `allow_any_input` / `rotation_controls` | `false` / `true`: Direct typing is opt-in; screen/D-pad rotation controls start visible at 0° |

The sixfold CPU selector relation and instruction allowance are compatibility
work policy, not MHz or a cycle model. Requested work, committed instructions,
board time and host time must be measured separately. Normal elapsed catch-up
is bounded by available CPU phases; proved waits and CPU sleep allow independent
devices to progress. This preserves native input admission while a slow host can
still run below real time. See [virtual clock](ot715-virtual-clock.md)
and [ringtone pacing](ot715-ringtone-pacing.md).

`--no-factory-resource-fallback` selects strict bring-up with the erased factory
tail, rather than the normal usable phone profile. `--no-sound-diagnostics`
selects strict sound handling without removing factory compatibility; unknown
callers and structural DSP errors can still stop. Supported offline emergency
requests reach the original voice-unavailable result, including the scoped
Hands-free configuration. Calls, live radio/network services, arbitrary modem
commands and optical IrDA remain outside coverage.

## Storage and save states

Persistent phone storage contains writable NOR deltas. Normal Reset, SIM changes,
Cyberpoint changes and cable attachment changes retain that storage.
`--fresh-nvram` restores the supplied image baseline. `--read-only-nvram` also
rejects guest flash writes/erases, so fresh native filesystem initialization needs
writable storage. Keep separate files for different firmware images.

The [native cursor timer](ot715-cursor-timing.md) uses a labelled half-second
compatibility cadence in the factory profile. The physical factory byte remains
unknown; GSM, CPU-work and audio clocks retain their existing rates. Older
complete states with the minimum-delay cursor policy require Reset.

Complete save states are separate from persistent storage and diagnostic dumps.
They require matching firmware, settings and guarded board/transport identities.
Changed factory layouts, work/timer policy, VOX transport and shutdown histories
can reject older OT archives before replacement. Start from Reset and create new
states under the current defaults. An explicit `cpu_work_scale=1` profile can
match an older work-rate state only if all its other policies remain compatible. Do not translate old
synthetic pointers or infer compatibility from usable NOR alone. See
[shared save states](../../shared/save-states.md).

## Validation and remaining limitations

Detailed pages record each source revision, configuration, fixture/native scope
and outcome. Older complete-suite counts, package smokes and startup durations
are historical evidence; they do not constitute a complete regression of the
current source. Later RF/C/shutdown follow-ups have focused/native/package
validation, with full regression excluded in those recorded runs at the user's
request. Overlapping focused selections are not summed into a new suite total.
The [chronological status record](ot715-status-history.md)
preserves those results and their failures/skips; the [milestone validator](ot715-milestone-validation.md)
provides a repeatable fresh-reset game/persistence route.

Physical CPU silicon/frequency, electrical clocks/reset values, flash latency,
complete DSP ISA execution and full peripheral behavior remain unverified.
The approximate 5–6-second real-handset startup target and live audio/display
wall synchronization are not established. Host-load-sensitive timings and
instrumented captures must not be used as current performance guarantees.

Firmware-dependent checks require the external
`OT715_FIRMWARE` image; without it they skip. A skip is not a pass.
