# Native boot accessory inputs

`virtual_boot_accessory` is an optional virtual cable/strap input. It supplies
hardware levels consumed by original cold-start instructions; it does not
open a driver, invoke a guest function, edit RAM/CPU state, or synthesize UART
bytes. The default is `null`, omitted from saved profile identity, preserving
existing startup and archive behavior.

Select `diagnostic-uart0` or `diagnostic-uart1` in an external JSON profile:

```json
{"virtual_boot_accessory":"diagnostic-uart0","startup_latch":0,"hold_startup_contact":false,"virtual_full_battery":false}
```

These inputs are a virtual board policy. The supplied binary establishes how
firmware interprets the sampled bits; physical connector pins, resistor values
and reset electrical levels remain unknown. Native diagnostic service activation
and complete UART extraction require separate runtime validation.

The configured accessory adds bit `0x1000` to reads of startup latch
`0600080C`. Original `B477DC` reads that halfword and merges it into native
startup sources; original `B47818` capability filtering preserves that bit.
Original `B48EB4` admits source `0x1000` as accepted mask `8`, so no fabricated
power-key admission or fixed contact hold is needed.

Original `B4A0D0` tests source bit `0x1000`, then executes halfword reads at:

| Consumer | Register | Input supplied |
| --- | --- | --- |
| `B4A13A` | `060080D4` | Selector `2 << 3` for UART 0 or `3 << 3` for UART 1 |
| `B4A17A` | `060080B4` | External input bit 15 high, combined with existing native control storage |

Selector 2 becomes native mode 2, selecting accessory 6; selector 3 becomes
mode 6, selecting accessory 10. Original accessory arbitration publishes the
change. Original diagnostic callbacks `B3E16A/B3E186` select channel 0/1 and
signal the native diagnostic task, whose original `B3E0E4` opens the UART.
Halfword control writes at `060080B4` retain their existing stored low/control
bits; they do not drive the external input level. `060080D4` has no host write
path. Reads of these accessory registers accept the evidenced halfword width.

The client still needs a real native diagnostic handshake and validated reads.
An asserted virtual strap is not evidence that the complete boot/service route
has run. See [UART acquisition](uart-dump.md) for protocol and integrity details.

An explicit `startup_latch: 8` supplies the original RTC/alarm wake source,
optionally combined with either cable. With the cable the hardware latch reads
`1008`; firmware itself publishes accepted mask `18`. The unchanged capability
field `1502` (decimal 5378), byte `87` at `02FFDCB1`, enables source 8 through its
bit `02`. Original `B47818` preserves that source and calls `B5E50A`, whose only
effect is the native store of alarm state 3 at `6026`. The same state is used
by the original RTC compare-programming and fired-alarm routines; a physical
power-on alarm latch's electrical implementation is not established.

For this alarm route, original `B48F1E` adds accepted bit `10` after the cable's
accepted bit 8. Original `B48830` tests accepted bit `10` and omits its early
startup logo block. No host branch, PC, accepted word or LCD result changes.
This is useful for exercising the native alarm cold start; it does not suppress
the later unconditional `B3651E` filesystem/NOR initialization before accessory
arbitration. All other startup latch values remain restricted to the retained
0 and `10` inputs. The default and normal contact startup are unchanged.

The 2026-10-29 focused board-input, retained clock-control and CLI-default
selection passes **107 checks, zero failures/errors/skips**. These are input
and configuration contracts, including read-width rejection, absence of guest
memory inspection and unchanged UART/IRQ/clock state while sampling. They do
not establish a native cold boot or UART acquisition.

## Passive native admission boundary

The original source-`1000` path publishes accepted mask `8` at `B48F10`, then
branches from `B48F42` to the common epilogue at `B48F5C` without taking the
power-contact path. The passive admission observer recognizes this separately
from the retained contact/store witness. It requires the configured boot cable,
Thumb SVC, the exact predecessor, source register `R4=1000`, owner register
`R5=031680BC`, the original source cell and accepted mask, and the complete
original helper instructions/literals. The native caller frame must be in
ordinary writable memory with the saved `B489ED` return and current leaf return
`B48EBB`. It records `STARTUP_ADMISSION` only; it neither changes guest registers
or RAM nor releases a host contact on this path. The LCD startup-frame observer
and its existing prerequisite checks remain in place.

The combined alarm/cable observer additionally accepts exactly source `1008`
and accepted mask `18` with explicit profile latch 8. The original helper byte
span includes both stores at `B48F10` and `B48F1E`; the final predecessor remains
`B48F42`, and the same native caller frame and return witnesses are required.
The observer records admission only. It does not claim a skipped logo as an LCD
startup frame.

The focused passive-admission and boot-input selection passes **39 checks with
zero failures/errors/skips**. Declared mock witnesses test rejection and
observer side effects; no live firmware frame is injected. A complete original
cold run must separately establish the actual path and UART service result.

The alarm extension's focused admission, cable-input and CLI-profile selection
passes **82 checks, zero failures/errors/skips**. It covers both cable choices,
the combined input, unchanged defaults and rejection of mismatched native
source/publication witnesses. These declared inputs and mock witnesses are
separate from an actual cold-run acceptance.
