# Alcatel OT-756

Ordinary launches include [console boot progress](console-progress.md): actual
5,000-quanta steps through an approximate 70,000 total and one-shot native
camera/Home stage notices.
These convenience hooks inspect no display and do not establish visual output.

## Status and scope

OT-756 is primarily for development and investigation: current execution can
take multiple seconds per frame. Recorded Home, menu and game results below
establish their specific routes, rather than generally responsive playability.
Sound is best effort; live MP3/AMR decoding is unsupported and MP4 playback is
not confirmed. The [offline anthology exporter](ringtone-anthology.md) uses
ffmpeg for compressed tracks, independently of the emulator's sound codecs.

The supported original image can be launched directly, without a model flag
or configuration file. The [runtime defaults](launch-defaults.md) select the
validated HLE profile. SIM is absent unless `--sim` is supplied. Windowed work
is unlimited by default; headless work defaults to 10,000 opportunities.
Explicit configuration values and work limits remain effective.
The runtime clock defaults are `counter32768`, `instruction-budget`,
`quantum=2000` and four raw ticks per epoch. `--legacy-clock` restores all four
legacy defaults: `legacy1024`, `legacy-yields`, `quantum=1000` and 32 ticks; an
explicit `--quantum` wins. Diagnostic `OT756Profile()`/`load_profile()` defaults
remain historical. Old save states require their captured profile and clock;
they are never silently retimed. These virtual units are not a CPU MHz claim.

The [current clock/lifecycle validation](clock-lifecycle-2026-10-27.md) uses
three separate stages: cold reset to visible Home, saved Home to Menu, and
Menu to normal shutdown through actual physical End contact handling. Fresh009
records 4,473 safe Home observer samples, below its full stability criterion.
The stages do not claim an uninterrupted final-tree reset-to-off run. The
[28 October closure and follow-up](validation-2026-10-28.md) record native
[Photo](camera.md) and [Video](video-camera.md) initialization, blank capture,
ordinary Back exit to Photo/Video and physical reopen with 2,000 settled epochs
and exact archive checks. Temporary captures are discarded by real native
confirmation; album durability and general playback remain separate. Historical
v1 LCD composition results retain their original scope.
The [shared image-widget guard](shared-image-widget-layout.md)
prevents the separate null-descriptor vector corruption and passes settled
Home/Menu/Back from the preserved source; the native no-image placeholder and
release timeout remain documented.
The final fresh-Home check and full regression remain deferred. Native
MIDI investigation remains cancelled.

**[Original reset to native Home is observed](home-acceptance.md).**
Uninterrupted native144 executes the normal Home initializer and return,
writes new LCD pixels and retains visible Home for another 10,000 ordinary
opportunities. Its diagnostic whole-run status is STOPPED0. The [physical menu
route](menu-leaf-type.md) also opens the icon menu, navigates and returns to
standby through original callbacks.

The [game continuation](games-evidence.md#native199-practical-first-level-playability-with-shortcuts)
now reaches Gulo's Tale's first-level exit branch using the authorized position
and animation shortcuts. Physical Fire runs the native collision path and the
game writes its own completion state. This route is accepted as practical
first-level playability. The capture still shows the level scene; unassisted
completion and clean application exit remain unverified. M6 is partial.

[Direct typing](direct-typing.md) follows OT-715's original-editor API approach.
Native168 accepts basic-number insertion in the saved native editor: host `200`
changes `1` to `1200`, while the equal-budget control remains `1`. All original
calls return, full CPU context is restored and real IRQs run during redraw.
Native177 then normally reloads an idle field and types `3` through the same
original APIs, producing `12003` versus control `1200`. Native178 inserts
`A` and Cyrillic U+0416 in the real SMS composer; the control stays blank.
Both pairs complete their native calls, preserve full CPU/frame/output and
deliver an original native timer-assisted GUI wake. Message sending, other
custom editors and clean game exit remain unaccepted. The
numeric-contact fallback is shelved.

Native211 reaches the real browser Enter address dialog. Native205 then types
`example.invalid` after its original `http://` prefix through the same native
editor APIs; the equal-budget control retains `http://`. Original insertion,
wide encoding, cursor and redraw execute normally. The separate HTML-field
character queue retains controlled coverage only; see [direct typing](direct-typing.md).

**Phone → Change language** shows concise [OT-756 instructions](language-instructions.md)
for My Settings → More settings → Languages, including the supplied Russian
labels. The route and save-on-leaving behavior are verified in the original
binary. Native198 physically marks English and executes both original setters;
native225 observes both successful storage returns and queue retirements.
A separate [NOR-only cold restart](settings-evidence.md) reads the saved values and renders English Home.

**Interfacing → Wired AT / UART 0 / UART 1** exposes [native AT and raw serial
byte ports](uart.md) through Console, Command line or TCP. Native249 returns
`OK` through the original cable-service producer, UART0, parser and transmitter.
Wired AT and raw UART0 have exclusive ownership of the same peripheral.
UART0's **Force UART enabled** checkbox requests that original initializer;
native253 handles bounded junk, an unknown command's `ERROR` and a subsequent
`AT`/`OK` without a crash. UART1's override requires prior native initialization.
FIFO timing and service activation include virtual policy; other commands and
an optical IrDA peer retain their own acceptance limits.

The [no-SIM emergency-call route](calls.md) reaches the native outgoing SOS
screen for112 and switches its Hands-Free control to Quiet through physical
OK without a crash. Cellular connection and audible speech remain unsupported.

The native [Infrared control](infrared.md) enables its driver through Tools.
After the authorized one-request timeout shortcut, native expiry closes the
driver. Physical re-enable then books the normal55,251-tick interval and stays
enabled for500 further opportunities. An optical peer is unsupported.

[Best-effort sound](sound.md) joins original indexed commands, uploaded bytes,
buffer consumption and IRQ/completion handling to host PCM output. MIDI/WAVE
metadata is authoritative; header-identified IAL/SEQ reuse pure decoders.
Voices and processor allocation/timing are virtual policies. Direct native
auditions and all four MIDI/WAVE interruption directions pass, including actual
SDL playback ownership during cancellation. The phone's sound-menu and
Java-player start routes remain separate acceptance requirements. The
[sound-file inspection tool](sound-resource-boundaries.md) reconstructs logical
files; earlier contiguous WAV carves crossed unrelated filesystem records.

The [virtual Photo camera](camera.md) initializes, captures a black JPEG,
renders it through native display operations, releases its JPEG allocations,
exits and reopens. The discard route is C in Camera review, wait for the
native loss confirmation, Select to discard the temporary shot, then C from the
resumed viewfinder to return to Photo/Video. Select reopens Camera. Repeated C
contacts while the question is appearing can cancel and reopen it; wait for the
actual dialog. The [Video camera](video-camera.md) records neutral blank YUV420 frames
through its original H.263 encoder; physical left soft key starts and stops
recording. A positive-duration recording reaches the native retained-clip review.
Its ordinary C/discard route and physical exit/reopen are checked separately
from album-save durability or general playback. Reopened previews settle for
2,000 epochs with exact archive checks.

The processor policy supplies RGB565 zero previews, immutable black JPEGs and
128×96 planar YUV420 recording input (Y=0, Cb=Cr=128). After the native complete
read/ACK/0505 handshake, one future deadline 3,280 raw ticks later permits the next blank frame. One unconsumed frame blocks another. Scalar reads reuse bounded storage;
the model issues no LCD writes and uses no host camera. This is virtual timing,
not sensor calibration. Historical v1 stale-LCD results are retained in the
camera evidence. Short Deny/End (F11) follows a separate Home route; its
[shared absent-image guard](shared-image-widget-layout.md) prevents the preserved
vector corruption. Native no-image placeholder and release timeout remain
separate documented limits.

The native initializer also updates two persistent [factory policy slots](factory-policy-slots.md).
Their bounded 32-KiB program/erase units are separate from the 54-sector user
volume. Adjacent loader/code bytes remain protected; ordinary status, tick
completion, durable storage and save-state validation govern both slots.

[Custom MIDI playback](host-midi.md) uses `--headless --play-midi FILE` to play
an external `.mid`/`.midi` and render `audio.wav`. Add `--mute` for capture only.
This explicit host-engine mode does not boot the phone or open its storage.

[Stopped phones and visible errors](runtime-errors-and-power.md) preserve the
window after native power-off or an execution error. Error notices remain
visible, and Reset/load controls remain available. The original normal shutdown
producer, storage flush and complete cleanup reach guest power-off. The captured
Home→held-End route also completes that original shutdown without an API shortcut.
Its physical-off archive passes SDL-window wait, load, Reset and close checks;
queued off-state serial bytes remain undelivered. Other starting states retain
their documented limits.

Earlier native175/176 continuations complete a bounded media-loader loop and
reach another finite image-table phase; the display remains in loading.
This is native progress rather than gameplay acceptance.

The [snapshot performance audit](performance.md) verifies exact 100-opportunity
guest-state equivalence after reducing repeated archive-reference scans.
Explicit [virtual time allowances](virtual-time.md) support bounded timer
investigation without changing the default profile or writing guest timers.
The [performance record](performance.md) distinguishes bounded host-cost
improvements and complete-state joins from final isolated Home-to-menu latency.
The [current lifecycle record](clock-lifecycle-2026-10-27.md) records repaired
startup writer/factory behavior, IRQ logging and queued-latch semantics, the
separate Source0 cleanup sample, and the native power-byte predicate. Earlier
[validation](validation-2026-10-26.md) and
[package/AT evidence](validation-2026-10-25.md) retain their dated scopes.
The final configured regression runs after implementation and remains pending.

## Run and configuration

Launch the supported external image through the same launcher as the other
phones. Image detection selects OT-756, and its best supported HLE profile is
enabled by default. SIM is absent unless requested:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --sim
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --machine alcatel-ot756 --sim --output artifacts/devices/alcatel-ot756/my-phone
```

Omit `--sim` for native no-SIM startup. Windowed runs are unlimited by default;
headless runs default to10000 opportunities. Use `--max-quanta 0` for an
unlimited headless session. An exhausted budget is not a boot pass. See
[launch defaults](launch-defaults.md) for settings and diagnostic overrides.

The earlier “diagnostics” name described the port's initial reset and inspection
tools. It did not identify the supplied image as a diagnostics ROM. OT-756 now
uses the normal multi-device launcher, host window and model-owned state adapter.
Its firmware executes original startup, Home, menus and applications.

A JSON `--config` overrides model policies. Board inputs, missing-ROM imports,
LCD projection and peripheral timing include documented virtual policies;
they are not recovered factory values. The supported image is16777216 bytes,
SHA256 `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
C-derived evidence and vector-finder inputs are not runtime dependencies.

## Controls and host features

The [keypad window](host-window.md) uses all24 native contacts, the physical
layout and Phone/Original numpad arrangements. Arrows/Enter navigate; Backspace
or Escape is C; F5/F6 are the softkeys; F10/F11 are Accept/Deny; F7 is
Personal/Camera and F8 is the alternate Call/End contact. Physical contacts run
through the firmware's scanner, messages and UI callbacks.

F2 saves, F3 selects the next slot and F4 loads. **Phone → Reset** retains
completed NOR data. **SIM** or F9 changes the local test SIM through a restart.
**Emulation → Allow direct typing** enables the original editor APIs for numbers,
SMS and browser URLs. **Phone → Change language** shows the model's
[key shortcuts](language-instructions.md). [Interfacing](uart.md) exposes the
model's serial services; endpoints start Off.

| Service | Implemented scope | Remaining limits |
| --- | --- | --- |
| Startup/RTOS | Original reset, scatterload, native allocation/tasks, scheduling, IRQs and fresh native Home | Virtual reset remap and hardware-service policies |
| Display/input | Original startup/Home/menu pixels, tagged16/18-bit GRAM, physical key press/release and native menus | Physical panel wiring and exhaustive keypad/repeat coverage |
| Local SIM | Native ATR, card commands/file reads, inserted Home, reset-based presence selection | Hot insertion, cellular registration and physical electrical timing |
| Text | Native number/SMS/browser-URL insertion with paired controls | Separate HTML-worker fields have controlled coverage; message sending unaccepted |
| Games | Gulo's Tale first-level completion using authorized position/animation shortcuts, accepted as practical playability | Unassisted/later levels and clean menu return |
| Storage | Native language writes/queue retirement, separate NOR-only cold restart and English Home | Other settings/records retain their own evidence limits |
| Serial | Two raw UARTs, native receive/transmit IRQ paths and host endpoints | See current [UART/AT activation](uart.md) scope |
| Infrared/calls | Native activation, shortened timeout/disable and normal re-enable; no-SIM112 outgoing SOS and Hands-Free switch | Optical transfer, cellular connection and speech audio |
| Lifecycle | Version-2 state, active saved continuations, reset retaining completed NOR; captured held-End and full native normal shutdown retain the window, errors remain visible and off-state serial input stays paused | Other shutdown starting states and exhaustive windowed lifecycle retain their recorded scopes; active GIF continuations refuse snapshots safely |
| Audio | Original channel commands/upload/IRQ completion, direct MIDI/WAVE auditions, real mid-track cancellation/replacement, volume/mute and state support | Generic voices, bounded codecs/durations, phone sound-menu and Java-player join |

Storage is `ot756.nv` under the selected output directory. Use `--nvram` to
select it independently. The native status-register family and writable
volume `[0x02800000,0x02EC0000)` use54 ×128KiB sectors; code, calibration and
factory records remain protected. Only completed program/erase operations
persist image-bound deltas. [Settings evidence](settings-evidence.md) joins
native language writes and retirement to readback in an independent cold boot.

`--fresh-nvram` restores the image baseline; ordinary reset retains committed
deltas. `--read-only-nvram` loads existing deltas but rejects guest writes.
Fresh native filesystem initialization can consequently fail normally.

Save states cover CPU banks, mutable backing, pending devices/NOR, clocks,
IRQs, LCD, physical contacts and power state. Transient hooks are rebuilt;
foreign image/model/policy states are rejected before live adoption. Host
serial endpoints are closed after a successful reset/load. A failed validation
preserves the existing session. State snapshots are separate from NOR-only
persistence tests.

## Validation and limitations

Use `scripts/validate_ot756_milestones.py` with `--scenario reset` and a named
`--output` folder for a repeatable M1 gate. `startup-admission` accepts the
explicit `--config` profile documented in [startup inputs](startup-inputs.md);
`cold-off` checks the separate default no-admission shutdown route. `lcd-startup`
checks the original startup frame with the explicit profile above.
`all-supported` currently runs only
that reset scenario and explicitly lists later scenarios as NOT_RUN.
`cold-home` runs until the current diagnostic/budget and reports failure until
native Home is actually validated. Menu/game/persistence/lifecycle scenarios
report NOT_RUN instead of reusing reset success.

`scripts/inspect_ot756.py` reports all eight vectors and key-table metadata.
`scripts/inspect_ot756_resources.py` follows bounded native record links and
reports metadata without dumping private field contents. Production modules
depend on neither the supplied C nor the external vector scanner.

Tests use external `OT756_FIRMWARE`; unset means SKIP, while a configured missing
or wrong image fails. The focused HLE checkpoint configures the locally
available LG and OT-715 images as well as OT-756. The historical lower-initializer
selection passes239 cases with zero skips. Original reset022 independently
confirms the six sequential native3001 initialization calls and returns. It
executes24 first entries and17 noninitial frame continuations, then stops
before the25th loaded task entry can execute. These are not41 distinct task
starts or proof of IRQ wakeup. Later031 has41 first entries and49 noninitial
resumes across32 contexts, with natural IRQ/causes still0. Historical v4
passes203 focused plus20 disjoint lifecycle checks on its unchanged tree.
Historical v6 passes58 new plus273 retained cases in two batches. Its144
boot-metadata NOR operations and11 request retirements do not pass
Home, native settings or NOR-only cold restart. Full regression was postponed
at that checkpoint; its wrap-up004 was stopped at the user's request,
so no current full-suite pass is claimed.
Remaining conditional skips
cannot establish coverage of their skipped scenarios.
See [milestones and validation](OT756_STATUS.md) for exact commands, results and blockers.

An independent persistence validation procedure remains an acceptance test to
implement: cold process A must change a native setting, retire its native queue
and complete protected NOR operations; process B must cold boot from the external
image plus only process A's saved deltas, with no fresh flag or save-state load,
and read that setting natively. No successful procedure is claimed today.

## Evidence index

- [Native100% battery report, SPI input and bounded factory policy](battery.md).
- [Virtual blank camera, native processor handshake and controlled state coverage](camera.md).
- [Reset, vectors and mapping](reset-evidence.md).
- [Resource ABI and native record inventory](resources.md).
- [Native bootstrap context observations and startup continuations](native-contexts.md).
- [Bundled GulosTale identity and original VM callbacks](games-evidence.md).
- [IRQ gate and owned causes](irq-evidence.md).
- [Native interrupt-initializer configuration pair](irq-setup.md).
- [Native command012B stored mailbox control](mailbox-control.md).
- [Source1 periodic clock, corrected defaults and retained legacy evidence](frame-clock.md).
- [Source1 coherent frame-number snapshot and native037 boundary](frame-snapshot.md).
- [Task1002 coherent log timestamp and native M4 observation001](log-timestamp.md).
- [Task1008 finite primary/ring error-log timestamps and controlled validation](error-log-timestamp.md).
- [Disjoint task1002 native material hash-tail contract](task1002-hash-tail.md).
- [Optional property-word input](property-word.md).
- [Native serial-material transactions](serial-material.md).
- [Bounded NOR-property entry HLE](nor-property.md).
- [Host performance measurements and limits](performance.md).
- [Disabled18 deadline pair and native038 return](deadline-timer.md).
- [Known-disabled25 queued pair and active-write boundary](queued-timer.md).
- [Owned Source0 timer IRQ and coherent frame fields](source0-timer.md), with [current cleanup and lifecycle evidence](clock-lifecycle-2026-10-27.md).
- [Source1 command80 observation and historical039 pre-store boundary](frame-power.md).
- [Separate source1 quiet-sample policy and selected validation](source1-sample.md).
- [Task3003 fixed-global constructor and first-free slot fills](fixed-global-fill.md).
- [Native M3 validation scenario, explicit profile and evidence limits](native-m3.md).
- [Timer-bank instructions and unresolved comparator/IRQ protocol](timer-evidence.md).
- [Guarded free-counter alarm and virtual source7 ACK contract](free-counter-alarm.md).
- [NOR software family and durable primitive operations](storage-evidence.md).
- [Original protected lower-NOR execution and bus coherence](flash-execute.md).
- [Original FT17 whole busy-cycle epoch yield and exact native comparison](nor-busy-poll-yield.md).
- [C000 lower-NOR worker, interworking and current permission boundary](lower-worker.md).
- [Native3001 sequential lower initializers and v3 contract](lower-initializers.md).
- [Native4002 entry/barrier wait and bounded v4 scope](worker4002.md).
- [Native copied and transformed code RAM](runtime-overlay.md).
- [Two resource-backed initialized-data fields and owned v7 contract](copied-data.md).
- [One empty directory-list prefix and owned v8 contract](directory-prefix.md).
- [Unbacked library target and mapping audit](mapping-blocker.md).
- [Guarded virtual memory imports](rom-library.md).
- [Bounded serial and board configuration](serial-evidence.md).
- [Two native UART ports, byte FIFOs and host endpoints](uart.md).
- [Historical secondary byte serial channel with a disconnected peer](a800-serial.md).
- [Native1007 auxiliary configuration and explicit virtual inputs](aux-serial-config.md).
- [Startup external-port configuration and native failure boundary](external-port.md).
- [Opt-in indexed external link, native initialization and GUI continuation](external-link.md).
- [Native sparse channel configuration and shared E800 ownership](channel-config.md).
- [Native startup address-field configuration and bounds](window-config.md).
- [Bounded E2 initialization and explicit virtual startup sample](platform-services.md).
- [Additional native configuration and LCD dependencies](board-config.md).
- [Native startup-contact admission and cold OFF](startup-inputs.md).
- [Binary keypad matrix, numeric codes and unresolved IRQ routing](keypad-evidence.md).
- [Host keypad layout, provisional physical bindings and numpad arrangement](host-window.md).
- [Milestones, tests and current blocker](OT756_STATUS.md).
- [Shared device contracts](../../shared/device-contracts.md).
- [Shared CPU limits](../../shared/cpu-backend.md).
- [Shared state container](../../shared/save-states.md).
- [Saved boot progress and restricted older-checkpoint compatibility](saved-boot-progress.md).
- [Native card-channel prefix and next configuration boundary](card-channel.md).

Evidence labels distinguish CONFIRMED, STRONG INFERENCE, TENTATIVE and UNKNOWN.
Evidence kind (C, BINARY, FIXTURE, NATIVE_RUN) is recorded separately. Physical
reset visibility/remap, reset RAM contents and clock calibration remain unknown;
the bounded virtual policies are documented rather than claimed as factory facts.


## Historical progress

The following paragraphs preserve earlier run-specific findings and limits;
their then-current unverified milestones are superseded only where stated above.

The [virtual battery](battery.md) now reaches an original native report of
**100% with normal voltage status** in saved-reset continuation097. Sampling,
calibration, filtering and output stores execute as instructions. Boot work
has resumed toward No-SIM and SIM insertion. Native098 draws the camera-themed
beginning of the startup animation, as identified by the user. This does not
establish a full-battery LCD icon or completed boot.
Focused checks and the preserved concurrent-tree result are recorded in the
battery guide. Full regression remains deferred.

**The native No-SIM screen is now observed in saved-reset continuation114.**
The original LCD output reads "SIM card is absent or cannot be read" in Russian.
This passes the requested partial milestone; the whole run later stops at a
separate timer-body check. Its [application-activity correction](source0-mailbox-availability.md#application-activity-does-not-authorize-timer-inputs)
passes83 selected checks and lets116 run3000Q without a trap, retaining the
same screen (whole result BUDGET_EXHAUSTED2). That absent-card run does not
establish inserted startup, Home or a fresh-storage full boot. See the
[capture, checkpoint and exact scope](boot-progress-2026-10-23.md#native-no-sim-partial-milestone).

The [local test SIM](sim-card.md) adds a bounded virtual byte controller,
`--sim`, insertion/ejection through host reset, and in-flight card save states.
Controlled original-instruction fragments cover ATR and T=0 traffic. Original
reset117 receives both ATR bytes through native IRQ8 and completes its first
architectural return before a separate timer-bank read stops the second callback.
Full inserted-card initialization and Home remain unverified.
The later [bank0 timer](card-timer-bank.md) lets118 complete94 SIM commands and
13 file reads before a separate nested source1 context guard. The camera-themed
startup animation remains visible; full handset readiness and Home are unproved.
The [Source1 frame extension](source1-nesting.md) then passes the legitimate
nested interrupt.120 continues20000Q without a trap, reaching113 card commands,
14 read file IDs and3246 completed NOR operations. Its whole result remains
BUDGET_EXHAUSTED2 at125992Q; the camera frame is unchanged.277 selected current
checks pass across the recorded first runs and affected-only repairs, plus
five repeated rejection checks. Full regression remains deferred.
The later [inherited-register correction](irq-registers.md) passes60 selected
checks and lets123 draw native wallpaper, date/time and soft-key labels beyond
the camera animation. A separate ARM LCD redraw guard stops the run; completed
Home and interactive input remain unverified.
The [ARM transparency extension](lcd-transparency.md) passes that redraw and
continues6000Q without a Trap.124 retains native wallpaper/date/time/soft-key
output, with35 selected LCD checks passing after one fixture-clock correction.
Its whole result remains BUDGET_EXHAUSTED2; Home identity/input and fresh boot
acceptance remain separate.
The [native keypad endpoint](native-keypad.md) now routes physical SELECT
press/release through IRQ2, the scanner/client messages and the active standby
callback, including its return.201 selected keypad/state checks pass. The next
screen construction stops on a native FFFF child-index read; interactive menus
and a fresh-storage full boot remain unverified. Full regression stays deferred.

Known HLE services now follow the [general availability rule](hle-availability.md):
ordinary new callers use the understood service without application-specific
allowlists. Memory imports, passive counter fields, stored configuration, PWM
and CP14 output have been generalized; unsafe memory/protocol use still rejects.
The [mailbox migration](mailbox-availability.md) now removes producer/callback
catalogs and supports opaque127-word storage, causal demand and independent
known replies. The [stable queued ACK repair](source0-mailbox-availability.md#a-queued-acknowledgment-survives-journal-aging)
then passes the aged-history stop in native087. The [GIF import service](gif-library.md)
passes088's missing0400193C import. Native091 reads/decodes the image through
the original callback, row consumers and cleanup.092 next reaches simultaneous
queued/deadline events. Their [arbitration repair](source0-mailbox-availability.md#simultaneous-pending-events)
lets093 draw a native battery-discharged warning, the first visible GUI beyond
the logo. The [general NOR-property service](nor-property.md) passes its next
caller restriction;094 reaches a separate halfword source0600F804. Those
historical runs do not establish No-SIM or insertion.
Selected checks and remaining migration limits are recorded in the guide.

This is an **incomplete instruction-level bring-up**. Original reset,
scatterload, native allocation/resource work, initialized task entry and
scheduler dispatch execute on the shared ARM/Thumb engine. The scoped M3
acceptance run043 also joins timer IRQ, native deferred work, waiter resumption,
callback/free/poll and architectural IRQ return. The first requested repository-wide
wrap-up suite preserves11 failures; three test-only repairs pass all215 checks
in the four affected modules. Full002 preserves one LG Composer failure after
12070 passes/34 skips; the unchanged-code isolated recheck passes. Full003 was
stopped before the user-requested deterministic LG Composer harness repair.
Its provisional81 checks and separate final80 host checks pass. Full004 was
stopped by the user's explicit request to skip testing and commit. G1 remains
NOT_PASSED; no current full-regression pass is claimed.

The user's earlier 2026-10-19 follow-up requested a full regression after the keypad
layout change. The
[completed attempt and repair check](keypad-regression.md) preserve
12,678 passes, 5 stale-fixture failures and 34 skips, then all 5 affected cases
passing after fixture-only repairs. No clean full-suite pass is claimed.
The larger port still targets native SIM-unavailable output and local SIM
insertion. The [latest continuation](boot-progress-2026-10-23.md) clears the
allocation-helper, F804 input and later address-field stops, then reaches a
separate native timer-frame boundary. The [nested IRQ extension](nested-irq.md)
passes that body/header path; the [command10 extension](power-command-pulse.md)
then retires the nested mailbox ACK. The [deadline latch correction](deadline-timer.md)
passes the next timer collision;108 reaches78285Q before a separate NOR
byte-lane ancestor-frame restriction. The [general writer ABI](nor-byte-tail.md)
passes it and reaches93911Q/11288 completed NOR operations in110, then stops
at a separate Source0 event-kind check.538 selected checks pass. The
[pending-peer repair](source0-mailbox-availability.md#pending-peer-admission-within-one-cpu-quantum)
then passes105 selected runtime/archive checks and reaches the No-SIM screen
in114. Full regression
remains deferred at the user's request; focused changed-unit checks continue.

Native startup writes a complete 128×160 ALCATEL logo through the LCD controller.
The logical projection uses documented virtual panel policy. Home, interactive
menus, complete animation/gameplay and durable native settings remain unproved. A native
No-SIM screen is an authorized partial criterion and is observed in114.
The historical captures and exact validation scopes are in [status](OT756_STATUS.md).

Boot investigation uses [saved progress](saved-boot-progress.md). Latest050 executes the original task1007
logger but confirms an external-device initialization timeout; the earlier
virtual-unavailable route skipped IRQ10 installation. The [bounded look-ahead](startup-lookahead.md)
separates that completion-policy gap from the pending native GUI handoff and
later SIM transport. No-SIM remains unobserved. The public-logger repair has56
final focused passes; the later full-run result is recorded separately above.

The opt-in [indexed external link](external-link.md) requires native reset
and initialization. Fresh-storage053 executes the original upload, IRQ10
installation/dispatch and startup-ready callback. The bounded loader-header
contract now admits the later task1007 C017 frame. Available-policy062 executes
the91729-word second upload, consumes command62's reply and separate causal
mode-completion event, returns from the native wait and issues66. Its budget
ends with the logo unchanged; No-SIM remains unobserved. Latest ordinary state
is062p12. Old post62 checkpoints without the causal event are rejected.
Retained-storage063 also passes the native bootstrap scanner's three writes
and reaches link initialization. These metadata writes are not durable-settings
acceptance. Failed runs and prior storage remain preserved.

The later native D140 mailbox caller is now supported without adding a packet
or response type. Native066 completes ready3/RX2 and card-channel initialization.
After a trace-only logging repair,067 also completes the original external
reset/mode1 callback and67 reply. The later CC/C8 parameter pair is now modeled;
native069 executes its original stores. The parameterized035E transport then
retires ready4 in071, and073 executes the later C0 setting and gain-packet
enqueue. The committed-prefix protocol then permits the native reservation:
075 independently publishes/ACKs035E and0243, reaching ready6/RX2. The next
stop is another task's native header caller at1565C/SP314F9B8. CPU-only popup
work is observed, while the LCD remains the logo. Latest safe state is075p2;
focused015 passes59 checks on its recorded tree. Earlier channel/mailbox
selections retain their own results in the linked status.
The bounded polling optimization reduces repeated status reads with equal
guest state in matched native trials; UI FPS is unmeasured. Validation and
exact limits are recorded in [status](OT756_STATUS.md). No-SIM and insertion remain
unfinished; full regression remains deferred.

The historical optional mailbox run completes both native
transmissions, including012B/027C and the native ACK. The [common CP14 output
endpoint](debug-channel.md#historical-bounded-output-leaf-contract-v3) has67 selected
passes; the [card-channel prefix](card-channel.md) has68. Historical restored005
executes the prefix/delay/return, then stops at the next C300 write:
`03BB9A26`, halfwordA352 to `0600C300`. No-SIM and SIM insertion are unfinished.

The historical fourth [finite header caller](startup-task-config.md#finite-task5001-header-field-caller)
has38 selected checks PASS (new5001 six+retained32). Same-tested resume011
passes that native header query, then wholeFAIL1 is a different20-byte CP14
sender atFC967C/LRFC9543/SP3154B58. That former scope is superseded by the
common output endpoint above; no new
LCD/No-SIM/Home or completed boot is established.

The historical guarded [CP14 debug sender](debug-channel.md#finite-task5001-sender) has
31 selected checks passing (stream15+initializer16); its initial31PASS/2FAIL
fixture run remains preserved. Same-tested restored010 emits four native marker
words and20 stream words, then wholeFAIL1 is a separate task5001 header query
at1565C/LR1BF83/SP3154B00. Mailbox RX replies and No-SIM/SIM insertion remain
unimplemented; no new LCD surface or complete boot follows.

The optional [task1008 query-status input](task-query-status.md) now admits
exactly two E0 wire replies; default `null` preserves the negative route.
Initial19PASS/1FAIL, repaired4 archive passes, retained51 and registry5 retain
separate attribution. A later actual-handle guard correction has29 selected
passes (final21 new plus8 negative-tail cases). Reusing the untouched fresh
checkpoint, resume002 completes the first native E0 reply/cleanup with byte0;
the second transport completes but is preempted before RX/cleanup. Native18
status/collection/disable now run, then wholeFAIL stops at a distinct mailbox
write06003804/045D before final ACK. No SIM/No-SIM result follows from the
virtual bits or this bounded progress.

The opt-in [native mailbox TX owner](dsp-mailbox.md) models only the first
resource-pointer bank writes, readback, header and strobe. Final38 checks PASS;
earlier30/37 and registry5 retain separate scopes, including the30-run
metadata-only fingerprint change. Final resume003 repeats native publication,
retires deadline18 ACK and reaches task2001's callback-drain clock query.
WholeFAIL1 there (`15538`, SP314FDF8) remains a separate guarded frame. At that
boundary DSP completion/replies, callback completion, second-query RX/cleanup
and No-SIM remained unobserved; this restored progress is not a complete cold boot.

The finite [task2001 callback-drain field reader](task-frame-fields.md#finite-callback-drain-caller)
now has27 selected checks PASS. Probe019's wrong expected return and the
initial22PASS/2FAIL expired-frame fixture assertions remain preserved; repaired24
and final27 selections are separate. Resume004 still FAILS before its first
clock read because an independent, non-due queued program is active. A narrow
callback-only coexistence guard preserves the old producer scope. Resume005
then advances into the native callback selector-enqueue path and wholeFAIL1
moves to the separate control read06004008 atB725EE/LRB725E1/SP314FDB8.
It does not complete the callback or establish No-SIM/SIM/Home/M4/G1.

The later [finite selector gate alias](mailbox-control.md#finite-task2001-selector-gate-alias)
has17 selected checks PASS on the same tree used by resume006. It reuses
stored4008=0 through the original AND/zero store and preserves the old012B
record; no ready or DSP-result input is created. Resume006 passes that control
boundary and completes both native task1008 E0 reply cleanups, then wholeFAIL1
moves to task1008's distinct header read1565C/LR1BF83/SP314C81C. Both virtual
replies0 are data, not SIM presence. No new LCD surface, full callback or
No-SIM/SIM/Home/M4/G1 acceptance is established.

The [finite task1008 header reader](startup-task-config.md#finite-task1008-header-field-caller)
has24 selected checks PASS and preserves the original task1007 route. It owns
only the last native24-byte direct-arena allocation and initialized4016 prefix,
not either optional-ring flag. Same-tree resume007 passes the1008 header path,
then wholeFAIL1 is the same1565C helper under a different task/frame,
SP031523D0/R1003150D38. That caller remains strict and its task identity is
not yet established here. This is bounded progress, not No-SIM/Home/M4/G1.

The subsequent [finite task5000 header caller](startup-task-config.md#finite-task5000-header-field-caller)
has32 selected checks PASS (10 new,14 retained1008, eight retained1007).
Probe023 preserves three mismatched prior-caller annotations; original code
independently establishes the actual descriptor/4018 prefix. Same-tree
resume008 passes the5000 header path, then wholeFAIL1 is timestampB72062/
LRB5CF41/SP315F510 in Thumb/UND mode (CPSRBB). Its cause was UNKNOWN at008
closure; a later exception trace identifies the original CP14 debug-data write
atFC967C entering vector4. No assist is implemented and the timestamp guard
stays strict. No new
screen, No-SIM/SIM/Home/M4/G1 acceptance follows.

Explicit [property-word](property-word.md), [serial-material](serial-material.md)
and [NOR-property](nor-property.md) inputs preserve native correction, hashing
and comparison. The corrected [source1 quiet sample](source1-sample.md) has42
selected checks PASS. Restored continuation002 completes six samples and the
second material initializer: four serial transactions and two NOR-entry calls
are retained across the checkpoint lineage, and native CD683A is reached.
Later restored continuations execute the [fixed-global SDK allocator/name
imports](fixed-global-fill.md#reusable-native-sdk-ownership-and-restored006)
from native task5001, then the [task2001 frame-field getter](task-frame-fields.md).
Resume007 stops at the separate deadline18 configuration read. The new
[deadline18/source0 V2 contracts](deadline-timer.md#active-v2-and-source0-selection)
have38 core checks and10 new active fixtures PASS, with a separately repaired
aged-history fixture. A fresh V2 checkpoint continuation programs native
target407 at frame405. Later [native task configuration](startup-task-config.md)
continues through task1007 fields, task1005 E000 stores and task1008's0810 RMW;
resume004 then FAILS at a new serial-query context. The later fresh v7
checkpoint's resume001 completes the first new error tail (cleanup17), then
FAILS at a [distinct mode80 logger timestamp](log-timestamp.md#latest-task1008-mode80-boundary).
The new [task1008 error-log timestamp contract](error-log-timestamp.md) is
implemented with a fresh-reset state-policy boundary. Its22 controlled checks
and separate59 retained checks PASS. A new cold checkpoint saves the original
prefix with the owner dormant. Its restored continuation completes the first
error log's two counter pairs, then FAILS at a separate task-origin queued25
write (`1BD1E`, LR `B7E175`). The second caller remains fixture-only.
At terminal frame407 the modeled18 due event latches, but native18 status,
collector and ACK are not observed. These
diagnostic continuations are not fresh cold boots or readiness/GUI acceptance.
Native No-SIM, Home and SIM insertion remain unobserved; configured inputs are
not recovered physical identity.
Earlier guarded failures remain in their component evidence.
Two additional [finite task1008 error queries](serial-evidence.md#task1008-finite-e0-tail-extension)
have selected validation; only the first completes in native continuation.
The [day-wrap record](day-wrap.md) separates the native limit, initial full-suite
failures, selected repair/recheck validation and stopped003/004 closures.

The [performance investigation](performance.md) covers native-hook filtering,
quiet-source IRQ prechecking, unchanged-pixel assignment and RGB projection
caching. An early original-reset comparison is 1.68× faster with equal complete
state; this is not native display FPS or a timer calibration. The requested
full-suite wrap-up remains NOT_PASSED after full002's one failure and
stopped003/004, separately from those selected checks.

The ordinary launcher now uses [exact-image auto-detection and Home-tested HLE
startup defaults](launch-defaults.md). No JSON profile is required; the SIM is
absent unless `--sim` is supplied. The model owns its board, storage and policy;
unsupported audio/AT/typing remain unavailable pending their own implementation.
