# OT-715 game input starvation

Run Run Run could continue animating while ignoring both physical digits and C.
The failure is in the OT elapsed-time scheduling policy, before game-specific
input. Direct typing is disabled in these reproductions.

## Original producer and rejected consumer

The native main loop at `03C255D0..03C255D6` increments halfword `03084DF0`.
Its preceding `03C419D0(28)` refreshes a RAM timeout; it is not a scheduler wait.
Key producer `03C0A8CA` compares that epoch with halfword `030800A0` and resets
byte `030800A2` only when the epoch changes. Five contacts are admitted within
one epoch. Later contacts reach the original rejection store at `03C0A8EC`.
This is genuine firmware behavior and applies to C as well as game digits.

An actual SDL mouse run in elapsed mode advanced 504 board phases after 64 CPU
batches, then approximately eight phases per batch. Eligible frame interrupts
kept the higher-priority firmware work runnable; sampled PCs repeatedly ended
at IRQ vector18. The main-loop epoch stopped advancing. No power-idle request
occurred during the stuck gameplay, so this was not a missing wake producer.

The same complete gameplay checkpoint, original code and unpaced contacts pass
in deterministic mode. Clearing all initial host debt also reproduces the
elapsed failure, excluding a historical checkpoint backlog as its sole cause.

| Instrumented raw-contact trial | Epoch progress | Admitted / attempted | Outcome |
| --- | --- | --- | --- |
| Previous elapsed policy, restored debt | 11 increments, then stuck | 6 / 13 | Digits and held C rejected |
| Previous elapsed policy, initial debt zero | 45 increments, then stuck | 6 / 13 | Same rejection |
| CPU-opportunity bound, restored debt | 2,244 increments | 13 / 13 | Native input remains admitted |

These are attribution runs, not release-speed benchmarks. Their capture paths
are under ignored `artifacts/devices/alcatel-ot715/runrunrun-controls-20261006/`.
Firmware SHA256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The baseline revision is `a7f4978`.

## Correction and boundaries

`OT715Machine` now defaults to `elapsed_work_pacing=True`. Normal elapsed
catch-up is limited by the existing fractional CPU-phase opportunity, just as
in deterministic execution. Pending frame causes and earlier device deadlines
still take precedence. Proved device waits and native command2 sleep allow
independent devices to progress without crediting CPU work. Headless sleep
also advances its wake-producing peripherals rather than freezing them.
During proved CPU sleep, a masked unread frame cause remains coalesced while
independent time crosses the next edge/deadline. It cannot freeze a different
eligible Timer0/UART wake. Normal runnable-CPU clipping remains unchanged.

No keypad quota, guest branch, task priority, IRQ acknowledgement, firmware
timer period, CPU selector ratio or instruction allowance is changed. No new
physical ARM frequency is claimed. A slow host can still stretch guest
progression and audio/display presentation; this correction prevents that
throughput shortage from making input permanently unusable.

The explicit false constructor selection and measurement-tool
`--no-elapsed-work-pacing` retain the previous policy for diagnosis. Complete
states record and require matching timing policies; new default OT save states
must be made after a reset. Persistent NOR/settings are unchanged. LG machine,
generic CPU and shared host input code are untouched.

## Reproduction and focused validation

`scripts/validate_ot715_game_responsiveness.py` accepts an external current
game checkpoint or `--home-checkpoint` and navigates the original Games menu.
The launcher Down/Up action selects Run Run Run/Killer Expo using byte
`030DA064`; framework state40 alone cannot identify the selected game.
Use `--checkpoint-work legacy` for a pre-correction archive or `bounded` for
a new default archive. `--compare-legacy --clear-host-debt` distinguishes the
previous policy without altering guest RAM. The default trial uses both timing
modes and 12 unpaced contacts split between mouse and numpad, with Direct
typing off. Setup navigation may wait for admission; tested contacts never do.

For example, with an external pre-correction running-game checkpoint:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/validate_ot715_game_responsiveness.py `
  --firmware C:\firmware\ot715.dat --checkpoint C:\checkpoints\runrun.ppst `
  --checkpoint-work legacy --compare-legacy --clear-host-debt `
  --output artifacts/devices/alcatel-ot715/game-input-trial
```

Final-source Run Run Run trials in both modes admit all 13 contacts including C,
reject none, complete all 12 game-handler returns and continue rendering.
Original `03EEE620` changes player `030E48FC+8` to 1 for physical 6 and 0 for 4;
the caller commits at `03EEC704`. Long C reaches the original Home view even
though the now-inactive framework state byte may still contain40. Source and
external firmware hashes match before/after; protected NOR remains unchanged.
This proved C exits gameplay at the recorded revision. Full native power-off
was a separate boundary at that checkpoint. The later scoped
[shutdown implementation](ot715-shutdown.md) admits the owned final transaction,
original bounded wait and terminal power removal; this pacing change alone
did not establish shutdown success.

The final three-file timing/archive/native-delay run passes 79 tests with the
external firmware and no skips. The separate SDL input-mapping tool run passes
11 tests. Masked-frame/Timer0 tests execute the original command2 store, keep
CPU/gate state intact, and wake at the register-driven Timer0 deadline. The
initial broader run was interrupted for that last correction; it is not an
all-green full run. It also exposed an existing SDL reservation leak in a test
fixture. Only that fixture cleanup changed; the corrected ordered audio group
passes 103 checks, with production audio untouched.

Both Debug and Release build/install and staged/installed runtime self-tests
pass. Their frozen OT machine, pacing and state modules compare equal to the
final source compiled at the corresponding optimization level. Both installed
executables pass OT OS-bootstrap and LG GUI-entry smokes using external images.

The final-source fresh-reset milestone validator also passes native Killer
Expo initialization, update/render and the controlled physical-digit movement
comparison. Physical Tools → Settings → Languages navigation writes English
through the original NOR path (`622B=01`, `6205=04`). A separate process starts
at PC/time zero, loads only saved NOR deltas and retrieves the setting through
the original getters and menu. Source, configuration and external image hashes
remain unchanged. The private report is `native-milestones-final/summary.json`
under the capture directory above.

The complete 6,891-item run with both external firmware paths finished with
**6,856 passed, 6 failed and 29 skipped** in 2,332.98 seconds. This is not an
all-green full run. Five failures used stale fixtures collected before their
correction: the shared unsupported-typing case assumed OT had no text adapter,
and four isolated IRQ cases omitted the now-required adapter. The remaining
LG native SMS test exhausted its 50-second host budget before reaching idle,
with no emulator exception and no text input yet requested. No LG production
code or timeout was changed. A separate final rerun of all three affected files
passes **37 tests in 40.69 seconds**, including original LG SDL/Unicode editor
entry. The full-run result and passing rerun remain separate evidence.

Logs and final frozen-module/package checks are under ignored
`artifacts/shared/game-input-final-review/`. Quiet paired boot-speed measurements
were not repeated here: the demonstrated improvement is admission of physical
input and native C exit, not a faster host boot or a physical CPU-clock result.

See [elapsed accounting](ot715-elapsed-cpu-opportunities.md),
[original game controls](ot715-games-ui-progress.md) and
[native milestone validation](ot715-milestone-validation.md).

## Killer Expo framebuffer overhead

A headless Killer Expo replay from the original New game route on `463f6ce6`
made 273,923 Python callbacks for stores into the game's 160×104 RAM surface
in 7,200 CPU slices. The active display source was already the 100×150 LCD
controller. At that point the game RAM observer only increments its write
count, but each callback also runs the device observation barrier and reads
CPU context. Unicorn's Python callback wrapper accounted for 25.9 of 40.1
seconds in the instrumented run, including other device callbacks. That profile
was collected before building the optional VOX decoder.

The existing native counter now counts in-bounds stores while the LCD owns
presentation, the first-framebuffer-write milestone is recorded, and the game
surface fits the initialized RAM mapping. It publishes the count and revokes
the fast path before Python callbacks and at CPU-slice exit. A rebound surface
or a loaded state gets a fresh hook. A visible game RAM surface, writes outside
its bounds, and runtimes without the helper export use the ordinary observer.
The original stores, LCD transfers, and CPU and board timing continue to run.

Three alternating pairs on an Intel Core i7-8665U with CPython 3.14.7 and
Unicorn 2.1.4 used the same firmware, checkpoint and native helpers, including
the VOX decoder. Each headless replay ran 7,200 slices with elapsed pacing and
enough initial board debt to measure saturated throughput. Physical 6 and 5
were each held for 160 slices, with 160 released slices between contacts.
Frame dumps and host audio playback were disabled. Both versions advanced
7,200 board phases (4.15 guest seconds).

| Measurement | `463f6ce6` | Native game RAM count |
| --- | ---: | ---: |
| Wall time, median | 14.38 s | 9.34 s |
| Process CPU time, median | 14.36 s | 9.25 s |
| Game RAM stores counted in C | 0 | 237,412 |

Wall time dropped 35%. The replay reached 44% of real-time guest speed on
this host. CPU banks, low and initialized RAM, NOR, keypad, timers, IRQ state,
LCD history and pixels, trace event totals, and captured audio matched across
all runs. Each run observed 39 native game updates, 38 renders, and both inputs.

The fresh-reset game validator also passed the original movement, firing and
joystick checks. Across the focused test runs, 308 distinct cases passed with
zero skips, including the same save-state test with native hooks and with
Python hooks. The staged Windows release passed its runtime self-test and the
external OT-715 OS bootstrap smoke test.

### Follow-up with the native RAM hook enabled

On `b86330a3`, the same replay with the native RAM hook, LCD companion and
VOX decoder loaded made 69,897 Python callbacks from Unicorn. Of those,
36,511 were game RAM stores after a callback had revoked the count for the
rest of the CPU slice. Separate instruction-pointer sampling of the emulation
thread placed 65% of 8,747 samples in CPython and 24% in Unicorn.

The game RAM counter still publishes before a Python observer runs. After
the observer returns, the same fixed-span proof is checked again against the
live mapping, display source, milestone and callbacks. This allows resumed
counting during drawing while preserving changes made by observers. The
LCD transfer and device latch permissions retain their own callback rules.
Packed 2-bit frames also use Pillow's native unpacker and the existing
grayscale palette, including LSB-first and partial-byte rows.

The follow-up profile recorded 32,465 Python callbacks and all 273,923 game
RAM writes were counted in C. Separate uninstrumented measurements used the
same firmware, helpers and elapsed replay as above, with three alternating
pairs in the same session.

| Measurement | `b86330a3` | Callback revalidation and native pixel unpacking |
| --- | ---: | ---: |
| Wall time, median | 7.17 s | 6.73 s |
| Process CPU time, median | 7.17 s | 6.69 s |
| Guest seconds per host second | 0.58 | 0.62 |

The matched wall-time reduction was 6.2%. The earlier 44% result came from a
separate session with a slower baseline. The elapsed replays matched at all 41
changed frame timestamps, raw and decoded pixels, audio bytes, trace counts,
guest CPU and memory, and device state. A separate deterministic pair also
matched with 3,600 board phases and 21 changed frames.

All 389 focused tests passed with zero skips. A fresh-reset headless firmware
run passed the native Killer Expo movement and firing checks. The staged
Windows release passed its runtime self-test and OT-715 OS bootstrap smoke test.
