# Initial BFE backup preserves unknown calibration lanes

**CONFIRMED runtime:** the unlocked native callback at `080EB3C0` requests a
halfword read of `80500404`, with R0=`80500400`, R4=`459EC` and saved caller
`400018D1`. The immediately following instruction stores that halfword to
RAM`45A08`. This occurs in the initial branch of the native calibration state
machine; it does not establish a calibration result.

The [MT6223 Rev2.10 manufacturer register map](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=301)
defines `80500404` bits15:13 as read-only CALRCOUT with unspecified reset.
Its low13 writable control bits are separate and retained by `BFEConfiguration`.
The physical CALRCOUT value remains **UNKNOWN**.

**CONFIRMED raw:** the initial sequence is:

| Native PC | Operation |
| --- | --- |
| `080EB3C0` | H16 read`80500404` into R1 |
| `080EB3C2` | H16 store R1 to`45A08` |
| `080EB3C4` | H16 read known passive configuration`80500408` into R0 |
| `080EB3C6` | H16 store R0 to`45A0A` |
| `080EB3C8` | Load already saved ADC configuration word`45A00` into R0 |
| `080EB3CA` | Arithmetic shift R0 by24 into R1, replacing the opaque register and NZC |
| `080EB3CC` | First instruction after verified clobber |

No branch or other output uses the unknown lanes during this tail. An
independent execution of the unchanged external code varied all eight
CALRCOUT possibilities across24 known-control/ADC input combinations
(192 executions). Final registers and flags were identical within each
known-input combination. Only RAM`45A09` bits`E0` differed; the other saved
bytes remained identical. This is a dataflow proof, not a measured input.

The initial helper, including its literal pools, is external ROM
`080EB304..080EBA8C`. The copied callback dispatcher at
`40001868..4000191C` must match its external source
`0827DDF8..0827DEAC`. Admission checks its saved LR at`SP+44`=`400018D1`
and the outer return at`SP+6C`=`400017B3`, a bounded SRAM frame, initial
state bytes`459EC..459EE`=`0000` and the native assertion input
H16`E0000`=`009C`.

**EMULATOR POLICY:** `OpaqueBFEBackup` is disabled by default. Its only read
admission is the exact initial backup above. It gets the known low13 from
`BFEConfiguration.calrcout_control_value()` and the known`80500408` halfword
from that component's normal passive-configuration read. The high3 lanes use
an opaque zero representative. Both exact RAM stores must be observed, all
other writes or instruction/IRQ divergence before`080EB3CC` stop, and the
known ADC word must replace R0/R1/NZCV as the native code requires.

The unknown lanes persist after the tail: bit mask`E000` in the saved
halfword, byte mask`E0` at`45A09`. The low byte`45A08` is fully known and
can be read. Every architectural or functional read/fetch that overlaps
`45A09` stops, including unaligned, wider and bulk accesses. Diagnostic
inspection is separate. A subsequent CPU overwrite covering that byte can
release its uncertainty; an overwrite of the low byte alone cannot. The
initial save does not clear its own uncertainty in either hook order.

This component permits **no restore/RMW exceptions**. Static follow-up
evidence identifies direct restores at`080EB4AE/B4B0`,
`080EBA3A/BA3C` and`080EBD76/BD78`. The state machine also reads the saved
DWORD at`080EB8F6`, `080EB90A`, `080EB9B2` and`080EB9C6`; those updates
change bits25:28 in the adjacent`80500408` halfword and preserve CALRCOUT.
The separate updater `080EBC8C` reads the DWORD at`080EBCF2`, changes low3
and bits25:28, and writes it at`080EBD30`. Supporting original C is
`sub_EB04C`, lines253750–254115, and `sub_EB9A4`, lines254250–254281.
These observations do not establish every possible alias or caller. The
persistent guards stop before any later use, so no alias completeness is
assumed and none of these future operations is enabled by the initial policy.

API: constructor receives `memory_read`, `registers`, `known_calrc_control`,
`known_misc_value` and optional`enabled`. The common control methods are
`read_override`, `observe_instruction` and `observe_guest_write`. RAM stores
execute normally; `write_override` delegates. Wire persistent
`check_guest_read`, `check_functional_read`, `check_code_fetch` and
`observe_persistent_write` separately, using the stable`unknown_range` and
current`unknown_byte_mask`. The pending global observer alone records the
two stores; the persistent observer never learns the initial opaque lanes.

Validation: focused component tests include both hook orders, disabled and
strict cases, live code/source/caller changes, every consumption route, known
overwrites and the unchanged external native tail. No physical calibration,
RF result, DSP result, restore exception or GUI milestone is claimed. Changes
remain uncommitted under the user's milestone freeze.
