# OT-715 panel resource `1A00`

The guarded factory-resource fallback includes one bounded display profile.
This is **TENTATIVE synthetic data**, not recovered physical panel calibration.
It is enabled by default for OT-715 and remains image-specific, read-only and
non-executable. `--no-factory-resource-fallback` selects strict mode. Original
resource lookup, initialization, callbacks and return values execute unchanged.

## Native evidence

The supplied binary, rather than the decompiler's pointer types, establishes:

- Bootstrap `03C1C91A` selects tag `1A00` through table `03C470A4` after clamping
  resource `1417` to selector zero. `03C1C920` retrieves its pointer.
- `03C1C932` initializes storage before invoking the display initializer.
  The original [NOR unlock loop](ot715-flash.md) must complete first.
- `03C1C938` selects the compiled callback table `03CF13A8`; `03C1C940` calls
  `03C1A374(table, resource)`. The latter passes resource+8 to `03C1A650`.
- `03C1A650` retains the configuration pointer at `030005B4` and invokes
  callback `03CF0258` with resource+10. That callback retains its pointer at
  `0307DF5C` and constructs interpolation slopes when there is more than one
  point. A single point needs no division.
- `03C1A7F2` bounds-checks the requested level; `03C1A7FA` subtracts one.
  Level one selects index zero. Level zero would underflow to index 255.
- `03CF02A2` uses the indexed level byte for sample zero, otherwise interpolates
  or clamps the supplied points. Native panel enable `03CEFD7C` separately
  consumes four packed configuration bytes. These are real native register
  calculations, not an unconditional success return.

## Layout and provisional values

| Byte offset | Native interpretation | Supplied value |
| --- | --- | --- |
| 0, 4 | Two u32 optional-event values | Both zero; original optional branch remains disabled |
| 8 | Maximum accepted level | One |
| 9 | Byte returned by native metadata helpers; physical meaning unknown | Zero |
| 10–14 | Level slots; only index zero is exposed | Zero |
| 15–18 | Packed controller configuration | Zero; physical correctness unresolved |
| 19 | Interpolation point count | One |
| 20–23 | One u16 threshold, signed byte correction, padding | Zero |

The returned length is exactly 24 bytes. Leading record padding aligns its
first two native word loads; the padding is excluded from both pointer and
length. Neither trailing padding nor tolerating a rotated ARM7 load would fix
an unaligned resource pointer.

The one-point curve takes the original clamp path. Contrast units, actual
calibration, packed controller values and metadata remain **UNKNOWN**. There
is no claim that zero produces suitable real-world electrical drive levels.

The adapter checks live native code/literals, callback table, cached pointers
and the entire payload before supplying or consuming synthetic data. It stops
level-zero underflow, unsupported curve indices, calibration overrides and
changed cache ownership. Larger generic levels may take the original error-7
return. Unknown resource IDs, MMIO reads and other device behavior remain
diagnostic stops. Trace category `hle` and the `factory_resources.panel`
snapshot distinguish initialization from enable, level and curve calls.

## Runtime boundary

A run from the original reset vector now reaches `03C1C944`, after native
`03C1A374` returns zero. Both configuration pointers are retained correctly,
the native initialized flag is set, and all physical and executable NOR views
remain identical to the external input. Its 15 native unlock transactions
change no locks or bytes and grant no host write permission.

This proves consumption and initialization of the bounded panel resource.
It does not establish panel enable, a recognizable frame, task scheduling or
an interactive UI. Isolated native consumer tests exercise further contrast
paths separately from normal boot. Current progress and the next dependency
are recorded in [OT715_STATUS.md](../../../OT715_STATUS.md).
