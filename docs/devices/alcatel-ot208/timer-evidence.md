# Timer evidence and periodic model

The implemented gated counter uses deterministic instruction admissions;
physical clock calibration remains UNKNOWN. Countdown/status behavior is modeled
and independently tested. Original-image task wakeups remain unaccepted because
normal bootstrap still reaches the Security Engine boundary first.

## Documented peripheral contract, not runtime acceptance

The matching [manufacturer datasheet, section3.15](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=156)
defines control bit15 as enable and bit14 as repeat mode. Status10 is read-clear,
with bits0/1 for timers1/2. Prescalers divide a common source by powers of two.
Running period updates take effect on reload. These are CONFIRMED documentation
facts, corroborated by native register usage.

Native corroboration includes18FC84 halfword period/control programming,
18FCFE prescaler writes, and E3882 reading status once before dispatching saved
bits. SRAM40001CF4 corresponds to source0827E398 and sets8000 for channels1/2
or bit0 for channel3. SRAM40001C98 corresponds to0827E33C and clears8000 or
writesFFFE for channel3; its stop path discards a status read.

The model preserves32admissions per tick at prescale4 and scales the other
prescalers from the same source. Instruction timing, a fresh periodic-start
phase, retained free-counter phase and an unchanged EN field after one-shot
completion are explicit EMULATOR POLICY. Zero periods remain diagnostic.
Tests cover simultaneous channels, deferred reloads, coalesced status, exact
deadlines, restart and counter wrap.

Native logical source10 maps through the firmware-created inverse table to
hardware line9. The documented level-sensitive mode at CIRQ30 requires a
request to remain asserted until the read-clear status is consumed; a single
pulse would be insufficient. The controller now retains device levels through
EOI and distinguishes them from edge requests. Synthetic timer/controller tests
verify read-clear withdrawal without dropping another peripheral's request.
Machine execution now advances GPT at each CPU slice boundary and limits a slice
to the next timer deadline. Logical source10 is coupled to a controller level
only after native scatterload and an exact comparison of the firmware-created
inverse map at `E5D8` against its variant's ROM table. The host does not install
the map. A read-clear status withdraws that level at the following boundary.
Physical calibration and native scheduler execution remain separate acceptance
requirements.

Validation:63 timer/controller tests and449 configured OT-208 checks pass.
An actual original-image run retains the authentic first frame and strict
mode2 stop at080D6A4C. This does not establish native periodic tasking.

Integration validation adds five independent delivery tests: both variant map
locations, deadline-bounded CPU work, level assertion/read-clear withdrawal,
uninstalled-map isolation and an earlier caller budget. Together the focused
timer/controller/delivery scope passes68 tests. Configured native checks retain
the original mode2 boundary and the unlocked mode14 boundary after its801 flash
programs; no periodic GPT expiration occurs before either stop. Neither result
establishes task wakeups or an interactive host-key transition.
