# One native AAFEON same-word reassert

## Actual second audio callback

The [second MED configuration cycle](second-med-afe-configuration-evidence.md)
completed900→100→900 without changing the original pending-start history.
The next complete external checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/second-med-config-to-operation-read-checkpoint`,
diagnostic SHA256
`dabc594a19df8446f41d65a131b18046b5672e631ab2f8e6f4bacaf6aa2c65608`.
At CPU195380248 the pending instruction is H16 read `80400020` at
`0818459C`, `SP=40005C14`, `LR=08184B37`.

**CONFIRMED runtime:** the second FIR's16 records and completed MED cycle
are present in matching external sidecars. The shared operation word is the
original MCU request1, and configuration remains900. No third-party DSP reply
has been supplied. The earlier seven WT notifications and first reply2 remain
spent; native software state2 and a later native open are historical facts.

The newly consumed third AM queue entry is `(08184AF9,00020040)`, after the
original first-on and off entries. Native producer/consumer are3/3 and AM
state is still0 before this callback's later state update. Ordinary byte45B78
has been cleared by the native helper. The distinct Wood_mid MED request and
playing handle remain present. The separate register queue remains2/1 with
`(80500208,0)` pending; analog knowledge remains1C / known001F / unknownFFE0.

## R/W control and uncertainty lifetime

**CONFIRMED primary:** supplied MT6223 Rev2.10 printed page249 describes
`AFE_AMCU_CON0.AAFEON[0]` as R/W with reset0. It is an operation request:
setting starts the unimplemented audio/reset/sample-interrupt engine.
No self-clear, W1C, ready or completion property is documented. The actual
original MCU write establishes requested bit0=1, not a physical engine
result or full-halfword readback. All upper15 read bits remain **UNKNOWN**.

**CONFIRMED raw:** `0818459C` loads the halfword intoR2; `459E` supplies1
and `45A0` ORs it intoR2. Every possible odd H16 value is zero-extended,
positive and nonzero, so register flags are identical for all32768 upper-bit
assignments. `45A2` writes that same odd value back to the same port; no
unknown bit is interpreted, sent elsewhere or copied into ordinary memory.

The established configuration900 is loaded at `45A4`, overwriting the opaque
R2. Full CPU state and flags converge at entry `45A6`. The rest of the helper
clears configuration's low2 bits, adds the known argument's low2 bits0 and
writes unchanged900 at `45B0`. `45B2` returns to `08184B36`. Final R0/R2 are
known900 and CPSR is33. The supporting original C `sub_D9148`, around
lines235777–235788, and family `AFE_TurnOnAudioClock` corroborate the order;
the raw binary supplies exact PCs, widths and clobbers. No C is compiled into
the emulator.

The configuration read/reassert retains the existing R/W configuration
authority and passive reserved-lane convention documented in the preceding
MED cycle. It is separate from operation20, which never becomes a full known
physical value.

## Bounded opaque owner

`OpaqueAFEAudioOperationReassert` is intrinsically disabled. It admits this
second callback's operation read once, returning representative1 with known
mask0001 and unknown maskFFFE. Its same-word echo records that partial
authority in the new owner only. The shared operation representative stays1,
and the original AFE start/read/reassert records and counters remain unchanged.
No generic full-word operation readback is added.

Admission requires the completed second16 output prefix and four-access MED
cycle, the original pending AFE request, partial analog/FF history, spent WT
records, exact native-open provenance, current distinct MED request and newly
dequeued AM3/3 packet. The MED cycle's stored predecessor digest must match
the current actual second-FIR/AFE/analog/WT snapshots. Relevant callback
operands, native code, copied caller/thunk and saved return chain must match
the external unlocked image and actual frame.

All12 continuation boundaries recheck complete registers/NZCV, code, ordinary
context, saved frame and parent identity. Unrelated interrupted registers are
captured and retained through the short sequence. Only two MMIO stores are
allowed: the operation same-word OR1 echo and the following known900
configuration reassert. Each requires both Board and global-store
observations before continuation. Only the exact intervening H16 configuration
read can overwriteR2; another read is diagnostic while the token is live.

The exclusive guard stays active through the known configuration tail and
native return `08184B36`. It cannot be bypassed by disabling the owner after
admission. Before the second-copy/cycle phase exists, reads delegate without
guest-memory inspection. After this single invocation, reads and writes
delegate to the original pending-start retirement, which remains diagnostic
for full operation reads, future requests or configuration. The generic AFE
fallback also refuses pending operation1 readback/zero overwrite.

**UNKNOWN and unsupported:** physical engine reset/run/idle state, samples,
power stabilization, DSP/MCU interrupt effects, another playback reply,
the pending analog-zero dequeue, later operation/configuration invocations
and key/UI acceptance. This same-word reassert neither completes the pending
engine request nor grants another start/reply token.

## Validation

The new component/native suite passes66 checks. Its union with the second MED
cycle, second FIR, original pending-AFE and passive-AFE suites passes368 checks
with zero skips in29.86 seconds. Compilation and whitespace checks pass.

The actual-capture regression executes the original read, same-word store,
configuration read/reassert and return without guest patches, callback
substitution or additional device input. It verifies two exact H16 reads,
two exact H16 writes, no ordinary-memory changes, unchanged shared backing
and unchanged predecessor histories. Both possible Board/global observation
orders pass.

A separate exhaustive native test executes all32768 possible upper15
assignments. Each writes only its own odd operation word plus known
configuration900 and reaches an identical full CPU/NZCV state. RAM/SRAM stay
unchanged. These mathematical representatives prove uncertainty liveness;
they are not measured physical readback or new virtual DSP responses.

Negatives cover width/PC/frame/operand/source/parent changes, stale backing,
unrelated stores, missing/duplicate store observations, configuration-read
replay, altered clobbers and post-disable retirement. External evidence uses
`OT208_UNLOCKED_FIRMWARE` and `OT208_SECOND_AFE_OPERATION_CHECKPOINT`; missing
evidence skips rather than passes. Preparation uses no desktop action, live
runtime input, staging or commit.
