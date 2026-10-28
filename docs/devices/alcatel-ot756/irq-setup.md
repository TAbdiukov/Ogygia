# Native interrupt-initializer configuration

The current `InterruptSetup` policy is
`ot756-native-interrupt-setup-mailbox-rmw-v2`. It preserves the two initializer
stores below and adds one exact, separately owned stored-control read/AND/write
for native command `0x012B`. See [mailbox control](mailbox-control.md) for its
guards, controlled-instruction evidence and limits. The v2 selected checks pass;
observation034 was **STOPPED** before mailbox evidence. Independent original-
reset035 passes the scoped nine-stage stored-RMW route, using only completed033
NOR deltas as its storage seed, with no CPU/RAM state restored. Its whole result
is **BUDGET_EXHAUSTED exit2** at the later native flag wait, not completed boot.

The historical v1 contract below used policy
`ot756-native-interrupt-setup-write-pair-v1`: two ordered write-only halfword
stores from the original initializer. Their physical purpose and downstream
effects remain **UNKNOWN**. The implementation supplies no reset register
values, readback, ready bits, counter movement, causes or acknowledgements.

The supported external image is raw16MiB, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All intervals below are half-open, with no container offset. Upper-image code
has original read/execute backing; literal pools are read only. Copied code
has independent executable RAM backing only during its validated native copy
lifetime. These translations do not establish a global decompiler alias.

| Role / C navigation anchor | Raw file interval | Runtime interval / state |
| --- | --- | --- |
| Initializer `sub_30B76A1C` | `[0xB76A1C,0xB76A84)` | `[0x03B76A1C,0x03B76A84)`, Thumb |
| Original handler/base literals | `[0xB76A84,0xB76AA8)` | `[0x03B76A84,0x03B76AA8)`, data |
| Platform calls inside `sub_30B48830` | `[0xB48D98,0xB48DA4)` | `[0x03B48D98,0x03B48DA4)`, Thumb |
| Five copied wrappers, helpers and pools; C labels are not used as an alias | `[0xFD6130,0xFD6510)` | `[0x16BD4,0x16FB4)`, Thumb plus data |

The copied span belongs to the independently verified scatter source
`[0xFCC624,0xFE77A0)` → RAM `[0xD0C8,0x28244)`, and is rechecked against
the hash-checked external image before admitted accesses and active restoration.

## Instructions and observed boundary

**CONFIRMED — BINARY:** `0x03B76A1C` masks sources0/6/7/3/1, installs
the following native handler pointers, then unmasks sources1/3/7/6/0.

| Source | RAM slot | Original Thumb pointer | Observed controller configuration (hex) |
| --- | --- | --- | --- |
| 0 | `0x3C308` | `0x16BD5` | `0x0B` |
| 1 | `0x3C30C` | `0x16E35` | `0x13` |
| 3 | `0x3C314` | `0x16E6D` | `0x0E` |
| 6 | `0x3C320` | `0x16F69` | `0x11` |
| 7 | `0x3C324` | `0x16F85` | `0x12` |

The initializer then executes exactly:

| Order | PC | Instruction-level transaction |
| --- | --- | --- |
| 0 | `0x03B76A74` | `STRH r0,[r1,#0x10]`, `r1=0x06006000`, `r0=0x60` |
| 1 | `0x03B76A7A` | `STRH r0,[r1,#8]`, `r1=0x06004000`, `r0=1` |

**CONFIRMED — NATIVE_RUN:** original reset continuation013 stopped before the
first unsupported store, at PC `0x03B76A74`, LR `0x03B76A71`, SP `0x2A3C`,
CPSR `0x33`, with gate depth0 and no causes. Its controller metadata confirms
the five configuration values above and unmasked bitmap `0xCB`. That entry
observation alone does not execute either new endpoint transaction.

The implementation records each value only when that original store occurs.
It requires their order, actual image and original code/pool/caller identity,
active remap and copied-handler identity, installed slots, relevant controller
configuration, bitmap `0xCB` unmasked, no causes, gate0, Thumb SVC, exact
PC/LR/base/source values and a bounded eight-byte ordinary-RAM frame.
The frame's saved return is `[SP+4]=0x03B48DA1`; its complete bytes remain
owned across the pair. Unrelated controller mask bits are not fixed to a
captured whole-register constant. No physical clock prerequisite is established
by this initializer, and none is guessed.

The second store retires the frame lease. Original `0x03B76A80` subsequently
clears RAM `0x03166AE0`, and the original POP returns0 to `0x03B48DA0`.
The endpoint does not write that RAM, change the return value or invoke a
handler. Native queued work and scheduler dispatch remain separate milestones.

## Limits and lifecycle

**STRONG INFERENCE — BINARY:** bit0 of `0x06004008` participates in
mailbox/software-flow gating: original routines clear it while changing queue
state, and copied `0x16CE0/0x16CEA` restores it when native RAM
`0x03166B22` becomeszero. This does not prove ready or interrupt-acknowledgement
semantics. Under v1 those later RMW callers and all reads remained unsupported.
V2 admits only the single command012B caller described separately; other
readback/status and RMW callers remain strict.

Neighboring source handlers read `0x0600400C/10/18/24/28`; several poll bit15.
Their physical completion/clear protocols remain **UNKNOWN**. The separate
`0x03B72060` getter combines halfword reads at `0x06006004/0` into32bits;
those live values are not readback of `0x06006010`. Neither initialization store
authorizes that counter, another status address or an IRQ cause.

State contains the sparse written backing and pair stage, plus the live frame
after the first store or only a bounded retired stack extent after the second.
Active restoration validates the captured outer frame, installed code/slots
and stable controller configuration; a current nested IRQ stack, mask, cause
or gate depth does not replace that captured owner. Before either original
store executes, the live per-access quiet-controller guard must still pass.
Retired validation does not reread a frame the guest may reuse. Host-only image
cache identity is reconstructed, and model policy/class/owner links are checked
before accepting a replacement. Reset creates an empty fresh pair.

The53 new tests pass after renaming a pytest-reserved import alias;275 selected
channel/platform/IRQ/machine/lifecycle/board cases pass on equivalent production
code. Failed setup results, exact commands, fingerprints and a comment-only
source correction are retained in [historical status](status-history.md#native-interrupt-setup-checkpoint).
The controlled fixture executes the actual original platform BL from a real
reset-to-LCD seed, then native handler installation, unmasking, both stores,
RAM clear and POP. Its manual entry is not a boot.

**CONFIRMED — NATIVE RUN WITH HLE:** independent original-reset continuation014
passes five separate setup boundaries, including original RAM clear and POP.
No observer errors occur. E2 and command/sample also finish naturally before
the next strict hardware write. See [the original-reset context](native-contexts.md#original-reset-observation-014).
This component supplies no task/IRQ/transfer behavior and establishes no M3/Home.
Full regressions remain postponed by the user.
