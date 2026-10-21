# Native sparse channel configuration

The component `ChannelConfig` implements policy
`ot756-native-bc88-sparse-stored-config-v1`: one original initializer's ordered
halfword configuration operations. The block's physical purpose, signals,
transfer behavior and IRQ protocol remain **UNKNOWN**. No audio, SIM, radio or
successful peripheral service follows from these register addresses.

Evidence uses the supported 16 MiB external image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The raw file has no container offset. The following intervals are half-open;
their original-image backing is read only and persists for the supported session.
These translations do not establish a global decompiler-address alias.

| Raw file interval | C/decompiler anchor | Runtime interval/state |
| --- | --- | --- |
| `[0xB2BC36, 0xB2BD20)` | Helpers and initializer around `sub_30B2BC88` | `[0x03B2BC36, 0x03B2BD20)`, Thumb instructions |
| `[0xB2BD20, 0xB2BD2C)` | `sub_30B2BD20` wrapper | `[0x03B2BD20, 0x03B2BD2C)`, Thumb instructions |
| `[0xB2BFAC, 0xB2BFB0)` | Pin-base literal | `[0x03B2BFAC, 0x03B2BFB0)`, data |
| `[0xB2BFC8, 0xB2BFE8)` | Register, mask and RAM literals | `[0x03B2BFC8, 0x03B2BFE8)`, data |
| `[0xB48D88, 0xB48D98)` | Platform call and continuation | `[0x03B48D88, 0x03B48D98)`, Thumb instructions |

## Observed instructions and modeled backing

**CONFIRMED — BINARY:** `0x03B2BC88` requests native clock selector9, then
performs the following operations. Every listed bus access is `LDRH`/`STRH`.
The table describes algebra on configuration, not a status or ready predicate.

| Order | Register | Read/store PC suffixes within `0x03B2xxxx` | Native operation |
| --- | --- | --- | --- |
| 0 | `0x060068C0` | `BC78` / `BC82` | `old & 0xFF00` |
| 1 | `0x060068D0` | `BC64` / `BC70` | `(old & 0xFFF8) \| 2` |
| 2 | `0x060068D0` | `BCAE` / `BCB8` | `(old & 0xFFF7) + 8` |
| 3 | `0x060068C4` | `BC4C` / `BC56` | `old & 0xFFFC` |
| 4 | `0x060068C4` | `BCC0` / `BCC8` | `old & 0xFFFB` |
| 5 | `0x060068C0` | `BC38` / `BC3E` | `old & 0xFEFF` |
| 6 | `0x060080C4` | `BCD2` / `BCDE` | Skip the store if `(old & 7) == 4`; otherwise store7 |
| 7 | `0x0600E808` | `BCE2` / `BCEC` | `(old & 0xFFC7) + 8` |
| 8 | `0x0600E800` | `BCEE` / `BCF4` | `old & 0xDFFF` |

**CONFIRMED — NATIVE_RUN:** original reset continuation012 reached the first
read at PC `0x03B2BC78`, volatile LR `0x03B2BCA7`, SP `0x2A34`,
CPSR `0x40000033`. Requested clocks were `0xA00` and the native interrupt
gate depth was0. That run stopped on the unsupported read; it does not validate
execution of the remaining configuration sequence.

The five independently owned registers start at0 by **virtual policy**.
Physical reset values are **UNKNOWN**. This baseline produces C0=0, C4=0,
D0=10, pin=7 and E808=8 after their original stores. Only these sparse addresses
belong to the initializer. The later scoped C8/CC parameter pair is described
below; other neighboring traffic remains strict.

E800 has one backing: the [external-port component](external-port.md).
The later initializer may consume that backing only in the existing nonactive
`reset` state with value0, or `unavailable` state with value `0x80` and a prior
native probe. Its bit13-clear operation preserves either value. The earlier
`configured` state still owns a live probe frame and is rejected. No shadow
register, manufactured probe, new status bit or completion event is introduced.

## Ownership, native continuation and state

Each transaction checks the actual image identity, original helper/initializer,
wrapper, platform caller and literal bytes, Thumb SVC, requested clock9,
gate depth0, original PC/LR/base/source registers and the exact RMW result.
The aligned ordinary-RAM frame `[SP, SP+0x10)` must retain the saved returns
`[SP+4]=0x03B2BD27` and `[SP+0xC]=0x03B48D91`. Copied executable backing
and MMIO cannot own that frame. A read captures its old value and stack lease;
only the corresponding original store can commit it. Repeated, reordered,
foreign-width or unowned transactions fail diagnostically.

The last owned store retires the configuration lease. Native instructions then
release clock9, inspect resource `0x180A`, update their RAM, return0 from the
initializer and proceed through `0x03B2BD20` to native object registration.
Those RAM values, returns, handles and later callbacks are not supplied by this
component. In particular, `0x03B2BC18` still calls the original registration
path; no subsequent serial channel is enabled by this implementation.

Save/load includes the five backing halfwords, ordered step, pending old-value
pair and active frame, or the retired stack extent. Active restoration validates
the original live frame, image/code, requested clock and shared-port state.
After retirement it validates bounded recorded metadata without rereading the
expired frame. The host-only immutable-image cache is rebuilt; the component,
shared E800 owner and policy identity are checked before replacement acceptance.
Reset constructs a fresh configuration sequence. Physical timing, waveform,
interrupt cause and acknowledgement behavior remain unsupported.

Diagnostic summaries project the active frame as `frame_hex`; saved state
retains the actual byte string. A review found that the earlier raw-byte
summary could prevent the CLI from writing JSON when a work budget ended
between the original load and store. Whole-machine JSON serialization is now
checked at all nine pending-RMW phases. This report-format repair changes no
guest state or saved-state schema.

**CONFIRMED — NATIVE RUN WITH HLE:** original-reset continuation013 passes
the ordered stores, native resource lookup/read and RAM clears, initializer
return, original handle2 publication and wrapper return. Its eight separate
passive events have no observer errors. Resource180A points to original NOR
`0x02FFDB39` containing byteFF; the original byte load and clock-bit branch
execute. Handle2 is published at `0x031639A0`; descriptor `0x03168324`
contains the original callbacks `0x03B2BC11/0x03B2BC09`. The host supplies none
of these values. See [the run context and next strict stop](native-contexts.md#original-reset-observation-013).

The controlled initializer fixture additionally executes original code after
manual entry atBD20 using a real reset-to-LCD seed, saves after the original
first LDRH, and independently resumes the original and restored machines toBD26.
This fixture stops before object registration and is not a reset-to-boot pass.
After a test-only helper repair, all112 channel cases pass; all259 selected
external-port/machine/lifecycle/board/signal cases pass on identical production
code. The initial failed batch, exact commands, fingerprints, test counts and
coverage limits are recorded in [status](status.md#sparse-channel-configuration-checkpoint).
Full repository regressions remain postponed by the user.

## Later native CC/C8 parameter pair

**CONFIRMED — binary/native067/passive068:** the available startup path later
calls `B27DBE -> B2BD40`. At B2BD44 it reads halfword060068CC, then discards
that old value with MOV0/AND. Original B27E10..18 supplies arguments1,1,0,0;
the firmware stores CC=0 at B2BD54. It then reads060068C8 at B2BD5A, replaces
bit13 and the top two bits, and stores at B2BD6C. Under these native inputs
the operation is `(old & 0x1FFF) | 0x6000`. No returned status, sample, data,
readiness, completion or IRQ is inferred from these instructions.

Passive068 normally restores067/progress0001 and preserves the unsupported
read as whole-run FAIL1. Its reportSHA-256 is
`a3e92f562836dc5174b4ceafb6e7f2931ec89eb027a613326f596cea1669d6b8`:
errors[], unchanged CPU/work/sampled RAM, and unchanged source archive/sidecar.
It captures task1007/TCB1F7C, SP0314C118, gate0 and requested clocks0A00.
The initialized sparse words are S0=4, S+C=B27E1D, S+24=B27F39 and the
absolute stack-end trampoline B80EF3. The nine-step initializer has already
retired, retaining its original five values and expired frame metadata.

The stateless `channel_parameters` endpoint separately stores optional CC/C8
halfwords in the existing Board configuration. Missing backing has virtual
reset0 only in the exact scoped native read; physical reset values remain
UNKNOWN. Valid stored prefixes are empty, CC=0, or CC=0/C8=6000. Existing
archives without either key remain valid. No component field, profile option,
identity key or initializer snapshot is added or rewritten.

Each access proves the original helper/caller/profile bytes, exact current
task1007/entry/TCB, aligned bounded stack and its four initialized ownership
words, requested clock9 and gate0. The write must use the original source and
mask registers; the C8 store also rechecks the consumed old backing. Original
register calculations, stores, helper return1 and caller continuation execute
in firmware. The endpoint never reopens the retired initializer frame or reads
saved opaque registers. Other callers, C8-clear helper B2BD72 and the separate
B000 family remain unsupported.

The19 new controlled checks execute the original already-active B27DBE branch
and complete B2BD40 at two task-stack depths, stopping before unrelated packet
construction. They cover four pre/post load/store archive boundaries, eight
atomic guard failures, three invalid saved prefixes, old-value mutation and
opaque/retired-frame nonreads. Outer task/mode prerequisites are declared
fixture inputs, and the accepted initializer protocols are retained from the
existing fixtures. All19 pass in focused010 together with42 strict polling
optimization checks and27 risk-selected IRQ, clock and initializer checks:
**88PASS/0FAIL/0ERROR/0SKIP**,93.70console/94.6193125host seconds. The unchanged
executable/test fingerprint is
`f6a0c87447695d1065b572c7bf0373cac2d6e7de7f3d5d627488e7ff1bc6a7b6`.
Exact command, counts and artifact hashes are recorded in
`artifacts/shared/ot756-port/channel-and-frame-poll-focused-20261021-010.json`.

**CONFIRMED — native069:** normal067p1 restoration executes all four accesses
and retains CC=0/C8=6000. The old initializer record is unchanged. Whole result
is **FAIL1**,37763Q/12622018 entries, at the next native packet enqueue's
stored4008 guard, PC03B725EE/LR03B725E1/SP0314C0E0/CPSR40000033. This is
separate mailbox ownership, not a failure of the parameter stores. The new
bounded polling optimization is enabled; actual entry counts are not comparable
to an unoptimized run as completed work. There are144 completed native NOR
operations, none pending, and no new LCD pixels or finalization errors.
Neither these fixtures nor069 establish No-SIM, Home, SIM insertion or physical
channel behavior. Full regression remains deferred.
