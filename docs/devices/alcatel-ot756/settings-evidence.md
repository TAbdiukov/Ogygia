# OT-756 native settings persistence

## Independent NOR-only cold restart passes in 187R5

**CONFIRMED — M7 under the selected virtual policies:** the native language
writes completed in 225 survive a separate uninterrupted cold reset. A new
public constructor receives only the original supported image, exact 135
profile, a fresh inserted test SIM and a copy of225's committed NOR file.
No saved CPU, RAM, device state or prior card state is adopted. Initial PC0 /
CPSR `D3`, all work counters zero, pristine card protocol and all ten committed
sector bytes are verified before the first guest instruction.

The durable input remains SHA256
`c6a33587746a135a0b1847d4ba10aa7abc52cc16f0eebb697bda1a475d504d07`
before and after the run, with sector-index/byte digest
`e92a22246cf0809a11764c52987ef71199d39e17005420ff241313dc479857d1`.
Canonical `run(1)` uses profile quantum 1000 and 32 device ticks, without an
invocation override, scheduled contact, host getter or forced reload.

Original `03E14CF4` getter calls return on their actual caller PCs, with the
same native task and stack. Both precede any new same-selector setter:

| Selector | Returned value | Task / SP | Actual return PC | Completed quantum |
| --- | --- | --- | --- | --- |
| `602F` | 1 | `1BBC` / `36A78` | `03E22318` | 74090 |
| `6073` | 5 (English) | `1BBC` / `36B60` | `03DF6276` | 34804 |

The original Home initializer `03D91C30` follows its normal path and returns
through its verified native caller. Its first coherent active Home owner is
observed at opportunity 120836. The same header/context/view remain coherent
through opportunity 130836, 10,000 further ordinary opportunities. Native GRAM
writes grow 81,920→135,168; all 20,480 pixels are present with no pending sample
or projection error. Manual review confirms the English **Capture** and
**Message** softkeys, date/time/status and native Home photo/background. This
joins the native return and display evidence; identifier28 alone is not used
as acceptance.

The bounded host stop returns 0 after 130,836 opportunities / 130,828 completed
quanta, 35,067,038 instruction entries and 5,217 IRQ entries, with no observer
or finalization errors. All 15 closed archives pass CRC, every actual 43/44-blob
hash, CPU/sidecar equality and unchanged save-work checks. All 84 runtime files,
the backend and executable/test fingerprint remain unchanged. This proves
the selected language persistence path; it does not establish every setting,
physical flash timing/panel wiring or a full regression pass.

The ignored closed proof is
`hle-investigation/native187-semantic-audit/closed-r5-cold-language-proof.json`,
SHA256 `400cd56d6f3a5ddb98706304984e18c8d50f8a0fe199e4603faf3aa4a8f213d0`.
Whole-run manifest SHA256:
`4fa2a9426f373878e3648de8d2fdd962130979b21b96e7f437f66c7dd026bdf2`.
Native LCD SHA256:
`1cfe71d78a4550afa9d582d392a6ffe391d38028d8c1d128c9510eaa9f126db3`.
The isolated runtime is revision `255646a`, fingerprint
`cad8b926d728e0435e99829bb70b3996e2d76c8d72c58560795e0705160257d4`,
with unchanged backend SHA256
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.
Its [native task-switch stack correction](source1-switch-stack.md) passes
the 210 distinct selected checks across 097/098. The original four test-probe
failures in 097 and failed 187R4 run remain preserved; R5 adopts none of their
saved state or modified storage. Full regression is tracked separately.

## Current language route

Native198 physically selects English in My Settings → More settings → Languages
and leaves with C. Its original setters receive `602F=1` and `6073=5`.
Continuation201 observes both real queue publications and accepted native
returns, carrying record `0116`/byte `01` and record `015A`/byte `05`.
All nine closed archives verify their CRCs, all39 blobs, CPU/sidecar and
unchanged save work. Its result remains BUDGET_EXHAUSTED2 with no errors.

At native201's final checkpoint, both requests remain in its69-record queue. The storage worker
has not reached its consume loop; completed NOR operations remain2402 and
committed sector bytes are unchanged. This is a native selection and accepted
pending write, not durable settings acceptance. The independent proof is
`hle-investigation/native201-semantic-audit/closed-pending-language-queue-proof.json`,
SHA-256 `2ba9f7b3f12320d756ee6507a47847fef30c885b142ab086506ebdf50ef81bf3`.
Its artifacts are under the ignored model directory. That checkpoint alone
does not prove persistence;225 and the separate187R5 reset above complete the
later retirement and cold-readback sequence.

## Native language writes retire in225

**CONFIRMED — native saved-reset continuation225:** both original language
requests reach the real storage worker, return storage status0 and retire
with status0. Selector `602F=1` maps to record `0116`/payload01; its storage
return and retirement occur at local opportunities3/18. Selector `6073=5`
maps to record `015A`/payload05, with returns at33/50. The diagnostic stops
after50 ordinary opportunities, status0, with no observer or finalization
errors. It does not supply a storage result, wake a task or edit a queue.

Five new NOR operations complete,18,735→18,740. Final NOR is in ARRAY mode
with no pending operation or command phase. All ten saved sector deltas
exactly match the final archive's committed sector bytes. The durable
`ot756.nv` is761,052 bytes, SHA256
`c6a33587746a135a0b1847d4ba10aa7abc52cc16f0eebb697bda1a475d504d07`.
The closed proof is
`hle-investigation/native225-semantic-audit/closed-native-language-retirement-proof.json`,
SHA256 `b94ef8c2762f52e63392b52565985aa25331bcff62a01b66bf9c9bde67df830d`.
The independent archive/CPU/NOR reread is
`hle-investigation/native225-independent-audit/closed-native-language-retirement-independent-proof.json`,
SHA256 `b55bcc8c0d2cd6abf6177f1eff8bdd61c0a2f4133aa29a9674d0656665c2f621`.
Executable/test fingerprint:
`aa12960690917d04b2835ac53a449c96d7da66cb2b64b533d93ec51b64769b48`;
native backend SHA256:
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.

Earlier continuations208/213 drain the preceding queue. In219 the worker is
READY but native higher-priority GUI/SDK work runs first; it is not waiting
for a fabricated hardware completion. Continuation222 gives that finite
native GUI work more CPU allowance and reaches the first language storage
call. Continuation225 normally loads that exact boundary. Its host observer
rereads the real packet, queue head, saved callee frame and original caller
arguments before retaining the already-observed outstanding call.

**Virtual diagnostic policy:**225 requests256 CPU instructions while the
native storage worker is current in SVC outside IRQ,10,000 otherwise. The
profile remains quantum1000/32 device ticks; no physical speed or execution
equivalence is inferred. It uses256 on46 opportunities and10,000 on4.
These are invocation allowances, not native scheduler or guest timer changes.

This establishes native write retirement. The independent187R5 cold check
above completes the later readback and English UI acceptance without adopting
a RAM/save-state archive. Full regression is tracked separately.

The separate187R4 attempt uses a new constructor with only the original225
durable file, a fresh test SIM and canonical quantum1000/32-tick defaults.
It reaches23,909 quanta/9,122,615 instruction entries/140 IRQ entries, then
FAILS at Source1 FIRST `16E3A`, SP`3C2E8`: the captured interrupted stack
does not meet the current TCB extent check. No language getter return has
been observed. Continuation230 confirms the [native task-pointer/SP transition](source1-switch-stack.md):
the current pointer names the new task while the real interrupted frame still
belongs to the old task's allocation. The correction passes its focused
instruction/archive checks; the separate187R5 attempt above then passes.
Its last healthy archive is at19,992 quanta. The failed whole-run manifest
SHA256 is `0a32b766bbba40d84fbb34fa3b88f2eb6f5829d82f31a12e67a44e90b0a6d279`.
An earlier public-CPU10000 attempt187R3 was safely host-stopped for cost;
R4 adopted none of its RAM, CPU, card state or modified storage.

The earlier proposed Zoom record below is absent from native186's actual
Display list. Language is the current persistence candidate; the original
Zoom analysis is retained as static evidence.

## Historical Zoom proposal

At this historical audit, M7 was **NOT_RUN**. A read-only audit identifies a small original display
setting suitable for a later physical-input and persistence test:
**My Settings -> Display -> Zoom**. No setting, contact, guest state, model,
profile or backing file was changed by this investigation. Full regression
remains deferred.

The ignored proof is
`hle-investigation/native-settings-route-2026-10-23/settings-route-proof.json`,
SHA-256
`511d91e12147e0bc373d5d16b31e37d0765e5eaf6d47db47a4464b7eee4cba80`.
It pins the supported external image, original code/resource spans and three
closed native checkpoints. The supplied C was used for navigation and checked
against the original instructions; it was not compiled.

## Binary and resource evidence

**CONFIRMED — binary/resource records:** the original `630A` menu field is
400 records of 16 bytes; `6306` supplies
20-byte action records. These are separate from the 50 native resource
descriptors. The original English dictionary decodes the following titles;
this is host inspection, not observation of a settings screen. The current
native Russian dictionary pointer is independently backed by tag `77`.

| Menu item | Action record | Title | Native action value |
| --- | --- | --- | --- |
| 93 | 85 | My Settings | `FFFF`, with children |
| 95 | 92 | Display | `FFFF`, with children |
| 102 | 101 | Zoom | 83 decimal (`53` hex), leaf |

The known main 12-item menu places item 93 at index 7. Its children are
`94,95,105,106,110,143`; Display's children are
`96,97,98,99,102,103,104`. These are table links, not permission to assume
every item will be visible. Native availability filtering and saved selection
must be checked before later input.

| Original half-open instruction/data span | Confirmed behavior |
| --- | --- |
| `[03DA4CBC,03DA4EDE)` | Main icon-menu initializer |
| `[03DA514C,03DA5154)` -> `[03DA437E,03DA43C6)` | Observed OK callback delegates to native submenu/leaf handling |
| `[03E105FE,03E10706)` | Traverses child/sibling links and publishes the native visible list |
| `[03E1148C,03E114F2)` | Reads the selected action's halfword at offset `10` hex |
| `[03E1159A,03E1159C)` -> `[03E1190A,03E11914)` | Action 83 calls the Zoom toggle and requests native redraw |
| `[03E11428,03E11444)`; literal `[03E11784,03E11788)` | Reads selector `6083`; chooses 1 when current value is 2, otherwise chooses 2 |
| `[03E14CF4,03E14D04)` | Native one-byte getter through `03B35E70` |
| `[03E14EAC,03E14EB8)` | Native one-byte setter through `03B36050` / `03B35F08` |

These pinned code spans lie in the inspected `[03800000,04000000)` image view,
backed by raw `[800000,1000000)`. No global mapping for other `03xxxxxx`
addresses is inferred.

**CONFIRMED — binary:** the original factory field `6083` is one byte, value 2,
at raw `80DACD`. That default does not establish the current effective stored
value. **CONFIRMED — closed native RAM:** closed
native136p20, native141p20 and fresh140p13 independently contain the same native
group-6 mapping: pointer `033CB650` -> `031615E2`, base `00E7`, next bound
`01CE`. Adding selector index `83` hex yields native record `016A` (decimal
362), namespace 0 / kind `FE`. The three relevant runtime menu rows also match
the original resource bytes. These are saved-state observations, not a setting
change or cold persistence result.

## Unexecuted physical route

Use the existing original keypad route and public press/release contacts.
Logical Down `0D` maps to UI `11`; logical Select `12` maps to UI `0D`.
Before each OK, verify the actual active menu owner, visible IDs and selected
item: first 93, then 95, then 102. Observe native `1680`/`1684` routing and
the actual callback return. Quiet opportunities alone do not prove settling.

The common OK handler requests `(5,82 decimal)` for a submenu, or calls
`03E1148C` for a leaf. Those request operands are not an assumed final GUI
identifier. Do not invoke the setting helper, set selection or supply GUI
events from the host. A practical input schedule depends on the future native
starting selection and availability filters.

Zoom avoids the separate audio/DSP work of a key-sound setting and the reload
work of a language change. Its resulting font, window and LCD behavior still
needs native observation and could reveal another endpoint limitation.

## Required durable acceptance

The native setter queues work. Its return, changed checkmark or immediate
getter value is insufficient: the original read path can overlay a pending
write before NOR programming has retired. The menu toggle also does not turn
a setter error into a visible persistence failure.

The later experiment must establish this whole sequence:

1. Physical OK reaches the original toggle. Observe `03E14EAC` with selector
   `6083`, the actual new byte and native return status.
2. Match native `03B71CD8` publication to the queue handle at `03161594`,
   record `016A` / kind `FE` and the one-byte payload. Retain actual queue and
   worker ownership; do not supply a request or constrain unused padding.
3. Follow the native worker, programming/status polls, matched queue retirement
   and committed persisted NOR change. A global completion count alone cannot
   identify this write. Require the relevant command to finish with no pending
   NOR operation and ordinary ARRAY access restored.
4. Start a separate constructor using only that persisted NOR and the same
   supported image/profile. Transfer no saved RAM, program counter or state
   archive. Observe an ordinary native `6083` read and the resulting native UI
   state after startup. Do not call a getter or force a reload from the host.

Keep the exact committed record/value join and verify unrelated backing is
preserved, without publishing phone data. SIM input for that restart is a
separate declared input. This particular6083/Zoom sequence remains unexecuted;
the language M7 result above uses the observed602F/6073 sequence instead.
