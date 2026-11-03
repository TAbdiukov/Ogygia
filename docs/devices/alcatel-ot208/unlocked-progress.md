# Unlocked firmware continuation

The user has selected the external ALNL1 unlocked package for further milestones
and approved supplying its exact clear SECRO input through an explicit
compatibility policy. Locked-image development is shelved at the authentic logo.
Hardware encryption/decryption remains UNKNOWN; this approval does not establish
or replace arbitrary Security Engine outputs.

Use the checked-in explicit configuration for active continuation:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --config profiles\ot208-unlocked.toml --window
```

It enables the approved provisioning/storage and virtual revision policies,
plus the explicitly labelled guarded DSP boot peer described below. The package
remains external; strict profiles stop on unsupported Security Engine outputs.

## Current GUI and input boundary

The normal checked-in profile completes the native startup animation and
renders [no-SIM standby](no-sim-standby.md): “Plaats SIM”, Opties/SOS,
screen36E5. The native entry finishes registering its softkeys after the first
standby transfer. This is the no-SIM GUI milestone; SIM-present Home remains
unverified. Exactly one approved initial audio-start test reply is consumed.

Internal headless Star down/up reaches the native keypad worker and normal MMI
preprocessing. MMI then requests startup-melody stop. The separately approved
bounded policy now lets the unchanged native synth task drain its buffers and
run the [real end handler to software state2](native-audio-stop-runtime.md).
The unknown-preserving analog controls, second native coefficient/configuration
setup and second MCU838 output now complete. The separately approved
[first keypad-tone policy](virtual-keytone-start-proposal.md) supplies idle0
once, then observes the actual new MCU1, authored1 poll and native Sleep2 call.
The actual Sleep2 returns and consumes the single approved start2; unchanged
firmware dispatches Star/contact7 and renders `*` in native number-editor
screen36ED. The completed fresh-reset run preserves its original pending FF,
executes native gain44 and a second FF, and never needs the earlier controlled
route's partial clear or queued zero. See the [complete native transition](native-star-ui-transition.md)
and [fresh-reset probe](headless-star-transition-probe.md). Physical analog
state and reserved-bit readback remain unknown. The
[audio-stop capture](keypad-down-up-native-audio-stop-evidence.md) records the
actual dependency. The earlier LSK/contact7 inference is superseded by the
[unlocked code-domain composition](unlocked-keypad-mapping.md): contact7 is
Star, while LSK is contact18. A real user press on the normal shared UI's Star
button now confirms the same native transition, with matching framebuffer,
RAM and text. No raw keyboard scancode is present in that run, so physical
keyboard acceptance remains open. The earlier
[second playing-stop timeout](second-playing-stop-timeout-evidence.md) is now
followed by a separately [approved second finite stop service](virtual-second-wt-stop-proposal.md).
Its exact seven notifications/42 test reads let native code drain the buffers,
author control3/839 and execute the [second unknown-preserving37E clear](second-audio-off-control-evidence.md)
before its own end handler reaches second state2. First-stop and keytone
budgets remain spent. Subsequent native analog cleanup, coefficient/configuration
stores and a separately selected second tone start now produce
[native `*1`](native-star-one-transition.md), frame30, CPU199019062.
The two new digit callbacks, UTF16 text and native framebuffer agree. A short
released internal End then produces a fresh third stop. Its separately guarded
seven notifications/42 test reads execute native buffer drain and control3/839.
The third same-word control clear preserves unknown upper14 and the firmware
reaches its own state2. Its [analog shutdown proofs](analog-shutdown-output-cycle.md)
then preserve unknown upper11 through the native nonzero test and low2 echo.
The [fourth programming job](fourth-audio-programming-evidence.md) now executes
unchanged, including a fresh AM6→7 handoff and its final838 output. The separately
selected finite third tone policy and [native queued power writes](keytone-cycle3-power-output-evidence.md)
complete their first native wait. End then dispatches UI17/kind0 to0800DECD
and returns to **native no-SIM Home/standby**, frame31, with the original
entry/exit and Opties/SOS handlers. A further million admissions remain at
Home, all contacts released and the ring drained. See the
[complete return and saved states](native-end-home-return.md). Further cycles,
shared physical keyboard and SIM-present operation remain unverified or diagnostic.
Implementation and tests continue without desktop/cursor control. Dated
checkpoints below preserve earlier boundaries and their original scope.

The normal window uses the [unified host platform](shared-host-window.md) and
five save-state slots. A genuine no-SIM state from the cold profile saves all
CPU/device/timing/request history. The original archive loaded in1.701502s
compared with448.307534s for cold readiness; it is preserved separately. The
historical second-stop-policy archive loads in2.314237s. The current selected
policies use external `states/standby-cycle3-20261103.ppst`, prospectively
selected without guest execution. The earlier three-policy archive's recorded
load takes4.007s, followed by4.706s to native Star. These are individual runs.
Historical uninterrupted and loaded native Star continuations match
all18,232 canonical guest nodes, CPU banks, RAM/NOR and clocks. See
[state reproduction and limits](save-states.md). These states provide the
development starting points; diagnostic RAM/JSON exports are not converted.

A separately [approved first audio-stop policy](virtual-wt-stop-service-proposal.md)
is selected by the active profile as `wt_stop_policy=virtual-first-stop`, while
intrinsic defaults stay strict. It permits only seven guarded notifications
and 42 exact halfword test reads after the continuously observed first native
stop request; missing or invalidated history stays diagnostic. Its original
interrupt/HISR/task path queues native cleanup in isolated tests. Timed cleanup,
native stop completion and the internal-contact UI transition are confirmed by
the complete fresh-reset evidence linked above.
The following register clear has an independently checked
[unknown-preserving owner](opaque-audio-off-control.md).

The accepted M3 cold checkpoint confirms24 task creations,25 validated task
dispatches, keypad-worker entry and one matched native L4-to-MMI queue exchange.
The active profile now uses the documented nominal GPT/TDMA clock ratio;
earlier fast-clock captures retain their separate reproduction settings.
Native no-SIM standby and UI key callbacks are confirmed. SIM-present Home and
a physical-key visible transition remain open. The dated checkpoints below
preserve their earlier boundaries; they are not the current blocker list.
An independent clean-source run now verifies the approved first SIM
no-response/shutdown sequence, native FIFO cleanup and parameter rewrite through
the second activation at `0817EE62` (86,276,372 CPU admissions). The remaining
three initial response cycles use a separately approved explicit
[bounded virtual policy](virtual-sim-initial-retries-candidate.md). Controlled
runtime now completes all three remaining attempts and their native cleanup.
The MMI task's FM initialization uses the separately approved unresponsive
interface policy, with724 native address failures accepted. A fresh reset run
also traverses four native timing groups, captures four pending runtime DSP
requests and reads a subsequently MCU-written mode word through its freshness
guard. Controlled continuation passes the extended debug observer and reaches
an essential receive-result consumer; no DSP result is supplied. The
screen remains the native startup logo. See
[the clean-source evidence](runtime-discoveries.md#clean-source-verification-through-the-second-activation-2026-11-02).
See [queue acceptance](queue-evidence.md#native-cold-run-acceptance) and
[clock-domain evidence](clock-domain-evidence.md). The user has now approved
explicit [virtual calibration-failure inputs](virtual-calibration-failure-candidate.md)
to select native failure/cleanup; these are not physical measurements or
successful calibration. The earlier major-visible-milestone commit hold was
lifted at that checkpoint. The user's subsequent commit pause is now active:
continue work without commits, staging or pushes until it is explicitly lifted.

The enabled cold run completes the three virtual failure reads, guarded saved-
control restore, repeated diagnostic paths, masked shared-word echo and three
native ADC request epochs, with183 validated native task dispatches. Its approved
virtual frame-control input takes the original native benign branch; the
recorded MCU marker stays1. Native code consumes six selected samples and
reaches the IDLE task after125,598 native flash program halfwords. See
[runtime findings](runtime-discoveries.md) and [ADC evidence](auxadc-evidence.md).

The user subsequently approved explicit [virtual battery/temperature inputs](virtual-auxadc-candidate.md).
The active profile selects raw684/294, interpreted through native defaults
as approximately3.802V/25.025C. This provides only those two selected channels
after an actual timing event, with fresh request epochs; physical analog
accuracy and other channels remain unsupported. A cold run verifies the enabled
policy through the IDLE boundary. A further cold run verifies the first guarded
memory fence, clock readbacks and native CPU sleep/wake. Controlled continuation
then expires the real startup timer and sends native NVRAM startup request and
confirmation messages. A further cold run also verifies bounded runtime audio
copies and the native MMI power-on transfer. The active profile selects the
separately approved [one-byte virtual provisioning marker](virtual-otp-marker-candidate.md);
physical OTP data remains unknown. A deadline-aware polling guard allows a
later ADC request to reach its actual trigger. The last strict controlled SIM
checkpoint stops at the essential cold-start CONT read `0817EE62`, after
84,397,619 CPU admissions/device95,922,701. The unknown WRST read lane changes
the subsequent native command, so it cannot use a discarded-read exemption.
The user has now approved the prepared virtual SIM test policy. A fresh enabled
run verifies its single native cold-request/failure continuation. A later fresh
run verifies the bounded diagnostic logger path through the next masked CONT
probe. Controlled acceptance of that mask now stops at the essential full-word
RMW read0817EE90. Home and physical-key acceptance remain open.

The user subsequently approved the prepared first virtual SIM shutdown test
policy. The active profile explicitly selects
`sim_shutdown_policy=virtual-completion`; standalone/default profiles remain
strict. Its two exact command-read conventions and one delayed SIMOFF40 input
are labelled virtual test policy, not physical deactivation evidence. Its
source-cold run reaches the IRQ40 writer; corrected-return-guard controlled
continuation consumes the single virtual completion and reaches native cleanup.

The user subsequently approved the prepared [virtual frame-control input](virtual-frame-marker-candidate.md).
The active profile now explicitly selects`frame_control_policy=virtual-input`.
It supplies one accepted test value at the verified native check, preserving
the recorded MCU request and all unknown hardware boundaries. Physical DSP
completion and algorithm execution remain UNKNOWN. The policy is cold-verified
through the later ADC boundary; Home and UI input acceptance are still open.

## Current SIM checkpoint

**CONFIRMED fresh source checkpoint:**
`runs/cold-unlocked-sim-diagnostics-20261102/masked-probe-checkpoint`
verifies the approved single native SIM failure and bounded diagnostic logger
path from reset, stopping at0817EE8A. It records86,266,229 CPU admissions/
device97,791,311. The earlier virtual-sim run's immutable
`sim-native-failure-checkpoint` remains separate acceptance through0817F272;
neither capture is overwritten or relabelled as a later cold completion.

The actual native SIM sequence now completes IRQ-disable0, quiet DMA-channel5
START0/ACK8000, BRR05D1, CONF0, WTIME09D4, the first discarded STS read,
TOUT-enable request80, two FIFO flushes, retry-limit RMW0303→0301→0101,
handshake CONF3/TOUT-disable request, TIDE encoded1 and IRQEN0122. These are
documented configuration fields and narrowly guarded MCU control requests;
timeout execution, clock completion and card communication are unimplemented.
See [SIM startup evidence](sim-startup-evidence.md).

The second actual STS read at `0817EE4C` also completes its exact native ADDS
clobber through `0817EE50`. Its owner records clear-strobe epoch2. The
eligible subset0122/value0 is **STRONG INFERENCE in the inactive virtual model**,
based on actual read-strobe history, no accepted CONT/RX producer and empty
FIFO provenance. Remaining maskFEDD stays unknown; physical full-status known
mask remains0. This supplies no ATR, status20, timeout completion or IRQ.
The separate [second-status proof](opaque-sim-second-status-evidence.md)
executes all65,536 scalar values through unchanged native instructions.

That strict **essential** CONT read at `0817EE62` feeds OR1/store at EE64/EE66.
Documented SIMON/CSTOP reset fields do not establish WO WRST or reserved-lane
readback: possible words0/4 produce different commands1/5. The user subsequently
approved the prepared [virtual silent-card test policy](virtual-sim-no-atr-candidate.md):
one scoped WO/reserved-zero convention selecting actual native cold command1,
followed by one delayed virtual no-ATR20 input at the registered native
consumer. The active profile explicitly selects `sim_policy=virtual-no-atr`;
intrinsic defaults and `--set sim_policy=strict` retain the diagnostic boundary.
Its fixed delay is emulator policy, not a recovered hardware timeout formula.
This approval supplies no ATR bytes, physical card-presence finding or later
SIMOFF/deactivation result. In the fresh run, the verified EE68 boundary starts
at device95,922,686. The chosen deadline97,789,353 asserts the actual mapped
logical4/hardware3 controller level; registered native DRIVERHISR reads20 at
97,790,383 and withdraws it. One event/input is recorded. Unchanged firmware
stores resultFD and status20, sets its native event and resumes SIM task24860.
This verifies the explicit virtual failure path, not physical card absence,
successful activation or hardware timeout calibration.

The earlier fresh run stops on the next strict CONT read at0817F272, after86,266,104
CPU admissions/device97,791,186, with126,913 native program halfwords and685
validated dispatches. Its frame count is still one startup logo and native UI
key callbacks remain0. The later diagnostic guard proves the two scalars
nonessential through the actual disabled logger while retaining12 unknown
stack bytes; none become learned full CONT/FIFO values.

**CONFIRMED controlled mask acceptance:** the separate
[post-failure probe](opaque-sim-deactivation-probe-evidence.md) uses only
STRONG INFERENCE written R/W mask3/value1 and kills unknownFFFC with native
LSLS31. Four admissions after the source-cold EE8A stop reach essential
CONT0817EE90 at86,266,233 CPU/device97,791,315, with R0=80000000 and
CPSR80000033. All12 diagnostic unknown bytes remain guarded, with0 released.
The immutable `essential-deactivation-checkpoint` records this controlled
continuation; the probe's newer source wiring is not thereby cold-verified.
No full RMW read convention or SIMOFF input had been supplied at that immutable
checkpoint. The user has now approved the separate
[first virtual shutdown policy](virtual-sim-deactivation-candidate.md), selected
explicitly as `sim_shutdown_policy=virtual-completion`. It admits only the
prepared EE90/EEB4 read conventions, verified native1/IRQ40/0 stores and one
virtual40 consumer after the fixed8,000-device-tick deadline. That timing is
emulator policy, not a recovered chip formula or physical pin result. Its
fresh enabled source run reaches IRQ40 writerEEB2, where runtime disproves the
isolated fixture's seeded LR_EEB1 assumption. Correctly verified native copied
code leaves caller-saved LR40003E29/IP40003D8D/R3FFFFFFF8. Updating the adapter
guard alone permits controlled continuation through both commands and the real
SIM HISR/event path to COUNT1 cleanup at0817EEFC. The immutable
`cold-unlocked-sim-shutdown-20261102/cleanup-write-checkpoint` records
86,276,175 CPU admissions/device97,801,257. The virtual IRQ asserts exactly at
97,799,433 after its97,791,433 start, and the real native consumer reads the
sole40 word at97,800,463, producing result3/status40. Four diagnostic unknown
bytes remain protected; eight were cleared only by native known overwrites.
This controlled checkpoint has687 validated dispatches,126,913 native NOR
programs, one startup logo and zero UI-key callbacks. A later clean-reset run
of the corrected source is separate verification. Further requests, the next
cleanup write and other outputs remain diagnostic. Native MMI
power-on arrival does not establish Home or a physical-key transition. The
user-directed commit hold remains active.

## Approved clear provisioning policy

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --set variant=alnl1-unlocked --set ram_size=0xa000 --set mode=ui-first --set secro_policy=provided-clear --window
```

This explicit policy validates the complete image/SECRO hashes, native wrapper
and ABI, mode, seed and every ordered source word. It supplies exactly514 words
from the external package, then disarms. Guest instructions perform all stores
to1E5A8 and return normally. No ROM or RAM task/global table is patched.
Diagnostics label supplied provisioning compatibility and the still-unknown
hardware cipher. Every other operation remains diagnostic in this profile.

Validation:46 provisioning/component/native-copy checks pass. The actual native
return at080D691E is observed only after every guest destination store; the full
2056-byte destination exactly matches the external SECURE_RO input. An actual
continuation performs76,642 native NOR program halfwords before the following
new NVRAM-encryption boundary.

## RTC alarm fields

The first approved provisioning probe completes514 ordered SECRO data pairs,
then stops on a new native read16 at80210030, PC081A6A86. Raw reader
081A6A84..081A6AA4 loads second/minute/hour/day/month/weekday/year alarm fields
at30/34/38/3C/44/40/48 into a guest-owned seven-byte structure. Supporting original
C is FBF0C, lines272455 onward. The corresponding setter1A72AC writes and checks
these fields. The [manufacturer RTC register definitions](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=173)
agree on these exact halfword registers.

The model retains those alarm settings independently of the calendar, with its
existing zero-reset/immediate-write/frozen-clock policy. It does not fabricate
alarm interrupts. Thirty RTC tests pass, including alarm/calendar isolation,
exact widths and still-unsupported holes.

The clear-only continuation reaches a second native Security Engine call: encrypt1,
source/destination1D55C, length76C, seedBB13BE00 at62D08, mode14. This operation is
outside the approved SECRO block and remains diagnostic. Its higher-level purpose
was identified as protected native NVRAM creation; the earlier514 supplied words
alone do not justify returning unknown encryption results. External capture:
`runs/approved-unlocked-alarm-fields`.

## Approved virtual runtime storage

The user separately approved a virtual reversible encoding for firmware-created
NVRAM records. `nvram_policy=virtual` requires unlocked/ui-first/provided-clear.
This public emulator format is not the physical chip cipher. Imported ciphertext
is rejected before outputs; only completed records issued by this runtime for
the same path/seed can be decoded. State is volatile and the registry is bounded.

Before a call, the read-only context guard verifies native code fingerprints,
caller/frame layout, file pathname, encryption flags, seed pointer, packed size,
live source hash, checksum and padding. The transport validates every source
word and the correct output port. An odd word count requires both native
source-only zero writes before registry enrollment. Native instructions perform
all checksum/preprocessing, output stores and filesystem calls.

CONFIRMED actual run: both ST33A000 and ST33B000 records complete475 virtual
encoding words and two source-only trailer writes. The next stop is an exact
halfword zero write at80000314, PC081AC6F8. External capture:
`runs/virtual-unlocked-nvram-first`. This is progression past provisioning and
initial protected storage, not yet native tasking or a key/frame transition.

Validation:116 codec/context/transport/native-provisioning checks pass;
compileall and whitespace checks pass. No arbitrary SE operation is enabled.

## UART gate no-op

Raw unlocked081AC6F8 corresponds to original1ACDE0: the UART gate helper
selects bits8/100 for channels0/1 and leaves the selected mask zero for channel2.
The documented PDN_SET1 write-one-to-set register80000314 therefore treats that
exact halfword zero store as a no-op. Existing retained state is preserved;
other widths remain diagnostic. Two focused configuration checks pass.

An actual fresh unlocked run then reaches50,498,540 admitted instructions and
108,045 native program halfwords before a new NOR AA/55/88 sequence at00002A80.
External research capture: `runs/live-unlocked-20261101`. Further diagnostic
continuation can reuse the paused guest while models are refined; milestone
acceptance still requires an independent clean-start verification.

## Security-sector identity and native validation

The native AA/55/88 sequence enters the selected flash driver's SecSi view;
byte loads read exactly offsets100..109 and AA/55/90/00 exits. This is the
ten-byte NVRAM LID0050 `IMEI IMEISV` request. Its logical-to-physical sector
mapping and the handset's factory identity remain UNKNOWN. Strict models supply
no data; the explicit virtual-storage profile supplies a labelled virtual slot.

Disproved policies: erasedFF bytes complete transport but fail the native
seven-byte checksum; copying the image's unmodified identity default also fails.
Descriptor5234 selects external native default082321B6, ten bytes with SHA-256
`161b0b20a90c8e9b9d3437317d97ce2a5d05014b5908995d112c3da59915be21`.
Its stored check byte is0 while actual native080CBB2C computes2.

The virtual slot now preserves that external default's first seven bytes and
last two bytes, deriving byte7 by the proved native rule: for each packed byte,
add its low nibble and the decimal digit sum of twice its high nibble; the
check digit is the negative total modulo10. Independent raw execution confirms
100 vectors. Identity bytes are read from the external runtime image, never
bundled; the guest's validator, resource flags, globals and instructions are
unchanged. This virtual test identity is not a recovered factory IMEI.

A new clean boot passes SecSi and the native identity check, reaching60,723,406
admitted instructions and124,025 native program halfwords. The next actual stop
is a sector-relative AA/55/80 erase-setup command at00002800. The nine-sector
native allocation remains the mutation boundary. Validation:113 configured
NOR/variant checks pass, including native-default identity and checksum guards.
The user's seven-minute commit hold was observed before committing this slice.

## Native interrupts, timing and task dispatch

The unlocked board now wires the bounded nine-sector erase model, shared-width
DMA/ACIF configuration, native clock table pairs, documented DSP clock selectors
and the IRQ handler's sleep-request clear. Sleep requests, DMA transfers and
unvisited completion behavior remain diagnostic. Word/halfword ACIF writes
share one retained value and preserve untouched bits.

The IRQ profiling timer reads the documented TDMA quarter-bit counter, not the
separate RTC-domain24-bit count. `tdma_divisor=32` and a zero construction phase
are explicit virtual timing policies. It advances with admitted instructions
through0..4999 inclusive. The native disable sequence programs out-of-frame
10000 positions for three interrupt events, reasserts wrap4999, sets EVTVAL4939
and waits for the counter to return to the old validation position+2. That real
wait completes; active events and changed/deferred wraps remain unsupported.
See [TDMA evidence](tdma-evidence.md).

Read-only exact-image task observers independently confirm24 native creation
returns before the strict security boundary. Controlled unlocked continuation
then reaches two scheduler entries and a fully validated L1 task dispatch, with
its native TCB, stack and exception frame. The keypad worker, task message
exchange and host-key UI transition remain unaccepted. No host scheduler or task
state is installed.

L1 reads the retained BSI D0 data word at80220008 as boot/debug context; it is
not an arithmetic result or RF measurement. `bsi_boot_data`/`bsi_boot_aux` are
explicit virtual cold-latch inputs, default0; physical reset values are UNKNOWN.
Immediate RF-transfer commands remain diagnostic. See [BSI evidence](bsi-evidence.md).
The continuation reaches62,525,217 admissions and124,812 program halfwords, then
stops on a halfword DSP patch descriptor at80310000. This address is PATCH1,
not the neighboring MCU/DSP shared-register bank. Configuration work is separate
from execution of the DSP. Validation:259 configured board/component/task checks
pass, with no claim of a new interactive frame.

## Passive DSP setup and canonical clock gates

The active board wires the bounded PATCH1 and AFE configuration components.
An independent fresh boot disproved an initially too-narrow PATCH1 assumption:
early081D3270/76/80/86 uses word stores to16 descriptors, whereas later1978DC
uses halfword stores. Both retain native configuration at the architectural
width; reserved accesses and DSP completion remain diagnostic. See
[patch evidence](dsp-patch-evidence.md) and [AFE evidence](afe-config-evidence.md).
AFE configuration support does not yet establish native audio activity.

Documented power-down registers use four canonical halfword states and their
W1S/W1C aliases, preserving the existing explicit seed-trigger policy. CLR0
B800 transforms resetB04D to004D; native DSP setup clears40 to000D. PLLCON
reads return the earlier native write only, never an invented lock/ready bit.
See [power-gate evidence](power-gates-evidence.md).

CONFIRMED clean-start capture `runs/power-gates-clean-20261102`:62,563,562
admitted instructions,124,812 native program halfwords,24 confirmed task
creations, three scheduler entries and two validated L1 dispatches. One
additional dispatch is a DRVHISR boundary and is deliberately excluded from
normal task acceptance. The firmware reaches BSI control read80220000 at
0819855C. The only rendered frame remains the native startup logo; native
key events and the visible key transition remain open.

Validation for this integration:196 configured variant, power-gate, AFE and
PATCH1 checks pass, including an independent approved-profile boot that stops
only after a validated native L1 dispatch. Strict provisioning still stops at
the unsupported cipher output, and its first-frame regression passes.

The active machine also installs the read-only
[MMI FIFO observer](queue-evidence.md). It records ordinary native queue
boundaries and accepts a two-task transfer only after matching successful
native send/receive returns, FIFO provenance and distinct validated TASK
contexts. Native queue data, status and scheduling are untouched. Diagnostics
include bounded summaries and digests; the milestone remains false on strict
boot. Validation:42 configured queue/task checks pass, including fresh strict
native runs. This instrumentation is not task-message or key acceptance.

## BSI, power-control configuration and explicit DSP peer

Native L1 configures both BSI slot banks with44 inactive event20 entries,
sets the documented passive control fields and selects44 pairs. Immediate
transfer requests and active slots remain diagnostic. APC accepts only passive
mode0/2, with documented reset2; AFC accepts disabled control0 and its13-bit
power-up period, with documented resetFF. No RF, DAC samples, data-ready flag
or completion is supplied by these configuration models. See
[BSI](bsi-evidence.md), [APC](apc-evidence.md) and [AFC](afc-evidence.md).

`dsp_policy="boot-peer"` is now an explicit active-profile compatibility policy;
all other profiles default to strict. It requires the unlocked image, UI-first
mode and startup configuration. The virtual peer validates the native reset,
clear/release sequence, live code and PATCH1/table state. Its future ready and
chunk acknowledgements are emulator policy derived from the guest protocol,
not recovered DSP outputs. It consumes only validated native patch records
and the MCU's own computed trailer; unknown mailboxes/algorithm outputs remain
diagnostic. DSP ISA execution is unimplemented. See
[boot-peer evidence](dsp-boot-peer-evidence.md).

A fresh peer-enabled run reaches the validated release with zero ready reads,
then stops at AFC initialization. Controlled continuation through the passive
AFC model reaches halfword2F00 at80200188, PC08198512, after62,564,589 admissions
and124,812 native program halfwords. No DSP upload or new frame is claimed.

Validation checkpoints:1229 configured OT-208 checks pass before the new peer
integration; the peer/profile/control integration has167 focused passes and
one original-input skip, plus49 selected peer/profile checks. Six policy-guard
checks pass. These are separate checkpoints; the earlier full run does not
cover subsequent changes.

The passive TDMA window fields BDLCON/BULCON1/BULCON2/DTXCON now retain only
their documented masks after native writes, with no invented reset or active
event. Actual halfword values2F00/971E/0035/0000 complete at08198512..8520;
the continuation next reaches BFE read80410010 at080EC180. A separate fresh
native regression validates DSP release without any ready response or patch
records. Its first expectation of bank0=000D was disproved: this fresh native
path also clears DMA bit0, producing000C. The isolated B04D→004D→000D unit
sequence remains valid but does not summarize all intervening native writes.
The corrected fresh release regression passes; the component's277 TDMA/AFC/APC
checks pass separately.

## Analog initialization and revision policy

Documented passive BFE/MIXED configuration reaches a read of80500404 whose
CALRCOUT high3 bits have no documented reset. The exact helper only echoes
those bits to their own read-only lane and a freed stack local. The optional
raw-code regression executes30 configurations with all8 possible lanes, proving
identical branches, final registers and writable outputs. An exact-PC/live-code
guard therefore permits opaque representative0 for this nonessential lane in
unlocked UI-first mode; general reads and calibration commands stay diagnostic.

The next essential unknown is analog revision80500004 at080EC38E. Manufacturer
documentation and family sources establish no handset value. Legacy8C01/8D00
workarounds do not identify MT6223, so they were not selected. The user approved
explicit virtual analog-board revision0: `analog_revision=0` appears in the
active profile and CLI. The general default isNone/diagnostic; only three
verified native readers may consume a configured input. See
[analog revision evidence](analog-revision-evidence.md). The physical revision
remains UNKNOWN, and this input supplies no algorithm/calibration result.

Controlled continuation reaches native FIR configuration H16FFFF at80410020,
PC080EC40E, after62,564,870 admissions. Validation:111 focused revision, raw-code
noninterference, profile and board checks pass; one original-image check skips
because that invocation did not configure it. Home and key/UI acceptance remain
open.

## Digital output initialization and guarded unused DSP data

The coefficient model preserves native halfword payloads while retaining the
documented ten-bit fields. The native22 writes include012A (298), disproving
the detailed manual prose's nine-bit signed range; its diagrams and overview
instead specify ten bits. The contradiction remains recorded in
[BFE evidence](bfe-config-evidence.md), without claiming a tested FIR response.

The AFC immediate-mode command now copies the native DAT0 word into its
documented digital output buffer, only after that word is known. This records
a force-power request, not a voltage, elapsed analog power-up, RF result or
ready flag. BPI likewise retains only MCU-authored configuration and digital
output. A guarded paired CON2→CON4 write records the exact native echo; its
MT6223 reset/readback/layout and TDMA-alignment effects remain UNKNOWN.

CONFIRMED clean-start capture `runs/native-dsp-boot-clean-20261102`:62,565,085
admissions,124,812 program halfwords,24 task creations, two validated L1
dispatches and one paired CON4 write. It reaches BSI D0_CON halfword177F at
080E5838. This verifies the current sequence from reset, independently of
development continuations that upgraded host models while paused.

The DSP boot-word guard is installed only with the explicit boot-peer policy.
It has not issued any representative in that native capture. All65536 possible
source halfwords execute through the unchanged return tail with identical final
registers; only an otherwise-unused two-byte RAM slot differs. The policy may
use an opaque representative there only after the complete guarded peer/table
exchange. It verifies register discard instruction by instruction, traps on
divergence, and retains byte-level guards against guest reads, instruction
fetches and functional model reads until known overwrites replace the bytes.
Named diagnostic reads may inspect the stored state. Unknown DSP algorithms
and any later consumption remain unsupported. See
[opaque-word evidence](opaque-dsp-word-evidence.md).

Validation:98 focused component/board/launch checks pass with one original-input
skip;17 CPU integration checks separately pass. The opaque-word checks include
the exhaustive raw return-tail proof. Native patch-upload, two-task message,
new-frame and physical-key transition acceptance are still open.

Integrated validation at271b617:1735 OT-208 checks pass in124.92seconds with
the original image, unlocked package and historical replay inputs configured;
no input-dependent check skips. This covers that checkpoint, before subsequent
BSI bring-up edits. At the user's request, further work remains uncommitted
until a major milestone such as the Home screen.

Uncommitted continuation: ten guarded native BSI immediate requests complete,
then native event-mask writesFFFF/F and guarded BPI masksFFFF/FFFF/3FFF complete.
The raw32-bit MCU payload is authoritative; the lower24-bit wire projection is
labelled STRONG INFERENCE because the manual does not explicitly settle its
alignment for lengths below32. No RF reply, timed transfer or readiness result
is generated. The next actual stop is RXCON halfword026F at80200184,
PC080EDB6E, after62,721,434 admissions. Current focused BSI/BPI/board/opaque-CPU
checks pass209 cases with the unlocked input configured and no skips. These
edits remain in the working tree under the user's major-milestone commit hold.

The subsequent clean native run completes the DSP peer exchange:44 actual
records, three chunk acknowledgements, eight native trailer halfwords, final
ready and129 MCU-authored post-ready entries. A new separate clean regression
confirms these counts and ten BSI requests, passing in46.25seconds. Capture:
`runs/live-unlocked-patch-20261102`,62,724,255 admissions. The next stop is a
separate H16 configuration store007F at5800004A, PC0819787E. No opaque word has
been supplied, no new frame/key event is claimed, and no commit is made for
this internal checkpoint.

Further uncommitted controlled continuation completes native parent/audio
configuration and280 bridge writes. Known shared-memory words come only from
actual MCU stores; two undefined initial OR/store operands remain partially
unknown until a full native overwrite. No DSP algorithms or ready results are
supplied by those configuration models. See [SHERIF evidence](sherif-evidence.md),
[audio configuration](dsp-audio-configuration-evidence.md) and
[bridge evidence](dsp-bridge-evidence.md).

The native equalizer reset completes its18000 writes and45 discarded reads.
The primary labels coefficients write-only; a bounded instruction/write guard
proves each read result is discarded rather than supplying retained values as
physical readback. Controlled execution then reaches62,851,672 admissions and
the AFE_VLB_CON read at080D8D48. Its struck-out bit3 still has unknown physical
readback and is being investigated. [AFE evidence](afe-config-evidence.md)
records the exact policy and exhaustive discard checks. The logo remains the
only visible frame, with zero native key events. No commit has been made for
these internal advances.

A subsequent cold run with the rebuilt native interrupt predicate completes
all300 guarded bridge writes, reaches the native audio event wait, dispatches
other firmware tasks and enters the keypad worker. Both timed CTIRQ sources
occur. The initial calibration-register backup preserves unknown lanes behind
persistent CPU/functional/fetch guards. The run stops at the second read,
080EBB2E, after62,988,741 admissions and124,812 program halfwords in62.0seconds.
Capture:`runs/cold-unlocked-bfe-backup-20261102`. A second stack save/RO echo is
the current investigation; no calibration measurement has been supplied.

The configured OT-208 suite passes2553 checks with no skips at this checkpoint.
The startup logo remains the only rendered frame and native UI key callbacks
remainzero. Worker entry and internal task dispatch do not satisfy the GUI/key
milestones. The user's commit hold remains in effect.
