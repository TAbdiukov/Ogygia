# OT-715 virtual CPU clock

`VirtualClock` is an OT-only compatibility component. It converts the configured
instruction quantum into CPU work for one unchanged peripheral-time slice.
It does not set a calibration result, alter a firmware branch, or implement a
cycle-accurate ARM clock. The generic core has no automatic clock scaling.

The CPU selector is bits `0070` of halfword `06000000`. The virtual board gives
selector zero one unit of CPU work and selector `0010` six units. This encoding
is **PROVISIONAL** board policy because the factory clock table is missing.
Absolute frequencies remain **UNKNOWN**. The sixfold relationship is a
**STRONG INFERENCE** from the original `03C1C1E6..03C1C1F8` instructions: they
multiply the new timer measurement by six and compare it with the saved
baseline, allowing a difference of eight. The low selector's CPU association
is also supported by the baseline calibration clearing only that field.

Selectors `0020..0070` and source/mode bit `8000` stop explicitly. Other retained
register bits do not affect this component's CPU ratio; their independent
electrical clock functions are not established. Changing selectors takes
effect when the machine next chooses an instruction budget, so this remains
quantum-based timing. Timer reads themselves never advance time.

`SystemControl.CLOCK_MODE`, halfword `06000004`, retains exact guest writes.
Its initial value is unknown by default; the compatibility machine may supply
explicit reset zero. The native clock-table application preserves existing bit
`0100` when replacing this halfword. This storage model invents neither PLL
lock status nor an additional frequency effect.

Focused tests check selector masks, unknown states, register width/reset rules,
CPU-work scaling with unchanged peripheral ticks, the generic core's unscaled
budget when no component is installed, and the original external firmware's
clock-mode bit preservation and sixfold comparison. Full native calibration and
boot validation belong to the machine integration; component tests alone do not
establish successful boot.

## GSM timebase and ARM frequency are separate

ETSI [GSM 05.10, clauses 3 and 6](https://www.etsi.org/deliver/etsi_gts/05/0510/05.00.00_60/gsmts_0510v050000p.pdf)
specifies radio counters, synchronization and frequency accuracy. Its 625
quarter-bit periods per timeslot, eight timeslots per frame and `12/13` µs
quarter-bit period imply `60/13` ms per frame, or `650/3` frames/second. This
agrees with the original firmware's time-unit conversions and the modeled
frame rate. It does not establish an ARM oscillator or instruction throughput.
[GSM 04.13, clause 1](https://www.etsi.org/deliver/etsi_gts/04/0413/05.00.00_60/gsmts_0413v050000p.pdf)
defines measurable whole-handset signaling performance. Neither specification
provides a minimum ARM CPU clock to apply to this emulator.

The configured instruction quantum is a work budget, not MHz. A default
deterministic slice permits 1,000 original instructions, or 6,000 with selector
`0010`; elapsed mode can advance several board phases or none at a slice
boundary. Requested work, committed instructions, modeled time and host time
must therefore be measured separately. Raising that budget can change native
calibration and scheduling, and does not by itself remove host callback costs.
Absolute ARM frequency remains **UNKNOWN** until device-specific evidence
establishes it.

The user's real-device startup reference is approximately two seconds before
the first nonblank frame, three seconds of animation synchronized with the
startup tune, then one second to the main screen. Performance validation should
report those stages separately rather than treating the existing 3.051888-second
sound score as evidence that the whole startup runs at normal speed.
