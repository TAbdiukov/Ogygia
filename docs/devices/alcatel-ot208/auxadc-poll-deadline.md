# Bounded polling before an actual AUXADC trigger

The unlocked continuation reached native `08108C3A` polling halfword
`80270000=0040`. The generic emulator watchdog stopped after10,001 identical
reads. This was a false stall: the already programmed, enabled actual AUXEV1
had not reached its next comparator boundary.

CONFIRMED runtime metadata in external capture
`cold-unlocked-runtime-audio-20261102`:

| Property | Device-clock ticks / TDMA state |
| --- | --- |
| Native request epoch5 baseline |94,895,163; counter473, phase27 |
| State at watchdog stop |95,021,584; counter4424, phase16 |
| Enabled AUX events |3; active AUXEV1 position4675 |
| AUXEV1 count at request and stop |590, unchanged |
| First future matching event |95,029,600 |
| Remaining time at stop |8,016 virtual device ticks |

TDMA uses the explicit32-device-ticks-per-qbit policy. The first matching
boundary follows the request by134,437 ticks; the stop occurred after126,421.
There was no missing or forged notification and no new ADC mode to infer.
These are emulator clock units, not physical latency or CPU-frequency claims.

The raw polling loop is `08108C3A` LDRH, `08108C3C` ANDS and
`08108C3E` BNE. It waits for the selected native SYN bit to clear before
reading the sample at `08108C44`. The original supplied C `sub_1085A4`,
lines286240–286244, corroborates that wait without a native read-count timeout.
The source-prefix match is nonuniform: unlocked code at `08108C14`
matches original file offset`1085D4`. The10,000-read limit belongs to the
emulator's diagnostic watchdog, not the firmware.

`VirtualAuxiliaryADC.pending_poll_deadline(address,width)` provides a bounded
watchdog hint for the already approved virtual ADC policy. It supplies no
control value or sample, obtains no new timing snapshot, and changes no state.
It applies only to halfword CON0 polling during an uncompleted, untriggered
request for the configured channels0/6 with native CON3 and known immediate
selectors0. The captured request/current counter metadata must remain exact:
same clock epoch/divisor/wrap, enabled unchanged AUXEV1 position, consistent
counter/phase arithmetic and no intervening AUXEV1 notification or count change.

The absolute deadline is the first strictly future matching comparator after
the original request baseline. Repeated polls never move it to another frame.
At or after that fixed deadline, or with inconsistent metadata, the helper
returns no extension. Board retains its poll counter and may defer the generic
watchdog only while the actual device clock is strictly before that deadline.
Unrelated polls retain the original limit. A lost event remains diagnostic.

The existing timing callback alone still publishes the explicit virtual raw
inputs and clears SYN under its prior AUTOCLR policy. This change supplies no
earlier completion, additional channel, physical conversion, status guess or
IRQ. The handset's physical ADC behavior remains UNKNOWN.

`tests/test_ot208_auxadc_poll_deadline.py` checks the captured arithmetic,
read-only/stable deadline, wrap boundary, expired deadline and invalid metadata.
Its optional external-image fixture executes the native poll beyond the
unchanged10,000-read limit until the real TDMA event, then reads the previously
approved raw684 input. It also checks an unrelated stationary poll still stops.
External-image checks skip when `OT208_UNLOCKED_FIRMWARE` is absent.

CONFIRMED controlled continuation keeps the existing poll count and waits
through2,672 deferred reads. The actual AUXEV1 callback at device95,029,600
completes request epoch5 and native code consumes the approved raw684. All
five epochs are verified, with eight native sample reads total. The next stop
is an unsupported SIM interrupt-enable write at080F6EB4,84,397,233 admissions
and126,650 native flash program halfwords. No physical ADC result is inferred.
