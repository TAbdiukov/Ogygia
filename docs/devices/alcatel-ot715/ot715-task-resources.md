# Guarded task configuration resources

`factory_resource_fallback` supplies a bounded tag `0x30` data profile after
original reset, RTOS initialization and task dispatch. This is an explicit,
provisional HLE data boundary. No task, scheduler, timer API, radio procedure,
resource getter, copy helper or function return is replaced. LG does not load
this module. The fallback is enabled by default for OT-715;
`--no-factory-resource-fallback` selects strict mode, which still stops at the
missing physical record.

## Evidence and scope

The first requesting task enters at `03CB00E8`. Its copied initializer at
`000227E4` is byte-identical to raw file offset `0052996C`. The original
`000226B2` wrapper calls the native getter, adds a resource offset and calls the
original copied memory-copy routine. Its 49 tag-30 copies establish access
lengths and destinations. All use offset zero. Most fields are one byte;
`301E` is ten bytes and `3020`/`3021` are two bytes. There is no startup request
for `3000` or `3023`.

A scan of the supplied six-MiB image found no valid tag-30 payload or compiled
split-record metadata. Apparent matches inside graphics/code data do not have
valid linked record layouts. Decompiled names derived from the initial RAM
filesystem image, including apparent SMS/contact strings, are not semantic
evidence. The actual consumers include capability packing, ranking thresholds,
backoff, timers and bounded lists. This is not a substitute modem implementation.

**CONFIRMED** below means an instruction width, comparison, encoding or table
access confirmed from raw bytes. Values supplied by the emulator are
**TENTATIVE virtual policy**, not recovered factory defaults. Physical units,
radio conformance and real-world suitability remain **UNKNOWN**.

## Explicit field policy

All numeric values are decimal unless prefixed by `0x`.

| Resource | Value | Confirmed native use and remaining uncertainty |
| --- | --- | --- |
| `3001`–`3003` | 0 each | `03F2624A` selects by argument, adds one and packs three bits. Lowest bounded encodings; capability meanings unknown. |
| `3004` | 0 | `03C8CB2A` tests nonzero and packs bit four. Optional flag off. |
| `3005` | 0 | `03C8CB46` shifts into a packed byte; semantic selector unknown. |
| `3006`, `3008` | 0 | One-bit encodings at `03F26304`/`03CE5D46`. |
| `3007` | 0 | Two-bit selector at `03CE5D6A`. |
| `3009` | 0 | `03F2628E` serializes bits 0–6 individually; optional bits clear. |
| `300A`–`300C` | signed 0 | `LDRSB` ranking/comparison thresholds at `03C9BB46`, `03C9E6B0`, `03C9E644`; neutral provisional thresholds, units unknown. |
| `300D` | 0 | Unsigned subtraction/hysteresis margin at `03C9E6F0`; no extra margin. |
| `300E` | 1 | Counter threshold before the delayed/backoff branch, `03CAE200`; not a total lifetime retry limit. |
| `300F`, `3010`, `3011` | 1, 1, 10 | Initial interval `100*300F`, cap `100*3010`, multiplier `3011/10`; positive 100 native units with unchanged scaling. |
| `3012` | 1 | `03CA28D4` shifts by ten before native timer calls; positive 1024 native units. |
| `3013`/`3014`, `3015`/`3016` | 1/1 each | Increment/ceiling pairs, `03CAED50`; positive bounded low-byte intervals packed with unit selector five. |
| `3017` | 1 | Initial `100*value` interval with unit selector three, e.g. `03CADB68`. |
| `3018`, `3019` | 10, 1 | `03CAED8C` computes `min(old*3018/10, 6000*3019)`; preserves initial positive interval. |
| `301A`, `301B` | 1, 1 | Positive unit-three magnitudes `value`/`10*value`, `03C98764`/`03C97D88`. |
| `301C` | 1 | `03C94C80` increments then compares unsigned against this threshold. |
| `301D` | 0 | Explicit zero branch at `03C83F04`; physical meaning unknown. |
| `301E` | ten zero bytes | `03C8D216` scans until a threshold is no greater than its unsigned sample. First zero terminates immediately at bucket zero; no claimed physical classification. |
| `301F` | 4 | Minimum valid capacity: `03C8B842` always initializes four three-byte entries and four ordering bytes. Zero/one are not valid substitutes. |
| `3020`, `3021` | u16 1 each | Positive timer magnitudes used by `03C85382` with native unit selector three. |
| `3022` | 0 | Explicit selector-zero branch; raw code also distinguishes one and two. |
| `3024` | 1 | Explicit virtual single-group profile: native channel list 1..124 and normal RF resource initialization. RF band configuration is a strong inference; actual board mask remains unknown. See [virtual RF data](ot715-virtual-radio-profile.md). |
| `3025` | 1 | `03F1FCA4` forms unit-three interval `10*value`. |
| `3026` | 1 | Selects compiled u16 table entry one at `03CB2DE0`; selector zero would instead produce 704. |
| `3027` | 1 | Chooses existing class-one six-byte table row; native copy and bit packing remain unchanged. See below. |
| `3028`, `3029` | 0 | Clear independently serialized one-bit flags, `03F2636A`/`03CE5976`. |
| `302A`, `302B` | 0 | Native equality-to-one gates are off, `03CE5964`/`03C90CDA`. |
| `302C` | 0 | Three-bit limit/selector with native eight-entry conversion table at `03CB2D7C`. |
| `302D`, `302E` | 0 each | Four-bit serialized values; meanings unknown. |
| `302F` | 0 | Packed timer decoder `03CE6156` explicitly returns disabled for zero magnitude and unit zero. |
| `3030` | opaque copy-only byte | Only a byte accessor at `03CB0CDA` is understood. Its cached guest use traps; zero is not offered as a semantic default. |
| `3031`, `3032` | 0, 1 | Zero selects native no-retry branch at `03C9193C`; inactive unit-four timer magnitude remains positive. |

The `3027` compiled table at copied `00033542` (raw `0053A6CA`) has class-one
row `01 01 02 01 02 04`. Native code caches it as `01 01 01 02 02 04`, retaining
the original column reorder. The initial receive/transmit/combined counts match
GPRS multislot class one in
[ETSI TS 145 002, Annex B](https://www.etsi.org/deliver/etsi_ts/145000_145099/145002/15.00.00_60/ts_145002v150000p.pdf).
This is a **STRONG INFERENCE** about the selector, with confirmed native bounds
and packing. The emulator neither asserts network registration nor transmits RF.
The all-zero row zero was not treated as a proved offline-disable profile.

The preceding zero `3024` policy reached native RF initialization through
`CF6B2C -> message 3619+20 -> CAEE42 -> 030B2F34 -> message 2626+10`.
Its low nibble selects an original early return before tag 20/21/22 resource
opens. Home long-C shutdown subsequently releases their zero cached handles
and reaches native error 20/B420. This is a limitation of the tentative profile,
not a missing initialization event. Band/capability consumers and exact
provenance are recorded in [the reset evidence](ot715-dsp-radio-reset.md).
The user subsequently authorized an explicit virtual RF profile. Its bounded
nonzero capability group and typed 20/21 data let native code perform those
opens; the existing 22 payload joins its original metadata. These values are
virtual approximations, not recovered electrical calibration. The profile and
ownership validation are recorded in [virtual RF evidence](ot715-virtual-radio-profile.md).

## Guards and native validation

`task_resources.py` defines each supplied field explicitly. `3000`, `3023`,
`3033` and other unmodeled IDs remain rejected by the common factory getter and
length guards. The factory adapter checks the exact image SHA, missing-tag
chain and erased tail as documented in [the factory boundary](ot715-factory-resources.md).
Tag 30 additionally validates its synthetic record, original constructor bytes,
live copied constructor bytes, caller PC, offset, length and destination for
each copy. No firmware bytes are embedded in source or tests; code guards derive
their expected bytes from the external, hash-checked image.

The opaque `3030` getter accepts only its exact original wrapper context. Once
that copy begins, a guest memory-read guard protects cached byte `030B4329`,
including halfword/word reads overlapping the byte. Host inspection is permitted.
Subsequent writes do not remove the guard. This intentionally stops a future
ununderstood consumer instead of interpreting the placeholder as a boolean.
The `301E` native scan also stops if the supplied cached threshold table changes.

A real-reset integration checkpoint at `00022C50`, after original tag-30 close,
verifies all 49 copied fields and an unchanged complete NOR image. Independent
native tests prove the four-entry allocation bounds, class-one table copy,
positive backoff initialization, actual delayed-path comparison, the original
Thumb-to-ARM divide-by-ten helper, threshold index-zero termination and interval
capping. These tests do not claim a complete radio task or physical timer units.
The small isolated resource-ABI fixture supplies mutex stand-ins; full-reset
checkpoints execute the original initialized RTOS and mutexes.

The next initializer opens tag `31`, then opens/closes tag `33`. Tag `31` exists
in the original compiled chain at `03C00A14`: its `3100` field is six original
bytes `20 20 20 31 30 33`; the constructor copies offset three, length two.
Tag `33` is already present in the physical linked directory. Neither needs a
fabricated record. Subsequent dependencies remain governed by actual runtime
execution and the strict unknown-resource policy.
