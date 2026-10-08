# OT-715 SIM idle timer resources 1309 and 130A

The fresh SLEEP-correct reset in `artifacts/devices/alcatel-ot715/ot715-sim-sleep-reset` completes
five native card APDUs, including `A0FA000000 -> 9000`, then reaches the
original resource getter for `130A` at tick 6064. Saved LR is `C2187D` and
the wrapper's stacked return is `C22F41`. The C representation of `C22EEA`
omits this entire conditional timer path; the following evidence comes from
the raw instructions.

## Native contract

`C22EEA(20)` enters the idle state after the completed command. If its current
native conditions permit the deferred action and timer handle `03084D10`
is `FFFF`, it allocates a 20-byte message. Original stores set both endpoints
from `[030848B8]` and event `12B7`, with the packet pointer at `03084D0C`.

| Code | Confirmed use |
| --- | --- |
| `C22F3C -> C2186E` | Native tag-13 wrapper requests `130A`. |
| `C22F40` | `LDRB R6,[R0]`: exactly one unsigned unit-selector byte. |
| `C22F46 -> C2186E` | Wrapper requests `1309`. |
| `C22F4A` | `LDRH R0,[R0]`: exactly one aligned unsigned halfword delay. |
| `C22F4C..C22F58` | Calls original `C38DE4` with handle pointer, packet, delay, unit and zero fifth argument. |
| `C38DE4 -> C413C0 -> AFBA` | Original generic timer registration path. |
| `AF30` | Native conversion rejects unit selectors outside its table; unit 3 computes `floor(delay*13/6)+1`. |

The selected pair is **PROVISIONAL** `1309=5`, `130A=3`. Nearby original
serial timers already use positive magnitude 5 and selector 3. The resource
default and physical units remain unknown. This explicit short positive delay
is not a success status or a disabled timer: the original code still schedules
the real message and handles its eventual expiry. Its native conversion is
11 internal timer counts. No host code changes the SIM service state, calls
the timer callback, or constructs a firmware completion.

`SimIdleResourceGuard` checks the exact wrapper returns, current caller
registers, inactive timer slot, original packet header, owned factory record,
raw load/consumer instructions and copied timer converter. The load order and
final timer arguments are checked without changing them. Other fields and
other callers remain explicit diagnostics. Snapshots expose the values,
field addresses, load count and submitted native timer requests.

## Historical directory layout and reset requirement

The addresses below describe the earlier separate `04000000` synthetic region,
when these fields were added. The current [factory directory](ot715-factory-resources.md)
occupies the guarded virtual NOR tail at `03FFE014`; guards derive field pointers
from its constructed records. These older addresses are not current pointers.

Tag 13 remains at `04000630`, with its record growing from 112 to 116 bytes.
`1309` is at aligned address `0400068C`; `130A` follows at `0400068E`.
The hidden unsupported `1305` storage padding grows from one to two bytes.
Both getter and length requests for `1305` still stop, so padding never
becomes a synthetic hardware field. Later `1310..1314` halfwords remain
aligned. Tag-13 fields from `130D` onward and subsequent records move by four
bytes; `1308` moves by one byte and remains byte-sized.

Subsequent tag `17/1A/14/19` records also move by four bytes. Therefore a
retained guest with cached synthetic pointers had to restart from its real
reset vector. Current complete states must match the full factory and board
policy; create new states after Reset rather than replacing resource bytes.

## Validation

**59 tests passed** with external `OT715_FIRMWARE`: ten focused SIM-idle
resource cases plus the existing factory-resource checks. Original instructions
perform both lookups, byte/halfword loads, timer-wrapper call, interworking to
copied timer code, and selector-3 conversion to 11. The isolated fixture stops
before the timer's RTOS lock/allocation because it has no running scheduler;
it does not stub the timer or invent completion. The integrated reset is the
separate validation of real task scheduling and eventual event delivery.

The fresh integrated reset subsequently passes both getters and reaches 14999
without a trap, observing 68 native loads and 34 original timer registrations.
Card transactions continue through the real tasks. At 12188 the native UI
query reports the SIM present; by 16248 the firmware completes 106 card APDUs.
The later unrelated DSP audio-disable boundary is now addressed, and physical
keys reach the [original menu](ot715-interactive-boot.md). No timer callback,
queue result or SIM-ready state was manufactured.

Tests also reject changed data, live code, converter, packet, active handle,
and timer arguments; check hidden-padding rejection and later alignment;
and verify that external firmware bytes remain unchanged. No LG firmware
regression run was performed for this OT-only resource increment.
