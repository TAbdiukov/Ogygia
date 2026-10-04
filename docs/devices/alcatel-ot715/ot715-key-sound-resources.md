# OT-715 key-tone parameter resource

The default OT-715 compatibility profile supplies **one seven-byte zero row
for resource1708**. This is **PROVISIONAL missing-data HLE**, not recovered
audio calibration. Original firmware selects the table and row, obtains its
pointer through the original resource wrapper/getter, reads all seven bytes,
packs the sound parameters and continues its own sound state machine. There
is no replaced GUI routine, forced sound return, fabricated completion or
direct mailbox write in this resource adapter.

The boundary was observed after a physical Select contact reached the
original UI key event at tick12041. The original sound task then requested
1708 at03C215BC on tick12042, through caller03C04C23. That runtime observation
establishes the path's use for key feedback; it does not recover the erased
factory row or its physical acoustic properties. Generic and LG-specific
production code are unchanged by this adapter.

## Binary evidence

Physical addresses refer to the external original image with SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.

**CONFIRMED:**03C04B78 handles the sound message. After native ownership and
state retrieval,03C04BB2 selects the parameter path for state0, or for
state3 when the cached flag0307EBE1 is3. Byte0307EB8C selects the halfword
resource identifier from the original table03C4652C: selector0 is1708 and
selector1 is1709. Selector0 takes its row index from byte0307EB8D. The
observed selector and row were both zero.

03C04C1E calls03C21880. Its original wrapper calls the resource getter and
returns at03C04C22.03C04C24..28 calculate seven times the selected row and
add the resource pointer.03C04C2A..68 execute seven unsigned byte loads,
bit packing and stores:

| Output | Native expression from row bytes b0..b6 | Zero-row value |
| --- | --- | --- |
| Halfword0307EBFC | `(b4 << 12) OR ((b5 & 7) << 9) OR ((b0 & 15) << 5) OR 3` | 0003 |
| Halfword0307EBFE | `(b1 << 9) OR ((b0 & 15) << 5) OR 2` | 0002 |
| Halfword0307EC00 | `(b2 << 6) OR (b3 & 63)` | 0000 |
| Halfword0307EC02 | Original immediate62 | 003E |
| Byte0307EBA2 | b6 | 00 |

The first four stores truncate to their native halfword width. The original
decompiled function omits some selector branches and describes downstream
03CD8938 as an unconditional zero return; the raw image contains allocation
and a conditional return there. These decompiler artifacts are not used to
skip sound processing.

**UNKNOWN:** the erased row's real values, physical gain/envelope meanings,
additional row counts and table1709. Zero does not establish a recovered
mute encoding. The separate silent audio endpoint remains responsible for
any supported lifecycle; this row grants no new DSP command permission.

## Bounds and validation

`KeySoundResourceGuard` checks the active exact-image factory profile,
synthetic tag17 record, seven-byte extent and original selector, table,
wrapper, literal, load, packing and store bytes. Value access requires the
original Thumb SVC wrapper/caller and sound-global register context, selector0,
row0, and state0 or the raw-verified state3 path. It observes the original
row pointer and resulting stores. A completed use clears its authorization,
allowing later legitimate key feedback through the same original routine.
Length queries alone do not authorize a value read.

Other rows,1709, wrong callers, altered resource/code bytes, changed pointers
or changed output stop explicitly. Adding seven bytes grows the aligned
tag17 record by eight bytes; later synthetic records are relocated and
remain word-aligned. The1702 word's address/length within tag17 is unchanged.
Existing live snapshots must not receive an in-place record replacement
with stale resource pointers; reset constructs the coherent new layout.

`tests/test_ot715_key_sound_resources.py` passes **18 tests, no skips** with
the external firmware. Positive tests execute the original selector branches,
wrapper/getter, byte loads, bit packing and stores twice for states0 and3,
then verify native length7 and unchanged mapped NOR. Only the existing
isolated resource fixture's uninitialized RTOS mutex boundaries are stand-ins;
message retrieval precedes the tested entry point. These tests do not claim
full sound lifecycle or completed menu navigation. Negative tests cover
unsupplied rows/table, unauthorized getters and modified contracts; layout
checks cover existing sound, panel and clock word alignment. No LG regression
run was repeated for this OT-only change, per the user's requested workflow.

The combined new key-row and existing sound-resource/feature selection passes
76 tests with no skips. The shared factory-resource ABI selection separately
passes49 tests, including all typed lengths and alignment checks.

Full reset and UI progress are recorded separately in
[OT715_STATUS.md](../../../OT715_STATUS.md).

The integrated reset `artifacts/devices/alcatel-ot715/ot715-board-irq-reset` later reaches the native
SIM-warning screen. Physical Select at 14041 produces exactly one 1708 getter,
seven-byte load/packing observation and completed parameter row. The next
explicit stop is at 14122 on the generated key tone's stream setup packet
`0437 0001 1CBA 0000 04F5 1388 0100 00FF`; no new sound lifecycle permission
was supplied by this resource change.
