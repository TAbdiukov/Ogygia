# OT-715 calibrated virtual battery

On 2026-10-07 the compatibility board changed to
`native-calibrated-virtual-battery-v4`. It supplies explicit virtual calibration
data and an ADC input of 800. The firmware's checksum, ADC filtering, gauge,
voltage classification, presence report, percentage stores, notifications and
power decisions execute normally. The battery adapter only observes these
reports; it substitutes no register, message, status or validity byte.
These values are emulator policy, not recovered handset measurements. Strict
mode without factory-resource fallback retains the supplied erased tail.

The complete 5720-byte virtual directory occupies `03FFE014..03FFF66B` inside
the protected final 8 KiB ARRAY view. Its 20-byte header contains AA55, the exact
payload length and the complemented 16-bit byte sum. Original `03C1C390`
validates this data and its own `03C1C3B2` store sets `030808E7=1`.
Both native NOR views use the same immutable overlay; external firmware,
physical NOR bytes and persisted NOR deltas remain unchanged. Unknown semantic
field reads still trap; the bounded original checksum scan may read the opaque
116C bytes only as integrity data. See [factory layout](ot715-factory-resources.md).

The newly reached 111E field is one byte 25, matched to the existing 111F filter
coefficient. Original `03C0812C -> 03C0813A -> 03C08048` consumes it as a
percentage weight: `(old*(100-coefficient)+sample*coefficient)/100`, with a
separate first-sample branch. Its virtual bound is 0..100 and its getter remains
restricted to that original consumer. The coefficient is not a measured
hardware time constant.

Native `03C080AE` classifies equality with the 1151 upper threshold as status 1.
The former virtual 1151=4200mV coincided with the full 4200 mV gauge endpoint and
ADC 800. With valid calibration that inconsistency caused the original startup
component `03D42C0A..12` to select power reason 0042. The virtual upper margin
is now 4350 mV, matching the existing high-threshold scale; gauge 4200 mV,
lower 3300 mV and intermediate 3500 mV remain unchanged. No timer or power warning
is bypassed. This margin is virtual policy, not an electrical safety limit.

The first unchanged-source production no-SIM capture completes through 12008
compatibility ticks without a native fatal or failure, with native validity 1,
percentage 100 and voltage status 0. Its Home C request is canceled before DATA,
so this is battery/startup evidence, not a successful C-cue claim. The ignored
report is `c-button-drum-20261007/native/calibrated-tail-production-no-sim-v1/report.json`.
Final route and package results are recorded separately in the current
[C-key evidence](ot715-c-key-sound.md) and [shutdown evidence](ot715-shutdown.md).

The corrected `scripts/validate_ot715_battery_key.py` passes a fresh native Home
run with five samples over four modeled seconds:100%, flags42, fault0,
validity1, analog7, voltage status0, indicator3 and UI timer mode0. The LCD battery
icon remains unchanged. Ordinary/held hash contacts complete through the native
display timer and a complete archive continues after loading. The unchanged
source report is
`c-button-drum-20261007/final-c-home/native/public-battery-hash-calibrated-final/report.json`.
Run with an external image, a new output directory and a bounded timeout:

```powershell
.venv/Scripts/python.exe scripts/validate_ot715_battery_key.py '<external OT715 raw image>' --output artifacts/devices/alcatel-ot715/native-battery-hash --timeout 900
```

The current fresh native Home service record reports percentage100, flags
`0x42`, fault0, validity1, analog state7 and voltage status0, with UI indicator3
and timer mode0. The 2026-10-07 public battery/key validator initially rejected
this observation before testing any contacts because its expectation still used
the superseded stub flags `0x0A`. That failed invocation is retained at
`c-button-drum-20261007/final-c-home/native/public-battery-hash-final/report.json`;
it is an observation of the Home state, not a passed key regression.

These flags follow the original instructions. `C0779A` maps state7 to presence4.
`D42B76..84` clears bits08/04 and sets02; the presence4 branch adds neither08 nor04.
With valid calibration, `C0773A` reads the zero1107 byte for native battery type1.
Its bit7 summary is0, and the native bit6 calculation leaves mode cache
`0307FFA8=1`, producing summary `[0,0,0,3,1]`. `D42622..30` consequently clears
mask70 and adds40. The voltage report0 takes none of the status1/2/3 branches;
`D42C40..4E` clears bits01/80, preserving `0x42`. The saved native RAM confirms
these inputs and service component `030D8080` contains flags42/fault0.
For this fixed Home/profile regression, exact flags42 is the supported expectation;
a mask would admit different presence or summary branches. This code-level meaning
does not establish physical charging or connector semantics. Service flags42
and power reason0042 are separate fields; their equal numeric value does not
link their meanings.

Focused affected selections cover 381 current cases with 381 passing and zero
skips after fixture corrections. This is the deduplicated result of the selected
factory/analog/RF/battery/flash groups and final reruns, not a full repository
suite or a single 381-case invocation. Tests execute the original checksum and
validity store, percentage/status arithmetic, both protected NOR views,
QUERY/AUTOSELECT/busy responses, native5517 failure handling, and save/reset
continuation. Jointly forged saved overlays/caches reject without changing
the live phone. The ignored exact case/result ledger is
`c-button-drum-20261007/analysis/calibrated-final-validation.json`; it records
Python 3.14.7, the external firmware hash and retained earlier fixture failures.

| Category | Evidence / declared assumption | Scope |
| --- | --- | --- |
| `firmware_observation` | Original C1C390 reads magic AA55, payload length and complemented 16-bit byte sum; C1C3B2 owns validity | Original integrity ABI; no physical calibration recovered |
| `firmware_observation` | ROM index offsets 97..98 give 111E one byte; C0813A passes it to original C08048 weighted math | Exact extent and consumer, not a hardware time constant |
| `model_fit` (virtual board policy) |111E = 25 matches existing 111F = 25; coefficient bounded 0..100 | Explicit approximate ADC filter data |
| `firmware_observation` | Original C080AE treats equality with upper 1151 as status 1; startup D42C12 selects reason 42 | Original comparison and power decision |
| `model_fit` (virtual board policy) |1151=4350mV exceeds the unchanged full 4200 mV gauge/ADC 800 input | Coherent virtual margin, not an electrical measurement |
| `firmware_observation` | Native presence4, summary `[0,0,0,3,1]` and voltage status0 produce service flags42; current Home RAM confirms them | Exact native service branches, not physical charging semantics |

This profile is independent of the `hardware_field_recording` acoustic source
`ot715-c-drum-field-001`. No battery, RF or electrical quantity is inferred
from that recording. The broader inherited saved-code proof caches are outside
this repair's claim; current validation specifically derives the new overlay,
ROM indices and typed fields from the immutable image and board policy.

## Historical V1–V3 investigation (superseded)

The remaining observations describe older report-substitution policies and
their recorded captures. Their invalid calibration, source-register replacement
and5517-to5505 notification adaptation are no longer active. Historical test
and package counts below do not validate V4.

## Original input and reporting paths

The existing virtual anchors1100/1101 are800/600. The final115F gauge point
represents4200mV and converts through original `03C077C4` to exactly800 ADC
counts. Original `03C07274` inverses800 to1364 normalized units. Original
`03C07FB2` clamps this endpoint to100 percent through `03C0803E..46`; all
four synthetic type rows retain the same curve and1154 percentage endpoint.
Channel0 now supplies800 through the serial device. Original ADC start,
elapsed conversion, status polling, result read and IRQ behavior remain active.
Battery ID channel2 and the separate channel6 policy are unchanged.

Voltage alone cannot establish a reported percentage. Original `03C08178`
checks factory validity through `03C1C3BA`; the supplied erased factory header
leaves validity `030808E7` zero, gauge cache `0307FF9F` equalFF and status
`0307FF9E` equal4. Native validator `03C1C390` checksAA55, a length and a
complemented16-bit byte-sum checksum. Neither that header, its validation,
the cache nor the state machine is made valid by the battery provider.

Presence is a separate original report. `03C0779A` reads analog state
`0307FF9B`: states0..6 report classification1, state9 reports3, and other
states report4. `03D42B5E` initially clears component flags8/4 and sets
flag2, then calls this getter at `03D42B8C` with output=SP+4. Classification1
retains flag2 and sets flag8; classification3 clears flag2 and mode70,
sets component+0x11=1 and component+0x14 flag2. The error/disabled analog
path `03C07D88` sets state9. A passive native boot proved the original
classification3 cleared flags2 to0 before the percentage report; the later
shared query84 therefore reported0 while query82 reported100.

The explicit connected-battery policy substitutes source registerR1 with1
at the unchanged `03C077B0` store, only for LR `03D42B91` and the original
typed initialization context. The original store, return and component
branches execute, producing flags0A. It keeps global analog state9,
calibration validity0, voltage status4 and cached percentageFF unchanged.
Flag0 remains clear; immediately after this native initialization, flags0A
would give the original AT consumer status0. Under V2 a later native failure
cleared flag2 before UI initialization; the V3 notification boundary below
addresses its now-proved cause. Flag8's physical meaning is unresolved;
it is produced by the original classification1 branch, not independently
set or advertised as recovered charger behavior. This is an explicit virtual
presence report, not permission to start or complete analog hardware early.

Original report-enable code `03D42BCE` calls summary `03D42600`, then its
sole direct battery getter call at `03D42BFC -> 03C077B4` copies the cached
percentage into the native component record at+0xC. The getter consists of
a literal load, byte load, byte store and return. `VirtualBattery` substitutes
only source registerR1 immediately before the unchanged `03C077B8` byte
store for this exact caller (LR `03D42C01`). Its result comes from the
immutable1154 last percentage byte after verifying the selected initialized
native curve's last ADC point equals the configured800 input. Original store,
return, component handling and display rendering execute. No screen pixels,
UI flags, global calibration validity, analog cache, charging/RF state or
hardware completion are written by this adapter.

The component identity and state come from the original constructor and
enable path. `03D42490` calls `03D0D400` with type6, which writes type6 at+4
and initial state0 at+5; `03D424AC` then writes method table `03D4F86C`.
The report-enable caller accepts entry states0 or5, then calls `03D42540`
with R1=1 at `03D42BEA`. That routine selects state2 at `03D4254A` and
calls `03D0D452`; its `03D0D478` records the prior state at+6 and
`03D0D47A` writes state2 at+5. The caller then writes enabled1 at+0xD
before summary and percentage consumption. The reporting guard requires
this resulting state2, method table and type6. Requiring the caller's entry
state at the later getter was an adapter error exposed by the first native
boot and corrected from these original instructions.

The original uncalibrated summary remains[0,0,0,3,3]. Its native consumer
clears indicator mode bits70 for the last3; the separate status getter still
returns the original4. A native windowed run of the historical
`full-native-report-v1` percentage-only policy proves that a full
percentage alone does not stop the indicator flashing: two modeled seconds
after Home, its glyph goes visible/absent/visible while the shared percentage
remains100. The changed image bounds are exactly(0,138)-(17,149); the first
and last Home images are identical. The validity byte remains0 and the cache
FF/status4 throughout. Those correlations do not establish the renderer's
exact predicate or justify changing a charging status. In particular, status2
would clear a component flag, but the original full800 classifier yields1;
choosing2 merely to stop the blink would contradict that native path.
The subsequent fresh native windowed run of
`connected-full-native-report-v2` also retains this flashing. Its bounded
post-Home observation reached3467 additional compatibility ticks (two
modeled seconds). Original Home frames12/13/14 are visible/absent/visible
at8.172115/9.058269/10.137115 modeled guest seconds; the changed image
bounds remain exactly(0,138)-(17,149), with identical first/last images.
The shared native output stays100, the percentage provider reports once,
and cacheFF/status4/validity0 remain unchanged. The connected report also
executes once. This capture completed native boot with source unchanged;
its observer/termination overhead makes it an artwork diagnostic, not a
performance benchmark. Evidence is the ignored
`connected-window-battery-clock-artwork/passive-frames/timeline.json` and
unaltered PNGs. That artwork capture alone does not identify the fault producer;
the subsequent native-query probe below establishes the blink mode and consumer.
The visible glyph has an empty outline: its interior matches the status-bar
background and the region is identical to the V1 visible glyph. The connected/full
V2 policy supplies the shared service input; these historical captures do not
establish a steady icon or a reduction in flashing/firmware overhead.

The subsequent bounded native-query probe closes the percentage/cache question.
At tick1888 the original report stores100 with component flags0A. By1936,
native flags become08, query88 state becomes2 and component+0x11 becomes1.
UI initialization actually receives flags08/state2 at2136/2137, then calls
`03DD7EEA(4)`. Query82 returns100 at2210; the original bucket mapper selects
full indicator3. The original timer worker replaces it withFF at4528, then
alternatesFF/0. This proves percentage delivery and the separate native blink
lifecycle; there is no delayed UI query or missing percentage-cache update.

The raw UI initializer `03DAD416` consumes flags query84 at `03DAD456`
and state query88 at `03DAD462`. `03DAD468..76` arms `03DD7EEA(4)`
only when connected bit1 is clear and state88 equals2. That routine stores
mode4 at `030AABAE` and starts the original timer. `03DD7F30..96`
consumes percentage query82 and selects the threshold bucket at `030E25F1`;
the separate mode4 callback `03DD7FBA` toggles it0/FF. Thus V2's full
percentage reached the native bucket but was subsequently replaced by the
fault-driven indicator lifecycle.

A bounded upstream review confirmed that the report-enable status4 suffix at
`03D42BCE` does not clear the connected flag. A separate analog threshold-failure
path `03C090EA -> 03C09124/26` queues command17 at `030008D0` and calls
`03C38C24` at `03C0912C`. The original request builder creates internal header
FFFE/message1382, not5517. Raw `03C374E0` does not consume the event-enum argument
suggested by its decompiler prototype. The only literal158D at `03C7B6F8` belongs
to an AT/object descriptor table; it is not proof of a producer. `03D0F078` forwards
5517 but does not establish its original cause. That review left the caller/enqueue
unresolved. The subsequent direct producer capture below closes that boundary:
5517 comes from the separate missing-calibration error, not command17/1382.

That later field transition uniquely matches the original event5517 path:
`03D42850` dispatches to `03D42954`, which sets component+0x11 at42956 and
calls `03D426E4` at4295A. The latter clears flag2 at426EE, sets query88's
bit1 at426F8 and publishes notification80/value1 at42716. Its event delivery
and upstream producer were not directly observed in this V2 UI probe, so its
attribution to5517 was initially an inference. The later direct capture proves
that delivery and producer without changing UI cache/pixels/timer or fabricating
valid factory calibration.
The original report-enable suffix's status4 branch preserves flag2, so replacing
that getter with status1 would not explain or fix this later transition.
Evidence is `connected-native-battery-ui-probe/passive-frames/native-battery-ui-timeline.json`;
53 records are retained without truncation, with unchanged source/native boot
and two modeled seconds after Home. This diagnostic is not a throughput trial.

## V3: proved missing-calibration notification boundary

Original analog activation starts at `03C0897C`. It calls the factory-validity
getter at `03C089D2 -> 03C1C3BA`; that getter returns1 only when `030808E7`
is1. The supplied erased factory data leaves it0. `03C089D6/03C089D8`
therefore branches to `03C08A2C`, which selects error1, and `03C08A2E`
calls `03C07D88(1)`. The raw function boundary and arguments are authoritative;
the C export omits this activation function and hides later notification arguments.

The error routine still executes. It sets analog state9, records error1,
performs its original error/shutdown bookkeeping and emits5506 first. At
`03C07E08..10` it then synthesizes5517 (`158D`) and loads subscriber51
from `0307FF76`. Original `03C06F1C` allocates the16-byte request;
`03C06F42` stores5517 at+0xC and `03C38B54` publishes it. The observed
packet has headerFFFF/source51. Native dispatch through `03D0F078`
reaches battery handler `03D42850`; its original load at `03D42856`
reads that event. Under V2, `03D42954 -> 03D426E4` then sets the fault
latch, clears connected flag2 and sets the state consumed by UI query88.
This producer, unchanged packet and delivery were directly captured; status4
and ADC voltage are not this fault's producer.

V3 records a one-use authorization at `03C07E10` only for error1, the original
activation return `03C08A33`, invalid factory byte0, original error state and
subscriber51. Original emitter-enable `0307FFB5` must also be1: otherwise
`03C06F24..28` returns without allocating/publishing, so V3 records no token
for a nonexistent packet. The authorization retains the producer's stack.
If allocation yields and another task publishes from another stack, that
publisher executes unchanged and cannot consume the pending authorization.
At `03C06F42` it associates that authorization with the original
RAM packet after checking both native return frames, size and header. Neither
its event field nor its queue publication is rewritten. After the original
load has committed, `03D42858` substitutes only CPU registerR1 with5505
for this authorized packet and the exact original typed battery consumer.
The unchanged dispatcher selects `03D42882/03D428A8..B2`: set8/2,
clear80 and publish notification85. The packet remains5517 for its ordinary
native ownership/lifetime. The authorization is consumed once.

5505 is an original operational/connected report, independently emitted after
successful native analog initialization. For example `03C09C44` selects
state1, reads hardware status through `03C06C64`, compares it with the expected
42, and reaches `03C09C74/76 -> 03C06F50(5505)`. State2 and state6
initialization also emit it. This supports the report's native consumer
semantics; it does not assert that the emulator's invalid physical analog
calibration has become valid. V3 is explicit virtual battery service policy,
not an early hardware start or a general analog-success substitute.

The exact consumer also requires original Thumb/SVC code and LR `03D0F1F9`,
type6/method table `03D4F86C`, the report-enabled state2 record used by the
earlier percentage store, percentage100/enabled1 and exactly one presence and
percentage report. Its fault latch and query88 state must still be0. Flags
must contain connected2 and may contain the original8/80 transitions from
queued5506. The original5517 packet, source51, size16 and message flags80
must match. Changed supported contexts trap. Unproved callers, producers,
packets and other error reasons retain the native fault branch; an already
faulted component is not rehabilitated.

Analog state9, cacheFF/status4, factory validity0, original error bookkeeping,
ADC completion/interrupts and other subscribers remain native. V3 does not
make charging, RF or recovered calibration claims; flag8's physical meaning
remains unknown. No renderer, UI cache, pixels or blink timer is patched.

The ignored fresh `battery-hash-20261006/producer-v3b/` diagnostic reaches
2500 compatibility ticks without a trap. Its native-query timeline observes
flags0A at1121, query88 state0 at1122, and percentage100/full indicator3
with blink mode0 at1150, retained through its bounded endpoint. This is early
producer/consumer evidence, not a completed Home/post-Home artwork check or a
startup/performance measurement. Final native/full-suite/package results were
pending at this early probe. The later reviewed Home check below provides
bounded display/input evidence; the final-source battery/key rerun now passes
as recorded below. The historical V1/V2 results below are not V3 validation.

## Original AT battery consumer

The firmware's `+CBC` path consumes the same battery service record. The
unchanged formatter strings are at `03C506D0` (supported ranges) and
`03C506E8` (status and percentage). Parsed command code68 dispatches to
`03C5066E`; its supported modes2/3 select the read handler `03C50568`
and range-report handler `03C50544`. AT object initialization selects
component service6 through `03C4E068..70 -> 03C587D8` into object+0x7C.
The parser copies its decoded command/mode into the request at+866/+868
through `03C4D1E8`; recovering the RAM trie initialization is separate
from the directly proved battery handler and consumer path.

The read handler queues three requests through `03C5A2C8/03C5A28A`,
waiting for each reply before issuing the next:84 for component flags,
85 for full scale, then82 for percentage. Original component query handler
`03D42974` returns record+0x12 for84 at `03D429B4`, constant100 for85
at `03D429B0`, and record+0xC for82 at `03D429A8`. It constructs a reply
with the original command at+20, success status0 at+19 and result at+24,
then publishes through `03D429CE -> 03D0A90A`.

The AT consumer caches these replies at object+0x62/+0x61/+0x60.
`03C5061C..2E` derives the reported status from the original flag bits;
`03C50630..44` computes100 times the cached percentage divided by full
scale and formats the result. It issues no ADC start and invokes no fresh
gauge conversion. The initial `03C077B8` store therefore supplies a shared
battery service percentage consumed by both component/UI handling and the
native AT query. The adapter does not intercept the query, its status,
its reply or its formatted output. No AT console is exposed by this change.

Later original battery-level events can update that shared record through
`03D425B4`; when reporting is enabled and the value changes, this routine
publishes notification81 through `03D425F8 -> 03D0AF14`. Those native
updates and their validity requirements remain active.

## Bounds and persistence

The provider requires the exact supported external image, active factory
fallback, original getter/caller/summary instructions and literals, unchanged
owned analog anchors/percentage/curve, original initialized168-byte threshold
cache and a type0..3. Its supported call also requires Thumb/SVC, exact LR,
an aligned bounded RAM record and word-aligned stack, output=record+0xC, R5=1, the original
component method table/type6, enabled1 and produced state2, and the unmodified
cached byte inR1. Constructor, enable routine, state setter and their relevant
literals also retain exact original provenance. A changed
supported context stops before the store. Other callers execute the original
getter without a virtual success substitution.

The presence guard also requires original getter/initializer/power-summary
code and literals, type6/method-table identity and constructor state0,
R5/R6/R7=0/4/2, output=SP+4, a bounded aligned RAM stack, prepared flags2,
native source classification3, analog state9 and calibration validity0.
Owned curves/anchors and the full ADC input are checked at this earlier
boundary. If the converted guest cache is already initialized it is checked;
its later initialization is not a prerequisite for an earlier presence report.
Changed supported contexts fail before the store; other callers keep the
original classification.

Archive configuration records `connected-full-native-report-v3`, input800
and `connected_classification=1`, so older
battery-policy archives reject before clone construction. The provider's
presence, percentage and calibration-report counters, CPU context, pending
producer authorization and packet associations serialize. All five runtime
hooks rebuild for the clone. A save between producer capture, original packet
store/publication and consumption retains the one-use association; loading
does not emit another packet or grant a second authorization.
A conversion in flight retains its captured sample, deadline, masking and
pending state. Loading or resetting does not synthesize a conversion, change
its result or alter independently stored user NOR. Strict archives have no
provider policy or object.

Focused validation is in `tests/test_ot715_virtual_battery.py` and
`tests/test_ot715_battery_notifications.py`, plus original gauge/conversion
and ADC channel tests. These tests require external firmware
and skip when it is absent. The earlier selected batch verified94 checks with
zero skips across two runs after correcting a fixture instruction budget;
it covered29 initial battery cases and65 existing ADC/gauge/state checks.
After the native boot exposed the incorrect entry-state guard, all 42 expanded
battery cases passed in27.46s with zero skips. The final44-case battery suite
passed in11.19s with zero skips after replacing the captured RAM fixture with
an original-constructor fixture and adding the two shared query consumers.
These tests execute the original
constructor and complete report-enable caller from both entry states0 and5
for all four gauge rows. Only the isolated RTOS event publication has a
fixture stand-in; the original state transition, summary, getter, store,
status handling and return execute. A constructor-derived component at the
observed native address `030D8080`, including produced state2 and enabled1,
also reaches the original store and changes only its percentage byte to100;
the fixture contains no captured RAM block. Negative cases
cover wrong component identity, unproduced states and changed producer code.
Archive cases preserve factory/cache state, an ADC conversion's deadline and
masking, and a clean pre-store clone bound to its own hook. The earlier query cases
execute the original82/85 battery query and its reply construction;
only isolated RTOS publication has a checked fixture stand-in. The AT
formatter/parser findings above are static evidence, not an executed host
AT session. These focused tests do not establish a measured reduction in
UI flashing or startup
overhead. Final native phone/game/persistence validation and package builds
are recorded separately for the final source.

The historical V2 connected/full suite passed 67 checks with zero skips in17.77s.
It executes original `03D42B5E` presence initialization, `03D42BCE` reporting
and82/84/85 query construction, yielding100/flags0A/100 with no charging
bit0. The isolated system command queue and RTOS publication have checked
fixtures; the presence getter/store/component branches execute unchanged.
Additional negative cases reject modified presence instructions/literals,
caller/constructor, component identity/state, stack/output, prepared flags,
classification, analog state/validity, curve/cache and ADC input. A different
presence caller receives original3. Clean archives immediately before either
original store rebuild both clone-owned hooks; in-flight ADC/reset cases
retain their lifecycle and counters. These are component proofs, not a
measurement of the connected policy's blink behavior or startup overhead.

The V3 notification tests exercise the original emitter, packet store/publish
and battery dispatcher, with isolated allocation/RTOS publication fixtures.
They assert unchanged5517 packet bytes, native5505 notification85 and full
service state, including the possible queued5506 flag transitions. Other
reason/caller cases take the original fault path. Mutated packet, source,
size, fault latch/state, percentage, identity, enable, flags, validity, code
or input must fail rather than repair another error. Archive checks save before
the emitter call, packet store and consumer load, preserve the original packet,
CPU/IRQ and native fault state, and verify clone-owned hooks consume once; a
second consumption takes the native fault path. Disabled emitters leave no
stale token, and another publisher's stack does not acquire its authorization.

The final source targeted selection passed **906 tests, 0 skipped, 0 failed** in
356.39s. It includes battery notifications/archives, display130C/resources/state,
factory/serial/analog/ADC, keypad/timer/IRQ and audio coverage. It is not the
complete repository suite. Ignored evidence is
`artifacts/shared/battery-hash-publication-20261006/focused-suite.json` and
`focused-suite/result.json`; each records unchanged before/after source.
The runner's source/resources/scripts fingerprint is
`2f3adb02f07894e095a2cedde496af5180a7115fb9cee8d359c55b3df21c33f2`.
The separate pytest metadata inventory's fingerprint is
`8b270ad83064d9e74cd2d5d143f7ab2474dd8b2d1a8dda4ad24a9683946b4090`;
these are different documented inventories, not contradictory source identities.

## Native Home and physical-key validation

`scripts/validate_ot715_battery_key.py` begins at the original reset vector with
fresh isolated phone storage. It requires the original committed Home return,
view and later LCD writes. It verifies percentage100, flags0A, fault state0,
indicator3 and blink mode0 with factory validity0/analog state9, then checks the
actual `lcd_gram` source and100x150 image dimensions. The battery crop
(0,138)-(17,150) must remain byte-identical at Home and at each one-second sample
through four modeled seconds. This checks those sampled frames; it does not
claim continuous observation or a startup/firmware-overhead speedup.

The reviewed run in ignored `battery-hash-20261006/native-final-reviewed/`
passed these checks and retained108 original130C loads/timer requests with no
active resource lookup left. It also consumed original physical press/release
events for normal and held `#`, carousel and dial-entry/return contacts. A saved
native checkpoint reconstructed the battery/display owners and continued20
quanta with the full service state. This reviewed run preceded only the final
disabled-emitter guard. The final-source fresh rerun below also passes. The input path
and provisional timer byte are detailed in
[display130C evidence](ot715-display-timer-resource.md).

From the repository root, use the supported external image and a new output
directory:

```powershell
.\.venv\Scripts\python.exe -O -X utf8 scripts/validate_ot715_battery_key.py C:\firmware\ot715.dat --output artifacts/devices/alcatel-ot715/battery-key-check --timeout 600
```

The final-source fresh run in
`battery-hash-20261006/native-final-published/report.json` passes the same
Home/LCD, physical/held-key and archive-continuation checks. Its source
fingerprint is the same `2f3adb02...` as the906-case runner above, with native
helper `120d6b81cfc0dc2db9093110058993d484b5561b0986e30becfa281770539889`.
All five Home samples retain100/flags0A/state0/bucket3/mode0; the100x150 LCD
crop remains identical through four modeled seconds. It again completes108
native130C loads/timer requests without an active owned lookup. Each virtual
report executes once, and no producer/message authorization remains pending.
The restored native checkpoint continues20 quanta with the same full service
state and clone-owned battery/display hooks.

This instrumented diagnostic reaches visible Home at5.501538 modeled guest
seconds and42.832 host seconds. It retains the canonical startup WAV
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`,
eight DATA packets and one native ACK/STOP/RELEASE/cleanup. Capture and observer
costs, and host variability, exclude a speedup claim.

Final-source `native-milestones-final/summary.json` also passes native Killer
Expo controls/archive and English settings persistence. Game input uses the
original physical6/4/2/8/5 contacts; persistence commits native622B=01 and
6205=04 writes through NOR, then checks a separate process beginning at
PC/time0 with only saved NOR deltas. The summary records unchanged source,
firmware and configuration. Diagnostic game/write/read phases take
94.55/64.74/54.24 host seconds; these are correctness runs, not quiet startup
benchmarks.

Debug and Release are rebuilt and installed at their usual locations. Source,
staged and installed runtime self-tests pass. Four uninterrupted fresh-reset
OT package checks (SIM/no-SIM in both builds) finish at their expected bounded
budgets, with one presence, percentage and calibration-report adaptation each,
no pending report ownership, and the canonical startup WAV with native
STOP/RELEASE/cleanup. The no-SIM capture shows the original SIM-warning screen;
its status-bar palette differs from SIM Home. Four LG package checks also pass
for display, physical keys, audio and original AT routes. These bounded package
checks supplement the complete native Home/key/game/persistence runs above.

The 2026-10-08 full regression exposed two obsolete ROM-preservation assertions
in the native DSP-boot and delayed-mailbox timer tests. Both also fail on the
pre-ringtone-change commit `b4f3bdb`, after every functional assertion passes:
the first difference at `03FFE008` belongs to this existing virtual factory
overlay. The tests now use the established `assert_virtual_nor_views` helper,
which verifies the full guest image against the physical image plus its exact
declared overlay, both NOR views, immutable physical ranges and the unchanged
external file. Neither region is omitted. The original 3000/6000 emulated
budgets and native completion/callback checks are retained; the corrected two
cases passed in 116.90 seconds. No emulator scheduling or factory data changed.

The enabled-overlay real-boot scheduler test had the same obsolete assertion
and also reproduces at `b4f3bdb` after its native task assertions pass. Its
isolated fixtures with factory fallback disabled still require raw-image
equality. Only the real-boot case now uses the full virtual-view check, retains
strict physical-NOR equality and its original 10000-quanta/1000-instruction
budget; the corrected case passed in 23.16 seconds.
