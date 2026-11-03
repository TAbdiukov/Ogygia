# Native long-End shutdown bring-up

## Confirmed software route — 2026-11-04

The headless probe starts from the genuine native IMEI response archive. Normal
internal contact18 closes the IMEI dialog, short End/contact6 returns to the
no-SIM Home, and held End invokes the registered native long handler08052C10.
No firmware callback is called out of band and no message or shutdown flag is
written by the host. These are internal development contacts, not physical
keyboard acceptance.

`native-shutdown-20261103-235500/native_long_end_pre.ppst` captures the handler
at CPU206735790/device514765076 before its native flag stores. The run uses a
hash-verified immutable source copy. Its later diagnostic records native
96A3D=1 and cleared screen IDs before a separately fresh playing-stop request.

That request uses a second proved MED caller: SP27FEC with saved returns
081B5EA9,0810BEC9,0810BE55. Raw0810BE30..0810BE68 and081B5E92..081B5EC2
establish the shutdown-stop path to the original stop routine. Its request
header at127D8 is00240000; the earlier keytone replacement path retains header
00240001 and SP27FE4/return081B6761. Both still refer to the same actual Wood
player, parser position and null-channel ring. The caller variants remain
separate and narrowly code/flag/frame guarded.

`native-shutdown-pre-stop-20261103-235700/pre-boundary.ppst` is coherent at
080E90C4, CPU206744226/device514773512. A regression executes its original
pre/store/commit with inputs disabled, retaining actual frame27FEC in the
existing request and pre-token fields. The state loader joins those two frame
addresses. Changed flags, return chain, source, code or frame remains
diagnostic.

## Delayed zero is a CPU output

The normal continuation completes its separately guarded WT12 seven-event
budget and native cleanup. It then reaches the delayed native H16 store0 to
80500208 at080D8EAA. The coherent archive is
`native-shutdown-pre-zero-20261104-000400/pre-boundary.ppst`,
CPU206917873/device515149053. The native register queue advanced from22/22 to
23/23 with exactly one queued zero; no new keytone request, first Sleep2 or
start reply exists.

Original C lines416157–416168 corroborate the observed low2 clear followed by
the queued zero and producer increment. Raw instructions and the real queue
take precedence over its differing offsets. Primary MT6223 Rev2.10 printed
page311 documents only the low5 R/W controls; upper11 remain reserved and
unknown.

`AnalogShutdownQueuedZero` records this one actual output separately. It binds
the current genuine shutdown request, completed opaque and low2 proofs,
unchanged predecessor histories, actual register-queue baseline and native
writer/caller. The authority preserves every prior shutdown and keytone ledger,
records new representative0/mask001F/unknownFFE0, and supplies no full physical
readback, DSP result, IRQ or completion. V29 archives preserve the independent
owner and authority record together; exact older states may add only fresh,
unissued resources and `None` history.

The focused native Board regression executes the one real H16 store, checks no
guest RAM/IRQ/reply changes and complete save/load equality. Full-word reads
remain diagnostic. Validation is in `test_ot208_shutdown_wt_stop.py` and
`test_ot208_shutdown_queued_zero.py`.

## Current essential boundary

After the output, the real image reads80500208 at080D8EE8 and compares the whole
word with zero. Coherent archive
`native-shutdown-pre-off-read-20261104-001000/pre-boundary.ppst` is at
CPU206917886/device515149066. Known low5=0 does not determine the whole word
because upper11 remain unknown. This is an essential branch: native zero would
set power-gate bit1000 through80000318, then read/clear AFE operation bit0;
native nonzero skips those outputs. It cannot be treated as a discarded opaque
value or recovered physical zero.

Virtual phone-off remains open pending an explicitly labelled, separately
guarded virtual board convention for that branch and later actual power
control evidence. Neither the DAC-control zero, a blank native UI nor a future
09D0 software request alone proves hardware-off or storage drain. No host
storage flush or window-off action has been performed by these probes.
