# OT-715 status

Updated 2026-09-27. **The original firmware boots to an interactive menu with
the local NTS SIM.** Select opens the carousel; Down moves from Phonebook to
SMS. Original ARM/Thumb code renders and handles these actions. Games and
user settings persistence remain unproven. OT compatibility HLE is enabled
by default.

The OT host window now offers a clickable keypad/joystick, confirmed Back,
Reset, Insert/Eject SIM and integer zoom. Escape/Backspace map to OT Back;
F9 changes the local card and restarts. Reset preserves committed phone/card
data. Unsupported firmware behavior leaves the last LCD visible with a
diagnostic and usable Reset control. See [window controls](docs/ot715-host-window.md)
and [native Back evidence](docs/ot715-special-keys.md). LG host code is unchanged.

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

Final source now passes an **uninterrupted fresh reset** in
`artifacts/ot715-final-menu-reset`, including the native audio-disable packet
`035E 0000 0000`. Select opens the original menu at 19063; Down highlights
SMS at 19877; Select opens its submenu at 20691. Three key tones complete
through native queues and IRQs. This establishes **MILESTONE_INTERACTIVE_MENU**,
manually verified from native key consumption and the resulting original frames.

The final checkpoint has 107 card transactions, 1,414 context switches,
109,379 GUI stores, 60,800 LCD word writes and 23 changed frames. There is no
trap, mid-run code replacement or host-written CPU/RAM state. Protected NOR
is unchanged at every checkpoint. The run used source verified identical to
the rebuilt executables; separate packaged smoke checks also pass. See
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

All 3,780 collected regression cases ran across the original prefix and its
remaining tail: 3,774 initially passed, four stale OT test assumptions failed,
and two Windows symlink-privilege checks skipped. The analog caller, IRQ test
device, resource-padding and default-idle expectations were corrected in tests
and passed focused reruns. The native gate/IRQ contract and isolated idle
IRQ/FIQ checks remain covered. No production behavior was relaxed for these
repairs; no LG test failed. Logs: `artifacts/ot715-sep27-*-regression.log`.

Both debug and release executables were rebuilt from production checkpoint
`3a64fc5`. Staging/installed self-tests, all 54 OT and 104 total embedded source
modules, native helper exports, strict OT checks and LG 400-quantum display/input
checks pass. All 22 existing installed firmware/save/capture files are unchanged;
clean packages contain no supplied firmware or runtime captures. Later commits
change tests and documentation only.

Next: exercise local applications, games and settings persistence. See
[SIM controls](docs/ot715-local-sim-controls.md),
[SIM evidence](docs/ot715-sim-serial.md), [sound allocation](docs/ot715-startup-stream-allocation.md),
[performance](docs/ot715-host-performance.md) and [handoff](docs/ot715-resume.md).
