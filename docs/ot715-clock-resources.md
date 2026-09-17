# OT-715 provisional clock resource data

The user explicitly authorized extending the optional factory-resource HLE to
missing tag `19`. This profile supplies a single baseline clock selection. The
firmware still opens tag `19`, obtains pointers through the original getter,
initializes its globals and executes the original clock-selection function.
No clock-change or calibration function has a patched success return.

This data belongs to the guarded `factory_resource_fallback` option, enabled
by default for OT-715. `--no-factory-resource-fallback` or a false profile field
selects strict mode. The [factory resource boundary](ot715-factory-resources.md)
describes its image identity, erased-tail, callsite and typed-field guards.
The values below are **TENTATIVE HLE defaults**, not recovered factory values.

## Native schema and baseline profile

Raw `03C023D4` opens tag `19`. Its getters supply a row table, a retained word,
a client-to-class map and an initial-selection structure. The fields are:

| ID | Bounded data | Native use and remaining uncertainty |
| --- | --- | --- |
| `1900` | 24 zero bytes: one 22-byte row and two trailing alignment bytes | Pointer stored at `0307EB58`; clock-selection rows have the layout below. Only row zero is supported. The two trailing bytes are included in the resource length so the following `1901` word is aligned. |
| `1901` | One zero word | Native code dereferences and retains the word at `0307EB60`. Its higher-level meaning is unknown. |
| `1902` | One zero byte | Client index zero maps to class zero. Other client indices need an established map entry. |
| `1903` | Four zero bytes | Bytes 1 and 2 select the initial classes; the dynamic chooser uses byte 2 as its default and byte 3 as its fallback. Byte 0 is copied to `0307EB74`; its higher-level meaning remains unresolved. |

The supported profile is intentionally one row and one client mapping. A
nonzero class or an out-of-bounds client request must be an explicit unsupported
condition, rather than reading adjacent synthetic bytes as another table row.
These bounds are independent of whether a native getter successfully returned
the base pointer.

For the owned synthetic row pointer, the guard at `03C02604` permits only
requested tuple zero, current tuple zero and current maximum class zero.
This supports the established unchanged-selection path; it does not silently
accept a transition back to zero from an unknown clock state. Guards at client
APIs `03C02482`, `03C024AA`, `03C024D2` and `03C024FA` bound cached map access
to client zero. The chooser guard rejects active reference counts for classes
1 through 6, and the static helpers verify their cached pointer and four-byte
payload. Live instruction signatures include the associated literal pools.

The four-byte bound of `1903` is also supported by helper `03C01B64` reading
byte 1, helper `03C01B86` copying byte 0, and chooser `03C02548` reading bytes
2/3. The C representation incorrectly folds that dynamic chooser to a constant.
Known additional `1902` callers request client indices 4 and 15; they remain
outside this one-client profile and must stop at the cached-map access.

**CONFIRMED** row layout from `03C02604`:

| Row offset | Width | Native destination / use |
| --- | --- | --- |
| `00` | Halfword, low byte consumed | Passed to `03C1B288`, a board-control write used around clock changes |
| `02..10` | Eight halfwords | Written to memory timing registers `06002000..0600201C`, at stride four |
| `12` | Halfword | Source for three clock-selector fields in `06000000` |
| `14` | Halfword | Written to `06000004`, preserving that register's existing bit `0100` |

Offsets are hexadecimal. Physical register meanings beyond these accesses are
not inferred from the zero row. The initial baseline fast path does not consume
the row's voltage, memory timing or clock-mode values, so continuation does not
validate those zeros as real hardware settings.

## Why the initial call makes no clock change

`03C023D4` derives three class bytes from `1903`, normalizes its current packed
selection to zero, and calls `03C02604`. With the explicit baseline data, the
requested tuple is also zero. The first comparison in `03C02604` finds it
equal to current state and branches to the original unchanged-selection return.
The native return at `03C02480` follows without clock-control or memory-timing
writes from that selection call.

This is a firmware branch chosen by documented input data. It does not require
an HLE clock-change return, fake lock status, prewritten scheduler state or a
fabricated calibration measurement. A later different selection remains
unsupported until its data and clock effects are established.

The initializer's native close call has a separate preserved nuance: at
`03C02436..38` it passes literal `0x19` to handle-close `03C2155A`, even though
tag `19` was allocated handle 8 in this boot. The original close reports an
error for that handle and the initializer ignores it. The compatibility path
does not replace the argument or patch the close result.

## Clock fields recoverable from the instructions

For a real changed selection, `03C02604` first normalizes the first two requested
classes to their maximum. It selects the board-control value using the maximum
of all three classes. From the row halfword at offset `12`, it constructs:

* Bits `0070` of `06000000` from the first class's row.
* Bits `0007` from the second class's row.
* Bits `0700` from the third class's row.

The first class also selects the memory timing row. The baseline calibration
routine explicitly clears bits `0070`, making their association with the CPU
clock a **STRONG INFERENCE**. Selector encoding, absolute frequency, the other
two domains and the role of `06000004` remain **UNKNOWN**. The port does not
assign a frequency multiplier to an arbitrary selector value.

## Calibration measures abstract execution time

Original `03C1C174(1)` clears clock-control bits `8000` and `0070`, enables
timer1, and calls low-RAM `60C8`. That code reads counter `0600910C` before and
after 500 iterations of a seven-instruction loop. It stores the actual returned
halfword difference at `030808E4`. The
[system-register evidence](ot715-system.md) documents this native path.

The current implementation advances peripherals once per completed instruction
quantum. It is deterministic for the chosen quantum, but it is not an
instruction-level or cycle-accurate clock model. Separate original-reset probes
with one peripheral tick per quantum produced:

| Instruction quantum | Native timer difference | Stored baseline |
| --- | --- | --- |
| 500 | 7 | 7 |
| 1000 | 3 | 3 |
| 2000 | 1 | 1 |
| 5000 | 0 | 0 |

Every probe observed the original timer reads and the corresponding stored
value. At quantum 5000 the whole measurement can fit within one slice; the
zero result is an exposed limitation, not a claim that a real clock stopped.

A later mode-zero calibration expects six times its new measurement to lie
within eight of the stored baseline. This implies an expected clock-rate
relationship, but does not establish the selector encoding. The baseline-only
resource data does not request a changed selector, so no clock-domain timing
change is currently justified. If native continuation actually requests a
different supported clock setting, the next implementation should derive
peripheral time from deterministic executed work with explicit fractional
phase. It must preserve the original measurement and comparison rather than
substituting a passing result.

## Bounded validation

The integrated run starts at the real reset vector, executes all tag `19`
opens/getters, enters `03C02604` with requested/current tuple zero, and returns
through the original unchanged-selection path. Native initializer `03C023D4`
completes. The fallback records one guarded clock application, with no ARM7
unaligned-load corrections needed for the aligned synthetic data. That stage
initially stopped at resource `1A00`; the subsequent
[panel-resource extension](ot715-panel-resources.md) now passes its native
initializer. All six MiB of physical NOR remain unchanged. The clock-stage
focused production checks passed **42 tests**.

This proves baseline resource compatibility and continuation to that next
dependency. It does not prove the missing calibration data, nonzero clock
selections, a sixfold timing transition, scheduler progress or an interactive
display. Final integrated checks and boot status are recorded in
[OT715_STATUS.md](../OT715_STATUS.md).
