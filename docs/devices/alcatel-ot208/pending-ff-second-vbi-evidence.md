# Pending-FF alternative at the second VBI output

## Observed scheduling boundary

**CONFIRMED runtime:** the complete external capture
`runs/source-cold-native-star-20261103` stops before the second FIR copy's
first output at CPU195371858, PC080D97C4. Its diagnostic SHA256 is
`d96ba874c2ca83bb66a9b65c2f2542aab6af709d12f9c1aa4a133d24bc4c96da`.
The original analogFF remains pending, register queue1/1 contains only that
FF, and neither opaque analog read nor low2-clear owner has issued. The
native first stop, seven spent inputs, new-open invalidation and distinct
Wood_mid MED request remain present. The earlier controlled continuation
instead reached its second copy after a partial1C update and queued zero.

The FIR owner admits a separate, immutable
`pending_analog_ff_before_cleanup` proof for this observed phase. It records
the original FF and unissued low2 snapshot digests, flags0001000101000000,
the exact1/1 queue, known low5 control mask001F and unknown upper11 maskFFE0.
It does not execute cleanup or enqueue the missing zero. The MED cycle and
operation echo retain this same proof rather than rebasing their parents.

## Prepared VBI continuation

**STRONG INFERENCE at preparation, subsequently confirmed below:** the native
audio-on leaf clears flag78 at08184590. Its later
08184AF8 callback publishes the same nine SHERIF parameters and H16
838 at80320004/08184B86 as the already observed second-notification path.
The supporting original C `sub_184E18` corroborates that output sequence.
Neither the reference nor family C is compiled into the emulator.

`VBISecondAudioNotification` now accepts this distinct phase only when the
completed second FIR, MED cycle and operation echo all carry identical,
strictly typed proof dictionaries, including canonical JSON identity. The
live callback must have flags0001000100000000, queue1/1 with sole FF and
empty following slots, consumed AM3/3, the same Wood_mid request, native
registers, caller frame and unchanged ROM/copied code. All existing first
AFE, first838, native839, seven-stop, new-open and partial-operation guards
remain required. The operation owner establishes current FF backing and the
absence of partial/zero/third outputs before publishing its phase proof.

The authoritative SHERIF full-map digest, retained MCU control3, current
nine-store suffix and preceding frame-control read remain unchanged guards.
No historical output cursor or input age is reconstructed. After this one
output is captured, the VBI request and snapshot conditionally carry a copy
of the same phase proof. Existing path-A snapshots and digest formulas are
unchanged. Readback, third notifications, physical VBI delivery and DSP
processing remain diagnostic or unknown; no new reply or IRQ is supplied.

## Actual retained B output

**CONFIRMED runtime:** the retained native B continuation completed the actual
operation echo and second838 store, then reached081880E6 at CPU195376814.
Complete capture
`source-cold-native-star-retained-20261103/pending-ff-operation-vbi-next-boundary-checkpoint`
has diagnostic SHA256
`e3e8c213cd51267cebd109a3dc3f7b35353c66779f7ef463afcaab293482ede0`.
The OP owner is completed, VBI records one pending notification, and all four
FIR/MED/OP/VBI phase proofs match. Flags remain0001000100000000, queue1/1
retains the sole FF, and neither analog read/clear owner has issued. The
keytone observer has supplied no idle/start input at this checkpoint.

The preceding actual OP capture is
`pending-ff-med-complete-to-operation-checkpoint` in that same run,
CPU195374938, diagnostic SHA256
`a5392fcb6bc61821358e2b5428e3403d15786aed986ed4fd17f5a86549758586`.
Two unchanged-native OP replay checks now use that capture directly; see
[operation evidence](pending-ff-operation-reassert-evidence.md).

This is retained-run verification with future model guards upgraded, not a
claim that every new source change has completed a fresh restart. A stale
bound MED snapshot callback in an unissued held observer was rebound without
guest-state/input/counter reconstruction. Normal fresh constructors already
bind the current methods. No physical DSP result or whole-word FF readback
was supplied by the output captures.

## Validation and limit

The new tests deliberately construct a *future* B-path VBI context. They use
the actual pending-FF FIR capture and its admitted sixteen-store proof, then
combine it with the separately captured original VBI frame, completed-prefix
metadata and SHERIF suffix. This is an isolated component fixture, not a
claim of live arrival; the distinct retained-run capture above now supplies
that runtime evidence.
The native fragment executes only the unchanged outgoing STRH838, with no
ordinary RAM, predecessor history, control word or input changes.

Negative cases cover missing/mixed proofs, bool/int substitutions, malformed
knowledge metadata, altered flags/queues/native state and replay. The live
run must still establish each actual downstream input context before any
existing policy can admit its separately approved values.
