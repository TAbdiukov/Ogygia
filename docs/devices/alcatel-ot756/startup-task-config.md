# Native startup task fields and configuration

These finite adapters preserve original instructions and use exact image,
code, current TCB/profile/R10/stack, sparse initialized caller and gate proofs.
They add no scheduler/task/callback or GUI writes. All native runs below are
restored continuations of the new original-reset V2 checkpoint; they are not
fresh cold boots. Physical peripheral roles remain unknown.

## Task1007 header fields

[The stateless header reader](../../../src/ot756/task_header_fields.py) owns
only original1565C/1565E/15660/15662, LR1BF83. Native task1007 entryB3D6A1
declares stack0314BC28/640h; the live SP is end−100h, gate1. Sparse callers,
the live header/output extent, existing opted-in frame grid and independent
timer/source0 leases must agree. The native H38 retry and output stores run;
the old cache flag is not reopened after the native branch selected this route.
The virtual H30/H38/H40 fields have the same explicit coherence policy as the
[task2001 reader](task-frame-fields.md), not physical radio timing.

`m4-task-header-fields-focused-001` has **10PASS/0FAIL/0SKIP**,5.084 JUnit
seconds/5.9128414 host seconds on unchanged fingerprint
`b3b95778143043fd6f3441ad99f11e97422b25b20825d062e1977931e5a85bde`:
8 [new header cases](../../../tests/test_ot756_task_header_fields.py) plus2
existing frame-field cases. Resume001 preserves FAIL1 at the old unsupported
getter; resume002 passes this path, then FAILS at a different native task's
E000 store. Neither result is Home or barrier/readiness acceptance.

## Task1005 E000 stores

[The E000 adapter](../../../src/ot756/e000_config.py) records seven original
halfword zero stores BB9D2A/2C/2E/30/34/36/38 at E000 offsets0/4/C/1C/24/28/2C.
Native task1005 entryB3E2FF/profileB8491C declares stack0314C268/2BCh;
SP=end−40h, LRBB9D21, gate0. The original clock-result branch has already
selected cold initialization. The adapter does not reread its retired mutable
mask between stores or manufacture a ready/status bit. Native calls and RAM
state updates continue.

`m4-e000-config-focused-001` has **7PASS/0FAIL/0SKIP**,2.745 JUnit
seconds/3.5538321 host seconds on unchanged fingerprint
`9bafa6acb09792597707c058a47855d7e75e13b5f7427e28aeeb5fd749cef509`.
Resume003 proceeds past the seven-store cold initialization, then FAILS at the
separate task1008 configuration read0810. E000's physical role is UNKNOWN.

## Task1008 configuration0810

[The0810 adapter](../../../src/ot756/pin810_config.py) owns only readB46586 and
writeB46590 in original helperB46582, called by BLB4774E/LRB47753. Task1008
entryB476DD/profileB8492C declares stack0314C524/3E8h; SP=end−58h, gate0.
Native PUSH preserves opaque r7; only initialized saved returns atSP+4 and
SP+4C are constrained. The adapter does not use the old E000 task's ancestry.

**TENTATIVE — named virtual configuration:** an unset0810 backing reads0.
Original instructions compute `(value&FFFE)+1` and STRH1; that stored1 remains
readable only in this same guarded route. There is no poll or readiness branch
in this RMW. No SIM/presence/parity or electrical meaning is claimed. The
stateless module adds no Board instance/state-graph field or policy key, so an
older checkpoint with no0810 backing remains valid; saved optional backing is
typed0/1. Unknown callers, widths, foreign leases and values stay rejected.

`m4-pin810-config-focused-001` has **10PASS/0FAIL/0SKIP**,5.129 JUnit
seconds/5.9158496 host seconds on unchanged fingerprint
`e4e9c5e1979dc31a3dd92e2ecba42d704e564107ff67b97866a4bc7684753a41`.
Controlled original BL/PUSH/LDRH/mask/set/STRH stops before the separate
resource lookup. Actual pre-read/post-read/post-store archives restore returned
replacement machines without CPU repair or graph changes.

Resume004 proceeds past this RMW and native following callee work, then
**FAILS exit1** at the existing serial owner's unsupported finite query:
halfword06009800=0, PC1632A/LR16327/SP0314C84C/CPSR40000033 in task1008.
Its summary SHA-256 is
`3a747949e25bfa05dee0c05249a2cd313e08c1c4da3184e3bff8e4682d59e857`.
At ticks1041280/frame406, active18 target407/ticks1041312 has not expired;
due remainsNone. No18 IRQ/collector/ACK, new LCD surface, Home, No-SIM or SIM
insertion follows from these configuration transactions.
