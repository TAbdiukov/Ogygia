# Historical ADC channel6 checkpoint

This is the paused bring-up record at `cde22f7`. The candidate input and later
bounded policy were subsequently implemented and validated in
[channel6 virtual input](ot715-adc-channel6.md) and
[detection thresholds](ot715-detection-resources.md). The failed fixture
preparation and missing-policy statements below apply only to this checkpoint.

Validated build checkpoint remains **cde22f7**. No channel6 production policy
was added before the user's usage-limit pause. Resume from the original
firmware execution; do not bypass the ADC caller or manufacture completion
messages.

The retained diagnostic guest reached tick8891 after native startup sound
cleanup and stopped at `03C1BADC`: channel6 has no configured sample,
transaction **CE36**, transaction-start PC `03C1BAC0`. Captures are under
`artifacts/devices/alcatel-ot715/ot715-baud-probe/sound-cleanup-continuation-` with summary, low RAM
and initialized RAM files. The captured pending serial transfer has reached
its deadline but has not completed successfully.

The final integrated fresh reset independently reproduces this same stop at
8891, with27 DSP completions and the original cleanup observer token acquired
and consumed normally. Its captures are in `artifacts/devices/alcatel-ot715/ot715-cleanup-reset-probe`.
Both probe processes have been closed for the pause; there is no live guest
to resume. After implementing the next bounded model, start a fresh reset.

## Established raw evidence

- Native descriptor `03C46BE4` maps logical input8 to hardware channel6.
  Request `030842E4` contains type8 at byte+14hex and an event buffer at
  word+10hex. `03C08CEC -> 03C1B64A` queues that request.
- `03C1B6B8 -> 03C1B5AA` preserves cached CE control bits20, combines
  channel6 and sets start bit10, yielding **CE36**. The preceding captured
  transactions are **CE20, C440, C440, C684**. These do not establish a
  physical pin identity or idle polarity.
- Existing serial support already models delayed conversion, **EA** ready
  polling and an **A8** big-endian halfword result. Adding a configured
  channel must retain this lifecycle and reject other unknown channels.
- Original completion callback `03C08BCE` writes the sample as a halfword
  at event+10hex; the queued event is **1985**. `03C2024A` checks the
  request generation, collects two readings in `030842B4/B6`, adds them
  and shifts right once at `03C20278..7C`.
- The average goes to `03C209FE` with selector3. This classifier reads
  halfword factory thresholds **1163/1162**, **1161/1160**, and **1169/1168**
  through the original getter. Its inclusive intervals produce classes2,
  4 and20; unmatched input produces21. Those thresholds remain absent and
  unsupported. Class meanings and physical calibration are **UNKNOWN**.

## Candidate at the paused checkpoint

The proposed narrow input is channel6 held at **1023**, explicitly a
**PROVISIONAL virtual full-scale input**, on the OT-715 factory compatibility
path only. It is not recovered calibration and does not establish an absent
accessory, temperature, voltage or no-service state. The existing delayed
serial endpoint can supply this configured sample without changes to generic
CPU, LG W5200, native queues, scheduler or message handling.

First verify that original ADC production and consumption work in an isolated
fixture. Then run the original guest until its actual next boundary. A missing
1163 lookup must remain explicit until its exact consumer context is captured;
do not add a broad getter fallback. A later finite unmatched-classification
policy would need separate evidence and tests for these six typed thresholds.

## Incomplete test preparation

The uncommitted candidate tests were moved out of the collected suite to
ignored `artifacts/devices/alcatel-ot715/ot715-adc-channel6-tests-candidate.py` when work paused.
An external-image trial had **4 passed and2 failed**: endpoint timing and the
original two-sample/average consumer branches passed and stopped at missing
1163 as expected; direct original ADC-helper tests on Python/native backends
exhausted their instruction budgets in the isolated fixture. Their setup
remains unresolved. This is not end-to-end native ADC6 validation and must
not be reported as a passing addition or included in the release checkpoint.

No further runtime continuation, threshold implementation or ADC research
was performed after the pause request.
