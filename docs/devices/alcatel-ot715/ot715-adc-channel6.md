# OT-715 channel6 virtual input

The OT-715 factory compatibility profile now configures ADC channel6 at
**1023**, an explicitly **PROVISIONAL virtual full-scale input**. Its physical
pin identity, units, real voltage and idle polarity are **UNKNOWN**. This is
not recovered calibration or a claim that an accessory is absent. Existing
channel0 battery and channel2 identification inputs were unchanged by this
channel6 addition. Their current samples are 800/128, with
[virtual battery calibration](ot715-virtual-battery.md); optional cable
channel7 is scoped separately in [wired accessory evidence](ot715-serial-accessory.md). Other
unconfigured channels still stop. The strict OT profile does not configure
ADC samples. LG W5200 and the generic CPU are unchanged.

## Original request and acquisition

The integrated cleanup reset stopped at tick8891 with **CE36**, transaction
start `03C1BAC0`, and current PC `03C1BADC`. The capture is
`artifacts/devices/alcatel-ot715/ot715-cleanup-reset-probe`; the earlier retained-guest capture is
`artifacts/devices/alcatel-ot715/ot715-baud-probe/sound-cleanup-continuation-summary.json`.

**CONFIRMED:** the original eight-byte descriptor at `03C46BE4` maps logical
input8 to hardware channel6. The native request at `030842E4` has type8 at
byte+14hex and an event pointer at word+10hex. `03C08CEC -> 03C1B64A`
queues it. `03C1B6B8 -> 03C1B5AA` preserves the cached CE high bits20,
adds channel6 and start bit10, and transmits **CE36**. The preceding observed
writes were **CE20, C440, C440, C684**.

The existing board-control endpoint owns the complete transaction lifecycle:
the start latches this configured sample, readiness remains clear until its
two-device-tick deadline, **EA** reads readiness, and **A8** returns the
completed sample as a big-endian halfword. The duration is **TENTATIVE**.
Reads do not advance time, an early result read stops, and a busy restart
cannot replace an active conversion. No new IRQ, queue entry, firmware return
value or completion message is fabricated by this addition.

Original `03C1B6F6` polls status and calls `03C1B5E6` for the result.
Original callback `03C08BCE` checks the hardware selector, writes the sample
with `STRH` to event+10hex, writes logical selector8 with `STRB` to
event+12hex, and reaches the original RTOS send routine `03C38B54` with
event **1985**. The host does not replace this callback or its message stores.

## Native classification remains separate

Original handler `03C2024A` checks the request generation and collects two
readings in `030842B4/B6`. `03C20278..7C` adds them and shifts right once,
preserving the firmware's integer average, then calls `03C209FE` with
selector3. That classifier consumes the original halfword factory thresholds
1163/1162, 1161/1160 and1169/1168. Their recovered values and the physical
meaning of the resulting classes remain unknown. The sample policy itself
adds no threshold data or getter fallback; any separate compatibility
threshold policy needs its own native-consumer evidence and guards.

## Fixture repair and verification

The paused candidate's budget exhaustion occurred before any serial transfer:
it had skipped serial reset and registration, leaving native active descriptor
`03080890` and board handle `0307DF94` erased. `03C1B8D8` therefore waited
for an impossible RX countFFFFFFFF. Initializing only those two routines also
omitted board-clock setup. The corrected fixture first executes the original
reset through `03C258F8`, the established checkpoint after native serial,
battery and identification initialization. It then runs the unchanged channel6
start/poll/read helpers twice on both Python and native hook backends.

The tests also execute the original callback through its sample/selector
stores and stop immediately before its RTOS send, and independently execute
the original first/second-sample consumer branches through the classifier
entry. Request/message inputs isolate those routines; no native callback,
ADC helper or arithmetic return is stubbed. These are bounded integration
checks, not a claim of complete later RTOS detection or a completed phone boot.

Separate checks retain delayed readiness, reject early result reads and
unconfigured channel7, and prove strict-profile absence. Existing serial and
real-reset battery/ID tests are included in validation. The supplied firmware
and all mapped NOR bytes remain unchanged in the new native tests.

External-image validation passed **31 tests with no skips** in48.06s:
8 channel6 checks, the existing serial suite, and the original-reset ADC test.
Later full-reset progress is recorded separately in `OT715_STATUS.md`.
