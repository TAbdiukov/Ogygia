# OT-756 native settings persistence

## Current language route

Native198 physically selects English in My Settings → More settings → Languages
and leaves with C. Its original setters receive `602F=1` and `6073=5`.
Continuation201 observes both real queue publications and accepted native
returns, carrying record `0116`/byte `01` and record `015A`/byte `05`.
All nine closed archives verify their CRCs, all39 blobs, CPU/sidecar and
unchanged save work. Its result remains BUDGET_EXHAUSTED2 with no errors.

Both requests remain in the final69-record native queue. The storage worker
has not reached its consume loop; completed NOR operations remain2402 and
committed sector bytes are unchanged. This is a native selection and accepted
pending write, not durable settings acceptance. The independent proof is
`hle-investigation/native201-semantic-audit/closed-pending-language-queue-proof.json`,
SHA-256 `2ba9f7b3f12320d756ee6507a47847fef30c885b142ab086506ebdf50ef81bf3`.
Its artifacts are under the ignored model directory. A separate NOR-only cold
restart remains required after genuine storage retirement.

The earlier proposed Zoom record below is absent from native186's actual
Display list. Language is the current persistence candidate; the original
Zoom analysis is retained as static evidence.

## Historical Zoom proposal

M7 remains **NOT_RUN**. A read-only audit identifies a small original display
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
separate declared input. Until this sequence is observed, neither cold
settings persistence nor M7 is passed.
