# OT-715 status

Updated 2026-09-27. **The original firmware boots to an interactive menu with
the local NTS SIM.** Select opens the carousel; Down moves from Phonebook to
SMS. Original ARM/Thumb code renders and handles these actions. Games and
user settings persistence remain unproven. OT compatibility HLE is enabled
by default.

## Furthest verified progress

The clean reset in `artifacts/ot715-board-irq-reset` executes reset/vector boot,
scatter loading, RTOS initialization, scheduling, timer IRQs, graphics and
startup audio. Native ADC callbacks run at ticks 8897/8906; the firmware's
two-sample classifier produces 21. The original animation finishes at 12682,
then the native SIM service selects the warning screen at 12693. By 13999,
there are 53,864 GUI stores, 26,600 LCD word writes and 11 changed captures.
Protected NOR remains unchanged.

The earlier absent-card run establishes **MILESTONE_FIRST_UI_KEY_EVENT** and
**MILESTONE_RECOGNIZABLE_FRAME**. Display recognition is manual, not an
automatic nonblank-frame heuristic.
Retained-guest continuation through 15783 completes key requests 1/2/3 with
matched acknowledgements, stops, releases and cleanups. Warning state 8 ignores
these navigation keys by design; delivering them does not prove a menu.

## Local SIM and interactive boot

`--sim` selects the shared synthetic NTS card. F9 inserts/ejects and restarts
the real firmware, retaining committed phone NOR. `--no-sim` selects the
default absent card. Physical hotplug detection is unresolved, so insertion
does not invent a card-detect interrupt. Calls and GSM network I/O are outside
scope. LG retains its existing transport and controls.

The integrated reset in `artifacts/ot715-sim-timer-reset` performs original
C300 reset, ATR parsing, IRQ8 and 106 APDUs by tick 16248. The original UI query
at 12188 returns success and presence byte 1; the native provider and manager
also hold state 1. The firmware has read EF-SPN/NTS, IMSI, all five SMS records
and all five phonebook records. Protected NOR remains unchanged. Standardized
SLEEP receives `9000`; bounded resources `1309=5`/`130A=3` schedule native idle
timers (34 observed requests by 14999), without injecting timer callbacks.

The native audio-disable packet `035E 0000 0000` now completes at 16250.
After updating only its host device adapter at the stopped header, the retained
original guest reaches 19876 without a trap. Physical Select opens the menu;
Down changes the highlight to SMS. Two key tones complete through native
queues and IRQs. This establishes **MILESTONE_INTERACTIVE_MENU**, manually
verified from native key consumption and the resulting original frames.

The checkpoint has 1,368 context switches, 102,428 GUI stores, 57,795 LCD word
writes and 22 changed frames. Protected NOR remains unchanged. This is a
reset-origin retained-guest integration run; a separate uninterrupted reset
with the final packaged executable is not yet claimed. See
[interactive boot evidence](docs/ot715-interactive-boot.md).

SIM activity changes heap order. Startup audio now follows bounded native
allocation links rather than captured addresses. Its complete original
100-byte sequence plus 12 bytes of padding passes, with native B7/ack/stop.
The release guard now allows normal queue scheduling after the producer's
frame, retaining completed-action and source checks.

## Implemented hardware and deliberate approximations

- Separate raw loader, reset/vector aliases, executable mappings and provisional
  low-RAM remap; original ARM/Thumb bootstrap and RTOS execution.
- IRQ controller, free-running/compare/frame timers, action countdown,
  idle/wake and delivery after the native outer gate.
- Physical keypad matrix/IRQ2 and guarded automatic startup contact.
- LCD command/GRAM backend and original GUI-surface observation.
- Delayed NOR command/status lifecycle and sparse persistence in fifteen
  64-KiB data sectors; code/resources remain protected.
- Board serial controls and delayed ADC, including masked source-3 events;
  A800 configuration and optional C300 local SIM transport.

Default HLE supplies guarded missing factory resources, virtual clock/panel
settings, battery/ID/input samples, and silent DSP lifecycles. ADC6=1023 and
classification bounds=1024 are provisional virtual-board choices, not recovered
calibration. Two one-use offline radio omissions avoid uninitialized enqueue
tails. Unknown resources/commands still stop explicitly. Strict mode retains
the erased-directory tag-10 diagnostic.

No GUI, application, scheduler, CPU exception, IRQ or flash-status HLE is used.
Physical clock rates, peripheral timing, calibration and electrical reset/IRQ
polarity remain partly unknown. SIM files persist across F9 phone restarts but
not emulator process restarts. UI settings/game persistence remains unproven.

## Validation and packages

Recent focused checks include 101 generic pending-hook tests, 112 key/startup
cleanup tests, 111 dynamic-allocation tests, 123 release timing tests, 29 SIM
serial tests and 13 shared-card tests, all without skips. These selections
partly overlap. Host SIM controls passed 135 checks with two existing Windows
symlink skips; five revised F9 restart checks also passed.

The shared pending-hook filter reduced a short equivalent reset from 3.075 s
to 0.924 s (3.33x), with identical CPU/RAM/NOR/device state. It changes host
callback overhead, not emulated device timing; this is not a frame-rate claim.

Full regression is running in a completed prefix and its remaining tail.
Two stale test fixtures have been corrected; the historical short-power-press
idle check is being made explicit. Final results are pending. Both debug and
release executables have been rebuilt from production checkpoint `3a64fc5`,
with clean-staging and installed runtime self-tests passing. The package audit
and LG firmware smoke checks remain in progress.

Next: complete final validation, then exercise local applications, games and
settings persistence. See [SIM controls](docs/ot715-local-sim-controls.md),
[SIM evidence](docs/ot715-sim-serial.md), [sound allocation](docs/ot715-startup-stream-allocation.md),
[performance](docs/ot715-host-performance.md) and [handoff](docs/ot715-resume.md).
