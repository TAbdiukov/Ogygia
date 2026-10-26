# Native public-logger timestamp

## Simple mode80 public caller, 2026-10-27

Fresh corrected-clock/q16000 validation reaches a separate native public call
in task5001, TCB`1B7C`, profile23, stack`031524A8/2710`. At Q2187 the original
`03D4C388` caller passes error`3C00`; it constructs event`50`/tag`BC00` and calls
`B5CD70 → B5CC04 → B5CF04` with zero payload. The old generic mode80 guard
expects the packed `B7EB14` wrapper. It rejects the real simple caller at
`B72062`, LR`B5CF41`, SP`03154A98`, before Home. This failed invocation is not
a lifecycle pass and its failed CPU is never resumed.

A normal continuation from the audited healthy Q2000 checkpoint reproduces
the exact CPU/work/guard failure. Four read-only original-entry/timestamp
observations confirm event/tag/zero-payload and the direct caller return
`03D4C39B` at SP+`3C`. The packed wrapper instead saves `B7EB2F` there and its
outer return at +`44`. Unrelated simple-caller stack data at +`44` is not an
ancestry input. New healthy Q2064/Q2128 checkpoints are retained; failed RAM
and model captures are explicitly unresumable diagnostics.

Mode80 now checks the same original simple-versus-packed wrapper distinction
as the existing mode0 route, retaining its high-bit tag, zero payload, exact
task/stack/entry attachment, native gate and full primary/ring publication
joins. Retired records validate the immutable original caller encoding without
reopening old stack storage. Source1 retains its exact separate packed caller
and IRQ frame. No log payload, store, return, counter value, guest instruction,
clock epoch, priority or watchdog feed is supplied by this change. Existing
packet/history keys and archive identities remain unchanged.

Focused025 passes **142/0 failures/0 skips** with external OT-756 firmware
configured in206.78 seconds. This includes21 new simple mode80 original
primary/ring HIGH/LOW/return, save/load, complete CPU/CP15/adapter/graph/blob and
changed-argument/caller/publication cases; retained packed, mode0, Source1 IRQ
and storage-worker tests also pass. The preceding21-case pass overlaps this
selection. Ignored evidence under `clock-validation-20261027/` includes
`public-logger-q2000-repro-001/` and
`focused-025-public-logger-retained.xml`. The subsequent healthy-checkpoint
Home continuation and new cold lifecycle gate remain separate validation.

The finite legacy dispatcher also requires its already-proved packed return
at +`3C` before consulting +`44`. A simple call at the same numeric SP can
legitimately retain an old finite return in that unrelated caller padding.
Focused026 passes four original simple same-SP/padding save-load cases;
focused027 passes all22 retained finite logger cases, without skips. No
legacy packet, history, clock or native publication changes.

The normally restored Q2128 continuation passes the repaired native simple
mode80 primary/ring pair at frame115, then reaches the original task-origin
global error-handler timer cancellation. That later guard is not relaxed.
Further passive original-call observations identify valid store handle`501A`,
buffer`03005050`, length2. `B34FE0` returns native status`13` immediately because
readiness byte`03161598` is0, before its descriptor/queue/NOR work. `B35F08`
maps this to`10003C00`; the SDK logs low16`3C00`. This is a real initialization
failure after the timestamp ABI, not evidence that the logger fix failed.

A normal Q2000 replay pins the earlier cause without changing any guest state:
storage-worker operation9 calls `B367F6` on the paired factory-policy slots
`02FE8000`/`02FF0000`. Native unlock commands receive protected status`82`;
the original length2 program of marker`D0D0` at`02FEFFFE` receives`92`. Original
`B355B4(4)` then logs event12/tag`B44C` and clears storage readiness. The model's
blanket factory/code protection therefore blocks the native policy update;
changing a ready flag, faking write success or broadening the later fatal
timer ABI would hide this cause. Exact slot geometry and persistence require
a separate checked storage repair.

Ignored `sdk-store-q2128-repro-001/` and
`factory-policy-q2000-repro-001/` retain the passive CPU/work joins and clearly
unresumable diagnostic RAM. The factory report SHA-256 is
`061793469e0d255090095d238881340571a836592e9a6f6bb510357d1c9d8dc3`.
Its bounded access prefix records the complete first failure, without claiming
unbounded later-read coverage. Normal Q2064 is the retained pre-error iteration
point; Q2128 already contains the original ready-clearing callback. Neither
failed CPU is resumed and none of these attempts establishes the cold gate.

Current coverage supplies the opted-in frame clock to the original no-payload
mode0 ring logger and mode80 paired logger on initialized native tasks, plus the
separately proved root Source1 caller. Native instructions retain allocation, primary/ring stores,
markers, gates and error handling. Physical counter rate/phase remain
**UNKNOWN**; the input is **virtual policy**.

## Storage worker without auxiliary task attachment, 26 October

The startup NOR repair exposes the original storage error logger at quantum
31,367: `B72062`, LR `B5CF41`, SP `0314DE88`, current TCB `1DFC`, R10
`0314DB38`. Its initialized TCB stack is `[0314DB38,0314DF20)` and matches
immutable profile10, selector100A, size3E8, priority2E. Original caller
`B35654` executes its BL to `B7EB14`, constructing event12/tagB44C.
The previous public logger rejects because that profile's auxiliary task
attachment word at `033C9BF0` is zero.

This is not evidence of incomplete task creation. Offline inspection of the
accepted healthy Home302 initial archive finds the same zero auxiliary word,
valid TCB1DFC, stack entry `03B6EFBD` and native return sentinel `03B80EF3`.
The original constructor at `B485A2..B485AC` loads selector1002, adds8 to select
100A, loads the entry literal at `B486C8`, and calls the normal task-creation
wrapper `B7C490`. The selector literal is at `B486B0`; the stack allocation
comes from the unchanged immutable profile. A zero auxiliary field is
therefore absence of that metadata, not absence of the running storage task.

The narrow additive guard permits that zero only for this binary-proved
storage profile, entry and stack return sentinel. Current TCB pool ownership,
unique immutable profile, ordinary mapped stack bounds, R10, original entry,
constructor/selector/entry-literal bytes and all existing logger arguments,
counter, gate, primary/ring and archive checks remain required. A conflicting
nonzero attachment still rejects. The same proof applies if this storage task
is the captured owner of the separately guarded Source1 logger; IRQ ancestry,
generation and interrupted-frame checks remain independent. No auxiliary task
word is written and no logger return or NOR result is fabricated.

The retained failure records 10,559,156 instruction entries and 1,003,744 raw
board ticks. Its full diagnostic remains ignored at
`startup-regression-20261026/repair-next-error.json`, SHA-256
`c774e001f67c4bca4f03508d7f3dfab57048f675bcdc8bee93c7eff7bdb36186`.
The independently inspected Home archive is
`native-physical-deny-hold-302/initial.ppst`, SHA-256
`98cec7d37fe8267db25d9e3eb005713ef52fd33f3a4d68ce8c11e584ac36d644`.
Both paths are under the ignored device artifact directory. These observations
establish the attachment mismatch and original call, not a repaired fresh
boot or an accepted outer error-policy decision.

Focused `storage-logger-20261026-001` retains **82 PASS / 2 FAIL / 0 SKIP**.
The two failures were fixture assertions that incorrectly required the flash
clock to stay frozen while original logger instructions executed. All eleven
other NOR snapshot fields were equal. The repaired assertions require its
elapsed-tick delta to equal the board-tick delta and retain equality of every
other NOR field. Affected-only `storage-logger-20261026-002` then passes those
two cases, with no failures or skips. All84 selected cases have consequently
passed across these two runs; the original failed report is preserved.

The18 new storage cases cover both time grids, original primary/ring
publication and logger-body return, actual HIGH/LOW/post-LOW replacement
loads, conflicting attachment/entry/constructor/sentinel/stack corruption,
changed ownership during a latch and scalar-only retired validation. The66
retained cases cover the ordinary public ABI and separate Source1 caller.
Reports remain under `artifacts/shared/ot756-port/` with prefix
`focused-storage-logger-20261026-`. This is focused validation, not a new
whole-boot, completed outer error-policy or full-regression result.

## Ordinary public mode0 and shared-stack archives, 26 October

Physical312 reached the original shutdown request, then stopped at the SDK's
ordinary logging input: `B72062`, LR `B5CFB5`, SP `0315BE7C`, TCB `1CBC`,
event `91`, tag `0148`. The public logger owner previously claimed mode80;
this ring-only mode0 call fell through to the separate finite task1002 owner.
The failed final CPU was not resumed. Native316 starts from healthy
`312/progress-14000`, before the original physical request executes again.

**CONFIRMED — binary instructions / controlled routine fixture:** `E72A84` supplies group `0A`
and code `08` to `F22070`. That wrapper builds tag `(0A << 5) | 08 = 0148`
and event `91`, then calls the original `EA607C` Thumb-to-ARM veneer and
`B5CD70`. The latter zeroes both payload arguments before `B5CC04/CF04`.
Its saved direct return is at stack `+3C`; the packed `B7EB14` form instead
retains `B7EB2F` there and its original caller at `+44`. Admission decodes
the original BL to these known public API forms, rather than enumerating
particular caller PCs, tasks or events. A tag with bit15 clear is not itself
a fatal-error declaration; subsequent firmware decisions still execute.

Both forms retain exact image/live-code, Thumb/SVC, gate, transaction and
no-payload checks. The current TCB, R10, ordinary stack extent, immutable
profile and native task attachment must agree. The selected ring record must
already contain the native event/tag. A mode0 sample does not require or create
a primary record or marker. HIGH/LOW use the same coherent sampled frame input;
native instructions retain every timestamp store, ring index/count update,
gate release and return.

Mode0 packets/retired rows carry an explicit `public_mode=0` discriminator.
The component's four fields, history capacity, configuration and legacy policy
identity are unchanged. Old mode80 and IRQ receipts retain their exact grammar
and primary/ring obligations. Retired validation reads scalar chronology and
immutable caller code, not expired task frames or log records.

A task can reuse the finite task1002 stack address for a public call and later
execute its original finite caller. Dispatch and archive validation use the
same current finite ancestry, not the last retired SP alone. Handoff applies
only with no public pending latch, the ring return and a mode0 tag; the original
typed task1002 owner remains responsible for its HIGH/LOW/post-LOW proof.
An unlatched primary LOW cannot use that handoff. No old history is rewritten.

Focused132 passed **147/0FAIL/0ERROR/0SKIP**, including34 new public mode0
cases and113 retained cases. The shared-stack archive follow-up added three
checks; focused133 passed **150/0/0/0**, including37 new cases and the same113
retained cases. These are overlapping selections, not297 distinct passes.
The original SDK/simple and packed BLs, native ring publication, both time
grids, actual LOW/post-LOW replacement and mixed-owner validation execute in
declared fixtures. They stop at `B5CC0E`, after the `B5CF04` body returns and
before the separate wrapper policy lookup; they do not claim the whole public
wrapper has returned or a physical shutdown has completed.

The isolated133 tree is based on `217b1ec` with only the two logger source/test
overlays and matching native DLL `09c90721…`. Its source/test/build fingerprint
is `e50b3bb2c742b37b11d52b323a6c26424893c9ac6b8ac9922b96656c3191da37`.
Tested LF logger source SHA-256 is
`00216cc1fbbb4ed152958a93cce7a744337defd126edb5c020f6437521592849`;
the raw working-copy form normalizes to that source with identical AST positions.
Report hashes are:

- 132: `5b9fcf2402fa723aa4ef52637ac3cda006355b724e2f86b0c1c6646ab88b287c`.
- 133: `f02a60f712e2cac4b33374be6924a265b07b277368fa98b2d12bc0646f27537c`.

They remain under `artifacts/shared/ot756-port/` as
`focused-132-public-mode0-logger-20261026.json` and the corresponding133 report.
The [37 new fixtures](../../../tests/test_ot756_error_log_mode0.py) and retained
owners can be repeated with the validated external image:

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_ot756_error_log_mode0.py tests/test_ot756_error_log_timestamp.py tests/test_ot756_error_log_native_abi.py tests/test_ot756_error_log_irq.py tests/test_ot756_log_timestamp.py
```

**CONFIRMED — native316 input retirement:** the physical-shutdown lineage
retires a real mode0 pair at frame9986 and writes the matching native ring
record at `50A4`, event91/tag0148. It then continues original filesystem/NOR
work. That runtime contains the exact132-tested logger; the later133 change
concerns only the separate finite-stack archive collision. The316 proof is
`hle-investigation/native316-semantic-audit/closed-physical-native-cleanup-progress-proof.json`,
SHA-256 `2f83f34f73846216b3d46fdc5f1df20258d8a31723508b0419da5d7eec78dcd4`.
It distinguishes timestamp retirement from a standalone whole-wrapper return.
Final power-off and durable storage evidence belong to the
[physical shutdown record](runtime-errors-and-power.md). Full regression remains deferred.

## Source1 caller and corrected-clock continuation

**CONFIRMED — original instructions and controlled archive replacement:**
the IRQ grammar binds the actual Source1 frame and generation, interrupted
task/TCB/R10, original `16E34 → 16ECC → 120D0 → 03B476B4` ancestry and native
zero countdown at `00005020`. The public logger stack is `0x58` bytes below
the root Source1 frame. Exact saved returns, event `0x10`, tag `0xAC20` and
caller `03B476CD` distinguish this path from the task-origin grammar. HIGH
latches one frame through LOW; pending IRQ samples must retain the same active
parent generation. Retired rows remain scalar receipts and cannot reopen old
interrupt frames or task/log memory. The class, four fields and policy identity
remain unchanged.

Focused115 selected 153 cases, including 36 new IRQ cases. Its first result was
151 PASS and two fixture expectation failures: the existing Source1 validator
wrapped an original-code guard rejection as `ValueError`. The two checks were
corrected to retain that exception type and all protected-state assertions;
115r2 passed both. All 153 distinct selected cases passed across those runs;
they are not two independent complete runs. The original failure report is
preserved. Full regression remains deferred.

Native260 normally restored healthy native254 `progress-0003` at quantum84,992
without contacts or retiming. Both original primary/ring pairs published frame
13,976 with the expected event/tag and native stores. Relative counter/frame
joins remained exact. The whole continuation then **FAILED** after618
opportunities at copied queued-timer store `1BD1E`, SP `3C29C`, return
`03B7E175`, inside the flagged native error-handler cancellation path. No
public logger return, completed exception unwind or Home arrival was observed.
The failing CPU was not saved or reused. The
[closed native260 proof](../../../artifacts/devices/alcatel-ot756/hle-investigation/native260-semantic-audit/closed-native-irq-pairs-next-disable-blocker.json)
has SHA-256 `1603312f60905de4c5bf2ecd5ef1a3bbd450bd5f557869ba06957fe6bb93865a`.
Publishing timestamps does not establish that the flagged request is benign
or that the following native error handling has completed. Fresh runtime clock
defaults remain `legacy1024`; see [virtual time](virtual-time.md).

Native266 subsequently validated the separate
[error-handler queued-timer cancellation](queued-error-disable.md): the original
programmer committed its disabled words with the actual caller/SP and retained
the earlier Source0 ACK. That run then stopped at the original reset-like read
`03B39D6E → 06000814`. It still does not establish a public return, completed
IRQ unwind or corrected-grid Home. The flagged native countdown/error decision
is preserved, and no failing final CPU is resumed.

## Historical task-origin validation

Native049/050 below confirm task1007 primary/ring publication followed by their
separate timeout/error path. Their absence of Home/LCD/SIM evidence describes
those historical runs, rather than later accepted Home or input milestones.

## Mode80 public logger ABI and bounded state

**CONFIRMED — binary / controlled original instructions / restored native049:**
B7EB14 calls B5CD70, which zeroes both payload arguments before B5CC04/CF04.
The counter leaf at B72060 reads HIGH/LOW at06006004/06006000. Admission checks
the exact supported image and current original code/literals, Thumb SVC,
gate1, initialized TCB, R10 and bounded aligned stack. The42-row immutable
catalog binds selector/size/base/priority. It does not contain task entries.
The native mutable24-byte task record's exact +8 word must point to the current
TCB; entry code must have verified original backing. This one copied-data
word has its own bounded read; other copied backing stays excluded from
ordinary logger data.

Only initialized argument/saved-return words are read. The nearest original
Thumb BL must target B7EB14, both forwarded payload arguments must be zero,
and the tag/event must match the selected native record. Each ring sample
requires the preceding primary receipt and native primary timestamp/tag/event/
marker publication. HIGH latches one coherent frame number through LOW across
epochs. A merely due Source0 event can coexist; active handlers and other
pending timestamp owners remain excluded. No cause is acknowledged by a read.

The existing class, four fields, deque capacity4 and legacy policy string
`ot756-task1008-two-error-log-frame-pairs-v1` remain. Exact old packet/record
grammars are accepted unchanged. New driver records add profile index, entry,
tag/event and instruction-entry receipts. Calls can exceed four while history
retains exactly `min(calls,4)` records, including an aged window starting with
a ring. After generic logging starts or the initial legacy window ends,
later live old-wrapper calls use the same generic ABI. Old scalar records
are not rewritten. Missing/partial new
metadata and malformed legacy records reject.

Pending archives require the actual post-HIGH LOW instruction and retained
HIGH result. Immediate post-LOW receipts bind CPU/TCB/SP/R10 and completion
entry count. Retired validation uses scalar chronology and immutable image
data, leaving expired frames, task records and log RAM unread. Source0,
Source1 and the existing task1002 mode0 logger keep their own owners.

Focused fragment002 passes **28/0FAIL/0ERROR/0SKIP** in28.78 console/
29.6313593 host seconds. Retained clock003 passes **87/0/0/0** in72.96/
73.8783505 seconds:22 legacy error-log,25 mode0,34 Source1 and6 Source0 cases.
Both validate unchanged executable/test fingerprint
`b94b8d627f2b363f481d5be06bce12f2aef2356bacad699936476dde20013f88`.

The final legacy-window repair removes a remaining live-call ceiling after
the initial legacy receipts. Final selection004 passes **56/0/0/0** in54.72
console/55.6112889 host seconds:30 public-ABI,22 legacy and4 registry checks,
unchanged final fingerprint
`6a42563f7e5e9ed7dc69792b3c7ed39247d1b19028826d70ec24411d99e0a5ca`.
These overlap the earlier batches. The65 mode0/Source1/Source0 cases from003
were not repeated after this legacy-route-only change; no final117-case run
or full regression is claimed.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_error_log_native_abi.py -q
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_error_log_timestamp.py tests/test_ot756_log_timestamp.py tests/test_ot756_frame_snapshot.py tests/test_ot756_source0_timer.py::test_foreign_low_leaf_has_no_source0_archive_ownership tests/test_ot756_source0_timer.py::test_original_input_boundaries_archive_and_resume_without_cpu_repairs -q
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_error_log_native_abi.py tests/test_ot756_error_log_timestamp.py tests/test_device_definitions.py::test_bundled_models_and_entrypoints_are_discoverable_and_immutable tests/test_device_definitions.py::test_state_adapter_is_selected_by_the_bundled_contract --maxfail=1 -q
```

The [new30 fixtures](../../../tests/test_ot756_error_log_native_abi.py) execute
actual B24F90 and a second declared task's original caller, repeated pairs,
actual HIGH/LOW/post-LOW replacement archives, later-epoch latching, mixed
legacy/driver history, strict rejection and sparse/expired-read checks. They
stop after the native logger body returns, before its separate error policy;
controlled re-entry is not application/boot evidence. Fragment001's initial
failure exposed the copied-data attachment exclusion and remains preserved.

Native049 and final-tree050 normally restore048p4, sample frame2609 twice, and let original
stores/gate release execute. The passive observer records the prior timeout
callback, kernel wait return and error-policy branch, with no observation
errors or guest changes. Both whole runs are **FAIL1**, not boot passes; see
[the current completion blocker](startup-lookahead.md#current-completion-failure).
The four registry metadata checks also have a separate earlier54c8c4b8... run;
that overlapping result is not added to the final56. Full regression and
current packaging remain deferred/NOT_RUN.

## Historical finite task1008 contract

Status: **22 controlled checks PASS**, with a separate **59 retained checks
PASS**. The new-policy checkpoint is **STOPPED/SAVED**; its restored
continuation confirms the first error log's primary/ring counter pairs, then
whole-run **FAILS exit1** at a separate task-origin queued25 write. The second
error caller remains controlled/static evidence only. Native No-SIM, Home and
SIM insertion remain unobserved. This contract supplies clock input; original
instructions retain the logging work and next decisions.

Confidence: **TENTATIVE virtual input**. Original callers and instructions are
**BINARY** evidence. The earlier serial-v7 continuation and passive probe014
are **NATIVE_PRETRAP** evidence for the first HIGH read, not a successful read
under this contract. The later first two pairs are **CONFIRMED —
RESTORED_NATIVE_CONTINUATION_WITH_HLE**. Controlled fixtures and native
continuation results remain separate.

## Boundary and value

The earlier [serial-v7 continuation](log-timestamp.md#latest-task1008-mode80-boundary)
retires the first task1008 E0 error query, then stops before halfword HIGH at
`03B72062`, address `06006004`, LR `03B5CF41`, SP `0314C864`. Passive probe014
corroborates this task, stack and initialized sparse ancestry. It supplies no
counter result. The second error caller is established by original code;
its execution has not yet been observed.

[`ErrorLogFrameTimestamp`](../../../src/ot756/error_log_timestamp.py), policy
`ot756-task1008-two-error-log-frame-pairs-v1`, uses the existing opted-in
source1 frame count modulo `0x297000`. The original leaf reads HIGH then LOW
at `03B72062/64`, merges the halves and returns. HIGH latches the complete
frame number; LOW returns that sample's low half even if an ordinary board
epoch crosses a frame boundary. Reads do not advance time, acknowledge an IRQ,
write a log record, invoke a callback or change guest CPU state directly.
Physical clock phase and frequency remain **UNKNOWN**.

Exactly four pairs are permitted, in this order:

| Pair | Outer return | Record | Leaf LR |
| --- | --- | --- | --- |
| 1 | `03B4A25B` | Dedicated record `503C` | `03B5CF41` |
| 2 | `03B4A25B` | Selected native ring record | `03B5CFB5` |
| 3 | `03B4A26D` | Dedicated record `503C` | `03B5CF41` |
| 4 | `03B4A26D` | Selected native ring record | `03B5CFB5` |

The native error logger's fixed tag/event are `C009/10`. The ring begins at
`5064`, has 40 records of `0x20` bytes, index byte `5564` in 0–39 and occupancy
byte `5565` in 0–40. Before each ring sample the guard checks the preceding
primary receipt against the native primary timestamp/tag/event and marker
`ABBA6556` at `556C`. Native instructions perform those stores and later ring
updates. No host bridge writes substitute for that publication.

## Ownership and lifetime

Each access requires the exact supplied image and current original caller,
leaf, literal and copied gate code; Thumb/SVC, gate1 outside an IRQ handler;
and the current initialized TCB pool slot with task1008 entry `03B476DD`,
stack `[0314C524,0314C90C)`, R10 and SP at profile end minus `0xA8`.
Only initialized words of the sparse `0xA0`-byte ancestry are read. Inherited
scratch words, unused stack bytes and record padding remain opaque.

The clock must already be armed or due, with no active source1 handler.
The existing task1002 mode0 logger and source0/source1 timestamp owners keep
their own guards. Board dispatch selects this owner only at its finite site;
the shared LOW validator accepts it only through the exact typed peer proof.

Pending state must resume the actual post-HIGH instruction at `03B72064`
with its retained HIGH result. A direct host read still at HIGH, or a consumed
LOW still at `64`, cannot stand for retired native instructions. Post-LOW
`66` checks the typed scalar receipt and CPU result. The four-entry journal
retains scalar chronology after retirement; it does not reread an expired
logger frame or record. Current original-code proof uses the existing typed
RomLibrary image/copy checks, with no separate image cache on this component.

## State compatibility and validation

The owner is `Board.error_log_timestamp`, explicitly registered in the state
graph. State identity adds `error_log_timestamp_policy`; it deliberately
rejects the older serial-v7 archive before replacement construction. Use a
fresh original reset and save a new normal checkpoint. No archive metadata,
configuration hash or graph is edited to bypass that boundary. Loading a
later compatible archive uses the returned replacement machine and rebuilds
the typed peers before checking pending shared-leaf ownership.

The22 [new controlled cases](../../../tests/test_ot756_error_log_timestamp.py)
pass with zero failures/errors/skips in24.26 pytest-console/26.6555836 host
seconds, unchanged fingerprint
`e3cba859d534170a31ad403c856a4559ffffe63078c8bd65bab6997f4d202f98`.
They execute both original logger callers from synthetic task/clock/ancestry
prerequisites, including all four pairs, native primary/ring publication and
four actual post-HIGH/post-LOW replacement archives. They also cover a later
frame epoch while HIGH remains latched, corrupted primary publication,
sparse unread fields, ownership/literal failures and policy rejection before
construction. These fragments are **FIXTURE** evidence, not cold-boot logging.
Report: [focused001](../../../artifacts/shared/ot756-port/ot756-20261018-error-log-focused-001.json).

The earlier retained batch separately passes25 task1002 logger and34 source1
snapshot cases:59 checks, zero failures/errors/skips,41.89 pytest-console/
43.1526131 host seconds, fingerprint
`d4a59b3bb6bbf2b00c692e9b1ef0290e89e5da137874c9a05e397e8e81a4df24`.
Only the new test file differs between the two reports; production hashes
match. This is not an81-case final-tree invocation or a full regression.
Report: [retained001](../../../artifacts/shared/ot756-port/ot756-20261018-error-log-retained-001.json).

Fresh `first-boot-error-log-v1-checkpoint-001` repeats original reset,
relocation, kernel entry, startup admission and the startup logo, then saves
before the source1 request at `03B72364`. Its formal result is **STOPPED/exit0**,
checkpoint **SAVED**, with no finalization errors. The archive is6,806,558 bytes,
SHA-256 `3b133297e858aaa1ae808a016333f16cb7d86f00a55cb048acd65ecc1856ac2e`,
configuration identity
`a93f093239de209fecfb36b5587d2700630e8c0d9b7d3ee2ebc18859af7c9d45`.
It uses the earlier `d4a59b3b…` fingerprint; the error-log owner is dormant
with calls0/pendingNone. Adding the new tests changes the tested fingerprint,
not this configuration identity. The checkpoint proves its cold prefix only.

The ordinary `run.py` launcher is also checked with explicit OT756/headless,
fresh NOR and a `KERNEL_ENTRY` stop. It reaches original reset/relocation/kernel
entry in399 quanta, exit0/formal **STOPPED**, and includes the dormant new owner
in both summary and run manifest. This is CLI integration and a kernel prefix,
not counter-input execution or completed startup. Its [run manifest](../../../artifacts/devices/alcatel-ot756/error-log-cli-kernel-001/run-manifest.json)
has SHA-256 `cb287c802ff148834b711674e64b84d0906d9fcab04617fbef413df165e97a54`.

## Restored native continuation001

`first-boot-error-log-v1-resume-001` uses the returned normal replacement from
that checkpoint. Fingerprint `e3cba859…` is unchanged before/after, with no
finalization or passive-observer errors. The first task1008 E0 cleanup is17;
the second E0 query is **NOT_REACHED**.

The new owner completes two pairs, both under outer return `03B4A25B`,
TCB `1EFC`, SP `0314C864`. Primary `503C` and ring `50A4` (index2/count2)
both latch frame406, HIGH0/LOW406, at ticks1041280/epoch32540. Reaching the
ring sample also verifies the original primary timestamp/tag/event and marker
publication. This confirms the first error log's native clock-input route;
the second caller `03B4A26D` remains fixture-only. It is not a claim that all
four pairs or both startup error logs execute in this run.

Whole-run **FAIL1** is the next halfword write of0 to `0600601C`,
PC `0001BD1E`, LR `03B7E175`, SP `0314C870`, CPSR `60000033`, in task1008.
The existing queued25 guard requires its source1 handler; the clock is armed
with handlerNone at this unrelated task-origin write, so that guard stays
strict. Binary call-chain analysis places it in the logger's diagnostic
branch; it is not proof of a normal initialization timer request. The live
diagnostic-flag value has not yet been captured. No new counter program is
accepted.

The normal returned opportunity reaches ticks1041312/epoch32541/frame407
and latches deadline18 due generation2, with source0 handlerNone. Native18
STATUS/collector/ACK has still not executed. Work is32,541 returned quanta,
32,549,000 requested instructions and11,719,826 instruction entries;
elapsed host time is10.4122459 seconds. NOR remains144 completed/noPending.
The native-written startup logo remains unchanged at SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.

Summary SHA-256:
`6fab6b843eb1a51dc64d379fc17d43aa4919558d0b36e493d9a697a615ebc592`;
run-manifest SHA-256:
`4eb5375306c2ed61ee99f30b88152d1540506d7587d55bfb2a09b0d0ccc253e7`.
This is a restored continuation with virtual clock input, not a fresh complete
boot, new LCD surface, No-SIM/Home/SIM result or G1 pass. Focused checks and
incremental commits are authorized; full regressions are deferred for the next
two milestones.

Sources: [component](../../../src/ot756/error_log_timestamp.py),
[Board](../../../src/ot756/board.py),
[state adapter](../../../src/ot756/state.py),
[shared source1 leaf guard](../../../src/ot756/frame_snapshot.py), and ignored
`artifacts/devices/alcatel-ot756/native-log-counter-probe-014/probe.json`.
Reference C remains evidence only and is not compiled.
