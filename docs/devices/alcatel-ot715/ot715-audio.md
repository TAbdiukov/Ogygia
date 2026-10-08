# OT-715 audio/output configuration

`ot715.audio.AudioControl` retains the bounded control registers used by the
original initializer `03C027D6` and its nearby output helpers. Audio/tone routing
is a **STRONG INFERENCE** from the enable/disable pairs, output selection and
PWM-like helpers; individual physical signal names remain unknown. This is
the configuration boundary, separate from the
[startup sequence synthesizer](ot715-startup-audio.md) and shared host mixer.

The OT-715 factory fallback, enabled by default, selects `silent=True`.
Here `silent` names the provisional reset-read profile for this control block;
it does not mute host audio or disable the separate tone/stream endpoints.
`--no-factory-resource-fallback` selects strict mode, which has no
invented reset read values. Neither profile returns completion flags, raises
audio interrupts, changes the CPU's return values or replaces the initializer.
LG W5200 does not instantiate this module.

## Raw evidence and narrow register map

All instruction and access widths below were checked in the supplied raw
KK188451 image; addresses are executed aliases. The C representation helps
identify related callers, but masks and access widths come from the binary.

| Halfword register | Observed native behavior | Confidence |
| --- | --- | --- |
| `0600B004` | `03C027E8..F4` reads, preserves bits 15:4 and sets low nibble to eight | CONFIRMED RMW |
| `0600B000` | `03C0291C` installs a fourteen-bit setting, preserves high bits and sets bit 15; `03C0293E` clears bit 15 | CONFIRMED stores; STRONG INFERENCE output enable |
| `060068C0` | `03C027C4` changes low byte; `03C02784` clears bit eight; `03C0296A` sets bit eight | CONFIRMED masks; STRONG INFERENCE path enable |
| `060068C4` | `03C02798` changes low two bits; initializer then clears bit two | CONFIRMED RMW |
| `060068C8` | `03C02896` changes upper selection bits; `03C028E4` clears bits 15:14 | CONFIRMED RMW; route interpretation TENTATIVE |
| `060068CC` | `03C02896` constructs two byte-sized settings and stores one halfword | CONFIRMED width/layout; units UNKNOWN |
| `060068D0` | `03C027AE` changes low three bits; initializer then sets bit three | CONFIRMED RMW |
| `06008800/04`, `06008808/0C` | Two channels with setting and count/divisor halves, written by `03C21044`, `03C2108E`, `03C21140` | CONFIRMED register storage; PWM identification is STRONG INFERENCE |
| `0600801C`, `06008028`, `06008034`, `060080AC` | Initializer and later output selection paths write values including `8003`, three and four | CONFIRMED halfword writes; pad/output role TENTATIVE |

The initializer first makes the B004 RMW, then calls `03C2108E` with channel one,
arguments `5DC0`, `40` and zero. That helper computes its own encoded setting,
writes `0600880C`, and calls the native disable helper `03C21044`, which writes
`03FF` to `06008808` for this polarity. The emulator neither recomputes the
native arithmetic nor supplies a return value. Later `03C21140` reads the
already written channel setting to calculate an output level.

The initializer then clears the path controls and writes `8003` to `0600801C`.
Its `170D` byte selects either extra `0600E800/E808` configuration or the zero
branch writing three to `06008034`. Its `170E` byte controls setting bit eight
in `06000004`; zero skips that store. These typed optional-output policies are
documented in [factory resources](ot715-factory-resources.md). The E800 and
clock branches are not generalized into this module.

No polled busy/ready/status value occurs in this initializer or the inspected
configuration helpers. Introducing a delayed completion here would invent a
transaction absent from the observed access sequence.

## State and uncertainty

Every written halfword is retained exactly so the original masks preserve
unrelated bits. In silent mode, only the seven named RMW controls start at zero.
Those reset values are explicitly **TENTATIVE** and traced as
`audio/provisional_reset_read`; they are not proven silicon reset values.
PWM and pad registers have no initial value until firmware writes them.

The paired enable/disable bits produce `audio/output_enable` trace events. This
register model generates no waveform; native enable/disable state and configuration survive
readback. Firmware remains responsible for sequencing and stopping its outputs.
There is no fabricated IRQ, elapsed-duration completion or audio-buffer
consumption. Those behaviors require additional evidence if a later caller
depends on them.

Only the listed halfwords are routed. Adjacent registers, other widths and
out-of-range values stop. This boundary does not make unknown peripheral reads
globally return zero, nor does it add sound-specific behavior to the ARM core.

## Validation

Five focused unit tests in `tests/test_ot715_audio.py` pass. They cover strict reset
reads, compatibility-profile reset scope, native masks preserving unrelated bits, retained
enable/disable/PWM settings, and rejected unknown accesses. A sixth test boots
the external original image and observes `03C1CAA6`, after the original call to
`03C027D6` has returned. It checks the native settings, including B004=`8`,
68C0/C4=`0`,68D0=`8`, computed PWM setting 880C=`103E`, disabled output
8808=`03FF`, and the four pad stores. The two resource branches execute
natively, and all NOR/executable bytes remain unchanged. All six tests passed
with external `OT715_FIRMWARE`; the firmware check skips when it is absent.

The subsequent native boot stopped on the distinct read16 `0600E210` at
`03CEF53C`. Later progress belongs in
[OT bring-up evidence](ot715-bringup.md). Neither this historical checkpoint nor
these tests establish audible playback or completion of the full boot sequence.
