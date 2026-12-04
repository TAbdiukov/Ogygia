# Fresh native audio request cycles

The unlocked model can allocate a separate audio owner for a new continuously
observed playing-stop request. Every owner retains its own request, native
queue tokens, virtual-input budget and cleanup history. Earlier owners stay
in the complete state graph. Reaching another key does not reset an old
counter or make a retained bus word into a fresh request.

This extends the separately evidenced first three stop/start pairs using
their existing algorithms. The explicit `audio_cycle_policy` selection is
`virtual-request-cycles`; its intrinsic default is `strict`. The user has
authorized labelled virtual audio conventions and reusable request protocols.
No physical DSP execution, sample buffer, electrical timing or sound is
established by these inputs. Approximate host MIDI sound has its separate
[source-to-PCM evidence](host-midi-audio.md).

## Source and policy boundaries

The exact external unlocked image SHA-256 remains
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
No supplied reference C is compiled and no ordinary CPU instruction or native
assertion is patched.

| Component | Recorded work and limits |
| --- | --- |
| `VirtualWTStopCycle` | One fresh pre/store/commit, then at most seven source31 notifications and42 ordered H16 test reads for that request. Six control2 inputs precede one ending-token-guarded control0. The original ISR/HISR/task, ring, command3, native AM shutdown enqueue/dequeue,839 and end handler must execute. |
| `OpaqueDSPAudioOffCycle` | Confines the original same-word low2 clear at37E with the remaining14 bits unknown; both native stores and exact register clobbers must occur. |
| `AnalogShutdownCycle` | Records the native nonzero branch and low2 clear, appending the current1C/known1F/unknownFFE0 authority row without replacing previous rows. |
| `NativeAudioProgrammingEpoch` | Records the next native FIR16/MED4, fresh AM enqueue/dequeue, known-bit0 operation echo and exact clobber tail, nine parameter outputs and838. It supplies no new hardware input. |
| `VirtualKeytoneEpoch` | One idle0, then one2 only after this epoch's actual fresh MCU1 pre/store/commit, authored1 poll and first native Sleep2 call/return. Actual intervening power outputs need independent proofs. |
| `KeytonePowerOutputEpoch` | Separate zero/FF CPU-output views join this request and first wait, the current programming token, append-only analog ledger and actual native timer entry. It supplies neither full-word power readback nor a playback reply. |

The WT ring convention is an explicit virtual policy. Seven is the bounded
budget of this service algorithm, not a recovered hardware cadence or a
universal DSP notification count. Each subsequent request must independently
satisfy the original ring, null-channel, asset, code, caller and chronology
guards before an owner can issue any input.

The native AM cursor uses all eight slots: raw enqueue code at
`080D9F80` masks through the original shifts, so the slot is
`45BAC+10+8*(cursor&7)`. The producer and consumer themselves remain absolute
32-bit native counters. Register-output queues separately wrap over four
slots. Slot reuse and repeated function/data values provide no freshness;
the actual ordinary stores plus their next-instruction commits are required.

Matching-family source in external `N65/N65_V1/l1audio` explains the native
software role: `am.c:1193–1205` enqueues function/argument,
`1601–1603` dequeues and calls them, `1366–1405` copies16 FIR coefficients,
`2947–3015` performs FIR/configuration and queued playback startup, and
`1138–1153` authors VBI838/839. `afe2.c:2243–2245` dequeues a delayed
address/value store. These are strong source inferences; exact addresses,
widths, caller frames and queue transitions come from the composed binary
and coherent runtime archives.

## Fourth stop and fifth programming job

The fourth request begins after the already completed native Home return.
A short internal Star contact was released before the genuine pre-stop
archive in `runs/fourth-stop-20261103-222400/next-boundary.ppst`, at
CPU200748024/device435961146, before `080E90CE`. Home text, a key number or
an MMI callback count is not an admission criterion for the reusable owner.
Continuing without a new owner reaches the original `jsmf.c:2019` assertion;
no old spent owner is reset to avoid it.

On 2026-11-28 the normal unlocked Windows launcher was observed reaching
the same assertion after repeated Up contacts in Menu-opties. The
firmware's fourth stop request was captured continuously, but the launch
profile left its reusable owner disabled. Automatic unlocked launches now
select the existing request-scoped policy. Explicit configurations keep
their chosen policy. The normal loader checks the saved identity before
using either automatic profile.

In a matched no-SIM replay, strict mode reproduced line 2019. With the
per-request policy, rapid Up progressed to a fresh Sleep2 split across
head `2F548` and MED with deltas 1 and 1 at the queued zero. Before the
following FF, the head had expired and MED headed the same list with
stored delta and head count 1. The reusable output guard validates both
reciprocal links, the supported head shape and the original first-wait
clock. Both outputs retain the same native successor and request proofs.
Five Up presses then completed cycles 4 through 8 and drained ring
`10/10`, preserving the existing seven-notification and one-start-reply
budgets per request. A nine-press replay completed cycles 4 through 12 and
drained ring `18/18`. Captures are under
`research/ot208-native-audio-timeout-20261128/`. The
`verified-interactive-up/interactive-seed.ppst` archive there can be
used as `OT208_NO_SIM_RAPID_UP_STATE` for the native regression.

The no-SIM `*#06#` capture exposed another valid neighbor at the same
one-tick FF boundary. MED was the head and its successor was application
timer `2F5DC`, embedded at offset `30h` in its active `TIME` owner at
`2F5AC`. The head guard now verifies the successor's kind, owner offset,
signature, enable field and reciprocal links directly. The timer name and
allocation address are firmware data. The supplied C's `sub_28181C` and
`sub_2817CC` corroborate the embedded-node and enabled-field layout.

The same replay also exercised the finite third keytone with an expiring
one-tick predecessor between zero and FF. Its FF now uses the same
live one-tick head check as a fresh epoch, at the original next kernel
tick. The real firmware completed the `6` and final `#` releases, drained
the native key ring at `0A/0A` and rendered the original IMEI pixels.
The reported dump and replay are under `research/ot208-live-med-timer-20261129/`.
Set `OT208_NATIVE_IMEI_BEFORE_SIX_STATE` to `fixed/before-six.ppst` there
for the regression.

The integrated fourth owner subsequently executes its seven notifications
and42 reads, with native AM7→8 in slot7,839 and state2. The coherent result
is `runs/fourth-stop-integrated-20261103-224054/pre-audio-off.ppst`.
The original nonzero and low2 shutdown paths then complete and append the
current analog1C row. All three earlier stop7 and tone2 budgets remain spent.

The fifth programming pass uses these genuine archives under the external
OT-208 runtime directory:

| Archive | Native boundary | CPU / device clock | SHA-256 |
| --- | --- | --- | --- |
| `fifth-programming-20261103-230940/pre-fir.ppst` | Before first FIR H16 store `080D97C4` | `200772672 / 436280052` | `130490f0acfe0fa8e1ba4006ed940678f5e4910eeb2a632eb8aea3daab8a06ba` |
| `fourth-tone-idle-current-20261103-231450/boundary.ppst` | Complete programming5; before idle read `081880E6` | `200776756 / 436431099` | `1902fa05447d635075590e9d191756e4c26617061ea6580d917ed766b5ea2094` |

Both captures report no source changes (`changes=[]` in the first manifest,
`source_changes=[]` in the second). Their archives precede the named
instruction; adjacent diagnostic RAM is not imported into a new owner.
The first source has native AM8/8, pending register queue7/6, the complete
eight-slot AM contents and current shutdown4 proof. The captured baseline
then determines slot0 at45BBC for playback startup.

The fifth job executes the original16 H16 coefficient stores from0823707E
to681073B4..D2, source SHA-256
`2c552fa7a176dc22c785084a13fdc865d2de948429de40cff3794b9b3c194548`.
The four MED accesses remain read900/write100/read100/write900 at
`080D8FDE/E6/E8/F0`. Actual stores at `080D9F86/88/8E` author callback
08184AF9, argument20040 and producer9; the original dequeue then authors
consumer9. Its proof joins the captured first-store request, three native
enqueue stores, dequeue store and both commits.

The original operation OR1/configuration tail keeps unknown maskFFFE.
Nine current parameter stores occupy accepted SHERIF ordinals65407..65415.
Actual838 at device436429280/kernel2334 joins all FIR/MED/AM/OP records and
the exact parameter prefix. The pre-idle archive retains MCUcontrol3 and
continuous cursor65450. No idle0 or start2 is spent in that archive.

## Validation and state continuity

The fifth programming group passes48 checks without skips using the external
image and both genuine archives. It executes the original FIR/MED fragment
and a normal complete Machine continuation from preFIR to the exact unexecuted
idle boundary. The resulting complete programming snapshot matches the actual
capture. Full graph save/load preserves all aliases, including the shared
AFE backing and operation-to-program backlink. Missing native stage or queue
baseline fields are rejected rather than reconstructed.

The complete fourth-tone/power group passes68 checks without skips. Its
normal Machine continuations execute idle0, fresh MCU1 ordinal65451, actual
pre/store/commit, authored1 poll, the first native Sleep2, both real queued
CPU outputs and the single virtual2. Changed prior budgets, programming
hashes, queue cursor/slot, source asset, native frame/code, authority rows,
timer link or known masks cannot create input credit. Complete save/load
preserves these histories and budgets together.

## Fourth-tone first wait and actual CPU outputs

These additional coherent V23 archives all report `source_changes=[]`:

| Archive | Actual native stage | CPU / device clock | SHA-256 |
| --- | --- | --- | --- |
| `fourth-tone-wait-20261103-231740/boundary.ppst` | First Sleep2 call `08188136`, kernel2335 | `200776771 / 436431114` | `a61a7e1d8ef04ad402ed11807ba27269f4b9263a961893484b134744a5664753` |
| `fourth-tone-return-20261103-232020/boundary.ppst` | First return `0818813A`, kernel2337, zero/FF already recorded | `200784312 / 436750833` | `7a4f805565b03817a2a6c7258795c4b2e4f0ae294a41d05a90dcea2140f9c022` |
| `fourth-tone-success-20261103-232800/boundary.ppst` | Original successful CMP2 branch, before `08188142` | CPU`200784321` | `24ab12b9d4dda1759a1fa7a6e120deaed969fb63b1a23c40d7a83e3ee32de32e` |

The current request ordinal65451 and original first-wait frame/hash remain
unchanged. The CPU authors zero at80500208 through the original H16 helper
`080D8EAA`, at device436589069/kernel2335/cursor65451. It later authors FF
at device436749062/kernel2336/cursor65478, after the native gain44 path.
The actual new timer entry is2F8A4, captured independently of the older
cycle3 entry2F548. The pending zero comes from register queue7/7; FF wraps
its producer/consumer to8/8. Both precede the original first return.

Each output has a detached proof joining this exact request, Sleep2 call,
current programming/shutdown/stop histories, immediate pre-output analog
authority and actual accepted-write cursor. FF also joins the actual zero,
gain44 and same timer. The append-only authority now contains four rows:
cycle3's retained zero/FF followed by cycle4's new zero/FF. Current low5
knowledge is representative1F/known1F/unknownFFE0; upper11 remain unknown.

The native first return is at device436750833/kernel2337. Only then does the
single virtual2 reach the original poll at device436750840; native code
executes its successful CMP2 path. Authoritative MCUcontrol remains1.
Every earlier1/7/2/7/2/7/2 budget and the fourth stop7 remain spent in their
original owners. Neither the power outputs nor the virtual reply establish
physical DSP execution, physical power readiness or recovered PCM samples.

Reproduce these groups with `OT208_UNLOCKED_FIRMWARE`,
`OT208_AUDIO_PROGRAMMING_EPOCH_STATE`,
`OT208_AUDIO_PROGRAMMING_EPOCH_COMPLETE_STATE` and
`OT208_KEYTONE_EPOCH_IDLE_STATE`, `OT208_KEYTONE_EPOCH_WAIT_STATE`,
`OT208_KEYTONE_EPOCH_RETURN_STATE`, `OT208_KEYTONE_EPOCH_SUCCESS_STATE`
pointing to the external inputs above:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_ot208_native_audio_programming_epoch.py tests/test_ot208_virtual_keytone_epoch.py -q
```

The selected generic policy must match the archive configuration; tests use
an explicit profile copy selecting `virtual-request-cycles`. A mismatching
archive is rejected normally. No request age, accepted-store cursor or spent
input is reconstructed from RAM, JSON or a retained word.

## Application timer insertion during Settings keytone

The 2026-12-04 TEST SIM run stopped at the second queued H16 store
(`80500208` at `080D8EAA`) while opening Settings. The zero at kernel tick
2482 recorded `2F548` (MMI_Base) as the successor of the embedded MED
Sleep2 node `28124`. At the FF store on tick 2483, MED was still active
and headed the delta list with one tick remaining. Application timer
`2F8A4` now followed MED with delta zero and linked to the previous
successor `2F548`. The previous guard mistook the changed successor for
a change of the MED wait.

A headless replay from the user's complete save reproduced the link change.
The unchanged firmware reached the timer insertion routine `08101CEC` at
tick 2483 with node `2F8A4` and delay one at CPU admission 220390822.
That routine inserts the node and writes both neighboring links. The
live guard requires the same MED head, one remaining tick, a zero-delta
application timer with an active TIME owner, and reciprocal links through
the application timer that the zero receipt recorded. Other changed
timer layouts still stop. The FF receipt retains its observed successor
and the old successor it was inserted before. The analog authority,
keytone receipt, and save-state validator join both stores to the same
native request and first wait. The existing idle and start replies
remain bounded to that request.

The original guard stops at the FF store in the replay. The revised guard
accepts the native write, the original Sleep2 return, and a released OK
contact. The firmware renders the Settings list with Display selected.
Its RGB565 SHA-256 is
`bcc6765cf9ead1ee36f3750d43f6118d19556362db5be7e8ffa54ee221cddf75`.
The external pre-OK checkpoint has SHA-256
`dd21900feb6e7d12c6d492e6735511bc4f940ba3297d69c38fe3624cda9de605`.
Set `OT208_KEYTONE_TIMER_INSERTION_STATE` to that archive with its
same-name JSON profile and `OT208_UNLOCKED_FIRMWARE` to the external image
for the firmware regression. The regression restores the completed state
and checks both timer observations, the request history, and native pixels.
