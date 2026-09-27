# OT-715 status

Updated 2026-09-27. **The original firmware boots to an interactive menu with
the local NTS SIM and reaches the native Killer Expo Games launcher.** Actual
gameplay and user settings/game persistence remain unproven. Compatibility
HLE is enabled by default; launch with `--sim` for the local card.

Startup performance: profiling confirms heavy timer-poll diagnostic overhead.
Live CPU-state reads, OT device routing, ordinary NOR reads and display
bookkeeping are now cheaper; guest timing and polling assertions are unchanged.
Focused validation passed 397 tests. A separate inferred free-counter/frame
clock mismatch remains **deferred**, with raw evidence and proposed validation
in [performance notes](docs/ot715-host-performance.md). Real-time startup is
not yet achieved; no CPU frequency or five-second boot claim is made.
Ten complete boot checkpoints through tick 14000 match the prior behavior.
Fresh debug/release packages are in `dist/w5200emu-performance-20260927-*`;
the running installed phone was preserved.

## Host interface

LG W5200 and OT-715 now use one W5200-based host window, including its toolbar,
Emulation menu and “With 🩶 by Tim Abdiukov” footer. Phone-specific definitions
supply the title, keypad, supported options and input adapter. LG retains its
existing features and native-frame appearance. No LG hardware or CPU behavior
was changed by this extraction.

OT controls are **OK**, **C**, **Phone**, arrows and numeric keys, plus Reset
and Insert/Eject SIM. Enter is OK; Escape/Backspace is C; F2 is Phone; F9
changes the SIM and restarts. C's native back-navigation path is confirmed.
Phone's contact/translation is confirmed, but its correspondence to the
handset's combined phone-symbol key is a **STRONG INFERENCE**; call/end and
power semantics remain unverified. See [key evidence](docs/ot715-special-keys.md).

Reset retains committed phone/card data. A firmware diagnostic keeps the
last LCD visible with a notice and working Reset control. Phone actions still
follow original instructions and physical contacts. See
[OT controls](docs/ot715-host-window.md) and
[shared window architecture](docs/shared-host-window.md).

## Furthest verified milestone

The original image executes reset/vector boot, ARM/Thumb bootstrap, scatter
loading, RTOS initialization, task creation/scheduling, timer IRQs, keypad
IRQs and original graphics. The native SIM driver exchanges ATR/APDU data
with the local NTS card. Startup animation and recognizable UI are confirmed.

An uninterrupted fresh reset in `artifacts/ot715-final-menu-reset` reaches
**MILESTONE_INTERACTIVE_MENU**: OK opens the Phonebook carousel, Down selects
SMS, and OK opens its submenu by tick 20691. It performs 107 card transactions,
1414 context switches and three complete silent key-tone lifecycles, without
a trap or protected-NOR change. See [boot evidence](docs/ot715-interactive-boot.md).

A further reset-origin run in `artifacts/ot715-host-ui-milestones` confirms
C returning to the carousel, then navigation through Notes, Personal Settings,
Tools and Games. Mouse OK through the earlier `9aeed4c` host window reaches
the original landscape **Killer Expo** launcher at tick 27389. All 34 saved
checkpoints retain unchanged protected NOR; nine key-tone lifecycles complete.
The updated shared-window renderer/input adapters have focused tests and
pixel QA, rather than another complete boot run at this checkpoint.

**MILESTONE_GAME_START and MILESTONE_PERSISTENCE are not claimed.** The planned
New game selection did not execute because an ignored diagnostic helper hit
a Windows command-file sharing violation. Cleanup saved its last state; there
was no firmware trap. That helper is separate from the production GUI. See
[Games evidence and next input](docs/ot715-games-ui-progress.md).

## Hardware and deliberate approximations

Implemented paths include the separate raw loader and aliases/remap, original
ARMv4T execution, IRQ controller, compare/frame timers, countdown and idle/wake,
physical keypad matrix, LCD command/GRAM capture, delayed NOR command/status,
board serial/ADC and optional C300 local SIM transport.

Default HLE supplies guarded missing factory resources, virtual clock/panel
configuration, battery/ID/input samples and silent DSP lifecycles. ADC6=1023
and classification bounds=1024 are provisional board choices. Two one-use
offline radio omissions avoid uninitialized enqueue tails. Unknown resource
fields and peripheral commands still stop explicitly; strict mode retains
the erased-directory tag-10 diagnostic.

The shared synthetic NTS card uses the original OT SIM driver/IRQ8; insertion
restarts because physical hotplug detection is unresolved. Calling and GSM
network I/O remain outside scope. No GUI, application, RTOS scheduler, CPU
exception, IRQ or flash-status HLE is used. Physical clock rates, timing,
calibration and electrical reset/IRQ polarity remain partly unknown.

NOR writes are restricted to fifteen evidenced 64-KiB data sectors, persisted
as separate deltas; code/resources stay protected. Reset keeps committed
in-memory bytes even with read-only storage. SIM files survive phone resets,
but not emulator process restarts. Native user-settings/game-save persistence
and audible game audio remain unverified.

## Validation and next work

The shared-window/LG host/display/session selection passed **174 tests with
no skips**. A native-frame LG screenshot is byte-for-byte identical before
and after extraction. The OT window/CLI/display/LCD/reset/SIM/native-keypad/
startup-resource selection passed **282 tests**, with **two existing Windows
symlink-privilege checks skipped**. Original firmware remains external.

The preceding full checkpoint executed all 3780 collected cases: 3774 initially
passed, four stale OT test assumptions failed and then passed corrected focused
reruns, and two Windows symlink checks skipped. No LG test failed. The full
suite was not repeated for each UI increment.

Debug and release executables now contain shared-window production checkpoint
`ca241cc`. All 55 OT and 106 total project modules match source. Staged and
installed runtime self-tests, native helper exports/ABI, actual windowed OT
Thumb boot, strict OT checks and LG 400-quantum display/input checks pass in
both packages. LG LCD hashes are unchanged. All 22 current installed
firmware/save/capture files are preserved; clean packages contain no supplied
inputs or runtime captures. Package report:
`artifacts/unified-phone-ui-package-checkpoint.json`.

Next: choose New game in the original Games launcher, prove an actual game
screen and input response, then verify settings/game state across process
restart. Keep unknown behavior local and evidence-driven. See
[handoff](docs/ot715-resume.md), [SIM controls](docs/ot715-local-sim-controls.md)
and [timing/performance](docs/ot715-host-performance.md).
