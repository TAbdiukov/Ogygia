# OT-715 startup sequence and tuning evidence

The startup sound is generated from the external image's `.SEQ` resource at
physical `03AFB880`, raw offset `0FB880`. It is a compact musical instruction
stream, not a stored startup PCM recording. Its type 1 section contains 100 bytes
at `03AFB8A0`; the existing native producer and guarded mailbox transfer those
original bytes. `ot715.sequence` decodes the section independently of CPU,
mailbox and host audio. It supplies no firmware resource bytes.

## Instruction fields

**CONFIRMED:** the original scanner at `03C03CB0` advances in halfwords and
skips the following parameter for low-five-bit opcode 2 or 17hex. The key-tone
packer at `03C04C2A..68` independently establishes the following layout by
executing byte loads, shifts, masks and halfword stores:

| Word | Encoding |
| --- | --- |
| Instrument command | `(b4 << 12) OR ((b5 & 7) << 9) OR ((b0 & 15) << 5) OR 3` |
| PlayNote command | `(b1 << 9) OR ((b0 & 15) << 5) OR 2` |
| PlayNote parameter | `(b2 << 6) OR (b3 & 63)` |

**STRONG INFERENCE:** channel is command bits 5..8, pitch bits 9..15, duration
parameter bits 6..15 and velocity bits 0..5. Opcode 3 selects an instrument;
opcode 4 sets its channel volume; opcode 16hex advances time. The original
two-word PlayNote format and simultaneous commands agree with Alcatel's
[contemporary SEQ description](https://patents.google.com/patent/US6525256B2/en).
That source describes paired note events compressed into one command containing
channel, note, volume and duration, with zero delays omitted between simultaneous
events. Its instrument-family scheme also supports retaining the native four
family bits and three variant bits instead of assuming a General MIDI patch.

The startup selects packed instrument 8 (family 1, variant 0), channel 0, volume 73.
Fourteen onset times contain sixteen notes: pitch 58 repeats, pitch 50 sounds
simultaneously with 58 at ticks 96 and 288, and the last onset is pitch 57 at 336.
All velocities are 55. Gates are 23 ticks, except the last 47 ticks. The original
final `01FE` is reached after 586 ticks. A parameter containing that halfword is
not an ending; only the native command boundary matters.

## Time and pitch

**CONFIRMED:** the ARM parser at `03C04096..B8` assembles the original header's
24-bit scalar and passes it through the native stream configuration, ultimately
packet 04F5. Its startup value is 5208.

**STRONG INFERENCE:** this scalar is microseconds per sequence tick: ordinary
24 tick waits produce 124.992 ms intervals and the middle 48 tick wait 249.984 ms,
matching the supplied raw recording's onset spacing. The full score is
3.051888 seconds, including its final silent wait. This scalar does not establish
the ARM CPU, kernel or DSP sample frequency.

**CONFIRMED primary-format definition; STRONG INFERENCE for the stored OT
tracks:** Alcatel's [MSEQ submission](https://www.3gpp.org/ftp/TSG_SA/TSG_SA/TSGS_10/Docs/PDF/SP-000690.pdf)
section3.4.2/Figure18 identifies opcode1B's eleven-bit argument as a positive
relative timebase, default1. Section4.1.3 distinguishes note gates
`duration_operand * RTB * ATB` from opcode16 delays in ATB alone. Changing RTB
affects following notes across channels, rather than already sounding notes.

The raw catalogue supplies discriminating examples: Chimeshigh/low use
RTB2 with gate operand11 before absolute wait24; Escape uses RTB23 with operand1
before wait24. Ding uses RTB320 and operand1; Claps and the four-note Chord
resources use RTB5 and operand1. Multiplication preserves these intended
gate/wait relationships; division, exponent interpretation or globally changing
the tick scalar would not. All 24 resources use one positive RTB command,
with values1,2,5,23,320. The original ARM parameter packer emits RTB1 for keys.

`SequenceNote.duration_ticks` is normalized into absolute ticks once by the
decoder. The renderer and stream deadline code must not apply RTB again.
Diagnostic inventory also retains `duration_operand` and `relative_time_base`
beside the normalized gate. Zero remains forbidden, and unrelated unsupported
opcodes remain errors. Total end ticks of the stored scores are unchanged
because their final waits outlast the gates; this correction restores note
articulation and overlap rather than accelerating a melody's tempo. The startup
resource uses RTB1, preserving its 3.051888-second score and existing PCM.

**CONFIRMED numeric identity:** raw `5EA72A..5EA741` contains twelve unsigned
little-endian halfwords equal to C4..B4 frequencies rounded in Q16kilohertz.
Multiplication by 1000/65536 yields 261.627197 Hz for C4 and 440.002441 Hz for A4.
All twelve match equal temperament within half a quantization step. The runtime
decoder reads and validates the original table instead of embedding its bytes.
Its relation to adjacent DSP synthesis code is a **STRONG INFERENCE**; exact
phase-accumulator width and sample clock remain **UNKNOWN**.

Raw `5EA646` also begins a Q14 relative semitone table; `5EA308` contains a
Q15 quarter-cosine lookup. These are useful leads for later DSP reconstruction,
not evidence for an instrument's envelope or a physical mixer clock. The
recording's prominent percussion partials must remain an instrument-specific
rendering inference; no global pitch offset follows from those partials.

## Validation and boundaries

`tests/test_ot715_sequence.py` covers independent channel state, simultaneous
notes sharing one channel, releases at new-note boundaries, zero-velocity/gate
events, parameter-word ending exclusion, bounded timing and explicit rejection
of unknown commands. External-image tests decode the actual startup resource,
read its actual tuning table and execute the original native parameter packer
with a nonzero synthetic factory row. These are decoder tests, not a claim of
electrical DSP fidelity or recovered patches. Instrument and volume must be
established before a note; unsupported opcodes and malformed endings stop.
Additional tests cover future-only/global RTB changes, the full positive
eleven-bit value, bounds after gate scaling, and original Chimes/Escape bytes.
