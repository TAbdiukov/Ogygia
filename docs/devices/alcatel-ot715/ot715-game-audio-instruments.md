# Games VOX, instrument and original DSP dependencies

Subsequent original PC Suite evidence identifies GSM-HR and verifies an independent decoder for all 30 VOX resources. See [the current VOX codec proof](ot715-vox-codec.md). The earlier hypotheses below remain an investigation record; they do not describe the current decoder admission.
Later PC Suite and byte-identical ROM tables also establish the separate
[channel 9 note-to-instrument dispatch](ot715-rom-percussion-selection.md).
That result identifies routing and several original parameter blocks; it does
not imply full DSP ISA or instruction execution has been recovered.
This investigation uses revision `c777d5893ca9f3b6760eea411bba70f754b69c0e`
and the external KK188451 image, 6,291,456 bytes, SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Addresses below are physical NOR aliases; their raw offsets are the address
minus `03A00000`. Original ARM/Thumb instructions and resource boundaries,
not the decompiled C, supply the native evidence. Captures, manufacturer
manuals and reference data remain private ignored artifacts.

## Finding and scope

**VERIFIED OBSERVATION:** the eighteen resources directly named by native
Games code are framed `.VOX`, rather than SEQ note/instrument streams. The
[resource audit](ot715-game-audio-resources.md) follows game loader references,
source IDs, catalogue entries and A6 payload bounds. The actual Killer fire
request uses `shoot_1.vox`, source `90A6A60E`. Its resource is present and
complete. The [fresh runtime report](ot715-game-audio-investigation.md) records where
the supported and strict sound policies stop before downstream decoding.

**STRONG DEDUCTION:** implementing another SEQ instrument family would not
decode these game effects. No SEQ family, variant, oscillator, pitch, velocity
or envelope can be assigned to the opaque VOX bodies from the native resource
format. There is no proved game reference to the separately named
`Gameover.SEQ`. A filename suggesting an event is not an acoustic description.

The current source also already contains explicitly approximate SEQ patches
for packed programs0,8,32,56,80. Program8 is the empirical startup renderer;
the others are substitute musical instruments. This baseline must not be
described as recovery of original DSP synthesis. Neither those patches nor
the verified startup control identify the Games codec or authorize their use
for game PCM.

## Native parser and distinct framed commands

**VERIFIED OBSERVATION:** the header is exactly four ASCII bytes `.VOX`.
Native `03C03F70` uses the signature table at `03C4664B` and the format length
table at `03C46648`; its format2 branch is `03C04180`. File metadata supplies
the remaining extent. The native parser extracts bits4/5 of factory resource
170C into `0307EBA5` at `03C04194..03C041A2`. This byte's codec/electrical
meaning is unresolved. The mode selector at `03C03B74` uses base10 from
`03C465B2`, making SEQ mode11 and VOX mode12.

`03C03492` creates logical request2A09. `03C034C0..03C034D0` selects stream1
only for format2. It copies the retained shared scalar at `0307EBD0` into
packet+20, but the VOX header does not establish its units or a SEQ tick rate.
`03C03EC6 â†’ 03CD8938 â†’ 03CD8EEC` allocates native control and a504-byte ring.
The two1024-byte staging buffers hold encoded resource bytes, rather than PCM.

**VERIFIED OBSERVATION:** all aligned game frames use halfword0990, seven
opaque payload halfwords, then flags0200, with bit4000 additionally set every
twelfth frame. Each frame is eighteen bytes. The scanner `03CD8F32` separates
the low-byte command and high-byte total halfword count, accepts90 or8F, and
checks ring availability. The stream1 producer `03CD89E4`, especially
`03CD8AA0..03CD8AEA`, admits90, copies the encoded number of bytes and changes
only its command byte to3C. Thus0990 becomes093C without ARM-side decoding;
the fourteen opaque bytes and flags remain intact.

The alternative8F command should not be called a proved codec variant.
Scanner `03CD7DCE` also recognizes90/8F, but separate producer
`03CD7758..03CD7808` specifically checks8F and rewrites it to3F. None of the
eighteen game resources has an aligned018F frame. At the generic framing
level,018F means command8F with count1; it does not contain the fourteen-byte
body of0990. Alternative-stream ownership, semantics and control/state
interactions remain **UNRESOLVED**. An incidental marker inside a frame body
is not a second frame boundary.

No ARM speech decoder, samples-per-record conversion or independent PCM clock
was found along this bounded VOX path. This is an observation about the
inspected route, not a claim that the whole firmware has no decoder.

## Mapped DSP resource region and tuning leads

**VERIFIED OBSERVATION:** original initializer `03C1E0AE` registers native
descriptor `030815A0=03FEA000`, `030815A4=03FF8FB8` through `03C1A048`, id1.
Original literals `03C1E298/03C1E2A0` supply the start and lengthEFB8.
The four-range configuration bank records this range, configuration8 and
mask1; its electrical accelerator function and endpoint inclusivity remain
unknown. See [native memory-range evidence](ot715-memory-ranges.md).

Native action8 at `03CC7CE0` publishes mailbox words
`045D 0004 03FE A000` through `03CDB73C â†’ 00014ABC`, taking the pointer from
that descriptor. The native queue completion at `03CC7CD8 â†’ 03C1E1D6` precedes
selector027C/FF06. The current guarded adapter admits the established pointer
setup and selector response; this is transport compatibility, not DSP code
execution. Scalar4's DSP interpretation and how the DSP accesses that address
are unknown. The pointer is a firmware resource region, not decoded game PCM.

The region contains previously identified numeric leads:

| Physical address | Verified numeric relationship | Remaining dependency |
| --- | --- | --- |
| 03FEA308 | Q15 quarter-cosine values | Exact caller, oscillator role and indexing |
| 03FEA646 | Q14 relative semitone values | DSP scale and dispatch |
| 03FEA72A | Twelve u16 values equal rounded Q16 kHz for C4..B4 | DSP pointer/index and output clock |

The offline tool rechecks all twelve values at03FEA72A against equal
temperament. A whole-image exact u32 search found no direct physical pointers
to these three table addresses or their canonical aliases. This bounded
negative result does not exclude DSP word addressing, relative indexing or a
different pointer encoding. Numeric agreement does not identify an original
game instrument, envelope, coefficient selection or waveform algorithm.

## Separate optional DSP patch bank

**VERIFIED OBSERVATION:** a distinct bank begins at03FFA000 with ASCII
`BG566031`; the label at03FFA024 is `g566e_31`. Its pointer table begins at
03FFA030, contains69 pointers and ends with zero at03FFA144. The first packet
starts at03FFA148. This is separate from the045D resource region.

Native upload walker `03C25AB4..03C25B18` follows this table, requires each
packet's high-byte count to be positive and below80, and sends through veneer
`03C41390`. The69 packet counts sum to2044 halfwords. There are28 command37
packets and41 command2A packets. The original sender subsequently appends
`0238 8000`. This establishes original upload framing, not instruction semantics.

Every37 packet has inner_count=total_countâˆ’3 and a target word followed by
inner_count data words. **STRONG DEDUCTION:** these are DSP memory writes,
consistent with the established0437 control templates, but the target memory
space and patch effects are unresolved.

The first three2A packets have117,117,89 total words and descriptor counts
56,56,42, respectively. Each satisfies total_count=5+2*descriptor_count, with
two zero descriptor words and apparent successive targetsC010,C048,C080.
**WORKING HYPOTHESIS:** this subset encodes counted32-bit blocks. The remaining
38 packets use different descriptor shapes; generalizing this layout to every
2A packet fails. No codec, instrument dispatch table or program entry point is
assigned to these opaque descriptors.

Native boot's optional patch branches depend on resource1302 bit7 and on the
low byte of word10 in the012B receive message. The current observed virtual
boot skips those upload branches. Neither the labels nor a static upload bank
prove that these bytes implement the active stream1 decoder. Complete DSP ROM,
patch relocation, command dispatch and boot-vector ownership are unresolved.

## DSP ISA investigation

The labels gave a falsifiable Motorola DSP56600-family lead, which was tested
against the original [DSP56600 Family Manual](https://www.nxp.com/docs/en/user-guide/DSP56600FM.pdf).
That architecture uses24-bit instruction words with16-bit data. A simple
zero-extended24-bit layout does not fit the candidate region
`03FEA7F0..03FF8FB8`:14,528 of14,834 aligned little-endian32-bit values have a
nonzero high byte. Little-endian packed24-bit and32-bit views at every byte
alignment also find no00000C words. These are raw layout probes, not a DSP
disassembly. They cannot exclude compression, a transform, different packing
or a region consisting partly of data.

The original LSI [CWDSP167x manual](https://www.icbase.com/pdf/LSI/LSI00490106.pdf)
provides an Oak-compatible16-bit alternative. Its RET instruction fixes
bits15..6 to0100010110. The same candidate region has zero aligned little-
endian halfwords matching maskFFC0/value4580. Again, the candidate code boundary
is unproved and this absence neither excludes the core nor identifies another.
Family similarities, a selected Unicorn backend and the substring566 are
insufficient identification.

**UNRESOLVED / INSUFFICIENT EVIDENCE:** no DSP ISA, executable text boundary,
command3C decoder entry, boot vector or faithful instruction execution is
identified by this audit. A full original DSP implementation is therefore not
currently practical from a known ISA plus binary entry point. The recovered
upload boundaries make the next ISA/loader experiment concrete without
pretending that instruction-looking bytes have been decoded.

## Codec hypotheses and discriminating evidence

**WORKING HYPOTHESIS, low confidence:** fourteen opaque bytes could represent
a GSM-HR frame. [RFC5993 sections3/5.2.1](https://www.rfc-editor.org/rfc/rfc5993.html)
and [ETSI GSM06.20](https://www.etsi.org/deliver/etsi_i_ets/300900_300999/300969/02_60/ets_300969e02p.pdf)
define112 encoded bits for160 samples at8kHz over20ms and specify bit ordering.
Those are properties of the standard, not observed OT game rates. Equal byte
width alone does not identify the codec, packing, decoder state, duration or
completion protocol. The every-twelfth4200 flag likewise does not prove240ms.

A read-only search used the official
[GSM06.06 reference archive](https://www.3gpp.org/ftp/Specs/archive/06_series/06.06/0606-421.zip),
version4.2.1, exclusively as ROM initializer data. No reference code was
compiled, executed or incorporated. The downloaded archive SHA256 is
`4168dc900f8c7e03b4704e4505d010185a46d1a98d87988951097394b7a9e058`;
the external SP_ROM.C SHA256 is
`9e2282eb9977c2fd0004130851024bf01c8eda1091516af1e8e431d707a785f0`.

**VERIFIED OBSERVATION:**20 numeric arrays produced1708 exact16-value anchors
with at least eight distinct values. Searches covered native-width LE/BE and
sign/zero-extended LE32 shortwords throughout the6MiB image. No array had
matching anchors. Two symbolic initializers remained explicit unknowns and
were never evaluated. This does not reject GSM-HR: reordered, rescaled,
compressed or internal-DSP-ROM tables fall outside the search.

Other **WORKING HYPOTHESES** remain possible: proprietary compressed voice,
an altered standard codec packet order, or a compact non-speech parameter
codec. The native command90â†’3C and fixed width do not discriminate them. The
`.VOX` suffix does not establish Dialogic ADPCM, and interpreting bodies as
SEQ notes contradicts the native transport route.

The smallest useful next experiments are:

1. Recover the stream1 command3C dispatch from independently identified DSP
   code/ROM and trace its decoder input, frame consumption, output sample count
   and acknowledgements. Start with the explicit upload/resource boundaries
   above, rather than assuming the entire image is one DSP instruction stream.
2. Obtain an original Alcatel converter's known-input PCM/VOX pair or a handset
   capture with the exact encoded resource and measured playback. Compare bit
   arrangements and decoded content/time against that independent control.
   A guessed decoder producing plausible noise is insufficient verification.
3. Before downstream experiments, preserve the native mode12/factory170C
   admission evidence and observe the real failed game callback/rearm flag.
   Do not bypass these gates to claim ordinary Games reaches a decoder.

The present material is sufficient to recover game references, exact encoded
assets, ARM parser/packer boundaries and some original DSP upload framing.
Faithful PCM remains blocked by original codec/ISA/rate/dispatch evidence.
An approximate decoder experiment must be explicitly experimental and needs
independent paired evidence; no functional playback fix was introduced here.

## Reproduction and validation

```powershell
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
.\.venv\Scripts\python.exe scripts/inspect_ot715_dsp_dependencies.py $env:OT715_FIRMWARE --output artifacts/devices/alcatel-ot715/game-audio-dsp-20261007/dependencies.json
# Optional external reference file; data parsing only:
.\.venv\Scripts\python.exe scripts/inspect_ot715_dsp_dependencies.py $env:OT715_FIRMWARE --gsmhr-reference C:\reference\SP_ROM.C --output artifacts/devices/alcatel-ot715/game-audio-dsp-20261007/dependencies-reference.json
.\.venv\Scripts\python.exe -m pytest -q tests/test_ot715_dsp_dependencies_tool.py
```

The tool rejects a different image hash and out-of-bounds native/patch reads,
reports symbolic reference expressions without evaluating them, bounds packet
count/terminator walks and refuses to replace source input with its output.
Metadata contains bounded ARM disassembly, numeric relationships, counts and
hashes; it exports no firmware/DSP payload or PCM. Private reports are not
regression fixtures or shipping resources.

The focused selection passed **20 tests, zero skips**, with the external image
in0.64 seconds. Checks cover real bank69/2044/28/41 boundaries, exact label
identity, three counted-block shapes, twelve tuning values, unknown ISA
classification, synthetic reference/endian/extended-word matches, excluded
low-information runs, literal octal/hex values, rejected arithmetic and symbolic
input, image identity and original
high-byte count limits. These are offline analysis tests, not native decoder
execution or a claim of audible Games sound.
