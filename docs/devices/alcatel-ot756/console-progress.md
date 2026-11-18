# OT-756 console boot progress

Ordinary OT-756 launches print the phone's actual work counter at 5,000-quanta
steps up to 55,000, formatted as `Boot progress: 5000/~55000 quanta`.
The approximate total reflects a reported startup near 55,000 quanta.
The Home notice ends reporting, including when Home is reached on a counter
step. This works during a single bulk headless run and in the windowed launcher.
The counter is neither elapsed seconds nor completed ARM instructions. Clock
defaults and device timing are unchanged.

Two additional convenience notices identify native startup stages. They can
appear after the estimate while Home is still pending. They do not inspect the
display or establish that a screen has been drawn:

- `Camera startup animation stage reached` observes the original native
  property/hash consumer at `03B5FC16`, under a valid native task/mode/stack.
  Historical native098 reached this consumer after animation rendering and
  cleanup with the camera artwork present. This is a correlated execution
  marker, not visual verification.
- The Home notice requires original initializer `03D91C30`, its actual caller
  return at `03DF4350`, matching GUI task/stack/R4 and root bindings, a committed
  active Home owner. A restored Home state by itself does not satisfy this
  observation. The message is `Native Home initialization stage reached`.

Each milestone prints once per phone. Successful reset/load retires the old
hooks and starts a new observer; failed replacement retains the current one.
The three sparse instruction hooks, counters and message flags live only in
host memory. The camera stage retires its own hook, and Home retires the
observer and all remaining hooks. Supported image and original live-code bytes
are checked once on installation; the counter
path performs arithmetic only. Home owner checks start after the actual return
and run at most once per 500 quanta. There are no LCD reads, pixel checks,
projection calls or global instruction hooks. They add no save-state fields
and supply no guest values. Optional console or observation failures disable
reporting without stopping execution.
The separate [custom MIDI mode](host-midi.md) constructs no guest and emits no
boot progress.

## Evidence and validation

The camera-stage correlation is recorded in the native098
[property consumer evidence](property-word.md). The original Home entry/return
was observed in [native144](home-acceptance.md). These prior native results
provide the detector criteria; the new tests exercise controlled marker and
host lifecycle cases, not a new complete boot.

The 55,000-quanta estimate and immediate retirement at Home passed 32 focused
checks using the supported external `OT756_FIRMWARE`. The tests cover all 11
counter steps with Home pending, then verify retirement with Home detected at
50,000, at 50,001 and after the estimate.

Historical focused run 136 selected the earlier display-checking draft and retained CLI defaults,
stopped-window, window-state, run-clock and host-MIDI tests in an isolated
`0ef9780` checkout with the supported external firmware, the actual118 PNG and
the matching native helper. It recorded 164 passes and one failure: the controlled Home
fixture declared a complete frame without supplying pixel arrays. The user's
subsequent request removed display checking entirely. That draft and its
failure remain recorded; they are not acceptance of the revised marker-only
implementation. Full regression remains deferred.

**Historical validation — controlled marker, scheduling and host lifecycle fixtures:**
focused run 136r2 passes 30 checks (19 revised progress cases and 11 retained run-clock
cases), with no failures, errors or skips. These cover actual bulk `Machine.run`
counter delivery, all 20 counter steps, one-shot late markers, original-code
installation, full CPU preservation, invalid mode/stack/Home bindings,
successful reset/load rebinding, rejected-load retention, disposal, optional
console failure, save-state exclusion and custom-MIDI separation. A test makes
any LCD attribute access fail and forbids repeated code hashing after
installation. The revised fixture no longer requires a camera PNG.

The command is:

```powershell
python -m pytest -p no:faulthandler tests/test_ot756_boot_progress.py tests/test_ot756_run_clock.py -q
```

Reports and exact source/helper pins remain in ignored
`artifacts/shared/ot756-boot-progress-20261026/`. This adds convenience reporting;
it does not extend the historical native144 boot acceptance or validate a new
firmware boot.

### Historical 70,000-quanta estimate - 2026-10-29

The user's reported startup near 70,000 quanta replaces the previous 100,000
counter cutoff. All 14 messages now include `/~70000`; numeric progress ends at
70,000. Native stage observations continue beyond that estimate when Home has
not yet been observed. Once Home is observed and the counter reaches 70,000,
the observer retires.

The focused command above, run with the supported external image supplied via
`OT756_FIRMWARE`, passes **30 checks in 41.55 seconds**, with no failures, errors
or skips. The updated counter fixture checks all 14 messages, duplicate
suppression and silence at 75,000 through 105,000. Retained fixtures cover late
camera/Home notices at 130,000 or later and host lifecycle/clock behavior.
This is focused reporting validation; the full regression remains deferred.
