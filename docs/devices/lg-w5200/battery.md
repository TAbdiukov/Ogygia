# Full local battery

The default `battery.full=true` supplies a stable, fully charged battery to the
original firmware. `--set battery.full=false` restores the previous unimplemented
ADC path for comparison. The host does not draw a battery icon or patch a gauge
variable. The firmware still averages its analog samples and updates its own
main and secondary battery indicators. Its original gauge has levels 0 through 3;
3 is the full indicator corresponding to this emulator's 100% target.

## Original device boundary

The battery is ADC channel 11. It is not one of the previously modeled indexed
register reads at `0x80280006`. Original task 9 calls `sub_55BDC(11)`, which sends
task 8 event `0x1A2F`, payload `09 0B 00 08`. The same channel is requested during
task 8 initialization with payload `08 0B 00 00`.

Task 8's `sub_49DF8` normally queues the request in one of five ADC slots at
`0x080CF4D8`, incrementing `0x08007C32`. Deferred `sub_49E80` and `sub_2FD80` would
submit a DSP transaction. Its normal completion calls `sub_49F84`, then
`sub_49BE8(sample, channel, recipient, token)`. The last function allocates and
sends the original eight-byte `0x1A30` ADC response. The missing DSP transaction
and deferred completion previously left this channel without usable readings.

The local device policy intercepts only those two evidenced requests, before
`sub_49DF8` executes its prologue, and tail-calls the original `sub_49BE8` with
the calibrated full sample. This keeps native allocation, delivery, original
return address and stack behavior. No ADC slot is allocated and left pending;
no slot counter or guest memory is patched by the policy. Registers R0 through
R3 provide the documented completion arguments; R4 through LR, CPU flags and
SPSR retain their entry values until original firmware resumes execution.

The policy checks Thumb state, the task 8 caller, native safe context, the native
message source/destination/event/length, exact supported channel and token, and
instruction fingerprints for the request, caller, completion and gauge logic.
Other requests and mismatches execute the original code. This is an explicit
host approximation of one ADC channel, not a complete ADC or DSP implementation.

## Calibration and native processing

The full sample is read from the runtime image's calibration halfword at
`0x010002F0`, after validating its ordering and ten-bit ADC range. In the supplied
image it is 509. The image's full, middle and low gauge thresholds at
`0x010002F2..0x010002F6` are 368, 338 and 302. `sub_55474` uses three counts of
hysteresis, so full requires at least 371. These sample/threshold values are
observations of the external image, not embedded firmware data.

Native task 9 consumes `0x1A30` in `sub_5570C`, averages samples in `sub_55540`,
and evaluates its original thresholds. `sub_55C20(3)` sends task 64 the original
`0x1A6C` battery status. GUI `sub_1417DC` sets its own gauge level at
`0x081391F2` and updates its registered battery resources.

The initial native 16-sample averaging window remains intact. In the isolated
source probe at the former 100 Hz host-timer setting, the full gauge state
appeared after 6,300 CPU quanta and 629 ticks (6.29 virtual seconds at that
setting), with 18 ADC responses including initialization. This preceded the
original SIM startup animation's completion in that run. The current inferred
real-time rate is `650/3` Hz; the earlier duration is not a current timing
guarantee. See [game timing](game-timing.md). The probe's last captured frame
was still the startup animation; the gauge-state observation alone is not a
claim that the probe had already displayed the idle screen.

## Validation

Run the scope, architectural preservation and original-firmware checks with an
external image:

```powershell
$env:W5200_FIRMWARE='C:\path\to\firmware.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_battery.py
```

Without `W5200_FIRMWARE`, the native integration test skips. It observes original
`0x1A30` responses and `0x1A6C` delivery, and requires the original gauge to become
full before 750 firmware ticks. Unit checks cover both evidenced requests,
disabling the model, external calibration changes, preservation of stack/flags,
and rejection of changed instructions, different messages and invalid samples.
`summary.json` and `snapshot.json` expose the target, actual calibrated sample,
native gauge level, counters and recent request provenance under `battery`.
