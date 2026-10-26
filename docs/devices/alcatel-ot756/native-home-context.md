# Native Home working-context verification

The corrected-clock checkpoint continuation reaches the original Home
initializer, returns to its native caller, produces further native LCD writes
and a visually complete Home image, and
retains Home through 1001 verified safe samples. This result is a saved-route
continuation with the synthetic SIM inserted. It does not establish the
separate fresh default, menu or normal power-off gates.

## Original working cursor

The GUI globals at `032A695B..032A696B` describe the native **working row**.
They do not always identify the active top GUI. Original `DF4058` selects a
pool row, then `DF4012` publishes its surface, view, context and handle through
separate stores. Event dispatch can select a lower handler while Home remains
the active top. The original walker later selects the top row again.

The preceding verifier incorrectly required those globals to match Home at
every ordinary epoch. Its retained Q13024 failure is a capture-criterion
failure: the active top remains Home28, the model is not halted and the Home
row and LCD are unchanged. Native `DF4AEC` selects the lower row, its actual
call, stack, stores and return complete, and original `DF498C` subsequently
restores the top through `DF4990`. No guest write or forced return repairs this
state.

The new passive observer proves each original callsite and immutable function,
current task and owned stack, native entry, ordered individual stores and
matching actual caller return. Unknown, crossing or foreign writes, changed
code, wrong values/stack/return ancestry and unproved reentrancy fail closed.
It records an exact failure packet even after its bounded event log fills.

Attested lower-row or incomplete-publication samples earn no Home credit.
Acceptance still requires the original Home initializer's normal return, the
same active top and object, further native LCD writes and a complete projection,
a coherent final top
publication, an observed actual native live-top return and 1001 credited safe
samples. The 36 deferred samples in this run are not counted as safe samples.
This is not a claim that the working globals point at Home at every epoch.

## Validation

The 13 controlled host trace cases pass, including unknown/crossing writes,
code changes, incorrect values/order/stack/saved return, reentrant publication,
the original zero-row branch and retained failure evidence. Those cases test
the observer contract; they are not whole-phone execution tests.

The matching normal Q12716 archive was then reloaded and executed on frozen
revision `890cc12` with the candidate 16000-work/32-tick instruction-budget
profile and corrected relative grid. The original Home entry occurs at Q12886,
its actual caller return at Q12995 and the first coherent Home sample at
Q12996. The run crosses the former Q13024 failure normally and finishes at
Q14032 with 1001 safe samples, 36 deferred samples, 63 native live-top returns
(38 through the final walker return), and no observer failure or model trap.

The final image was visually checked: native Home shows its wallpaper,
date/time, status and soft keys. LCD writes increase from 122880 at first
coherence to 176128; all 20480 pixels have native provenance and the projection
has no pending sample or issue. The final archive passes full CPU banks/CP15,
execution-adapter/work, represented device/timer graph, durable NOR/SIM, ZIP and
every declared blob checks, including an independently constructed replacement.

| Quantity | Continuation result |
| --- | ---: |
| Completed native instructions | 15800720 |
| Final raw board ticks | 449024 |
| Final absolute virtual seconds | 13.703125 |
| Continuation host elapsed seconds | 209.886363 |
| Continuation process CPU seconds | 202.421875 |

This is functional validation with observers, archive audits and concurrent
work, not an isolated host-latency measurement. The completed-work meter does
not supply physical CPU cycles. The Home run credits no periodic Main watchdog
feed; the value 10000 alone cannot establish one.

Evidence is kept outside commits:

- [Original failed capture criterion](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/partial-sim-checkpoint-home-q16000-004/report.json).
- [13 observer-contract checks](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/cursor-scope-contract-001/report.json).
- [Native continuation report](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/context-checkpoint-home-q16000-005/report.json).
- [Final Home image](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/context-checkpoint-home-q16000-005/lcd.png), SHA-256 `8a7bbd02324d9e19cc543e4de330e37f0b54666229297d9701c700b6e5d59a74`.
- [Final archive](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/context-checkpoint-home-q16000-005/final.ppst), SHA-256 `9c14346e776c3d4af9e61fbf402b1690c97dcba94ba8c40c0d55ee61bc6e7db8`.

The observer SHA-256 is
`a7194e1e3e21a714f382d21c3ddab0eecf35330d47f11ce378ba40637c9e0142`;
the checkpoint driver is
`a46f913689a8329e5c6935a4cd62498556f3f4d6625387531bbe537f41b3daeb`.
Their separate fresh-lifecycle counterpart defaults to an absent SIM, records
card presence explicitly and retains the factory-policy-v2 durable auditor.
Its cold execution is a separate acceptance requirement.
