# Original ringtone assets and decoder coverage

The supported external image contains its ringtone data. Silence while browsing
Sounds does not establish absent or corrupt resources. The original startup
renderer supports one observed instrument; broader decoding and explicitly
approximate sounds are separate from native preview admission and DSP lifecycle.
Data availability, format decoding, DSP execution and audible synthesis are
separate boundaries. This page preserves the original structural inventory;
its strict decoder deliberately retains missing explicit channel state. Current
approximate playback resolves implicit melodic reset state and channel 9's ROM
kit through separate evidence, rather than changing the original resources.

This inventory applies to SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Physical resource addresses correspond to raw offset `address - 03A00000`.
No resource, reference recording or extracted DSP binary is committed.

## Catalogue and native parser

**CONFIRMED:** original A0 catalogue count at `03B3DE4C` is 46. Its 56-byte
records start at `03B3DE50`; each contains length at +0, opaque word at +4,
resource ID at +8 and an ASCII filename at +10. IDs `A302..A32F` resolve through
the original A3 directory at `03AFB644`. The directory has 48 entries, 49 relative
offsets including the terminal sentinel, and two leading reference lists that
are not audio payloads. Their eventual consumer role remains unresolved. The
last VOX resource has two zero alignment bytes outside its catalogue length.
Several names contain an extra terminal dot; the tool preserves the stored name
and removes that dot only from the extraction filename for Windows.

**CONFIRMED:** native format-name table `03C4664B` contains `.IAL.SEQ.VOX`;
the corresponding header lengths at `03C46648` are 10, 24 and 4. Original
`03C03F70` selects source-kind zero (memory-backed) or one (native file adapter),
reads the header, and validates its format signature. The SEQ branch assembles
the 24-bit scalar from header +18..20 and multiplies it by mutable byte
`0307EBE6`. Header +22 supplies the section count. Section records have an
8-byte header: byte0 low six bits must equal `1E`, byte2 low six bits selects
the section type, and bytes3..5 give the total record length in halfwords.
Type1 payload length is that record length times two, minus eight.

The apparent global length in SEQ header bytes5..7 is not used to establish
section extent here. Startup's value differs from its catalogue length; the
tool follows the original section parser instead of rejecting that resource.
It reports durations at explicit multiplier1. Header scalars alone do not
establish the runtime multiplier, a physical clock or complete preview timing.

Original scanner `03C03CB0` treats opcode2 and opcode17hex as two-word commands.
The inventory follows those boundaries even when it cannot assign an opcode's
meaning. None of the 24 stored SEQs uses opcode17hex or another unsupported
opcode: all contain note2, instrument3 where present, volume4, wait16hex,
system1B and terminal `01FE`. Eight resources do not establish every channel's
instrument before a note, so strict structural decoding correctly remains
incomplete. A General MIDI channel9 assumption would not explain Jazz's
missing channel0 instrument, and no such default is supplied.

## Coverage

| Stored format | Resources | Structural decoder and current playback policy | Current output boundary |
| --- | ---: | --- | --- |
| SEQ | 24 | 16 with explicit channel state; strict structural inventory retains missing state in 8; playback resolves inferred melodic program 0 and original ROM channel 9 kit; RTB note-gate scaling covered | All 24 have bounded synthesis plans with approximate instruments and separate guarded native transport |
| IAL | 10 | All event streams decoded and compared against original ARM binary-to-iMelody conversion | Original ARM note/countdown/register path with provisional tuning/gain and an explicitly approximate waveform |
| VOX | 12 | Separate independent GSM-HR decoder: 8kHz, 160 samples per frame, exact original PC Suite preview comparison | Guarded original stream1 playback; [codec and native playback evidence](ot715-vox-playback.md) |

Fully decoded SEQs are Chimeshigh, Chimeslow, Notify, Drum, Fanfar, Chordhigh,
Chordlow, Gameover, Alert, Space, Vivaldi, Circus, Escape, Ragtime, Hummel and
Schubert. Ding, Tada, Claps, Latinos, Zouk, Reggae, Jazz and Bass lack complete
explicit instrument commands in the resources. Current playback uses the
[inferred melodic reset selection](ot715-melodic-reset-selection.md) and
[original channel 9 ROM dispatch](ot715-rom-percussion-selection.md), with
remaining timbre limits in [kit synthesis](ot715-percussion-rendering.md).
The extracted explicit packed programs are 0, 8, 32, 56
and 80: native family/variant pairs `(0,0)`, `(1,0)`, `(4,0)`, `(7,0)` and
`(10,0)`. These are native identifiers, not General MIDI patch numbers.

IAL names are Rendez-vous, Suspens, Cucaracha, Danse, Bip bip, Ring, Ring2,
Ring3, Film and Mozart. VOX names are Bird, Door bell, Cow, Cuckoo, Foghorn,
Froglaughter, Monkey, Police, Manga attack, Whistle, Witch and Yeah. These
are catalogue labels, not an assertion that the localized UI displays the
same spelling.

## IAL event evidence

**CONFIRMED:** original binary-to-text exporter `03C48C36`, note formatter
`03C48998`, repeat-note formatter `03C48ACE`, rest formatter `03C48AEE` and
header builders `03C49D40..03C49EF0` decode the stored IAL streams. Running the
unmodified exporter on all ten resources produces the same note/rest notation
as `src/ot715/ial.py`, including its line wrapping, octave changes, sharps,
durations and modifiers. Tests normalize only the original CRLF-space wrapping.
The parser `03C03F70` also accepts the original Ring2 header and obtains tempo186.

The ten-byte header holds the exact little-endian payload length, observed
version/class bytes `10 20`, and a big-endian packed tempo/style/volume field.
Two-byte notes encode octave and semitone in separate nibbles, duration in
bits3..5 of the command byte and dotted/double-dotted/triplet modifiers in
bits6..7. One-byte rests and repeated notes retain their native duration,
modifier and volume-change fields. The terminating command is retained by
validation rather than interpreted as a note. The bounded decoder uses exact
rational beat positions and rounds each absolute boundary to microseconds.

The native export agrees with Alcatel's
[IAL packing description](https://patents.google.com/patent/WO2002076079A1/en).
This supports event decoding, not an original oscillator algorithm. Style0..2
and volume changes are retained; physical gate fractions, reset octave0,
unsupported loop/device commands and DSP articulation remain explicit unknowns.
No instrument default, noise or waveform is assigned by this decoder.

## VOX framing evidence

**Update, 7 October 2026:** the framing evidence below preceded independent codec
identification. The original [PC Suite comparison](ot715-vox-codec.md) now
establishes GSM-HR packing and decoded PCM for all twelve A3 resources and the
separate eighteen Games resources. Framing alone was not used as codec proof.

**CONFIRMED:** every VOX has four header bytes followed by complete eighteen-byte
frames. Each frame contains leading halfword `0990`, fourteen opaque encoded
bytes, and terminal halfword `0200`; bit14 is added (`4200`) on frame indices
11,23,35 and so on. Frame counts in catalogue order are 222,161,63,378,173,42,
245,415,186,64,310,70. Doorbell contains an incidental `0990` inside a frame;
searching for marker bytes alone would split the stream incorrectly.

The inventory validates alignment and flag cadence, and hashes the opaque
bytes separately. In this framing-only inventory, the fourteen-byte width
suggested a compressed DSP speech payload; it did not establish GSM-HR or a
frame duration. Neither the `.VOX` name nor its framing alone establishes PCM,
sample rate, codec, channel count or audio duration. This structural tool still
reports those as unknown; the separate [codec proof](ot715-vox-codec.md) supplies
the independently established decoder and media properties.

## Two longer payloads

**Circus** (`90A3A31A`, physical `03AFC032`, 742 resource bytes) has a type1
section at +32 containing 708 bytes. Its scalar is 2604. It explicitly selects
program8 on channels0,1,2, sets their volumes to32, and contains 139 notes over
3504 ticks: nominal **9.124416 seconds** at multiplier1. The opening simultaneous
notes are channel0 pitches60 and72 and channel1 pitch48, each velocity55 and
gate94; channel2 pitches60 and64 enter at tick24. Later overlapping gates give
peak polyphony8 under the existing independent decoder. This proves polyphonic
data presence, not that the empirical startup percussion renderer is the
original DSP timbre for this melody. Circus, Notify and Drum are the only
stored tracks with every instrument explicitly program8. Their eight loop-
descriptor bytes at header +10..17 are zero; repetition requested by native
callers remains a separate stream lifecycle, rather than an embedded loop.

**Zouk** (`90A3A31D`, physical `03AFC7DE`, 1032 resource bytes) has a 998-byte
type1 section at +32, scalar2604, 209 notes and 5628 ticks: nominal
**14.655312 seconds**. It selects program32 on channel1 (volume31) and program8
on channel2 (volume65), but 97 channel9 notes have no explicit instrument.
Its opening channel9 pitches36 and37 have velocity55 and gate142; channel2
pitches75 and84 enter at tick96 with gate94; channel1 pitch68 enters at tick144
with gate142. Structural gate overlap peaks at6, but the unknown channel9
instrument prevented claiming complete audible synthesis from this structural
inventory alone. Current ROM-selected kit output remains approximate.

The original ARM parser executes successfully for both assets, selecting these
exact section extents and applying the runtime scalar multiplier. This is
independent of whether the existing DSP endpoint accepts their mailbox/control
lifecycle or knows their instruments.

## Instrument/DSP boundary

The external image contains DSP-region code/data and the established tuning
tables described in [sequence evidence](ot715-sequence.md). Neither this
inventory nor successful ARM parsing establishes a decoded instrument bank,
the target DSP instruction set, executable DSP synthesis, reset instrument
defaults or the original VOX algorithm. Existing program8 output is the
explicit empirical startup model documented in
[startup audio](ot715-startup-audio.md).

With explicit user authorization, `src/ot715/approximate_synthesis.py` adds
**APPROXIMATE substitute** additive voices for native programs0 (piano),32
(bass),56 (brass),80 (lead synthesizer). Their family labels agree with the
contemporary Alcatel
[MSEQ submission](https://www.3gpp.org/ftp/TSG_SA/TSG_SA/TSGS_10/Docs/PDF/SP-000690.pdf).
The harmonic weights and envelopes are host approximations. Valid melodic
programs without a dedicated OT-715 voice use shared melodic HLE. It
generates PCM from OT-715's decoded notes, timebase, pitch calibration and
volume with built-in oscillator and envelope parameters. It uses no OT-756
firmware or instrument samples. The renderer reports the substitution in its
instrument metadata. Channel 9 uses the original OT-715 ROM kit lookup.

The renderer takes already-decoded gate/tick/pitch/volume events, retains
same-channel polyphony, filters partials above Nyquist and saturates signed16
samples after wide mixing. It permits sixty seconds, 4096 notes and at most
50 million oscillator-sample operations per render. Program8 short scores use
the existing renderer byte for byte; longer/mixed scores reuse its modal
parameters and expression. The startup implementation remains unchanged.
The original opcode1B is a relative note timebase, now decoded according to
the primary format and the raw Chimes/Escape gate/wait relationships. Its
positive values1,2,5,23,320 scale note gates alone; absolute waits and startup
timing remain unchanged. [Sequence evidence](ot715-sequence.md) records the
definition and checks. Other unsupported commands remain explicit boundaries;
approximate timbres do not justify inventing their timing semantics.

The native sound producer/control contract remains a separate investigation:
request source/format, channel initialization, stream allocation, buffer
transfer, completion, stop and release must all succeed in their original
order before expanding playback. The inventory performs no MMIO/HLE request,
does not start DSP work and does not change the firmware-visible sound policy.

## Reproduction and validation

Both phones use the same bounded IAL decoder for Media Player input. OT-715's
recording-constrained pulse approximation has stronger device-specific evidence
than the OT-756 generic IAL voice. The separate
[native IAL implementation](ot715-ial-tone.md) admits the ten
original notation files for the checked two-pass, non-ramping native preview.
The ARM interpreter writes the real tone register, advances its original
frame countdown and reports completion. Host output uses the
[shared quarter-duty pulse approximation](ot715-ial-waveform.md); its preceding
filtered-triangle model is superseded. Missing1707 tuning and mode25 gain are narrowly guarded
provisional factory values; neither is a recovered physical calibration.

VOX uses a separate guarded endpoint: original03C034C0..D0 selects stream1,
03CD8F32 recognizes framed90/8F words, and03CD8AB4..EA changes0990 to093C while
retaining the high-word count and0200/4200 flags. Those producer paths establish
transport. Independent [PC Suite codec proof](ot715-vox-codec.md) establishes
GSM-HR packing, 8 kHz output and 160 samples per frame; these properties were
not inferred from framing. No SEQ completion/rate policy is borrowed to make
VOX audible.

The optional generic native additive renderer changes host arithmetic only.
All 24 original SEQ scores are compared with Python output within one signed16
unit; selected complete scores are byte-identical. [Host output evidence](ot715-melody-host-output.md)
separates synthesis cost from whole-phone timing and playback lifetime.

Run `.venv/Scripts/python.exe scripts/inspect_ot715_ringtones.py <external.dat>
--output artifacts/devices/alcatel-ot715/<run>/catalogue.json`. Optional
`--extract-dir <private-directory>` writes original resource files only after
the supported-image hash passes, and never overwrites existing captures.
Default JSON contains addresses, names, lengths, hashes, structural commands,
notes, explicit instruments, nominal timing and per-section decoder failures.

`tests/test_ot715_ringtone_inventory.py`: **30 passed** using the external
original image. Cases cover catalogue links, bounds, format coverage, unknown
instrument retention, opcode17 parameter boundaries, input/capture protection,
and six unpatched executions of original `03C03F70` plus copied memcpy: Drum,
Circus and Zouk at runtime multiplier1 and2. These tests exercise the real
memory-backed parser branch; they do not claim the full file-adapter/menu/DSP
preview route works. `tests/test_ot715_ial.py`: **35 passed**, including all ten
unpatched native binary-to-text exports and strict unsupported encodings.
Together with the original 23 sequence tests, the asset/IAL/sequence run was
**88 passed in1.89 seconds**. Four additional RTB cases now test native Chimes/
Escape and global/future-only gate updates. `tests/test_ot715_approximate_synthesis.py`:
**23 passed in3.40 seconds**, including the original long polyphonic Circus
resource, unchanged short program8 output, absolute event timing, signed
saturation, independent voices and Nyquist filtering. These are component
results; native preview integration and full-phone validation are recorded by
the separate DSP/UI investigation.
