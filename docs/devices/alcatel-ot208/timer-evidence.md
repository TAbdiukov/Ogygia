# Timer evidence and remaining periodic work

The implemented gated counter uses deterministic instruction admissions;
physical clock calibration remains UNKNOWN. Periodic starts/status are still
diagnostic, because original bootstrap has not reached accepted tasking.

## Documented peripheral contract, not runtime acceptance

The matching [manufacturer datasheet, section3.15](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=156)
defines control bit15 as enable and bit14 as repeat mode. Status10 is read-clear,
with bits0/1 for timers1/2. Prescalers divide a common source by powers of two.
Running period updates take effect on reload. These details are confirmed
documentation evidence; they are not implemented/accepted periodic behavior.

Native corroboration includes18FC84 halfword period/control programming,
18FCFE prescaler writes, and E3882 reading status once before dispatching saved
bits. SRAM40001CF4 corresponds to source0827E398 and sets8000 for channels1/2
or bit0 for channel3. SRAM40001C98 corresponds to0827E33C and clears8000 or
writesFFFE for channel3; its stop path discards a status read.

The current 32-admission free-counter tick at prescale4 could be preserved by
an explicit common-source policy of2admissions and divisors2^p. This is a
candidate virtual timing policy, not measured hardware frequency. Zero-period,
restart phase and deadline integration need narrow tests when first exercised.

Native logical source10 maps through the firmware-created inverse table to
hardware line9. The documented level-sensitive mode at CIRQ30 requires a
request to remain asserted until the read-clear status is consumed; a single
pulse would be insufficient. Controller level coupling must be implemented
and validated before claiming native periodic wakeups or interactive UI.
