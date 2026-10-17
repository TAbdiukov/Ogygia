# Source1 command80 observation

**127 selected checks PASS; native041 command path and timer-worker chain observed;
whole run FAIL; observation040 STOPPED.**
`ot756.frame_power.Source1PowerCommand` (`Board.frame_power`) uses policy
`ot756-source1-native-80-write-observation-v1`. It accepts one exact native
halfword write80 to06000800 under an owned source1 handler. This is a bounded
virtual write observation. Physical command meaning, completion/readiness,
power state and any clock or radio effect remain **UNKNOWN**.

## Historical native039 boundary and binary path

The supported external raw16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Raw/container offset is zero; decompiled C is navigation only. Original code
and current independent copied bytes are checked separately.

Historical039 starts at original CPU reset with only completed038 NOR deltas,
not CPU/RAM state. On fingerprint
`a75c1b9dda90a7a049f99afa750dcde1d2b66c7d3556fcb29a60148c34d9e107`,
the native active25 updater stores9/0 and POPs to16EE6. The later original
source1 call reaches STRH at03B429EE with r0=80/r1=06000800, LR16EEB,
SP3C2D8/CPSR33. The old cold-power endpoint rejects it, leaving whole039
**FAIL exit1**. This is a pre-store boundary:039 does not prove acceptance,
the following delay, gate release or helper POP for this new component.
Its390 OT756 plus22 shared/existing-device synthetic IRQ checks are historical
a75 coverage, not results on the subsequently changed tree.

**CONFIRMED — BINARY:** source1 calls through copied16EE6/120E0 to the
original conditional helper03B429D6. It tests native flag03163E05 bit10;
when set, original instructions clear that bit, acquire the counted gate,
write80, call native BB9BEE with r0=0x40 (decimal64)/r1=0, release the gate
and POP to16EEA.
The no-flag branch skips the command. The model does not perform those flag,
gate, delay or return instructions for the guest.

| Original evidence | Raw interval | Runtime / backing |
| --- | --- | --- |
| Conditional helper | `[0xB429D6,0xB429FC)` | `[0x03B429D6,0x03B429FC)`, immutable Thumb RX |
| Helper literals | `[0xB42A10,0xB42A1C)` | `[0x03B42A10,0x03B42A1C)`, immutable read-only pool |
| Source1 caller/pools | `[0xFD6428,0xFD64C4)` | `[0x16ECC,0x16F68)`, independent copied code/pools |
| Mixed-state bridge | `[0xFD163C,0xFD164C)` | `[0x120E0,0x120F0)`, independent copied Thumb/ARM/pool |
| Counted-gate code/pool | `[0xC00960,0xC00970)`, `[0xC009F8,0xC00A00)` | corresponding upper03C0… immutable backing |
| Native delay/pool | `[0xBB9BB8,0xBB9C02)`, `[0xBB9C2C,0xBB9C30)` | corresponding upper03BB… immutable backing |

All intervals are half-open. Current remap/copy lifetime and exact original
bytes remain guards; a decompiler label alone does not establish an alias.

## Virtual acceptance and state lifetime

**TENTATIVE — virtual policy:** only STRH80 at03B429EE/Thumb-SVC is owned.
The current opted-in [source1 clock](frame-clock.md), its captured native IRQ
frame/current TCB/interrupted stack, shadow1 and exact caller words must remain
valid. SP3C2D8/LR16EEB, original helper/parent words, r8=3C2FC, native stack
owner in r10, gate depth1 and the already-cleared flag bit10 are required.
Shared BASE must retain initialization14 with no active cold-shutdown,
auxiliary configuration or startup-sample owner. A live Core write may retain
only its exact typed `(Board,BASE,BASE+2)` lease; restoration requires no lease.

Acceptance appends a scalar receipt only. It supplies no read/status backing,
stored ready value, time advance, guest register/RAM write, power transition,
callback, timer acknowledgement or queue/scheduler action. The native delay,
gate release and return must execute separately. Other addresses, values,
widths and contexts remain strict, preserving existing cold-power contracts.

At most one command may be accepted per source1 generation. The bounded32
scalar records retain typed sequence/generation/task/time/value/cleared-flag
facts; generation cannot precede its command sequence, and counts cannot exceed
the retained clock generation. Retired history never rereads an expired helper
or interrupted task frame. An archive at the still-unretired STRH is rejected;
the immediate post-store03B429F0 boundary must retain its exact live source1
owner, receipt and original CPU/frame context. Changed policy rejects before
live state adoption; transient actual-image caches are rebuilt after load.

`frame-power-v1-focused-001` passes42/0FAIL/0SKIP in29.09 pytest seconds
(30.440346 host seconds), on unchanged fingerprint
`cbb5e0c236359fa2f6e4626cd558dcafe24960f3530264d50d381d3a284159ae`.
Controlled fragments execute the original BL/bridge/PUSH/flag/gate/store/delay/
release/POP. Archive continuation runs the returned restored machine without
CPU repairs and leaves the original machine unchanged; reset checks the
returned fresh component against the old accepted command. These are explicit
synthetic prerequisites, not reset-run or physical-completion evidence.

`frame-power-v1-risk-002` separately passes85/0FAIL/0SKIP in69.27 pytest
seconds (70.825845 host seconds), on the same fingerprint. Its52 cold-power,
20 startup-lifecycle and13 selected source0 cases are disjoint from the42,
giving127 current selected passes. This does not add historical039's412 as
current coverage or establish a full regression/current package.

Observation040 starts from original CPU reset with only the same completed038
NOR seed, SHA-256
`5daee8c0c9b5a98af3820eba32d1b114100bcb72093dc197614ebf4453be9a28`,
with opted-in P1024/ticks32/max40000. No CPU/RAM state is restored. Its passive
power observer raises`TypeError: dict() got multiple values for keyword argument
'current_tcb'`: the helper passed a field that the real emitter already owns.
The host smoke emitter had missed that interface collision. The process closes
with an uncaught observer error, not a firmware trap or completed native run.
No final summary/observer report is available; the actual stopped guest CPU
context and guest exit status remain **UNKNOWN**. Its ignored interruption
manifest pins the remaining files and host traceback; a last progress print is
not terminal CPU/work evidence. No command80 acceptance, delay/return or M3
result is inferred from040.

The passive helper's field was renamed to avoid the real emitter's reserved
key. Host-only interface smoke checks are not guest acceptance. A separate041
run completes on the unchanged tested executable tree and same038
NOR seed/profile; no observer-only pytest rerun is claimed. Its archived
observer SHA-256 is
`dfa8547b1a08db0b1828a1b47009858b7f4d381194da03ae9ba18d838dd6a562`.

Eleven detailed command-route points observe native flag14→4, gate0→1,
accepted STRH80, original delay(0x40,0), gate1→0 and helper POP to16EEA.
The one scalar receipt belongs to source1 generation387/TCB1FFC. All eleven
source identities and applicable predecessors match. A separate four-point
no-flag route returns without a command. These are native instruction effects;
the endpoint still supplies no physical completion or readiness.

Later, queued generation2 expires at frame397. Native source0 status8/header/
notification/final8000/POP leads to a type2/source19 record, the exact1003 waiter
being admitted through the pending dispatcher, saved-frame restoration and
actual resume plus next instruction. Original relative work calls CD66CB,
stores flag1, unlinks/frees the owned node and lets1002 leave its flag poll.
The [native041 record](native-contexts.md#original-reset-observation-041)
separates that scoped chain from two passive return-site predecessor mistakes
and from full architectural IRQ-return proof, which this observer did not capture.

Whole041 **FAILS exit1** at a later frame-snapshot read06006004,
PC03B72062/LR03B5CFB5/SP0314F538/CPSR40000033. Its caller is outside the
implemented source1-origin snapshot contract. All2,928 detailed events fit
below4096; observer_errors is empty. The validated127 checks remain current.
Complete M3 awaits the production scenario checker and current supporting IRQ
contracts; Home, settings and physical command completion remain unproved.
The next four commits remain milestone-only; this endpoint is not a milestone.
