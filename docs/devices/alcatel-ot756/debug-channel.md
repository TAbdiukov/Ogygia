# Native CP14 debug output

**CONFIRMED — binary and restored native execution:** original Thumb BXPC at
`03FC9678` enters ARM at `03FC967C`. Word `EE010E10` is
`MCR p14,0,r0,c1,c0,0`, an ARM7TDMI DCC data write. The neighboring native
MRC reads the DCC control register and tests bit1. See the
[Arm technical reference manual, section5.8](https://documentation-service.arm.com/static/5e8e1323fd977155116a3129).
The backend accepts that control read but raises undefined for the write.
The resulting native exception logger is preserved; its timestamp guard was
not relaxed to conceal the unsupported instruction.

The stateless [device assist](../../../src/ot756/debug_channel.py) currently
admits only four initializer calls producing `M`, `A`, `Y`, `O`. Exact image,
original code, ARM/SVC state, task5000 profile, current TCB, stack, sparse
native caller returns, configuration, instruction width and word/return pairs
are required. Preparation captures all GPRs/CPSR; application revalidates them.
It advances PC by4 and changes no other guest register, memory, flag or return.
Native status polling, interworking, stores and BXLR remain instructions.

**Virtual policy:** `ot756-task5000-native-cp14-init-immediate-drain-v1`
models a debugger immediately consuming each supported write. It supplies no
incoming data or persistent queue. Physical debugger attachment and timing are
UNKNOWN. There are no new serialized fields or profile settings; compatible
quiescent checkpoints need no rewrite. Unfinished host assists are rejected
on save and restoration. Other write callers fail diagnostically.

Passive probe024 (`dfee88787d0c1af09044ca13b1985c50766e831eb5b3b0d80ce590d9d1483266`)
captures the first write before execution with CPU/stack unchanged.
`ot756-20261018-dcc-init-focused-001` records **21PASS/0FAIL/0ERROR/0SKIP**:
16 new controlled native initializer/architecture/archive/guard cases,
four retained shared exception cases and one startup-admission case.
Its unchanged code fingerprint is
`32e9dfa6dcd5b36bc5c4d9e5b082215be48cd7d92d1a0d28ba7c6aa67aca7f93`;
the report SHA-256 is
`b8ec23a35b8c198c09258debd844218bc28568efc268123765c47623a546867a`.
Console/host times are11.93/12.9706742seconds. Dormant lookup records and
outer fixture callers are explicit synthetic inputs, not a boot claim.

Same-tree restored `first-boot-mailbox-v1-resume-009` emits all four guarded
words through native calls. Whole-run **FAIL1** then occurs at the same MCR
from a different native stream caller: LR `03FC9543`, SP `03154AC0`,
R10 `031524A8`, ARM/SVC CPSR `20000013`, R0 `10`. That caller remains
unimplemented and is rejected before a write. Work is32623 quanta,
32632000 requested,11767898 instruction entries; board ticks1043936/epoch32623.
The runtime summary/manifest SHA-256 values are
`5cef54bc065a0ab1fe6738796a6f5fb09e095c78c1c4c9cb5b584fc328b78a32`/
`53e4bbcb3a7e0539a3fae5e0011e840aa9a604b6684fd5c0728af52bb09a22d9`.
No No-SIM/Home/new LCD surface, DSP reply or completed M4 follows.
Full regression remains deferred by the user.
