# Original channel 9 note selection

The former decoder-only program 8 on channel 9 was the wrong routing. Original
manufacturer code maps channel 9's note operand to a kit descriptor, independently
of melodic program state. This changes instrument identity and sometimes the
synthesis pitch while preserving the original note operand, event timing,
velocity, volume, gates, controls, polyphony and transported bytes.
`SequenceNote.instrument` records the separate resolved identity. Explicit
program 8 on melodic channels, including the protected Drum and C cue paths,
retains its established renderer.

## Provenance and observations

| Source ID | Classification | Identity and scope |
| --- | --- | --- |
| `alcatel-ot715-pc-suite-exportseq-2002` | `manufacturer_converter_observation` | Original OT-715 PC Suite `Content_Manager_Plugins/ExportSEQ.dll`, 196,608 bytes, SHA256 `73eb9c16b914cbed85e2cbe62adc5c9bb7670ca5529ac3915c50b3929e27d7a4`; compiler date June 21, 2002, self-identifies Alcatel MSEQ-to-WAV converter and platform ACT5c. |
| `ot715-kk188451-original-image` | `firmware_observation` | External KK188451 image, SHA256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`; original mapped DSP resource data. |

The converter was recovered from the original [OT-715 PC Suite CD image](https://archive.org/details/alcatel-ot-715-pc-suite).
The ISO SHA256 is `d3c08ef1176bccd9d352928a1e6a5070b8ea26d651c1853d5a0127102012e305`.
It and the extracted converter remain ignored development inputs. No DLL,
copied waveform, PC preview PCM or field recording is shipped or used by
normal playback. The converter is read and its pure lookup, modal initializer,
noise initializer and one isolated feedback step execute in a bounded
memory-only x86 Unicorn VM; it is never loaded into the host.

**Verified observations:** original routine `10004800` compares the channel
to literal 9 at `10004820`. Its channel 9 branch reads kit selector zero from
`1001D4F4`, then indexes `1001D474` using pairs of note operands. An even note
uses its pair's high byte; an odd note uses the low byte. The selected index
addresses the ten u16 descriptors at `1001D460`. Original caller
`1000497E..100049BC` extracts preset ID from low seven bits, engine from bits
7..8, and pitch from bits 9..15. On channel 9 it assigns the descriptor pitch;
the melodic branch instead adds its descriptor's pitch offset to the requested
note. The MIDI-to-MSEQ conversion strategy separately compares channel to
literal 9 at `1000B47C` and removes its program changes, corroborating that
this channel uses a distinct dispatch.

The following complete tables match byte-for-byte at unique ROM locations:

| Function | Converter address | Firmware address | Extent |
| --- | --- | --- | --- |
| Kit note-selector map | `1001D474` | `03FEA1C0` | 128 bytes |
| Kit descriptors | `1001D460` | `03FEA3F4` | 20 bytes |
| Melodic family descriptors | `1001D440` | `03FEA69E` | 32 bytes |

All 128 possible channel 9 note operands were executed through the original
lookup, with a 256-instruction budget per call, and matched the production
ROM lookup. The verification also checks melodic family 0 and family 1.
The latter is packed program 8: the original parser stores
`family=program>>3` and variation separately. It resolves to descriptor `0101`,
preset 1, engine 2. A packed program number is not a descriptor-table index.

## Consequences for affected commands

These are lookup identities, not labels assigned from ringtone names or a
General MIDI kit. Multiple note operands can select the same original preset.

| Original channel 9 note | Kit selector | Descriptor | Preset ID | Engine | Synthesis pitch |
| --- | --- | --- | --- | --- | --- |
| 36 | 8 | `7B12` | 18 | 2 | 61 |
| 37, 42, 46 | 1 | `018B` | 11 | 3 | 0 |
| 38 | 9 | `0193` | 19 | 3 | 0 |
| 47 | 3 | `730D` | 13 | 2 | 57 |
| 49 | 0 | `198A` | 10 | 3 | 12 |
| 67 | 6 | `B510` | 16 | 2 | 90 |
| 68 | 5 | `A70F` | 15 | 2 | 83 |
| 80, 81 | 7 | `CB11` | 17 | 2 | 101 |

Original Ding's channel 9 note 81 therefore selects preset 17 and fixed pitch
101; original Claps' note 49 selects preset 10 and fixed pitch 12. Their note
operands are selectors in this path, and must not be interpreted as the
fundamental of the resulting sound. The previous program 8 modal fallback
confused this dispatch with a melodic chromatic-percussion program.

**Strong deduction, high confidence:** byte-identical original ROM tables
and matching manufacturer dispatch justify this device-specific routing.
`InstrumentResources` reads those bytes from the hash-guarded external image,
without duplicating them in source. The original raw body and transport are
unchanged. Original controls remain in the decoded trace, including any
channel 9 program command; such a command cannot redirect kit selection.

The manufacturer's preview does not by itself establish the handset's full
DSP architecture, output clock or sample-identical PCM. Preset 18's 108 bytes
and preset 19's 96 bytes also match the ROM at `03FEA240` and `03FEA2AC`.
Preset 17's 28-byte block corresponds to `03FEA3C4`, but its second u16 differs:
the converter has `0001` and the ROM has `09F1`; the remaining 26 bytes match.
No nontrivial twelve-byte anchor from the converter presets 10/11/13/15/16
was found anywhere in the image. These limits must remain explicit when using
the preview to infer rendering. Authentic lookup is not a claim that every
preset algorithm has been recovered or acoustically validated.

## Implementation and validation

`src/ot715/instrument_resources.py` owns image-guarded lookup.
`src/ot715/sequence.py` keeps optional resolved identity separate from command
fields. `src/ot715/melody_resources.py` attaches kit resolution after decoding,
checks only programs used by melodic voices, and reports original table
addresses. Proven original parameter words for presets 17/18/19 are read
from their external ROM blocks and attached with their address. Other presets
retain an empty parameter tuple and no parameter address; this explicitly
distinguishes known routing from missing synthesis data. Decoder-only context 0 on an unselected channel 9 is a parser
context; it is not a requested piano patch. The save-state configuration uses
policy `mseq-melodic-reset-piano-rom-kit-v2`, rejecting older cached sound plans.

```powershell
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
.\.venv\Scripts\python.exe scripts/inspect_ot715_instrument_mapping.py --firmware $env:OT715_FIRMWARE --original-converter C:\reference\ExportSEQ.dll --report artifacts/devices/alcatel-ot715/ringtone-followup-20261008/instrument-map-proof.json
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot715_instrument_resources.py tests/test_ot715_melody_defaults.py tests/test_ot715_sequence.py -q
```

The lookup verification completed with all 128 selectors matching. The test
selection passed **63 tests, zero skips**, using the external original image.
It covers original note pairs and descriptor identities, invalid selectors,
source identity guards, actual Ding/Claps command preservation, separate
requested program state, melodic command semantics, overlapping voices and
the established Drum PCM hash. These are mapping/functional tests; successful
lookup does not by itself prove an acoustic match for the renderer.

The field recording `ot715-ringtones-field-001` remains a separate
`hardware_field_recording` source with acoustic-output scope, and the
protected C cue's `ot715-c-drum-field-001` retains its separate identity.
Field-derived synthesis models and measured before/after comparisons are
documented in their own evidence notes; none of those fitted values is
relabeled as this ROM lookup.

## Original parameters and compact interpretation

`src/ot715/percussion_parameters.py` retains five small parameter blocks from
the original manufacturer converter. This is authentic manufacturer preview
data, classified `manufacturer_converter_observation`, applied to the handset
as `model_fit`. It is **not extracted phone ROM data**. The shared engine
dispatch, exact kit tables, ROM preset 19 block and independently verified noise
basis corroborate the device family, but do not establish every phone patch.
`SequenceInstrument.parameters` therefore stays empty and its parameter address
stays absent for these five presets; the renderer reports the separate source.

| Preset | Converter address | Bytes | Block SHA256 | Interpretation |
| --- | --- | --- | --- | --- |
| 10 | `1001DF70` | 216 | `1e33739fe09bdaf122288a82bfe899dfb3bba584013f4da25ed79fb238408c00` | Two 50-coefficient all-pole stages |
| 11 | `1001DE98` | 216 | `2cf4f2d316d73bdca2a5776d62ebe389b4d91cbdd545b1f6f444e934c74bdec1` | Two 50-coefficient all-pole stages |
| 13 | `1001DD80` | 64 | `cb1b9758a91899a2779c9a4a1fbd31216e93ea7f4e4a5d705d474ee2f1ec046e` | Eleven damped modes |
| 15 | `1001DE10` | 68 | `182b5c3dcff3dc84f17a1b6a719dfe8e080364402d943baf3093f27a1ece37f9` | Twelve damped modes |
| 16 | `1001DE54` | 38 | `b3e03019e48099e86f0ad64d2e10e3557e6902173e29271fc999d5b536ac9422` | Six damped modes; following two-byte alignment excluded |

The original pointer table at `10022060` supplies these identities. The
development verifier now checks every retained block against the complete
hash-guarded original DLL. Its source reports `firmware_parameter_match=false`;
this is an absent established ROM linkage, not proof no related phone data exists.

Original modal initializer `10001000` selects an anchor and calls `10001C20`
to decode it. Word 4's high nibble counts integer harmonics; its next nibble
counts additional Q10 ratios. Integer harmonic nibbles start in word 4's low
byte and continue high-nibble first in following words. Q10 ratios follow,
then one Q15 radius per mode, then packed amplitude bytes high-byte first.
Amplitudes alternate `b` and `-1-b`. At `100010D9`, a signed sixteen-bit shift
by `word2>>7` occurs before velocity multiplication, so wrapping must be
retained. Original preset 16 at velocity 63 initializes amplitudes
`-31500,-1260,1260,-504,1008,-1764`; treating its first byte as positive 131
without that shift would give the wrong sign and relative weight. Preset 17
uses four modes; original ROM preset 18 uses 22, including integer harmonics
1, 2, 7, 8, 9, 10, 11, 12. The compact generator's phase, envelope and overall
gain remain approximate; decoding original ratios/radii/amplitudes does not
make the resulting floating-point audio sample-identical.

Original engine 3 is an all-pole feedback filter, not an FIR. At
`10002D78..10002E4C`, previous filtered output is multiplied and the new output
is returned to history. Effective feedback coefficient is
`signed_word/32768 * 2**feedback_shift`, with the feedback sum subtracted.
An original-code one-sample test with preset 19's first coefficient -7868 and
history 1000 outputs 60, establishing the additional shift -2 and the sign.
Presets 10/11 have shift zero; their input shifts are -2/-1 respectively.
The amplitude update uses original stage words 3/4/5 with approximate float
factor `1-coefficient/524288`; the original uses fixed-point rounding.
Tail count is `(word0&63)*16`; initial count is `(word0>>2)&0xff0` generated
samples. Original one-sample transitions are documented in the ignored trace
`ringtone-followup-20261008/original-engine3-stage-trace.json`; a zero counter
advances before rendering that sample and a new counter is not decremented
on its transition sample. Only the first-to-second bank change clears history.

Noise excitation is separate from those coefficients. Original initializer
`10001DE0` generates 235 signed words, byte-identical to ROM `03FEA470`, 470
bytes, SHA256 `92050b8f98f023a39cc843c844430f034d5c0181f36a3677fb720162ec0f54da`.
Five 47-sample planes are added/subtracted according to the updated signed
phase, saturating each intermediate sum. The original caller at `10005195`
sets a **32-sample rendering block**, passed through `10004CA0..10004CFF` to
engine 3; the plane extent is not its rendering block. Each callback updates
phase to signed sixteen-bit `((2*phase*10037+25798)>>2)`. The original WAV
preview's rate is 8000 Hz (`100050C8`). Neither that rate nor its callback
schedule proves the handset DSP clock or global random-state semantics.

The independent parameter/mapping selection passed **52 tests, zero skips**
with the external original firmware, and the original-source verifier checked
all five blocks, all 128 note selectors, initialized mode counts and amplitudes
for presets 13/15/16/17/18, generated ROM basis and the isolated preset 19
feedback/envelope step. Lookup calls have a 256-instruction budget, other
individual calls one million instructions. These tests verify source identity,
layout, signed conversion and routing. Acoustic comparisons and final voice
completion/mixing tests are separate and documented with the renderer.
Work estimation counts the actual filter tap count for stochastic voices and
does not charge noise generation for modal voices; Zouk's original repeat-two
preview fits the existing bounded work limit with all its modes retained.
