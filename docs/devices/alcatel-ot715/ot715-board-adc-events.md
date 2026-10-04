# OT-715 asynchronous board ADC completion

The serial ADC now has an OT-only event connection to the original **source3**
handler. A real configured conversion must reach its deadline, and the
firmware's CC mask must permit the ADC cause, before the connection can
assert. The native interrupt handler, deferred-work publication, ADC worker,
queued callback and RTOS message stores execute unchanged.

This closes a separate boundary from the
[channel6 sample](ot715-adc-channel6.md) and
[detection thresholds](ot715-detection-resources.md). In the fresh reset
`artifacts/devices/alcatel-ot715/ot715-detection-reset-recovery`, CE36 started at tick8891 and its
sample was ready at8893, but no EA/A8 read or C08BCE callback occurred through
tick11999. The asynchronous queue was busy and retained the callback; merely
making polling data readable could not cause its consumer to run.

## Raw instruction chain

The authoritative external image has SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Physical addresses use raw+03A00000. The copied low routines below come from
raw00507188+PC. The supplied C representation identifies related functions,
but its simplified handlers omit relevant branches and queue operations;
the following claims were checked in the raw ARM/Thumb instructions.

**CONFIRMED source registration:** original low6414 masks sources, loads
literal64DC=0000612D at643E, and executes `STR R1,[R0,#0C]` at6440 with
R0=0004192C. This installs612D in **source3's** handler slot. Low6450/6452
unmasks bit0008 through the original unmask helper. The separate literal
64E0=00006107 is stored at4192C+1C for **source7**. An initial investigation
mistakenly associated612D with that later store; both native-backend tests
now execute registration and check the two distinct slots to prevent this
error recurring.

**CONFIRMED status consumer:** low612C reads a halfword from06004018 at6132
and stores it at030808FC. If bit15 is clear, either bit0 or bit1 calls the
board-status routine through low2ED48 to03C1B850. Bits2/3 have other guarded
consumers and are not manufactured by this implementation. The source3
handler has one status read and no separate write acknowledging this cause.

**CONFIRMED deferred path:** 03C1B850 calls03C1B556, which sends byte command
EA and retrieves its one-byte status. It passes the status and original
worker pointer03C1B759 to03C3D2C0. The worker03C1B758 tests status bit0,
requires the native queue's busy byte0308086D, clears that byte, and calls
03C1B5E6 for the original A8 two-byte result. It reads the queued hardware
channel and callback, then calls that callback through03C3A710. For the
captured request these are channel6 and03C08BCF. The callback writes the
sample and logical selector8 into the original1985 message before the
native RTOS send at03C38B54. No host call substitutes for this path.

## Explicit provisional behavior

The connection models only the configured ADC cause. Its scope and remaining
uncertainty are deliberate:

- **CONFIRMED:** 03C1B57A changes selected bits of the cached CC byte and
  transmits it. Original early boot sendsCCFF and polls conversions;
  original startup later sendsCC00 before asynchronous requests.
- **STRONG INFERENCE:** CC bit0 set masks the ADC cause; clearing it permits
  assertion. An unwritten mask does not authorize an event. An unread
  completion stays pending while masked and can assert on later unmask.
- **PROVISIONAL:** an assertion latches bit0 at06004018. Both bit0 and bit1
  reach the same original ADC-status consumer, but their physical edge
  polarities are unknown. No falling-edge, other GPIO or miscellaneous
  board cause is synthesized.
- **STRONG INFERENCE:** the original halfword status read consumes this
  local event latch and deasserts source3. The no-event value8000 is
  **TENTATIVE**, consistent with the handler's bit15 exclusion and adjacent
  established event registers. Reading the interrupt controller's pending
  state does not acknowledge it.
- **PROVISIONAL acknowledgement boundary:** consuming the A8 result clears
  the ADC's interrupt cause and its assertion level. It preserves the
  existing readiness value until the next conversion. The exact electrical
  distinction between EA status acknowledgement and A8 acknowledgement has
  not been recovered. The consumed SoC event cannot continuously retrigger
  just because polling readiness remains high.

The SoC event latch is separate from the CC mask and ADC result state.
Masking after an event has already latched does not erase that event;
reading06004018 acknowledges only source3. A masked synchronous conversion
whose result has already been read cannot reappear when startup clears CC.
The independent interrupt controller still applies its own masks, priorities,
CPU eligibility and exception semantics.06000810's electrical effect remains
unknown; this change adds none.

`BoardEvents` owns only06004018..19 and rejects other widths, shifted reads
and all writes. It is enabled only by the OT factory compatibility profile;
strict mode provides neither event status nor ADC samples. Serial FIFO IRQs
remain unmodeled: this is the external board device's separate ready event.
Trace records and the `board_events` snapshot expose assertion, consumption
and counts. LG and the generic CPU are unchanged.

## Validation

The new15 board-event tests plus existing22 serial tests pass **37 tests with
no skips** in21.54s. Tests cover conversion-driven delay, known versus
unknown CC masks, late unmask, read-to-clear, retained causes while CPU
masked, independent source7 preservation, no stale synchronous-boot event,
repeated completed conversions, strict mode and unsupported accesses.

Both Python and native hook backends execute the original reset through the
existing board-initialization checkpoint, original low6414 registration,
native queue/start, native source3 handler and serial status read. The
isolated fixture captures the original deferred-work publication, executes
that exact worker, and reaches the original callback's event1985/sample1023/
selector8 stores immediately before the RTOS send. Only the scheduler
publication boundary is a fixture stand-in. No ADC handler or
callback is replaced, and mapped NOR remains byte-identical. This bounded
test is not a claim of full-reset callback delivery; fresh integrated
progress is recorded in [OT715_STATUS.md](../../../OT715_STATUS.md).

The integrated reset `artifacts/devices/alcatel-ot715/ot715-board-irq-reset` subsequently confirms
the entire path without fixture stand-ins. Two source-3 events are delivered
and acknowledged, original callbacks execute at 8897 and 8906, and the real
two-sample classifier computes unmatched result 21 at 8906. At 11999 the guest has 502
context switches, no pending ADC cause and no trap; protected NOR remains
unchanged. Each bounded 1163/1161/1169 read completes once.
