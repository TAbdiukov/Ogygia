# OT-715 status

Updated 2026-10-04. Original ARM/Thumb firmware reaches native phone menus and
has previously reached the Killer Expo Games launcher. Gameplay and native
settings/game persistence remain unproven. Guarded compatibility HLE is enabled
by default; use `--sim` for the local test card.

## Boot and current validation

Confirmed execution includes reset/vector boot, ARM/Thumb bootstrap, scatter
loading, RTOS initialization, native task creation/context switches, timer and
keypad IRQs, original GUI rendering and the physical keypad path. The previous
reset-origin interactive-menu and Games evidence is retained in the
[device documentation](docs/devices/alcatel-ot715/README.md).

The October 4 elapsed-clock reset reached the original home screen and 106 SIM
APDUs. Its late complete save state preserves startup sound history and resumes
for 500 deterministic quanta with matching CPU banks, RAM/NOR hashes, IRQ,
timers, bus history, factory guards, SIM and display state with polling caching
off/on. After load, physical OK → Down → OK opens the original SMS submenu at
tick 62198. Three native silent key-tone lifecycles complete; protected NOR
remains unchanged. F2/F3/F4 save/cycle/load and host rotation were exercised on
that running checkpoint. Evidence is under
`artifacts/devices/alcatel-ot715/ot715-complete-state-boot-20261004/`,
`artifacts/devices/alcatel-ot715/ot715-late-complete-state-validation-20261004/` and
`artifacts/devices/alcatel-ot715/ot715-restored-complete-menu-20261004/`.

**MILESTONE_GAME_START and MILESTONE_PERSISTENCE are not claimed.** Phone
settings/game saves across a process restart still need direct verification.

## Performance and host controls

The OT compatibility profile corrects the inferred free-counter/frame ratio
(`6144/325` counts/board phase). Windowed Auto mode uses bounded elapsed board
time; headless Auto remains deterministic. Exact pending DSP polling can yield
at the committed original load, and an optional native filter avoids redundant
Python callbacks. NOR array observation and GUI code checks are also cheaper.
A controlled original polling-loop sample improves median wall time 16.37x
and process CPU time 14.83x while retaining identical state and diagnostics.
This is a hotspot result: five-second whole-phone startup is **not achieved**.
See [timing evidence](docs/devices/alcatel-ot715/ot715-host-performance.md).

Both devices share the W5200-based window and “With 🩶 by Tim Abdiukov” footer.
The phone-style PC numpad arrangement defaults on and can be changed in
Emulation. Optional rotation buttons below the LCD rotate only the host view;
they default off. F2 saves, F3 cycles slots 1–5, and F4 loads. Phone/Call uses
F10; LG Back uses F11. Save states live under
`savestates/<machine-id>/<firmware-sha256>/slotN.ppst`; NVRAM remains separate.
See [shared controls](docs/shared/shared-host-window.md) and
[save states](docs/shared/save-states.md).

Versioned read-only bundled `devices/<machine-id>/definition.json` files index
model implementation, firmware detection, evidence, uncertainty and HLE.
Editable JSON/TOML host settings select safe presentation/timing/storage
preferences; model hardware profiles remain separate. New-device documentation
belongs in `docs/devices/<machine-id>/`. Old flat documentation redirects have
been removed. See [device contracts](docs/shared/device-contracts.md).

## Hardware, HLE and limitations

Implemented OT paths include the raw loader, aliases/remap, original ARMv4T
execution, IRQ controller, compare/free/frame timers, countdown and idle/wake,
keypad matrix, LCD/GRAM and firmware graphics surfaces, delayed NOR command/
status behavior, board serial/ADC and the C300 local SIM transport.

HLE supplies guarded missing factory fields, virtual clock/panel configuration,
battery/ID samples, silent DSP lifecycles and deterministic offline radio
omissions, plus the guarded startup modal percussion renderer. The `0x1117`
analog-delay fallback is an exact typed native no-delay
branch, not a general resource success value. Unknown commands/fields still
trap; strict mode keeps the erased-directory tag `0x10` blocker. Electrical clock
sources, calibration and reset/IRQ polarity remain partly unknown.

The shared synthetic local test SIM uses the original OT serial driver/IRQ8. SIM
insertion restarts firmware because physical hotplug detection is unresolved.
Calling/live GSM I/O are outside scope. CPU exceptions, RTOS scheduling,
IRQ delivery, flash status and application graphics execute original code.

NOR writes are restricted to fifteen evidenced 64-KiB data sectors and persisted
as separate deltas; code/resources remain protected. Reset retains committed
phone/card bytes. SIM file persistence across process restarts is not provided
except through complete save states. The original startup SEQ now produces
polyphonic audio through the shared host mixer, with original binary tuning
and 124.992-ms note spacing. B7/IRQ/ack/cleanup wait for the decoded score's
3.051888-second timeline. The instrument's modal waveform/envelopes remain
empirical HLE; key tones and other instruments remain silent/unsupported.
See [audio evidence and validation](docs/devices/alcatel-ot715/ot715-startup-audio.md).

## Package validation

The audio update adds original SEQ decoding and tuning-table tests, synthesis,
output/deadline/mute/failure and save/load regressions. The shared/LG audio
selection passes 191 tests; 490 OT audio/control cases pass, with two existing
Windows privilege checks skipped. Fresh original-firmware startup produces one
decoded score and native completion/cleanup without a trap. Further audio
checks and package results are recorded in the device audio evidence.

Final debug/release startup PCM matches the native-source capture byte for byte.
All 121 project modules and 127 support files in each package match current
source; runtime self-tests and LG display/key-callback checks pass in both modes.
Per-phone executable captures are under
`artifacts/devices/alcatel-ot715/audio-package-final-20261004/` and
`artifacts/devices/lg-w5200/audio-package-final-20261004/`; their combined report
is `artifacts/shared/audio-package-final-20261004/report.json`. Artifact output
defaults/isolation pass 165 focused tests, with seven unrelated cases deselected.

The preceding feature baseline covered **4,290 passed and two existing Windows symlink-privilege
checks skipped**, across 4,292 current cases. The full run initially passed
4,275 cases; eleven stale fixtures failed and then passed in the 110-case final
rerun, which also includes three added save-state regressions. A subsequent
142-case SIM/config/CLI check validates the shared operator default and its new
consistency test; the existing Windows privilege checks remain skipped. Corrections
update physical Back shortcuts, rational-counter thresholds, context-bound
resource coverage and the isolated IRQ fixture; no hardware guard was relaxed.
Both external firmware images were supplied. Logs:
`artifacts/shared/full-suite-final-20261004.log` and
`artifacts/shared/final-corrected-regression-20261004.log`.

Debug/release executables are installed under `dist/w5200emu-debug/` and
`dist/w5200emu-release/`. The preceding feature packages passed runtime self-tests, actual windowed OT
Thumb-boot/default-HLE/SIM checks, strict OT checks and LG 400-quantum original
display/key-callback checks. All 118 project modules in those earlier executables
match source; bundled contracts match too. LG LCD hashes agree between modes.
All 64 pre-build phone/save/capture files remain unchanged. Package report:
`artifacts/shared/final-device-package-validation-20261004/report.json`.

## Next work

Measure remaining IRQ/MMIO and rendering costs using isolated late checkpoints;
retain the diagnostic counters and unknown-access blockers. Verify actual New
game execution and input, then native settings/game persistence across restart.
Extend coverage from the precise next unsupported device/resource transaction.
See [resume evidence](docs/devices/alcatel-ot715/ot715-resume.md).
