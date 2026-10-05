# OT-715 full virtual battery

The default OT compatibility board supplies a connected, full virtual battery,
as requested by the user. This is explicit emulator input/reporting policy,
not recovered handset calibration. Strict mode without factory-resource
fallback retains the original unsupported input/reporting boundaries.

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
would give the original AT consumer status0. A later native failure clears
flag2 before UI initialization, so this is not a claim of a sustained connected
status. Flag8's physical meaning is unresolved;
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
policy supplies the shared service input; it does not
establish a steady icon or a reduction in flashing/firmware overhead.

The subsequent bounded native-query probe closes the percentage/cache question.
At tick1888 the original report stores100 with component flags0A. By1936,
native flags become08, query88 state becomes2 and component+0x11 becomes1.
UI initialization actually receives flags08/state2 at2136/2137, then calls
`03DD7EEA(4)`. Query82 returns100 at2210; the original bucket mapper selects
full indicator3. The original timer worker replaces it withFF at4528, then
alternatesFF/0. This proves percentage delivery and the separate native blink
lifecycle; there is no delayed UI query or missing percentage-cache update.

A bounded upstream review confirms that the report-enable status4 suffix at
`03D42BCE` does not clear the connected flag. A separate analog threshold-failure
path `03C090EA -> 03C09124/26` queues command17 at `030008D0` and calls
`03C38C24` at `03C0912C`. The original request builder creates internal header
FFFE/message1382, not5517. Raw `03C374E0` does not consume the event-enum argument
suggested by its decompiler prototype. The only literal158D at `03C7B6F8` belongs
to an AT/object descriptor table; it is not proof of a producer. `03D0F078` forwards
5517 but does not establish its original cause. The exact missing boundary is
the native caller/enqueue that creates5517 and its input/prerequisite or the
1382/command17 notification translation. These partial paths do not justify
changing calibration validity, substituting another status or suppressing the
native fault. The connected policy currently affects initial reporting only.

That later field transition uniquely matches the original event5517 path:
`03D42850` dispatches to `03D42954`, which sets component+0x11 at42956 and
calls `03D426E4` at4295A. The latter clears flag2 at426EE, sets query88's
bit1 at426F8 and publishes notification80/value1 at42716. Its event delivery
and upstream producer were not directly observed, so attributing the transition
to5517 is a strong inference rather than a captured request. The exact fault
producer/semantics remain unresolved; suppressing that notification, changing
UI cache/pixels/timer, or fabricating valid factory calibration is not justified.
The original report-enable suffix's status4 branch preserves flag2, so replacing
that getter with status1 would not explain or fix this later transition.
Evidence is `connected-native-battery-ui-probe/passive-frames/native-battery-ui-timeline.json`;
53 records are retained without truncation, with unchanged source/native boot
and two modeled seconds after Home. This diagnostic is not a throughput trial.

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

Archive configuration records `connected-full-native-report-v2`, input800
and `connected_classification=1`, so older
battery-policy archives reject before clone construction. The provider's
two counters and CPU context serialize; both runtime hooks rebuild for the clone.
A conversion in flight retains its captured sample, deadline, masking and
pending state. Loading or resetting does not synthesize a conversion, change
its result or alter independently stored user NOR. Strict archives have no
provider policy or object.

Focused validation is in `tests/test_ot715_virtual_battery.py`, plus original
gauge/conversion and ADC channel tests. These tests require external firmware
and skip when it is absent. The earlier selected batch verified94 checks with
zero skips across two runs after correcting a fixture instruction budget;
it covered29 initial battery cases and65 existing ADC/gauge/state checks.
After the native boot exposed the incorrect entry-state guard, all42 expanded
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

The expanded connected/full suite passed67 checks with zero skips in17.77s.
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
