# OT-756 binary reset and relocation evidence

The inspected external image is 16,777,216 bytes, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The supplied C is a separate investigation input; its hash does not identify
this binary. All ranges below use exclusive ends. These findings establish
instruction and table contents, not a completed native boot.

The reviewed external `find_arm7_vectors.py` accepts `--format`, `--endian`,
`--start`, `--end`, `--load-base` (display only), `--top` and `--json`.
Its candidate score is not evidence of physical reset mapping. The inspected
run used `--format bin --endian little --top 12 --json`.

## Main vector candidate

**CONFIRMED — BINARY:** raw `[0x00C00000,0x00C00020)` contains eight
little-endian ARM `LDR pc,[pc,#0x18]` instructions (`0xE59FF018`). Each literal
is in `[0x00C00020,0x00C00040)`. ARM7 exception slots execute in ARM state;
these LDR-to-PC transfers do not imply Thumb interworking.

| Slot | Raw instruction | Raw literal | Literal target | Resolved code backing |
| --- | --- | --- | --- | --- |
| Reset | `0x00C00000` | `0x00C00020` | `0x03C005AC` | raw `0x00C005AC`, ARM |
| Undefined | `0x00C00004` | `0x00C00024` | `0x03C0053C` | raw `0x00C0053C`, ARM |
| SWI | `0x00C00008` | `0x00C00028` | `0x03C0057C` | raw `0x00C0057C`, ARM |
| Prefetch abort | `0x00C0000C` | `0x00C0002C` | `0x03C00588` | raw `0x00C00588`, ARM |
| Data abort | `0x00C00010` | `0x00C00030` | `0x03C00548` | raw `0x00C00548`, ARM |
| Reserved | `0x00C00014` | `0x00C00034` | `0x03C00598` | raw `0x00C00598`, ARM |
| IRQ | `0x00C00018` | `0x00C00038` | `0x00000040` | native copy from raw `0x00C00040`, ARM |
| FIQ | `0x00C0001C` | `0x00C0003C` | `0x0000046C` | native copy from raw `0x00C0046C`, ARM |

**CONFIRMED — BINARY:** the exception targets contain meaningful ARM handlers.
Undefined/SWI/abort paths save registers and converge at `0x03C00558`; data
abort subtracts 8 from LR, prefetch abort subtracts 4. IRQ subtracts 4 from
LR and eventually restores CPSR through `LDM ... { ...,pc}^`. FIQ establishes
its own stack relative to its copied low PC and returns with `SUBS pc,lr,#4`.
The IRQ handler's entry SP is a separate contract; this table alone does not
establish its initialization. The later native initializer is described below.

**STRONG INFERENCE — BINARY:** this is the main startup vector image. Reset
enters a coherent board setup, validates image markers, copies these vectors
to address zero, initializes main memory and transfers to runtime startup.
**UNKNOWN:** physical reset selection and the actual electrical remap trigger.
A reset-visible low alias must be labelled **virtual policy**, including its
guard and lifetime; the vector storage offset is not the architectural PC.

## Reset sequence

**CONFIRMED — BINARY:** reset `0x03C005AC` initially performs halfword stores
to specific registers in the `0x06002800`, `0x06003000`, `0x06002000` and
`0x06008000` families. This proves access widths and written values, not the
semantics or readback of their entire apertures. In particular ARM immediates
rendered by Capstone as `#132,#24` and `#64,#28` are rotated values `0x8400`
and `0x400`, respectively.

At `0x03C007D4`, halfwords at runtime `0x03B8A374` and `0x03B8A376` are read;
the corresponding raw bytes are `FE FF FE FF`. They are equal and differ
from `0xFFFF`, so the native branch does not take its image-rejection loop.
The special recovery branch requires word `[0x5004] == 0x56781234` and
byte `[0x5570] == 0x10`; a fresh zeroed virtual RAM baseline takes the normal
route `0x03C0084C`.

Normal startup calls `0x03B6AEC8`, which reads word `0x0600080C`, then calls
the scatterloader at `0x03B6AE14`. The pre-scatter helper's conditional copy
tests bits 1 and 2; its remaining comparison uses `0x60000` and `0x5000` and
skips that copy in these bytes. This is not proof that the complete device RAM
capacity is `0x60000`.

After the scatterload, reset initializes cells at `0x3C400/404`, changes to
SVC mode using the native table at `0x03C008E0` and sets SVC SP to `0x3BEFC`.
That table has one mode/stack pair, not an inherited multi-mode stack table.
It fills `[0x3BEBC,0x3C400)` with `0xAAAAAAAA`, calls Thumb routines
`0x03B4A308` and `0x03BB9270`, then reaches `0x03B6B7B8`. That routine calls
copied ARM code at `0x2FC`, which enters IRQ and then SVC modes, performs native
gate acquisition, and returns before the next startup stage `0x03B69FD8`.
The latter sets a stack using runtime cell `0x3260` and branches to the
odd pointer `0x03B7FC51` (Thumb kernel candidate).

**CONFIRMED — BINARY:** `0x03BB9270` calls ARM helper `0x03BBAA10` through
the native `BX r0` callback bridge at `0x03BBAA90`. The helper switches
processor mode with `MRS/BIC/ORR/MSR`, loads IRQ SP `0x0003C2FC`, loads
ABT and UND SP `0x0315F570` (literal `0x0315F470` plus the rotated immediate
`0x100`), then returns to SVC with its prior SP. Consequently those banked
stacks need no imported host initialization. FIQ sets SP `0x4F4` in its own
low handler on entry.

The kernel entry at `0x03B7FC50` first walks the relative constructor table
at `0x03C014C8` through `0x03B7FA10`. This table has two relative offsets
then zero. The kernel later calls context creation candidate `0x03B80FD8`
and later loops through idle hook `0x03B8057C`. Binary checking resolves that
hook to a single `BX lr` callback, so its invocation is not dispatch evidence.
Actual context selection and ARM register restoration are described in
[native context evidence](native-contexts.md). Initialized-context construction
and actual native dispatch must still be observed separately before passing
the scheduler milestone.

## Native copy and clear tables

**CONFIRMED — BINARY:** `0x03B6AE14` reads native `(size,destination,source)`
triples at `0x03B6ADB4`, terminated by a zero size. Its instructions load
from the third field and store into the second. No host scatterload is needed.

| Raw source | Runtime source | Native destination | Size | Lifetime / permission |
| --- | --- | --- | --- | --- |
| `[0x00C00000,0x00C004F4)` | `[0x03C00000,0x03C004F4)` | `[0,0x4F4)` | `0x4F4` | copied vector/helper RAM, executable |
| `[0x00FF731C,0x00FFC57C)` | `[0x03FF731C,0x03FFC57C)` | `[0x033C9958,0x033CEBB8)` | `0x5260` | initialized runtime data, writable |
| `[0x00FEFF54,0x00FF0040)` | `[0x03FEFF54,0x03FF0040)` | `[0x3200,0x32EC)` | `0xEC` | initialized low data, writable |
| `[0x00FCC624,0x00FE77A0)` | `[0x03FCC624,0x03FE77A0)` | `[0xD0C8,0x28244)` | `0x1B17C` | copied code/data RAM, executable where decoded |

Container-relative offsets equal raw offsets because this input is a raw
image. C labels for these source ranges are the corresponding `0x30xxxxxx`
analysis addresses. Their relationship to runtime addresses is evidence for
these individual ranges, not authorization for a global address alias.
The user-supplied `0x30000000` ROM premise is distinct from runtime execution
addresses and must not make `0x03000000` RAM alias physical NOR.

The copied zero helper at runtime `0x10A70` is backed by raw `0x00FCFFCC`.
The clear table at `0x03B6ADE8` contains `(exclusive_end,start)` pairs:

| Native clear range | Bytes |
| --- | --- |
| `[0x033C12E0,0x033C12FC)` | `0x1C` |
| `[0x032A680C,0x033C12E0)` | `0x11AAD4` |
| `[0x03000000,0x0329BC18)` | `0x29BC18` |
| `[0x00032E3C,0x0003AABC)` | `0x7C80` |
| `[0x00000600,0x00002FB4)` | `0x29B4` |

These extents and reset stack cells establish used RAM, not physical capacity.
**CONFIRMED — NATIVE_RUN:** continuing original platform initialization reaches
the word-clear loop at `0x03B6AA2A`. Its live base is `0x0003C408` and its
computed length is `0x00023BF8`, giving exclusive end `0x00060000`.
The first bounded map stopped at address `0x00040000`; the now observed clear
extent justifies extending the independent low RAM backing through `0x60000`.
This value is established by OT-756 instructions/registers rather than inherited
from OT-715, and remains a used extent rather than physical chip capacity.
They justify bounded virtual RAM policy independently of OT-715's map.
The last copied span also establishes the source for deferred-dispatch
pointer `0x13925`: raw `0x00FD2E80` maps to copied runtime `0x13924`, with
Thumb bit supplied by the installed pointer. Actual native installation and
dispatch remain separate milestones.

## Other scanner candidates

**CONFIRMED — BINARY:** raw `0x007E6000` contains a distinct staging table.
Reset loads literal `0x02FE6030`; the next six slots load shared literal
`0x1C`. Slot 7 is an inline `LDR r0,[pc]` followed by `BX r0`, loading odd
pointer `0x030088C1`. Consequently the scanner reports seven transfers rather
than eight. Its startup initializes mode/SP pairs `(0x17,0xBB4)`,
`(0x1B,0xBB4)`, `(0x13,0xFB4)`, followed by an overlap-aware copy and its own
copy/clear tables. Main reset reaches this staging table only through the
special recovery condition described above. Its `0x02FE6000` storage mapping
and ordinary reset visibility are not established by the main table.

Raw `0x00B63AAC` and `0x00BAAAD8` score well but are rejected as exception
tables: they are ARM branch runs used as ordinary switch dispatch, with
targets operating on existing function arguments and returning through normal
function epilogues. Shifted candidates inside those runs are the same false
positive. Conditional-branch patterns in resource-looking data are likewise
not reset proof.

The bounded disassembly and static-inspection manifest are local ignored
evidence under `artifacts/devices/alcatel-ot756/20261016-binary-reset/`.
That manifest passes only the binary inspection scope; native reset execution,
runtime relocation, scheduler dispatch, Home and persistence are separate
acceptance results.

## Additional native low-code copy observed in later continuation

The early reset table above ends its fourth copy at `00028244`. A separate
original descriptor builder at `[03B12D44,03B12D94)` later describes an additional
copy. Its literals at `[03B12E90,03B12EA0)` are destination `00028244`, length
`87B4`, source `03FE77A0` and end `000309F8`. The first 24-byte descriptor at
`033BECC0` contains those values; the builder is reached through the original
`02F05C80` veneer.

Original consumer `[02F299EC,02F29AA4)` obtains three descriptors, walks them in
24-byte steps and loads size `+8`, destination `+4` and source `+14` (hex). Its call
at `02F29A86` reaches veneer`02EF315C`, which targets the original ARM byte/word
copy helper at `0000FE60`. This is binary proof of an additional native copy
route, separate from the four early reset-table records.

Closed native136p20 and138-inputp20 archives both contain exactly the original
raw bytes `[FE77A0,FEFF54)` at `[28244,309F8)`. In138p20 the actual Thumb PC is
`2B98E` inside those bytes. Its function at `2B8D0` pushes20 bytes and allocates
100 local bytes; the saved LR at `SP+74` is`02F34A0F`, matching the original
`02F34A0A -> 02F05C20 -> 0002B8D0` call/veneer chain. The current TCB `1D3C`
uniquely matches immutable profile37: selector `E000`, stack base `36C38`, size
`3E80` and priority `25` hexadecimal. The native IRQ-depth byte is zero.
This identifies original code and a valid native context, without assigning a
Java method or game behavior to that context.

The ignored proof `hle-investigation/native138-closed-audit/closed-138-proof.json`
SHA-256 is
`f4cc3030d9264c9abacf6bd4ec6c10ae58b7891bdefee89a336fa0793ca1bb12`.
It pins the exact external image, original builder/consumer/veneer/code spans,
both observed byte ranges and the final stack/profile join. The execution time
of this earlier copy was not captured in138. Its lifetime beyond those observed
boundaries, including shutdown/reinitialization, remains **UNKNOWN**. These
specific copy/byte identities do not establish a general RAM/NOR alias or a
blanket permission to execute arbitrary heap data.

**CONFIRMED — native fresh-reset producer observation140:** atQ111821 the
original ARM copy helper executes `STMHS R0!,{R3,R4,R12,LR}` at `0000FF28`.
Its actual four-byte write to `0002B98C` is `D1F92C00`; the preceding
`LDMHS R1!` and captured registers identify original source `03FEAEE8`, whose
bytes match. This observes a native producer of the later code containing
`2B98E`, rather than only matching an already populated archive. The bounded
passive capture changes no CPU/work state or permissions. The ignored proof
`hle-investigation/fresh140-final-audit-2026-10-23/native-late-copy-producer.json`
has SHA-256 `6b5b8b89c35b82758474d623223b4eb6ac1bb3f006ca1b62c8f137e183293d72`.
One observed store does not establish every copied byte or a broader lifetime.
