# OT-715 131A/B/C controller selectors

The optional factory fallback provides exactly three one-byte fields,
`131A=0`, `131B=1`, `131C=0`. This tuple comes from the firmware's native
reset/recovery helper `03C1A190`, which stores it directly into the same cached
configuration consumed during normal initialization. It is a **TENTATIVE HLE
factory policy**, not recovered factory data or a claim that every function of
the peripheral is disabled.

## Original byte consumers and control packing

Raw `03C1A108` opens tag `13`. Its original getter calls at `03C1A128`,
`03C1A142` and `03C1A158` obtain `131A/B/C`; subsequent `LDRB` instructions
copy them into `030806D2`, `030806D3`, `030806D4`. The native close uses the
actual allocated handle. If these calls return errors, the initializer keeps
its own error handling. The fallback does not replace their return values.

After registering its software callback, the initializer calls `03CEFADC`
with configuration pointer `030806B0` and selector two. The raw instructions
at `03CEFB7C..92` load the three cached bytes, shift the second by three and
the third by six, OR the values and mask the result to seven bits. The final
`STRH` writes `06004800`:

```text
control = (byte_131A | (byte_131B << 3) | (byte_131C << 6)) & 0x7F
```

These are packed selector fields, with no established physical units. Although
the effective bit groups suggest three, three and one bits, the raw routine
does not independently mask each input before combining them. Supplying an
arbitrary full byte could overlap its neighboring field; the fallback exposes
only the proven native tuple.

`03C1A190..A4` stores zero, one and zero to those same globals and invokes the
same helper with selector two. Both native paths consequently write exactly
eight to `06004800`. Reusing this existing tuple has firmer evidence than
choosing three zeros. Its physical meaning remains unknown.

The same apply helper has a separate selector-one path. It writes two 32-bit
values, split into halfwords, across one of four register groups and sets a
corresponding bit in `06004844`. Its constant tables are at `03CF12F8..333`.
This arrangement suggests a controller describing address ranges; its precise
role is unresolved. The three factory bytes do not supply range contents,
enable acknowledgments, interrupts or transfer-completion results.

## Scope and guards

The values belong to the OT-715 `factory_resource_fallback` profile, enabled
by default. `--no-factory-resource-fallback` selects strict mode. The existing
exact-image SHA/size, erased-tail, known-link and native
resource-ABI guards remain in force. Both pointer and length lookup additionally
validate the complete owned tag-13 record and live original initializer,
reset-helper, packer, literals and register tables. Mutations stop before the
native getter exposes the field. Neighboring unsupported fields remain errors.

Native open, reference counting, getter, length, close, cached byte stores,
software callback registration and the hardware configuration write all run
from the supplied image. No instruction, CPU return or NOR byte is patched.
LG W5200 does not use this profile.

## Validation and next dependency

Sixteen tests in `tests/test_ot715_range_resources.py` passed with external
`OT715_FIRMWARE`. Isolated native ABI tests verify one-byte lengths, both
original packer paths producing register eight, unchanged NOR bytes, and
rejection of changed payload/index/code/literal data by both getter APIs.
The isolated resource fixture uses its already documented mutex stand-ins;
the controller initializer and packer themselves execute unchanged.

The real-reset test reaches `03C1CB58`, after `03C1A108` has returned zero. It
checks the cached tuple, configured state byte, three native resource reads,
the original halfword control write, completed DSP power handshake and
unchanged full NOR/code views. External tests skip when the image path is
absent; skipped checks are not counted as passing firmware validation.

The following original initializer `03C1E0AE` reaches the separate range
programming path through `03C1A048`. Its first unresolved read was halfword
`06004844` at `03CEFB52`. That peripheral behavior is a separate model; the
typed selector fallback does not invent its result. Current continuation is
recorded in [runtime discoveries](../lg-w5200/runtime-discoveries.md).
