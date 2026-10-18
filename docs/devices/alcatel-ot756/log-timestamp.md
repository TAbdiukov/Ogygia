# Task1002 log timestamp

Status: selected controlled checks complete; fresh M4 observation001 confirms
two complete log calls, then whole-run FAIL. This component establishes no Home
or boot claim. Committed M3 acceptance and its historical artifacts stay separate.

Confidence: **TENTATIVE virtual input**; two guarded native calls are
**CONFIRMED — NATIVE_RUN_WITH_HLE / PASSIVE_OBSERVER**. **BINARY** caller/leaf
analysis and historical041's **NATIVE_PRETRAP** are distinct evidence. Tests use explicitly
synthetic task, stack, ring and gate prerequisites; their native fragment is
not an original-reset run.

## Native boundary and virtual value

Historical041 stops before the original halfword HIGH read at03B72062,
LR03B5CFB5/SP0314F538, in task1002. Original03B72060 performs HIGH06006004
then LOW06006000 exactly once each, merges the halves and returns. The logger
then stores the timestamp and updates its own ring metadata. Live ring fields
were not captured by041, so that pretrap alone does not establish admission
under this new contract.

`ot756.log_timestamp.LogFrameTimestamp`, policy
`ot756-native-task1002-log-frame-snapshot-297000-v1`, supplies the existing
opt-in periodic clock's frame count modulo0x297000. HIGH samples a complete
value; LOW returns that sample's low half even after an ordinary epoch crosses
a frame boundary. Reads add no time, IRQ cause/ACK, log entry, callback or guest
RAM write. Physical phase and frequency remain UNKNOWN.

The context is separate from the older source1-handler timestamp owner. It
requires the exact supported image/current original code and literals,
Thumb/SVC leaf/registers, gate1, current initialized TCB pool slot and native
task1002 stack [0314E948,0314F5C8), entry03CD66DB and r10. The full0x90-byte
owned stack extent ends at the profile end; only initialized fields of its
sparse0x48-byte logger frame are sampled.

Four finite mode0 caller returns are admitted: CD6753/CD6793/CD67B9/CD6823.
Forwarded event/tag fields must match each other and the selected native ring
record. Event is at mostFF; tag is below8000. The original index byte5564 is
below40 and occupancy5565 at most40; ring5064 has40 records of0x20 bytes.
Mode80, its distinct timestamp caller and arbitrary task/caller contexts stay
strict. Application tag/event values are relational fields, not fixed hardware
constants; saved scratch words and unused ring padding stay opaque.

## Pair lifetime and restoration

LOW rechecks the current task/frame/ring/code owner and retained HIGH in r1.
The existing clock may be armed or due, but no native clock handler may own the
timestamp. Board dispatch selects this exact caller before the source1 fallback;
the older snapshot validator accepts a foreign LOW only through the typed
peer's complete ownership proof.

Pending state resumes at native post-HIGH03B72064. Direct host HIGH still at62
or direct host LOW still at64 cannot be serialized as retired instructions.
Native post-LOW66 must match its scalar result receipt. After return, bounded32
history validates typed scalar clock chronology without rereading expired
logger stack/ring/task memory. State identity includes the new policy and
restoration clears the excluded image cache before rebuilding ownership.

## Validation scope

The25 new focused cases cover coherent input/latching, caller/ring/sparse-field
guards, native read/merge/store/gate/POP remainder, post-HIGH/LOW replacement
restoration and retired memory reuse. The controlled native remainder starts
at originalB5CFAA with synthetic prerequisites and ends atB5CC0E. It does not
prove the earlier property/record constructors, natural startup or Home.
All25 log cases pass in the initial54-case batch, which preserves52PASS/2FAIL
and0skip at fingerprint
`4c4af10f6ba56f7ac0219f57c3e28f15173d63de811d5f055208ade2a201ed69`.
Its two failures are the separate hash-native fixture's stop/input defects.
Only that test file changes; recorded production sources and all other tests
are unchanged. The final selected run passes20 cases (two repaired hash-native
fixtures plus18 retained integration checks),0skip, at fingerprint
`c2f0a846719facf6099d66be3cc4df95f32709e832b651473417501c9b398568`,
14.020 pytest/15.0560062 host seconds. This composes52 earlier passes and20
current passes under unchanged production closure; it is not a72-case
current-tree run or full regression.

## Fresh native observation001

Fresh writable NOR/original CPU reset, no seed or M3 collector factory,
P1024/ticks32/Q1000/max40000, uses the final c2f0a846… fingerprint unchanged.
Archived passive script SHA-256 is
`d02227535829b4e8af00fea895c5b27fedd5df67a1f4cc7ffc9efb71ece00692`.
Two calls complete under the new guard in currentTCB1FFC/SP0314F538.
Their saved callers areCD6753 andCD6793; tag0C00/event14 and live ring slots
0/1 match. Both latch frame395, sampled at1029152/32161 and1029184/32162.

All18 independent native-stage records (nine per call) have matching original
identities/predecessors, no omission and no active unfinished route. The
original HIGH/LOW loads/merge, timestamp395 store, index0→1→2, occupancy0→1→2,
gate release1→0 and logger POP complete. The two typed receipts are scalar
input evidence; the model does not write those ring values itself.

Whole001 **FAILS exit1** at a new halfword read0600F804,
PC03CDA1D4/LR03CD7ED1/SP0314F4C8/CPSR40000033. The task1002 material wrapper
callCD7064 is observed, but its owned zero-tail/completion is not reached.
GUI continuation records are absent. All2,898 detailed events fit below4096
with zero observer errors; work32,176returnedQ/32,184,000requested/
11,506,068instruction entries,23,415imports/981,575bytes. NOR144completed/
noPending remains boot metadata. The captured128×160 startup logo SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`
is unchanged. This is scoped log-input/native-consumer proof, not M4/Home.

Source: `src/ot756/log_timestamp.py`, Board/FrameSnapshot/state integration,
`tests/test_ot756_log_timestamp.py`; ignored041 native context and
timer-routes/log-timestamp-contract-proposal.md. No reference C is compiled.

## Latest task1008 mode80 boundary

The fresh serial-v7 original-reset checkpoint's restored resume001 completes
the first finite task1008 E0 tail (cleanup17), then **FAILS exit1** at HIGH
06006004/B72062, LR03B5CF41/SP0314C864/CPSR33 in task1008, stack0314C524/3E8h.
This differs from both the existing task1002 mode0 logger and source1 snapshot
origins. No timestamp value is supplied for the new caller. Summary SHA-256:
`29dc96d5f871f82f55222a12545681cd0b20a12cc4c683318d8ff84c82592acc`.

Separate passive probe014 captures the original mode80 route: a dedicated
record at503C is timestamped under CF41 before the later CFB5 ring operation.
The actual first outer return is B4A25B. A second original caller B4A26D is
static evidence only and has not executed. That caller/primary-record/ring
bridge needs its own typed packet, chronology, archive and retired-lifetime
contract. Changing a task profile or widening the existing caller set alone
would not prove those different owners. At the `948ae86` closure that extension
was unpromoted. The subsequent separate [error-log timestamp contract](error-log-timestamp.md)
now supplies the first log's two counter pairs; the existing mode0 guard stays
strict, and the later whole-run failure remains separate.

At the returned terminal epoch the model reaches frame407 and latches the
independent18-bit due event, but no native18 STATUS/collector/ACK is observed.
The second serial tail is NOT_REACHED, the startup logo is unchanged, and
No-SIM/Home/SIM insertion remain unobserved. Probe014 is passive evidence, not
a successful logger call or an acceptance run.
