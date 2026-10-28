# Native copied and transformed code RAM

The supported image requests independent RAM at `[0x033FE000,0x033FF608)`.
Policy `ot756-native-transformed-code-ram-zero-v1` maps exactly those `0x1608`
bytes with read/write/execute permissions. Its initial zero fill is **virtual
policy**, not a recovered reset value. Original instructions copy and transform
the contents; the host supplies no transformed code, alias or copy replacement.

The external raw image is `0x1000000` bytes, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All ranges here are half-open. There is no enclosing container.

| Raw file span | Container-relative offset | C/decompiler entry | Runtime span | State | Backing / permissions / lifetime |
| --- | --- | --- | --- | --- | --- |
| `[0xCD7570,0xCD7708)` | N/A | `sub_30CD7570` | `[0x03CD7570,0x03CD7708)` | Thumb | Original upper NOR / RX / image lifetime |
| `[0xCD7420,0xCD74FC)` | N/A | `sub_30CD7420` | `[0x03CD7420,0x03CD74FC)` | Thumb | Original upper NOR / RX / image lifetime |
| `[0xFCBC5A,0xFCBC70)` | N/A | `sub_30FCBC5A` | `[0x03FCBC5A,0x03FCBC70)` | Thumb | Original upper NOR / RX / image lifetime |
| `[0xCDBD37,0xCDC028)` | N/A | UNKNOWN | `[0x03CDBD37,0x03CDC028)` | Data | Original upper NOR / RX mapping, read as data / image lifetime |
| `[0x7F8000,0x7F9608)` | N/A | UNKNOWN | `[0x02FF8000,0x02FF9608)` | Source data | Existing lower NOR / bus-owned ARRAY reads / image lifetime |
| Native-written; no file alias | N/A | UNKNOWN | `[0x033FE000,0x033FF608)` | Mutable data and native-generated instructions | Independent RAM / RWX / machine lifetime, saved as mutable RAM |

These are individually established mappings. The C labels are navigation
anchors, not a physical address-translation rule.

## Native request and lifetime

**CONFIRMED — BINARY:** original `0x03B4862E` calls `0x03CD774C`, which branches
to `0x03CD7570`. The loader allocates three native `0x48`-byte metadata records.
The record pointer stored at `0x033BAC94` belongs to that temporary metadata;
it is not an allocation of the destination code region.

Original record scanner `0x03CD7420` and field decoder `0x03FC99D0` consume the
packed table. Tag `0x0700` at raw `0xCDBD47` supplies count `0x1608` and a following
tag-5 source `0x02FF8000`. Tag `0x0600` at raw `0xCDBD77` supplies the same count,
tag-4 destination `0x033FE000` and tag-5 value `0x033FE000`. At
`[0x03CD75BA,0x03CD75CC)`, the loader reads those fields, explicitly truncates
the count to 16 bits, and calls original forward-byte-copy `0x03FCBC5A`.

**CONFIRMED — NATIVE_RUN:** original-reset continuation016 reached the first
destination-byte store at `0x03FCBC62`: destination `0x033FE000`, source
`0x02FF8000`, count `0x1608` (**5,640 decimal**), index zero, byte `0x7A`.
LR was `0x03CD75CD`, SP `0x0314E290`, CPSR `0x80000033`; the captured outer saved
return was `0x03B48633`. The previous map rejected that store before it retired.
This stopped run proves the native request, not successful copying or execution
of the destination. Later validation belongs in [status](OT756_STATUS.md).

**CONFIRMED — BINARY:** four following tag-`0x0060` records define distinct
source/destination byte transforms. Each includes two 20-byte native input
fields (tags 6 and 7); the host validates their layout without interpreting or
replacing the native algorithm.

| Metadata raw offset | Source span | Destination span | Count |
| --- | --- | --- | --- |
| `0xCDBF07` | `[0x02FF8000,0x02FF8502)` | `[0x033FE000,0x033FE502)` | `0x502` |
| `0xCDBF4F` | `[0x02FF8502,0x02FF8C36)` | `[0x033FE502,0x033FEC36)` | `0x734` |
| `0xCDBF97` | `[0x02FF9128,0x02FF916C)` | `[0x033FF128,0x033FF16C)` | `0x44` |
| `0xCDBFDF` | `[0x02FF9170,0x02FF9600)` | `[0x033FF170,0x033FF600)` | `0x490` |

The original rotation/XOR loop stores each transformed byte at `0x03CD7682`.
The initial full copy also preserves bytes outside these four smaller spans.
The source's contents and entropy alone do not identify its format or purpose.

Original veneers at `0x03CD7E30/40/50` switch from Thumb to ARM, then branch to
odd pointers `0x033FE503/0x033FF129/0x033FF171`. Their individual layouts are
Thumb `[v,v+4)`, ARM `[v+4,v+12)`, target data `[v+12,v+16)`.
Callers `0x03CD6C4A/0x03CDA3D2/0x03CDA92C` reach them through original BLs.
This establishes intended executable use after transformation. The loader frees its temporary
metadata at `0x03CD76EE..0x03CD7700`; it does not free or clear this code region.
Actual downstream execution remains a separate runtime observation.

## Original-reset copy and transform validation

**CONFIRMED — NATIVE RUN WITH HLE:** run017 completes the full5640-byte
original copy and verifies the source/destination SHA-256
`1e2d17f1ca4dc181af7d2470176d6634d3ffa263b6b415567b053c88b257db51`.
It then stops at an unimplemented zero-byte hash-finalization tail; no transform
retires in that historical run.

Run018, on unchanged executable/test fingerprint
`ec730b7ee0136886f419ecc96d7c7461c47d52beb8527ce5074d8e7e4e242aa7`,
separately observes the full original copy return, four guarded zero-copy
no-ops, four native finalizer returns with20 original byte stores each, four
exhausted transform loops and the original loader POP return. The
[hash-tail policy](rom-library.md#native-hash-finalizers-zero-byte-tail) supplies
only the missing memory primitive's zero-byte completion; hash rounds, digest
stores, transformation, metadata retirement and loader control flow remain
guest instructions. The final mutable block SHA-256 is
`4d4f876a5436d870d1e15767359eeee8fc1cd16d99e4e86f90f1b50de20a7cf5`.
No transformed code or digest is installed by the host.

No veneer or entry into the generated block is observed in018. Native generated
code execution is **NOT_RUN**, distinct from the completed copy/transform/return
component. The whole run is **FAIL** at a later guarded copy destination outside
this block. [Context evidence](native-contexts.md#original-reset-observation-018)
records that stop, all544 retained events and the remaining M3 limits. The
controlled loader fixture independently covers all original copy/transform
stores, temporary allocation/free, reset and state behavior; its explicit
manual entry remains fixture evidence, not another boot. Exact focused totals
and repair history are in [historical status](status-history.md#native-copied-code-ram-and-hash-tail-investigation).

## Mapping and state limits

`runtime_overlay.py` validates the exact immutable supported image and the
original copy/transform metadata before mapping. It uses the existing partial
page bounds facility: two backend pages are needed, but guest access at or beyond
`0x033FF608`, including an access crossing that bound, stops diagnostically.
The gap from the previous RAM extent `0x033CEBB8` to `0x033FE000` stays unmapped.
This is not evidence for a complete 4 MiB RAM capacity or a physical memory type.

The region has its own mutable backing, independent of lower NOR. Native copy,
transformation and later allocation/message/application work remain instructions.
Existing hardware and HLE frame/pool bounds are unchanged; this route requires
no broader service authorization. Normal shared-CPU RAM behavior handles guest
instruction writes; host debugger and state restoration use the existing code
write operation with translation invalidation.

Save identity includes the separate mapping policy. Restoration checks the exact
region extent, permissions and initialization policy, then retains saved mutable
contents rather than comparing them to original source bytes or reinstalling host bytes.
Reset reconstructs the virtual zero backing and lets firmware repeat its own
copy/transform route. No flash write extent or protection changes.
