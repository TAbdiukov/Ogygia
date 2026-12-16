# OT-756 memory-import HLE

## Current general ABI

Policy `ot756-memory-imports-general-abi-v11` makes the three understood memory
imports available in ordinary valid contexts. This is the default when
`rom_library_hle=true`. Application names, task IDs, original caller lists,
allocator metadata, hash state and fixed stack frames do not authorize a
memory operation. The shared policy overview is [HLE availability](hle-availability.md).
Unknown imports still stop; this does not map executable code at `0x0400xxxx`.

| Known imported Thumb pointer | Original copied BX | Virtual operation |
| --- | --- | --- |
| `0x0400E769` | `0x10E8E` | Copy `r2` bytes from `r1` to `r0`, snapshotting overlapping source content. |
| `0x0400EC11` | `0x10E9A` | Fill `r2` bytes at `r0` with the low eight bits of the full `r1` register. |
| `0x0400ECE1` | `0x10EA6` | Move `2*r2` bytes from `r1` to `r0`, snapshotting overlapping source content; positive extents require even pointers. |

All three return virtual status `r0=0` through LR and preserve the remaining
registers, mode, flags and banked state. Low-byte fill, generic byte-copy overlap
and this clobber convention are explicit virtual ABI choices; the absent import
bodies do not establish their physical implementation. Zero length performs no
source/destination read, write or cache operation, including for unused sentinel
pointers. Counts and multiplication must still fit the 32-bit extent.

Admission retains the supported external image and initialized copied veneer,
exact operation target/canonical bridge bytes, architectural Thumb execution in
any valid CPU mode, executable aligned Thumb or ARM return, and an aligned
ordinary downward stack top. SP may be the exclusive RAM end when SP-4 is
backed; the leaf uses LR and can operate on an ordinary buffer beginning at SP.
Return-minus-four remains a journal diagnostic, not a caller or BL proof.

Positive destinations require bounded writable ordinary RAM. Sources require
bounded readable RAM/ROM, or the existing owned idle ARRAY NOR read endpoint.
With the [larger Java heap](memory.md#optional-larger-java-heap) enabled, these
data operands may also lie wholly inside the cached JBlend arena. Stack,
return-address and specialized native pool checks keep their original bounds.
The one understood MMIO source is move16 with source `0x0600F804` and count1,
through the [typed property input](property-word.md). Preparation binds its
uint16 value without a bus read. Apply re-proves the packet, performs exactly
one original-width Board read, checks that value and then writes the destination.
Other MMIO, extent wrap, copied instruction/vector destinations, modified live import
code, foreign pending work and active device/NOR transactions remain rejected.
Copied initialized data is ordinary mutable data, not an executable-code
blacklist. Preparation is re-proved before any completion effect. NOR reads use
committed ARRAY bytes and do not issue commands, acknowledge status or advance
time. No unknown hardware reply or application result is supplied.

The component and journal field shapes are unchanged. V11 validates generic
scalar records without reopening retired callers, frames or allocator metadata;
only explicitly declared old configuration identities may restore under the
shared compatibility adapter. The previous complete v10/property-v1 identity
is appended after the unchanged historical prefix; mixed pairs reject.

The restored `_table_allocation` helper proves existing native pool leases for
three specialized NOR consumers. Generic memory imports do not require it.
It checks pool geometry, descriptors, counters, live headers/tags and ownership
without reading allocation payloads or expired frames. See the
[2026-10-23 continuation and focused validation](boot-progress-2026-10-23.md).

`rom-general-abi-focused-20261021-001` ran 276 checks: **273 passed, three
failed, zero errors/skips** (43 new general-ABI cases, 195 core and 38 bridge
cases). Each failure was an obsolete diagnostic regex: the retained bus-write
negative was rejected by the new earlier transaction guard. The report is
`artifacts/shared/ot756-port/rom-general-abi-focused-20261021-001.json`, SHA-256
`cfe76c8dbb2dae41e235dbc384abaf4620819e513b6b4861902e2f6056df5080`.
Its global tree fingerprint changed during parallel work; all four selected
ROM source/test hashes remained identical, recorded in the companion owned-hash
audit (SHA-256 `4d3a5cd604705c37930311ae6dba3750b05d4ecae344ed6e3e89fb4db1d44536`).
`rom-general-abi-migration-20261021-002` then passed **256/0/0/0** in
108.44 console / 109.379204 host seconds: the three repaired core negatives and
253 ancillary checks. Original native/archive positives remain; obsolete
application-whitelist negatives now assert the general operation, while real
memory/transaction guards and malformed service-state checks still reject.
Two long natural-reset seed cases were explicitly deselected, not skipped or
claimed passed. Report SHA-256:
`4ebfbbab72f2b0b2ef7b0c45f4b360f1a50dea8264868c2c41ef7f6190719f36`.
The global tree again changed during parallel work; the ROM component and all
11 owned test modules remained identical throughout that selection (companion
audit SHA-256 `108f36d8e60720e458f389698c567c3e5eecb7f90a8bbde48ca1cbdd0f618e1c`).
The two selections provide 529 distinct passing checks after those diagnostic
repairs, not one full regression. These are controlled ABI/native-fragment
checks, not No-SIM, SIM insertion or Home evidence.

## Historical policies and binary evidence

The following sections preserve earlier caller-scoped contracts, failed/accepted
native boundaries and validation reports. Their caller, allocation and zero-route
restrictions are superseded by v11 above; their original instruction and archive
observations remain historical evidence.


The supported external raw image is 16,777,216 bytes, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Its original code deliberately imports fixed-address functions whose backing
remains **UNKNOWN**; see the [mapping audit](mapping-blocker.md). No executable
`0x0400` mapping, recovered library instructions or replacement firmware is
installed. This model-owned HLE supplies three bounded memory contracts inferred
from original callers. Missing imported instructions do not execute.

The earlier v8 implementation used policy
`ot756-memory-imports-owned-directory-prefix-v8`. Its caller and application
restrictions below describe historical evidence, not the current v10 admission
contract.

### Contracts and binary anchors

All three contracts below are **STRONG INFERENCE — BINARY**, supported by
independent original callers and their result consumption. Their implementation
is **virtual policy**, not recovered physical ROM behavior. Target addresses
below are instruction addresses; original Thumb pointers have bit zero set.

| Imported Thumb target | Copied entry / raw source | Implemented contract |
| --- | --- | --- |
| `0x0400E768` | `0x10E8C` / `0xFD03E8` | Copy `r2` bytes from `r1` to `r0`; return status zero. Only two guarded native table callers admit byte overlap. |
| `0x0400EC10` | `0x10E98` / `0xFD03F4` | Fill `r2` bytes at `r0` with byte `r1`; return status zero. Values above `0xFF` are rejected. |
| `0x0400ECE0` | `0x10EA4` / `0xFD0400` | Move **`2*r2` bytes** from `r1` to `r0`, preserving overlapping source content; return status zero. Source and destination must be halfword aligned. |

**CONFIRMED — BINARY:** native scatterload copies raw
`[0xFD03E8,0xFD0424)` to `[0x10E8C,0x10EC8)`. The high bridges at
`0x03AEEF40`, `0x03AEEF50` and `0x03B1B1C8` lead respectively to these
copied Thumb entries. Their corresponding ARM imports at `0x0400E770`,
`0x0400EC18` and `0x0400ECE8` remain unsupported; adjacent pointers do not
establish equivalent ARM bodies.

The following independent instruction relationships establish the contracts:

- Byte-copy callers at raw `0xFCD7CA` and `0xFCE2FC` pass twice/four times
  the pixel width and advance row pointers by twice/four times their stride.
- Halfword-copy caller `0x03B2C856` passes pixel width while advancing row
  pointers by twice their stride. Record deletion at `0x03C23A22` and insertion
  at `0x03C23CF4` require overlap in opposite directions. Treating `r2` as bytes
  would truncate those moves.
- Original copied wrappers at raw `0xFE3134`, `0xFE3158` and `0xFE317C`
  compare returned `r0` with zero and report nonzero status. Independent callers
  at `0x03B296D6`, `0x03B7EB04` and `0x03B7EB46` consume the same convention.
  Returning a nonzero destination would take error paths.
- Original fill callers supply zero, `7`, `0x80` and `0xFF`, including raw
  `0xCD8EF2`, `0xAEE13C` and `0xC474E6`. No instruction evidence authorizes
  truncating higher argument bits or inventing failure codes.

The C loses these import arguments; it serves as navigation only. Bounded
instruction spans, hashes and source-line anchors remain in ignored
`artifacts/devices/alcatel-ot756/hle-investigation/contracts.md` and
`validated-callers.json`, rather than copied source excerpts in this guide.

### Execution guards and limits

The assist intercepts only the three original copied Thumb `BX` instructions
at `0x10E8E`, `0x10E9A` and `0x10EA6`, after their native literal loads.
Before mutation it verifies exact image identity, completed virtual remap,
Thumb SVC state, instruction width, target register, the full copied veneer/pool
and the corresponding original high bridge. The original Thumb `BL` immediately
before LR must decode to that bridge or the corresponding copied entry; its
bytes must match their hash-checked original or individual copied backing.
Aligned SP must have bounded ordinary writable RAM backing.

The complete destination must lie in ordinary writable RAM. Every native copied
span and the word at active SP are excluded from destination writes. Sources
must be bounded ordinary RAM, verified upper ROM or the separately guarded
idle NOR ARRAY source below. MMIO, NOR command/status traffic and other
apertures are excluded. Address/count wrapping, unsupported
alignment, modified veneers and foreign callers fail diagnostically. A genuine
halfword-copy caller at `0x03B5FBFE` uses source `0x0600F804`; that requires a
separately established device contract and cannot bypass the bus through HLE.

All guards are checked before mutation and checked again at completion. Copy
operations snapshot the source before writing, preserving halfword overlap and
the two individually guarded native table shifts described below;
executable RAM writes use the shared translation-invalidation facility.
Returning zero while preserving other registers, flags and banked state is
conservative **virtual policy**. Physical scratch-register changes, flag effects,
failure statuses and timing remain **UNKNOWN**. Zero-count calls are rejected
except for the three individually guarded native table routes described below.
No clock calibration, IRQ-gate
effect or scheduler operation is attributed to these imports.

The image proof is cached only for the canonical immutable raw `FirmwareImage`.
After its full SHA-256 check, the helper pins the image and original `data`/
`file_data` byte objects. Every later call verifies those identities; replacing
the owner or either backing, even with byte-identical data, fails. Mutable,
subclass and test-image objects still hash their actual raw bytes for each
preparation/completion. The first NOR source also verifies its immutable
baseline against the image and pins that baseline and owner. Live NOR mode,
phase, pending work, device transaction and image-identity fields are checked
on every use; committed deltas are still read through the live NOR endpoint.
Code identity, CPU context, extents and allocation metadata are never cached.

This cache contains host verification references only, in the excluded
`firmware` field. Save states omit it; restoration and reset rebuild the proof
lazily. It changes neither guest operations nor virtual time nor the serialized
guest format, so the memory-service policy remains v4. The cached implementation
passes **197 focused tests**, including all previous 176 cases and 21 cache cases;
the whole native table fixture also passes on that cached tree. The larger
original-reset run's observed-state prefix comparison is recorded in [status](OT756_STATUS.md).

### Observed continuation and remaining imports

The first policy admitted only ordinary RAM and original upper-ROM copy
sources. After native LCD initialization, copied caller `0x13AAA` (raw
`0xFD3006`) calls the same original copy veneer with source `0x0281FFF8`,
length 8, and destination `0x29A4`. Its original Thumb BL returns to `0x13AAF`.
This new source route is **CONFIRMED — BINARY / NATIVE_RUN under virtual board
and HLE policies**; the absent helper's physical read widths remain **UNKNOWN**.

The revised policy permits a bounded source in the existing lower NOR bank
only when the captured `NorFlash` object is exactly the machine's owned flash,
with the supported image/baseline, idle ARRAY mode, no command phase/owner,
no pending operation (including suspended erase), and no unfinished bus write.
Completion rechecks these conditions before any destination write. Every byte
comes through `NorFlash.read(address, 1)`, including committed deltas; raw mapped
MMIO bytes are never substituted. Width 1 is **virtual source-read policy**,
not a claim about unavailable imported instructions. The helper issues no NOR
write, time advance, status acknowledgement or persistence operation.

The captured NOR reference participates in state ownership validation. A status,
busy, suspended, foreign or changed-before-completion source fails atomically.
The source bank ends at `0x03000000`; that exclusive end is independently valid
main RAM and must follow the ordinary RAM path rather than be misclassified
as a NOR boundary failure. Evidence and focused guard results remain ignored
under `hle-investigation/nor-array-source/`.

**CONFIRMED — BINARY / NATIVE_RUN under virtual board and HLE policies:**
the subsequent original-reset continuation reaches byte-copy caller
`0x03B729F6`, returning to `0x03B729FA`, with `r2=0` and the absent old-table
sentinel `r1=0xFFFFFFFF`. Original routine `[0x03B72978,0x03B72B18)` loads the
copy length as four times its native record count, source from the old-table
pointer, and destination from its allocation result at `[SP+4]`. It issues the
copy unconditionally, then skips freeing the sentinel and publishes the new
pointer itself. This caller does not consume the helper's return value.

The initial v3 policy admitted only that sentinel route. Policy v4 also covers
the same original routine's insertion-suffix call at `0x03B72A38` and
deletion-suffix call at `0x03B72A8A`. Both target the identical byte-copy bridge.
It still rejects unrelated zero-count calls and unproved byte-overlap callers.

**CONFIRMED — BINARY:** for native count `N` at owner record `+0x4`, an insertion
at index `i` copies `4*(N-i)` bytes from the selected cursor to cursor `+0x4`.
A deletion copies `4*(N-i-1)` bytes from cursor `+0x4` to the selected cursor.
Appending or deleting the last entry therefore issues a zero-byte copy.
When either suffix contains at least two entries, these are real overlapping
ranges in opposite directions. Preserving the original suffix is a
**STRONG INFERENCE — BINARY** from those native callers. The unavailable export's
name, body and overlap behavior for other callers remain **UNKNOWN**.

Before any of these exceptions, the assist verifies the complete original
routine, aligned bounded owner record, complete `0x28`-byte active frame and
operation argument at `[SP+0x24]`. It checks the exact source/destination/count
and retained cursor/key relationships. Insertion's `[SP+0x4]` is either the
native allocation output after growth or the original key argument when an
existing allocation has enough capacity. `[SP+0x8]` remains the native old-capacity
scratch, which can differ from the replacement allocation's capacity.
The deletion cursor's original `r3` is overwritten by the copied import veneer;
the HLE guard derives that cursor from the source/destination and owner record.

The no-op performs no payload write, zero-length read, device transaction or
cache invalidation. It reads only bounded code and ownership metadata; a
zero argument may coincide with an allocation's shared trailer, which is still
checked as metadata. Positive table overlaps snapshot the validated source
before a bounded write. Native allocation, free, sorting, pointer publication,
entry fields and count updates execute as original instructions. Status zero
and register/flag preservation remain **virtual policy**. These callers overwrite
the return value before using it, so their immediate path does not distinguish
synthetic status zero from one; other independent callers establish zero success.

### Native allocator ownership for table-copy exceptions

**CONFIRMED — BINARY:** original query `0x03B7CE88` and initializer
`0x03B7CFE8` establish a four-byte block header, shared following header, and
20-byte class descriptor with capacity at `+0x8` and profile owner at `+0x10`.
The immutable profile at `0x03B83F1C` describes 28 classes, metadata base
`0x03002324`, total extent `0x12CB84`, capacities at `0x03B83E90`, and block
counts at `0x03B83F00`. The total pool extent is **1,231,748 bytes**
(`0x12CB84`, about 1,202.879 KiB), including allocator metadata. Native
initialization computes pool end `0x0312EEA8`. The
[memory-size reference](memory.md#buffer-pool-and-heap-sizes) distinguishes
this pool from its 512 KiB Java launch-buffer slot and the managed JVM heap.
Class descriptors precede the blocks; each slot occupies `capacity+0x4` bytes.
The payload's trailer at `payload+capacity` is the next block/class header,
or terminal header with class index 28. Its allocation bit belongs to that
following block and is checked independently.

These new ownership guards use the same hash-checked raw image and explicit
scatter mapping as the [reset evidence](reset-evidence.md). There is no container
offset or physical alias inferred from the C label. All ends below are exclusive.

| Raw file interval | Container | Supplied C label | Runtime interval | State | Backing / permissions | Lifetime |
| --- | --- | --- | --- | --- | --- | --- |
| `[0xFDAA44,0xFDAAE8)` | None | `sub_30FDAA44` | `[0x1B4E8,0x1B58C)` | Thumb | Native copied RAM, `rwx` | Native `0xD0C8 ← raw 0xFCC624` copy; active remap and current bytes required |
| `[0xFDAAFC,0xFDAB94)` | None | `sub_30FDAAFC` | `[0x1B5A0,0x1B638)` | Thumb | Native copied RAM, `rwx` | Same individual native copy; active remap and current bytes required |
| `[0xB7CE88,0xB7CEE0)` | None | `sub_30B7CE88` | `[0x03B7CE88,0x03B7CEE0)` | Thumb | Original upper ROM, `rx` | Supported image mapping |
| `[0xB7CFE8,0xB7D0D0)` | None | `sub_30B7CFE8` | `[0x03B7CFE8,0x03B7D0D0)` | Thumb | Original upper ROM, `rx` | Supported image mapping |
| `[0xB83E90,0xB83F4C)` | None | Data; no function label | `[0x03B83E90,0x03B83F4C)` | Data | Original class arrays/profile/list, `rx` backing | Supported image mapping |

The guarded code spans include their bounded literals. Header, descriptor and
table contents remain mutable native RAM and are validated separately; static
code identity does not stand in for live allocation ownership.

The copied native allocator at `0x1B4E8` sets header bit zero at `0x1B580`;
the copied free routine at `0x1B5A0` clears it at `0x1B5D4`. The query's masked
`0x3BAA` XOR tag alone would accept free blocks, so the HLE ownership guard
also requires the current allocation bit. It derives an exact slot from the
hash-checked external profile and verifies live pool bounds, class-table pointer,
descriptor capacity/profile/count fields, header class/tag, and shared trailer.
This validates existing native objects; it creates no handle, allocation or
factory record. The full allocated payload must exclude the owner record,
complete active frame and live copied code, including unused allocation capacity.

The first observed replacement table, `0x030025D0`, is class index 0, slot
index 6, with capacity 16. A new object cannot pass merely because
an arbitrary stack word claims that size. Ownership is checked again at
completion; freeing or redirecting the allocation after preparation fails
before a payload write. Zero and overlap history records are limited to their
exact caller/direction shapes. Later native owner/count changes do not rewrite
historical events; state identity changes with policy v4.

Pool initialization and the file service's heap handle are separate native
boundaries. Original `0x03B354AA` calls `0x03B7CEF4` at `0x03B354F0` with output
`0x031615B0`. That wrapper requests the heap object through native selector 1
and publishes its returned pointer at `0x03B7CF18`. The earlier LCD frame can
therefore precede file-service handle publication; initialized pool descriptors
alone do not establish that the whole table API is ready to call.

The focused memory-import file passed **176 tests** with the supported external
image configured. Cases cover both overlap directions, all three zero routes,
growth across capacity classes, exact-capacity one-past arguments, unchanged
payload/trailer on no-op, forged/free/redirected ownership, active-frame/owner
exclusions, completion revalidation, and saved historical events after native
owner changes. These controlled import fixtures construct allocator metadata;
they do not establish native allocator initialization, whole-function execution,
scheduler dispatch or boot. The exact command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_rom_library.py --junitxml=artifacts/devices/alcatel-ot756/hle-investigation/zero-copy-table-routes/focused.xml
```

Bounded original instruction/profile evidence and focused results remain ignored
under `hle-investigation/zero-copy-table-routes/`. No full suite was run.

**CONFIRMED — CONTROLLED NATIVE ROUTINE FIXTURE WITH HLE:** the separate
`tests/test_ot756_table_native.py` case passed in 32.78 seconds. It observes
original reset, LCD initialization, native publication of the heap profile and
the first natural table entry before installing controlled arguments and an
isolated stack. Native instructions then allocate, append, shift overlapping
suffixes in both directions, grow to a larger class, publish pointers/counts,
free the old allocation and clear/free the final table. It also exercises a
full-capacity append whose zero-copy argument equals the shared trailer.
No pool descriptor, allocation header or heap API pointer is manufactured.

```powershell
.\.venv\Scripts\python.exe -m pytest -s -p no:faulthandler tests/test_ot756_table_native.py --junitxml=artifacts/devices/alcatel-ot756/hle-investigation/zero-copy-table-routes/native-fixture/verified.xml
```

The fixture's record, arguments, stack and return sentinel are synthetic;
manual routine entry does not establish native boot completion, dispatch or
Home. All NOR data/command/lock/commit fields remain unchanged while virtual
device time advances normally. Earlier fixture attempts used the LCD boundary
before heap publication, then incorrectly required idle NOR time not to advance;
both setup corrections and failed results are preserved in the ignored report.
Neither required a production change. JUnit copies are retained under
`artifacts/shared/ot756-port/tablecopy-focused.xml` and
`artifacts/shared/ot756-port/tablecopy-native-fixture.xml`.

**CONFIRMED — CONTROLLED NATIVE_RUN UNDER HLE:** first-fill probes returning
zero, one or the destination produced the same checked RAM and subsequent
original path, ending at the next unauthorized call. That first caller ignores
the result; this experiment alone cannot select its ABI. The independent
zero-status consumers above justify the implemented return policy.

The first enabled original-reset continuation, `hle-first-resume`, completed
eight HLE fills totaling 328 bytes and reached a new strict stop: halfword store
`0x10` to `0x06000010` at Thumb SVC PC `0x03BB904A`. This confirms progress
through original surrounding code **under the stated HLE policy**. It does not
execute absent target instructions or establish native task dispatch, Home,
LCD output or a later milestone. Run results and subsequent blockers belong in
[status](OT756_STATUS.md).

**STRONG INFERENCE — BINARY:** 68 other systematic imports group into 20
GIF-derived and 48 JPEG-derived decoder/utility APIs. Caller analysis supports
27 individual contract candidates; 41 remain **UNKNOWN**. JPEG construction
passes version `62` and structure size `460`; GIF construction supplies original
memory/file read callbacks and returns an object whose dimensions, palettes and
source ownership are consumed by native instructions. Naming comparisons with
the [GIF API](https://giflib.sourceforge.net/gif_lib.html) and
[JPEG utilities](https://raw.githubusercontent.com/libjpeg-turbo/libjpeg-turbo/1.5.3/jutils.c)
do not identify the absent firmware implementation or version.

The separate [GIF service](gif-library.md) now implements ten understood GIF
imports with native callback/allocation execution. JPEG and the other ten GIF
imports remain unavailable. These are not implemented by this memory policy. A boolean ready
or success response cannot supply actual parsed tables, decoded rows, native
allocations, callback completion or cleanup. Any later endpoint needs its own
bounded contract, guards and execution evidence; no whole-library success
fallback is authorized by these findings.

### Initial eight-byte pair-table copy

Policy `ot756-memory-imports-thumb-status-nor-array-pairtable-v5` additionally
owns the initial zero-length byte-copy call at `0x03B74CD8`, returning to
`0x03B74CDC`. This is a separate eight-byte pair table; the preceding four-byte
table's guards and overlap policies remain unchanged. Previous policy states
are incompatible with this extended ABI identity.

**CONFIRMED — BINARY:** original `sub_30B74C98` has a `0x18`-byte frame and
appends two words to the table owned by global `0x0315FB50`, with a 32-bit count
at owner offset `0x68`. On initial allocation it requests `0x50` bytes, then
calls byte copy with old pointer0 and count0. The allocator writes its new
pointer into `SP+0`; `SP+4` retains old capacity0. The decompiled C's apparent
assignment from incoming argument `a3` is misleading: its pushed slot has been
overwritten by the actual native allocation output.

The native heap API is published at owner offset `0x8` by the original
`0x03B2F8D0` call to `0x03B7CF20` / `0x03B7CEF4`. The guard requires its
actual `0x03B83F1C` profile and the existing live native allocation validator.
Only the observed first fitting class, index7 with capacity `0x54` (84 bytes),
is supported for this initial copy. A possible larger-class fallback remains
unproved and stops diagnostically. The supported image's request size and
geometry establish this restriction; it is not an inherited board constant.

The full pair routine and literal pool `[0x03B74C98, 0x03B74D0C)` correspond to
raw `[0xB74C98, 0xB74D0C)`. The complete common caller
`[0x03B2F8A4, 0x03B2FFC6)` and relevant trailing literal pool are independently
guarded. Its two original calls are `0x03B2FC5A` and `0x03B2FE54`, with saved
Thumb return pointers `0x03B2FC5F` and `0x03B2FE59`. These are explicit original
upper-ROM ranges, with no container offset, RX backing and supported-image
mapping lifetime. The checked allocation wrapper `[0x1B58C, 0x1B5A0)` is native
scatter RAM backed by raw `[0xFDAAE8, 0xFDAAFC)`, valid only while that copied
code retains byte identity.

The common caller's `0x68`-byte frame and callee's `0x18` bytes are bounded as
a complete `0x80`-byte interval. The fixed `0x6C`-byte owner, full frames and
copied executable ranges cannot overlap the new allocation, including unused
capacity. The guard requires empty owner pointer/count, old capacity0, matching
stack allocation output and the appropriate saved native caller. It also
checks the native input pair against preserved `r5/r6`: the first caller uses
the source record at `u32(owner+0xC)+r7+0x8`; the second uses
`u32(SP+0x58)+u32(SP+0x8)+0x8`. Their native index strides are respectively
`0x5C` and `0x4C`. These ownership reads cannot overlap the allocation, owner,
frames or copied code. They are distinct from reading the zero-length null
source or destination, which the no-op never accesses.

**CONFIRMED — BINARY:** the first original instruction after the import loads
the old pointer into `r0`, discarding the import status. Native code then
optionally frees the old buffer, publishes the new pointer at `0x03B74CE8`,
writes the pair at `0x03B74CF0` and `0x03B74CFA`, and publishes the incremented
count at `0x03B74D00`. None of these actions is performed by the host.

**CONFIRMED — NATIVE RUN WITH HLE:** original-reset observation005 reaches
this new guard with `r0=0x03008948`, `r1=r2=0`, LR `0x03B74CDD`, SP
`0x29C4`, CPSR `0x40000033` and owner register `r4=0x0315FB50`. That tree
stops diagnostically before completing the unsupported zero call; it does not
establish a passed pair allocation, task dispatch or Home. The destination's
class7/slot23 placement follows the immutable native profile; the saved005
summary alone does not include its live header/descriptor bytes.

Bounded instructions, raw/runtime mappings, C corrections, run005 context and
later focused/controlled-native results are retained under ignored
`hle-investigation/zero-pair-table-routes/`. No general null-source copy,
pair-table overlap or scheduler service is authorized by this contract.

Focused verification passed **230 tests, no skips, in201.19s** on unchanged
executable/test fingerprint
`bc86c2fa95330ac60deeae045f1ce0768aaab937d7ff8caf0d4b7cb7784cf34d`,
frozen before collection. This comprises33 new pair-table cases and197 existing
memory-import cases, including the earlier four-byte zero/overlap, NOR ownership
and cache guards. Canonical logs, XML and the exact command/hash manifest are
under `artifacts/shared/ot756-port/pair-table-v5-*`.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_pair_table.py tests/test_ot756_rom_library.py -q
```

**CONFIRMED — CONTROLLED NATIVE ROUTINE FIXTURE WITH HLE:** one case
(`111.906s`) passively follows original reset through actual publication of this
pair-table provider to its first natural routine entry. It then lets that
original call complete, checking the zero-copy return, native allocation,
pointer/count publication and both native word stores. Ten subsequent manual
entries append the same original input pair and exercise native growth,
80-byte copying and old-buffer retirement. Native free and original
initialization-store fragments then release the isolated fixture's allocation;
class usage counters return to their starting values. No allocator metadata or
provider/global pointer is manufactured for this native case. Those final
fragments are not an identified whole shutdown/clear API. The controlled entries
establish neither complete boot, scheduler dispatch, Home nor persistence.

### Native hash finalizer's zero-byte tail

Policy `ot756-memory-imports-thumb-status-nor-array-pairtable-sha-tail-v6`
adds one owned zero-byte call at `0x03CEEA9A`, returning to `0x03CEEA9E`.
`hash_tail.py` validates its native frame, metadata allocations, context and
preceding imports. It performs no hash, digest, allocation, transformation,
message or output replacement. The missing byte-copy import alone completes
with zero bytes read or written and the existing virtual status-zero ABI.
Older policy states are incompatible.

**CONFIRMED — BINARY:** original update `sub_30CEEA32` always calls byte copy
for its remaining tail. Original finalizer `sub_30CEEAA0` encodes the original
64-bit bit count, pads to buffer position56, then updates eight length bytes.
That fills and compresses a 64-byte block, leaving a zero-byte tail. The five
initial words, compression rounds, length encoding and padding establish the
SHA-1 algorithm; those instructions continue to execute natively.

**CONFIRMED — NATIVE RUN WITH HLE:** original-reset observation017 reached
copied import `0x10E8E`, LR `0x03CEEA9F`, Thumb SVC CPSR `0x33`, with import
SP `S=0x0314E198`, destination `S+0x9C`, source `S+0x20`, count zero,
`r4=r6=8`, context `r5=S+0x80` and input `r7=S+0x18`. Its two immediately
preceding imported copies were eight bytes from the length buffer into the
context, followed by the compressor's 64-byte local copy. The original full
`0x1608`-byte overlay copy had already returned with matching source/destination
hashes. Observation017 stopped at this unsupported zero import, with no completed
transform or later generated-code execution. A zero import here is an inherent
native finalization tail, not evidence of missing initialization.

A separate controlled original-loader fixture captured the full `0x160` bytes
at its corresponding SP after the same strict stop. This validates the outer
frame schema; it is not additional boot coverage. The update's saved return is
`[S+0x14]=0x03CEEAF3`; the finalizer's is
`[S+0x2C]=0x03CD755B`; the material routine and loader returns are
`[S+0xFC]=0x03CD7615` and `[S+0x15C]=0x03B48633`.
The context spans `[S+0x80,S+0xDC)`, while its destination tail is the start
of its block buffer at `S+0x9C`. The zero-length source is one past the
eight-byte length local; it is not read as payload.

The complete live frame is bounded and cannot overlap copied executable code
or the native owner/digest at `0x033BAC94/98`. It binds the material routine's
arguments, output pointers and original caller returns. An unfinished foreign
architectural MMIO transaction rejects admission. The encoded old bit
count must match the actual original tag-`0xC0` material lengths plus this
transform's 20-byte input and 53-byte original material. The context's updated
bit count must reflect exact native finalization padding to a block boundary.
Digest words and buffer bytes are guest owned and are not reconstructed or
compared to a host-computed hash.

The loader's three distinct native `0x48`-byte allocations must remain live
class6 slots under the existing parameterized native pool validator. Their
consumed schemas are tag `0x0600` (overlay destination), tag `0x0700` (original
source/count) and tag `0x0060` (current transform's destination/source/count,
20-byte input length and input payload). Any of the four verified transform
records in [runtime-overlay](runtime-overlay.md) may own this same finalizer
contract. Normalized input is at the **live allocation plus `0x14`**; it is not
the raw ROM payload pointer. Record padding `[+2,+4)`, unconsumed tag-7 bytes
and unrelated trailing storage remain unconstrained. No allocation may overlap
another allocation, the frame, copied code or owner/digest storage.

The loader's saved `r5` at `S+0xF0` is also opaque preserved caller state.
It initially equals `0x033BAC94`, then becomes a digest cursor during each
transform. Controlled capture002 confirmed second-record value `0x033BACA1`.
It is not compared with that initial global address or a per-record substitute;
allocation ownership is checked through the actual global and live pool slots.

Active admission requires these exact, typed, retired import records, expressed
relative to the current SP:

| Original call | Source | Destination | Bytes |
| --- | --- | --- | --- |
| `0x03CEEA6A` | `S+0x18` | `S+0xD4` | 8 |
| `0x03CEE992` | `S+0x9C` | `S-0x60` | 64 |

The second record is the compressor's own copy; checking only the preceding
eight-byte copy would miss it. `prepare` and `apply` revalidate the live context
before completion. Once completed, history validates only typed scalar shape,
the exact caller, zero count/size and destination/source relationship. Restoring
that historical record never rereads expired stack, metadata allocations or hash
context. No new pending device transaction or persistent host lease is created.

Relevant original code/data is guarded in explicit upper-image ranges:
raw `[0xCEE7B2,0xCEEB48)` / runtime `[0x03CEE7B2,0x03CEEB48)` contains the
hash code and its pools; `[0xCD7420,0xCD7708)` / `[0x03CD7420,0x03CD7708)`
contains the scanner/material/loader bodies; `[0xCD774C,0xCD7758)` /
`[0x03CD774C,0x03CD7758)` contains the branch and material/digest literals.
The bounded parser, outer worker, allocation closure and original metadata are
also checked against the hash-verified image. These are original RX mappings
with no container offset, valid for this image lifetime; they authorize no
global C-to-runtime alias. The copied memory-import veneer retains all existing
identity, remap lifetime, target, mode, original BL and extent guards.

Unknown zero callers and other unproved hash update tails remain diagnostic.
The original update return, final digest stores, context wiping, four byte
transforms and later RAM-code calls are separate native execution observations.
Focused and continuation results for this policy are recorded in [status](OT756_STATUS.md).

### Two owned resource fields in copied initialized data

Policy `ot756-memory-imports-owned-copied-data-v7` adds an owned exception
for exactly two two-byte copies into initialized scatter data. Its focused
selection passes **392 cases, zero skipped**,204.83 seconds, including59 new
copied-data cases and a controlled original open/get/copy/close fragment
fixture. Original-reset019 separately completes both owned imports and native
checked/helper returns; its whole run remains FAIL at a later protected fetch.
Original-reset018 used v6 and stopped before the first copy.

The original resource initializer requests selectors `0x311F/0x3120`, count2,
offset0 and destinations `0x033CB780/0x033CB784`. Exact factory field metadata
resolves sources `0x02FFDC50/0x02FFDC52`. Independent original consumers read
these as halfword fields of four-byte records, so the copy ledger's blanket
destination exclusion is more conservative than this specific data contract.
It is not relaxed for neighboring bytes or the rest of any copied region.

The existing image, copied veneer, execution state, original caller, bounded
memory and idle NOR guards remain. `copied_data.py` adds exact native frame,
selector/offset/count and live resource-descriptor ownership checks. The handle
is only the low halfword at `S+0x2C`, dynamically selecting one of50 descriptors
of20 bytes. Descriptor tag is at `+0`, reference count is the byte at `+0x10`,
and width flag is the byte at `+0x11`; neither fixed handle11 nor saved-register
padding is an authorization condition. No value is synthesized by this guard.

The normal copy path reads actual NOR bytes and writes exactly two destination
bytes with existing translation invalidation, then returns its virtual status0
ABI. Native resource open/get/close and refcounts, checked return and consumers
remain instructions. Saved mutable data and positive-copy history use the
existing state container; completed history does not retain a live resource
lease. Older policy states reject through the changed identity. See
[copied-data evidence](copied-data.md) for mappings, consumed fields, exact
test command/fingerprint and the remaining natural-run boundaries.

### One empty directory-list prefix

Current policy `ot756-memory-imports-owned-directory-prefix-v8` adds only the
count0 copy8 caller `0x15D26`, after native directory filtering yields `r7=0`.
The original code allocates a temporary `0x3E80`-byte list and a destination
for80-byte records, copies the empty prefix, then frees/concatenates/publishes
through original instructions. Native020 stops before import completion at
`0x10E8E`, LR15D2B, SP03158CE8, arguments0300E4B4/0304F4A0/0.

The guard requires original enumerator/caller/bridge identity, the full bounded
0x90-byte frame and dynamic output-record pointers, actual native owner/profile
and two live pool allocations of sufficient capacity. The fixed020 addresses
or fitting classes do not establish allocation ownership. Saved outer-record
and LR words atS+88/S+8C are beyond020's128-byte capture; their original-caller
relationships were binary-supported inference until the separate full021 capture.

This is an explicit virtual no-op/status0 contract, with no payload, cache or
NOR access. Its return value is unused by this caller's next original LDR.
No native free, list record, output/count, callback or wrapper return is supplied.
Prepare/apply revalidate active ownership; completed typed scalar history does
not reread freed buffers or retired frames. The changed policy rejects older
states while retaining every other import guard.

Focused validation passes **272 cases, zero skipped**,111.64s on unchanged
fingerprint `ee0fc0643c1611c0f59031b7e4ca7792787d06507b03d338a232688205035e84`,
including42 new prefix cases and an original BL/return fragment stopping before
free. This synthetic ownership fixture is not a boot. Separate original-reset021
captures two full live ownership frames, completes both zero imports and original
free/publication returns with count3, then fails at another protected lower-NOR
fetch. No output/free is injected; M3 and IRQ-wakeup acceptance remain partial. See
[directory-prefix evidence](directory-prefix.md) for exact mapping, consumed
fields, uncertainty and required native observations. Historical v4–v7 results
above retain their original fingerprints and scope.

### Equivalent upper-ROM import bridges

**CONFIRMED — binary:** the original upper-ROM bridges have three exact
16-byte pairs: copy8 AEEF40/EA572C, fill8 AEEF50/EA5748 and move16
B1B1C8/EA5B08. Each pair has identical Thumb-to-ARM instructions and the same
copied low-veneer pointer. EA5738 is a literal, not the copy entry. This
establishes equivalent paths to the existing missing-ROM imports, not new
physical aliases or recovered code at0400xxxx.

The import service selects only this finite per-operation bridge catalogue,
from an actual original upper-ROM Thumb BL. It validates both complete original
bridge identities and equality, the copied veneer/pool, exact image, CPU mode,
stack and bounded memory arguments; prepare/apply reproof remains mandatory.
Protected lower callers retain their separate ownership contracts. Unknown
bridges, copied-code destinations, unsupported overlap, zero routes and device
sources remain rejected. Native caller argument setup, allocation, publication
and returns continue as instructions.

The same explicit virtual zero-status return remains. An immutable-image
syntactic BL census finds241 copy,127 fill and one move caller; bounded
control-flow and direct-caller closure review finds the return discarded before
use. This supports the image-specific policy, not a recovered physical return
or clobber convention. The independent static review SHA-256 is
`877ce8f468bb64ee6b9916190f6b2a24fb3b97b4d0fc014f79744d75446e275e`.
Earlier uncommitted fixed-global argument restrictions were superseded by this
verified shared ABI; their original native-fragment/archive positives remain
in the catalogue checks. No application function is replaced.

Restored022 passes the newly reached fill/copy paths and advances to61717Q/
15988038entries, then wholeFAIL1 is a separate hardware-property caller guard.
Three native service-send entries are observed; receiver completion and new
LCD pixels remain unobserved. This does not establish No-SIM, insertion or Home.

`memory-bridges-header-scalar-focused-001` passes **273/0/0/0**, including
38 new memory-bridge cases and197 retained import cases, ten task9000,
14 GUI and14 scalar/descriptor cases. Console/host times134.79/135.5682329
seconds. Original argument/veneer fragments and ten pre/post replacement
archives are controlled routine evidence; restored022 supplies the separate
native continuation. No full regression is implied.
Tested executable fingerprint `894ed1aef54de7917dc745750cfe8ce476ed41a38024887217449686aa365c9a`;
report SHA-256 `f498652f10df0db51acdfe4cfc5263267f0c9608579ff9f0df5742a43a110eb1`.
