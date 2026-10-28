# OT-756 original resource directory

The supported external image contains usable native factory records. The
read-only inspector selects translations only for the 16,777,216-byte image
with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
It supplies no factory overlay, resource handles or runtime replacement.

## Evidence and address record

**CONFIRMED — BINARY:** the linked directory begins at raw offset `0x800034`.
Its next pointer is `0x03800074`, tag is `0x0019`, kind is `0x1000` and field
count is four. Instruction bytes at raw `0xFD667A..0xFD6696` load the
`0x03800034` literal at raw `0xFD67A4`, follow word links and compare halfword
tags. The supplied C labels that routine `sub_30FD6600`; its open/getter/length
and close excerpts were cross-checked against the separately supplied binary.

The inspector uses these half-open **data-pointer translations**:

| Raw file interval | Container offset | C/decompiler interval | Data-pointer interval | Backing, permissions and lifetime |
| --- | --- | --- | --- | --- |
| `[0x800000,0x1000000)` | None; raw input | `[0x30800000,0x31000000)` | `[0x03800000,0x04000000)` | Immutable external image, read-only inspection snapshot |
| `[0x7FC000,0x800000)` | None; raw input | `[0x307FC000,0x30800000)` | `[0x02FFC000,0x03000000)` | Separate factory-data window, read-only inspection snapshot |

ARM/Thumb state is not applicable to these data translations. Runtime
execution mapping, physical permissions, remap control and alias lifetime are
separate machine claims; the inspector does not establish them. The second
window is required by the observed link from raw `0xFCC5E8` to `0x02FFC034`:
the matching valid record is at raw `0x7FC034`, **not** `0xFFC034`. Fourteen
records in this window reconnect to `0x03FCC610`, which terminates at null.
No global high-label subtraction is used to map memory.

**CONFIRMED — BINARY:** the complete walk has 92 records and 86 unique tags:
64 kind `0x1000`, six `0x1001`, six `0x1002`, and 16 `0x1003`.
Eighty-five layouts yield 2,002 fields with monotonic, backed extents.
Tag `0x7B` is present but malformed for length lookup: its one-field offsets
are `0x000C,0x0000`. The inspector rejects that layout. Whether native software
uses its pointer alone or ever consumes the wrapped length is **UNKNOWN**.
Presence does not establish successful application consumption.

## Native ABI and bounded parser

Record links are u32 at `+0`, tags u16 at `+4` and kinds u16 at `+6`.
For kind `0x1000`, the count is u16 at `+8`, u16 offsets start at `+10`,
and data offsets are relative to record `+4`. Kind `0x1003` retains the
count at `+8`, starts u32 offsets at `+12`, and uses the same data base.
Kinds `0x1001` and `0x1002` split the data base and u16 index table across
two same-tag records. Bytes at `+8` of a `0x1001` record are payload;
they are **not** a field count.

**CONFIRMED — BINARY:** raw `0xB776F2..0xB7770A` initializes 50 descriptors
with 20-byte stride. Open stores tag `+0`, data base `+4`, index table `+8`,
auxiliary/count `+12`, reference byte `+16` and wide-offset byte `+17` at
raw `0xFD675C..0xFD6778`. Pointer and length getters at raw `0xFD67B4` and
`0xB7775C` independently load offsets at two- or four-byte stride. The
descriptor array's data address is `0x031635A0`.

`ot756.resources` validates mapped extents, overlapping address ranges,
inline metadata/payload boundaries, monotonic offsets and matching split
kinds. Directory traversal distinguishes null, erased, cyclic, unbacked,
unaligned and record-limit termination. Unknown kinds are retained in the
record inventory and rejected on layout resolution. The passive descriptor
decoder never increments references or creates handles.

**CONFIRMED — FIXTURE:** original open/getter/length/close instructions
successfully traverse inline tag `0x15`, metadata-first split tag `0x12`,
data-first split tag `0x23` and wide tag `0x90`. Original instructions select
the descriptor, increment references on reopen, compute pointers/lengths,
reject an out-of-range field, decrement references and invalidate the final
closed handle. This manual-entry fixture maps hash-checked external bytes;
four mutex wrapper boundaries return success because no RTOS was initialized.
It is an isolated ABI result, not a native boot, scheduler or M2 pass.

## Native reset-path resource observations

**CONFIRMED — NATIVE_RUN UNDER HLE:** the passive
`native-resource-observation` run starts at original reset and records matched
entries/returns from copied open `0x170A4`, copied pointer getter `0x17258`
and original close `0x03B77520`. It observes **13 open, 22 pointer and one close
return**, all separately matched to original callers and stack context.
The observer injects no resource result, register, memory or peripheral state
and calls no guest routine. Memory-import HLE, virtual serial, clock/revision
and reset policies remain explicit dependencies. Its source fingerprint is
`654b1f389b6dd1eb4fc74ed8992bd2eec59996324eb90e1a2106f43ed60a389a`.

Native initializer `0x03B3891C` opens tag `0x1A` at caller `0x03B38934`,
receiving status zero and handle 10. Its descriptor at `0x03163668` contains
tag `0x1A`, data base `0x02FFCD08`, index pointer `0x02FFCD0E` and reference
count one. Original getters return these pointers with status zero:

| Selector | Native returned pointer | Raw field offset | Metadata-derived length |
| --- | --- | --- | --- |
| `0x1A01` | `0x02FFCDB4` | `0x7FCDB4` | 4 |
| `0x1A02` | `0x02FFCDB8` | `0x7FCDB8` | 25 |
| `0x1A00` | `0x02FFCD18` | `0x7FCD18` | 156 |
| `0x1A03` | `0x02FFCDD1` | `0x7FCDD1` | 7 |

Close at caller `0x03B38980` returns zero; the later descriptor snapshot shows
cleared tag/base/index and reference count zero. Before first apply at
`0x03B389BC`, native code has published pointers for selectors `0x1A02/00/03`
at `0x03162154/58/5C`, and value `0x17` at `0x03162160`. Original consumer
`0x03B38B4C` sees those committed values. Native early configuration therefore
consumes this record; its complete physical schema remains unresolved.
The actual `0x1A00` pointer is **`0x02FFCD18`**, correcting transcription
ambiguity and remaining distinct from data base `0x02FFCD08`.

The native **length API has zero observed entries or returns** here. Table
lengths are static record-offset cross-checks, not execution of that API;
controlled length fixtures remain separate evidence. The run next stops on the
then-unimplemented halfword source-latch read at `0x03B477DC`. It does not pass
complete M2 services, RTOS dispatch, Home or applications. Ignored evidence is
under `artifacts/devices/alcatel-ot756/native-resource-observation/`.

## Bounded startup leads

These are original bytes, not virtual factory policy:

| Selector | Data pointer | Raw offset | Length | Value / interpretation |
| --- | --- | --- | --- | --- |
| `0x1501` | `0x02FFDCB0` | `0x7FDCB0` | 1 | `0x19`; capability bits, exact startup use needs native trace |
| `0x1502` | `0x02FFDCB1` | `0x7FDCB1` | 1 | `0x87`; capability bits, exact startup use needs native trace |
| `0x1508` | `0x02FFDCB9` | `0x7FDCB9` | 1 | `0x17` (23 decimal); configured logical startup contact, physical label unresolved |
| `0x1A00` | `0x02FFCD18` | `0x7FCD18` | 156 | Native early configuration publishes/consumes this pointer; complete physical schema unknown |
| `0x1B00` | `0x02FFDD80` | `0x7FDD80` | 132 | LCD parameter input, exactly two 66-byte profiles |

Values/extents are **CONFIRMED — BINARY**. Panel selection and electrical
controller identity remain separate runtime questions; scoped admission is
documented in [startup inputs](startup-inputs.md). There is no reason to import
OT-715's factory defaults here.
Factory records include device-identification data. Metadata tooling omits
all resource payloads, and no personal identifier data is committed.

## Binary LCD and startup-contact cross-check

**CONFIRMED — BINARY:** LCD profile selection uses `0x1B00`. At raw
`0xB48700..0xB4872A`, native code gets selector `0x1620` and coerces any
nonzero index to zero. Table entry raw `0xB87128` supplies descriptor
`0x03BBBC4C`; the halfword at raw `0xB8712C` supplies selector `0x1B00`.
The descriptor's callback at `+44` is `0x03BBAF91`, width/height at
`+128/+130` are 128/160 and its `+124` metadata pointer identifies the
selector/data addresses `0x02400000/0x02480000`. Original `0x1620` is zero
at raw `0x7FCCFD`. This corrects the earlier provisional association of
the 156-byte `0x1A00` extent with the LCD profile; its separate native early
configuration consumption is recorded above.

The probe at raw `0xBBAF58` writes selector zero with `STRH` at `0xBBAF5E`
and reads the data port with `LDRH` at `0xBBAF64`. Initialization at
`0xBBAF90..0xBBAFC0` keeps the first 66-byte profile for ID `0x0773`,
advances the pointer by 66 for ID `0x0011`, and changes the software ID
shadow to `0x0773` for any other probe value. The physical installed ID
is **UNKNOWN**; a modeled probe response would be virtual board policy
until independently justified. Initialization, cursor, transfer-mode and
the inspected glyph/colorkey pixel stores use halfword operations; this
does not establish every possible optimized transfer's width.

Native instructions also correct the C's shortened cursor prototype.
At raw `0xBBB710..0xBBB738` and `0xBBBB4C..0xBBBB74`, four live arguments
first program window selectors `0x16/0x17` with `(r2<<8)|r0` and
`(r3<<8)|r1`, then program cursor selector `0x21` or `0x22` with
`(r1<<8)|r0`. The first variant's transfer selector is `0x05` followed
by pixel selector `0x22`; the second uses `0x04` and `0x23`. All these
bus operations are `STRH`. Original profile `+20` is `0x1030` in both
66-byte rows. Cursor advancement, channel order, active mode and actual
native pixel traffic still require a reset-to-display trace; no LCD
model or output milestone is claimed by this inspection.

**CONFIRMED — BINARY:** the configured startup logical value `0x17` (23 decimal)
occurs exactly once in the 25-byte key table, at raw `0xB86FA8`, index
22. Native translation at raw `0xB480B4..0xB480C6` uses
`table[5*sense_index+drive_index]`, giving **sense 4, drive 2**. Drive
byte two at raw `0xB86F8A` is `0x1B`. With the other six sense lines
released, that held contact yields `0x6F` in the seven-bit sense result.
The physical key label is **UNKNOWN**; it must not be called C, End or
Power based on another handset.
Earlier unprefixed references to logical "17" meant hexadecimal `0x17`;
decimal 17 would be `0x11`, which does not occur in this table.

The direct startup check at raw `0xB48348` first opens original tag
`0x17`, gets selector `0x1702`, closes its native handle and proceeds
only if the returned halfword is zero. Original `0x1702` is two zero
bytes at raw `0xADFF40`. Its contact sequence uses `LDRH/STRH` on drive
`0x06000824` and `LDRH` on sense `0x06000820` at raw
`0xB483C4/0xB483D2/0xB483DA/0xB483EA`. Initial scan code at raw
`0xB47DE0/0xB47DE8` independently uses halfword drive/sense accesses
and masks seven sense bits. Raw `0xB478D8`, repeated `0xB489D0` and final
`0xB48F4C` call the startup contact check. Native accepted-mask publication
and passive release at `0x03B48F5C` are documented in
[startup inputs](startup-inputs.md), with virtual input policies and scoped
original-reset evidence. The separate five-byte repeat-scan mask for drive
two is `0x0A`, excluding sense bit four; its purpose must not be
generalized into absence of the separately checked startup contact.

## Future LCD endpoint contract from original instructions

**CONFIRMED — BINARY:** the dirty-rectangle submitter at raw
`0xB4CB5E..0xB4CB68` converts software format **18** into the boolean
one passed to the selected driver; other formats take its zero branch.
Its separate format-17 branch uses the original 16-bit source path.
The driver descriptor at `0x03BBBC4C` selects copied transfer callback
`0x00013B8D` at offset `+48`, backed by raw `0xFD30E8` through native
scatter. This is not an arbitrary host framebuffer address.

The previously inspected probe/configuration/glyph stores are halfword
operations. **Bulk pixel stores also use original 32-bit ARM STM
transfers**, which a future LCD implementation must preserve:

| Transfer branch | Original instruction evidence | Guest data stream |
| --- | --- | --- |
| 16-bit elements, format flag zero | raw `0xFD30F0..0xFD3152`; ARM helper `[0xFCFFFC,0xFD0018)` | Optional unaligned-to-word head and final tail use `STRH` at the data base. Groups of eight pixels use four word stores, preserving the source halfwords. |
| 32-bit upper-aligned 6:6:6, format flag one | raw `0xFD3154..0xFD3198`; ARM helper `[0xFD007C,0xFD00F8)` | Groups of four source pixels become four packed word stores. The tail emits two `STRH` samples per pixel at the data base. |

For the 32-bit source word `p`, the two explicit halfword samples are
`a=(p>>16)&0xFF80`, then `b=(p>>7)&0xFF80`. The bulk helper constructs
the identical little-endian word `a|(b<<16)` before STM. Equivalently,
with components `c0=(p>>26)&63`, `c1=(p>>20)&63`, and `c2=(p>>14)&63`,
the samples are `((c0<<3)|(c1>>3))<<7` and
`(((c1&7)<<6)|c2)<<7`. These are two nine-bit groups aligned to bus
bits 15..7. Packing and order are **CONFIRMED — BINARY**; physical
channel names and electrical pin semantics remain **UNKNOWN**.

The ARM helpers increment their destination register across the word
stores: `data+0`, `data+4`, `data+8`, `data+12`, and onward. They restore
that register before returning, so tail halfwords again target the exact
data base. The checked caller at raw `0xB4B702..0xB4B70E` obtains that
base from descriptor metadata: `0x02480000`. Consequently a single
contiguous 128×160 transfer can generate word stores within
`[0x02480000,0x0248A000)` for 16-bit elements, or
`[0x02480000,0x02494000)` for the 32-bit path. These are derived maximum
access extents for that native geometry, **not** proof of a physical
readable aperture or unrestricted register aliases. A decoder covering
only the exact data address or one 4 KiB page would miss native bulk
stores. Reads at computed offsets, byte writes and word writes to the
selector port are not established by this path.

The 32-bit path brackets its transfer with halfword writes `0x8003`
then `3` to `0x06008058`. On the 16-bit bulk path, shadow `0x0200` at
`0x0315F684` causes calls to original `0x03BBAE9C(1)` and `(0)` around
the word transfer. Those helpers select writes to `0x0600200C` using
bits 4..6 of `0x06000000`. This establishes a native bus-configuration
dependency, not a recovered CPU frequency or permission to synthesize
an initial selector read.

**CONFIRMED — BINARY:** both 66-byte profile rows have entry word
`0x1030` at `+20`. The `0x0773` branch writes it to selector `0x05`,
ORs shadow `0x0200` when set, and additionally ORs `0x8000` for the
32-bit source mode. The `0x0011` branch writes entry selector `0x04`
with the profile/shadow combination and does not add that explicit
`0x8000` bit. The window/cursor routines set shadow `0x0200` exactly
when `x_start&3==0`, `x_end&3==3`, and
`x_end-x_start>=32`. These observed expressions are safer implementation
inputs than assigning unverified controller bit names.

**STRONG INFERENCE — BINARY:** the normal entry mode expects pixels
to progress across increasing software x, then increasing y within
the programmed window. The source test patterns write complete
128-element rows. Independently, the original 8×8 glyph loop at raw
`0xBBB294..0xBBB2C8` traverses successive font-column bytes for one
bit row, then the next bit row; its original font at data pointer
`0x03BBBCDC` has recognizable upright asymmetric glyphs under that
interpretation. Both support x-first row order rather than the earlier
possible column-first interpretation. Actual controller auto-increment,
window wrap, physical panel orientation, mirror direction and channel
order still require controlled native traffic/capture. Register `0x1030`
alone does not prove another controller's documented bit definitions.

A bounded future implementation can therefore model the selected
register, explicit window/cursor writes, mode-dependent halfword/word
pixel ingestion and separately owned bus configuration, while leaving
unknown accesses diagnostic. It must validate the selected ID/profile,
packing, cursor progression and colors before advertising an LCD
capture or native Home. The current endpoint below retains those transactions
and adds only the separately calibrated, explicitly virtual logical projection.

## Guarded probe, native wire capture and virtual logical GRAM

`ot756.lcd.LCDController` implements
`ot756-lcd-0773-gram565-666-virtual-rgb-v3`. Returning probe ID `0x0773` is an explicit
**virtual board policy**: the physically installed controller remains
**UNKNOWN**. Original code selects its first 66-byte profile and performs
initialization, waits, window programming and rendering. No task, graphics
function, resource result or pixel-producing instruction is replaced.

The initial probe is restricted to original `STRH` at `0x03BBAF5E` and
`LDRH` at `0x03BBAF64`, with native caller LR `0x03BBAFAD`, Thumb SVC,
complete original probe/caller bytes and stored bus configuration
`0x06008058 == 3`. The endpoint accepts bounded halfword selector/control
writes and the identified native halfword/word wire forms. Controls have no
general readback: reads other than that exact ID transaction remain diagnostic.
Unsupported selectors, entry words, widths, alignment and bus/mode combinations
fail clearly. Copied helpers require native remap lifetime and complete
live-copy identity against their separately identified external source bytes.

Stored controls, the selected register, counts and a 128-transaction ring belong
to OT-756 state. Counts called `wire_samples` mean **16-bit bus samples,
not pixels**. Calibrated RGB565 entry words `0x1030/0x1230` and paired 6:6:6
entry words `0x9030/0x9230` populate independent logical GRAM. Each known cell
retains raw 16-bit or packed 18-bit components and a separate format tag, so
format switches preserve known content without quantizing 6:6:6 to 5:6:5.
X-first inclusive-window wrapping and source c0/c1/c2 mapped to RGB are
explicit **virtual projection policy**; physical orientation, channel wiring
and controller wrap remain **UNKNOWN**. No image is available until all 20,480
cells have native-written content. Unknown entry words remain diagnostic.
Unvalidated window/cursor traffic retains raw capture but invalidates/withholds
projection until a complete newly validated plane exists. Invalidation clears
known content once, not once per word. A paired pixel commits only after both
samples arrive; projection is withheld during an incomplete pair, which cannot
silently cross selector changes. All plane/format/cursor/count/partial state is
validated and saved independently of host image caches.

**CONFIRMED — NATIVE_RUN UNDER HLE:** `hle-lcd-control-resume` starts at
original reset under the documented memory HLE and virtual board inputs. It
reads the virtual ID once, then executes original initialization and a
full-screen startup transfer. The recorded tree is
`16a52c8b77aceb90df532a17f436548100463ef671c782b8926d63a9dd8bb5e1`.
It records 42 selector writes, 40 control writes and 10,240 native 32-bit data
writes: **20,480 halfword bus samples**. Native controls are
entry `0x1230`, window `0x16=0x7F00` / `0x17=0x9F00` and cursor zero.
The complete immutable trace has **29 distinct word values**: 9,370 words are
`0xFFFFFFFF`, while 1,579 halfword samples are nonwhite under the virtual RGB
mapping. The first differing sample is index 7,099 in the word written at
`0x02483774`, original ARM PC `0x10AA8`. Retrospective projection of those
original bytes shows the ALCATEL startup logo and website text. Its provenance
is original-reset MMIO, distinct from the synthetic calibration below; it does
not establish Home or native task dispatch.

**Correction:** the earlier "uniform white/all-bits-set clear" description
extrapolated from the bounded summary's final 128 transactions. A new complete
stream-to-GRAM assertion exposed that error. The unchanged full trace, first
differing transaction and retrospective image are retained in ignored
`lcd-pixel-calibration/native-first-frame-correction.json`. Physical panel
orientation/wrapping/channel order remain separate, unresolved claims.

The recorded run stops at the then-unadmitted display-on selector write
`0x03BBAE82`, LR `0x03B4B4E1`, SP `0x29AC`, Thumb SVC. Binary review of
`[0x03BBAE7C,0x03BBAE98)` and its profile-pointer literal at `0x03BBAE98`
shows selector `7`, followed by halfword data at `0x03BBAE92` equal to
profile `+22 | 0x33` (`0x0037` for this first profile). That exact original
routine is now admitted as stored control traffic. Original-reset calibration
setup subsequently observes the original epilogue `0x03B4B532` after that
control write and native display-on flag retirement. Physical display-enable
effects remain unmodeled. Later continuation results belong in [status](OT756_STATUS.md).

**CONFIRMED — CONTROLLED NATIVE ROUTINE FIXTURE:** after original-reset driver
initialization, original `0x03B4B536(x,y)` sets the logical origin and original
`0x03B4B60A(source,width,height,stride_pixels,format_flag)` performs the blit.
The fifth argument is at entry `[SP]`; flag zero selects the native 16-bit path.
Manual API entry, isolated SVC stack/return sentinel and synthetic source pixels
are explicit fixture arrangements, not boot/UI results. No graphics function
or row loop is replaced. Full 128×160, padded 36×3/stride-40 and halfword-aligned
36×2/stride-40 cases emit respectively 20,480, 108 and 72 exact source samples.
Native word/halfword counts are 10,240/0, 48/12 and 32/8. An odd-width 35×2,
stride-36 case additionally validates the unpaired `0x1030` entry, with
32 word and six halfword stores. Native row loops skip padding, program inclusive
windows and emit low/high word halves in source order. These checks support the
virtual logical projection; they cannot observe the physical controller's
internal cursor.

Flag-one native API fixtures also validate original upper-aligned 6:6:6 packing:
36×3/stride-40 at entry `0x9230` emits 216 exact samples through 108 word
stores; 35×2/stride-36 at `0x9030` emits 140 through 64 words and 12 halfwords.
Both original paths bracket their transfer with copied halfword writes
`0x8003`, then `3`, to `0x06008058`. Concatenating the two nine-bit sample
groups gives the original 18 component bits. This proof covers bulk, tails,
padding omission and source order without a host renderer replacement.

The LCD checks passed **73 tests**: 67 component checks and six
external original-API fixtures. The optional fixtures require only
`OT756_FIRMWARE`, without C, vector-finder or ignored-capture dependencies.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_lcd.py -q
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_lcd_native.py -q
```

The separately labeled synthetic calibration image and native startup-frame
trace replay are ignored runtime artifacts. Neither image is a manufactured
Home screen. Physical panel scanout remains unverified; no full Home or native
task-dispatch milestone is claimed by these calibration results.
Bounded initialization tables, backing identities and remaining projection
requirements are recorded in ignored
`artifacts/devices/alcatel-ot756/hle-investigation/lcd-endpoint-contract.json`.

## Reproduction and validation

From the repository root, with the editable environment installed:

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\OT756\your-original-image.bin'
.\.venv\Scripts\python.exe scripts/inspect_ot756_resources.py $env:OT756_FIRMWARE --output artifacts/devices/alcatel-ot756/resource-inventory/resources.json
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_resources.py -q
```

The focused resource checks passed **42 tests, 2 skipped** on 2026-10-16 with the
supported external image: 35 synthetic/CLI checks, three binary inventory checks
and four native routine fixtures passed; two symlink cases require Windows
symlink-creation privileges. An unset `OT756_FIRMWARE` skips the seven
external cases; an explicitly missing or unsupported input fails. This
result does not validate reset-to-Home, a display, input, games, settings
persistence, or any existing handset. Runtime metadata belongs under ignored
`artifacts/devices/alcatel-ot756/`; no firmware payload is packaged.
