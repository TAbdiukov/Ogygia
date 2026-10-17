# Source1 frame-number snapshot: bounded contract

**135 selected checks PASS; native037 snapshot component PASS; whole037 FAIL.**
`ot756.frame_snapshot.Source1FrameSnapshot` is separate from the validated [periodic clock](frame-clock.md).
It owns only the native source1 high/low halfword pair at`0x06006004` then
`0x06006000`. Other timestamp origins, widths, writes and timer apertures remain
strict. Its policy is
`ot756-source1-native-latched-frame-number-297000-v1`. Native037 completes the
two reads and original cache/flag/return path under that virtual input; a later
18-bit counter write remains strict. Historical036 evidence is unchanged.

## Binary origin and explicit input

**CONFIRMED — BINARY:** original Thumb leaf`0x03B72060` loads the high half at
`0x03B72062`, the low half at`0x03B72064`, then combines and returns the native
32-bit value. The caller`0x03B7886C` reaches it only with its original source1
flag2 path, then original instructions publish cache`0x03167EA8` and clear
flag`0x03167EA4`. Native036 actually stops before the first high load; no
timestamp value, cache update or flag clear was supplied there.

| Original evidence | Raw interval | Runtime interval / lifetime |
| --- | --- | --- |
| High/low leaf and literal | `[0xB72060,0xB72070)` | `[0x03B72060,0x03B72070)`, immutable supported-image RX code / read-only pool |
| Native flag/cache wrapper | `[0xB7886C,0xB7888C)` | `[0x03B7886C,0x03B7888C)`, immutable supported-image RX code / read-only pool |
| Interworking bridge | `[0xFD161C,0xFD162C)` | `[0x120C0,0x120D0)`, native copied RAM, split Thumb/ARM/literal identity |
| Source1 periodic helper | `[0xFD6428,0xFD64C4)` | `[0x16ECC,0x16F68)`, native copied RAM code/pools |

Intervals are half-open raw offsets for the supported external16MiB image;
container offset is zero. C locations are navigation only. Image SHA-256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Current copied bytes and their remapped lifetime are checked independently
from immutable source identity.

**TENTATIVE — virtual input:** at the high read, latch
`FN = frame_clock.frames % 0x297000`. Return`FN >> 16`, followed by the same
packet's`FN & 0xFFFF` at the low read. Existing epochs may advance between the
reads; the packet retains the sampled value. Neither read creates time. The
modulo, phase and relation to raw ticks are explicit diagnostic choices, not
recovered physical frequency or an alias of the independent48-bit counter.

## Ownership and lifecycle

The pair requires explicit periodic-clock opt-in and a live captured source1
handler in its owned ACK phase. The ordinary interrupted stack/current TCB,
shared dispatcher frame and active IRQ marker remain the clock's existing
responsibility. The leaf additionally binds exact Thumb/SVC PC, native
LR`0x03B7887B`, SP`0x3C2D8`, r0 base, flag/cache wrapper and16-byte helper
frame. Native flag2 and source1 shadow1 must still be present. Unknown task,
caller or generic timer-register reads are not admitted by proximity.

The high read creates one typed pending packet with generation, TCB, frame,
sampled frame count/value and existing tick/epoch. The low read must retain the
original high result in r1 and consume that same packet. Repeated high, missing
low owner, foreign bus ownership and changed image/frame/context reject before
component mutation. Completed history is bounded to32 scalar records and must
not reopen expired helper RAM. Reset clears the packet and history.

Save/load must retain a genuinely resumable native boundary: a captured high
read can resume at the following low instruction, rather than replaying an
unretired high load. A consumed low packet with CPU still at that unretired low
instruction also rejects; the mirrored guard does not reopen retired RAM.
Scalar history remains bounded by the clock's generation/frame/time and its
sample count joins the retained arm tick with the fixed period. Old state
policies must reject before live adoption.

The model supplies no guest cache/flag write, timer-list mutation, callback,
queue admission, IRQ acknowledgement or CPU return. Original instructions must
perform and separately prove those steps. Snapshot completion alone is not
complete source1 housekeeping, handler return, queued-timer expiry, causal wake,
startup release or Home.

## Validation pending

Initial `frame-snapshot-v1-focused-001` preserves **31PASS/3FAIL/0SKIP**,21.30s,
on executable/test fingerprint
`44f304d68504856a16f67bb3e0f0f3f46b1895d351eabe7998e9bc892ef9a203`.
The three original-helper fixtures omitted the source1 in-service mask while
retaining cause2 and clear CPSR.I. The normal machine loop reentered the native
vector and correctly rejected the changed owned frame. Binary/actual036 prove
the original dispatcher sets controller mask bit1 before this handler context.
Fixture-only repair adds that native prerequisite; it changes no production
code or expected native execution/assertions. Focused002 reruns the same34
cases and passes **34/0FAIL/0SKIP**,23.48s. The separate retained
`frame-snapshot-v1-risk-003` clock81/lifecycle20 selection passes
**101/0FAIL/0SKIP**,90.78s, on the same repaired tree. The two rosters are
disjoint: **135 current selected checks PASS across two runs**, rather than a
repeat of the earlier clock's271 checks.

Production source SHA-256 remains
`2ed6ca95e43d1a43ff964a4b701517bd55150580992e8337af655a76d433095b`;
initial test SHA-256 was`86fab5cf82dcff62a5903cfd9fe9aa8040845649ab8ea485e95c0c22620b361e`.
The repaired fingerprint is
`e70efc3539c3f3e6cda15ab83be6d88efabf1db9954514be0a504a2e5cbe68d3`;
test SHA-256 is`b8dbe1ab996e52d20cca2240c308c5e62f41a0e172821d5f50e290e3d4b42f3a`.
Only those three fixture lines differ between the two reports; their34-case
rosters and production bytes match.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_frame_snapshot.py --junitxml=artifacts/shared/ot756-port/frame-snapshot-v1-focused-002.xml -q
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_frame_clock.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/frame-snapshot-v1-risk-003.xml -q
```
No result is borrowed from036 or the earlier clock's271 selected passes. These
fixtures use explicit synthetic task/handler/flag prerequisites; the original
helper constructs poisoned inner saved words, executes both LDRHs/cache/flag
stores and resumes actual post-HIGH/post-LOW archives without CPU repair. They
are controlled native fragments, distinct from the reset evidence below.

## Original-reset037: snapshot completion and next strict write

Fresh writable-NOR reset uses the same explicit periodic-clock profile as036:
counter32/max22,000 quanta. All13 passive source1 points fit within64, including
seven new timestamp boundaries: HIGH candidate`0x03B72062`, retired HIGH`64`,
retired LOW`66`, leaf return`0x03B7887A`, retired cache store`7E`, retired flag
clear`82` and wrapper return`0x16ED2`. All12 applicable predecessors and source
identities match. Six prior vector/status/shadow/helper-call observations also
remain present, with zero observer errors.

At625600/epoch19550, frame_count1 latches FN1: original HIGH loads r1=0 and LOW
loads r0=1. Native combine/return yields1, original cache changes03167EA8 from0
to1, original flag03167EA4 changes2→0, and original POP reaches16ED2 with
SP3C2E0/r4=06004000. The component records calls1/pendingNone, with the same
generation1/TCB1ABC and high/low sample time. This is a **scoped native
high/low/cache/flag/wrapper-return PASS**, not complete periodic housekeeping.

The independent bounded18-byte native bookkeeping snapshot shows head indexFF,
count0, cached1, pendingAC1/pendingAD0 and no selected record. Those are raw
bytes/slot geometry, not allocated-list ownership or counter programming proof.
Whole037 **FAILS exit1** at the first unimplemented halfword write06006014=0,
PC`0x176BE`, LR`0x1765F`, SP`0x3C2C8`, CPSR`0x33` (Thumb/SVC). No18-bit write
is accepted; the25-bit updater and native final status poll/handler return are
unreached. Final clock ack-ready/cause0 at625632 follows the post-trap epoch,
with serviced0/historyempty/poll samples0, as in036.

Work19,551 returned quanta/19,559,000 requested/6,505,523 instruction entries;
memory imports15,362calls/282,687bytes. All336 detailed events fit below4,096.
IRQentries1/NORcompleted0/pendingNone/noDelta; logo SHA-256 remains
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
Archived observer SHA-256 is
`d2a492abeec2d7878b0fbde6f2caf51d2eb29834b7f30d2608bfe183a9874eeb`.
The tested executable fingerprint is the repaired`e70efc35…` above. Actual
artifacts stay ignored under`m3-context-observation-037/`; neither a ready value
nor a timer/callback/task result is supplied after the strict boundary. Expiry,
causal wake, startup release/Home/settings and physical-clock interpretation
remain unproved. Full regressions/current packaging remain deferred/not run.

## Repeat the original-reset diagnostic

Save this profile outside committed inputs, for example as
`C:\external-config\ot756-periodic.json`. The period and32-tick opportunity
ratio are diagnostic virtual policies, not physical clock calibration.

```json
{"machine":"alcatel-ot756","quantum":1000,"startup_latch":16,"hold_startup_contact":true,"counter_ticks_per_opportunity":32,"virtual_periodic_clock":true}
```

With the external supported image selected through`OT756_FIRMWARE`:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --config C:\external-config\ot756-periodic.json --fresh-nvram --output artifacts/devices/alcatel-ot756/periodic-reset --max-quanta 22000 --lcd-capture --trace bootstrap,assertion,cpu,source1_clock,source1_frame_snapshot
```

On this checkpoint, expected whole-run exit is1 at the strict18-bit write.
The separate037 passive observer supplied the seven-stage instruction evidence;
ordinary launch does not replace that capture or establish a later milestone.
