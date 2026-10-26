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

## Menu acceptance and the subsequent Back failure

The later inserted-SIM continuation on frozen mode2 runtime008 supplies the
same Select contact, releasing it after 2048 raw ticks. It reaches the first
complete native menu frame at Q30838, then accepts 500 existing stable epochs at
Q31338 with 61440 new native LCD writes. The active menu has ROOT subtype81 and
CONTROL kind264; these are different identifiers for the same menu, not
different application routes. Its normal `menu.ppst` passes the full archive
and genuine replacement audit; SHA-256
`a4214b998304f4ea2cb3a28a111da16fb156b74376377bb60a5867768ecea077`.

The following physical C contact returns to Home, but the model traps at
Q31462 when the free-counter alarm detects changed vector code. No failed CPU
is resumed. A focused normal reload of the healthy Menu checkpoint, with the
same C contact and release interval, reproduces the exact failure.

The only low-memory writes are native UI instructions `03E58900` and
`03E58914`, in task `1BBC`. The current view `032C70CC` has a NULL image pointer
while the separate media global `032D30E0` remains nonzero. The original layout
routine therefore reads ARM instruction words through NULL and stores computed
coordinates at `18` and `1C`, replacing both vector instructions with
`71276FC2` and `72C6F04A`. This is actual native memory corruption. The alarm's
code guard is correct; the suggested FIQ scratch-stack explanation is excluded
by the observed writers and offsets.

## Original teardown and epoch granularity

A separate normal reload of accepted Home traces its first original
Home-to-menu teardown, before the symptom above. With the retained
16000-work/32-tick invocation, both original `B3344C` waits return timeout
`10003C00`. The stop and destructor return busy `13000808`, with media byte
`03160C68` still2 and active byte `03160C70` still1. Native `E3C140` retains the
media global after that failure, while `E58634` unconditionally clears the
view's image pointer. Actual task/stack/return joins identify this lifetime
failure before the later NULL access.

The nominal 50ms wait is converted by the original routines to14 native
frames. At the corrected virtual ratio, 16 such waits span approximately
1.034 seconds and four span approximately0.258 seconds before scheduling
overhead. The observed two baseline waits take approximately1.15 seconds each;
their configured names must not be mistaken for measured physical durations.

A controlled diagnostic reloads the identical Home and supplies the identical
Select/release contact using only explicit invocation allowances of2000 work
and four raw ticks. Both configurations allow500 work units per raw tick.
Existing counter values, frame grid, IRQ state and timer deadlines are retained;
the captured profile is not silently replaced. This finer invocation permits
the original stop and destructor to return0, clears the media busy/global
state and leaves the vectors unchanged. No native result, resource pointer,
instruction, GUI data or clock deadline is supplied by the host.

This establishes an epoch-granularity timing problem in the failed teardown.
It does not itself validate a new default, a complete cold/Menu/Back/off route,
or improved host latency. The fine probe completes useful I/O and successful
cleanup where the baseline returns an error, so their host intervals do not
compare equivalent successful endpoints.

The baseline's pre-destruction stop-wait and after-teardown checkpoints also
pass a separate normal load/resave comparison: complete canonical manifests
and all46 raw blobs are identical, removing only creation time. No guest
instruction executes during that audit.

- [Full inserted-SIM physical continuation, including the Back failure](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/accepted-home-lifecycle-q16000-003/report.json).
- [Focused healthy Menu/C write provenance](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/alarm-low-menu-c-repro-001/report.json).
- [Original 32-tick teardown and actual returns](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/original-home-media-teardown-q16000-001/report.json), SHA-256 `6b236bc770075ba7bdffee83be867540f0323d0379d86c3a8ca88bd7dbe691f0`.
- [Four-tick invocation-only teardown](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/original-home-media-teardown-q2000-ticks4-001/report.json).
- [No-execution complete archive round trips](../../../artifacts/devices/alcatel-ot756/clock-validation-20261027/original-home-media-teardown-q16000-001/roundtrip-audits/report.json).

## Four-tick physical Menu and Back continuation

**Confirmed checkpoint scope, 27 October 2026:** frozen runtime011 normally
loads accepted Home `9c14346e…e7db8` and uses explicit 2000-work/four-tick
invocations. Its captured 16000-work/32-tick profile and existing clocks are
unchanged. Select and C are each released after exactly 2048 raw ticks.

The first complete Menu appears at Q29363, after 61,324 added ticks
(1.8714599609375 virtual counter seconds) and 7,400,492 measured CPU.run
completions. Original initialization/publication, CONTROL264 and 20,480 new
native pixels are observed. Menu acceptance at Q33363 includes another 4,000
fine epochs, or 16,000 raw ticks, and 61,440 total new pixels. The saved image
shows the Russian icon menu with Phone Book selected.

The genuine Back route returns to CONTROL28 Home at Q35323, 7,840 ticks
(0.2392578125 virtual seconds) after pressing C. Home acceptance at Q39323
includes another 4,000 stable fine epochs and 114,688 new native pixels.
Initial, Menu and returned-Home archives preserve vectors `[0,0x40)` exactly,
including `0x18/0x1C`; span SHA-256 is
`74523f5471af4e791b1583cb758a9fbf448cb0377ef230072e9d2de7d71d9a6c`.
Mutable FIQ scratch is excluded from that immutable-vector comparison.

The subsequent End hold books the original 174-frame timer and delivers its
native long-press event at Q46022, about 0.818 counter seconds after pressing
End. It enters CONTROL4 with camcorder artwork and no text prompt. Normal
request, flush and power-off have **not** been observed. A requested checkpoint
stop at Q64880 releases End without executing another guest instruction;
status is `STOP_REQUESTED`, with no guest Trap or capture error. The exact
normal final archive is
`f2dbe6af41c23ddeb01ff8022f53a2026c770035749a553ca294f40dd50d6082`.
Full CPU/banks/CP15, represented graph, work, all 55 blobs and a genuine
replacement restore pass. Contacts are released and no operation is pending
at the CPU/device-transaction boundary.

The whole continuation records 203,392 added ticks, 52,838,438 true completed
instructions, 3,189.849 host wall seconds and 2,881.844 process CPU seconds.
Other validation ran concurrently and archive audits are included. This is
neither the final isolated latency comparison nor cold/default/off acceptance.
No still-camera application is entered. The normal checkpoint supports further
shutdown/performance iteration without resuming a failed CPU.

Ignored reports, inputs, images and audited archives are under
`clock-validation-20261027/accepted-home-lifecycle-q2000-ticks4-005/`.
