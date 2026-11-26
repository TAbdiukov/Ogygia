# First receive callback while NVRAM is interrupted

## Genuine native frontier

**CONFIRMED runtime:** continuing the final V40 FM archive executes64 native
TEST SIM APDUs and896 complete FM samples. It still displays the original
startup logo and has no native key event. The next diagnostic is the first
receive read, H16`500000B0` at`081835CE`, before any of the initial nine
approved receive words has been supplied.

The failed continuation is external
`runs/test-sim-after-fm770-20261104-044200`: CPU101063559,
device112588641. Its trap is not a resumable archive; the normal save refusal
is retained. An unchanged-source replay stops immediately before the read:

`runs/test-sim-first-rx-pre-read-20261104-044700/next-boundary.ppst`

SHA256`52bded92f4fe3e27e981b5c2d0b542494cfdaee1acb2d8412bf67f2115b2d36e`,
CPU101063558/device112588640. The run records`source_changes=[]`, no guest
patch, history reconstruction, guard detachment, contact or additional input.
Its compressed trace, diagnostic, RAM and SRAM remain external.

## Exact difference and source

**CONFIRMED:** every register used by the original first-slot/stage0 guard
matches except the inherited R8/R9/R11 literals:

| Register | Earlier MMI capture | Actual NVRAM interruption |
| --- | --- | --- |
| R8 | `1` | `E` |
| R9 | `0` | `67208` |
| R11 | `2948C` | `21F24` |

Actual current task is the registered NVRAM TCB`21F2C`, magic`TASK`, name
`NVRAM`, stack`21730..21F28`, size`7F8`, entry`081F7421`, retained frame
pointer`21F24`. Its native saved-SP field points to`21B54`: marker1,
SPSR`33`, then16 saved architectural registers. The saved next PC is
`080F9172`, return`081D430B`, and saved SP`21B9C` remains inside that stack.

**CONFIRMED inheritance correction:** callback R8/R9 correspond to saved
**R5/R6**, at`21B70/21B74`; they are not the interrupted task's saved R8/R9,
which are both0. Callback R11 matches saved R11 at`21B88` and the TCB's
retained frame pointer. IRQ scratch`40005414/18` independently retains the
same R5/R6 values. The original copied context code loads saved R4..R6 into
temporary R7..R9 before invoking native callbacks.

**DISPROVED:** the earlier MMI R8/R9/R11 values are universal initial-receive
operands. The unlocked native receive body`08183580..08183638` never uses
these three registers for its loads, conversion or loop. The raw code wins
over a capture-specific constant. Supplied original C`sub_1837E4`,
lines415285–415329, supports the same arg6/three-slot load-and-convert loop;
it is reference evidence and is not compiled.

## Shared NTS card profile reset

**CONFIRMED, 2026-11-26.** Separate fresh resets selected the default NTS
identity and the historical OT208 TEST identity. Both reached `081835CE`
at CPU `101063558`, device `112588640`, after reading EF SPN, IMSI and ICCID.
The historical card reproduced the first frame above. With NTS, the saved
context is Thumb `60000033`, PC `400050C2`, return `400050B9`. The copied code
at `400050A8` matches image offset `281638`. It decremented the native
`FDM_P` semaphore count at `21540` to zero immediately before interruption.
The callback inherited R8/R9 `0/67208` from saved R5/R6 and IRQ scratch,
with the same NVRAM task, R11, queued callbacks and TDMA request.

The NTS deferred slot used the Thumb frame at `2258`, after the native ARM
mask-restore call whose return is `40001B9D`. Its copied NOR program loop
matches flash offset `26F8B6`. The actual 256-halfword operation had index
`DC`, byte offset `1B8` and poll address `083D21B8`. Those three values agree
with the original ARM/Thumb code and the saved poll-address stack slot. The
guard verifies the corresponding address calculation, stack count and code
before admitting the already selected deferred words.

The NTS capture `ot208-nts-profile-receive-20261126/pre-receive.ppst` has
SHA256 `bcc60e94c8a164a39d4f33c8b62f43e80d65b0ed44efef902e16b4abadf11390`.
`OT208_NTS_SIM_NATIVE_STATE` selects it for the native regression. The
ordinary continuation consumes the same nine initial and three deferred words
as the historical profile.

## Preserved request, FIFO and timing evidence

The original four command3 records remain pending, with no read result,
acknowledgement, status, DSP execution or completion established. Their
ordinary first-job records identify job`444CC`, wrap548, target2740 and
the exact first four sequence/slot/producer/consumer identities. Native MCU
queue memory has already advanced to producer8/consumer4; job issued8 and
consumed0. Historical record hashes are retained, not rebuilt from reused RAM.

The callback FIFO is producer318/consumer315, depth3 after consuming arg6:

| Address | Actual native record |
| --- | --- |
| `B9E94` | `08183581`, arg6: consumed immediate callback. |
| `B9E9C` | `08197419`, arg0: queued frame marker. |
| `B9EA4` | NULL delimiter. |
| `B9EAC` | `08183655`, arg3: separately queued deferred callback. |

These addresses derive from the native16-entry masked ring and actual
counters. At the pre-read, TDMA is frame703, counter3395, validation704.
The actual digital DTIRQ request/withdrawal is recorded at positions2/3,
device112480064/112480096. This is native timing evidence, not a DSP reply.

## Narrow context union

`receive_registered_task_context.py` supplies only readonly context checks.
It returns no test word or credit and changes no RAM, CPU, timing or request.
Selection requires the actual NVRAM task plus its ordinary first-four
captured request schema. Historical original schemas and the separate
persisted-cold BPI setup source keep their existing interpretation.

The literal tag`registered-nvram-original-first-pass-v1` has a closed shape.
It preserves the actual native saved72-byte frame, register-source addresses,
registered task, dynamic callback slots, first-four digest and fresh TDMA
request frame. The first successful word seals it; all subsequent words
must retain that source. Native caller/frame/slot/filter/code/queue guards
and the original finite nine-word approval remain in force.

The existing internal`_cold_context` and diagnostic
`native_cold_receive_context` names carry this explicitly tagged union for
archive compatibility. **This tag does not claim the separate initial BPI
setup ledger exists.** It contains no`native_initial_history_sha256` field
and never reconstructs one from RAM or rebases an old record.

Later first-batch deferred use remains deliberately diagnostic in this helper
until its actual new caller arrives and is checked. This work grants no extra
word, another job, result/status, radio success, ready value or IRQ.

## Checks

`tests/test_ot208_receive_registered_task_context.py`:45 passed, zero skipped,
with the external firmware and genuine pre-read archive. Compile and whitespace
checks pass. Negative cases cover changed task/source code, incorrect saved
register inheritance, FIFO/marker/delimiter/deferred records, stale timing,
closed-tag corruption and lost request/first-word history.

An isolated Unicorn check executes the original B0/B6/B8 halfword loads with
explicit mathematical zero fixtures. It verifies the three inherited high
registers and all ordinary memory remain unchanged. Those fixture zeros are
not produced by the context helper and are not a runtime-acceptance claim.
Installed full-emulator nine-word/queue/filter execution and complete-state
checks are a separate integration gate.

## Installed V40 continuation

The exact checked V40 tree plus only the initial-provider/union-adapter/context
helper overlay now executes the unchanged firmware through all nine selected
words. `tests/test_ot208_receive_registered_task_machine.py`:8 passed, zero
skipped. It verifies a normal one-word partial save/load, full nine-word native
return, complete CPU/memory/clock/model graph comparisons, restored aliases,
unchanged card/FM/IRQ/DSP command histories and rejection of erased or replaced
caller descriptors. No Machine/state files from concurrent V41 work enter
this frozen source tree.

**CONFIRMED runtime:** external
`runs/test-sim-registered-first9-20261104-045400/native-nine.ppst`, SHA256
`da0fc4c4c3f0f85b9c90d1202e7746798d5447c7a8d8704eb7428325507a5015`,
returns at`400018D0`, CPU101064171/device112589253. Native firmware writes
three six-byte records`0/0/2` and updates only the first three channel filters
from−608 to−887; channel3 remains−608. All four DSP commands remain pending.
The one-word archive is separately coherent; no request or spent input history
is reconstructed.

Further unchanged native execution completes66 TEST SIM APDUs and captures
eight pending MCU DSP commands before the separate first deferred read. The
genuine pre-read archive is
`runs/test-sim-registered-first9-20261104-045400/next-boundary.ppst`, SHA256
`e0532d8eee0da34199ffc8abe7af6a666d7756b29af520b7b3e32aacda2020c8`,
CPU101223566/device112748648, PC`0818365E`. It has initial9/deferred0,
FM896 complete samples, logo frame1 and no native key. The source manifest
is unchanged; all saves succeed and no additional input policy is selected.

The consumed deferred slot is the original`B9EAC` arg3. FIFO producer321 /
consumer318 leaves the next immediate arg6 at`B9EB4`, marker at`B9EBC` and
NULL at`B9E44`. The native original job has issued12/consumed3 and result
FIFO3/3; only eight MCU command stores have been captured so far. Native
TDMA is frame704/counter3395/validation705 with its actual third digital
request/withdrawal pair. These native scheduling counters do not complete
any pending DSP command.

The deferred callback again interrupts NVRAM, but its saved-SP is now`21A2C`
and saved ARM CPSR`20000013`; the saved next PC is`40000E40`. Current
R8=`20B1` and R9=0 again match saved R5/R6; R11 remains`21F24`. This is a
new actual caller receipt, not the old first-word frame. The current helper
deliberately leaves this separate deferred consumer diagnostic until that
receipt is integrated and checked. Neither SIM-present Home nor a new GUI
frame has been observed in this continuation.

## Checked registered-task deferred receipt

The separate `receive_registered_task_deferred.py` leaf now supersedes the
historical deferred limit above. It validates the actual NVRAM saved frame,
R5/R6-to-R8/R9 inheritance, registered task, copied IRQ/return code and current
callback FIFO. It supplies no word or timing credit; the existing separately
selected deferred provider still owns its three deliberately virtual inputs.
The original initial-pass tag and all nine-word guards are unchanged.

The leaf suite passes31 cases with zero skips. Four installed V40 Machine
checks also pass with zero skips, including a normal one-word partial archive,
the unchanged native three-word callback, complete graph/clock/memory restore
and identical continuation of two normally restored copies. The exact checked
V40 core is used rather than concurrent V41 shutdown work.

**CONFIRMED runtime:**
`runs/test-sim-registered-deferred-20261104-050500/native-triplet.ppst`, SHA256
`a50b59fe953467894e20da25e1f87b91e02fc8c737c4a62776be701ad2b043a4`,
returns at`400018D0`, CPU101223769/device112748851. Native firmware publishes
the fourth six-byte`0/0/2` result and updates channel3's filter to−887. All eight
captured DSP requests remain pending; the initial nine-word and card/FM/IRQ
histories are preserved. The following coherent pre-immediate archive is
`next-boundary.ppst`, SHA256
`cd19f4660b674fa80a6b2169aed24b6e5b093b0769255f118ad4bdd3e47d525b`.
Its unchanged next native load is admitted by the already selected bounded
whole-job policy. The source manifest is unchanged and no request is recreated.
The earlier050200 run was a stopped-hook harness failure and is not acceptance
evidence.

Further unchanged execution reaches72 completed TEST SIM APDUs,1036 completed
FM samples and69 words from the existing whole-job provider. It then stops at
the older IDLE EMI fence guard. A normal pre-read archive at`40000ED0` is
`runs/test-sim-idle-fence-pre-read-20261104-051500/next-boundary.ppst`, SHA256
`0b4c5ad97e5043675b8f14cb1ae5398dd586a511f0732e10b7b32e87b4986b62`,
CPU102033962/device113559044. The native DMA history has73 accepted/completed
payload transfers; the latest channel still retains its authored START bit
and has not executed its later stop/ack pair. This new fence context remains
diagnostic pending its own evidence. No SIM-present Home or new frame has yet
been observed in this continuation.
