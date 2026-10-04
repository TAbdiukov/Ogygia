# OT-715 status

Updated 2026-10-04. Furthest verified milestone: **MILESTONE_PERSISTENCE**.
Original ARM/Thumb firmware runs the native UI and Killer Expo gameplay, and
retains a language setting across a fresh process reset. Guarded compatibility
HLE is enabled by default; use `--sim` for the local test card.

## Verified execution

Reset/vector boot, ARM/Thumb bootstrap, scatter loading, RTOS initialization,
native tasks/context switches, timer and keypad IRQs, original GUI rendering
and menu navigation are confirmed. The startup sound uses original SEQ data
and firmware pitch/timing tables through the shared mixer.

**MILESTONE_GAME_START:** an uninterrupted fresh reset reached original Killer
Expo game state `40`, initializer `03EEC6D8` at device tick 63155, and nineteen
native update/render pairs by tick 66590. A controlled comparison from the same
legitimate checkpoint proves physical phone digit 6 reaches original handler
`03EE519A` as action 15 and moves coordinates `(16,96)` to `(16,94)`; the
no-key control retains `(16,96)`. The supplied configuration assigns phone
digits **6/4/2/8/5** to directions/fire. Its joystick fallback is disabled by
original resource data. Game completion, high scores and game audio remain
unproven. See [native game execution](docs/devices/alcatel-ot715/ot715-games-ui-progress.md).

**MILESTONE_PERSISTENCE:** physical input through **Tools → Settings → Languages**
selected English with OK and committed it by leaving with C. Original setters
wrote records `622B=01`, `6205=04`, then completed native delayed NOR operations.
A separate process loaded only the saved NOR deltas and started at PC/time zero;
original getters returned those values and the original menu checked English.
Protected code/resources and the external image remained unchanged. No setting,
storage or menu HLE implements this route. See [native settings persistence](docs/devices/alcatel-ot715/ot715-native-settings-persistence.md).

These last two milestones are **runtime evidence**, not automatic production
milestone observers. Captures remain outside commits under
`artifacts/devices/alcatel-ot715/{milestones-fresh-20261004,milestone-game-input-20261004,milestones-persistence-20261004}/`.

## Changes enabling this progress

- Real startup playback lets the original action-7 dispatcher clear its flag
  before STOP. The OT guard now accepts the evidenced cleared or pending value,
  while retaining source/code, request/history, clock, acknowledgement, deadline
  and one-use checks. Unsupported flag values still trap. Loaded older complete
  states rebuild the stricter STOP/RELEASE code fingerprints from live firmware.
- Shared save-state restoration now preserves distinct saved objects even when
  a fresh constructor aliases them. This fixes the false framebuffer-bound
  trap when a saved OT game has separate LCD and RAM graphics descriptors.
- OT quiet/masked IRQ queries skip a needless routing scan. The isolated query
  benchmark improved 17.06×/16.28×; active routing still reads live configuration.
- OT pending-read cache batches increased from 128 to 4096, clipped to diagnostic
  boundaries and invalidated on relevant writes/device events. Instructions,
  device time, warnings and blocker counts remain equivalent. The isolated
  cache benchmark improved 2.69×; whole-phone measurements showed no meaningful
  gain. Neither result establishes real-time handset speed.

See [host performance and measurements](docs/devices/alcatel-ot715/ot715-host-performance.md)
and [STOP lifecycle evidence](docs/devices/alcatel-ot715/ot715-dsp-stream-stop.md).

## Hardware and HLE boundaries

Implemented: raw-image loader, physical NOR/code aliases/reset remap, generic
ARMv4T execution, OT IRQ delivery, kernel/frame timers, physical keypad matrix,
native RAM/LCD display boundary, delayed NOR command/status lifecycle and delta
storage in fifteen evidenced data sectors, auxiliary serial and ADC paths.

Compatibility HLE remains local to missing factory board data, virtual power-on,
battery/board responses, deterministic offline radio/DSP and the local SIM.
Startup synthesis decodes original SEQ packets and tuning tables; note spacing
is 124.992 ms and score duration 3.051888 s. Modal percussion waveforms/envelopes
are empirical. The reference WAV is neither bundled nor played back. Other
instruments and many DSP requests remain unsupported rather than universally
successful. See [startup audio](docs/devices/alcatel-ot715/ot715-startup-audio.md).

Shared UI provides numpad arrangement, optional host rotation and five save-state
slots (F2 save, F3 next, F4 load). Complete states are separate from native NOR
persistence. SIM-file mutations survive complete states; their cold-process
persistence and physical hotplug behavior remain unverified.

## Validation and remaining work

External-firmware validation collected 4,401 cases. The first full run had
4,382 passes, five failures and two Windows symlink-privilege skips. Four
failures were an incomplete synthetic IRQ fixture; one LG language test hit its
wall-time budget under load. The fixture was corrected and that LG test passed
unchanged. A final-source selection including new tests and all five failed
cases passed 109/109. Coverage across those runs is 4,399 passes and two skips;
this is not a single all-green full run. Logs are in `artifacts/shared/`.

Debug and release executables were rebuilt and installed without deleting user
files; all four staged/installed runtime self-tests passed. Build logs are
`artifacts/shared/milestone-build-{debug,release}-20261004.log`. Package source
audits and per-device smoke results are recorded separately under
`artifacts/shared/milestone-package-final-20261004/`.

There is no current blocker on the verified game and language routes. Broader
application, game-save, audio and peripheral coverage remains incomplete.
Physical ARM frequency, electrical clock/IRQ details, calibration data and exact
LCD palette are unresolved. A five-second real-device startup has not been
achieved. Cellular calls/live radio remain outside scope.

Next: profile whole-phone execution without diagnostic hooks, exercise native
game completion and score persistence, then follow exact unsupported DSP/app
boundaries. Keep firmware execution and strict device-local guards intact.
