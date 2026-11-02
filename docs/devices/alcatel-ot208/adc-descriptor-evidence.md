# Native ADC objects, consumers and conversion defaults

This is read-only evidence from the external ALNL1 unlocked image and the
controlled continuation saved in `runs/cold-unlocked-frame-input-20261102`.
It selects no analog value and enables no conversion, result, completion or
interrupt policy. Addresses and spans are hexadecimal; field values in the
tables below are explicitly decimal unless prefixed with0x.

## Actual objects and creation

**CONFIRMED runtime:** the channel-request routine reads CON0 at `08108B66`
with descriptor R4=`1049C`, then later with R4=`104B4`. The first contains
physical channel6/logical ID10; the second channel0/ID11. Their common
callback field is `08108E65`. The first read occurs at63,471,359 instruction
admissions; the second at63,472,374. These are selection requests, not samples.

**CONFIRMED raw:** `08108AA4` creates objects at `103AC + 24*id`. It loads the
old byte at `102C6`, increments the stored counter, and uses the old ID as
the array index and return value. Thus `103AC+24*10=1049C` and
`103AC+24*11=104B4`. The native field layout and captured values are:

| Offset | Native field, corroborated by family `MeasParameter` | Object10 | Object11 |
| --- | --- | --- | --- |
| 0x00 | owner module byte | 0x26 | 0x26 |
| 0x04 | period | 2 | 2 |
| 0x08 | physical selector | 6 | 0 |
| 0x09 | logical ID | 10 | 11 |
| 0x0A | samples to average | 2 | 2 |
| 0x0B | send primitive | 1 | 1 |
| 0x0C | continuous measurement enabled | 1 | 1 |
| 0x10 | pending scheduler event pointer | transient | transient |
| 0x14 | completion callback | 0x08108E65 | 0x08108E65 |

The event-pointer field changes during ordinary scheduling and is not an
immutable object fingerprint. `interface/hwdrv/adcsche.h:81–90` in the
separately sourced family tree corroborates the field names and alignment.

The unchanged native initializer `08128924` calls the creator at `0812893E`
and `08128952`. The calls supply owner0x26, period2, average2, send1, and
channel bytes from ROM `0823BD54=6` and `0823BD50=0`. Returned IDs are stored
at `45101/45102`; the captured bytes are10/11. It then sends separate
`1EC0` requests to module0x2D. Native wrapper `0810C9A4` receives an object
ID from local parameter+4 and calls `08108A30`, installing measure callback
`08108B21` and completion callback `08108E65`, and setting continuous mode.

**CONFIRMED native task context:** the captured L1 task entry is `08128615`.
Its unchanged startup loop calls this initializer at `0812865E`, then receives
messages and explicitly handles `1EBF`. The matching file literal is
`l1\common\m11100.c`. Owner0x26 is therefore the L1 consumer in this image,
not the BMT owner0x2D or AUX owner0x2E.

The supplied original-image C supports the scheduler layout and callbacks,
but is unreliable for this initializer: its corresponding `sub_1288B4`
at lines321405–321415 collapses the body to `return 0x20000000`, omitting
the creation calls despite a write annotation for45103. Its creator
`sub_108470` also expresses the counter as increment-before-use. Actual
unlocked raw post-increment and runtime IDs control this evidence; those C
expressions are not executable specifications.

## Logical role versus physical wiring

**CONFIRMED raw:** native custom-channel getter `0811BC70` maps enum0 to
ROM byte `0823BD54=6`, enum2 to `0823BD50=0`, enum1 to channel5, enum4 to
channel4 and enum6 to channel2. Enum3 is unsupported. These are the actual
image's channel constants, not imported board defaults.

**STRONG INFERENCE:** channel6 is the firmware's battery-voltage selector;
channel0 is its battery-temperature selector. Family
[`bmt.h:352–363`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/interface/hwdrv/bmt.h#L352)
names enum0 `vbat_adc_channel` and enum2 `vbattmp_adc_channel`. Independent
native BMT startup at `0810C8F0` uses those same getter enums for its normal
battery objects. The later L1 consumers separately corroborate the roles:
ID10 enters a voltage bracket with captured thresholds3,500,000/4,000,000;
ID11 enters a piecewise voltage-to-temperature function.

**DISPROVED as a transfer to this image:** channel6 cannot be labelled USB
detection merely because the unrelated UNIRISE25/MT6225 family board's
`adc_channel.c`/generated `adc_var.c` assigns `ADC_CHR_USB=6` and `ADC_VBAT=0`.
The actual OT208 getter and creation calls use different mappings. That family
tree supports interfaces and algorithms; its board constants are not OT208
wiring evidence.

**CONFIRMED primary boundary:** MT6223 Rev2.10 section3.13, printed page135,
states that channels0–2 are external voltage-detection inputs and channels3–6
serve charger, battery voltage, battery current and internal voltage detection.
Its package table names three AUXADIN pins. It does not establish this phone's
external thermistor circuit, component values, pin routing or actual analog
level. The firmware's logical role is stronger evidence than a generic channel
guess, but the physical board circuit and live values remain **UNKNOWN**.

## Essential readback and native message path

**CONFIRMED raw:** readback routine `08108BE4` polls CON0 at `08108C3A`
until the descriptor's bit clears.
Only then does `08108C44` read `80270010 + 4*channel`: DAT6 at `80270028`
for ID10, or DAT0 at `80270010` for ID11. This is essential data flow.
Returning a cleared selector would claim sampling progress; returning a data
reset value would inject an analog input.

When continuous mode is enabled, it accumulates the raw sample into
`1055C+4*id`, increments the count at `105A4+4*id`, and schedules the next
measurement. At evaluate-count2, the native soft-float code calculates the
average, stores its double at `102D4+8*id`, converts/scales it, and stores the
integer result at `10364+4*id`. The callback runs at `08108D7A` only when a
non-null callback and continuous flag1 are present.

Completion callback `08108E64` builds a20-byte local parameter: logical ID
at+4, converted result at+8, and raw-average double at+0C/+10. It sends
message `1EBF` from BMT0x2D to the descriptor owner0x26, using SAP0x78 for
this owner. Family `adc_sche_task_complete_callback` and
`MSG_ID_BMT_ADC_MEASURE_DONE_CONF` corroborate that purpose; the native
layout, destination and literal are established by the actual image.

The L1 message path at `081286B0` distinguishes IDs via `45101/45102`:

- ID10 loads local parameter+8 and calls `081A0CC4 -> 081992BC`. The latter
  classifies the value against the native thresholds, stores a bracket at
  `45A35`, and passes the value onward to `081985D8`.
- ID11 loads+8, calls voltage-to-temperature `0822C888`, then
  `080F50D8 -> 080ED044` with that converted temperature value.

It updates flags in45103 and calls the initializer/scheduling helper again.
Thus the values are neither discarded diagnostic samples nor an established
source of a GUI-ready message. A later frame or GUI effect from these values
has not been observed here.

**Corrected preliminary entry identification:** `08108BA0` is the native
parameter-modification routine, not readback. It updates period at object+4
and evaluate-count at+A. Its caller at `081289D2/081289F6` explains the later
native changes to these fields. The essential poll/data PCs above are unchanged.

## Firmware-backed conversion defaults are not measurements

**CONFIRMED runtime/ROM equality:** `[105F0]=EB70`. The captured224-byte
block at EB70 is exactly equal to external ROM `082317C4+E0`, SHA256
`e435e10375c78e7199bdcf7a0903bb6d4ce830dcd26507b8df2d850f1fd0fc03`.
Original C `sub_1B82FC`, lines471685–471690, returns EB70; initialization
assigns that pointer at lines239913–239921. This establishes current firmware
defaults, not factory-measured calibration authenticity or a physical sample.

Raw converter `081089F0` uses the native soft-float helpers to apply a per-channel
affine conversion. Family `bmt/adcmeasure.c:321–327` corroborates
`sample_average * ADCSlope[channel] + ADCOffset[channel]`, converted to an
integer. Current fields at block+90 and+AC are respectively5524 and23286
for all seven channels. The readback then performs integer division by100 and
multiplies by a channel factor:100 for channel6,50 for channel0. The captured
factor array at+C8 is `50,100,50,250,50,50,100`; native channels5/6 use the
explicit100 branch. CPU code performs this arithmetic; the emulator does not
compile the reference C or replace it with a guessed conversion.

The temperature helper `0822C888` matches family `volt2temp` in
`bmt/adcmeasure.c:719–726`: select one of two linear branches around a voltage
threshold, then divide by1000. Current native parameter pointers are
`[4868]=4A24` and `[486C]=4A38`, with threshold823529 at4A48. These are
conversion parameters. They do not supply a temperature, thermistor reading,
sensor tolerance, actual battery level or recommended virtual input.
The40-byte runtime table at4A24 exactly matches external ROM `08272C54+28`,
SHA256 `63b735844498048d39227888be397f592deb8749d9b08f50539b3c084a3fee49`.
The20-byte voltage bracket table atD9B0 similarly matches
`0827BBE0+14` (also duplicated at0822FF94), SHA256
`bf6fa5982cf489b6fb890d209ea4c87367cbd3ae1617a34849992807efdeadc4`.

## Deliberate raw codes prepared for review (earlier checkpoint)

At the next cold-run checkpoint the model accepts native CON0 accumulation
40→41, observes the real AUXEV1 digital event at63,509,600, and then stops on
the essential CON0 poll `08108C3A` at63,631,177 admissions. The ADC has not
returned a result or cleared a selector. The user has not approved the proposed
ADC-result policy at this evidence checkpoint; its prototype remains disabled
and unwired. Existing default behavior remains diagnostic after the trigger.

For a concrete review, the following **hypothetical test codes** were executed
only in an isolated CPU fixture using the unchanged firmware conversion code
and the exact external ROM defaults above:

| Physical selector | Raw code | Native affine result | Native divide100 quotient/remainder | Factor | Converted result | Native downstream result |
| --- | --- | --- | --- | --- | --- | --- |
| 6 | 684 (0x2AC) | 3,801,702 | 38,017 /2 | 100 | 3,801,700 | Voltage bracket1, between3,500,000 and4,000,000 |
| 0 | 294 (0x126) | 1,647,342 | 16,473 /42 | 50 | 823,650 | Temperature integer25,025 |

Family `adc_adc2vol` documents its voltage result in microvolts and
`volt2temp` documents its result in milli-degrees C. Thus these deliberate
review inputs represent approximately3.802V and25.025°C **under the firmware's
default conversions**. They are not measured values, recovered ADC contents,
physical sensor calibration or a claim that the phone currently has those
conditions. If used repeatedly, treating each measurement's raw code as this
fixed explicit input is a virtual-board policy, not an observed physical signal.
Both codes fit the manufacturer's10-bit converter range; the primary feature
summary describes three external auxiliary10-bit ADC inputs.

The experiment runs the actual affine leaf `081089F0`, ARM integer division
helper `080C7730`, temperature leaf `0822C888`, and the voltage classifier
prefix only through `081992DC`, before downstream radio calls. All accesses
stay in isolated ordinary ROM/RAM; there is no ADC MMIO callback or data-owner
write. It verifies the numeric conversion and bracket, not the full scheduler,
ADC completion, sample averaging callback or later native message delivery.

External metadata report `research/adc-native-defaults/virtual-review-codes.json`
has SHA256 `6beec3f67896508fb7c5dcaca62a74828b58e4487c42906a10bf77eafbc64f75`.
`tests/test_ot208_adc_native_conversion.py` reproduces the four checks using
only the externally supplied image; all four pass. It loads ROM defaults into
explicit isolated fixture addresses rather than requiring a runtime capture.
Absent the external image, these checks skip; no sample policy is enabled by
running them.

## Approved cold-run results, distinct from the isolated prediction

**CONFIRMED runtime:** after separate user approval, the fresh run saved in
`runs/cold-unlocked-virtual-battery-20261102` supplies the explicit684/294
virtual inputs only through its guarded ADC policy. At the next DMA-status
stop,69,920,761 admissions, its ADC diagnostics report three real native
request epochs, three matching AUXEV1 events, three virtual completions and
six sample reads.
The native read PC is `08108C44`. These remain virtual inputs and virtual
completion semantics, not physical measurements or a recovered SAR algorithm.

The captured ordinary RAM now contains actual CPU-generated results:

| RAM field | Value at this cold checkpoint |
| --- | --- |
| `10324`, average double for ID10 | 684.0 |
| `1032C`, average double for ID11 | 294.0 |
| `1038C`, converted result for ID10 | 3,801,700 |
| `10390`, converted result for ID11 | 823,650 |
| `10584/10588`, per-ID raw sums | 0 /0 after evaluation |
| `105CC/105D0`, per-ID sample counts | 0 /0 after evaluation |
| `45A35`, L1 voltage bracket | 1 |
| `45A36`, L1 temperature bracket | 1 |
| `45103`, L1 ADC handling flags | 0x11 |

The earlier no-result capture at63,472,374 admissions had averages0.0/0.0,
converted results-1/-1, brackets0/0 and flags0. The new results therefore
establish execution of the actual averaging/conversion path, beyond the
earlier isolated leaf prediction. The captured descriptors still use the
original channels/IDs/callbacks but now have period43,217 and evaluate-count1;
those fields were changed by native `08108BA0`. They are no longer the initial
period2/evaluate2 values listed above.

**CONFIRMED retained native message state:** heap ILM at `20E54` has source
0x2D, destination0x26, SAP0x78, message1EBF and local-parameter pointer11664.
That20-byte parameter retains ID11, converted result823650 and raw-average
double294.0. A matching1EBF header also remains at `400071A0`, inside the
validated L1 task stack `[40006DE0,400071D8)`; that stack copy has no remaining
local-parameter pointer. These retained bytes are historical state, not a
claim that the message remains queued.

**STRONG INFERENCE from the matching native code and changed RAM:** the
completion callback formed the1EBF message and L1 processed its result path.
The two bracket values and flags match the identified L1 handler. The existing
trace contains task dispatches and the separate MMI queue observer, but no
per-1EBF send/receive return or payload-correlated TCB pair. Accordingly this
does not add a formal native FIFO-exchange milestone for this ADC message.
The temperature scalar25025 is not separately retained or logged here;
temperature bracket1 is directly observed, consistent with the unchanged
converter and captured823650 input. Its native thresholds are0/50000.

At this checkpoint the low-RAM artifact SHA256 is
`443c728e0f3f9328a76a918cab206da7de580b3ef99356611688bcc2251e1a24`;
diagnostic JSON SHA256 is
`521f51f2e5556e19fab5357bac0db794da35108be9b90896a352a85c5cc23728`.
The directory is a live external capture destination and may later be
overwritten; the hashes identify this inspected checkpoint. No instrumentation,
input, guest-memory patch or source-model change was added for this audit.
The rendered image is still the first startup frame; this evidence adds no
Home Screen or host-key UI transition claim.

## Identity and limits

All raw spans below come from the external composed unlocked image SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Required literal pools are included in these bounded fingerprints.

| Span | SHA256 |
| --- | --- |
| `08108AA4+7C` creator | `0ddba6c407b3d570d0c065b2d623faed77db0da01cf192b7b98bacb69958df9c` |
| `08128924+F0` L1 creator/caller | `9ec9afac78214cffc9521b6cd5b679923446237e017611b1d84a80cf9c42e10b` |
| `0811BC70+68` custom selector | `6fa93554217bc8fb15eeba8dc68df8a49c11525cccb9271b1c5ffc11faefaa4f` |
| `08108BE4+1B8` readback | `08ab777bc31c1a417b8acd4861ce51d8b42679c97cd81d62dce7ade52b44d9ba` |
| `08108E64+F0` completion callback | `49b554bfd44abb65611994fead44d903150f95041239d5739cd773a1e2e722c1` |
| `081089F0+3C` affine converter | `824371be76f37b12271262f513a99528bf2696783f9107bd0adfde81d89951f7` |
| `08128614+150` native L1 task/message loop | `8f4ffd965725495290db3eee77f2204beab75f0ca8cce91267611ca006277cd6` |
| `0822C888+40` temperature converter | `e7086c8b15a623a1dfd34b35e65f7ef71ea7f0acfd32b9eca798b534b7ef00e5` |
| `081992BC+50` voltage classifier and literals | `f0868c1e47d1b7c5060a07c9f78225303f35872ea8648581185c85b8c597994c` |

The ADC's [documented control boundary](auxadc-evidence.md) and existing TDMA
event chronology remain separate from analog results. No output model, result
selection, machine change or commit is made by this evidence note.
