# Stopped phones and visible errors

Native `POWER_OFF` stops the phone, while the emulator window remains open.
Hold **F11 (Deny/End)** to request normal shutdown through the physical contact.
The [recorded End-key route](#physical-end-key-normal-shutdown-2026-10-26) and
[corrected-clock stages](clock-lifecycle-2026-10-27.md) describe the tested
starting states and their limits; cleanup can require substantial native work.
Its status reads **Phone is off — Reset to restart**. Reset, load/save controls
and window close remain available. Waiting does not execute more instructions,
advance device time or transfer host serial bytes into the stopped phone.
Closing this normally stopped phone returns status 0. Native power-off already
stops host audio at both fresh and restored off boundaries. Other successful
stop points and the window's work-budget pause stop host playback too,
without changing native sound data, settings, clocks or return status.
Backend cleanup failures remain persistent audio advisories.

Execution traps and other runtime, interface or presentation errors leave a
persistent notice in the emulator window and preserve the last native LCD image.
The same full error is flushed immediately to console stderr, independently of
trace settings and before waiting for window close. Consecutive identical
presentation errors do not flood the console. A successful Reset/load starts a
new error occurrence, so even the same trap is printed again. A closed
or unavailable console leaves the UI recovery path usable. Rejected host actions
and flagged native firmware error notices also report to stderr; ordinary native
log messages remain silent. This keeps AT stdout available for native replies.
The guest stays paused until a successful Reset or state load, or window close.
Closing after an unrecovered error retains status 1. A failed replacement keeps
the existing phone; an error after adopting a validated replacement reports that
replacement. After a successful state load, the old phone's output is retired;
a rejected load keeps the current output and settings. Cleanup failure while
rebinding still attaches the validated replacement's input and display, then
reports the failure. A failed NVRAM import restores the source phone's mute and
volume lazily after disposing its rejected replacement, without opening audio
or executing guest work. Recoverable rejected user actions remain notices without trapping
the running guest. If no usable host window can be constructed, errors retain
the existing launcher/console reporting path.

The window also observes the original firmware's flagged error-log requests.
Original `B7EB14` with mode `0x80` sets bit 15 of the halfword code, and
`B5CD70` enters `B5CC04` with no payload. At `B5CC04`, original shifts and
conditional branches distinguish that flag from ordinary logging. The notice
shows the actual event and code, for example `Firmware error 0x12:0x3441`.
This is advisory: the native logger and its subsequent handling still execute.
The flag alone does not establish a fatal condition; original initialization
state selects the handling policy. Ordinary unflagged messages stay silent.

This passive observer checks the supported image, immutable backing ownership,
live logger bytes and Thumb/SVC entry. It reads registers and adds no guest
events, values, stop flags or saved fields. Its hooks and bounded records belong
to the window; rebind/close removes them, including during failed input cleanup.
No OT-715 logger or shutdown ABI is reused.

## JBlend exception exits in the console

Ordinary headless and windowed launches report when a verified native
exception exit stops JBlend. The line goes to stderr, so terminal AT
traffic retains stdout. It includes the exception class when readable,
the VM exit status, the native exit call address, and the work quantum.
When the published Java instruction position belongs to the current
published method, it includes that frame and the bytecode offset:

```text
[OT756] JBlend stopped: java.lang.OutOfMemoryError (uncaught exception, VM status 127, native PC 0x02F37950, quantum 57550, published Java frame javax/microedition/lcdui/Image.<init>+0x15)
```

The frame is the VM's published context at exit. A normal MIDlet exit or
a caught exception is silent. The observer also recognizes the pinned
native fatal heap allocation path and identifies it as a VM allocation
failure. Missing class or frame metadata leaves a shorter diagnostic.
JBlend's native termination and the phone's return to its menus still run.

One exact-address hook observes the original VM exit jump at
`0x02F05744`. The original caller, saved status, and jump buffer must
agree before the observer reads any Java metadata. Code is checked
at attachment. The observer performs no work in the phone's step loop.
At a qualified exit it reads at most one published frame and a bounded
method-name bucket, using only ordinary RAM and protected firmware
metadata. Reset and state load reattach the hook to the adopted phone.
The hook and its console output stay outside save states.

Paired replays using the external OT-756 firmware compared the reporter
enabled and disabled over quanta 55926–56016 and 57549–57569. The window
containing the recorded caught `NullPointerException` stayed quiet. The
uncaught `OutOfMemoryError` produced the single line above. Each pair
ended with matching guest CPU, memory, device state, instruction count,
and ticks. See the
[native out-of-memory evidence](jar-transfer-evidence.md#confirmed-baseline-out-of-memory-exit).

## Validation and limits

The results below preserve the source, profile and starting-state scope of each
recorded check. Early bounded shutdown probes did not complete; later sections
record normal completion and physical-key acceptance. Those early stops are
historical evidence, not a claim that physical shutdown is unsupported.

The 28 October console follow-up passes all39 stopped-window and native-error
checks with the external OT-756 image, without failures or skips (9.58s;
`artifacts/shared/ot756-port/console-errors-20261028-001.xml`). Full regression
remains deferred. The checks assert full stderr text alongside
the persistent UI notice, including a failed trace writer and native flagged
logger output.

The recovery follow-up passes all41 selected stopped-window/native-error cases
with the external image and no skips, including identical traps before and
after successful Reset or load. Its isolated result is
`artifacts/shared/ot756-port/console-recovery-20261028/focused.xml`; the final
integrated check is `console-recovery-integrated-20261028.xml` in the same
shared OT-756 artifacts directory. Full regression remains deferred.

Focused **114 passes all 178 selected checks**, with zero failures, errors or
skips: 19 new stopped-window/error cases and 159 retained host, input and power
cases. Original `B7EB14 → B5CD70 → B5CC04` instructions construct both flagged
and ordinary requests; observer hooks preserve full CPU/banked/CP15 state.
An SDL fixture confirms persistent error presentation without a guest stop or
physical contact. Error/recovery cases also cover interfaces, window polling,
trace failure and adopted replacement failures.

The 114-r2 follow-up passes all 14 affected stopped-window checks. It adds a
persistent old-display failure case: Reset already collected by event polling
can still adopt a healthy replacement even if presentation fails repeatedly.
Only the replacement receives guest work. Across the overlapping selections,
all 179 distinct checks pass (20 new and 159 retained); the counts are not added.

The power case executes the original normal caller's `B39E2E` call and complete
`B42790` prepare/poll/off leaf, then waits in the host window with equal CPU,
work, NOR and power state. Preceding cleanup is a declared fixture prerequisite.
This proves the native off boundary and host retention; it does not prove that
a physical key completes all normal cleanup, NOR flush or shutdown from Home.
The physical End/Deny route is a separate bounded check. Native 262 holds only
that public contact, and original duration 80/unit 3 books a 174-frame timer.
The firmware delivers `1681` at opportunity 5612 and enters Home's `D924F4`
handler at 5625. It requests native media closure, but does not reach `E12260`
or `POWER_OFF` within 10,000 ordinary opportunities. The clean budget result
has no errors; both saved archives pass CRC, all 78 blob hashes, full CPU and
saved-work checks. The no-input 270 continuation adds 6000 ordinary opportunities, with no errors
and no power request or off boundary. The media object remains in native state 5.
Its two archives also pass all 78 blob hashes, CPU and saved-work checks.
This preserves a native media-cleanup blocker rather than simulating a callback;
no timer, contact mapping or shutdown flag is manufactured.
The closed 262 proof is
`artifacts/devices/alcatel-ot756/hle-investigation/native262-semantic-audit/closed-physical-long-hold-proof.json`,
SHA-256 `d8a98350e98253ebc2de35486a459844450152720c35f09582d27142977e6bac`.
The corresponding 270 proof is
`artifacts/devices/alcatel-ot756/hle-investigation/native270-semantic-audit/closed-no-input-media-stop-proof.json`,
SHA-256 `6a8964c29277107a1b62ee0555e988140868467c9e37f1f74fb1ea94f56c8b53`.

Ignored evidence paths:

- `artifacts/shared/ot756-port/focused-114-stopped-window-errors-20261025.json`, report
  SHA-256 `c958eaf3e63563a165b94c0a513995719258a25f0996cc42350235bfecf6d0b7`.
- `artifacts/devices/alcatel-ot756/hle-investigation/native-window-errors-2026-10-25/original-error-log-request-proof.json`,
  SHA-256 `df13da48bd8a3d90458567e67cc11edd2243a3c86a94e9ca58fec79f6b469965`.

The Sound batch's focused 118 also passes all 57 selected CLI, stopped-window
and error-window checks, including 11 added audio option/lifecycle/notice cases.
The initial whole Sound batch preserved 28 separate state/catalog fixture failures;
affected follow-ups close those failures with 120's 173 selected passes. The
new host cases also pass there. Focused 121 passes all 16 stopped-window cases
and two metadata checks, including stopping prior asynchronous audio after an
emulation error while preserving that original error if output cleanup fails.
Audio notices remain advisory, with native firmware error notices taking priority.
Focused **122 passes all 63 selected checks**, with zero failures, errors or
skips: 24 stopped-window cases, 10 native-error/window cases, 28 Sound cases and
one retained SDL rebind case. The new checks cover budget/stop-point pauses,
nonraising backend errors, accepted/rejected loads, cleanup failures and an
actual forced NOR `_persist` failure. Source CPU, NOR and work remain equal
across that failed import, and source settings return without host output.
The source tree stays unchanged during the run. Its report is
`artifacts/shared/ot756-port/focused-122-audio-lifecycle-20261026.json`, SHA-256
`b5d1da1f549b69f0575585f31cf8574ee2791941302f30c33eb433ec703c8b22`.

A separate physical long-End route from accepted Settings 266 was tested in
native 272. Its original 174-frame timer delivers `1681` at opportunity 5583;
the firmware returns to Home 28. The clean 10,000-opportunity budget still has
no power request or off boundary. Both saved archive containers pass CRC,
all 92 saved blob hashes, full CPU and saved-work checks. This result is
preserved in
`artifacts/devices/alcatel-ot756/hle-investigation/native272-semantic-audit/closed-settings-long-key-proof.json`,
SHA-256 `71d8ee7ed585b856e6c13ce21d96d13f430c0ff9dc261028c0c2673ef2a841a9`.
The native normal-off endpoint and host retention are supported; ordinary
physical shutdown from Home/Settings was not established by those probes. The
later [physical End-key continuation](#physical-end-key-normal-shutdown-2026-10-26)
records completion from its specified starting state.

The separate read-only filesystem lookahead established no scheduling or
filesystem defect or deadlock. In270 the original `SWPB` byte mutex at`0316084C` is locked; its
wait-list at`03160850` contains media TCB`20FC`, indefinitely waiting before
the `B2E3D2` file-seek body. The mutex has no owner field. SDK TCB`1CBC` is
READY at priority36 in original `B351B0` storage backpressure, with59 queued
items; NV TCB`1DFC` is READY at priority46. These are pending native work, not
proof of a lost completion. In272 that mutex is unlocked with no waiters,
the queue has30 items and the media task is READY at priority41, with object
state3/control state2. The earlier wait therefore does not explain every
long-key result. The byte at`032CC680` retains unknown meaning and is never
forced to admit power-off.

The compact lookahead proof is
`artifacts/devices/alcatel-ot756/hle-investigation/native270-semantic-audit/closed-fs-mutex-lookahead-r2.json`,
SHA-256 `8829c78eaf6130c03c1de943d25f3e4e74c60c6cf6f12411bb6fe2aa2e33da4c`.
It corrects an earlier analysis label: actual task priority is byte`TCB+34h`,
not the word at`TCB+30h`. Original captured bytes remain intact. No callback,
task return, flag or guest time is supplied by the audit.

## Original normal shutdown completion, 2026-10-26

**CONFIRMED — native continuation with controlled producer admission:** native
300 completes the original normal shutdown request and cleanup,
including native storage flush, before reaching `POWER_OFF`. This uses one
explicit diagnostic admission of original `E12260(1)` at a completed GUI receive;
it does not establish physical End-key admission. Original packet construction,
SDK handling, subsystem cleanup, NOR work and final power instructions execute
in the guest. Native 288 observes its real successful return, preserving the
receive frame/output and restoring full CPU, banked registers and CP15. No
callback, power flag, queue contents or timer is supplied by the host.

The continuations distinguish slow native work from a defect. The storage queue
falls from 30 to 25 in 288, then to 11 in 292, while actual durable NOR operations
advance. Saved captures show original `B7F17C` scanning records with advancing
sector indices against its native outer bound of 53. Native 296 finally drains
the queue, returns zero with a zero busy byte from `B36672`, and enters normal
`B39D7C` cleanup. It then exposes a real missing stored-register path at `B27888`:
`060080C4` had been limited to initialization even though original shutdown reads
its value 7 and stores 3. The failed 296 result is preserved; its stopped CPU is
not reused.

[Current channel storage](../../../src/ot756/channel_parameters.py) now admits
that known PIN halfword only after the nine-step initializer has retired with
no live owner or pending access. Current value 3 is separate from the historical
initializer receipt of 7. Pre-initialization PIN accesses remain exclusive, and
pre-initialization overlays reject. Exact type, halfword width, backing identity,
image and transaction guards remain. This adds no saved field, IRQ, readiness or
physical pin interpretation. The neighboring original `D0` operation clears
mask `0x0008`, changing 10 to 2 through the existing stored-register contract.

Focused 127 records 246 passes and four new fixture failures: the transaction
journal intentionally stores no read return value. The corrected fixture keeps
an independent forwarding observation of each actual 16-bit return and retains
native write ordering. The four affected cases then pass in 127-r2. All 250
distinct selected cases pass across these overlapping runs, including 17 new
shutdown-register cases and 233 retained cases. Validation uses isolated
committed sources with the matching native helper, preserving unrelated work.

Native 300 resumes healthy 296 checkpoint 4000 using its exact archived profile,
with no repeated request, physical contact or time override. It observes native
flush return 0/busy 0 and queue 0 at opportunity 1048, normal `B39D7C` at 1164,
original prepare command 16 at 1252 and off command 1 at 1253. The existing
virtual prepare/poll policy remains unchanged. Final NOR is ARRAY with no
pending operation and 28,918 completed operations; all 16 committed sectors
match the durable NVRAM file. All three archive containers, 164 saved blobs,
full CPU and saved-work metadata pass the closed audit.

The first SDL check used empty endpoints and exposed one pre-run poll while
loading an already off phone. It did not establish queued-byte isolation. The
session now skips that poll only when both the actual `POWER_OFF` milestone and
power phase `off` are present; the real early `Machine.run` return still sets
the result and visible status. The same check applies after a state load.
Focused 130 passes all 39 selected checks: 29 stopped-window cases and 10 native
error cases, with zero failures, errors or skips. Initial/load off cases retain
queued NUL/FF/AT bytes and forbid polling; partial off signals retain normal
active-phone polling. No other session behavior changes.

**CONFIRMED — host-window checks using the native off archive:** under the
corrected session, that archive passes three fresh real
SDL-window checks using the dummy display driver: wait and close, public F4
state load, and the public Phone-menu Reset. A queued raw-UART host endpoint
retains its bytes with zero delivery and zero initial/paused off polling. While
the old phone is off, CPU, clocks, UART, NOR, native sound and interrupt state
stay unchanged. The window shows
**Phone is off — Reset to restart**, retains the last native LCD image, and
accepts those host controls. Loading the off archive remains stopped; Reset
starts a fresh guest. Each normal user close returns status 0. This connects the
complete native shutdown result to the retained host window. Physical shutdown
from a key is established separately by the following recorded route.

Ignored closed evidence:

- `artifacts/devices/alcatel-ot756/hle-investigation/native296-semantic-audit/closed-original-cleanup-pin-blocker-proof.json`,
  SHA-256 `08ba45d6424933fc65302b3ca3e5d6399cebe5c0332acf16a3f8262e01163d32`.
- `artifacts/devices/alcatel-ot756/hle-investigation/native300-semantic-audit/closed-full-native-normal-power-off-proof.json`,
  SHA-256 `7653d9ac563d14d95b61ee2097b8b6a37dbc58d4d057d1adaa1481fa4f60ad00`.
- Corrected-session SDL checks:
  `artifacts/devices/alcatel-ot756/native300-host-retention-check-r2/report.json`,
  SHA-256 `c437f3a26680531de64d7fd7ee7eb4d3789f9584e33b10583445fa2431592ce8`.
- The first empty-endpoint SDL check is retained separately at
  `artifacts/devices/alcatel-ot756/native300-host-retention-check/report.json`,
  SHA-256 `78456f8550fea288e6995a6851486bf0269f5aa0ccd0c0f4e86470beb3a74988`.
- `artifacts/shared/ot756-port/focused-130-off-serial-window-20261026.json`,
  SHA-256 `8dbe6883b56d11bbe0e0fba6a17fcfae5bb5848bf9fc8bb3499eedb54e9de4bf`.
- `artifacts/shared/ot756-port/focused-127-r2-shutdown-pin-20261026.json`,
  SHA-256 `06a28f9d572dc000dcc9d218e36d9b21638cb4478ef0286fb996093f54ea12f5`.

Full regression is deferred for this milestone. See [host controls](host-window.md)
and the preserved [normal shutdown scope](virtual-time.md) for related evidence.

## Physical End-key normal shutdown, 2026-10-26

**CONFIRMED — captured native physical route and retained host window:** the
Home reached after the recorded Settings-to-Home transition accepts held End,
then completes original normal shutdown. Native302 uses only public press,
hold and release; original duration80 (decimal; `0x50`), unit3, becomes174frames
and delivers1681.
The later continuations add no contacts, native API calls, timer changes, CPU
edits or time overrides. They retain the archived `legacy1024` frame grid with
quantum1000 and32 counter ticks per opportunity.
This establishes that captured route, rather than every possible starting state.

The preserved failures distinguish host barriers and missing input support from
lost firmware messages. Native302 meets the existing active-GIF save barrier;
306 records the same optional checkpoint as `SKIP_BUSY` and lets GIF work finish.
310 proves both timer packets0E02/0C25 remain owned by GUI0062 while a native
filesystem task advances. In312 their actual receives occur at10284/10313;
cleanup returns, flags reach7, generic2/specified3 run, and original `E12260(1)`
is entered at14461. No conclusion relies on the already-set5691 byte or the
unknown meaning of032CC680.

312 then stops at a real public mode0 timestamp request from SDK task1CBC,
event91/tag0148. The [public logger input](error-log-timestamp.md) now admits
that original no-payload ABI with initialized task/profile, sparse frame,
original caller, clock and ring ownership checks. Focused132 passes147 selected
cases, including34 new mode0 cases. Runtime316 is exactly that tested code;
its CLI fingerprint is `df1c04fab34913fb19039b777d8e883799069deb9d5f2f05be063828d96133b3`.
The later133 repair concerns a separate mixed finite-stack archive handoff;
it is not included in316 and does not change this actual SDK-stack path.

316 resumes healthy312 checkpoint14000, before the request. Original `E12260`
therefore executes naturally again at316 opportunity461; this is the same
physical-gesture lineage, not a second gesture or a host API replay. Its real
SDK timestamp pair and native ring stores retire. Native priorities reach50,
the storage queue falls35→20, and original bounded volume scans advance.
322 continues that saved native work until the queue is empty. `B36672` returns0
with busy byte0 at322 opportunity12504; native NOR is ARRAY with no pending
operation. Normal `B39D7C` follows at12616. Original halfword stores at`B4279A`
and`B427AE` issue prepare16 at12704 and off1 at12705. The result is native
`POWER_OFF`, exit0, no errors, with prepared readiness observed. All16 committed
NOR sectors equal the durable file; completed NOR operations reach28,975.
Historical channel PIN7 and current stored PIN3 remain separate.

The closed322 audit verifies nine containers,483 saved blobs, complete saved
CPU/work metadata and all1006 immutable runtime files. Three new real SDL-window
checks (dummy display/audio drivers) load this physical-off archive: wait/close, public F4 load and Phone-menu
Reset. The old off phone retains CPU, device time, UART, NOR, sound, interrupts,
configuration, counters and all six persisted memory extents. Waiting and loading
poll no serial endpoint; Reset polls only the fresh replacement. Queued NUL/FF/AT
bytes remain undelivered. The window stays open with **Phone is off — Reset to
restart**, retains the last native GRAM image, and accepts those controls.
Each normal user close exits0 without an error. No black/blank LCD is supplied
by the host. No fresh-boot or full-regression result is added by these checks.

Ignored closed proofs:

- `hle-investigation/native312-semantic-audit/closed-physical-admission-logger-blocker-proof.json`,
  SHA-256 `125f091153e229aeacbb526f27427938b38eee6c8cdea54e7c9b9c3abc355509`.
- `hle-investigation/native316-semantic-audit/closed-physical-native-cleanup-progress-proof.json`,
  SHA-256 `2f83f34f73846216b3d46fdc5f1df20258d8a31723508b0419da5d7eec78dcd4`.
- `hle-investigation/native322-semantic-audit/closed-full-physical-native-power-off-proof.json`,
  SHA-256 `b22cd6c799ddf90bbc67e4e881a3d919ed99bc21b2c6b25fc8b7a87d7b61589e`.
- `native322-host-retention-check/report.json`,
  SHA-256 `22113da5c5e9b3d2271eda501f459294714940ce998d0b97f4c425a9d14bb243`.

These paths are under `artifacts/devices/alcatel-ot756/`. Historical270/272 and
302/312 stopping points remain preserved. Physical electrical timing, other
starting-state shutdown routes and exhaustive lifecycle coverage remain outside
this acceptance.
