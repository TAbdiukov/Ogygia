# Two resource-backed fields in copied initialized data

Focused validation: **PASS,392 selected cases** for ROM-library policy
`ot756-memory-imports-owned-copied-data-v7`. Original-reset019 independently
passes the two bounded imports and their native checked/helper returns; the
whole run remains **FAIL** at a later protected instruction fetch.
Original-reset018 used the previous policy and stopped before the first copy.
Binary, controlled-fixture and natural-run coverage remain separate.

The supported external image is16,777,216 bytes, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All ranges are half-open; the image is raw with no container-relative offset.
The supplied C labels are navigation anchors, not a global address alias.

## Binary evidence and mappings

**CONFIRMED — BINARY:** the native reset copy
`[0x033C9958,0x033CEBB8)` contains initialized data as well as other contents.
Two original resource calls initialize halfword fields in at least two
four-byte records beginning at `0x033CB77E`. The copy ledger alone does not
make every byte in its range immutable instructions.

| Raw file span | Container offset | C/decompiler anchor | Runtime span | State | Backing / permissions / lifetime |
| --- | --- | --- | --- | --- | --- |
| `[0xFF731C,0xFFC57C)` | N/A | UNKNOWN | `[0x033C9958,0x033CEBB8)` | Copied initialized contents | Independent RAM / RWX mapping / reset-to-reset; original instructions initialize it |
| `[0xFF9142,0xFF914A)` | N/A | UNKNOWN | `[0x033CB77E,0x033CB786)` | At least two four-byte data records | Subrange of that independent RAM; no file alias |
| `[0x7FDBBC,0x7FDC64)` | N/A | UNKNOWN | `[0x02FFDBBC,0x02FFDC64)` | Resource record/data | Existing protected lower NOR / bus-owned ARRAY reads / image lifetime |
| `[0xFE3134,0xFE3158)` | N/A | `sub_30FE3134` | `[0x23BD8,0x23BFC)` | Thumb | Original native copy into low RAM / original code identity and remap lifetime required |
| `[0xFD67B4,0xFD6828)` | N/A | `sub_30FD67B4` | `[0x17258,0x172CC)` | Thumb/code and pool | Original native copy into low RAM / original code identity and remap lifetime required |
| `[0xC837AC,0xC83E1C)` | N/A | `sub_30C837AC` | `[0x03C837AC,0x03C83E1C)` | Thumb/code and pools | Original upper NOR / RX / image lifetime |
| `[0xC844A8,0xC8451A)` | N/A | `sub_30C844E0` within span | `[0x03C844A8,0x03C8451A)` | Thumb | Original upper NOR wrappers / RX / image lifetime |

Original initializer calls at `0x03C83A70` and `0x03C83A84` pass the following
arguments through the pointer getter and checked-copy wrapper:

| Selector | Field index | Actual source span | Destination span | Original initializer return |
| --- | --- | --- | --- | --- |
| `0x311F` | `0x1F` | `[0x02FFDC50,0x02FFDC52)` | `[0x033CB780,0x033CB782)` | `0x03C83A75` |
| `0x3120` | `0x20` | `[0x02FFDC52,0x02FFDC54)` | `[0x033CB784,0x033CB786)` | `0x03C83A89` |

Resource tag `0x31` has inline kind `0x1000`,48 fields and two-byte offsets.
Its record is `0x02FFDBBC`, data base `0x02FFDBC0`, index table `0x02FFDBC6`
and next record `0x02FFDC64`. Binary offsets `0x90/0x92/0x94` establish the
two source extents and lengths. No resource or handle is synthesized.

Original consumer `0x03C53956` selects records with `index*4` and reads their
halfword at `+2` at `0x03C53978/0x03C539A8`. Consumer `0x03C53E16` reads
the byte at `+0` at `0x03C53E26`. Their literals independently select the same
table base. This establishes scalar initialized data at the two destinations;
the table's complete index bound and functional meaning remain **UNKNOWN**.
It authorizes no neighboring byte or whole-scatter exception.

**CONFIRMED — NATIVE RUN WITH HLE, STRICT STOP:** original-reset018 reaches
the first missing copy at `PC=0x10E8E`, `LR=0x23BE5`, `SP=0x03150CE0`,
Thumb SVC `CPSR=0x33`, destination `0x033CB780`, source `0x02FFDC50`, count2.
The old guard rejects the copied-range destination. The terminal frame contains
low-halfword handle11 at `S+0x2C`, but its full word is `0x0315000B`.
The high half is unrelated preserved storage. Descriptor RAM was not captured
at that stop, and neither copy is a completed native018 transaction.

## Owned v7 contract

`copied_data.py` validates ownership only; the existing memory-import path
performs the actual two-byte copy. The exception applies only to one of the
two exact selector/destination/source/count tuples above, reached through
original checked-copy call `0x23BE0`. Other copied ranges and the current
stack exclusion remain protected.

The existing exact-image, original/copy identity, remap lifetime, Thumb/SVC,
target-register and decoded BL guards remain mandatory. Original identities
also cover the initializer and its pools, pointer/open/close wrappers,
resource initializer and native descriptor routines. An unfinished
architectural MMIO transaction rejects before field reads.

For import SP `S`, the consumed caller extent `[S,S+0x30)` must be ordinary
writable RAM, separate from copied backing and resource-controller/descriptor
storage `[0x03163590,0x03163988)`. Its bound does not assert that every caller's
entire stack ABI has been recovered. Guards bind:

- Current `r4=destination`, `r5=0`, `r6=2`, `r7=selector`.
- `[S]=selector`, `[S+4]=0x03C84519`, `[S+8]=source`, `[S+0xC]=0`.
- `[S+0x10]=0x033CB77E`, `[S+0x1C]` is the matching initializer return,
  and `[S+0x20]=destination` is its fifth argument.
- Only `u16[S+0x2C]` selects a descriptor. Saved words at `S+0x14/S+0x18`
  and the handle word's high half remain opaque.

The native resource initialization byte must be1. Handle values are dynamic
indices below50, with **20-byte** descriptor stride at `0x031635A0`.
The live descriptor must have tag `0x31` at `+0`, data base at `+4`, index-table
pointer at `+8`, positive reference-count **byte at `+0x10`**, and zero
wide-index flag **byte at `+0x11`**. The tag is a halfword, not the reference
count. Unconsumed padding and auxiliary fields are not constrained.

The source pointer and two-byte length are derived from the exact image's
field index. Existing NOR guards still require the same live `NorFlash`,
immutable supported-image baseline, bounded extent, idle ARRAY mode, no
command phase or pending operation, and no foreign transaction. Payload bytes
come through the NOR device using the existing virtual byte-read policy;
the missing library's physical access width is **UNKNOWN**.

Destination contents may already differ from their reset initialization.
Neither equality with source/reset bytes nor a fixed handle index authorizes
the copy. Normal `apply` revalidates all live guards before copying two bytes,
accounts those bytes and returns the existing virtual status0 ABI. Native
pointer lookup, open/close/reference ownership, checked return and application
logic remain instructions. No host handle, reference count, getter result,
factory data or flag is installed.

## State and validation limits

V7 participates in existing ROM-library policy identity, so older-policy
archives are incompatible. The fields remain ordinary mutable saved RAM.
There is no new pending lease or history schema: completed positive-copy
history does not reread a retired frame or require a resource to stay open
after its native close. Reset lets the original scatter copy initialize the
backing again. Flash protection and persistence extents are unchanged.

The focused command, with all three external firmware variables configured, was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_copied_data.py tests/test_ot756_rom_library.py tests/test_ot756_hash_tail.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_machine.py tests/test_ot756_machine_selection.py --junitxml=artifacts/shared/ot756-port/copied-data-v7-focused-001.xml -q
```

Result: **392 passed, zero failed, zero skipped**,204.83 seconds, unchanged
executable/test fingerprint
`dff3431502ba4c9dae1f9cb0304d16b860ab4af8d2ef37bee7e4e1c362e14b6c`.
The file totals are59 copied-data,197 existing memory-import,70 hash-tail,
20 lifecycle,36 machine and10 model-selection cases. This is a focused
component/integration selection, not a full regression or an old-device boot
run. The previously recorded407-case checkpoint is not added to this total.

**CONFIRMED — CONTROLLED ORIGINAL-INSTRUCTION FIXTURE WITH RESET SEED:**
the native fixture reaches a real reset/heap publication boundary, then enters
three explicit original fragments: resource31 open, both pointer/get/copy
calls, and close. The actual native handle and reference count are used;
neither is manufactured. It verifies both checked-copy returns, four total
copied bytes, unchanged NOR apart from elapsed ticks, native reference release
and retired-history save/load after frame reuse. These fragment entries are
not a whole initializer, task, reset-to-copy or Home proof.

Synthetic guard cases separately cover mutated initial data, both destinations,
dynamic descriptor indices and refcounts, opaque saved bytes, NOR/status/phase/
pending ownership, prepare/apply revalidation and incompatible-policy rejection.
Fixture results do not retroactively capture native018's descriptor or complete
its stopped copy. The separate original-reset019 result follows below.

## Original-reset019 component result

**CONFIRMED — NATIVE RUN WITH HLE:**019 on the same frozen fingerprint records
two candidates, two actual HLE completions, two checked-wrapper POP returns and
two helper POP/initializer continuations, with zero observer errors. Native
handle11 selects descriptor0316367C with tag31, refcount1, narrow index flag0
and the original data/index bases. The current frame and descriptor are observed
for each import; neither is reconstructed by the observer. NOR is idle ARRAY
with no phase/pending operation at both candidates.

All unrelated CPU registers and the complete consumed frame are preserved by
the import, apart from its existing virtual status0/return ABI. The descriptor
and neighboring table bytes remain unchanged. In this run the destination fields
already equal source values, so table equality alone cannot prove a write. The
bounded path accounts four copied bytes and then executes the original checked
and helper POPs; independent changed-data fixtures establish actual copy behavior.

All606 detailed events fit below the1024-event limit. Native progress includes
34 initialized contexts,65 queue entries and33 creator returns. Seven native
switch/restore/trampoline paths load saved entries, but only six entries and
their next instructions execute. The seventh pointer02EEF535 reaches a strict
protected fetch at02EEF534 before execution: LR03B80EF3, SP03156350,
CPSR20000033, width2, backing raw6EF534. Whole019 is **FAIL**, exit1, after
21,808 returned quanta /21,808,000 requested instructions /8,419,433 entries.
There is no natural IRQ, task wake/resumption or generated-RAM execution.

NOR has no completed/pending operation or saved delta, and the native logo is
unchanged. Native Home, menus, game execution and durable settings receive no
additional acceptance. The two-field component pass is not whole initializer,
complete M3 or boot acceptance. Full regressions remain deferred by the user;
current packaging is NOT_RUN. [Status](OT756_STATUS.md) and
[native contexts](native-contexts.md#original-reset-observation-019) retain the
exact current blocker and the historical018 failure.
