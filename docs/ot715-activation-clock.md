# OT-715 bounded activation clock client

The default OT compatibility profile supplies an additional **PROVISIONAL**
clock mapping for native client8. It shares the existing virtual class1 with
client0. The real factory1902 mapping and physical domain/frequency remain
unknown. LG production code and the generic ARM core are unchanged.

## Native evidence

The full-reset continuation past factory block1401 reaches original
`03CC056E -> 03CDB59C -> 000132AE`. After queuing its one-word0115 template,
`132C0 -> 2F808 -> 03CC199C(6)` activates original index6.

`CC199C` reads flag `03094F9F + index`. If it is zero, the original code
releases other active entries through `CC1970`, sets its own flag, then reads
the index-to-client byte at `030E33A2 + index`. For index6 that byte is8.
The full-reset stop had R5=6, R6=`03094F9F`, flag `03094FA5=1`, and reached
`03C02482` through `CDB68C -> 16CFA -> 2F9A8`, with LR=`16D01` and saved
outer return `CC19ED`.

**CONFIRMED raw instructions:** `C02482` dereferences resource1902's cached
pointer `0307EB54`, loads the requested client's byte, and uses its low nibble
as an index. Between original critical-section gates it increments reference
count `0307EB6B + class`, then sets dirty flag `0307EB73=1`. The paired
release helper `C024AA` decrements the same count. Native activation release
`CC193C(6)` clears its activation flag, reads the same client byte, then calls
through `CDB66C -> 16CE8 -> 2F998 -> C024AA`, with LR=`16CEF` and saved return
`CC1955`. These functions return zero themselves. No CPU result, saved return,
reference count, activation flag, timer, or DSP reply is replaced by the host.

The second pair `C024D2/C024FA` operates on a separate reference-count bank.
Its client8 use is not established and remains rejected. Client0 retains all
four existing native helper paths.

## Bounded data and guards

Resource1902 is now nine bytes: `01 00 00 00 00 00 00 00 01`. Only indices0
and8 have typed values. Intermediate zero bytes provide storage spacing;
clients1..7 and other unsupplied indices trap before the native table load.
The existing two clock rows and selectors are unchanged.

Client8 requires the exact request/release helper, native wrapper return,
saved caller and activation flag. Requests additionally require index6 and
the original flag-array pointer; releases require the original client-map
pointer. Live original code, thunks, copied low wrappers, activation table,
clear lists and complete resource1902 pointer/payload are rechecked. Other
client8 callers and the second counter bank remain explicit blockers.

The mapping table's thirteen bytes come from raw offset `0053DF72`; the
eighteen native clear-list bytes come from `0053DF1A`. These offsets were
matched against the full-reset initialized RAM and are read from the external
firmware for guards/tests. Copied low code uses raw offset `00507188 + PC`;
physical03C code uses `PC - 03A00000`. Firmware SHA256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.

## Validation

The seventeen external-image checks in `test_ot715_activation_clock.py`
pass, executing original activation request/release functions, copied ARM critical
section gates and native reference-count updates. They verify repeated
activation/release does not double-count or underflow, client0 behavior,
unchanged NOR, unknown callers/banks, changed return/index/flag context,
changed live code/maps and changed synthetic data. Only the shared resource
fixture's uninitialized RTOS mutexes are stand-ins; its native scheduler
inhibit flag prevents scheduling nonexistent fixture tasks.

The combined activation, factory-resource, clock-device and clock-boot
selection passes **140 tests with no skips** using the external image
(157.89 seconds). Its log is the ignored runtime artifact
`artifacts/ot715-activation-clock-combined-tests.log`.

This proves the isolated clock-client contract. The subsequent full-reset
boundary and overall boot progress are recorded in `OT715_STATUS.md`.
