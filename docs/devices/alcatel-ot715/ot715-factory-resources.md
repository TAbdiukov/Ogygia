# Default guarded factory-resource compatibility

The user explicitly authorized a narrow factory-data HLE boundary, subsequently
including clock-resource tag `19` and panel resource `1A00`, and then requested
that OT-715 enable this compatibility mode by default. Both the default
`OT715Profile` and bundled JSON profile set `factory_resource_fallback` to true.
Use `--no-factory-resource-fallback` or a JSON value of false for strict bring-up.
An explicit `--factory-resource-fallback` or `--no-factory-resource-fallback`
overrides the profile in either direction; an omitted flag preserves the
profile setting. These OT-715-only options do not change LG configuration.
The supplied data remains provisional HLE.
Its constructor
checks the exact original SHA-256 and six-MiB size, missing directory tags,
erased final eight KiB including the calibration header, the known incoming
link, and the compiled index structures. It also checks the live mapped copies,
so persisted changes cannot silently invalidate those assumptions.

Synthetic records occupy a separate 8192-byte read-only, non-executable region at
`0x04000000`. The extension does not modify firmware instructions or NOR. Native
filesystem operations can subsequently write the bounded data partition described
in [flash evidence](ot715-flash.md). When the
original directory walk reaches the erased record, a hook at Thumb
`0x03C21454` replaces only R2, its incoming next pointer. Original instructions
then derive R1, R0 and the stack-local metadata pointer. Native resource open,
handle allocation, reference counting, pointer lookup and length lookup run.

Tags `0x10`, `0x11` and `0x12` use synthetic kind `0x1001` payloads with original
kind `0x1002` index tables at `0x03F0BFB8`, `0x03F0BFE8` and `0x03F0C14C`.
Their counts are 17, 112 and 13. Appended virtual RF tags 20/21 also use 1001
payloads and original 1002 metadata, with 13/33 fields; see
[the virtual RF profile](ot715-virtual-radio-profile.md). Other needed tags use minimal kind
`0x1000` records, including the two-row virtual clock tag `0x19`. Tag `0x11`
supplies bounded [analog and battery data](ot715-analog-resources.md); tag
`0x17` supplies two optional-control booleans. Tag `0x1A` supplies only its
bounded panel field `1A00`.
Unmodeled fields are blocked before both native getter and length lookup;
zero storage reserved in a payload is not a usable default. The guard identifies
synthetic handles by their native descriptor pointers, leaving original records
outside this synthetic region alone. A split record's compiled index table is
checked again at each synthetic lookup, including after its handle was opened.

The deliberately limited values are:

| IDs | Provisional value and evidence |
| --- | --- |
| `100F`, `1010` | Zero halfwords copied into peripheral configuration by native `03C0AD1C`; electrical defaults remain unknown. |
| `1100`, `1101`, selected `11xx` | Explicit virtual-battery anchors, four-row threshold tables, seven-point gauge and ID band limits. Original conversion and classification execute; these are not recovered electrical calibration. See [analog evidence](ot715-analog-resources.md). |
| `1107` | Four zero battery-type flag bytes, restricted to three verified native load sites. The original uncalibrated reason-1 response remains active. See [startup flag evidence](ot715-analog-startup-flags.md). |
| `1116`, `113A` | A zero request interval and four zero history counts select native no-schedule/no-allocation branches. History-buffer consumption remains guarded. See [analog request evidence](ot715-analog-resources.md). |
| `1117`, `1118` | Single-byte zero delays take the original no-schedule branch for analog events `160E`/`160D`; physical purpose and factory magnitudes remain unknown. The newly visited 1117 getter requires its exact native caller; 1119 remains unsupported. See [delay evidence](ot715-analog-delay.md). |
| `1159`, `114E` | Four provisional zero control bytes and a zero interval, restricted to the original state-one consumers. Native control transmission and no-submit logic execute; calibration remains invalid. See [analog control evidence](ot715-analog-control.md). |
| `116C`, `116D` | Pointer-only opaque threshold and u16 zero period. The native zero-period branch disables an optional analog watcher; threshold consumption remains blocked. See [watcher evidence](ot715-watcher-resources.md). |
| `1200`â€“`120A` | Zero values and masks; the early consumer uses zero masks to skip optional controller updates. |
| `120B` | Zero byte, explicitly provisional; later consequences remain unresolved. |
| `120C` | Zero halfword; the immediate boot consumer treats its first byte as a boolean and accepts only one as true. |
| `1300` | Aligned u32 zero reserves no filesystem capacity. Original accounting and NOR protection remain active. |
| `1301`, `1302` | `01` enables the native power-key source capability; `00` clears the other optional source bits. The physical contact and latch are still required; see [startup evidence](ot715-startup-power.md). |
| `1303`, `1304` | Complete six-byte digital-output profile `00 01 FF 00 00 01` and exclusive count `02`. Original bounds, message/timer requests and off/on stores execute; physical output identity remains unknown. See [output profile evidence](ot715-output-resources.md). |
| `1308` | One byte `60` selects a provisional 60-minute calendar-save interval; due and forced saves retain native control flow. See [calendar/storage evidence](ot715-calendar-storage-resources.md). |
| `130C` | One positive byte `01`, restricted to the original state-one display-event1302 producer and native timer argument path. Unit3 converts it into three software-timer ticks; the factory magnitude and physical period remain unknown. See [deferred display timer evidence](ot715-display-timer-resource.md). |
| `130D` | Logical key byte `19` selects an original matrix-table entry. Native scans still distinguish held/released contacts; no key event is forced. See [startup-key evidence](ot715-startup-key-resource.md). |
| `130E`â€“`1314` | Startup-only stream configuration: optional ring and second pass disabled, record capacity 132 within native bounds. Four unknown parameters permit the verified initializer copy only; active processing consumers trap. See [stream evidence](ot715-stream-resources.md). |
| `131A`, `131B`, `131C` | One-byte tuple `0,1,0`, copied from the native reset/recovery helper. Original code packs it into control halfword eight; physical selector meanings remain unknown. See [controller-selector evidence](ot715-range-resources.md). |
| `131D` | Zero bitfield disables an optional display-message copy and retains the other consumer's native condition. See [flag evidence](ot715-resource-flags.md). |
| `131F` | Zero byte selects the native branch that sets `0308431A` to one. |
| `1417` | Zero byte selects the first compiled configuration; bootstrap clamps other selector values to zero. |
| `170D`, `170E` | Zero bytes select native optional-control branches in `03C027D6`; no ready/status value is supplied. |
| `1900`â€“`1903` | Two virtual clock rows, an aligned retained word, one client-to-class entry and a four-byte initial-selection structure. The [clock-resource evidence](ot715-clock-resources.md) gives exact lengths, native consumers and guards. |
| `1A00` | Aligned 24-byte panel configuration with one level and one flat interpolation point. Optional-event words, metadata and packed controller fields are provisional zeros. See [native panel evidence and guards](ot715-panel-resources.md). |
| `2000`–`200C`, selected `21xx` | Exact original field extents with virtual coefficients, empty-binding sentinels and header-inclusive one-word lists. Native RF opens, allocation and copies execute. No physical RF calibration is recovered. See [virtual RF data and transport](ot715-virtual-radio-profile.md). |
| `3001`â€“`3032` (49 consumed fields) | Bounded native task configuration with explicit positive intervals, capacities and encoded capabilities. `3030` permits its known constructor copy only; unknown consumption traps. See the complete [task-resource values and evidence](ot715-task-resources.md). |

Tag `31` is not synthetic: its complete original compiled record already exists
at `03C00A14`. A guarded redirect lets the native lookup reach it past the erased
physical-directory link. The original six-byte payload and its consumers execute
unchanged; see [original tag-31 evidence](ot715-original-tag31.md).

Tag 22 is also original. A distinct exact-context continuation at 03C214CA lets
the second native directory walk join its physical payload at 03AF3168 to
existing compiled metadata at 03F0C174. No tag 22 data, descriptor or getter
result is replaced. The original first byte 07 is retained; its physical meaning
has not been established.

Tag `19` permits only the native unchanged-selection path: requested tuple,
current tuple and current maximum class must all be zero. Cached client-map
access is limited to client zero; chooser and helper guards prevent unknown
classes or pointers from bypassing the getter bounds. No nonzero clock mode,
frequency multiplier or guessed calibration table is enabled.

The calibration header remains erased, preserving the firmware's uncalibrated
path. No valid factory checksum or measured RF calibration is invented. The
explicit virtual RF data policy is separate from that validity status. HLE reads and
redirects are traced under `hle`; startup also announces the enabled fallback
under `bootstrap`. Its snapshot reports activity and consumed resource IDs.

The integrated firmware run starts at real reset, opens the required resources,
completes the bounded serial writes and original timer calibration, and completes
native clock initialization `03C023D4`. Its call to `03C02604` takes the original
unchanged-selection path. The native storage unlock loop and panel initializer
now also complete; `03C1A374` returns zero to `03C1C944`. Calendar and filesystem
initialization subsequently complete through their original paths. The bounded
analog initializer subsequently completes with the explicit
virtual battery profile; native serial requests acquire delayed ADC samples
for its ID and battery channels. Original revision and frame-snapshot code
also executes through the optional offline [DSP boundary](ot715-dsp.md).
Original RTOS task creation and context dispatch have now been observed.
Original filesystem metadata programming now succeeds in the bounded data
partition; code, resources and erased factory data remain protected.
This establishes bounded boot progress, not working phone UI, nonzero clock
switching or correct factory calibration. Current validation and milestones
are recorded in [OT715_STATUS.md](../../../OT715_STATUS.md).
