# Final deferred receive result with ordinary audio state

## Actual terminal checkpoint

The complete external checkpoint is
`runs/cold-unlocked-playback-observer-20261103/terminal-receive-with-audio-checkpoint`.
Its diagnostic SHA256 is
`5b8864187261ded30d9fff2ecd01742ce01305e7328a00c57ce51839935258c7`.
Matching RAM/SRAM, trace, provider host state, UI observation and authored
SHERIF map are present. The firmware image and all these captures remain external.

**CONFIRMED runtime:** at CPU193920588/device220428587 the native deferred
read is `0818365E`, logical request2740. The approved continuation provider
has supplied8205 words and awaits exactly its last raw0/0/0 triplet. All2740
captured DSP commands remain pending. The previous actual immediate result is
2739 in batch685, with saved channel885/gain356 for the deferred result.

The native job at `444CC` retains its identified callbacks, wrap548 and
target2740. Issued count and credit are2740; consumed count is2739. The
issue cursor is0 and consume cursor547. Source producer/consumer at
`BB620/BB624` are both2740. The active scheduling slot at `45860` is already0;
the context and result FIFOs still retain the last pending software result.
This is scheduling exhaustion, not completed job processing or DSP completion.

The exact ordinary flag tuple is current0/previous1000/period5000/other256,
with `BB5F2=0`. Callback FIFO producer3043/consumer3042 identifies the current
deferred callback followed only byNULL. The consumed first audio packet/state
remains `(10,0,1,1,08184AF9,00020040)`. Existing AFE, VBI and analog requests
remain pending; the separately approved initial playback test input has been
spent. This refinement supplies no additional audio, marker or DSP input.

## Native code explains the empty audio tuple

The earlier [empty-credit proof](virtual-receive-job-underflow-proposal.md)
and [ordinary audio-state proof](receive-job-audio-state-evidence.md) identify
the unchanged native paths. The source-empty branch at `080EDEDC..080EDEE2`
skips the receive batch. It stores count0 at `080EE064` and skips the OR2
operation that a nonempty batch performs at `080EE078..080EE07E`.

The copied frame helper still calls the native audio manager through
`40003250 -> 40004A2C -> 080D9651`. Its ordinary state10 causes a true return,
so `4000325E..40003262` ORs1000 into the current flag. The separate native
copy/reset at `4000182A/4000182C` and `4000183E` moves this to previous and
clears current. Thus no receive bit2 is present and the observed pair is
exactly0/1000. It is CPU bookkeeping, not a recovered RF or DSP status word.

The supplied original C `sub_EDC4C`, around lines256711–256849, corroborates
the empty receive branch; `sub_27F89C`, around lines600884–600911, corroborates
the conditional frame and ordinary audio flag. Raw execution governs where
the decompiler loses a return assignment. The copied producers, reset code,
disable code, audio-manager thunk and native caller are compared against the
external image by the existing guards.

With the source exhausted, no next immediate callback is queued and the
receive flag does not queue a further marker callback. The NULL-only tail is
the existing empty shape. It is not another instance of the earlier audio
transition's omitted-marker depth2 shape.

## Terminal timing and actual marker consumption

The final immediate triplet's actual epoch is frame1376/validation1377/
request-withdrawal686. The current terminal frame is1377/1378/686: frame and
validation advance once, while the genuine prior request count is retained.
DTIRQ enable is off (`3006`), the pulse is inactive, and no new request or
withdrawal is fabricated.

The established [single-omission marker history](receive-job-audio-marker-history-evidence.md)
provides a distinct fresh software-consumption proof:

| Actual metadata | Prior immediate triplet | Terminal frame |
| --- | ---: | ---: |
| Issued/consumed marker inputs | 684 | 685 |
| Eligible pending native request | 983 | 984 |
| Pending request's accepted write | 35426 | 35448 |
| Last actual consumption barrier | 35385 | 35427 |
| Superseded unconsumed requests | 298 | 298 |

Barrier35427 is after prior request write35426, proving actual consumption;
the new request write35448 is after the barrier. The absolute observation
relation `984 = 685 + 298 + 1` remains intact. The earlier2219/2220 omission
anchor is preserved. No marker value is supplied or count rebased here.

## Narrow implementation

The additional active-audio case is accepted only when the existing empty
proof passes, serial/count/issued/credit agree at an exhausted interval of
the identified job, slot is3 and flags are exactly0/1000/5000/256. It requires
the complete word prefix through the current stage, the preceding active
immediate result, retained marker-consumption proof, original saved channel/gain and
exact consumed audio packet with the real AFE/VBI output owners still pending.

The normal marker-history branch still requires a fresh DSP timing request
and withdrawal. The empty case permits frame+1 and validation+1 with the
same withdrawal count. Every actual marker count, fresh pending request,
barrier and supersession check remains. The historical audio-start omission
and the deliberately empty scheduling interval have different FIFO shapes.

The final three words bring this provider to8208 words/2736 triplets and
next logical serial2741. Any further result in this job is rejected. Initial
finite providers, the identified job limit, all captured command records and
pending DSP ownership remain unchanged. No hardware status, sample, interrupt,
acknowledgement or later job is supplied.

## Earlier credit interval during persisted SIM startup

The with-SIM replay reached the empty deferred read at `0818365E`,
CPU85630902/device138668595, with native issued/consumed/credit
1096/1095/1096 and source producer/consumer1096/1096. The same ordinary
audio flags and NULL-only tail were present. The native timing epoch changed
from865/866/275 to866/867/275. Marker count273 advanced to274 and eligible
request682 advanced to683, with408
supersessions unchanged. The firmware consumed and published result1096
then raised its own credit to1644.

The first immediate callback after the credit gap was `081835CE`,
CPU85647362/device139308649, with source producer/consumer1104/1100 and
consumed1096. The first new timing request had withdrawn (epoch870/871/276).
The frame-marker producer replaced request683 with687 across the four elapsed
frames. Supersessions advanced408 to412 and the owner write count advanced
20606 to20714. The accepted barrier20585 and the actual marker input count274
both stayed fixed during the gap. The callback can resume only from the
completed empty result and this observed replacement pattern. The existing
frame-marker owner continues to account for every store and consumption.

## Native execution and validation

The24 new checks pass with zero skips. They cover source/job exhaustion,
the exact terminal prefix and prior result, pending audio provenance, NULL-only
FIFO, flags, copied code, retained disabled timing, actual marker consumption
and strict future exhaustion. A separate negative confirms ordinary active
audio scheduling still requires its fresh timing request/withdrawal.
Combined with the prior job, empty-credit, pending-audio, active-audio and
marker-history checks,223 pass with zero skips in30.31 seconds. All required
external captures and the gain-characterization artifact are configured.
Compilation and whitespace checks pass; this is a focused union, not a full
repository regression.

The root focused terminal/active-audio component and Board union passes31
checks without skips in9.98 seconds. Its earlier ten-file run reported248
passes and one skip because the optional terminal capture variable was unset;
the configured31-case rerun includes and passes that native case. Independent
review finds no functional issue. These counts are overlapping checks.

The external regression restores the actual terminal RAM/registers and host
state unchanged and executes all three native reads through return
`400018D0`. Native conversion maps saved channel885 to filter index671 and
changes that filter from-1296 to-1325, then queues the native six-byte
underflow record0/0/2. The result FIFO advances to2740/2739. Ordinary audio
state, flags, marker owner, disabled DTIRQ history and all2740 pending DSP
commands remain unchanged; a further provider read is rejected.

The first test draft incorrectly checked filter index885 directly. A native
write trace established the actual `40002324` store at `BAF6A` (index671),
and the assertion was corrected. The model was not changed for that test
mistake. The verified native mapping and filter result are software effects
of the approved test vector, not physical measurements.

At this regression's return, native job consumed count remains2739. Its later
result drain at `0819A7F4` increments consumption at `0819A8AE`; after the
target is reached, `0819A8BA` invokes the software done callback `080F8289`
and native unregister path. Those operations remain firmware work. Completing
test-word publication does not complete any DSP command or pre-approve the
future native consumer's behavior.

External evidence uses `OT208_UNLOCKED_FIRMWARE` and
`OT208_RECEIVE_JOB_TERMINAL_CHECKPOINT`; missing optional evidence skips rather
than passes. No desktop or cursor actions are used. Home and a physical host-key
transition remain separate acceptance milestones.
