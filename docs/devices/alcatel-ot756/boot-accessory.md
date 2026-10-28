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

The 2026-10-29 focused board-input, retained clock-control and CLI-default
selection passes **107 checks, zero failures/errors/skips**. These are input
and configuration contracts, including read-width rejection, absence of guest
memory inspection and unchanged UART/IRQ/clock state while sampling. They do
not establish a native cold boot or UART acquisition.
