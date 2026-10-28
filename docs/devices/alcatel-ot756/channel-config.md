# Native sparse channel configuration

The component `ChannelConfig` implements policy
`ot756-native-bc88-sparse-stored-config-v1`: one original initializer's ordered
halfword configuration operations. The block's physical purpose, signals,
transfer behavior and IRQ protocol remain **UNKNOWN**. No audio, SIM, radio or
successful peripheral service follows from these register addresses.

## Current general halfword storage

The five known parameter registers `060068C0`, `060068C4`, `060068C8`,
`060068CC` and `060068D0` now provide typed uint16 storage independently of
application caller, task, SP, original helper, source/mask registers, CPU mode,
clock or gate depth. See [HLE availability](hle-availability.md). The supported
image, known address and halfword width, component/backing ownership and pending
or foreign device-transaction fences remain required. No neighboring aperture,
status, channel identity, completion, waveform or IRQ is supplied.

Optional current values live in `Board.configuration`. Missing CC/C8 read
virtual reset0. Missing C0/C4/D0 read the initializer's current snapshot:0 at
reset, or the value left by an accepted native store. Reads add no fields or
keys; writes store exactly their uint16 value. Any independent subset of these
keys is valid; there is no application-specific prefix, bit mask or hidden
read/modify/write lease. Boolean, negative and wider values remain invalid.
The completed initializer snapshot remains historical and is not rewritten by
later generic accesses.

An actual active `ChannelConfig` owner or pending pair reserves C0/C4/D0.
The recognized first initializer read at BC78 with LR BCA7 selects that original
protocol before generic admission; other callers of the same leaf use storage.
Its existing image/frame/RMW proof still runs, and a failed owned guard never
falls through to generic storage. Ordinary pre-receipt accesses do not advance
its step or manufacture completion. CC/C8 do not overlap this initializer lease.

The existing initializer snapshot grammar starts from virtual reset0. A generic
pre-initialization store is retained and can be read or archived normally; if
it differs from that snapshot, the recognized initializer entry rejects before
creating an owner. This is an explicit unsupported **virtual model state**, not
a claim that a physical device cannot initialize from another stored value.
Matching shadows are allowed. Only an accepted native initializer store removes
its matching optional shadow, so a stale pre-init value cannot hide the newly
stored snapshot. Active restoration checks this shared ownership; field shapes
remain unchanged and no load-time repair or seed is introduced.

The two existing parameter/leaf fixture modules migrate retired caller/mask
negatives into explicit storage positives and retain original instruction,
replacement-archive, width and transaction coverage. Sixteen new cases cover
pre-init normal contexts without guest task/frame reads, arbitrary values,
returned replacement, actual owner exclusion, all three divergent pre-init
conflicts and accepted-store shadow retirement. Focused selection
`channel-storage-general-focused-20261021-021` closed **180PASS/1FAIL/0ERROR/0SKIP**
(35 parameter, 35 late-leaf and111 initializer cases),135.32 console /
137.872215 host seconds. Its tree is unchanged at fingerprint
`d9a6f936cb08dbb957ca7f946891e474c8d168626d0b0bb43b6077e2fcf45776`.
The sole failure was an old fixture expectation: switching to IRQ mode
selects its different banked LR, so it is an ordinary caller rather than the
recognized initializer pair. The fixture now positively checks passive storage
and unchanged state. Only that failed case is rerun in
`channel-storage-irq-bank-recheck-20261021-022`: **1PASS/0FAIL/0ERROR/0SKIP**,
0.86 console/1.5712079 host seconds, stable tree. Production behavior is
unchanged by the fixture repair. Both reports retain their separate scopes.

## Post-initializer PIN storage and normal shutdown

The known PIN halfword `060080C4` joins current general storage only when the
nine-step initializer has retired (`step == 9`) with no live owner or pending
read/store. Its historical initializer value remains 7; an optional later value
lives separately in `Board.configuration`. Missing current backing reads 7.
Pre-initialization PIN accesses remain exclusive to `ChannelConfig`, and a
pre-initialization current-value overlay rejects even when it is a valid uint16.
The five parameter registers above retain their existing pre-init behavior.

Original normal shutdown `B39D7C → B27850` reads PIN with `LDRH` at `B27888`.
It skips the store when the low three bits equal 4; otherwise `STRH` at `B27894`
stores 3. The earlier neighboring D0 operation clears mask `0x0008` (10 → 2)
through its existing general storage path. Native 296 drained the storage queue,
completed the original flush and then exposed the former initialization-only
PIN rejection. Native 300 resumes its healthy pre-error checkpoint, executes
that actual register path and completes normal prepare/poll/off. See
[normal shutdown and host retention](runtime-errors-and-power.md#original-normal-shutdown-completion-2026-10-26).

The extension keeps supported-image, exact address/type/halfword width,
component/backing ownership, full retired-initializer validation and transaction
fences. It does not reread an expired caller frame or restrict otherwise legal
post-init callers by PC. The initializer receipt and saved field shapes remain
unchanged; there is no new policy/schema field, IRQ, completion or pin signal.
Its physical purpose remains unknown.

Focused 127 preserves 246 passes and four new fixture failures caused by an
incorrect expectation that the pre-return read journal contained the returned
value. A forwarding observation independently checks the actual uint16 returns;
the journal retains its intended `None` entries and actual write ordering.
All four affected cases pass in 127-r2. Across the overlapping selections, all
250 distinct checks pass: 17 new native-tail/archive/phase/width/transaction
cases and 233 retained channel/power cases. No full regression was run.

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
coverage limits are recorded in [historical status](status-history.md#sparse-channel-configuration-checkpoint).
Full repository regressions remain postponed by the user.

## Later native CC/C8 parameter pair

The caller restrictions below are historical; current general storage is
described above.

The following native observations and earlier results are retained. Their
caller, prefix and consumed-operand admission restrictions are superseded by
the general storage contract above.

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

## Later native C0/C4/D0 helper readback

The caller restrictions below are historical; current general storage is
described above.

The original instruction observations and prior validation remain historical
evidence. Their fixed task/BL/clock/bit-preservation admission restrictions no
longer authorize ordinary stored halfword accesses.

**CONFIRMED — native071/passive072:** after the fourth native mailbox TX,
the original factory-parameter caller `B27BC0` loads byte10h and calls
`B2BC76`. Native071 stops at the previously unsupported halfword read
060068C0, PC03B2BC78/LR03B27BC7/SP0314C180/CPSRA0000033. Passive072 normally
restores071/progress0001 and preserves that diagnostic trap. It confirms
current task1007/TCB1F7C, gate0, requested clocks0A00 and the native parameter
R0=10h. The completed initializer still records C0=0/C4=0/D0=000A; no separate
current values for these addresses have yet been stored.

The read-only report is
`artifacts/devices/alcatel-ot756/native-late-channel-probe-072/native-late-channel-probe.json`,
SHA-256 `aa86cbb2b438137fd4ab9a9e68c1d97aa4f5597554a3f33d70831cbced1dd960`.
It records errors[], unchanged CPU/work/sampled RAM and restored observation
method. Its ordinary input archive SHA-256 is
`eaee4db651f8f978e922e5b68f7ff9ab2420af05fa6e4ac30f929b677ffa28a8`.
This observation establishes the caller and input, not a successful later store.

**CONFIRMED — BINARY:** the following original leafs perform configuration
RMW operations and return1 themselves. All bus accesses are halfwords; the
native arithmetic, RAM flag stores and returns execute without replacement.

| Register | Helper entry | Read/store PC suffixes within `0x03B2xxxx` | Native operation |
| --- | --- | --- | --- |
| 060068C0 | BC36 | BC38 / BC3E | `old & 0xFEFF` |
| 060068C4 | BC4A | BC4C / BC56 | `(old & 0xFFFC) \| low2` |
| 060068D0 | BC60 | BC64 / BC70 | `(old & 0xFFF8) \| (argument & 7)` |
| 060068C0 | BC76 | BC78 / BC82 | `(old & 0xFF00) \| byte` |
| 060068C0 | BDE2 | BDE4 / BDEE | `(old & 0xFEFF) + 0x100` |

The late path in `channel_parameters` retains optional current halfwords in
Board configuration. A missing key reads the typed completed initializer
snapshot; a read adds no key and a store updates only the separate current
backing. The original nine-step record remains immutable. There is no new
component field, profile option, policy identity, load-time seed or migration;
older archives without these optional keys retain their previous behavior.
Saved values must preserve the bits these helpers cannot change.

Admission proves the supported image, original helper intervals
`[0x03B2BC36, 0x03B2BC88)` and `[0x03B2BDE2, 0x03B2BDF8)`, literals,
task profile/entry and an original upper-image Thumb BL targeting that exact
leaf. The current task must be the declared1007/TCB1F7C with an aligned,
readable/writable owned stack and its absolute end trampoline. Thumb SVC,
clock9, gate0, no foreign transaction, the original halfword effective address
and source/mask operands are required. A store rechecks the consumed bits of
the current backing. The proof reads neither the expired initializer frame,
opaque caller registers nor factory-resource payload. Other PCs, widths,
status accesses and tasks remain strict; no waveform, ready bit, transfer,
response, elapsed time or IRQ follows from this storage policy.

The new35 controlled checks cover the actual byte-load/BL/helper fragment,
the five-leaf family across two stack depths, four returned-replacement archive
boundaries, consumed-backing mutation, guard failures, invalid saved values
and sparse/retired-frame nonreads. Their prerequisites and scalar inputs are
declared fixture data. Focused013 passes all35 new and19 retained CC/C8 cases:
**54PASS/0FAIL/0ERROR/0SKIP**,49.26console/50.1521718host seconds. The executable
and test tree is unchanged across that run, with fingerprint
`e4c955758f150832010b0679c3136b9d92301b24ce55f1aaef0df9310adba431`.
The exact command and artifact hashes are retained in
`artifacts/shared/ot756-port/channel-native-rmw-focused-20261021-013.json`.
**CONFIRMED — native073:** normal071p1 restoration executes the original C0
read/mask/store and proceeds to its gain-shadow producer. The current C0 value
is native byte10hex, while the completed initializer snapshot remains unchanged.
The following035E/0300/00D0 trigger is accepted; whole **FAIL1** at37959Q is
a separate mailbox queue-growth check, PC00010EA6/LR03B7EB09/SP0314C140.
No new LCD samples or finalization errors occur. The other four helpers remain
controlled-fragment coverage; no native C4/D0 use is claimed by073. No-SIM,
Home and physical channel behavior remain unverified; full regression remains deferred.
