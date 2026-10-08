# OT-715 calendar and capacity resource policies

The guarded OT-715 factory-data adapter supplies two further typed fields.
Their native types and arithmetic are **CONFIRMED** by the supplied binary.
Their chosen values are **TENTATIVE compatibility policies**; historical factory
values are unknown. Neither field is a completion flag or grants flash writes.

| Resource | Native value | Provisional policy |
| --- | --- | --- |
| `1308` | u8 calendar persistence interval in minutes | 60 minutes |
| `1300` | Aligned u32 filesystem capacity reservation in bytes | Zero reserved bytes |

## Calendar interval

`03C36D32` reads `1308` through the original getter and `LDRB` at `03C36D44`.
`03C36CC8` converts year/month/day/hour/minute to total minutes;
`03C36D1E` subtracts last-saved from current time. The signed comparison at
`03C36D4E` enters persistence when elapsed minutes meet the threshold. A nonzero
argument to `03C36D32` forces persistence and skips the resource lookup entirely.
Zero is therefore not a disabled setting.

The native current and last-saved calendars are at `03000760` and `03000774`.
Before saving, original instructions validate their current date fields.
Changed minutes reach record `1522` through `03C127D8` with an eight-byte mask;
hour/day/month/year use `03C12968` with records `151C/151B/151A/1521`. The model
does not replace those calls, claim a successful save, alter calendar readings,
or supply host time. Later due/forced writes still meet the ordinary NOR policy.

Native tests cover elapsed zero, 59 minutes, negative elapsed time, due saves
at 60/61/120 minutes, and forced saves. Persistence cases stop at the original
storage-call entry to prove control flow without supplying a storage result.

## Capacity reservation

Filesystem initializer `03C16318` retrieves `1300` at `03C163A0`, loads its
aligned word at `03C163A4`, and retains it at `030803B8`.
Capacity reporting at `03C18422` subtracts this reservation before division by
the descriptor's block size. Free-space helper `03C194AE` independently returns
`max(free_bytes - reserve, 0)` for argument zero; a nonzero argument reports the
unreserved total. These consumers establish the field's byte units.

Zero preserves native capacity/free-space accounting while reserving no extra
bytes. It does not invent free sectors, change filesystem records, alter erase
geometry or lift host write protection. Native tests exercise zero, nonzero,
underflow-clamped and bypassed reservations.

## Integration and isolation

Starting at the real reset vector now passes panel initialization, the calendar
threshold comparison, and filesystem initialization. At return `03C1C9BA`,
native R0 is zero and ready byte `030803AC` is one. Physical NOR, its executable
aliases and the supplied file remain unchanged. This is not evidence of a
successful persistent settings update.

Both fields exist only in `ot715.factory_resources` and require the existing
OT-715 fallback, enabled by default. LG configuration, loaders, flash, timing
and callbacks are unchanged. `--no-factory-resource-fallback` selects strict
OT-715 execution, which still diagnoses the missing factory directory. The
recorded bring-up run next stopped at analog1100. That historical dependency is
now covered by [analog resources](ot715-analog-resources.md) and
[virtual factory calibration](ot715-virtual-battery.md); see [current status](../../../OT715_STATUS.md).
