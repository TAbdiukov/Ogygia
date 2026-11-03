# Unlocked startup route toward Home

This records the current 2026-11-03 state and preserves the earlier dated
look-ahead for the external ALNL1 unlocked image, composed SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
**SIM-present operation and shared physical keyboard acceptance remain open.** Native
no-SIM Home, a user Star-button transition and internal End back to Home are
confirmed. The locked/
original image remains shelved at its native startup logo. Desktop/cursor
automation is disabled.
Addresses and setting/timer IDs are hexadecimal; operation counts are decimal.

## Current executed state, 2026-11-03

The completed normal-profile fresh-reset execution supersedes the earlier
frame2/3 boundary below:
all five startup animation frames complete and native [no-SIM standby](no-sim-standby.md)
renders screen36E5 (“Plaats SIM”, Opties/SOS). After bounded native audio
cleanup and the separately approved first-keytone0/2 inputs, internal Star
contact7 causes native dispatch and [a visible number-editor transition](native-star-ui-transition.md)
to screen36ED with `*`. Both approved start inputs are spent once. The
reset-to-visible-Star run completed in508.51s,
with identical start/end source hashes, no model upgrades, no guest patches
and no reused NVRAM. It consumed196,608,230 instruction admissions and produced
19 native frames. Physical host-key acceptance,
SIM-present Home, later audio/peripheral contracts and persistence remain open.
The shared UI now confirms an actual Star-button press through that same native
path. The original genuine standby state loads in1.701502s after448.307534s cold readiness;
original/restored Star branches match all18,232 guest nodes and architectural
state. [Save states](save-states.md) now provide warm development starting points.
The current-policy standby archive is `states/standby-current-20261103.ppst`
outside the repository. Its latest verified load takes4.007s, followed by4.706s
to the same native Star positions/frame/callbacks. The earlier2.314237s
second-stop-policy archive and original archive remain intact.

The separately approved [second WT stop service](virtual-second-wt-stop-proposal.md)
now consumes exactly seven further notifications/42 test reads, preserving all
spent first-stop and keytone histories. Native code drains its buffers, authors
control3/839 and executes the [second same-word37E clear](second-audio-off-control-evidence.md)
with unknown upper14 retained, then reaches its own second state2. Later native
cleanup and another guarded tone start now render [native `*1`](native-star-one-transition.md)
at frame30, with two new digit callbacks. A released internal End from that
coherent state reaches a fresh third stop and completes its separate7/42 input
budget through native control3/839. The third control clear and native state2
now complete, followed by [analog shutdown](analog-shutdown-output-cycle.md)
with upper14/upper11 uncertainty retained. The [fourth programming job](fourth-audio-programming-evidence.md)
and a separately guarded third tone start now let the unchanged native End
handler return to **no-SIM Home**, frame31. Its entry/exit and softkey handlers
match, and another million admissions remain stable with ring6/6 and no held
keys. See [the runtime return evidence](native-end-home-return.md). Later
key/audio cycles still require their own supported contexts. There is no
evidence-backed completion-time estimate for SIM-present operation or further
hardware contracts.

**CONFIRMED runtime:** all375 legacy FM requests/2625 address NACK samples and
the six generic-ID address failures have completed. Both remaining MMI
initialization stages, containing15 and20 direct calls, have returned on the
executed route. The firmware has entered `080685FC`, decoded its selected
128×128 image and performed two post-logo display transfers. The old statements
below that these FM attempts and35 calls remain unexecuted are superseded.

Frames2 and3 still contain frame0 of the selected five-frame GIF, image ID
`3449`. All16,384 captured RGB565 pixels match an independent asset decode;
the enlarged-looking gray strokes are native asset content. This establishes
native image decoding and display refresh, not Home or completed animation.
See [the pixel and producer evidence](post-logo-animation.md).

Selected complete external checkpoints under
`cold-unlocked-bounded-gaps-20261103` establish these recorded boundaries:

| Checkpoint | Confirmed boundary | Diagnostic SHA256 |
| --- | --- | --- |
| `afe-start-to-vbi-request-checkpoint` | H16 `0838→80320004`, PC`08184B86`, CPU184,997,352/device199,312,008 | `04833c3058215b772082def86bb7ab6688a6915d5e4c739dad56784e81a5a0f2` |
| `vbi-output-to-audio-active-receive-checkpoint` | Deferred2216 H16 read at`0818365E`, CPU185,153,931/device199,468,587 | `8b41633690220a05ade94844f57e6a7c9307cd77de37b8940aa2530dd9d8fa98` |
| `marker-history-to-analog-audio-power-checkpoint` | H16 `00FF→80500208`, PC`080D8EAA`, CPU185,317,338/device199,631,994 | `468d04c58bb79c4c58fca8604aec677086eb5d050d85dc71b0f39b7aba4fc7f2` |

At the second checkpoint,2220 actual MCU command3 records remain pending.
The selected identified-job input has supplied6633 approved test words and
stops before logical result2216. Current/previous native flags at`BB544/BB546`
are`0000/1002`. Ordinary audio state`45BAC` is`0010`, and the first native
audio queue entry is consumed, producer/consumer1/1. These are MCU software
states, not proof that the physical AFE/DSP executed, generated samples or
acknowledged playback. Native key events remain0.

Subsequent controlled headless execution publishes the already approved
inputs through logical2223, retaining2228 pending MCU commands. Job-input
words reach6657. The firmware itself consumes the queued marker, advancing
its real consumer counter555→556; the accounting refinement creates no extra
marker input or callback. It then reaches the analog power request in the
table above. Frames3 and native key events0 remain unchanged. Physical power
stabilization, sound generation and DSP acknowledgement remain unsupported.

## Earlier MMI observer and asynchronous audio evidence

This section describes the earlier VBI checkpoint. The completed reset run
above supersedes its unvisited startup dependencies; its stack observations
remain evidence for that checkpoint.

**CONFIRMED raw and saved runtime context:** the first visit to`080685FC`
sends an audio request at`080686B8→080AFE8C`, through
`0800511C→081ECC4C→0813D0B4`. The last helper returns its ordinary result
after enqueueing a MED message; this MMI path contains no DSP playback poll.
At the earlier first-audio stop, MMI yielded inside the native queue send to
the higher-priority MED task. The later saved stack proves MMI resumed and
returned from the first idle-image routine.

At the VBI checkpoint, MMI's outer return is`08031FB3`, from ordinary message
dispatch`08031FAE→08039AA8`, with message`0A55` and callback`08052D64`.
The active saved chain includes
`0801F337→08052DAB→08047EB5→08036CAB→08036C69→080B457B→08058B5B→08058A09→08002129→081F9E13→081D413F`
and a native receive wait on queue`2815C`. Captured arguments identify a
NVRAM read, LID`00D8`, record1, buffer`46520`, length`0100`. The exact setting
purpose is **UNKNOWN**; this is not an audio-completion wait. In the later
audio/receive checkpoint, MMI has advanced into the same message's further
NVRAM-backed UI/settings work, including the return at`08036C8B` and subsequent
`0809A444` call path. No additional service failure is established merely by
this in-progress native wait.

MED has separately captured the exact16-halfword FIR copy, the AFE`0900`
configuration and one pending AFE operation request1. Its native callback
also emits VBI request`0838` to`80320004`. The supplied family source identifies
raw arguments2/`0040` as melody16K type and the encoded32kHz sampling setting;
`0040` is not volume64. These MCU outputs supply no engine completion or
DSP-produced result. Later MED code reads`5800041C` at`081880E6`, authors
request1 at`08188108`, then requires response2 at`08188112`; its bounded
sleep/assert path is real firmware. A retained MCU-authored0 or1 does not
establish response2. Whether this later audio dependency prevents Home is
still **UNKNOWN**; the MMI task is independently progressing. Later saved MED
context already contains the native sleep return`0818813B` inside this wait,
and actual SHERIF history retains its request1 store. A read-only observer
attached after that entry cannot establish that the wait was unvisited.

## Earlier observer targets and remaining acceptance

The following were read-only targets at the earlier VBI checkpoint, not
independent acceptance criteria:

- `08058A08`, `08036C68`, `08036C8A`, `08047EBA` and`08052DAA`: the current NVRAM/UI
  callback returns; `08031FB2` records return to ordinary MMI dispatch.
- A later`080685FC→0806860E→08038030`: the first-visit flag`733A4` is already1,
  so the alternate native branch is available. `08038030` checks prerequisite
  bytes`7732+4/+5`, both0 at the VBI checkpoint, before routes to`08053044`
  or`08052DB4`. No ready flag or screen return is supplied by the emulator.
- `0801FE64`: exit of the currently installed image screen;
  `0803B4CC/081CFC5C`: native redraw/animation work;
  `081A2AD2`: the next real LCD transfer. The installed`08023C10` callback is
  just`BX LR`; hitting it does not establish Home.

The complete reset run now confirms that checkpoint's NVRAM-backed startup,
animation progression, selected receive-job consumption and bounded initial
playback/stop/keytone exchanges through no-SIM standby and the number editor.
Remaining acceptance is the physical host-key path, SIM-present Home,
persistence and later DSP/RF/audio jobs. The
[manual F3 procedure](physical-star-acceptance.md) verifies the physical step
without cursor or OS-key automation. Further unvisited hardware contracts have
no evidence-backed completion estimate.

Validation of this update is read-only comparison of the complete checkpoint
RAM/diagnostics, raw ARM/Thumb instructions and supplied original C. In
particular, the ordinary message/queue frames distinguish MMI progress from
MED's later essential poll. No runtime policy, firmware patch, hardware input,
desktop action or new acceptance claim is introduced by this document.

## Historical look-ahead, earlier on 2026-11-03

The following dated investigation is preserved as historical evidence.
Its remaining-FM budget, first-eight-request scope and35-unexecuted-call claims
describe earlier checkpoints and are **superseded by the current state above**.
Predicted paths below must not be read as today's active blocker list.

### Executed checkpoint

**CONFIRMED runtime:** the continuing source-cold run, with separately
recorded controlled model/routing updates, has created and scheduled native
tasks, transferred a native L4-to-MMI message, and rendered the original logo.
An independent reset run with the complete constructor wiring reproduces the
same essential B0 stop; see the [runtime ledger](runtime-discoveries.md#cold-verification-and-deferred-slot-retirement).
The MMI task is inside its `09D2` power-on handler. The captured MMI stack
retains the native return chain `08079A13 → 0802EBE3 → 08031F5D`.
Home, a firmware UI key callback, and a host-key-driven visible transition
remain **UNKNOWN / not accepted**.

At the look-ahead checkpoint, the approved legacy FM policy has completed724
address NACK samples and103 complete seven-attempt requests. Its finite
startup budget is375 requests, or2625 samples. The remaining budget is
therefore **1901 legacy samples**, followed by the separate generic ID probe's
at most **six address NACKs**. This arithmetic describes the bounded policy;
it does not claim those remaining native attempts have executed successfully.
The separate generic guard is wired in the selected source configuration but
actual whole-phone generic-ID arrival remains unvisited.

**CONFIRMED runtime:** an intervening L1 receive consumer has stopped at
`081835CE`, exact H16 `500000B0`, after four native command3 requests.
The immutable external checkpoint is
`cold-unlocked-runtime-requests-20261103/runtime-b0-consumer-checkpoint`, at
96,743,559 CPU admissions /108,268,641 device ticks. The DSP requests remain
pending; the emulator has supplied no command3 algorithm or completion.
This interrupt-side boundary currently prevents further MMI progress.

### What FM means

**STRONG INFERENCE, corroborated by family source:** FM here is the optional
FM broadcast-radio tuner. The native startup probes use its two-wire GPIO
interface and chip-ID wrapper. The inspected family `l1audio/fm_radio.c`
explicitly describes its FM Radio Driver and87.5–108.0MHz tuning interface.
The selected virtual policy models an unresponsive interface at verified
address phases; it supplies no station, tuner register data or working radio.

This is separate from L1's cellular receive/DSP processing. Completing FM
initialization does not implement the cellular receiver, and the current
`500000B0` blocker is not an FM-tuner response.

### Static route after the final FM probe

**CONFIRMED raw code; STRONG INFERENCE as a future route:** if the prepared
six address failures follow the inspected generic caller unchanged, its
initialized destination remains0. Wrapper `081A54F4` retains its own absence
resultFF, and `08079A58` stores that byte at ordinary RAM`657C`. The firmware
then returns normally. No emulator-written absence flag or forced return is
part of this prediction. See the
[generic ID evidence](fm-generic-id-address-evidence.md).

The returning `08079A08` wrapper calls `08051F8C` twice, with arguments0 and1,
before returning to `0802EBE2`. Those helpers conditionally read settings through
the native NVRAM reader `0803A6BC`, including IDs`8A` and`72`. There are then
exactly **15 direct calls** in the remaining top-level initialization tail:

| Call PC | Native target |
| --- | --- |
| `0802EBE2` | `0802E168` |
| `0802EBE6` | `0802E594` |
| `0802EBEA` | `0802E844` |
| `0802EBEE` | `0802E5C4` |
| `0802EBF2` | `0802D8C4` |
| `0802EBF6` | `080E5F50` |
| `0802EBFA` | `080E6044` |
| `0802EBFE` | `0802DE70` |
| `0802EC02` | `0802DDA0` |
| `0802EC06` | `0802D984` |
| `0802EC0A` | `080016D0` |
| `0802EC0E` | `080343E8` |
| `0802EC16` | `080493D0` |
| `0802EC20` | `080493D0` |
| `0802EC24` | `080E0840` |

These include event-handler registration, ordinary UI/service state and
settings/resource operations. For example, `0802DE70` reads NVRAM ID`19`,
`080343E8` reads ID`39`, and the final `080E0840` opens and reads a stored
resource before an optional timer path. A direct call count is not a count of
remaining blockers: each callee can execute more native calls and file/device
operations. Complete raw instruction enumeration and the original C
cross-check establish this count.

After this helper returns to the actual saved dispatcher return`08031F5D`,
the current power-on branch next calls `0802E25C`. That helper has exactly
**20 direct calls**:

| Call PC | Native target |
| --- | --- |
| `0802E25E` | `0802E300` |
| `0802E262` | `0802DB38` |
| `0802E266` | `080B0454` |
| `0802E26A` | `0803695C` |
| `0802E26E` | `0802E228` |
| `0802E272` | `08031030` |
| `0802E276` | `08030FEC` |
| `0802E27A` | `08030F8C` |
| `0802E27E` | `08079BD4` |
| `0802E282` | `0802E604` |
| `0802E286` | `0803A63C` |
| `0802E28A` | `080BC830` |
| `0802E28E` | `0802D7D8` |
| `0802E292` | `08048F1C` |
| `0802E296` | `0802E8E4` |
| `0802E29A` | `0802E880` |
| `0802E29E` | `0802EF98` |
| `0802E2A2` | `0803A498` |
| `0802E2A6` | `0803A46C` |
| `0802E2AA` | `0804AB44` |

This stage includes further settings/NVRAM setup. The two small helpers at
`0803A498/0803A46C` read IDs`CC/CE`; deeper initialization also contains
conditional file operations. Existing virtual runtime storage is relevant,
but its coverage of these particular calls is not yet runtime-verified.

### Candidate first idle-screen path

**CONFIRMED raw:** after the two initialization stages, dispatcher
`08031F60..64` calls `0800C820`, which obtains and copies calendar fields from
the native RTC path. At`08031F68` it calls `0811C884`, an ordinary-state getter.
If its result is1, a separate branch calls `082846C0/082840D0`. Otherwise
`08031F7A` calls `080685FC`.

**STRONG INFERENCE:** `080685FC` is an appropriate candidate checkpoint for
the first native idle-screen route. Its immutable source-path literal is
`..\lc_mmi\mmi\IdleScreen\IdleScreenSrc\MiscFunctions.c`. It reads the selected
image setting (NVRAM ID`37`), uses native image/drawing callbacks, installs
screen callbacks, conditionally starts timer`21` for1000 units, reads another
setting (ID`9E`), and installs native screen/history state. Its actual rendered
pixels and later callbacks must determine whether this is Home, a welcome
screen, or another startup screen.

**TENTATIVE:** the ordinary-state branch will select this candidate in the
continuing run. Initialization can still change that state. There is no direct
network-registration wait in this immediate dispatcher sequence, but this is
not proof that deeper service calls or later screen callbacks cannot wait for
SIM/L1 readiness. Finishing FM alone therefore gives no Home guarantee.

### Concrete next L1 epochs

**CONFIRMED captured state/raw:** the current native job at `444CC` has issued8
records and consumed0, with target `AB4`hex=2740. Its software result consumer
`0819A7F4` dequeues the context/results, calls parser `081A63A5`, increments
the consumed count at `0819A8AE`, and invokes done callback `080F8289` only
when that count reaches the target. The relationship2740=5*548 is arithmetic;
it does not by itself identify five RF bands or prove Home waits for the job.

The next four native request records are already queued: `BB620=8`,
`BB624=4`. Result consumption refills that queue through `081834E8`; a later
frame callback `080EDE10` programs another request batch. The current request
capture intentionally owns only the first four-slot batch. Fresh epochs and
reused slots need their own native provenance; they cannot reuse old words as
DSP completions. One scalable verified request contract could cover many
samples, so2740 is not a count of2740 separate emulator fixes.

The callback FIFO places `08197419(arg0)` and a NULL delimiter before deferred
`08183655(arg3)`. The first is the separate frame-marker consumer at
`0819741E`. Deferred slot3 belongs to the following callback epoch and reads
`50000110/116/118` at `0818365E/676/67A` under the selected ROM byte order.
An isolated characterization of the first three result records does not prove
that either later callback will run with the same stack/timing context.

**TENTATIVE later lead:** helper `080EA3D8` reads `58000162/168` at
`080EA3DE/3E8`; selected bit conditions lead to further `58000164/166` and
`50000178` reads. They forward functional numeric/timing data. The DSP producer,
physical field meanings and whether this helper executes before Home are
**UNKNOWN**. These addresses are investigation leads, not accepted device data.

### Runtime progression at the first scan credit boundary

**CONFIRMED captured runtime:** the continuing run completes2625 legacy
FM address failures across375 requests and all six generic ID failures.
Ordinary RAM`657C` isFF. The exact store PC was not observed; the raw absence
route and current byte support its completion. The read-only observer records
entry to`0802E25C` at CPU107,808,040/device122,122,691, establishing return
from the preceding15-call initialization tail.

At the immutable `approved-receive-job-first-credit-boundary` checkpoint,
saved MMI returns`08031F61→0802E29B` place it in call15 of the second20-call
stage, `0802E8E4`. Its preceding14 direct calls have returned. Deeper frames
`0802E987→08058967→08058A31→08058A09→08002129→081F9E13→081D413F→080FBEF5`
identify a synchronous native NVRAM write and RTOS receive wait. Saved
arguments specify LID64h, record13h (decimal19), buffer`B45DC`, length54h
(84 bytes), write selector1. Queue`2815C` is empty with one waiter and the
current task is NVRAM. Raw`08046CE8` emits request09E5; `080020CC` waits for
matching09E6/LID/record confirmation. No new service blocker is established
by this ordinary in-progress wait.

**CONFIRMED raw; STRONG INFERENCE for purpose:** helper`08058924` loops50
text records inside five-group initialization in`0802E8E4`; the captured
group is0 and inner index17. The supplied C caller-group/message-template
initialization supports that interpretation. Remaining top-level calls after
this helper are`0802E880`, `0802EF98`, `0803A498`, `0803A46C`, `0804AB44`,
then RTC/getter and the conditional idle-screen route. Their deeper native
operations may still require work. This captured MMI wait is for NVRAM,
not directly for scan-job completion; Home and key acceptance remain open.

At the later request549 checkpoint, raw getter`0811C884` follows ordinary
pointer`[4844]=0828A340` and reads external-ROM byte`0828A3CA=0`. With this
captured state, the dispatcher would select`08031F7A→080685FC`. The native
idle helper's first-visit flag`733A4` is0 and width/height globals`66EC/66F0`
are both128. The bytes and getter are **CONFIRMED**; future branch selection
remains **TENTATIVE**, since remaining initialization can change the RAM
pointer or other screen state. This observation supplies no screen or callback.

### Identified receive job's completion path

**CONFIRMED raw, not whole-job runtime acceptance:** parser`081A63A4`
updates ordinary result array`1CD54`; its underflow/overflow categories2/3
add6550. Done callback`080F8288` queues prefix`444BC` into the native16-entry
completion queue`443E4` through`0819ACEC`, using the existing critical-section
calls. Later queue dispatch invokes prefix callback`0819B07C`. On a matching
generation, `0819B634` unlinks/disables periodic credit node`6ACA0`, then
`080EFBC4` releases the object.

This inspected local chain contains no new DSP read, hardware-ready poll or
directly scheduled RF job. A higher-level consumer may subsequently request
another acquisition; whether it does so before Home remains **UNKNOWN**.
The [prepared identified-job test continuation](virtual-receive-job-underflow-proposal.md)
has a finite2740-result boundary and supplies no subsequent job's inputs.
The continuing live run has not completed this chain.

### Remaining work and acceptance risks

- The finite FM absence route is relatively narrow: complete its guarded
  attempts, compare actual generic-ID arrival with the prepared frame, and
  verify the nativeFF store and normal return.
- L1 receive behavior is the largest active uncertainty. The current first
  three immediate result records, the deferred fourth slot, later receive
  batches and other DSP/RF requests are separate contracts. A proposed virtual
  underflow vector is a deliberate compatibility input, not a physical
  no-signal measurement or permission for generic DSP replies. Unknown
  essential behavior must remain diagnostic.
- The35 direct initialization calls and their nested callees remain
  unexecuted coverage. Additional settings records, file/security operations,
  image decoding, display transfers and asynchronous callbacks may expose
  further narrow blockers. The existing logo proves the basic rendering path,
  not every operation used by the native idle screen.
- A Home milestone needs a firmware-generated frame after initialization,
  correct native screen state, continued scheduling and a stable run. An
  address hit or a static IdleScreen filename is insufficient.
- The host already transports physical keypad contacts and can request the
  native keypad interrupt through the firmware-installed map. A complete
  key→native UI callback→visible frame transition still needs execution and
  acceptance. The existing keypad worker entry and native task-message
  exchange do not satisfy that second milestone.

The best supported prediction is that, once interrupt-side L1 behavior permits
the MMI initializer to finish, there is a concrete native route to an
idle-screen candidate without an obvious direct registration wait. The number
of additional hardware contracts on that route remains **UNKNOWN**. Treat the
remaining work as several executable bring-up slices, with a wider open-ended
DSP/RF risk, rather than deriving a completion percentage from call counts.

### Evidence scope

This look-ahead used the selected external raw image, the frozen B0 checkpoint
RAM/diagnostic, the supplied original decompiler C and existing repository
evidence. Supporting C functions are `sub_795BC/sub_795D4` (around142198ff),
`sub_2EA94` (around65215ff), `sub_2E150` (around64534ff), and `sub_681D8`
(around124302ff). Addresses differ between images; selected unlocked raw
instructions control the call counts and branch descriptions. The C is not
compiled. No firmware, runtime capture or replacement UI is added here.

Validation is read-only raw instruction enumeration and source/capture
cross-checking. This document introduces no runtime policy, firmware output,
code patch or new Home/key acceptance claim.
