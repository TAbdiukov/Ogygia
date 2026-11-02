# Discarded SIM status during native retry initialization

The first retry-initialization read at0817EE4C is **CONFIRMED in a clean
source launch** after the approved first virtual shutdown and its native
cleanup. The scalar is discarded by the native instruction before any use.
It supplies no repeated20/40, ATR, card response, timeout, completion or IRQ.
Optional bounded repetition remains **off by default** and is selected by the
separately approved retry policy. Its fixture tests are separate from that
first-read acceptance.

## Native scalar and read-strobe scope

**CONFIRMED raw instructions:** helper0817EDE0 writes IRQEN0122 atEE4A,
loads the whole H16 SIM_STS atEE4C, then unconditionally replaces R0 using
`ADDS R0,R5,0` atEE4E. At the EE50 pre-instruction gate, R0 is the known
native pointer67B7C and N/Z/C/V are0. Every status scalar is dead, with no
intervening store or branch. This is the same native instruction identity as
the [first initialization's second read](opaque-sim-second-status-evidence.md),
but it is a distinct initialization ledger and a distinct read observation.

The primary table marks SIM_STS bits10..2 read-to-clear and bits1..0 read-only;
its reset row is unspecified. The scalar proof establishes no physical full
word or physical reset/clear result. The new observer records a genuine read
strobe only after the native ADDS has actually discarded the scalar. All
modeled/physical status-known masks remain0; unknown mask remainsFFFF.
It does not reinstate the earlier inactive subset0122, infer another virtual
event, or reset any first-epoch input/cleanup counters.

## Separate passive ledger and immutable first completion

The read requires the new native passive configuration ledger, already at
`irq-mask-retained` with local counts:

| Actual configuration output | Local count |
| --- | --- |
| RETRY0101 writes atEE1C/EE26 |2 |
| CONF0043 write atEE3C |1 |
| COUNT1 flush atEE3E |1 |
| TIDE encoded1 write at1A9B94 |1 |
| IRQEN0122 write atEE4A |1 |
| New status strobes |0 before this guard |

The global owner retains cumulative evidence: RETRY reads4/writes4, CONF43
reads2/writes4, FIFO flush4, TIDE reads2/writes2, controller writes3. Earlier
handshake/timeout/initial-IRQ counts remain historical1, rather than being
reset or reused as the new ledger. FIFO occupancy and full CONT/status remain
unknown. These are known MCU-authored configuration values; no digital timer,
protocol transaction or card result is implied.

The separate first-shutdown snapshot must be retired after genuine cleanup,
with native result3 verified, one cleanup flush, two native cleanup RAM stores,
both actual origin observations and exactly one virtual40 event/input. Its
frame must relate to the current retry helper's frame as SP-18h. That prior
snapshot remains byte-for-byte identical throughout the new scalar window.
No first virtual owner is restarted and no prior proof object is rewound.

**Native context:** current SIM TASK has entry0816C711 and stack24060+800.
The derived helper frame is SP246D4, with saved returns at+C/+4C/+7C:
0817F239/080F6EE1/080F6B1D. The raw TIDE helper discards R1's low nibble, so
the prepared EE4C view is R0=122,R1=0,R2=80140020,R3=1,R4=80140000,
R5=67B7C,R6=1,R7=67D2C,LR0817EE47. The clean launch confirmed these
guards at the actual read and reached the next full CONT read at0817EE62.

## Constructor interface and metadata-only commit

```python
guard = OpaqueSIMRetryStatusRead(external_image,
    memory_read=diagnostic_memory_read,
    registers=cpu.reg,
    sim_snapshot=board.sim_startup.snapshot,
    retry_snapshot=board.sim_startup.retry_configuration_snapshot,
    shutdown_snapshot=virtual_sim_deactivation.snapshot,
    record_strobe=board.sim_startup.record_retry_status_read_strobe,
    enabled=False)
```

The guard validates the complete external image, live code/literals, exact
caller/TASK/registers, current passive ledger and retired prior shutdown.
It captures caller bytes through a named diagnostic ordinary-memory reader;
existing persistent unknown-byte guards remain owned separately and are
neither learned nor released by comparison.

One opaque representative0 is admitted only at the exact read. Instruction
callbacks then verify the scalar before ADDS and the known register/flags
after it. No metadata observer is called before the EE50 gate. At that gate,
`record_strobe(pc=0817EE4C)` must change only global clear-strobe epoch2→3
(last PC alreadyEE4C), local `status_read_strobes`0→1 and ledger phase to
`status-strobe-recorded`. The entire owner/ledger/prior-shutdown delta is
checked. Unknown masks, native frame, controller writes and all other history
must remain identical. Unexpected Board/global writes and other device reads
are rejected before another owner can mutate state. Repeat or generic status
reads remain unsupported with the ordinary one-use configuration.

## Clean source acceptance

The external ALNL1 package (composed SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`)
ran from reset with the approved first no-response/shutdown policies and no
live source upgrades. It stopped at the unsupported full CONT read at
0817EE62, CPU86,276,372/device97,801,454, after126,913 native NOR halfword
programs. At that boundary this guard had admitted and completed exactly one
discard, global clear-strobe epoch was3, the passive retry ledger was at
`status-strobe-recorded` with one local strobe, and all physical/modeled
status-known masks remained0. The first shutdown remained retired with one
virtual40 input/event and verified native cleanup. The one authentic startup
frame and zero native UI key callbacks do not establish Home or input support.

The immutable external checkpoint is
`%LOCALAPPDATA%/w5200emu/ot208/runs/cold-unlocked-sim-retry-boundary-20261102/second-activation-checkpoint`.
Its SHA256 records are:

| File | SHA256 |
| --- | --- |
| diagnostic.json |9197a3a3dd80cc3aa27fa4e1994acca84b32c782bf1b0be267b247efc935ce1f |
| low-ram.bin |2f7879add32f4dcf11f7da547bd8dd36897a268e525a9e9b3a2b48605df1e763 |
| sram.bin |fc6416f153827dc977367f1858f24c9ccf12876e6844d3420d1cffe3b890a1e7 |
| trace.jsonl |1ce9f35dde257487ced77fc88ca4445c2d4849ea47dd4a566d27f014c920ff4c |

## Prepared bounded repetition, not runtime acceptance

`configure_repeated_reads(enabled=False)` leaves first-only behavior intact.
Selecting it explicitly with `enabled=True` prepares at most three ordered
retry-initialization observations, identified1..3 by the separate passive
ledger. It neither enables that ledger nor creates the essential CONT readback
or subsequent no-response/shutdown events. The separately approved bounded
virtual SIM policy selects those events explicitly; this status-discard guard
itself supplies none of them.

The prepared observations require cumulative owner totals, rather than reset
first-attempt fixtures:

| Ledger epoch | CONT writes before read | RETRY value; reads/writes; last writer | CONF value/writes | FIFO flushes | TIDE reads/writes | Prior clear-strobe epoch | R3 |
| --- | --- | --- | --- | --- | --- | --- | --- |
|1 |3 |0101;4/4;EE26 |43/4 |4 |2/2 |2 |1 |
|2 |6 |0000;6/6;EE36 |40/5 |7 |3/3 |3 |0 |
|3 |9 |0000;8/8;EE36 |00/6 |9 |4/4 |4 |0 |

The passive ledger contributes cumulative local RETRY writes2/4/6, CONF
writes1/2/3, FIFO writes1/3/4, TIDE/IRQ writes1/2/3 and prior strobes0/1/2.
Only the actual read/clobber gate increments the last field. Missing, old,
skipped, noninteger or fourth IDs are rejected. Each completed record is
archived independently; exported snapshots cannot mutate prior records.
Lifetime admitted/completed totals are never reset when a new observation
begins. The immutable first shutdown remains provenance throughout.

**Disproved ACK-mode hypothesis:** the first implementation predicted CONF
43/43/03 and RETRY0101 for all three remaining requests. The native second
outer worker instead clears byte67CFB to0. The fresh source run reached the
actual EE30 write with CPU88,155,260 and exposed the missing passive branch.
Raw EDE0 loads67CFB atEE02 and branches on equality with1. With0, the helper
takes EE2A instead ofEE14: epoch2 writes0100 atEE30, then0000 atEE36;
epoch3 writes0000 at both sites. It also omits the ACK03 OR atEE12, giving
CONF40 for selector2 and CONF00 for selector4. The TIDE helper preserves R3,
so its resulting0 must remain0 at the status read and following activation.
The guard now requires native ACK-mode bytes1/0/0 and that exact cumulative
register history. This accepts CPU-authored parameter changes, not another
hardware result. Static branch proofs alone do not establish arrival at the
later read/clobber or a further visible frame.

Controlled continuation after that passive-model correction then confirmed
the actual epoch2 read/clobber and following ACT request. The separate
`gpio46-read-checkpoint` in the external bounded-retries run stops in another
native task at GPIO DIN80120120, CPU88,343,733/device99,868,815. The status
observer has two lifetime reads/discards, immutable completed IDs1/2, current
clear-strobe epoch4 and physical-known mask0. The retry ledger records the
actual second activation. This is continuation with pure-model upgrades
after EE30, not reset-to-runtime acceptance of the corrected full source.
Epoch3 status remains unobserved at this checkpoint.

**Disproved caller hypothesis:** saved return080F6EF9 was considered for a
second outer worker. Raw080F6EF8 is a branch back to the same call atF6EDC,
so the saved return remains080F6EE1. The guard explicitly rejectsF6EF9.

## Validation and limits

`tests/test_ot208_sim_retry_status.py` has104 configured passing cases. The
external-code proof executes all65,536 scalar values through the actual
LDRH/ADDS, with identical full registers/CPSR/PC and no guest stores. Separate
tests cover all16 initial NZCV classes at representative status words, showing
that ADDS establishes the same known flags.

Metadata tests verify deferred/exactly-once strobe commit, wrong callback
deltas, distinct cumulative/local counters, source/caller/TASK/register/type
guards, unchanged retired history, store-free preflight and ordinary unknown
state. A real-owner integration executes unchanged EE1C→EE50 through the
actual passive configuration owner: six ordered native configuration stores,
two retained-parameter reads, the status discard and actual owner callback.
It verifies global epoch3/local strobe1, unchanged unknown status and retired
first history. Prior first-epoch metadata and RAM are independently declared
fixtures; this is not a claim that the fixture booted the phone. Eleven
additional checks cover bounded repetition, immutable records, cumulative
counts, first-only defaults, exact ordering, legacy metadata migration and
the disproved caller. Ten further rejection cases prevent the old ACK mode,
configuration, RETRY value/writer or R3 from being replayed into epochs2/3.
Two external-code tests execute the actual cleared-ACK EDE0 throughEE50,
checking both RETRY stores, CONF40/00, subsequent COUNT/TIDE/IRQ stores,
R3=0 and unchanged ROM. They supply only isolated test register inputs, not
a reset-to-phone acceptance claim. Epoch2 has the controlled acceptance
above; epoch3 has no full-runtime acceptance at this checkpoint.
The2026-11-02 audit initially completed92 passes with the external image configured;
Unicorn emitted Windows access-violation handler diagnostics during native
execution, but pytest completed with exit0. This is recorded separately from
the clean-source firmware acceptance above.
After the ACK-mode correction, the complete file passed104 checks in9.92s
with the external image configured and no skips. One intermediate fixture
assertion failed because it compared RAM across the fixture's own native-mode
change; comparison now brackets each store-free guard observation instead.
Both external cleared-ACK instruction proofs passed in that intermediate run.
No C is compiled and no firmware/capture bytes are embedded. No staging or
commit is performed for this slice.
