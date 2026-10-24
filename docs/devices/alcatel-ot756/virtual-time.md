# OT-756 virtual time allowances

**Virtual policy; physical clock rate UNKNOWN.** Normal execution retains the
profile's `counter_ticks_per_opportunity` (32 in the supported HLE defaults).
Requested CPU work, completed instructions, board ticks and host elapsed time
remain separate quantities.

The OT-756 diagnostic API accepts
`machine.run(1, quantum=1000, device_ticks=1024)`. The optional `device_ticks`
argument supplies 1–65535 raw virtual ticks for each ordinary completed run
epoch in that invocation. Its default is the unchanged profile value. An
invalid argument fails before CPU or device changes. A NOR instruction retry
retains its existing replay behavior and advances no epoch.

Every clocked device receives the same elapsed interval through the existing
ordering: counter, alarms, frame/queued timers, processor completions, NOR,
serial ports, power/startup and SIM transport. Causes, acknowledgements and
native IRQ/timer callbacks continue to run normally. Crossing several frame
periods retains the existing coalescing behavior; it does not manufacture one
native service for every crossed period. This API does not edit guest timer
records, task queues or deadlines.

The override belongs to the invocation, like `quantum`. Save states retain the
actual accumulated clocks, pending transactions and CPU state; a subsequent
ordinary run resumes the saved profile default. A diagnostic using an override
must record it and its work budget in its run manifest. It is not a CPU MHz
setting, a calibrated oscillator value, or evidence of equivalent execution
under another allowance.

**CONFIRMED — controlled native reset work and state round trip:** focused091
passes 66 selected cases: 11 new allowance/atomicity/save-load checks, 54 timer
checks and one original reset-to-relocation check, with the supported external
image configured and no skips. The new tests run short original reset work;
they do not establish an Infrared timeout. Full regression remains deferred.
