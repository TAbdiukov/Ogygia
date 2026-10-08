# OT-715 synthetic analog resources

This is explicit provisional HLE data supplied by `factory_resource_fallback`,
enabled by default for OT-715. `--no-factory-resource-fallback` selects strict
mode without these synthetic values. The supplied image lacks the factory payloads for
these fields. The profile represents one stable virtual battery using four
identical battery-type rows. Its voltages, calibration anchors, gauge curve and
ID bands are invented emulator policy, **not recovered phone calibration**.
Original resource lookup, arithmetic, comparisons and control flow execute.

## Confirmed native layout and arithmetic

`03C077EA` obtains halfword anchors `1100` and `1101`, subtracts the second
from the first, and converts fourteen four-halfword threshold records plus
`115F`, a four-by-seven halfword array. Compiled type-`1002` metadata confirms
the exact record lengths. The original loop writes 168 bytes at `03000686`.

The raw instructions at `03C077C4` implement:

```text
d = anchor0 - anchor1
adc = clamp((d * (normalized - 1364) + 358 * anchor0) / 358, 0, 1023)
```

Division is signed and truncates toward zero. `03C07274` performs the inverse:

```text
normalized = clamp(358 * (adc - anchor0) / d + 1364, 0, 1835)
```

The native formatter's `3150/1023` scale makes normalized value 1364 equal
4200 mV. Battery/power meaning is a strong inference from that scale, the
percentage interpolation, and protection paths; the physical ADC transfer
characteristic is unknown.

The profile chooses anchors 800 and 600, giving a positive nonzero span of 200.
The user-selected full virtual battery supplies ADC800, the existing4200mV
anchor and final gauge point. Its inverse conversion is exactly1364. The
previous nominal4000mV input763 remains a lower-input arithmetic regression:
its integer inverse is1298, approximately3996mV through the native formatter.
Native conversion, division and clamping execute unchanged. The separate
[virtual battery profile](ot715-virtual-battery.md) now provides a coherent
virtual header and calibration payload. The original checksum sets validity;
original analog math and reporting fill the caches and component record.
Earlier invalid-header/report-substitution captures below are historical.

## Provisional threshold policy

Millivolts below are a readable way to define the synthetic policy. Stored
values are `round(mV * 1023 / 3150)` in the native normalized units. Each row
contains four identical halfwords. Native comparisons establish direction;
they do not establish the missing physical set points.

| Record | Policy mV | Evidence or uncertainty |
| --- | ---: | --- |
| `1128` |4350| Upper comparison at `03C09CFA`, `03C091CA` |
| `1129` |4250| Upper bound at `03C06A0E`, `03C06B72` |
| `112A` |3500| Lower bound paired with `1129` at `03C06A18` |
| `112D` |3200| Low-value protection at `03C09BC8` |
| `112E` |3750| Lower-value branch at `03C09964`; charging interpretation tentative |
| `1130` |4150| Upper transition at `03C0921C` |
| `1131` |3900| Lower transition at `03C09238`, preserving a hysteresis band |
| `1132` |4200| Upper comparison at `03C06B5A`; state meaning tentative |
| `1133` |4450| Upper protection comparison at `03C06B44` |
| `1142` |4400| Upper comparison at `03C0913E`; secondary charging use at `03C09994` |
| `1144` |4550| Upper protection comparison at `03C0911C` |
| `1151` |4350| Virtual upper margin; native equality is high voltage at `03C080AE`. The former4200 value coincided with fullADC800 and selected startup reason42 after calibration became valid. |
| `1152` |3500| Required by initialization; downstream meaning remains unknown |
| `1153` |3300| Lower gauge/status boundary at `03C080C6`, `03C07F2C` |

`1149` supplies eight raw ADC counts of hysteresis to `03C080AE`. `111F`
supplies a 25-percent smoothing coefficient read by `03C08068`; the original
averaging code still runs. These are explicit policy choices.
The newly reached111E uses the original one-byte extent and a virtual
coefficient25 at `03C0812C -> 03C08048`. Its semantics and bound0..100 are
established by the original weighted math; the selected magnitude is not a
recovered measurement. See the [V4 battery profile](ot715-virtual-battery.md).

`115F` has seven strictly increasing points per row:
3300, 3500, 3650, 3800, 3950, 4100, 4200 mV. They remain strictly increasing after
native ADC conversion. `1154` supplies the corresponding seven percentage
bytes: 0, 10, 25, 45, 65, 85, 100. Original `03C07FB2` selects a battery row,
interpolates within it, and clamps at the endpoints. ADC763 produces71 percent
and the configured ADC800 produces100 in all four original rows. Host code
does not write the firmware's analog gauge cache.

## Deterministic battery ID

The original descriptor table `03C46BAC` maps logical battery samples 0/1 to
hardware ADC channel 0 and logical ID sample 5 to channel 2. The machine may
couple this profile to explicit serial-device samples `{0:800, 2:128}`.
The current phone also supplies [channel6=1023](ot715-adc-channel6.md), and
channel7=1023 only for the optional [wired cable](ot715-serial-accessory.md).
Other channels remain unknown. The serial ADC still requires the original
start transaction, elapsed conversion time, ready polling and result read;
these resource records do not generate a hardware completion.

ID records `115A/B/C/D` are bytes 64/192/64/192 and `115E` is a halfword 1024.
The chosen sample 128 lies strictly inside the native classifier's middle band.
Record `1155=0` causes original `03C1B262` to retain `old_control & 0x87`,
clearing the optional `0x78` bits. It does not fabricate a readback.

Raw `03C09DFC` initially classifies the chosen sample as 2, but instruction
`03C09E58` unconditionally stores R6=1 over the provisional classification.
That overwrite is present in the supplied binary. Tests observe both stores;
the emulator neither implements the override nor skips classification.
The four identical synthetic rows support the resulting native type 1.

## Bounds and verification

Only listed IDs are provided. Other factory fields, charging flags and ADC
channels retain explicit diagnostics. Initialization and known consumers
validate live native code and immutable synthetic payloads. Completion checks
that the original conversion produced the expected 168 bytes; this check does
not write the cache. Known cached consumers reject battery types outside 0..3
and changed converted thresholds. These guards are local to the enabled
OT-715 factory adapter; LG code and generic CPU behavior are unchanged.

`tests/test_ot715_analog_resources.py` uses `OT715_FIRMWARE` and runs original
resource lookup, conversion, interpolation and classification instructions.
The focused external run passed 27 tests, covering exact widths, output bounds,
native clamp behavior, all four gauge rows, invalid types, mutated payloads,
code/cache changes, and unchanged NOR. Without an external image these tests
skip; they do not embed firmware bytes or compile the reference C.

## Native request history count (`113A`)

**CONFIRMED:** the original tag-11 index table at physical `03F0BFE8`
(file offset `50BFE8`) gives `113A` offsets 276..280: four bytes. Native
`03C0973C..03C0977A` (file `20973C..20977A`) gets the record through the
original wrapper, reads battery type `0307FFA4`, and indexes a byte count.
A nonzero count allocates twice that many bytes for a halfword history buffer;
zero branches to `03C09764`, skips allocation, and sets descriptor flag
`0307FEEF` to one. Reset helper `03C08FDC` also reads the indexed count and
leaves the history descriptor untouched for zero.

The virtual offline profile supplies four zero counts. This is a **TENTATIVE
policy choice**, selecting an explicit native no-history branch; it is not
recovered battery or charging calibration. The original initializer still
sets its descriptors and flags. Host code does not manufacture allocation
results or analog readings.

The policy does not establish a working charging lifecycle. **CONFIRMED:**
history updater `03C09030` reads the count at `03C09046` and subsequently
consumes and writes the buffer. Its state-dependent caller is at `03C0938C`.
The zero-allocation profile therefore traps at that indexed read, before the
unsupported update can access a null history buffer. Record `113B`, used by
the active updater, remains unknown and unavailable. Other later request
resources retain their own boundaries.

`AnalogRequestGuard` checks these exact native code and literal ranges, the
original compiled metadata, and the immutable four-byte payload. Indexed
reads reject battery types outside 0..3 before touching adjacent resources.
It observes execution and may stop unsupported paths; it never changes PC,
registers, returned resource handles, or firmware instruction bytes. The
default OT compatibility profile enables this data with the rest of the
factory fallback; `--no-factory-resource-fallback` retains the strict missing
factory-resource boundary.

`tests/test_ot715_analog_requests.py` passed 15 external-image checks,
including all four original no-allocation branches, the native reset helper,
getter lengths, changed payload/code/literals/metadata, out-of-range types,
and stopping the unsupported history updater before descriptor/buffer writes.
A real reset reaches the original request initializer return at `03C07680`;
NOR and the external file remain byte-identical. These tests skip when
`OT715_FIRMWARE` is absent.

## Native timer magnitude (`1116`)

**CONFIRMED:** the original tag-11 metadata gives `1116` offsets 77..78,
one byte. Native `03C07712` loads that identifier and calls the original
resource wrapper at `03C07716`. `03C0771A` reads the byte, then the caller
passes R0=7, R1=the byte, R2=`03C06D05`, R3=0 to original helper `03C06D0C`.
The helper compares R1 with zero at `03C06D14`. For zero it takes its existing
return branch at `03C06D3A`, skips native timer creation `03C38E06`, and leaves
R0=7. The byte is therefore a timer magnitude; its physical time units and
original factory value remain **UNKNOWN**.

The virtual offline profile supplies zero as an explicit **TENTATIVE**
no-schedule policy. It neither fabricates a timer handle nor changes the
helper's return value. `AnalogRequestGuard` includes this byte, its original
metadata, caller instructions/literals and timer helper in live validation.
The four focused external tests cover the native getter/length, the original
zero branch and register arguments, skipped scheduling, and changed data or
native-code rejection. Other timer parameters and analog request resources
are not inferred from this one disabled request.

The later state-one board-control field `1159` and zero-period field `114E`
have separate native consumer guards and tests, documented in
[OT-715 analog control](ot715-analog-control.md). They preserve the original
uncalibrated state; clearing the board field is not proof that charging is off.
