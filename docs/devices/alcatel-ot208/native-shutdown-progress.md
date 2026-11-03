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

## Essential commanded-off test

After the output, the real image reads80500208 at080D8EE8 and compares the whole
word with zero. Coherent archive
`native-shutdown-pre-off-read-20261104-001000/pre-boundary.ppst` is at
CPU206917886/device515149066. Known low5=0 does not determine the whole word
because upper11 remain unknown. This is an essential branch: native zero would
set power-gate bit1000 through80000318, then read/clear AFE operation bit0;
native nonzero skips those outputs. It cannot be treated as a discarded opaque
value or recovered physical zero.

The separately selected `shutdown_policy="virtual-commanded-off"` supplies
exactly one deliberate zero to this consumer after the real CPU output and
completed native shutdown12 cleanup. It is selected under the user's explicit
virtual-shutdown authorization and delegated Recommended choices. Intrinsic
and shipped launch profiles remain strict. The virtual input changes neither
the analog authority nor its low5/unknown11 metadata; it is not a recovered
physical ready state, DSP completion, IRQ or full-word readback.

The ordinary firmware then writes H16 `80000318=1000`. The existing documented
power-gate W1S model accepts that MCU output. A separate observer validates its
preflight before mutation and records the accepted configuration transition;
it creates no peripheral-ready effect.

The following native H16 AAFEON read at080D8EF8 uses only bit0 from the actual
latest completed programming job12. It does not borrow the next unissued job13.
`OpaqueAFEShutdownClear` confines upper15 unknown lanes to the original
LSRS/LSLS and same-port H16 clear at080D8EFE, then requires the ordinary byte
45B78=0 store at080D8F00. Both Board and global accepted-store observations are
required. The owner retains the representative0/known0001/unknownFFFE, original
pending-start records and all earlier input histories. Later essential
operation reads still trap through the retired owners.

Unknown R1 and flags remain confined through return. The known AM-state load
at080D9784 and final CMP at080D9788 converge at080D978A. An exhaustive isolated
execution of all32,768 odd initial halfwords proves identical registers, flags
and ordinary memory there; the only ordinary write is the known flag byte.
The isolated proof deliberately constructs the preceding virtual-zero branch
and is not physical or runtime acceptance. Original C235633–235640 and primary
printed249 corroborate the bit0 R/W clear; the supplied raw instructions govern
the actual widths, frame and clobber path.

The focused normal-Machine regression executes19 original instructions from
the genuine pre-read archive through080D978C, with one selected virtual input,
the real power-gate output and the bounded AFE clear. It checks unchanged IRQ,
analog uncertainty and prior budgets, then verifies a complete archive
roundtrip. V30 archives require both independent owners and their histories.
Only a strict profile can load exact older identities with unissued additions;
enabling the new input requires a prospective profile change and fresh normal
state validation. Missing owners, input budget or existing zero history reject.

Virtual phone-off and storage drain remain open until later actual power
control evidence. Neither the DAC-control zero, a blank native UI nor a future
09D0 software request alone proves final off. No host storage flush or window
off action is justified by these intermediate steps.

## Actual selected-policy continuation

`native-shutdown-commanded-off-prospective-20261104-002100` records the explicit
prospective selection. CPU206917886/device515149066, all memory, clocks and
existing input histories remain unchanged; no instruction, guest write, contact
or device event occurs during selection. The selected archive passes the normal
complete-state loader. The original strict source archive remains unchanged.

The immutable-source run `native-shutdown-commanded-off-20261104-002200`
actually consumes its sole virtual0 at device515149067. The real W1S1000 is
accepted at515149072, then the partial AAFEON and ordinary flag clears complete.
It continues for3,626,717 native instructions to the next strict boundary.
There is no further input credit and no storage flush or final-off claim.

`native-shutdown-next-fir-20261104-002300/pre-boundary.ppst` is coherent before
another MCU FIR output at080D97C4, CPU210544602/device518775782. Both runtime
source manifests report no changes. The native player now refers to external
ROM resource0828AC8E/length0355; the earlier Wood resource was082929AC/0084.
The retained MED request block still contains the earlier shutdown-stop header
00240000. Its purpose and subsequent audio/shutdown behavior need separate
binary/C investigation. The old programming guard correctly rejects this new
asset/context; it is not bypassed or treated as a successful audio operation.

A real native open0 at080E8F50 appends retirement of the old WT12 token after
its seven spent events. Archive validation retains the original input-time
source unchanged and permits only this exact later retirement record; every
other request/budget change remains diagnostic. The later coherent archive
passes normal restore and full-state roundtrip, including that retirement and
both distinct uncertainty masks. These observations are headless internal
development evidence, not physical keyboard or powered-off UI acceptance.
