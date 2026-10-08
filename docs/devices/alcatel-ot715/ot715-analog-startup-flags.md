# Analog startup flags (`1107`)

**CONFIRMED:** original tag-11 index metadata at physical `03F0BFE8`
gives `1107` offsets 17..21: four bytes, indexed by the native battery type
at `0307FFA4`. Original `03C089B0` reads the selected byte, extracts bit 6
and stores `1 - bit6` in mode cache `0307FFA8`. Original `03C089F6` reads
the same record: bit 7 set skips a class-5 rejection; bit 7 clear retains
that check. The third consumer at `03C0776C` reports bit 7 in a native
summary. The physical meaning of these flags and the missing factory
values remain **UNKNOWN**.

The compatibility profile supplies four zero flag bytes as a **TENTATIVE**
policy. This produces mode 1, leaves the summary flag clear, and preserves
the native class-5 rejection. It does not establish charging calibration,
replace the state machine, or supply any hardware completion.

## Why the firmware requests it

This lookup is reached through an unconditional startup event. The original
task calls `03C076FE`; instructions `03C07726..03C07734` set `0307FFB5` to
one, construct event `1600`, and queue it through `03C06F1C`. The original
event table at `03C46C94` maps `1600` to handler index 13; function table
entry `03C46C70` points to Thumb handler `03C0897D`. No charger-status or
ADC comparison gates that event. The observed lookup therefore does not
justify changing the virtual board-status byte or inferring an attached
charger. Native E0 status helpers extract bits 6 and 7 directly; the
physical connector meanings are still unconfirmed.

The following rejection is the historical erased-header checkpoint. Current
[V4 factory/battery data](ot715-virtual-battery.md) supplies a coherent virtual
header whose original checksum sets validity 1; resource1107 remains zero and
the firmware still owns the validity check and branch.

The first `1107` load precedes the calibration-valid check at `03C089D2`.
Original `03C1C3BA` returns one only when `030808E7` is one. With the
supplied image's erased factory tail, that flag remains zero. The original
branch then selects `03C07D88` with reason 1, before reaching the later
board-control call at `03C08A10`. Neither the new data nor its guards alter
that flag, the branch, or the returned reason at that checkpoint. Its subsequent
missing 1159 boundary was resolved by [state-one analog controls](ot715-analog-control.md).

## Bounds and verification

`AnalogFlagsGuard` validates the original compiled metadata, immutable
payload and native consumer/literal/calibration-check instructions. After
the record is exposed, all three known indexed loads require the exact
record pointer and a type in 0..3 matching the live type byte. Changed
pointers, code, metadata, payload, or indices stop before the native load.
The guards only observe or stop execution; they do not modify firmware,
registers, calibration validity, returned resource handles or NOR.

`tests/test_ot715_analog_flags.py` passed 24 external-image tests. They
execute the original getter and length routines, unconditional event
construction, all four native mode calculations followed by the unchanged
reason-1 rejection, the native bit-7 summary, class-5 rejection and guard
failures. In that initial test selection, the alternate calibrated summary
state came from an isolated fixture; later native V4 calibration is documented
separately. Tests require `OT715_FIRMWARE` and skip without it.
That historical real reset passed the new flags load and reached missing 1159;
it did not establish active charging behavior. The current virtual full-battery
route is validated separately in [battery evidence](ot715-virtual-battery.md).
