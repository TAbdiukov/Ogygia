# Rapid on-screen keypad clicks

OT-715, OT-756 and OT-208 retain each on-screen tap until their native matrix
scanner has had a separate held and released interval. Rapid taps are queued
in order, including repeated taps on the same key. The host uses a minimum
100 ms hold and 100 ms release gap in the phone's existing virtual timebase.
Longer mouse holds remain held until the actual mouse release. These intervals
are host input policy, not recovered electrical debounce or physical CPU timing.

No wall-clock delay, guest-memory write, native key-message injection or
hardware reply is involved. The original keypad IRQ, deferred scanner, key
translation and UI consumer still execute. Keyboard transitions retain their
source ownership. LG already queues separate native key callbacks and does
not use the matrix-tap scheduler.

Focus loss, opening a menu, save/load/reset, rebind and close discard pending
taps and release delivered host contacts. Rotation cancels old directional taps
while preserving digits. Queued host gestures are transient and never become
save-state input history; device/native histories retain their existing rules.
Deadlines start when each transition is actually delivered. A delayed poll
cannot publish several overdue transitions together, and a paused guest clock
cannot consume a held interval.

## Reproduction and firmware evidence, 2026-11-04

Source base: `86f2797`, with the accompanying shared keypad changes. The external
OT-715 image is KK188451, SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The run uses default model settings, a local test SIM, isolated fresh NOR and
explicit deterministic timing. SDL's dummy driver receives complete synthetic
mouse clicks through the normal shared window; no desktop input or focus
automation occurs. A complete native Home state is saved for comparable reruns.

The old host drained down/up pairs before the guest ran. All five quick clicks
therefore left an empty matrix and coalesced IRQ causes. The native deferred
scanner saw no held key. The baseline delivered zero UI presses/releases after
6,000 guest ticks and did not open the IMEI screen.

| Click spacing | Patched native presses | Patched native releases | Native IMEI LCD |
| --- | --- | --- | --- |
| All five clicks in one SDL batch | `10,11,0,6,11` | `10,11,0,6,11` | Rendered |
| One guest quantum between clicks | `10,11,0,6,11` | `10,11,0,6,11` | Rendered |
| Twenty guest quanta between clicks | `10,11,0,6,11` | `10,11,0,6,11` | Rendered |

Each patched trial completed in 1,728 guest ticks/quanta. Passive observers
verify the original getter, packed conversion, copied decimal identity,
native renderer return and LCD equality with the firmware framebuffer. The
displayed `990715000000013` is the existing synthetic factory identity.
These checks establish native input/rendering for this route, not physical
identity, cellular service or full device compatibility.

An initial restored-state harness trial failed because the validation tool
closed the restored devices' trace sink too early. Its corrected rerun and the
three passing input trials are separate results; no emulator input was tested
successfully by that failed harness trial.

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe scripts/validate_ot715_fast_keypad.py 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat' --output artifacts/keypad-check --save-ready artifacts/keypad-ready.ppst
.\.venv\Scripts\python.exe scripts/validate_ot715_fast_keypad.py 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat' --output artifacts/keypad-check-repeat --load-ready artifacts/keypad-ready.ppst --click-gap-quanta 20
```

Use new output directories. Firmware, NOR, complete state, JSON reports and
screenshots remain ignored external development inputs/artifacts. The recorded
private captures are under `artifacts/keypad-baseline`, `keypad-fixed-batch2`,
`keypad-fixed-gap1` and `keypad-fixed-gap20` in the keypad worktree.

Host-only scheduler and all three matrix-window adapter regressions cover
rapid `*#06#`, repeated digits, longer holds, independent keyboard ownership,
clock stalls, state-clock reset and cancellation boundaries. OT-756 and OT-208
adapter checks do not establish new native firmware milestones on those phones.

The selected firmware/input/window/lifecycle group passed 614 tests with 67
optional checks skipped (OT-715 firmware was configured; other firmware inputs
were not). A separate launcher/file-transfer/scheduler/window group passed 118
tests with no skips. After adding mixed direction/digit rotation coverage, the
final 57-case matrix-window suite passed. These overlapping groups are separate
results, not an aggregate whole-repository pass. The final native same-batch
rerun also delivered every press/release and rendered the IMEI in 1,728 ticks.
The integrated main-checkout host/input/launcher group passed 385 tests with
no skips, including the separately developed OT-208 host-window changes.
