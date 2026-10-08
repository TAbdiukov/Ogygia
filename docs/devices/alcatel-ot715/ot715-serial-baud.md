# OT-715 serial baud factory byte

The default OT-only factory adapter supplies **131E = one byte, value7** to
the observed native channel1 configuration caller. This is a **PROVISIONAL
virtual-board default**, not recovered factory data. Seven retains the divisor
already selected by the preceding original port opener. Strict mode supplies
neither this field nor a replacement getter. LG W5200 is unaffected.

## Raw instruction evidence

The original event1982 path opens channel1 through `03C417F0` and low `698C` /
`766C`. A captured native initialization writes divisor low/high `29/00`, line
control `70`, and control `79` at the byte-wide `0600A800` port. Its next call is:

* `03C1FEBA` loads the literal131E; `03C1FEBC` calls the resource wrapper
  `03C2186E`. That wrapper supplies its stack output slot to the original
  getter `03C215BC`, returning to `03C2187C`.
* `03C1FEC0` reads one byte from the returned resource pointer. The original
  instructions put it at `[SP]`, the fifth configuration argument, and call
  `03C41800` with `(handle1, 3, 0, 0)` at `03C1FECC`.
* The thunk executes copied low routine `6DFC`. Its selector table chooses
  `6E90` for index7: divisor `0029`, nominal baud19200. Its original division,
  buffer-threshold calculations, `75F8` update and `7524` configuration code
  remain executable. The latter writes divisor low/high and line control with
  byte stores at `75AA`, `75B2`, and `75F2`.

Thus the numeric selector, nominal baud and register values are **CONFIRMED
instruction behavior**. Selecting that value for the missing board byte is
provisional. The physical serial-clock frequency and attached accessory remain
unconfirmed; this does not assert a measured on-wire baud rate.

## Guarded scope

The field requires the supported original image, unchanged synthetic record,
one-byte extent, original wrapper/caller/thunk and copied driver bytes. Length
metadata is available independently. Actual access additionally requires the
observed Thumb/SVC caller registers, native handle1 at `030841A8`, port state
`0308302C` bound to `0600A800`, no deferred configuration, wrapper LR `03C2187D`,
the original stack output slot, and saved outer return `03C1FEC1`.

Observers validate the native byte load, configuration arguments, saved stack,
and original successful return. They record `serial_baud.loads` and
`serial_baud.applications`; they do not write guest registers, memory, callbacks,
queues or peripheral status. Unrelated serial-thunk calls remain native.
Received bytes, UART transactions, interrupts and special modes are outside
this data fallback; see [the separate serial device](ot715-async-serial.md).

## Historical directory layout and retained diagnostics

This section records the initial field extension in the separate `04000000`
synthetic region. The current [factory directory](ot715-factory-resources.md)
uses the virtual NOR tail at `03FFE014` and derives field pointers from its
constructed records; the addresses below are historical.

The byte occupies existing padding in the112-byte tag13 record. All subsequent
record addresses, and all field pointers before131E, remain unchanged. The new
131E pointer is `0400069C`; 131F moves from `0400069C` to `0400069D`. Its index
and the end index each increase by one; trailing alignment padding decreases
from three bytes to two.

The known original131F initializer does not retain its resource pointer:
`03C21312` calls the wrapper, `03C21316` immediately reads a byte intoR0, and
`03C2131A..03C21324` converts it to a boolean stored at `0308431A`. The captured
initialized RAM at the131E boundary contained no copy of the old pointer.
The recorded diagnostic continuation refreshed the whole owned tag13 record and
its guards together. Normal operation requires Reset and new matching complete
states after a factory-layout change; do not patch retained resource bytes.

## Validation

`tests/test_ot715_serial_baud.py` uses the external original image. Its positive
case executes the real resource wrapper/getter, byte load, selector switch,
division and hardware configuration helpers through `03C1FED0`, observing the
three native stores `29/00/70`. Only the existing isolated-resource fixture's
two RTOS mutex boundaries are stand-ins; no baud or serial routine is replaced.
The fixture supplies the already opened port's configuration and ring sizes.

Negative cases reject wrong caller, CPU mode, handle, port, deferred state,
output slot, return addresses, reentry, code/data changes, pointer changes and
configuration-argument changes. Layout tests compare a freshly rebuilt prior
directory without131E to the new directory. Neighboring range/flag tests now
expect scoped caller rejection when they deliberately request131E directly.

The baud, factory ABI, range, flag and asynchronous-serial suites passed with
the external image: **121 passed, no skips** (2026-09-24). An independent raw-code
review and narrower baud/range/flag run also passed (54 tests; one long reset
test deliberately deselected).

The retained-guest diagnostic continuation passed the complete original baud
setter at tick7536, with one guarded load/application and three additional
MMIO writes. Control79, divisor0029 and line-control70 remain as configured by
the firmware. Execution next reached the original093C sound-data transfer at
7552. CPU/native RAM were unchanged when the host-only synthetic record and
its guards were refreshed. This continuation is not a fresh-reset proof of
131E; the earlier fresh-reset screen proof predates this field.
