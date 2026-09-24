# Bounded two-level output profile: 1303 and 1304

The original UI service calls `03C0654E` with an enable flag, a timer-period
byte, and an output level. The resource request that stopped boot at tick 7291
was `1304`, requested through `03C2186E`. Its exact physical output identity
is **UNKNOWN**; the implementation does not label it a vibrator or backlight.

Raw `03C0655E` loads one byte from `1304`. The following unsigned comparison
accepts levels strictly below that byte and returns native error `10004006`
otherwise. Accepted calls allocate a 20-byte native message, publish event
`1308`, and preserve the enable/level/period fields at payload offsets
`10/11/12` hexadecimal. The original `03C06648` handler updates its cached
state, requests the kernel timer through `03C065F4`, and applies the level
through `03C064A4` and `03C1A00E`. No message or timer callback is injected by
the host.

The missing factory data is supplied as an explicit **PROVISIONAL virtual
board policy**:

| Resource | Bytes | Bounded meaning |
|---|---|---|
| 1303 | `00 01 FF 00 00 01` | Four-byte header and two output-level table entries |
| 1304 | `02` | Exclusive count: levels zero and one |

For `1303`, raw `03C1A00E` uses header byte one as the inclusive maximum level.
Byte two remains `FF`, retaining the original optional-callback skip. Byte
three remains zero, retaining the existing digital configuration path. Header
byte zero remains the earlier provisional zero; its physical meaning is not
established. Raw `03CEF9CE..03CEF9D0` indexes `profile[4 + level]`. In mode zero,
the two table values cause original halfword writes `0003` and `8003` to
`06008020`. These relationships are **CONFIRMED from instruction bytes**;
the selected levels and physical electrical meaning are not recovered factory
calibration.

This also corrects an incomplete earlier fallback. Its four-byte `1303`
header did not include even table entry zero. The original level-zero driver
could therefore consume the following synthetic field instead. The complete
six-byte profile provides both entries inside the reported resource extent;
it is paired with the count of two rather than relying on adjacent bytes.
One inaccessible padding byte occupies the unmodeled `1305` slot in the
synthetic record so later `1310`–`1314` halfwords retain their native alignment.
The `1305` getter and length request still trap; this byte is structural
storage padding, not a newly supplied hardware field.

`OutputResourceGuard` validates the complete immutable profile/count, native
descriptor and live initializer, public range check, handler/timer code, and
driver code/literals. It checks cached profile pointers and stops unsupported
indices before the actual table read. Public requests for level two or higher
retain their original error returns. Direct lower-level calls with unsupported
indices stop before accessing data outside the table. Changed mode bytes,
profile/count data, pointers, or native code also stop. The observers do not
modify registers, instructions, comparisons, messages, timer state or results.

`AudioControl` now explicitly retains the known halfword output register
`06008020`, which previously fell through to untyped write shadowing. It has
no invented initial read value, ready bit, completion, IRQ, waveform or host
sound. Existing machine routing registers that address through the device's
normal MMIO ranges. This compatibility profile and its guards are OT-715-only;
LG W5200 support is unaffected.

Tests execute the external original getter/length routines, both native range
checks, the valid message-allocation boundary, the unchanged timer-request
helper, and native mode-zero off/on stores. They also execute the native driver
initializer against the real OT device map and verify explicit register
routing. Isolated message/timer tests stop at the kernel request boundary;
they do not substitute successful allocation or claim a whole RTOS run.
External tests require `OT715_FIRMWARE` and skip explicitly when absent.
