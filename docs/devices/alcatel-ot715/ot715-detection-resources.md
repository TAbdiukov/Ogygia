# OT-715 bounded detection thresholds

The default OT-715 factory compatibility profile supplies halfword lower
bounds **1163=1024, 1161=1024 and 1169=1024** for one original classifier
path. This is a **PROVISIONAL virtual-input policy**, not recovered factory
calibration. These values place the identified classes outside the configured
ten-bit ADC input domain. The original firmware consequently stores its
unmatched class **21** for the configured two channel6 readings of1023.

The physical input, voltage, idle polarity and meaning of class21 remain
**UNKNOWN**. In particular this does not establish a physically absent
accessory. Upper bounds1162,1160 and1168 remain unknown and unsupported.
Different analogue selectors or sample histories do not inherit this policy.
Strict OT mode installs neither these resources nor virtual ADC samples.
Generic CPU and LG W5200 behavior are unchanged.

## Binary evidence

Addresses below are physical addresses in the external original image
`___103_KK188451 (BF51G-1CALCN1).dat`, SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The image is not included in the repository; raw bytes determine the loads,
branches and calling convention described here.

**CONFIRMED:** the original event consumer at03C2024A checks the request
generation, stores two halfword samples at030842B4/B6, computes their integer
average with ADD followed by LSR1, and calls03C209FE with selector3. Its
classifier return is03C20287 in Thumb state. The classifier initializes
R6=21, holds the average inR5 and the result pointer inR4, and loads literal
1169 intoR7. For selector3 the unchanged firmware executes:

| Lower bound | Original halfword load | Next action when bound exceeds mean |
| --- | --- | --- |
| 1163 | 03C20A1E | Try1161, bypass upper1162 and class2 |
| 1161 | 03C20A96 | Try1169, bypass upper1160 and class4 |
| 1169 | 03C20AB6 | Store unmatched21, bypass upper1168 and class20 |

All three comparisons are unsigned. With mean1023 and lower bounds1024,
03C20ACA executes the original `STRB R6,[R4]`;03C20ACC then branches to the
native epilogue. No classifier instruction, return value or output byte is
substituted by the host.

**CONFIRMED:** downstream03C20842 stores the new class at
03084188+selector+12hex. It treats classes20 and21 through its common
inactive/removal branch at03C2086C, rather than its insertion branch at
03C208DC. With selector3 and prior class20, the native path updates
0308419D to21 and returns without adding a class bit. The isolated test
preserves both supplied masks030842FC/03084300=00000400. This identifies
control flow, not the physical meaning of an electrical input.

## Scope and guards

The exact supported firmware and synthetic resource record are already
guarded by the factory profile. `DetectionResourceGuard` additionally checks
the original event consumer, classifier, wrapper and relevant literal bytes;
tag11 metadata; and all three supplied halfword values.

Value access requires the observed Thumb SVC caller, aligned stack, mean1023,
two native sample slots both1023, wrapper return03C21859, classifier
return03C20287 and the exact load-specific stack return. Reads must occur
in order1163,1161,1169. Observers validate each original halfword load and
the original result store. A completed sequence releases its guard state so
later legitimate classifications can repeat. Length metadata alone cannot
authorize a value read. Changed code, data, metadata, caller, sample history,
load pointer, output context or order stops explicitly.

These bounds are local missing-data HLE. They do not replace ADC transaction
timing, callbacks, event delivery, sample collection, arithmetic, class
selection or the downstream removal routine. The separate
[channel6 input policy](ot715-adc-channel6.md) remains responsible for its
transaction-driven virtual sample.

## Validation

`tests/test_ot715_detection_resources.py` passes **37 tests with no skips**
against the external original firmware. Positive tests execute native sample
collection, original resource open/getter/wrapper instructions, all three
loads/comparisons, output store and return twice on both Python and native
hook backends. A separate test on both backends passes the actual classifier
result into original03C20842 and observes the20-to21 removal path. Only
uninitialized RTOS mutex boundaries are fixture stand-ins; the new tests do
not replace the classifier or removal routine. The mapped NOR image remains
byte-identical in positive tests.

Negative tests cover other sample pairs, other selectors, strict mode,
unsupported upper bounds, modified native code or metadata, wrong callers,
wrong ordering, altered pointers and changed output context. Selectors0,1
and4 execute their unchanged native paths without borrowing threshold
authorization. Selector2 without a cable still stops at unknown116B; the
optional [wired accessory profile](ot715-serial-accessory.md) admits its separate
116B/116A caller and sample history.

These are bounded integration checks. Full reset progress and the next
actual blocker are recorded independently in [OT715_STATUS.md](../../../OT715_STATUS.md).
