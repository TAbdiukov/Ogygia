# OT-715 key-tone parameter resource

The October 7 [immediate held-C repair](ot715-c-key-sound.md) changes only1709
row0 to an explicitly approximate acoustic model fit and preserves the original
packer/transport.1708 remains zero. The historical investigations below record
the preceding silent rows and their native ownership evidence; those zero values
are not recovered physical calibration.

The preceding default OT-715 compatibility profile supplied **one seven-byte zero row
for each of resources1708 and1709**. This is **PROVISIONAL missing-data HLE**, not recovered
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

**UNKNOWN:** the erased rows' real values, physical gain/envelope meanings,
and additional row counts. Zero does not establish a recovered
mute encoding. The separate silent audio endpoint remains responsible for
any supported lifecycle; this row grants no new DSP command permission.

## Bounds and validation

`KeySoundResourceGuard` checks the active exact-image factory profile,
synthetic tag17 record, seven-byte extent and original selector, table,
wrapper, literal, load, packing and store bytes. Value access requires the
original Thumb SVC wrapper/caller and sound-global register context, selector0
or1, the selected table's row0, and state0 or the raw-verified state3 path. It observes the original
row pointer and resulting stores. A completed use clears its authorization,
allowing later legitimate key feedback through the same original routine.
Length queries alone do not authorize a value read.

Other rows/tables, wrong callers, altered resource/code bytes, changed pointers
or changed output stop explicitly. Adding seven bytes grows the aligned
tag17 record by eight bytes; later synthetic records are relocated and
remain word-aligned. The1702 word's address/length within tag17 is unchanged.
Existing live snapshots must not receive an in-place record replacement
with stale resource pointers; reset constructs the coherent new layout.

The initial resource1708-only validation of
`tests/test_ot715_key_sound_resources.py` passed **18 tests, no skips** with
the external firmware. Positive tests execute the original selector branches,
wrapper/getter, byte loads, bit packing and stores twice for states0 and3,
then verify native length7 and unchanged mapped NOR. Only the existing
isolated resource fixture's uninitialized RTOS mutex boundaries are stand-ins;
message retrieval precedes the tested entry point. These tests do not claim
full sound lifecycle or completed menu navigation. Negative tests cover
unsupplied rows/table, unauthorized getters and modified contracts; layout
checks cover existing sound, panel and clock word alignment. No LG regression
run was repeated for this OT-only change, per the user's requested workflow.

That initial combined key-row and sound-resource/feature selection passed
76 tests with no skips. Its factory-resource ABI selection separately
passed 49 tests, including all typed lengths and alignment checks. Current
alternate-row/lifecycle validation is recorded below.

Full reset and UI progress are recorded separately in
[OT715_STATUS.md](../../../OT715_STATUS.md).

The integrated reset `artifacts/devices/alcatel-ot715/ot715-board-irq-reset` later reaches the native
SIM-warning screen. Physical Select at 14041 produces exactly one 1708 getter,
seven-byte load/packing observation and completed parameter row. The next
explicit stop is at 14122 on the generated key tone's stream setup packet
`0437 0001 1CBA 0000 04F5 1388 0100 00FF`; no new sound lifecycle permission
was supplied by this resource change.

## Held C and alternate row, October 5

The reported held-C failure was reproduced with physical contact `back` from
Home. Its checkpoint came from an uninterrupted fresh reset in the same
diagnostic run; it was not a historical fixture or a patched guest state.
Artifacts are under `artifacts/devices/alcatel-ot715/held-c-20261005/`.
The short C press selected1708 row0 at phase9544. Holding the contact let the
original driver publish long event1681 at `03C0A968` on phase10976. The
original UI key consumer selected the alternate generated tone via
`03C02D8C(1)` at phase10977, with return address `03C0A543`. Sound task19A0
then reached the original `03C04B78` consumer and missing1709 getter.

The raw image confirms that `03C02D8C` accepts only selectors0/1 and copies
that selector into byte16 of its original queued message. `03C04B8A..8C`
reads it into0307EB8C. `03C04BC4..CC` takes selector0's row from0307EB8D;
`03C04C14` takes selector1's row from0307EB8E. Both use the original
halfword identifiers1708/1709 at03C4652C and the same seven-byte packer.
Decompiler output omits the alternate selection; the binary establishes it.

The compatibility adapter now supplies only1709 row0 using the same explicitly
provisional zero calibration as the existing silent1708 path. It verifies
the live selector against the requested identifier, selected row, original
wrapper/caller, per-table pointer and final packed bytes. Changing selector
between authorization and consumption stops; the1708 pointer cannot stand in
for1709. Other rows, unknown fields and altered bytes still stop. The original
key dispatch, sound request, queue, START/CONTROL/DATA/STOP/RELEASE and IRQ
paths continue to execute; this change adds no universally successful DSP
reply or rendered key-tone audio.

The first carousel held-C attempt also exposed a separate setup guard:
an original cancelled previous tone left eight bytes in its owned FIFO.
The existing START guard already recognized that exact cancelled prefix, but
the pre-START cancellation observer required a newly empty `(0,0,0)` ring.
Both now use the same bounded origin predicate: a fresh ring, the terminal
tone's empty ring at its retained cursor, or the cancelled tone's exact
allocation/cursor/remaining bytes with matching cancellation and terminal
generation. All caller/task/code/clock/queue and completion checks remain.
This permits the original replacement setup to cancel before START without
inventing B7, STOP or a new audio owner.

The focused resource/factory/pre-START selection passes **116 tests, no
skips**, including original selector0/1 and state0/3 execution; original
setup, cancellation and RELEASE at cursors0/14/500; and changed allocation,
generations, prefix bytes, amount and cursors. These are component checks;
full physical-input results are recorded separately below.

## Rapid input and original transaction ordering

Fresh-reset Home followed by rapid physical OK/C contacts exposed additional
native orders that the preceding strict endpoint did not represent. The
original sound message1918 reached `03C045C2 -> 03C02ED4 -> 03C029E2` after
START completed and before CONTROL. Its original signed resource1700 load,
copied `0243 E100` parameter and return configure that live request. A separate
one-use `started_configuration` token records only the actual delayed copied
parameter completion. It does not retire the stream or grant a B7, STOP,
RELEASE,1919 cleanup or acknowledgement.

Original `03CD8624` can then arm a new native state1 setup while the previous
CONTROL is pending or has just completed, before any DATA. The exact original
callback task1B20, return `03CB515B`, next request byte, packed-row generation,
clock ownership, action6 and allocation/cursor/FIFO bytes authorize this
bounded replacement. A later original START may replace that preceding
request with the existing unconsumed prefix. `discarded_before_data` records
only that actual replacement START; real STOP/RELEASE/reply counters are not
invented, and no source bytes are appended twice.

More rapid input can cancel the newly armed state1 setup before that START.
In the observed route, DSP START/CONTROL still belong to request2 but the
native driver now owns request3. Original `03CD86AA` state1 cancellation arms
state8 and the original dispatcher really sends STOP, followed by RELEASE
and1918 configuration. The endpoint retains both identities under the
previously validated setup witness: DSP reply identity remains request2,
whereas native cancellation/cleanup use request3. Only the actual STOP
counts as cancellation. The next1918 token requires the native counter4;
its copied delayed parameter supersedes the stopped generation. Changed
caller/task/code, generation, request, ring or prefix still stop explicitly.

No guest branch was changed in these reproductions. One diagnostic-only
continuation temporarily disabled the cancellation observer to inspect the
next native STOP blocker; it was used to establish the requesting code and
packet, never as a successful validation. Production continuation and the
following physical-input checks kept all compatibility guards active.

The uninterrupted fresh reset in `held-c-20261005/final-v2/` used SIM present,
default deterministic work/timing, a fresh isolated NOR file and the external
firmware hash above. Its genuine Home checkpoint was created only after native
startup RELEASE. Independent continuations establish:

| Physical sequence | Result |
| --- | --- |
| OK40 phases, release80, C3000, release200 | Carousel held-C passes, including original selector1/resource1709 packing; native stream reaches idle. Diagnostic continuation wall15.149s. |
| Eight alternating OK/C contacts, hold20/release20, then settle500 | Passes from the same fresh-reset Home checkpoint after the ordering fixes. Native burst admission accepts3 observed OK presses and packs5 rows; START2/CONTROL2/DATA2/STOP2/RELEASE2, B7/ack1 and one actual cancellation/supersession finish idle. Diagnostic wall5.904s. |
| C held at Home | Crosses original1709 packing and the separate native radio/reset DSP0134 transport completes at phase11018 under its exact source/caller guard; see [radio reset evidence](ot715-dsp-radio-reset.md). |

These instrumented continuation times are not boot-throughput benchmarks or
physical timing claims. A short burst need not become sixteen accepted guest
key events: the original driver retains its own input admission policy.

Focused original-instruction replacement and state checks pass29 tests with
no skips. They cover CONTROL completing before/after setup, actual START
replacement, unchanged prepublished bytes, state1 cancellation of the preceding
transport, delayed copied configuration, both request identities, negative
ownership/code cases and pending-token save/load, including both retained
request identities before real STOP. The preceding broader sound/factory/state
selection passed 387 tests, no skips, in133.59s; the additional cancellation
roundtrip was added after that collection and belongs to the separate29-test
rerun (15.44s), rather than a claim of one combined all-green full suite.

## Save-state boundary

The1708/1709 correction originally used OT adapter version2. The current
[170C extension](ot715-seq-factory-flags.md) uses version3 and preserves these
one-use lifecycle witnesses and compact MMIO history. Old OT version1/2
archives embed native pointers to preceding synthetic layouts;
they reject before a candidate phone is constructed or live CPU/RAM/NOR is
changed. Start from reset rather than translating those pointers. Persistent
NOR settings/deltas are unchanged. LG and shared archive versions remain1.

At this historical archive checkpoint, elapsed CPU work pacing was optional
and its enabled selection was recorded in configuration. It is now the default
following the [native input-starvation correction](ot715-game-responsiveness.md).
Timing identities still must match at load; this does not relax key-tone guards.

The separate native IRQ-gate read filter was default-off at this checkpoint;
the [validated filter](ot715-native-irq-gate-read-filter.md) is now enabled by
default for supported OT firmware. Its configuration identity remains strict.
Runtime counter/bus/trace bindings
are excluded; capture drains real buffered reads and saves integer nesting,
and restoration rebinds that saved depth into a fresh scalar. Explicit full
tracing remains on the ordinary callback route after load; an absent trace
remains absent. The state selection separately passes 15 tests, no skips,
in13.07s, including original low344/348 loads, buffered depth2 before capture,
restored depth2 followed by native depth3, retained history/pending IRQ/mask,
zero timer advancement, strict booleans and explicit trace bindings.
