# Explicit virtual ADC board inputs

The user approved these virtual inputs on2026-11-02. The active unlocked
profile explicitly selects`adc_policy=virtual-battery`, voltage raw684 and
temperature raw294. Default profiles remain strict with unknown inputs;
`--set adc_policy=strict` restores the diagnostic ADC boundary.

Before approval, the strict cold run stopped at the essential CON0 poll
`08108C3A`, after 63,631,177 admissions. Its
actual AUXEV1 timing request occurred at63,509,600 with selected mask`0041`.
A new reset-to-runtime run is checking the enabled policy. No later GUI or
input acceptance is inferred from its component tests.

The concrete proposal is to supply explicit virtual nominal battery and
temperature test conditions for only the two channels the firmware currently
requests. The firmware continues to execute its own polling, conversions and
branches; no native instruction or assertion is bypassed.

| ADC channel | Explicit raw code | Native converted result | Interpretation |
| --- | --- | --- | --- |
| 6 | 684 (`02AC`) | Battery quantity3,801,700; native bracket1 between3.5M and4M | Deliberate nominal approximately3.8V test condition. |
| 0 | 294 (`0126`) | Voltage quantity823,650, then native temperature25,025 | Deliberate nominal approximately25°C test condition. |

The physical-unit interpretation and channel names are **STRONG INFERENCE**
from the actual creation/getter/native-consumer paths documented in
[ADC descriptor evidence](adc-descriptor-evidence.md). They are not recovered
board measurements or physical calibration. The underlying ROM-backed default
affine coefficients and native conversions are **CONFIRMED** by isolated
execution of the external unlocked image. Physical voltage, temperature, SAR
latency and accuracy remain **UNKNOWN**.

## Concrete interface and causal boundary

The separate `VirtualAuxiliaryADC` subclass preserves `AuxiliaryADC` and all93
of its strict tests. Construction requires an explicit mapping with exactly
channels0 and6, each an integer raw code in0..1023. There are no default input
codes. The review configuration is:

```python
VirtualAuxiliaryADC(
    backing,
    raw_samples={6: 684, 0: 294},
    timing_snapshot=actual_tdma.snapshot,
    enabled=False,
)
```

The enable flag is read-only after construction. There is no late-enable or
request-history-seeding API, and inherited nonzero CON0 is rejected. With the
default disabled flag, reads/writes/events retain the strict parent behavior:
no virtual sample or completion is supplied.

If separately approved and enabled, the candidate still requires the actual
native CON3`0B98`, CON1 IMM selectors all0, SYN7=0 and a fresh CON0 request epoch. Before the real
matching AUXEV1 it permits only the already supported digital accumulation of
MCU SYN bits. Data reads remain unavailable. At the actual matching event it
publishes only the selected explicit codes and applies native AUTOCLR1 to the
selected SYN mask. This is an **EMULATOR POLICY of atomic virtual completion
at the digital trigger**, not a claim about physical SAR warm-up/conversion
duration. Completed control readback returns cleared CON0 and virtual-idle
STA; sample registers remain read-only.

Every functional completed control/sample read corroborates the owner's
monotonic epoch, clock, counter, time, cumulative event count and observed
notifications. Notification counter/phase must match the captured actual
active AUXEV1 comparator. Missing/extra/replayed/future notifications cannot
expose data; a changed comparator within an epoch remains diagnostic. The
callback never recursively advances the timer. These checks are separate from
the supplied sample values and cannot authenticate physical measurements.

A new native nonzero request invalidates prior sample availability and starts
a new timing epoch. It needs another actual matching event before any new
sample can be read. An unselected channel cannot consume configured or
previous-epoch data. Later timer events after AUTOCLR, without a new native
request, do not republish an earlier conversion.

Only channels0 and6 are supported; requests or reads for other channels remain
diagnostic. There is no ADC IRQ, RF calibration result, physical battery or
temperature model, SAR engine, arbitrary peripheral fallback, or ordinary
guest-memory write. The raw configuration hash is
`e7aacb69e7e0ba2e87f4321a5ec78c281463f31de5c7e2dedda0c117d8352126`
(sorted channel byte followed by LE16 raw code for each channel).

## Evidence and checks

The external isolated-conversion report is
`%LOCALAPPDATA%/w5200emu/ot208/research/adc-native-defaults/virtual-review-codes.json`,
SHA256 `6beec3f67896508fb7c5dcaca62a74828b58e4487c42906a10bf77eafbc64f75`.
It explicitly records `live_machine_modified=false` and
`virtual_sample_policy_enabled=false`.

For channel6, native affine `081089F0` returns3,801,702; native division by100
and factor100 produce3,801,700. Native `081992BC` selects bracket1. For
channel0 the affine result1,647,342 is divided by100 and multiplied by50 to
produce823,650; native `0822C888` returns25,025. The defaults are supplied ROM
data, not recovered measured calibration. See the descriptor evidence for
exact helper hashes and the independent conversion tests.

**151 related checks passed** in independent review with the external unlocked
input:47 candidate checks,93 unchanged strict ADC checks,7 Board/TDMA
integration checks, and4 isolated native conversion checks. Candidate tests
cover exact before/at-trigger boundaries, missing/forged/replayed notifications,
the balanced forged/lost-event counterexample, fresh repeated epochs, immutable
explicit input configuration, unknown channels, widths, read-only data, no IRQ
or guest-RAM mutation, and the unchanged native CON0 poll/data consumer for
both channels. Firmware and reference C remain external; the C is not compiled.

The module is now selected only by the explicit unlocked virtual-battery
profile, with both10-bit inputs required. Seven additional full-machine
integration fixtures verify selection, the actual native poll/data path,
fresh-request timing, strict-mode fallback and unknown-channel rejection;
the combined group passes158 checks.

CONFIRMED cold execution in the external capture
`runs/cold-unlocked-virtual-battery-20261102` completes three actual request
epochs and six sample reads, then reaches the native IDLE task at69,920,761
admissions. Native RAM retains averages684.0/294.0, converted values3,801,700/
823,650, voltage/temperature bracket1/1 and flags11. It records183 validated
task dispatches and125,598 native flash program halfwords. Later unselected
timer events do not republish the samples. Physical accuracy remains UNKNOWN.
Only the original startup logo is rendered; Home and physical-key acceptance
remain OPEN. Changes remain uncommitted under the user's hold.
