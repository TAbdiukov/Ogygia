# One omitted audio-transition marker callback

## Actual normal-frame blocker

The complete external checkpoint
`runs/cold-unlocked-bounded-gaps-20261103/audio-active-next-marker-count-checkpoint`
stops at deferred logical request2220, PC `0818365E`, CPU185313931/
device199628587. Its diagnostic SHA256 is
`e1e4fcbe9cc4c828175a6fc978a639235d071ef179dbdbae233839f2394d5a91`.
Matching RAM, SRAM, trace, bounded provider host state and UI observer state
are present. No captured firmware or guest state is committed.

**CONFIRMED:** the preceding [native audio bookkeeping transition](receive-job-audio-state-evidence.md)
omitted one marker callback. Its deferred2216 and immediate2217..2219 inputs
completed in the unchanged firmware, advancing the approved provider from6633
to6645 words. Its retained last triplet and latest input both identify an
audio-state10, omitted-marker slot2 at2219, in epoch1246/validation1247/
actual DSP-request-withdrawal556. The next normal frame is epoch1247/
validation1248/request-withdrawal557.

At2220 the flags are still exactly0/1002/5000/256 and the consumed audio
packet/state remains `(10,0,1,1,08184AF9,00020040)`. The normal callback FIFO
has producer2525/consumer2522: current deferred, then immediate, marker, NULL.
Thus the normal marker callback is queued behind the receive callbacks.

The marker owner has555 issued/consumed inputs,298 superseded unconsumed
requests and a fresh eligible pending request854. Its pending native write
counter is30003; its last actual consumption barrier remains29897. The old
generic marker floor expected556 at this deferred result. The discrepancy
is the one missing native callback, not a missing virtual value to supply.

## Code and previous evidence

The prior focused record identifies the exact raw/C producer and reset code.
The unchanged copied helper conditionally queues the marker at
`4000321A..40003224`, then later restores the ordinary marker byte at
`400032B2..400032B8`. The earlier accepted queued-audio context established
that byte0; the observed transition FIFO omitted the marker and its later byte
was1. Normal frames subsequently queue their marker again. Original supplied
C `sub_27F89C`, lines600884–600911, corroborates the condition and native
postcondition. The raw order is authoritative.

The receive dispatcher drains the deferred callback before the next immediate
batch and before the marker callback. The actual2220 FIFO confirms that order.
Therefore the current pending marker request has not yet been consumed when
these receive inputs occur; supplying an extra marker value here would invent
a callback. This provider leaves the marker owner untouched.

The existing `VirtualFrameMarkerInput` records each real native request store
and its accepted authoritative SHERIF write counter. On actual native consumer
admission, it increments its issued/consumed counts and advances the accepted
write barrier to the authoritative owner's count at that consumption. That
barrier can exceed the pending request's earlier write counter if intervening
ordinary MCU stores occurred; equality is not inferred.

## Bounded marker accounting

The provider preserves the generic marker floor for every context that already
meets it. A deficient floor can be accounted for only in the established exact
audio-state context, with its real AFE/VBI requests still pending, the normal
depth3 FIFO and all original native request/job/queue/code/timing guards.

The first accounted input must be the next deferred result after the actual
retained omitted slot2, in the exact next frame/validation/request epoch. Both
the retained triplet and latest input must prove the omitted audio context;
their serial, batch, stage, last tick and immediate epoch must agree. The
current marker count must be deficient by exactly one, with a genuine eligible
unconsumed pending native request and consistent absolute owner counters.

Only after every guard succeeds does the provider retain a bounded
`audio_marker_history` inside its existing per-triplet metadata. Its anchor
records the actual completed omitted serial/epoch and the **current first
normal observation**: marker555/pending854 in the captured case. It does not
synthesize a missing historical marker-cache entry or label a current value
as a previously observed one. The same bootstrap works for source-cold runs
and for a held owner whose actual exported preceding triplet proves the
omission. No guest state or existing provider history is replaced.

Within one callback epoch, the actual marker count, pending request serial,
pending write counter, accepted barrier and superseded count must stay exactly
the same. A later normal epoch requires all of the following:

- A later actual TDMA frame and request-withdrawal epoch under the original
  timing gates.
- Exactly one additional actual issued/consumed marker input and exactly one
  additional observed native request, with no additional superseded request.
- The actual accepted consumption barrier at least equal to the previous
  pending request's write counter, and the new pending write after that barrier.
- No more than the one already demonstrated missing callback relative to the
  original logical floor.

An unchanged count, a newer token without consumption, a counter advance
without the accepted-write barrier, another omission or an altered anchor is
diagnostic. Absolute counts are never decremented, rebased or incremented by
this provider. It does not create, consume or complete any marker, DSP or audio
request. The existing approved raw0/0/0 receive vector, logical5..2740 bound,
pending-command preservation and strict unknown hardware behavior are unchanged.

The optional snapshot field `audio_marker_accounting` appears only after an
actual anchor exists and returns a detached copy. Earlier captured snapshot
formats remain unchanged. Its bounded nested host metadata is preserved by the
existing export/restore mechanism; no new top-level restore baseline is needed.

## Validation and remaining limits

The33 new component/native checks pass with zero skips. They cover missing or
altered omission provenance, wrong prior serial/stage/epoch, malformed current
requests, two missing callbacks, same-epoch token/counter changes, real later
consumption requirements, stale barriers, extra supersession and a corrupted
anchor. Predicate-only future epoch cases are synthetic guard coverage, not
visited runtime evidence.

External regressions restore the actual2220 RAM/registers and retained host
state, then execute either its three native deferred reads or the full twelve
reads through immediate2221..2223 before the queued marker runs. Native result
FIFO2219/2219 becomes2220/2219 or2223/2219 and the corresponding filters update.
The marker remains555/pending854, all2224 captured DSP commands remain pending,
and AFE/VBI requests and ordinary audio state are preserved. No extra marker
input, interrupt, result or acknowledgement is supplied.

The new suite plus all prior job/empty-credit/pending-audio/audio-state checks
passes199 with zero skips in24.93 seconds. After the optional snapshot-format
compatibility refinement, the33 affected checks separately pass with zero
skips in3.99 seconds. This is focused validation, not a full-repository run.
External evidence uses `OT208_UNLOCKED_FIRMWARE` and
`OT208_RECEIVE_JOB_AUDIO_MARKER_CHECKPOINT`; missing optional evidence skips
rather than passes. No desktop or cursor actions are used.

The root component/profile/Board union passes224 configured checks without
skips in40.26 seconds, including both actual three-read and twelve-read Board
drains. Compilation and whitespace checks pass.

Physical audio operation, DSP playback control `5800041C`, Home and a physical
key transition remain separate unaccepted behavior. This change supplies no
new hardware output or approved-input scope.
