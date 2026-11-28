# Native CP14 debug output

## Command-line logging

Add `--dcc-log` to an OT-756 launch to forward firmware debug output
to the terminal, in headless or windowed mode.

```powershell
python run.py C:\firmware\ot756.bin --headless --dcc-log
```

The terminal shows the `MAYO` startup marker when the native logger emits
it. Native diagnostic packets appear as hex bytes with an ASCII preview.
Other CP14 output appears as a 32-bit hex word. Output goes to stderr so
it can share a launch with a serial endpoint on stdout. For example,
`2>ot756-dcc.log` records stderr to a file. The flag is off by default.

The console uses the existing CP14 write events, reverses the native
byte escaping and prints one line per packet. Structured trace filtering
is independent. The guest's configured log filters still determine
which packets reach the channel.

The external-firmware sender test observes the startup marker and a
complete native packet on stderr, including an escaped byte. It
also checks that console output works independently of the JSONL
category selection.

## General output instruction contract

Policy `ot756-cp14-output-opcode-immediate-drain-v4` recognizes the exact ARM
word `EE010E10` (`MCR p14,0,r0,c1,c0,0`) in any complete readable executable
mapping. The supported image, current ARM instruction, valid CPU mode and
typed device ownership remain checked. Caller address, task, stack, packet,
formatting routine and application buffer do not decide whether the output
instruction is available. Accepting the sink in valid ARM modes is virtual
board policy, not a claim about physical debugger privilege or attachment.

The endpoint consumes opaque R0, revalidates the complete prepared CPU context
and advances only PC by four. It reads no stack or application bytes, supplies
no receive data and changes no RAM, flags, clock, IRQ, callback or function
result. Native formatting, MRC status polls and returns still execute. Foreign
bus transactions and unfinished host assists reject. Unknown coprocessor
instructions receive the backend's normal diagnostic rather than this assist.
The sink remains stateless; unfinished assists remain unsaveable.

The native initializer, sender, receiver and pre/post-write archive checks are
retained. Former caller/BL/stack
rejections become apply-only independence checks, and new checks cover the
known instruction in mapped RAM, native BX continuation, valid ARM modes and
unknown or non-executable instructions.

`general-pwm-debug-focused-20261021-018` passed **170 checks, zero failures,
errors or skips**: debug initializer/general instruction34, PWM56 and signal/pin80.
This is one overlapping three-file selection, not a full regression; the sender
and receiver files were not selected. Console/host times were55.31/56.2434281
seconds. The ignored report in `artifacts/shared/ot756-port/` has SHA-256
`a71cec457a1c50edbdca24ba24170b988c69017db6e9d2eff4b29fefd7dff6c1`.
Its global `tree_unchanged=false` is preserved: two unrelated memory-test files
changed concurrently. The separate `-pins.json` note verifies all nine selected
source/test files unchanged; note SHA-256
`5d4544c027d4690714694c431142333a8d86540934aa48b2d8f5396bdd0e0b2d`.
This establishes the selected contract checks, not a new native startup or
No-SIM result. The historical results below describe earlier revisions.

## Historical bounded output-leaf contract (v3)

The previous policy `ot756-original-cp14-output-leaf-immediate-drain-v3` models the hardware
write at the original MCR rather than recognizing application packets. The
endpoint verifies the canonical supported image, original12-byte
BXPC/MCR/BXLR wrapper, ARM/SVC state, one of nine original Thumb BL return
addresses and that call's decoded target. SP must be aligned ordinary writable
RAM outside copied executable ranges. Foreign pending work or a bus lease is
rejected. Preparation/application revalidate the typed CPU context and advance
only PC+4. R0 is an opaque32-bit output word; native MRC polls and returns execute.

No packet bytes, filter selectors, TCB, task profile, caller-frame contents,
channel globals or gate depth are inputs to this hardware write. Native code
continues to own all those application decisions. The endpoint provides no RX
word, function result, status-register override, callback or physical completion.
The immediate debugger drain is **virtual policy**, not recovered link timing.
It has no persistent queue or new serialized fields; compatible quiescent states
remain loadable, while unfinished host assists remain unsaveable.

This explicitly replaces the historical v1/v2 task/packet admission guards
described below. Resume003 had passed both16/20-byte receive streams, then
encountered the same native output leaf from SP `00036BC8`. Repeatedly adding
task-stack and packet-length exceptions was the wrong boundary for a
coprocessor write. The common leaf still accepts only its exact original
instruction/call sites; other coprocessor sites remain unsupported.

The tests deliberately change contract with the implementation. Original
initializer, sender, receiver, framing, sign extension, escaping, native return
and pre/post-write archive checks remain. Former packet/frame/TCB/value
rejections become apply-only independence checks, with no continuation of a
mutated native caller. Code-only read spies prove that the endpoint reads no
application data. Wrong opcode, width, mode, caller/BL, stack, foreign lease,
pending work and stale prepared CPU still reject. The old selected reports
remain historical; they are not described as unchanged regression coverage.

`ot756-20261018-dcc-leaf-hardware-001` passed **67 checks, zero failures/errors/skips**:
initializer/hardware20, sender15, receiver30 and two shared undefined-instruction
cases. Console/host times are65.46/66.3793442 seconds. The unchanged tested
fingerprint is `d210232776efd8aa6b64e28556a37082d568dcff3abfede2c69ff1bbbf411176`;
report SHA-256 `49c2aebd9693c5adf4468bec42c6d6fb487d87dbdb345b1c42b8ce2b813e0188`.
The module SHA-256 is `4d8d66c1a484b840e412d5568f8a79e30c9dd51bf481b11659a22e9392a0ed08`.
The preceding finite16/20-byte selection remains separately recorded as61PASS,
47.73 console/48.6117066 host seconds, fingerprint
`2cf69a8fc19adfccacaeefc675f636656bd5dc13987e5c7b9c68300c87f456f0`,
report `7e97ecacb125a78fcdf9d7c7202ab07ac329c56e60190a0ec903d017d3a020ab`.

Same-tested restored resume004 passes the previously unsupported worker output
and reaches a different native card-channel write: `06000800`, width2, value0200,
PC `03BB9524`, LR `03B46237`, SP `0314C170`, Thumb/SVC CPSR33. Whole-run **FAIL1**
is preserved there, with33092 quanta,33100000 requested instructions,
11848822 entries and1058944 raw board ticks/epoch33092. Summary/manifest hashes
are `1a47873ff809bf020e721dda43395b5db7ec39b96e18126aa2ca2ca4ebfc60ee` /
`6e880b74b6dddc8fee7f889eaed19e7187b60a5309ae9ab0e7baa7836a04badf`.
This is additional native progression, not No-SIM/Home, new pixels or a completed
boot. Full regression remains deferred.

## Historical finite caller scopes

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

## Finite task5001 receive logger

The next native stream has a separate receive ancestry. Read-only probe027
captures task5001 at SP `03154B58` (stack end minus60h), with a20-byte stream,
saved parent `FC9633` and outer return `CEEFAF`. Original `CEEF8A` passes a local
output to the native queue receiver. Its dequeue at `1B91A` writes the removed
packet pointer to local+4, now S+2Ch. Original `CEEFA8` reloads that pointer and
calls `FC95EE`. The live packet joins saved S+4/S+2Ch; S+28h is opaque saved
scratch and is not an allocation pointer. The consumed queue/list is not reopened.

`FC95EE` selects the filter from packet+Ah. This differs from the earlier
`FC95A2` sender's packet+8 rule. Probe027's captured +8 value is read-only
header data, not the selected receive filter; the actual +Ah value was not
captured. Its old S+28h “allocation” label is also incorrect. A separate
annotation correction preserves the closed raw capture and its unchanged
CPU/stack integrity result.

The [assist](../../../src/ot756/debug_channel.py) retains the initializer and
16-byte sender scopes and adds only this finite receive caller, declared task
profile, sparse native return chain and ordinary writable20-byte packet extent.
Length+6, selected filter+Ah and the single already-loaded payload byte are its
packet inputs. Native framing, signed LDRSB, escaped10 bytes, MRC polling,
locking, BXLR and receive-wrapper POP remain original instructions. Preparation
and application revalidate the full CPU packet and change only PC+4. There are
no new state fields, profile settings, incoming debugger data or physical
completion claims.

The15 [receive tests](../../../tests/test_ot756_debug_channel_receive.py) enter
original `CEEFA8` with explicit synthetic outer callers and an already-received
packet/local. They do not execute the native queue dequeue or prove allocation
or boot. Original filtering/framing/return reaches `CF0714`; their test packet
emits24 writes, and the bounded28-opportunity fixture includes the native epilogue.
Four actual pre/post MCR archives resume the returned replacement. Other cases
cover current-byte-only reads, opaque S+28h/unselected+8 independence and strict
caller, receive-local, length, filter, pointer, signed-value and code rejection.

Selected ot756-20261018-debug-channel-receive-001: **46PASS/0FAIL/0ERROR/0SKIP**
(receive15 + sender15 + initializer16), 37.51 console / 38.3902106 host seconds.
The tree stayed unchanged at 2c083df0b6b1f7853cd0baa37dab908b0d0e3103c8a967ea5bec8d0e79c75f4d; report SHA-256
443eae05e1bdd325834923ec458585d7e52a0c3d62853d20f1dc41b3e14df8f0. Native continuation after the receive assist is reported separately. Probe027
is boundary evidence from the still-failing native path, distinct from these
controlled tests. No new No-SIM/Home/SIM-insertion, DSP RX/completion, complete
cold boot, M4 or G1 result follows from this extension. Full regression remains
user-deferred for the next two milestones.

Evidence pins: probe027
`68fe5607f81a0845c7982c931ca0ae4899422a318b545a21e099500caf0f0344`;
annotation correction
`5750a88854380c9fc98ed06d268f91a6962fef7187a114efa2b6ad4e3f3a7911`;
reviewed source candidate
`0bcd05faddab69bcfd41f3dd96719cee7b7ace522ed4c882f5626dc8ad2db7fa`;
promoted source (title only removed)
`ab8dd536f530383c96ebf97f23e51e5508ff3e5041b3042064e6ef43a07bcde6`;
receive test
`bb8bf556ecb994002ad550b87210c4cb4149503a653f6011b09122b40e601188`.
