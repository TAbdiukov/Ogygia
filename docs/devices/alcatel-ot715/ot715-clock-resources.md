# OT-715 provisional clock resource data

The default OT compatibility board supplies two bounded clock rows. Original
resource getters, selector arithmetic, board writes, memory timing writes and
calibration instructions execute unchanged. Strict mode supplies no factory
adapter or virtual CPU clock. LG does not use these components.

## Native schema and virtual board

Raw `03C023D4` opens tag19 and populates the globals used by `03C02604`.
These are **PROVISIONAL** replacement factory values, not recovered data.

| Resource | Data | Native use |
| --- | --- | --- |
| `1900` | Two 22-byte rows, 44 bytes total | Table at `0307EB58`; naturally aligns the next field |
| `1901` | One zero word | Retained at `0307EB60`; higher-level meaning unknown |
| `1902` | Nine bytes; indices0/5/6/8 contain `01` | Clients0/5/6/8 map to class one; clients6/8 require the [native activation path](ot715-activation-clock.md), and client5 requires [VOX stream1/index4 ownership](ot715-vox-resources.md); other clients trap |
| `1903` | `00 00 01 01` | Initial CPU/middle classes one, third class zero; dynamic default/fallback one |

Each row is eleven little-endian halfwords:

`000D 0000 9F0E 0052 0000 0000 0000 0000 0000 SELECTOR 0000`

The two selectors are `0000` and `0010`. Board value13 repeats the original
bootstrap setting. Six memory timing words preserve original reset writes;
`06002000` and `0600200C` zero remain provisional, previously unwritten
configuration. This is a functional virtual memory bus, without electrical
wait-state behavior.

**CONFIRMED** row layout from raw `03C02604`:

| Offset | Width | Consumer |
| --- | --- | --- |
| `00` | Halfword, low byte used | Original board-control call `03C1B288` |
| `02..10` | Eight halfwords | `06002000..0600201C`, stride four |
| `12` | Halfword | Three selector fields in `06000000` |
| `14` | Halfword | `06000004`, preserving its existing bit `0100` |

The first two requested classes normalize to their maximum. Initial tuple
`000101` therefore selects row1 for both, and row0 for the third domain.
Native code writes `06000000 = 0010`: CPU bits `0070` change while the other
selector fields stay zero. It stores current tuple101 and maximum class1.
`06000004` has an explicit compatibility reset zero and retains actual writes;
strict unwritten reads remain unknown. No lock/ready bit is fabricated.

## Clock rate and native calibration

Original `03C1C174(1)` clears CPU selector bits `0070`, enables timer1 and
measures a 500-iteration loop in copied original code at `60C8`. It stores the
actual counter difference at `030808E4`. Later `1C174(0)` requires six times
its new measurement to lie within eight of that baseline.

The previous single zero row never changed the CPU selector. Three ticks were
measured both before and after clock initialization, so the original comparison
failed and helped select native shutdown reason7. The new table requests an
actual change through the original MMIO sequence. The OT-only
[virtual clock](ot715-virtual-clock.md) maps selector10 to six times the CPU
work per peripheral-time slice. The required ratio is a **STRONG INFERENCE**;
this selector encoding and physical frequency remain **UNKNOWN** and the chosen
mapping is **PROVISIONAL**. No test PC, measurement, function return or saved
baseline is substituted.

Timer1 calibration advances in the CPU-work domain; deterministic execution
chooses work per board phase, while windowed elapsed pacing advances board
devices independently at admitted host-time phases. See [current clock and pacing](ot715-virtual-clock.md).
Selector changes take effect at the next work slice, and short measurements have
quantization error. This does not
claim cycle-accurate ARM timing. The native comparison now passes with default
quantum1000; changing the quantum can change the measured integers.

## Guards and validation

Exact image, live original code, metadata, pointer and payload checks remain.
Only row indices0/1 are supported. The selector guard rejects unprovided rows,
malformed packed tuples and inconsistent cached maximum classes. Native
reference-count arrays are bounded to classes0/1. Unknown client indices,
CPU selectors2..7 and source/mode bit8000 stop explicitly.

`test_ot715_clock_boot.py` starts at reset, observes the original changed-state
branch, all eight timing writes, clock-control operand10, original initializer
return and unchanged NOR. A second reset test observes the actual mode-zero
measurement/comparison and its original successful return. Isolated resource
tests use an explicitly zero initial tuple to retain coverage of the native
unchanged-state branch without replacing hardware calls.

The original initializer still closes literal handle19 even though tag19's
allocated handle differs; the firmware ignores that close error. This behavior
has not been patched. The passing clock check does not imply a complete GUI
boot or DSP self-test response; current status is in
[OT715_STATUS.md](../../../OT715_STATUS.md).
