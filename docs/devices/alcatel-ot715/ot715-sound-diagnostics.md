# OT-715 diagnostic sound requests

`sound_diagnostics=true` is the default OT-only diagnostic HLE policy. The original startup tune still
runs through the native filesystem, parser, DSP START/data/STOP/RELEASE route
and existing synthesis endpoint. Bounded, image-checked native SEQ ringtone
requests now remain enabled with explicitly approximate instruments; see
[preview implementation and evidence](ot715-ringtone-previews.md). Supported
IAL and VOX/Games requests also use their separate guarded endpoints. Unsupported
requests from admitted, checked callers take original driver failure paths before
allocating or publishing their sound messages. Unproved callers and structural
errors retain the strict native route.
This is a deliberate temporary loss of unsupported audio, not a recovered
hardware implementation or a successful DSP response.

The proved long-C selector 1 caller 03C0A543 is now admitted through original
event 190C and 1709 packing. A delivered generated unit can use the
[explicitly approximate cue model](ot715-c-key-sound.md), but fresh physical C
playback now completes through DATA and native cleanup in a fresh menu-held-C
run. Virtual RF data repairs native cleanup; Home's later file request genuinely
cancels its earlier cue before START. Selector 0
and selector 1 from other admitted callers retain the existing key decline;
unproved callers remain strict. This does not
admit the separate later generated-tone selector 44 or other event 1907 requests.

Use `--no-sound-diagnostics` (or profile `sound_diagnostics=false`) to exercise
the strict sound implementation and its narrow factory-resource guards.
Disabling factory compatibility also leaves the original strict path active.
The shared ARM core and LG W5200 audio are unchanged.

## Original failure boundaries

The external raw image establishes these request/error blocks. Hooks retain the
known native BL return addresses, SVC/Thumb state, original API prologue and
the current created task's actual stack allocation. Changed instructions,
metadata, caller context or factory policy do not authorize a redirect.
Unproved callers keep the original strict route.

| Request | Observation boundary | Original error block/status | Allocation prevented |
| --- | --- | --- | --- |
| Physical key tone, public `03C02D8C` | `03C02D90` | `03C02D94`, `10003C00` | event `190C` |
| Generated tone, public `03C0580E` | `03C05816` | `03C0581C`, `10004405` | event `1907` |
| Generated tone array, public `03C05896` | `03C058AC` | `03C058AE`, `10004404` | data copy and event `1909` |
| General stream, public `03C0592E` | `03C05934` | `03C05952`, `10003C00` | event `1905` |
| Volume property/ramp, public `03C05A0A` | `03C05A12` | `03C05A16`, `10004402` | event `190F` |

These native statuses originally describe invalid or unsupported arguments;
diagnostic HLE deliberately applies them to unsupported emulated audio too.
It selects the existing error block; firmware instructions perform the return,
stack restoration and cleanup. Stream source-kind0 still runs original
`03C384D6` buffer cleanup. At `03D19AA6`, the general stream caller checks the
failure and leaves its playback-owner fields unchanged. No native stop,
initialization completion or asynchronous event is suppressed: in particular,
event `1916` from `03C02E78` is initialization completion, not a playback API.

The exact native preview property `(0,6,3)` is allowed through event190F and its
original cached-level consumer. Format1's ramp flag is zero; this path does not
require the unknown170F ramp delay. Other unsupported properties from the
checked property caller still decline; unproved callers remain strict.

## Voice memo recording

Tools entry `23` opens native view `0x0127` (**Voice memo**). With
`--no-sound-diagnostics`, Record opens the speaking prompt and the original callback
`03CD5794` queues template `0x14` through `0x1405C`. The ARM transmitter then
writes halfwords `030C 0000 FFFF` to the sparse DSP mailbox and publishes
its header at `0x6022`. Continuing that transfer in isolation leaves the
prompt waiting and exposes additional unsupported DSP and RF operations.

The default sound policy guards the verified Voice memo caller of
`03DD51DA`, including the bound view, native UI task, stack and request
pointers. It selects the routine's original failure return before allocating
the recording request. The caller consumes status `1` and draws
**Service not available !**. Dismissing the warning returns to Voice memo,
and Back returns to Tools. The emulator supplies no recording samples or
DSP replies. `sound-errors.jsonl` records the declined request.

## Startup and later SEQ allowance

The public request contains encoded file ID `90A3A307`, source-kind1, format1,
not a physical ROM pointer. Original A0 catalogue record `03B3DF68` contains
ID `A307`, length `86` hex (134 bytes), and `Drum.SEQ`. Original A3 bank `03AFB644`, index7,
has offset `23C`, locating the startup `.SEQ` at `03AFB880`. The catalogue,
bank/index, original startup bytes, API code and callers remain checked against
the exact external image. Later SEQ requests, including Drum replays, use a
separate descriptor-bound melody endpoint after startup acknowledgement.
Supported IAL requests use the separate [original tone-register path](ot715-ial-tone.md),
and supported original VOX/Games requests use their [guarded stream1 endpoint](ot715-vox-playback.md).
Unsupported forms from the checked stream caller remain declined. Each endpoint
checks its original producers and ownership; SEQ approximate timbres and its
provisional EOF playback epoch remain
separate from VOX decoding and native file EOF.

## Scoped resources and remaining unknown fields

**CONFIRMED:** `170C` is not another seven-byte key-tone row. Native
`03C04196..03C041A2` reads one byte after obtaining a `.VOX` descriptor,
extracts bits4/5 into0307EBA5. Separately, the SEQ branch03C040CA..DA
caches the low nibble;03C05272 tests its bit3 for alternate maximum-volume
calibration. The VOX two-bit value cannot supply bit3. Neither extraction
establishes the VOX codec or a transport mode.
Supplying seven zero bytes would silently choose unproved behavior.
Current [VOX resource guards](ot715-vox-resources.md) supply a single provisional
zero byte to the established stream1 consumer, and the guarded SEQ header fallback
also uses its zero low nibble. These narrow continuations do not admit other
170C callers or establish physical option calibration.

**CONFIRMED:** consumers `03C04E5E` and `03C054F4` read the `170F` byte as a
volume-ramp delay for native event `1925`, timer unit3. It is not note/sample
data. A nearby `170F` literal is also decremented by two before a different
getter, producing resource `170D`; that caller is not evidence for `170F`.
Diagnostic decline avoids creating the unsupported request rather than
fabricating either field or weakening an active DSP owner's guards.

## Durable evidence and save states

Each declined request is written and flushed to `sound-errors.jsonl` inside the
phone's output directory, independent of enabled trace categories. It records
PC, ARM/Thumb state, CPU mode/CPSR, guest phase/time, frame count, created task,
all registers, LR/SP, bounded caller-stack words, copied request metadata,
bounded source evidence, repeated-request count and original failure status.
The known encoded A3 catalogue is inspected for diagnostic source evidence;
unresolved handles remain opaque. RAM/source reads are bounded and never
consumed by firmware as substitute resources.

Rotation retains the current file plus `sound-errors.jsonl.1` through `.4`,
at most one MiB each. Repeat-key bookkeeping retains at most 256 keys.
Evidence is persisted before selecting the error path; a disk error does not
authorize an unlogged guest change. The host-only manager, log path, counters
and hooks are excluded entirely from save-state data and reconstructed from
the matching profile. Strict and diagnostic archives have distinct identities;
loading one under the other policy is rejected before replacing the live phone.

Focused validation: `tests/test_ot715_sound_diagnostics.py`, **26 passed,
0 skipped, 5.45 seconds** using the original external image. Tests execute
original error blocks, confirm status and stack restoration, prevent allocator
entry, check source-kind0 cleanup, preserve native sound/DSP state, verify the
startup allocation and catalogue, exercise durable rotation/repeat logging,
reject altered provenance and reconstruct save-state host hooks. The isolated
kind0 test observes the original free call with a fixture heap boundary;
complete fresh-reset validation separately exercises the real allocator.
Whole-phone boot/game/persistence and packaged-build results belong to the
final integration evidence, not this focused test result.

## Historical native UI/game/persistence integration, October 5

These measurements predate current VOX/Games playback and the key-tone callback
extensions. The recorded diagnostic decline and stopped strict run below remain
evidence for that revision; see [VOX playback](ot715-vox-playback.md) and
[key-tone lifecycle](ot715-key-sound-stream.md) for the subsequent admitted routes.

With the then-selected `timer0_board_clock=true` and `sound_diagnostics=true` defaults,
the fresh physical-key game runner passed original Killer Expo initialization,
update/render execution and all digits 6/4/2/8/5, including the native projectile
producer and committed input return. Disabled joystick movement also remained
unchanged in paired native comparisons. The diagnostic decline lets digit 5
return without fabricating the unknown `170C` calibration byte; it does not make
the projectile sound supported. Captures are under
`artifacts/devices/alcatel-ot715/diagnostic-default-milestones-20261005/game/`.

The fresh native settings writer and NOR-only cold reader also passed. Physical
Language selection wrote `622B=01`/`6205=04` through the original delayed filesystem
and NOR route; the new process's original getters returned 1/4 and its native
screen checked English. Source, configuration, protected NOR and external image
checks passed. The corrected reader reobserves a transient missing menu during
redraw; the preceding reader's tool exception is retained separately rather
than counted as a successful run. Those reports are under
`artifacts/devices/alcatel-ot715/diagnostic-default-persistence-recheck-20261005/`.

These successful UI/storage results validate bounded diagnostic decline, not
strict post-startup sound. An isolated `sound_diagnostics=false` fresh writer
previously completed eight native START/CONTROL/DATA/RX/acknowledgement cycles
and seven STOP/RELEASE cycles, then stopped at phase 17648/quanta 4856 when
original `03CD85E4` returned from action 6 enqueue after the preceding endpoint
was already acknowledged. The mailbox was empty; the prestart guard rejected
unmodeled post-DATA replacement/arm ordering. That stopped boundary is historical;
later [key-tone lifecycle evidence](ot715-key-sound-stream.md) establishes scoped
native1918, callback STOP/cancellation and retained FIFO handling.
At that checkpoint diagnostic mode declined those checked originating requests
earlier and preserved all accepted startup, mailbox ownership, acknowledgement
and lifecycle guards.
Unproved callers and structural DSP failures still stop explicitly; this is not
a blanket catch-and-continue policy for every future sound error.

The final repository suite passed 5275 tests with27 skips and no failures;
both debug/release packages passed their installed SIM/no-SIM startup smokes
and retain the same canonical startup WAV. LG package audio/AT/display/input
smokes passed separately. See [historical complete validation](ot715-milestone-validation.md#earlier-complete-repository-and-package-validation)
for source identity, skips, package audits and the limits of those results.
