# Native CP14 debug output

**CONFIRMED — binary and restored native execution:** original Thumb BXPC at
`03FC9678` enters ARM at `03FC967C`. Word `EE010E10` is
`MCR p14,0,r0,c1,c0,0`, an ARM7TDMI DCC data write. The neighboring native
MRC reads the DCC control register and tests bit1. See the
[Arm technical reference manual, section5.8](https://documentation-service.arm.com/static/5e8e1323fd977155116a3129).
The backend accepts that control read but raises undefined for the write.
The resulting native exception logger is preserved; its timestamp guard was
not relaxed to conceal the unsupported instruction.

The initial scoped [device assist](../../../src/ot756/debug_channel.py) admitted
four initializer calls producing `M`, `A`, `Y`, `O`. Exact image,
original code, ARM/SVC state, task5000 profile, current TCB, stack, sparse
native caller returns, configuration, instruction width and word/return pairs
are required. Preparation captures all GPRs/CPSR; application revalidates them.
It advances PC by4 and changes no other guest register, memory, flag or return.
Native status polling, interworking, stores and BXLR remain instructions.

**Historical initializer policy:** `ot756-task5000-native-cp14-init-immediate-drain-v1`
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

## Finite task5001 sender

The stateless assist also admits the original task5001 sender under policy
`ot756-native-cp14-init-and-task5001-stream-immediate-drain-v2`. It retains the
four initializer callers. The new scope requires the immutable5001 profile,
declared stack `031524A8+2710h`, SP at end−F8h, sparse saved returns including
`FC95E7`, and the live16-byte allocation joined through saved S+4/S+28h.
Original `FC95A2` selects the filter from packet+8; packet+6 supplies length16.
Probe025's earlier “consumed” tag annotation at+Ah is preserved as an error;
the separate correction identifies+8 without changing captured bytes or CPU.

Original `FC9522` emits delimiter10/type11, sign-extends ordinary bytes with
LDRSB and emits two10 words for an escaped10 byte. The assist verifies only
the consumed length/filter halfwords and, for payload calls, the single byte
already loaded by native code. It does not read future packet bytes or padding,
rewrite the packet, supply a function return, or bypass native polling/locking.
Preparation/application retain the exact CPU check and change only PC+4.
The debugger drain remains virtual: physical attachment and timing are UNKNOWN.
There are no new state fields/profile settings; pending host assists remain
unsaveable and compatible quiescent checkpoints use their standard restore.

`ot756-20261018-dcc-stream-focused-001` preserves **31PASS/2FAIL/0ERROR/0SKIP**
at `207eda9f…`: fifteen new stream cases, sixteen retained initializer cases,
and two shared exception cases. The two failed fixtures stopped after twenty
MCR opportunities before the original epilogue could return. Only their finite
fixture budget changed to24; production source stayed
`9dc56439506ebfe35238bba604fb8822408f7806c90efe395453ed4e51c1178f`.
The separate `ot756-20261018-dcc-stream-repair-001` has **31PASS/0FAIL/0ERROR/0SKIP**
(stream15+initializer16), unchanged `16ea749a…`,30.80console/32.3058531host seconds.
It is not a33-case rerun or a full-regression result. The fixture's allocation,
outer task entry and selected native configuration record are explicit inputs.

Same-tested restored `first-boot-mailbox-v1-resume-010` traces24 guarded words:
four initializer markers and20 native stream words, then continues to a
separate task5001 header query. Whole-run **FAIL1** remains at `1565C`,
LR `1BF83`, SP `03154B00`, R10 `031524A8`, CPSR `20000033`; packet `033C13D8`
and output+9 are not admitted by the existing header scope. Work is32655 quanta,
32663000 requested and11777446 instruction entries; final board ticks1044960/
epoch32655,14.8647335host seconds, with no finalization errors. Summary/manifest
SHA-256 values are `d16750c04d6f15764f42d6933c9ed5a17fe8e27fa0c2e85c1cfdf565c50cf47c`/
`61db053b217dbbf3281bdd33e7b16f65b53a80522ec4f3ef27c25d4c33907cb0`.
The LCD projection remains the same logo; No-SIM, SIM insertion, Home, DSP RX,
complete cold boot and M4/G1 acceptance are not established.

Evidence pins: probe025 `9b927b4a5c9decd74a12044b02d61f8f6639b27d602d1d2104c77efdcf55c764`;
annotation correction `9e5606cd895bb7ecf3e0f0f21ef343f838debd894e6f6481c1794572ec2f8f6d`;
initial report `0f35cda99c6b2cf89100fa7274ddbf44d824f5ccf2dba499083a61ca4ddd6923`;
repair report `1487e4916644fe1449aec9d09e71377e8a21a1f16da7b7046f922a71db2a926c`.
