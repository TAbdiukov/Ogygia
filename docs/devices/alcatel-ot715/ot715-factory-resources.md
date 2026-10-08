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

As of2026-10-07, the5720-byte virtual directory occupies the protected final
NOR ARRAY tail at `03FFE014`, following a20-byte virtual header at `03FFE000`.
The header's AA55, exact length and complemented16-bit byte sum are validated
by original `03C1C390`; its own store establishes calibration validity.
The original incoming link already points to this directory. Its final record
points to the existing compiled chain at `03C00A14`, so both ordinary data and
split metadata walks execute without a register redirect. Native resource open,
handle allocation, reference counting, pointer lookup and length lookup run.
This replaces the historical separate04000000 region and erased-header policy.

The protected immutable ARRAY overlay is synchronized into both NOR views,
including restored views, but never changes physical NOR, the supplied image
or persisted deltas. Guest writes and execution within the virtual tail reject.
QUERY, AUTOSELECT and busy status remain physical bus responses. Native
filesystem operations can still write the bounded data partition described
in [flash evidence](ot715-flash.md). State restoration derives the complete
overlay, indices and typed fields again from the immutable image and current
policy, rejecting jointly altered saved bytes/caches and earlier layout policies.

Tags `0x10`, `0x11` and `0x12` use synthetic kind `0x1001` payloads with original
kind `0x1002` index tables at `0x03F0BFB8`, `0x03F0BFE8` and `0x03F0C14C`.
Their counts are 17, 112 and 13. Appended virtual RF tags 20/21 also use 1001
payloads and original 1002 metadata, with 13/33 fields; see
[the virtual RF profile](ot715-virtual-radio-profile.md). Other needed tags use minimal kind
`0x1000` records, including the two-row virtual clock tag `0x19`. Tag `0x11`
supplies bounded [analog and battery data](ot715-analog-resources.md); tag
`0x17` supplies guarded native sound/tone/key parameters and two optional-control
booleans. Tag `0x1A` supplies only its
bounded panel field `1A00`.
Unmodeled fields are blocked before both native getter and length lookup;
zero storage reserved in a payload is not a usable default. The guard identifies
synthetic handles by their native descriptor pointers, leaving original records
outside this synthetic region alone. A split record's compiled index table is
checked again at each synthetic lookup, including after its handle was opened.

The deliberately limited values are:

| IDs | Provisional value and evidence |
| --- | --- |
| `100E` | Zero feature bits for admitted mode11 / VOX mode12 consumers with the feature already inactive; other contexts remain guarded. See [sound parameters](ot715-sound-resources.md) and [VOX resources](ot715-vox-resources.md). |
| `100F`, `1010` | Zero halfwords copied into peripheral configuration by native `03C0AD1C`; electrical defaults remain unknown. |
| `1100`, `1101`, selected `11xx` | Explicit virtual-battery anchors, four-row threshold tables, seven-point gauge and ID band limits. Original conversion and classification execute; these are not recovered electrical calibration. See [analog evidence](ot715-analog-resources.md). |
| `1107` | Four zero battery-type flag bytes, restricted to three verified native load sites. Original analog and error decisions remain active. See [startup flag evidence](ot715-analog-startup-flags.md). |
| `1116`, `113A` | A zero request interval and four zero history counts select native no-schedule/no-allocation branches. History-buffer consumption remains guarded. See [analog request evidence](ot715-analog-resources.md). |
| `1117`, `1118` | Single-byte zero delays take the original no-schedule branch for analog events `160E`/`160D`; physical purpose and factory magnitudes remain unknown. The newly visited 1117 getter requires its exact native caller; 1119 remains unsupported. See [delay evidence](ot715-analog-delay.md). |
| `111E`, `111F` | Virtual filter weights25 in their original byte/halfword extents; original weighted ADC math executes.111E is restricted to its newly observed native consumer. No physical time constant is claimed. See [battery evidence](ot715-virtual-battery.md). |
| `1151` | Virtual upper margin4350mV above the unchanged full4200mV gauge point. Original equality/voltage-status semantics execute; this corrects the prior virtual full/upper equality that selected native reason42. See [battery evidence](ot715-virtual-battery.md). |
| `1159`, `114E` | Four provisional zero control bytes and a zero interval, restricted to the original state-one consumers. Native control transmission and no-submit logic execute. See [analog control evidence](ot715-analog-control.md). |
| `1163`, `1161`, `1169` | Lower bounds1024 for the exact native selector3/two-sample1023 classifier; upper bounds stay unprovided. See [detection thresholds](ot715-detection-resources.md). |
| `116A`, `116B` | Only with the optional virtual wired cable: exact selector2 bounds1023 for native accessory classification. See [wired accessory](ot715-serial-accessory.md). |
| `116C`, `116D` | Pointer-only opaque threshold and u16 zero period. The native zero-period branch disables an optional analog watcher; semantic threshold consumption remains blocked. Only the bounded original integrity scan may read its bytes. See [watcher evidence](ot715-watcher-resources.md). |
| `1200`–`120A` | Zero values and masks; the early consumer uses zero masks to skip optional controller updates. |
| `120B` | Zero byte, explicitly provisional; later consequences remain unresolved. |
| `120C` | Zero halfword; the immediate boot consumer treats its first byte as a boolean and accepts only one as true. |
| `1300` | Aligned u32 zero reserves no filesystem capacity. Original accounting and NOR protection remain active. |
| `1301`, `1302` | `01` enables the native power-key source capability; `00` clears the other optional source bits. The physical contact and latch are still required; see [startup evidence](ot715-startup-power.md). |
| `1303`, `1304` | Complete six-byte digital-output profile `00 01 FF 00 00 01` and exclusive count `02`. Original bounds, message/timer requests and off/on stores execute; physical output identity remains unknown. See [output profile evidence](ot715-output-resources.md). |
| `1308` | One byte `60` selects a provisional 60-minute calendar-save interval; due and forced saves retain native control flow. See [calendar/storage evidence](ot715-calendar-storage-resources.md). |
| `1309`, `130A` | Provisional native SIM idle delay5/unit3; original timer allocation, expiry and message delivery execute. See [SIM idle timers](ot715-sim-idle-resources.md). |
| `130B` | Only with the optional virtual wired cable: selector7 for the original UART0 fixed-baud caller. See [wired accessory](ot715-serial-accessory.md). |
| `130C` | One positive byte `01`, restricted to the original state-one display-event1302 producer and native timer argument path. Unit3 converts it into three software-timer ticks; the factory magnitude and physical period remain unknown. See [deferred display timer evidence](ot715-display-timer-resource.md). |
| `130D` | Logical key byte `19` selects an original matrix-table entry. Native scans still distinguish held/released contacts; no key event is forced. See [startup-key evidence](ot715-startup-key-resource.md). |
| `130E`–`1314` | Startup-only stream configuration: optional ring and second pass disabled, record capacity 132 within native bounds. Four unknown parameters permit the verified initializer copy only; active processing consumers trap. See [stream evidence](ot715-stream-resources.md). |
| `131A`, `131B`, `131C` | One-byte tuple `0,1,0`, copied from the native reset/recovery helper. Original code packs it into control halfword eight; physical selector meanings remain unknown. See [controller-selector evidence](ot715-range-resources.md). |
| `131D` | Zero bitfield disables an optional display-message copy and retains the other consumer's native condition. See [flag evidence](ot715-resource-flags.md). |
| `131E` | Selector7 for the original UART1 setup caller, distinct from wired130B. See [baud field](ot715-serial-baud.md). |
| `131F` | Zero byte selects the native branch that sets `0308431A` to one. |
| `1417` | Zero byte selects the first compiled configuration; bootstrap clamps other selector values to zero. |
| `1401` | Guarded invalid64-byte block selects original checksum-failure/default stores; no physical DSP calibration is recovered. See [DSP factory block](ot715-dsp-factory-block.md). |
| selected `1700`, `1702`–`170C` | Scoped voice modes0/2, SEQ/key modes10/11, VOX mode12 and IAL mode25 gain; provisional key rows, corrected IAL tuning and guarded SEQ/VOX option continuations. Unknown modes/columns stay strict. See [sound fields](ot715-sound-resources.md), [emergency audio](ot715-emergency-audio.md), [IAL](ot715-ial-tone.md), [C cue](ot715-c-key-sound.md) and [VOX](ot715-vox-resources.md). |
| `170D`, `170E` | Zero bytes select native optional-control branches in `03C027D6`; no ready/status value is supplied. |
| `1900`–`1903` | Two virtual clock rows, an aligned retained word, a nine-byte guarded client map for indices0/5/6/8 and a four-byte initial-selection structure. The [clock-resource evidence](ot715-clock-resources.md) gives exact lengths, native consumers and guards. |
| `1A00` | Aligned 24-byte panel configuration with one level and one flat interpolation point. Optional-event words, metadata and packed controller fields are provisional zeros. See [native panel evidence and guards](ot715-panel-resources.md). |
| `2000`–`200C`, selected `21xx` | Exact original field extents with virtual coefficients, empty-binding sentinels and header-inclusive one-word lists. Native RF opens, allocation and copies execute. No physical RF calibration is recovered. See [virtual RF data and transport](ot715-virtual-radio-profile.md). |
| `3001`–`3032` (49 consumed fields) | Bounded native task configuration with explicit positive intervals, capacities and encoded capabilities. `3030` permits its known constructor copy only; unknown consumption traps. See the complete [task-resource values and evidence](ot715-task-resources.md). |

Tag `31` is not synthetic: its complete original compiled record already exists
at `03C00A14`. The virtual directory's final link lets native lookup reach it.
The original six-byte payload and its consumers execute
unchanged; see [original tag-31 evidence](ot715-original-tag31.md).

Tag 22 is also original. The second native directory walk follows the same
linked virtual directory and joins its physical payload at03AF3168 to
existing compiled metadata at03F0C174. No tag22 data, descriptor or getter
result is replaced. The original first byte 07 is retained; its physical meaning
has not been established.

Tag `19` permits native transitions between virtual classes0/1 using the two
bounded rows; the original selector write changes the CPU work ratio. Client
mappings0/5/6/8 select class1. Clients6/8 require their exact native activation
paths, and client5 additionally requires original VOX stream1/index4 ownership.
Other clients, malformed tuples, unknown CPU selectors and source/mode bit8000
remain strict. The older zero-only selection policy is superseded; see
[clock resources](ot715-clock-resources.md) and [VOX clock admission](ot715-vox-resources.md).

The virtual calibration header validates the complete data-backed payload;
it does not represent recovered measurements or working cellular hardware.
Original validity checks, error branches and reporting remain active.
HLE reads are traced under `hle`; startup also announces the enabled fallback
under `bootstrap`. Its snapshot reports activity and consumed resource IDs.

### Historical integrated bring-up checkpoint

The initial integrated run started at real reset, opened the required resources,
completed bounded serial writes and timer calibration, and reached native clock
initialization `03C023D4`. Its call to `03C02604` took the unchanged-selection
path. The native storage unlock and panel initialization completed;
`03C1A374` returned zero to `03C1C944`. Original calendar/filesystem paths,
analog ID/battery sampling, the offline [DSP boundary](ot715-dsp.md), RTOS task
creation/dispatch and data-partition metadata programming were observed.
Code, resource and virtual factory ranges remained protected.
That checkpoint established bounded boot progress; it did not yet validate a
working phone UI, nonzero clock switching or coherent factory calibration.
Subsequent implementations and validation are recorded in
[OT715_STATUS.md](../../../OT715_STATUS.md), including the current clock and
virtual battery policies.
