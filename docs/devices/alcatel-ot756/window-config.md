# Native startup address-field configuration

## Current general storage contract

Policy `ot756-general-address-field-storage-v2` retains eighteen known uint16
fields for ordinary callers, tasks and architectural modes. The original
BB90BC programmer selects among four entries in each of four pointer tables:

| Field | Four register addresses |
| --- | --- |
| Low limit |06004804,06004808,0600480C,06004810|
| High limit |06004814,06004818,0600481C,06004820|
| Low base |06004824,06004828,0600482C,06004830|
| High base |06004834,06004838,0600483C,06004840|

CONTROL is06004800; ENABLE is06004844. Only ENABLE has the existing **virtual
reset policy** zero. Other fields first acquire values on actual stores; reads
of unwritten fields reject. Native code performs the split-address writes,
packed control calculation and enable read/modify/write for all four selectors.
The endpoint retains full halfwords, without caller/PC/frame/sequence catalogs.
It requires the supported image, typed Board/component/library attachments and
an unfragmented own Board write lease; conflicting transactions still reject.

**CONFIRMED — native saved continuation:**099 reaches index1 with base4000 and
limit4780 after native CC6440/CD29CC allocation/setup. Native102 restores the
pre-store100 checkpoint, executes those four original stores and changes ENABLE
from1 to3. It reaches a later Source0 IRQ at71449Q. No mapping, transfer, status,
ready bit, clock, completion or interrupt is created by address-field storage.
The physical engine remains **UNKNOWN**; the diagnostic filename `pre-dma` does
not identify recovered DMA hardware. See [boot continuation](boot-progress-2026-10-23.md).

Current archives retain only machine attachment and sparse configuration;
firmware proof is a host cache. The complete previous Window-v1 configuration is
appended after the unchanged19/8 historical prefix, giving20/9 variants. Before
memory adoption, exact old/new field shapes, graph attachments, dedicated
dictionary ownership and typed values are checked. Old metadata is validated
with its retained scalar grammar on the replacement only, hydrated through
temporary admitted fields, then discarded before current validators. Established
words are retained exactly; no new reset words or guest effects are synthesized.

The first native101 load exposed missing temporary hydration fields and rejected
before guest execution. The adapter repair is replacement-local; native102
normally loads the unchanged checkpoint. The old failure remains preserved.
Focused validation totals174 distinct passing cases across three selections:
28 new native-writer/storage cases,72 state/catalog/risk cases, and74 migrated
original module cases. Reports under `artifacts/shared/ot756-port/` are
`window-storage-focused-20261023-001`,
`window-storage-state-focused-20261023-008` and
`window-storage-migration-focused-20261023-009` (JSON/XML/log).
All scoped source/fixture pins remain stable within their runs;001 retains a
concurrent global-tree change, while008/009 have unchanged global fingerprints.
001 precedes the replacement-local hydration repair;008/009 validate that final
adapter. No full suite or No-SIM/Home acceptance is implied.

## Historical v1 startup contract

The following original caller/phase restrictions describe the previous policy,
and remain only as historical evidence and old-archive scalar validation.

`WindowConfig` implements policy `ot756-native-startup-address-fields-v1`.
It records one original resource-derived control write, then the following
startup address-field quartet and enable read/modify/write. The physical block
identity, address-bound semantics, transfers, status, IRQs and clock relationship
remain **UNKNOWN**. No data movement or additional writable mapping is modeled.

Evidence uses the external raw16MiB image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All source intervals are half-open, without a container offset. The following
bounded translations have original upper-image RX backing for the supported
session; literal and pointer tables are data. They authorize no global C-label
alias. Runtime instruction state is Thumb.

| Role / C navigation | Raw file interval | Runtime interval |
| --- | --- | --- |
| Writer `sub_30BB90BC`, including literals | `[0xBB90BC,0xBB9184)` | `[0x03BB90BC,0x03BB9184)` |
| Four register-pointer tables | `[0xBBBBC0,0xBBBC00)` | `[0x03BBBBC0,0x03BBBC00)` |
| Initializer/callback around `sub_30B4D2A0` | `[0xB4D260,0xB4D328)` | `[0x03B4D260,0x03B4D328)` |
| Following initializer `sub_30B4CFDE` | `[0xB4CFDE,0xB4D026)` | `[0x03B4CFDE,0x03B4D026)` |
| Address setter `sub_30B4D1E0` | `[0xB4D1E0,0xB4D218)` | `[0x03B4D1E0,0x03B4D218)` |
| Five-record registrar `sub_30B4D41C` | `[0xB4D41C,0xB4D448)` | `[0x03B4D41C,0x03B4D448)` |
| Provider initializer `sub_30B4D460` | `[0xB4D460,0xB4D49E)` | `[0x03B4D460,0x03B4D49E)` |

Relevant original pools at raw `0xB4D1C8/0xB4D350/0xB4D500` and the platform
caller at raw `[0xB48DAC,0xB48DBC)` are also checked against the supported image.

## Native software contract

**CONFIRMED — BINARY:** the first caller obtains resource15 fields
`0x1517/0x1518/0x1519`, native bytes `01/02/00` at
`0x02FFDD54/55/56` (raw `0x7FDD54/55/56`). It stores them at descriptor
`0x0316979C` offsets `0x22/23/24`, registers the native message/callback,
and invokes the writer with flags2. Original instructions compute
`(byte22 | byte23<<3 | byte24<<6)&0x7F` and write halfword `0x11` to
`0x06004800` at `0x03BB9174`. Native code then changes descriptor state
at offset `0x33` from2to1 and returns; the endpoint supplies neither action.

**CONFIRMED — NATIVE_RUN:** original reset continuation014 stopped before
that unsupported store at PC `0x03BB9174`, LR `0x03B4D31D`, SP `0x29D4`,
CPSR `0x20000033`. Its captured helper frame contains the original copied
register tables and source/caller fields. That boundary does not establish
execution of the new store or the later address programming.

**CONFIRMED — BINARY:** the following startup call creates a native input
at `0x03169790` with address fields `0x03BEB000/0x03BFD380` and selector1.
The setter stores the pair into descriptor index0, then calls the writer with
flags1. The scoped transactions are:

| Original PC | Halfword bus transaction | Native source |
| --- | --- | --- |
| `0x03BB90F6` | `0x06004824 = 0xB000` | Full `r3=0x03BEB000`, narrowed by STRH |
| `0x03BB9100` | `0x06004834 = 0x03BE` | Shifted address high half |
| `0x03BB910A` | `0x06004804 = 0xD380` | Full `r5=0x03BFD380`, narrowed by STRH |
| `0x03BB9114` | `0x06004814 = 0x03BF` | Shifted address high half |
| `0x03BB9134` | Read `0x06004844` | Index0 original RMW only |
| `0x03BB9156` | Write `0x06004844` | `(old & 0xFFFE) + 1` |

The enable halfword starts at0 by **virtual policy**, so this supported sequence
stores1. Other configuration entries appear only on their original stores.
There is no general readback or initial ready/status value. Repeated or other
callers, indices, modes and neighboring addresses fail diagnostically.

The address pair and per-index bit support an address-window interpretation
with **STRONG INFERENCE — BINARY**. Physical engine and inclusive/exclusive
hardware edges are unproved. The current CPU mapping of
`[0x03BEB000,0x03BFD380)` is original ROM RX, backed by raw
`[0xBEB000,0xBFD380)`; these address fields do not turn it into RAM or cause a
copy. Later native mailbox request `0x027C` and native queue/callback code are
separate services, with no completion manufactured by this component.

## Guarded ownership and state

Every admitted transaction checks actual image identity and original code,
literal and pointer-table bytes, Thumb SVC, gate0, exact caller/return,
original source/base registers, width, stage and consumed descriptor fields.
The full `0x50`-byte helper frame includes `0x40` bytes of native table copies.
Control additionally bounds its caller through `SP+0x70`, with saved returns
at `SP+0x4C=0x03B4D31D` and `SP+0x6C=0x03B48DB5`, and final field pointer
`[SP+0x58]=0x02FFDD56`. Its already closed resource handle is historical
caller data; neither its value nor its unused upper half is constrained.

The following range frame begins `0x10` bytes above that retired control SP,
retaining the common platform stack lineage without rereading the old frame.
Its bounded extent ends at `SP+0x60`; saved returns at offsets
`0x4C/0x54/0x5C` are `0x03B4D211/0x03B4D01B/0x03B48DB9`.
The quartet and enable RMW retain their own complete captured frame until the
final store; full source addresses and truncated bus values are checked separately.

**CONFIRMED — BINARY:** native provider initialization publishes table
`0x031697D0` through `0x0316980C` and initializes five eight-byte records.
Registration scans those five records, writes a halfword message at offset0
and callback pointer at offset4, and publishes its token at descriptor offset
`0x2C`. The guard resolves that real token in range0..4 and requires message
`0xA8`/callback `0x03B4D261`, preserving the same token through this startup
sequence. Padding and unused records are not factory data or owned fields;
no registration, handle or callback is manufactured. The actual slot must be
observed separately during runtime validation, rather than inferred as0 from
the earlier captured stack alone.

State retains sparse backing, phase, completed stores, pending old enable value,
native token and active frame or retired bounded stack metadata. Active restore
validates captured frame/code/descriptor/provider ownership while permitting a
different current nested IRQ context. Retired validation does not reread reused
guest data. Host-only image caches are reconstructed and policy/class/owner
links validated before replacement acceptance. Reset creates a fresh sequence.
The focused checkpoint covers200 distinct passing cases:199 in the initial
batch, then its sole native-fixture failure after correcting shared-PC event
labels. Production code is unchanged; all substantive resource/store/return
assertions remain. Exact commands, counts and fingerprints are in
[historical status](status-history.md#native-window-configuration-and-first-dispatch).
The controlled fixture executes original provider and configuration call
fragments from a real reset/LCD seed, not a complete boot.

**CONFIRMED — NATIVE RUN WITH HLE:** original reset015 independently passes
all11 window boundaries and both enclosing platform returns. The actual
selected token is0, with native messageA8/callback`0x03B4D261`; no host
registration is supplied. Native task creation/direct dispatch follows, then
a protected lower-NOR fetch stops execution. Two unrelated observer width
errors are retained in [the run context](native-contexts.md#original-reset-observation-015).
No transfer/IRQ/completion behavior, complete M3, Home or settings pass follows
from this configuration endpoint. Full regressions remain deferred by the user.
