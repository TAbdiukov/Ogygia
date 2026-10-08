# Virtual RF resource profile

The user authorized reconstructing enough radio data for the existing offline
DSP implementation to support the native resource lifecycle. This is an
explicit **virtual board policy**, not recovered factory calibration or a
working GSM radio. It is separate from the acoustic C-key recording and the
sound-model fit. No RF magnitude is inferred from that recording.

## Failure and native ownership

The previous tentative task field `3024=0` reaches the native initializer
`03CB8D9A` through `3619` and `2626`. Its low-nibble test at
`03CB8E16..03CB8E1E` returns before opening tags 20, 21, 22. Their cached handles
at `030986B4/B6/B8` therefore remain reset zeros. Shutdown nevertheless calls
`16F66` to release them. The first release consumes the unrelated tag 10
handle 0; the second returns `10003420`, then the native error path reports
`20/B420` and enters `03C25118 -> 03C25174`. This also prevents the worker
from dispatching the queued C-key setup. See the original
[reset investigation](ot715-dsp-radio-reset.md) for the preceding captures.

The virtual profile uses `3024=01`. Original channel-list code interprets this
as one group, channels 1..124. It is a minimal nonempty virtual group chosen to
exercise the existing native initializer. It is not a claim about the real
board's band mask, RF conformance, registration, or electrical calibration.
Native opens, descriptor allocation, reference counting, getters, copies,
callbacks and releases execute; no handles or success statuses are fabricated.

## Data provenance

All firmware observations below refer to the external six-MiB image SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The firmware itself and runtime captures remain outside commits.

| Category | Observation | Inference / confidence | Affected code |
| --- | --- | --- | --- |
| `firmware_observation` | Original tag 20 compiled kind 1002 metadata at 03F0C0D4 has 13 fields, offsets 4..60; tag 21 at 03F0C0FC has 33 fields, offsets 4..3316 | Exact layout and lengths, high confidence; no physical values recovered | `radio_resources.RADIO_METADATA/RADIO_INDICES`, factory record builder |
| `firmware_observation` | Physical tag 22 kind 1001 payload at 03AF3168 exists; original metadata at 03F0C174 has offsets 4, 5, 21, 38 | Data and index are split records. This is not compression | Factory second directory-walk continuation |
| `firmware_observation` | Native tag22 join retains data owner03AF316C while its index search follows the physical directory's tail link | The current linked virtual tail ends at original03C00A14, exposing existing metadata without a register redirect | Original traversal; no replacement tag22 payload |
| `firmware_observation` | Original getters return 2200=`07` (one byte), 2201=16 FF bytes, 2202=16 FF bytes plus 00 (17 bytes). Invalid 2203 rejects | Original byte 07 retained; its physical meaning and the wider FF fields are not treated as calibrated values | Original native record and ABI, unchanged |
| `model_fit` (virtual board policy, independent of acoustic source) | The supplied image has no linked 20/21 data; native consumers establish table extents, count encoding and sentinels | Explicit approximate offline storage, low confidence in physical meaning | `RADIO_FIELDS`, task3024 |
| `firmware_observation` | CB91BE/91C8/91CE derive copy counts from the first LE halfword's high byte. Count zero allocates a real native bucket but copies nothing. Later CB994C/64/7C -> CDB44C -> 14B10 reads that allocated header again | Zero count is unsafe here: the stale heap header A840 requests 168 words and causes native 20/B801 before Home | 2100/2104/2108 virtual header and native transport |
| `model_fit` (virtual board policy) | A header-inclusive count of 1 initializes the allocation through the original copy; no coefficient payload follows | Explicit LE word 0100 (bytes 00 01). Count/ownership are proved; command low byte 00 is a virtual placeholder, not a recovered DSP opcode | Header-only 2100/2104/2108 lists and scoped offline calibration transport |
| `firmware_observation` | CC158C initializes flags from the default byte, then reads exception indices starting at that same byte; CC1606 tests FFFF before native table indexing | The 00 first byte also selects exception 0: flag 0 becomes 1, other 44/128 flags remain 0. FF skips later exceptions; FFFF terminates empty bindings | 200A/200B=`00` plus ten FF bytes; 200C=ten FFFF halfwords |
| `firmware_observation` | CC88A4 builds 180/158/180/180-byte filter records: 5A5A/index 0 +88 words; 4F5B/index 0 +77 words; 5A5A/index 1 +88 words; 5A5B/index 1 +88 words | Original headers, selector indices and copy extents are confirmed. DSP electrical effects and coefficient laws remain unknown | Native copied 2102/2106 filter data and bounded offline transport |

Other 20/21 storage uses zeros of the exact original field lengths. These are
declared virtual approximations, not evidence that hardware coefficients were
zero. Native copied 2102/2106 arrays and pointer consumers retain their original
units and byte order. Filesystem resource 2300 remains a distinct native read;
it is not aliased to a tag 21 field.

The appended records occupy64 and3320 bytes. Existing2336 bytes plus these
records total5720 bytes. As of2026-10-07 the complete virtual directory is at
03FFE014 in the protected final8KiB NOR ARRAY view. Tag20/21 nodes are at
03FFE934/03FFE974; pointer guards derive them from the current base and fixed
record offsets. The original incoming link and final compiled-metadata link
allow both native walks without a register redirect. A20-byte header validates
the complete bounded payload through the original checksum/store instructions;
it is explicitly virtual data, not recovered RF calibration. Physical NOR,
tag22, compiled metadata and code remain unchanged. Earlier04000000 captures
and erased-header observations are historical. See
[current factory layout](ot715-factory-resources.md) and
[native battery classification](ot715-virtual-battery.md).

## Protection and state compatibility

Structural validation binds the exact image, live code, index metadata, record
extents, typed immutable fields, and the original RF initializer caller/output
contracts. Unknown consumption remains visible. These checks validate the data
boundary; they do not skip the supported RF open or teardown route.

Populated 2117 and 2009 pointers follow original DSP packet producers. The earlier
null-pointer-only offline omissions do not apply to initialized data. Any
additional packet behavior needs evidence from the original producer and
separate bounded transport support.

The first zero-count prototype reproduced a distinct initialization failure:
all 44 synthetic 20/21 getters completed and real owners 29/30/31 existed, but the
allocated 2100 buffer retained heap bytes. Native queue entries had lengths
1,0,0,168, requested 169 words, and the empty 127-word FIFO rejected them. This
was not a stalled FIFO drain or a missing filesystem 2300 record. The corrected
header must be copied by native code; clearing the host-visible heap or forcing
the allocator result would hide the actual dependency.

The header-only calibration publication contains two transmitted halfwords
`013A,0100` but four native queue descriptors of lengths 1,0,0,1. The zero-length
entries are direct 211B then 211C records; they emit no opcode 0000. The native
publish strobe therefore counts four commands (`0104`), not two halfwords.
The allocation/copy/publication reservation retains original source ownership
across queue reuse. Bounded TX completion uses the existing virtual transport
delay; it provides no DSP RX, radio status, guest callback or fabricated handle.

The following 90-word filter publication is an independently initialized native
record from 2102, not another stale heap header. Its ROM-created 5A5A header,
index 0 and 88 copied coefficient words are within the 127-word FIFO. Coefficients
are virtual zeros; the original structural header and copying are retained.
The other three native filter formats have equally bounded lengths. Their
transport is separate from interpreting physical filter behavior.

The final callback in this initialization sequence is `03CC8A0F`. Original
`146A6 -> 142EA` initialized the two-word FE template at `0309807C` (native
template offset `4A5`). The producer `16558..1658E`, reached through
`03CC8A0E -> 03CDB78C`, queues two words and packs the second as
`((u8[030959E1]&15)<<11) | ((u8[030959DE]&7)<<8) |
((u8[030959DD]&7)<<4) | (u8[030959DC]&7)`. The observed publication is
`02FE,0A11`. Field units and the electrical meaning of these packed bits remain
unknown; they are original firmware output, not values inferred from the
acoustic recording.

After this producer, the original caller reads cached resource 2008 at
`03097720`. Its virtual zero byte skips the distinct `03CD6378` branch. The
outer `03CB8CE2` routine invokes the sequential callback table at `0309396C`;
for the selected virtual group, its entries are `03CB994D`, `03CB9959`,
`03CC8975`, `03CC8981`, `03CC89F7`, `03CC8A0F`. The final compiled entry at
copied address `030E3380` agrees with original ROM file offset `53DF50`; the six
compiled filter callback entries begin at `030E336C` / file offset `53DF3C`.
After the final callback, `03CB8CFE..03CB8D08` decrements the callback count,
then `03CB8D3C..70` installs callback `03CB8C97` and schedules native frame work
at current+2 through `03CDB0DC -> 16828/81FC`. These branches do not register,
read or wait for an FE receive opcode/status. The subsequent `03CB8C96` callback
disables the frame-control bit through `16CA4 -> 5900`, frees the copied
calibration/filter buffers, and returns. This establishes the narrowly scoped
TX-only continuation for the current virtual 2008-zero profile, not FE physical
semantics or support for other branch selections. Later unknown RX requests
remain observable unsupported behavior.

### Calibration prelude and radio activation

The fresh v9 reset capture completes the first four native RF transfers, then
publishes `0B37,F008` plus nine zero words and `0115` at phase 3681. Its source
queue contains 11 words at `03098808` and one at `0309776E`; the original factory
block producer and existing activation source checks still apply. The earlier
calibration prelude already transmitted `013A,0100` at phase 3545. The native
activation routine therefore omits another `013A` rather than queuing an audio
startup request. Native clock references are radio-only (`03094FA4/5=00/01`,
`0307EB6C=1`), stream state `03098714=0000`; audio parameters 8300/E100 are
configured, but no startup stream has been published. This is a split radio
prelude, distinct from both earlier combined radio-first activation and the
audio-first `WAKE_START` sequence. Packet shape alone cannot establish audio
history. These observations do not authorize an invented audio wake, merged
transaction, or changed receive/completion response.

The original `163C2` producer queues the 11-word factory block; `132AE` queues
0115 and calls `03CC199C(6)` for the radio clock reference. Neither polls DSP
status. The outer `03CC053C` continuation stores callback `03CC02E3` at
`03093968`; `03CC0556` schedules native frame work through
`03CDB0DC -> 16828`. The preceding `14122 -> 16C72 -> 2F958` path configures
native IRQ/timebase state, without reading a DSP reply. This supports the same
bounded TX completion as the existing activation transaction. Admission needs
the exact completed calibration packet/source-generation sequence and the
radio-only clock flags, alongside the existing factory block, native source
and activation-code proofs. Aggregate completion count alone is insufficient.
The later `03CC02E2` callback is a separate boundary: populated 2117/2009
requests or any new RX behavior need their own producer/consumer evidence.

### Populated configuration pointers

Fresh v10 completes the split activation, then reaches `0231,0000` at phase
3704. The original `13802 -> 131BC` queues two words from template offset FC,
returning to 1380B, with outer caller `03CC0347`. `137EE` packs its parameter as
`(u8[03094804]<<15) | u8[field2117]`, truncated to 16 bits. The current virtual
field is one zero byte and the observed native flag is zero. The alternative
8000 parameter is not established by this capture.

Original `1610E` reads the first LE halfword of the four-byte 2009 field, uses
its high byte as a total-word count, and queues the direct field pointer. The
virtual zero count is a genuine zero-length descriptor, not a zero-size heap
copy or stale-header read. `16116/16128`, reached from `03CCA2DF`, queues it at
04000932. There are two native descriptors, but only the two template words
at `0309792A/2C` are transmitted; the strobe counts two commands (0102).
Populated pointers do not use the earlier null-pointer-only omissions.

The preceding `03CC032E -> 03CDB57C -> 167F0` thunk queries the original
12-byte timer object at `03098680` through `2EEB8 -> 03C37B32`. Its comparison
is local timer state, not DSP receive status. `03CC0346` selects callback
`03CC02B9`, and `03CC0358..62` appends it to the original completion ring at
`03093E7C` with producer index `03093E78`. The worker's empty-RX path
`C6A4 -> C7AA -> C876`, then `C7DA..C872`, drains these callbacks without
receiving a DSP opcode. This establishes a native TX/frame-completion contract
for the observed zero-field configuration. No host callback, DSP reply or
physical RF effect is inferred from that contract.

The native `03CC02B8` cleanup fills 70 zero halfwords, then 548 FFFF halfwords
and the first sentinel. Its exact 1238-byte extent agrees with the original
`03CC0388` allocation of 4D6 bytes; `16D88 -> C674` establishes halfword units.
The inactive-stream `03CD87DA` branch returns directly through `03CD8854`.
Standalone zero-count 2009 does not publish an empty DSP packet: original
`63AA..63AE` skips the header/strobe when there are zero words, and
`6294..629E` clears native counts during the next service. No empty-command
success policy or arbitrary timeout is needed.

The fresh v11 capture completes this exact populated configuration at phase
3706, then reaches the ordinary eight-word startup request at phase 3736.
The observed request is `0437,0001,1CBA,0000,04F5,1458,0000,00FF`, with four
halfwords each from `03093FA4` and `030979EE`, native audio/radio references
`01/01`, and the original action6 frame deadline. This establishes a distinct
calibration-before-audio ordering. It does not authorize forcing the older
null-pointer omission counters or adding an artificial wake command.

`RadioTransportGuard.calibration_start` admits this ordering only with the
retained exact five completed publications, source generation 1, copied-header
owner, single-use FE/configuration reservations, paired configuration frame and
1238-byte allocation, and the completed twelve-word factory activation. The
native null-pointer omission counters must remain zero. The existing combined
thirteen-word activation and audio-first wake paths retain their earlier rules.
Every common startup source, driver, clock and action/deadline check still
applies. Original startup instructions are checked afresh against the external
image. During the delayed transfer, retained publication history remains valid
after native callbacks free their RF buffers; requiring stale live allocations
would misrepresent their actual ownership lifetime.

This is a data/lifecycle repair plus support for observed native TX ordering.
The emulator does not advance guest callbacks, manufacture an audio request or
set a radio-success reply. Startup DATA, B7, acknowledgement, STOP and RELEASE
retain the existing sound protocol and virtual playback deadline.

Saved-state configuration identifies
`ot715-virtual-rf-header-only-coefficients-v2`. Older 3024-zero graphs are rejected
before constructing a candidate or retiring live audio, because substituting
new directory records cannot repair cached guest ownership. Restored current
records and original consumer code are checked before installation.
RF node positions are fixed by the constructed record layout for both ordinary
and virtual-cable profiles. Jointly relocating a record and changing archived
metadata cannot introduce a new owner. Original tag 22 data, index metadata
and directory/getter instructions are checked against the external image,
independently of restored expected-byte caches.
Before the first getter, actual native tag20/21 descriptors already establish
copied-wrapper ownership; zeroing an archived read counter or pointer cache
cannot bypass that code check. A retained active RF transaction also preserves
the declared two-virtual-tick completion delay. Enlarging both the saved delay
and its due time cannot redefine that contract. This restriction belongs to
the active RF reservation; unrelated completed history does not constrain a
different mailbox transaction's configured delay.

## Validation

Fresh reset capture v12 completes the observed five RF publications, split
factory activation and ordinary startup sound through original release. Home
is reached. Holding physical C then runs original radio reset0134 and closes
real tag20/21/22 handles 29/30/31, each with native reference count 1; the
descriptor releases return zero and leave their entries empty. The old
10003420/B420 fatal cleanup does not recur. The sound worker receives the queued
C setup next. The report confirms unchanged production source throughout and
explicit host capture volume 1.0.

This establishes the virtual radio resource lifecycle repair. Fresh menu capture
v16 separately completes the C cue's START/CONTROL/DATA, B7, acknowledgement,
STOP, RELEASE and 1919 cleanup, with 2,999 finite nonzero PCM frames. That menu
route retains the radio reference and is not a shutdown test. Complete power-off
was a separate boundary at this checkpoint; later [shutdown validation](ot715-shutdown.md)
covers the original final transaction and power removal. Full regression
is excluded at the user's request. The final source's selected publication,
wake/release and RF retained-state group passes 88 tests with zero skips in
55.13 seconds. It includes pending first C START save/load, both RF timing and
pre-getter native-owner checks, and genuinely observed preemption/cancellation
orders. The latest independent C/RF archive group passes 37 tests with zero skips
in 75.92 seconds, including host Reset during pending DATA and active synthesis.
Earlier resource/transport compatibility groups
overlap these invocations and are not added into a full-suite count.

The later Home file request uses a separate audio-only wake after RF retirement:
three original queue entries publish nine words, with strobe0103. The scoped
MelodyStream origin preserves original A307 data and completed startup history;
it does not reactivate radio or reset startup counters. Its exact producer,
ownership, native cancellation and saved-transfer selection passes 62 with zero
skips (75.77 seconds). Existing melody, radio-activation and DSP-boot compatibility
passes 103 with zero skips (211.54 seconds). See the
[C-key route evidence](ot715-c-key-sound.md#separate-post-cancellation-file-wake)
for the distinction from the canceled immediate cue.

Fresh Home capture v18 observes the actual0103 wake publication, eight original
file DATA packets, decoded-score B7 deadline/ACK, STOP, RELEASE and1919 cleanup.
The later file submits67,294 PCM frames and reaches idle; the earlier1709 cue
remains genuinely canceled before DATA. No trap/fatal occurs during the bounded
tail. This validates post-RF audio teardown without manufacturing completion
or claiming powered-off hardware. The current no-SIM held-C warning route also
closes real RF handles29/30/31 with native status0 and completes the separate
request2 file lifecycle, with no immediate-cue PCM.

On 2026-10-07, completed RF and sound history gained a bounded terminal archive
lifetime. Original `C252CC` preserves RAM at `5000..CDB8`, overwriting copied
driver code. After the fully validated native power command commits, five exact
completed RF publications may retain their typed source history without requiring
those retired bytes to remain executable. High-ROM code, resource data and every
copied-code byte outside that span remain checked. Pending or unfinished transfers,
early shutdown and a forged terminal owner gain no exemption. A retained file
origin and a completed key cue additionally require their idle completed lifecycle.
Restoring a powered-off graph closes its fresh host sink without presenting any
remaining cue tail.

Eleven isolated rich-history archive checks pass with zero skips (26.34 seconds
on the final restore path). They execute the original terminal copier and power
store, then use the real archive APIs with RF, canceled-C/file and completed-key
history. This is fixture validation, not a physical-input boot claim. The focused
radio transport/start, melody-wake, C-state and retirement selection covers 169
current cases with all passing after one expected diagnostic correction: damaged
2117 data now rejects at the earlier factory-integrity check. The composite ledger
preserves the initial 168-pass/one-failure invocation and its one-case correction
in `c-button-drum-20261007/analysis/retired-history-validation.json`.
