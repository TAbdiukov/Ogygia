# Source1-owned quiet sample

The corrected bounded endpoint has42 selected checks PASS. A restored
original-reset continuation completes six owned samples; its whole run still
FAILS at a later memory-import guard. Original-reset004's FAIL is unchanged.

## Status and distinction from initial startup

Original-reset004 reached REQUEST06006048=1 at original B72364, Thumb/SVC,
SP3C2C0/LR B72361, gate1. Its active source1 handler was generation396, with
current interrupted task1002 and a saved SHA-finalizer frame. The earlier
source1 command80 record was generation385 with scalar flag_after4. The old
StartupSample was already done at retired startup SP2A34. Its strict failure
correctly rejected this separate owner; its one-shot contract is not widened.

Class Source1Sample / Board.source1_sample implements separate policy
`ot756-source1-owned-positive-epoch-quiet-sample-v1`. It is enabled only when
the existing explicit virtual_startup_sample and virtual_periodic_clock options
are both true. It has no arbitrary configurable word or reset ready value.
The initial startup policy remains9000/type1/payload0. This caller receives
explicit virtual8000/type0/payload0: a completed quiet input, not recovered
physical evidence that an event or device is absent.

## Original consuming protocol

Original copied source1 helper16F40 calls bridge12150→B428D2. Its native mode1
branch calls B72358 with a pointer to private initialized PUSH scratch. B72358
acquires the native gate, writes REQUEST1 at B72364 and polls STATUS06006028 at
B7236A until bit15 is set. It then writes REQUEST0 at B72374, retaining the
observed word. Original shifts decode bits12..14 as a three-bit type and
bits0..11 as payload. Native STRB/STRH at B7237E/80 write type at output+0 and
payload at output+2, leaving byte1 untouched; native release/POP returns.

For8000 the decoder produces type0/payload0. B428E6..EE sends types0/7 directly
to its POP at B42906. Mode byte3163E04 remains1 and cleared pending flags3163E05 remain0.
The source1 helper continues16F44→17714 unconditionally. Later handler
generations may sample again; there is no retained busy request or native
fatal loop caused by the quiet response. The endpoint allows at most one
completed request per distinct owned source1 generation.

For comparison only, types1..6 take the separate original path: halfword gate
C8 acquire at B428F2 (r5 literal B42A14=060028C0), command40 to06000800 at
B428F8, original delay, halfword gate C0 release at B42900, then mode2 store.
Those gate reads are not0818/0810 status reads. The quiet endpoint does not
authorize command40 or manufacture its effects; a future such route requires
separate actual evidence/guards. These are bounded instruction relationships,
not claims about the physical sample or command meaning.

## Live ownership and effects

The Board route precedes StartupSample only for this active owner or exact
source1 low SP3C2C0 plus finite sample PC. The original initial SP2A24 falls
through unchanged. A typed inactive StartupSample owner is mandatory so two
components cannot own the same aperture concurrently. Unknown contexts stay
diagnostic, without catching another component's rejection as a fallback.

Every admitted access proves exact original image/current copied code and
literals, native Thumb/SVC/SP/LR/register shape, gate1 and the retained current
Source1PeriodicClock handler/generation/currentTCB/stack/frame ownership. Its
native in-service mask and bit0 shadow remain installed. The latest typed
Source1PowerCommand record must be a retired command80 with flag_after4 from
an earlier generation, while current mode1/cleared-pending0 must agree. The old command's
TCB and reused stack are not reopened or bound to the newly interrupted task.

The initialized low frame[S,S+28h) is captured with source1/caller returns
S+C=B428E3, S+1C=16F45 and parent S+20/24=6002800/16E57. S0 comes directly
from B428D4's flag-base literal before the inner PUSH. Saved R5 and inherited
parent R4/R5 are opaque initialized PUSH data, preserved rather than assumed
constant. The four output bytes at S+10 are the caller's saved R3; their
previous value is captured but no output is supplied by the model. Once a
request is active, that entire live frame and output remain unchanged until
the native clear. Native stores occur afterward, outside the retired lease.

REQUEST1 captures the lease and schedules completion no earlier than one raw
tick and a later existing timer epoch. Status reads do not advance time: they
return0 while pending,8000 when ready and mark the ready word observed. Only
then can original REQUEST0 retire the sample. Exact native Board halfword
write leases are accepted through a scoped pure clock proof; foreign/read/
archive leases reject and are never temporarily cleared. The endpoint updates
its own protocol state and supplies the owned status word. Guest CPU/RAM
stores, IRQ delivery, callbacks, queues, tasks and scheduling remain native.

The machine invokes observe_epoch immediately after frame_clock.observe_epoch.
Idle opportunities only account typed monotonic time, without reopening
history, code or frames. Active access/restoration must agree with the same
current clock epoch; pending completion consumes its next positive epoch.
This is virtual causal pacing, not a physical oscillator or sample calibration.

## State lifetime and validation

Pending archives retain the exact current native post-request/poll instruction
window, CPU setup/shift phases, gate, low frame, observed word and clock owner.
An unretired direct callback at its own instruction is not resumable. A bounded
entry-stamped receipt validates immediate post-MMIO CPU results; later guest
progress expires its functional PC test. Completed records are bounded typed
scalars and never reread the expired low stack or old command frame. The
policy and opt-in profile form state compatibility before replacement adoption.

Controlled fixtures initialize the old E2/startup sample using existing
completion helpers. An original command80 STRH creates its journal, while the
surrounding installed IRQ/task/second-status prerequisites remain explicitly
synthetic. The actual sample fragment starts at16F40 and executes both PUSHs,
gate calls, request/poll/clear, decode/stores and POP to16F44. Its private bytes
are poisoned before native construction; expected output is type0, unchanged
byte1 and zero payload. It stops before17714 and makes no whole-boot claim.

Historical `m4-source1-sample-focused-001` records **51PASS/0failure/0error/0skip**,
42.02 pytest seconds/42.8897004 host seconds, on unchanged executable/test
fingerprint `99b5ba171116cee6ac58d8c178ca7b88406b8368f30b5c7a7fa654f6fb36a6f7`.
This is40 new component/controlled cases plus11 initial-startup and prior
command native/archive checks. Coverage includes initial9000 preservation,
active/foreign old owners, clock/code/frame/provenance, exact widths/leases,
positive epochs, original quiet decode/return, actual pending/ready/retired
replacement archives and malformed state/lifetime checks. The exact command,
roster and hashes remain under artifacts/shared/ot756-port. Two earlier R2
integration prechecks passed separately; these are not added to51. Static
independent source/fixture review found no material issue at that checkpoint.
Full regression was deferred at that checkpoint. This selected result is no
new milestone; see [validation status](OT756_STATUS.md) for the broader scope.

That first batch used synthetic current flags4, an overstrict relation later
disproved by the saved native frame. It is preserved as historical evidence,
not validation of the corrected flags0 relation below. Neither batch claims
Home, No-SIM output, authentication, physical identity or a full regression.

## Native continuation and corrected current flag

The first new checkpoint attempt001 was a diagnostic harness failure: its
hook mistook the earlier valid startup SP2A24 for the intended source1 SP3C2C0.
No archive was created. A separately scoped harness passes19 host/controlled
checks and checkpoint002 records an original-reset STOPPED boundary before
the request, with a standard6,806,465-byte state archive. Its CPU stays at
B72364, source1 generation396, quanta32191/entries11510639. This is a
diagnostic checkpoint, not completion of the sampling request or boot.

The first restored continuation001 correctly stopped on an overstrict guard:
the retired command had flag_after4, but actual saved RAM at3163E04/05 is
0100. Original B42908..91E clears the remaining flags and writes mode1 before
B428D2 can sample. The corrected guard requires current mode1/flags0 while
retaining the earlier command's scalar flag4. The old controlled51-case batch
used a synthetic current flag4 and does not prove this corrected relation.
The affected42 checks pass with zero failures/skips on unchanged fingerprint
147191f52ef168b85cea0090d1bdd26c4c520624722b8e66237ad556464792e7
(28.34 pytest seconds/29.2389955 host seconds). There is no class, state-field,
status-word or input-policy change. The real idle checkpoint can resume under
this guard repair; old active synthetic flag4 states correctly reject.

Restored continuation002 executes six requests across generations396..401,
with positive-epoch ready/clear chronology. Its first three generations have
24 passive native records, no observer errors, exact instruction identities,
actual type/payload stores and return16F44. The first request retains its raw
duplicate pre-instruction predecessor and is explicitly labelled checkpoint
re-entry; no guest instruction is counted as completed by that diagnostic.
The final request belongs to another current task, while the old command is
retired scalar history. Both native material initializer passes return and
CD683A member-ready call is reached. The whole run remains FAIL1 at a new
protected lower-flash memory import, PC10E9A/LR02ED21B3/SP03150CF0.
No new LCD surface, No-SIM/Home, SIM insertion or native integrity match is
proved. Exact hashes and reports remain under the model's ignored artifacts.

This is `first-boot-source1-resume-002`, a restored checkpoint continuation,
not a fresh cold boot. Summary SHA-256 is
`29f89bad501ab3c558b9db52791eae1a1e303d27f4726d7bb84d200ea282f554`;
sample journal is
`f38470e60cb812d471b6f39f0c36341e3a7b0ea291f4f940fea01dc448727ab5`.
Its integrity audit is PASS_INTEGRITY, SHA-256
`1e1ff96093f098280fd640e192d217d4bb0819a6ca0eeb6837abf764628abe88`,
while preserving the ordinary FAIL1. The42-check correction report is
`m4-source1-current-flag-focused-001.json`, SHA-256
`2791e64c726335eb63f5115e24ef2b464324e5273745315bc0eeb09e6f703fd5`.
The later [fixed-global fills](fixed-global-fill.md) are separate compatibility
work; reaching the member call is not evidence of13/13, GUI release or a screen.
