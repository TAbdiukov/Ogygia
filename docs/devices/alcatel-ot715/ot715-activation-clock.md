# OT-715 bounded activation clock clients

The default OT compatibility profile supplies an additional **PROVISIONAL**
clock mapping for native clients6 and8. They share the existing virtual class1
with client0. The real factory1902 mapping and physical domain/frequency remain
unknown. LG production code and the generic ARM core are unchanged.

## Native evidence

The full-reset continuation past factory block1401 reaches original
`03CC056E -> 03CDB59C -> 000132AE`. After queuing its one-word0115 template,
`132C0 -> 2F808 -> 03CC199C(6)` activates original index6.

`CC199C` reads flag `03094F9F + index`. If it is zero, the original code
uses its index-specific clear policy, sets its own flag, then reads the
index-to-client byte at `030E33A2 + index`. Index6 first releases other
entries through `CC1970`; its client byte is8.
The full-reset stop had R5=6, R6=`03094F9F`, flag `03094FA5=1`, and reached
`03C02482` through `CDB68C -> 16CFA -> 2F9A8`, with LR=`16D01` and saved
outer return `CC19ED`.

After the [offline radio sleep boundary](ot715-offline-radio-sleep.md), a fresh
reset reaches the same helper at tick7480 with client6. The original callback
`CD8CD8` sees `0309872B=0`, selects index5 at `CD8D18`, and calls
`CC199C(5)` at `CD8D1E`. Raw mapping bytes at `030E33A2` are
`00 01 02 03 05 06 08 07 09 0A 0B 0C 0E`, so index5 maps to client6.
Unlike index6, index5 does not clear other activation holds. The captured
R5=5, R6=`03094F9F`, flag `03094FA4=1`, LR=`16D01`, saved return `CC19ED`
and outer return `CD8D23` agree with the original instructions.

**CONFIRMED raw instructions:** `C02482` dereferences resource1902's cached
pointer `0307EB54`, loads the requested client's byte, and uses its low nibble
as an index. Between original critical-section gates it increments reference
count `0307EB6B + class`, then sets dirty flag `0307EB73=1`. The paired
release helper `C024AA` decrements the same count. Native activation release
`CC193C(index)` clears its activation flag, reads the same client byte, then calls
through `CDB66C -> 16CE8 -> 2F998 -> C024AA`, with LR=`16CEF` and saved return
`CC1955`. These functions return zero themselves. No CPU result, saved return,
reference count, activation flag, timer, or DSP reply is replaced by the host.

The second pair `C024D2/C024FA` operates on a separate reference-count bank.
Its client6/8 use is not established and remains rejected. Client0 retains all
four existing native helper paths.

## Bounded data and guards

The initial client6/8 extension used nine bytes
`01 00 00 00 00 00 01 00 01`. Current resource1902 is
`01 00 00 00 00 01 01 00 01`: indices0/5/6/8 have typed class1 values.
The later [VOX stream1/index4 policy](ot715-vox-resources.md) admits client5
with additional native ownership checks. Intermediate zero bytes provide
storage spacing; clients1..4,7 and other unsupplied indices still trap.
The client5/6 additions change existing bytes without moving the field.
The existing two clock rows and selectors are unchanged.

Clients6/8 require the exact request/release helper, native wrapper return,
saved caller and activation flag. Requests additionally require index5/6 and
the original flag-array pointer; releases require the original client-map
pointer. Live original code, thunks, copied low wrappers, activation table,
clear lists and complete resource1902 pointer/payload are rechecked. Other
client6/8 callers and the second counter bank remain explicit blockers.

The mapping table's thirteen bytes come from raw offset `0053DF72`; the
eighteen native clear-list bytes come from `0053DF1A`. These offsets were
matched against the full-reset initialized RAM and are read from the external
firmware for guards/tests. Copied low code uses raw offset `00507188 + PC`;
physical03C code uses `PC - 03A00000`. Firmware SHA256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.

## Validation

The forty external-image checks in `test_ot715_activation_clock.py`
pass with no skips (5.24 seconds), executing original activation request/release functions, copied ARM critical
section gates and native reference-count updates. They verify repeated
activation/release does not double-count or underflow, client0 behavior,
independent reference counts when both clients hold class1, unchanged NOR,
unknown callers/banks and sparse holes, changed return/index/flag context,
changed live code/maps and changed synthetic data. Only the shared resource
fixture's uninitialized RTOS mutexes are stand-ins; its native scheduler
inhibit flag prevents scheduling nonexistent fixture tasks.

The shared factory-resource clock selection also passes **25 tests with no
skips** (24 unrelated cases deselected, 4.42 seconds) after adding client6.

Before the client6 extension, the combined activation, factory-resource,
clock-device and clock-boot selection passed **140 tests with no skips** using the external image
(157.89 seconds). Its log is the ignored runtime artifact
`artifacts/shared/ot715-activation-clock-combined-tests.log`.

This proves the isolated clock-client contract. The subsequent full-reset
boundary and overall boot progress are recorded in `OT715_STATUS.md`.
