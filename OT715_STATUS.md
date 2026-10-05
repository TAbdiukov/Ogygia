# OT-715 status

Updated 2026-10-05. Original ARM/Thumb instructions execute reset, RTOS,
menus, graphics, Killer Expo and settings storage. Guarded compatibility HLE
is enabled by default; `--sim` inserts the local test card. Cellular calls and
live radio remain outside scope. Firmware is external and unchanged.

## Current build policy

**Timer0 uses independent board time by default** (`timer0_board_clock=true`).
The original initializer already enables its counter; the correction prevents
CPU-work scheduling from delaying SIM continuation compares during elapsed
waits. Timer1 calibration and timer2 retain their separate work domain. No
physical frequency, prescaler, PLL flag or reset value was invented.

**Diagnostic sound HLE is enabled by default** (`sound_diagnostics=true`).
The exact original startup score still uses native allocation, parsing and
DSP START/data/STOP/RELEASE. Other supported request boundaries are deliberately
declined through original firmware error blocks before sound allocation or
DSP ownership. They are recorded in rotating `sound-errors.jsonl` files in the
output folder, with registers, task/caller, request/source bytes, time and
repeat counts. This temporarily suppresses non-startup audio so unsupported
sound can be investigated without stopping ordinary navigation. Unproved
callers, corrupt context and structural DSP failures remain strict.
`--no-sound-diagnostics` restores the strict sound route; it currently exposes
additional native ordering/resource boundaries. LG audio is unaffected.
See [sound collection policy](docs/devices/alcatel-ot715/ot715-sound-diagnostics.md).

## Startup and performance evidence

The roughly 50-second startup had both host callback costs and peripheral
lateness. Sparse native observers, compact MMIO history and guarded native IRQ
read filtering reduce host overhead without changing committed guest work.
Independent timer0 then reduces elapsed SIM continuation latency. Earlier
quiet fresh-window trials reached visible Home at **14.813/14.506 host seconds**
and **7.542/7.532 modeled seconds**, compared with **29.082 host /24.433 modeled
seconds** before the timer0 domain correction. These measurements precede the
final sound-ordering and diagnostics changes; final-source measurements follow
in the startup evidence document.

Final diagnostics repeats reached visible Home at **24.250/15.219 host seconds**
and **7.722/7.493 modeled seconds**. Deterministic repeats took
**35.600/39.472 host seconds** for **5.501538 modeled seconds**, with identical
complete guest identity between repeats. The wide host variation is retained;
earlier strict-sound measurements are separate and not presented as a paired
benchmark of this deliberately different audio policy. Both final inserted-SIM
runs and a bounded no-SIM run completed the original score/STOP/RELEASE;
no-SIM retained the native SIM warning descriptor without trapping.

The approximate real-device 5–6-second target and disappearance of all native
clock artwork remain unmet. The original score remains **3.051888 seconds**
with **124.992 ms** spacing; it was not accelerated. Physical ARM identity,
frequency and timer sources remain unknown. The work allowance stays
**1,000/6,000 requested instructions per phase**, with a provisional sixfold
selector relationship, not MHz. A coarse sweep did not establish a reliable
complete-boot bisection bracket; batching sensitivity and under-resolved
calibration prevent an exact clock inference. GSM frame timing specifies no
minimum ARM frequency.
See [startup evidence](docs/devices/alcatel-ot715/ot715-startup-readiness.md),
[host costs](docs/devices/alcatel-ot715/ot715-host-performance.md) and
[native calibration](docs/devices/alcatel-ot715/ot715-clock-calibration-evidence.md).

## Native milestones and remaining boundaries

Reset/vector mapping, ARM/Thumb bootstrap, scatter loading, tasks/scheduler,
timer/keypad IRQs, original display and physical menu navigation are verified.
The current diagnostic configuration passed fresh-reset Killer Expo state40,
initializer `03EEC6D8`, native update/render and physical **6/4/2/8/5** controls,
including action15 and movement against equal-work no-key branches. Fire
executes the native projectile while its unsupported sound request is logged
and declined. Joystick fallback remains disabled. This establishes game
execution, not correct game sound or saved scores.

Native English persistence is revalidated in the diagnostic configuration:
physical selection/OK/C wrote `622B=01`, `6205=04` and locale through delayed NOR.
A separate PC/time-zero process loaded only the saved NOR deltas, obtained1/4
through original getters and checked English. Writer/reader took39.362/42.206
host seconds with diagnostic observers. Protected resources and external image
remained unchanged. Historical strict and current diagnostic results are separate.

The new timing exposed two justified sound ordering fixes: radio activation
can precede audio CONTROL, and original1918 configuration can occur while the
exact START is still pending. Command-service IRQ eligibility now waits for
actual DSP transport readiness, retaining pending commands and independent
frame causes. No completion or ownership is fabricated.

Strict navigation still exposes a **post-DATA action6 arm** boundary at
`03CD85E4`; scalar sound fields **170C/170F** remain unknown. Diagnostic decline
avoids creating those requests, rather than inventing their values. Home
long-C reaches native RF shutdown but downstream cleanup still reports
20/B420 against an unopened cached handle; its factory RF policy is unknown.
Shutdown liveness is unproven.

## Hardware, host features and next work

Implemented: raw image aliases/remap, generic ARMv4T execution, OT IRQs,
compare/frame timers, keypad matrix, RAM/LCD rendering, delayed NOR commands
and delta persistence in evidenced data sectors, ADC/serial paths. HLE covers
missing factory fields, virtual power-on, board/battery, offline DSP/radio,
local SIM and explicitly documented sound diagnostics. Startup synthesis uses
original SEQ/tuning data; percussion character remains empirical. Reference
recordings are neither bundled nor directly played back.

The shared File/Emulation/Phone/SIM menu supports firmware opening, concise
per-device language instructions, separate SIM insertion/ejection, reset,
numpad arrangement, optional host rotation and five save-state slots
(F2 save, F3 next, F4 load). OT C/Phone sit beside Down. Global Allow any input
defaults off; OT native direct typing remains unestablished. OT adapter version2
rejects older synthetic-address states; timer and sound policies must match.
Native NOR and LG state formats are unchanged.

The final complete suite passed **5,275 tests, 27 skipped, zero failures** in
30m04s. Both external firmware inputs were available; source/test/native hashes
were unchanged throughout. Skips are23 optional-native backend variants and
four Windows symlink-privilege cases; hardlink and filename protections passed.
The ignored harness collected unreachable host cycles between tests, without
altering production execution. Targeted runs and native milestone checks are
separate results. Interrupted earlier suite attempts are not passes. Debug and
release executables are rebuilt and installed in their usual directories.
The source self-test and four staged/installed self-tests passed, as did eight
bounded package smokes: OT SIM/no-SIM and LG native display/key/audio/AT in
each build. All129 frozen source modules and203 support files match the final
source in both staged and installed packages; startup PCM is unchanged.
External images, saves, captures and builds remain ignored and separated by
device/shared folders.

Next: process collected sound evidence, recover strict post-DATA ordering and
missing scalar policies, constrain timer0/SIM readiness, and reduce remaining
host MMIO/NOR overhead. The early-start audit found other ADC, SIM, DSP and NOR
operations already start on original writes and complete before later reads;
no additional justified prestart was found. See
[early-start audit](docs/devices/alcatel-ot715/ot715-early-start-audit.md).
