# Task2001 native frame fields

The model-owned [task-frame field reader](../../../src/ot756/task_frame_fields.py)
supplies only the original task2001 halfword query at15538/1553A/1553C/1553E,
LR1D303. It uses the existing opted-in source1 frame grid; it creates no time,
packet, cause, task wake or guest RAM write. Native H38 retry, stores and
formatting execute. Policy is
`ot756-task2001-native-frame-fields-from-existing-clock-v1`.

**CONFIRMED — binary and bounded contract:** native entryCC6E75 declares
stack0314FA78/3E8h. The producer query SP is end−50h; R10, current TCB/pool, sparse
original callers, current code/image and Thumb/SVC/gate0 must agree. The
producer route requires no active queued program and an idle source0 owner.
An old cache-mode byte is not reopened after the native branch has selected
the hardware query.

**TENTATIVE — virtual data:** for `FN=frame_clock.frames % 0x297000`, H30 is
`FN//1326`, H38 is `(FN%13)|(((FN//13)&1)<<4)|(((FN//13)&7)<<8)` and H40 is
`FN%51`. Each actual read samples the existing grid; original H38 repetition
handles a changed frame. These fields are coherent virtual inputs, not RF
reception or recovered physical phase/frequency.

`m4-task-frame-fields-focused-001` passes **12/0FAIL/0SKIP** in7.264 JUnit
seconds/8.2563425 host seconds, unchanged fingerprint
`46623c774ce241d1ce241c9cf2c25d6f7c9f13bc5e8b3d9672a00163ac74b086`:
7 new [field checks](../../../tests/test_ot756_task_frame_fields.py) and5
selected existing source0 checks. This is a selected result, not a full suite.

Restored original-reset continuation006 preserves whole FAIL1 at15538 before
this new contract. Restored007 proceeds past the native getter and then
FAILS at the separate source1 CONFIG604C read17698/LR1765F/SP3C2C8 in frame405.
Its summary SHA-256 is
`7f303f968c907648dccf05890850294569304c193204fb1826eddfff98c18a49`.
Both are diagnostic checkpoint continuations, not fresh cold boots. No new
GUI/text/LCD surface, Home, No-SIM or SIM-insertion acceptance is established.

## Finite callback-drain caller

Mailbox-v1 resume003 reaches the same original getter at `15538`, LR `1D303`,
with task2001 SP `0314FDF8` (stack end−0x68), rather than the producer frame
at end−0x50. The earlier route and its sparse ancestry remain unchanged.
The callback-drain route additionally pins its original `1C3BC`, `CCC89C`
and `CCAB4C` code and initialized saved returns at S+0x0C=`1D303`,
S+0x24=`1C521`, S+0x4C=`03CCC8B1`, S+0x54=`03CC6EB9` and
S+0x5C=`03B80EF3`. It reads no pending callback result or future output as
admission evidence. Current TCB/profile/entry/R10, full declared stack,
Thumb/SVC/gate0, no native IRQ nesting and an idle source0 owner remain
mandatory. The callback route's independently validated queued
timer may have an active program, but no due event or partial MMIO lease;
the producer route retains its stricter no-active-program condition.

Read-only probe019 is preserved as **FAIL_DIAGNOSTIC**: its expected
S+0x54 return was `03CC6EB5`, while the actual saved return is `03CC6EB9`.
Corrected probe020 is **CAPTURED** with all sampled original-code identities
matching and `cpu_before == cpu_after`. It restores the standard returned
replacement from the untouched mailbox checkpoint, stops before the original
LDRH and supplies no register, RAM or callback repair. Probe020 SHA-256 is
`adb22b038f6bbf11e86afc2d3a8ac77c5c2f884a25ba27ab28b690d834c56895`;
the ignored reports are `native-callback-frame-probe-019/probe.json` and
`native-callback-frame-probe-020/probe.json` under the model artifact root.
The current callback pointer is observation only, not proof that it ran.

This is a second finite caller for the existing stateless wire reader. The
live-frame formulas, native H38 retry and instruction/clock accounting are
unchanged. There are no new state fields, profile inputs or policy versions;
the compatible mailbox-v1 checkpoint can be restored normally, without an
archive rewrite.

`ot756-20261018-callback-frame-focused-001` preserves **22PASS/2FAIL/0ERROR/
0SKIP** at unchanged `b8b302ec…`. Both failures asserted a saved leaf-frame
word after its wrapper had already returned; the native formatter's later
PUSH legitimately writes `1D341` over old S+0x0C. The fixture correction
checks saved ancestry while stopped at `15538`, native FN scratch at `155AC`
before formatting, then only published output/SP/R0 after return. Production
is unchanged by this correction.

The repeated selection `ot756-20261018-callback-frame-repair-001` records
**24PASS/0FAIL/0ERROR/0SKIP**, 18.61 console/19.9310433 host seconds, unchanged
fingerprint `e4248017483f9e04371f1bd56123a4bef590ade0eaceceaa698819e7a28b86ce`:
14 controlled callback-drain cases, seven retained producer cases and three
retained mailbox-tail archive cases. Original reads, inverse formatting,
publication and H38 retry execute with explicit synthetic outer ownership;
actual post-load replacement archives and sparse caller/code/task rejection
are checked. This is selected coverage, not a full regression or24 new cases.
Report SHA-256 values are
`181b32fe7e3c1953dce5d40d28eacec5f1e522250b63e0924316d7f2d14b9007`
and `6ab8075bce46501f8f257494e548c6a124217eae6abedca522c4084ec83e1da4`
respectively, under `artifacts/shared/ot756-port/`.

## Independent active-program coexistence

Restored `first-boot-mailbox-v1-resume-004` preserves whole **FAIL1** before
the first `15538` read is accepted. Its callback frame is valid, but the prior
guard also required the separate queued25 program to be absent. The actual
program is generation4/loaded4, committed at FN407 and due at FN412; current
FN407 has no queued due event or pending MMIO lease, while source0 is idle.
The run retains the selected `e4248017…` fingerprint and no clock read or
callback progress is inferred from this rejected access. Summary/manifest
SHA-256 values are
`8fcb54924c3e2c78e14f2620b1bfca6309400212447cc1371f37b73f533b2c07`/
`0e6ac1111c31f66c2e892d661e800638d74b278871a6659b4d3953966ad72c05`.

The narrow follow-up permits that independently validated, non-due queued
program only for the finite callback origin. It preserves all queued-program
state validation, rejects due/pending/IRQ-handler ownership, and changes no
timer value, program deadline, source0 permission or old producer scope.
The24-case repair result above belongs to the preceding guard revision.

Final `ot756-20261018-callback-active-001` records
**27PASS/0FAIL/0ERROR/0SKIP**, 24.45 console/25.450733 host seconds, unchanged
fingerprint `60adb61293f70e9ecbb73bd8757583d12c4ee59ed042b211f8d76d3cbfb4baa4`.
The selection comprises three new active-program coexistence cases,14 drain,
seven producer and three mailbox-tail archive cases. Its recorded reader
source SHA-256 `81ad1c9d23e2ca2f3d68d3e067332bb78283eea08b560689d075587339e75503`
matches the current file. Report SHA-256 is
`f56575993fdca87fac449993ed48d708ea08b5544fd66f6efdffb4358a43756f`.
Earlier22PASS/2FAIL and repaired24 reports remain distinct and overlapping.

## Restored native progress and next control boundary

`first-boot-mailbox-v1-resume-005` restores the untouched mailbox checkpoint
using this guard, before the three new coexistence tests were added. Its
full source/test fingerprint is therefore separately recorded as
`435a93a3ad0c16853a83f02a7dcb2cbab63574f11fd5e874c0037ab6713ff832`,
not the final27-test report's fingerprint. The production reader is unchanged
between those scopes. The run advances from the earlier rejected getter's
11,723,626 instruction entries to11,724,065 and reaches native callback
`B4D106 -> B4D08A` selector enqueue. This confirms progress beyond the field
read under the virtual grid, not callback completion.

Whole-run **FAIL1** is the separate halfword read `06004008` at
`03B725EE`, LR `03B725E1`, SP `0314FDB8`, CPSR `40000033` in task2001.
The existing finite interrupt-setup owner does not admit this new caller.
The independent queued program remains generation4/loaded4/dueFN412, source0
is idle, mailbox published1/completed0/replies0, and the second task1008 query
has not completed RX/cleanup. No control-register value is supplied at this
new boundary.

Work is32549 quanta/32557000 requested/11724065 instruction entries, final
1041568ticks/32549epoch, 10.4523376 host seconds and no diagnostic finalization
errors. Summary/manifest SHA-256 values are
`2b3c0f33fdebec2fa5c04fce9f96cd171464cd759ce7a5835c41936de420baf1`/
`29f4862db186867dbe8bcad3cb4865f3022a5166f1ac637b615468f773fba311`.
This remains a restored diagnostic segment, not a complete cold boot, native
No-SIM/SIM, Home, M4 or G1 acceptance. Full regression remains deferred for
the user-authorized two milestones.
