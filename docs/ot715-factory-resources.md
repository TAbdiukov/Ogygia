# Optional synthetic factory resources

The user explicitly authorized a narrow factory-data HLE boundary, subsequently
including clock-resource tag `19`. The `factory_resource_fallback` profile option
enables this provisional compatibility mode for the supplied image. It is
disabled by default; `--factory-resource-fallback` explicitly selects it.
Its constructor
checks the exact original SHA-256 and six-MiB size, missing directory tags,
erased final eight KiB including the calibration header, the known incoming
link, and the compiled index structures. It also checks the live mapped copies,
so persisted changes cannot silently invalidate those assumptions.

Synthetic records occupy a separate read-only, non-executable page at
`0x04000000`. Neither firmware instructions nor the NOR array changes. When the
original directory walk reaches the erased record, a hook at Thumb
`0x03C21454` replaces only R2, its incoming next pointer. Original instructions
then derive R1, R0 and the stack-local metadata pointer. Native resource open,
handle allocation, reference counting, pointer lookup and length lookup run.

Tags `0x10`, `0x11` and `0x12` use synthetic kind `0x1001` payloads with original
kind `0x1002` index tables at `0x03F0BFB8`, `0x03F0BFE8` and `0x03F0C14C`.
Their counts are 17, 112 and 13. The remaining needed tags use minimal kind
`0x1000` records, including the baseline-only clock tag `0x19`. Tags `0x11`,
`0x17` and `0x1A` can open but have no supplied fields.
Unmodeled fields are blocked before both native getter and length lookup;
zero storage reserved in a payload is not a usable default. The guard identifies
synthetic handles by their native descriptor pointers, leaving original records
outside this synthetic region alone. A split record's compiled index table is
checked again at each synthetic lookup, including after its handle was opened.

The deliberately limited values are:

| IDs | Provisional value and evidence |
| --- | --- |
| `100F`, `1010` | Zero halfwords copied into peripheral configuration by native `03C0AD1C`; electrical defaults remain unknown. |
| `1200`–`120A` | Zero values and masks; the early consumer uses zero masks to skip optional controller updates. |
| `120B` | Zero byte, explicitly provisional; later consequences remain unresolved. |
| `120C` | Zero halfword; the immediate boot consumer treats its first byte as a boolean and accepts only one as true. |
| `1301`, `1302` | Zero bytes select native clearing of optional capability bits. |
| `1303` | Four bytes `00 00 FF 00`; byte two skips an optional callback, byte three selects an existing alternative initialization path. |
| `131F` | Zero byte selects the native branch that sets `0308431A` to one. |
| `1417` | Zero byte selects the first compiled configuration; bootstrap clamps other selector values to zero. |
| `1900`–`1903` | One baseline clock row, an aligned retained word, one client-to-class entry and a four-byte initial-selection structure. The [clock-resource evidence](ot715-clock-resources.md) gives exact lengths, native consumers and guards. |

Tag `19` permits only the native unchanged-selection path: requested tuple,
current tuple and current maximum class must all be zero. Cached client-map
access is limited to client zero; chooser and helper guards prevent unknown
classes or pointers from bypassing the getter bounds. No nonzero clock mode,
frequency multiplier or guessed calibration table is enabled.

The calibration header remains erased, preserving the firmware's uncalibrated
path. No valid factory checksum or RF calibration is invented. HLE reads and
redirects are traced under `hle`; startup also announces the enabled fallback
under `bootstrap`. Its snapshot reports activity and consumed resource IDs.

The integrated firmware run starts at real reset, opens the required resources,
completes the bounded serial writes and original timer calibration, and completes
native clock initialization `03C023D4`. Its call to `03C02604` takes the original
unchanged-selection path. The next blocker is unsupported typed resource
`1A00` at the original getter `03C215BC`; its schema and calibration values
remain unresolved. The complete original six-MiB NOR view stays unchanged.
This establishes bounded boot progress, not working phone UI, nonzero clock
switching or correct factory calibration. Current validation and milestones
are recorded in [OT715_STATUS.md](../OT715_STATUS.md).
