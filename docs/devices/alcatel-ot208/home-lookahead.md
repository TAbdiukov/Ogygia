# Unlocked startup route toward Home

This is a 2026-11-03 look-ahead for the external ALNL1 unlocked image,
composed SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Executed observations and static predictions are separate. None of the
post-FM calls below has been accepted as a whole-phone runtime milestone.
The locked/original image remains shelved at its native startup logo.
Addresses and setting/timer IDs are hexadecimal; operation counts are decimal.

## Executed checkpoint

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

## What FM means

**STRONG INFERENCE, corroborated by family source:** FM here is the optional
FM broadcast-radio tuner. The native startup probes use its two-wire GPIO
interface and chip-ID wrapper. The inspected family `l1audio/fm_radio.c`
explicitly describes its FM Radio Driver and87.5–108.0MHz tuning interface.
The selected virtual policy models an unresponsive interface at verified
address phases; it supplies no station, tuner register data or working radio.

This is separate from L1's cellular receive/DSP processing. Completing FM
initialization does not implement the cellular receiver, and the current
`500000B0` blocker is not an FM-tuner response.

## Static route after the final FM probe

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

## Candidate first idle-screen path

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

## Concrete next L1 epochs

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

## Runtime progression at the first scan credit boundary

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

## Identified receive job's completion path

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

## Remaining work and acceptance risks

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

## Evidence scope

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
