# General mailbox availability

The transport accepts ordinary callers, tasks, stacks, instruction sites and
opaque packets. It no longer admits transmissions by matching the first
resource callback, selector enqueue stack or a catalog of packet prefixes.
This implements the user's availability policy; it does not emulate DSP
applications or supply native task/queue/message results.

## Bus contract and virtual policy

The supported image remains the external 16 MiB binary with SHA256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The endpoint requires that identity and its model-owned Board/transaction.

| Address | Implemented operation |
| --- | --- |
| `0x06003804 + 4*n`, `0 <= n < 127` | Opaque uint16 bank storage and idempotent readback. Virtual reset words are zero. Unwritten tails retain their previous bank values. |
| `0x06003800` | TX header: upper byte is a word count in `1..127`; lower byte is the native wire sequence. |
| `0x06004000` | `0x0100 | count` publishes the selected bank prefix, with `1 <= count <= header_words`. Outside a selected RX service, reads expose virtual incoming-empty zero. |
| `0x06004008` | Full uint16 stored demand word. With mailbox policy enabled, bit0 clear requests a causal TX-ready indication. Bit0 set only stores configuration. |

All accesses are halfwords at the named slots. Widths, fragmented or foreign
leases, unfinished assists, malformed stored state, unsupported control
operations and reads of an absent incoming header remain diagnostic. They do
not fall through to permissive aperture storage. Only an actually active
initializer/RMW owner reserves the demand register; an old call-site match
does not reserve it.

The bank survives publication and supports split, sparse and repeated writes.
Publication snapshots are immutable scalar diagnostics. Their absolute
identities and ready generations continue beyond the 32-record trace window;
the guest's eight-bit wire sequence may wrap. Trace retention is not device
capacity or an admission limit. Receipt integrity follows stored transactions,
independently of subsequent changes to guest registers.

Demand is a virtual capacity event, including an empty native drain. It needs
a later positive board epoch and an armed native clock domain. Repeated
unselected demands coalesce; a demand during the selected service retains one
later fence. Source0 still owns actual IRQ selection, frame/handler admission,
acknowledgement and final native poll. The host does not call the IRQ handler
or write the software queue. Masking and FIQ state retain their existing
architectural semantics.

## Known receive policy

Transport acceptance never means successful job completion. The independent
receive policy recognizes one complete `027C/FF06` command within a correctly
bounded command stream and retains at most two request proofs. It supplies
the previously established virtual two-word `02A8/0006` reply. Unknown jobs,
including `013A`, receive no invented reply. Original allocation, parser,
callback registration and application handling execute as guest instructions.

RX reads require the actual selected Source0 receive event, rather than a
caller PC or task. Either payload order and repeated reads are allowed. A
real CONTROL acknowledgement may discard an unread reply; the native IRQ's
final poll independently retires it. A due but unselected RX event does not
steal ordinary TX bank accesses. Reply wire sequence is derived from its
request header, without forcing a guest global sequence byte.

## State and evidence

Current coordinated identities are
`ot756-general-mailbox-transport-v4` and
`ot756-general-mailbox-source0-status-frame-v6`. All six added transport fields
are explicit in new archives. Mixed identities and missing fields reject.
Older already-supported identities migrate only fully retired transport and
Source0 owners. Migration replays archived immutable publications into a new
127-word bank and derives the two known request proofs. It never resumes an
old active transaction, arms a response, reads expired producer RAM or changes
CPU/guest memory. The replacement-only migration marker cannot be serialized.

**CONFIRMED — controlled routine/unit fixtures:** general bank bounds,
ordinary contexts, chunked/stale-tail readback, sequence wrap, absolute
publication journals, atomic unsafe-operation rejection and state round trips.
These fixtures are separate from boot acceptance.

**CONFIRMED — native saved continuation081:** the exact075p2 archive normally
loads with CPU/work/NOR identity preserved. The transfer that stopped080 now
publishes nine words/three commands, starting `013A`. Original execution then
reaches Source0 final poll `0x00016BEE`, LR `0x03B76B43`, SP `0x0003C2E8`,
CPSR `0x60000033`, at38183Q/12690506 instruction entries. Result **FAIL1**:
the older timer check requires the selected expired node to remain retired.
The run has no finalization errors and a stable code/test fingerprint
`a78865d98291ed8a96ba1b440a2a14673c76be5c6121fecb69fedd28e46cb8de`.
Its manifest, bounded trace and capture are under ignored model artifacts
`native-general-mailbox-resume-081/`. This is a continuation of the reset
lineage, not a new cold-reset acceptance run.

**UNKNOWN:** DSP job execution, further reply semantics, No-SIM/Home rendering
and SIM insertion. The LCD remains the original logo. M4 remains partial.
Full regression remains deferred at the user's request; selected validation
is recorded with the completed batch, without promoting old skipped coverage.

Later081's timer-node restriction and083's callback-LR restriction are repaired
as described in [Source0 availability](source0-mailbox-availability.md). Normal
085 loads084p20 and reaches42992Q/13273378 instruction entries/748 IRQs with
no new Trap, no finalization errors and stable fingerprint
`7b45b4da803a900b60782c3cb38b675c71616cc360f9e2a4fcd24d7486ffe34f`.
Its result is **BUDGET_EXHAUSTED2**, with the original logo unchanged.
Checkpoint085p4 has archive SHA256
`11e8956e306435ff245baa30081391ff148da911cb092728babadeddbf1b1b79`
and sidecar SHA256
`a8bc12629be0afd7497e155a21682ebbf935c01860e8b74b1d2124b260e509e0`.

The longer086 continuation reaches58817Q/15235176 instruction entries/1242
IRQs before **FAIL1** in the previously unchanged queued25 validator. Its last
acknowledged generation34 has aged out of Source0's32 mixed-service records;
the newly selected, unserved due generation35 legitimately advanced the
Source0 generation. The old check still expects that field to equal34.
This is a timer ownership/history problem, separately from transport admission.
No-SIM and SIM insertion remain unobserved.

## Reproduce saved investigation

The reviewed local runner and checkpoints are ignored investigation outputs,
not packaged emulator dependencies. From the repository, continue the known
current archive into a new output directory:

```powershell
$env:OT756_FIRMWARE='C:\firmware\OT756\TH4_010_KT18EK00_355178001642896_TH42V-3EALRU1_full.bin'
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/external-port-available-2026-10-21/run_external_link_notice_all.py resume $env:OT756_FIRMWARE --archive artifacts/devices/alcatel-ot756/native-general-mailbox-resume-085/progress-0004.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-general-mailbox-resume-085/progress-0004.json --output artifacts/devices/alcatel-ot756/my-mailbox-continuation --max-quanta 2000 --progress-every 500 --lcd-capture
```

The runner checks image/profile/state lineage and records CPU/work equality,
storage identity, result, traces and captures. Reusing an existing output
directory rejects. A budget result remains separate from any later milestone.
Cold-reset launch instructions remain in [the device guide](README.md).
Durable native settings and independent NOR-only cold-restart verification
remain M7 work; loading a checkpoint is not persistence acceptance.

## Validation closure

The completed migration has517 distinct passing check identities across26
modules, with no unresolved selected failure or skip. This is a union of
overlapping focused runs at their recorded source identities, rather than a
single final-tree run. All30 intermediate failure events remain in their
original reports. Full repository regression is **DEFERRED**, including all
other-device firmware coverage.

Key closed selections are recorded below; the immutable
[audit](../../../artifacts/devices/alcatel-ot756/hle-investigation/generic-dsp-tx-2026-10-21/validation-audit-023-036-r2.json)
contains all20 exact command arrays, test/source hashes, per-module coverage
and deduplication. Its SHA256 is
`c4236dd9ae067394ccfab379a7ebbd1c786ae8d7917d2a4f4e04410aa7a82cf3`.

| Selection under `artifacts/shared/ot756-port/` | Result |
| --- | --- |
| `mailbox-availability-028` | 58 passed: general TX and original copy/readback/archive fragments |
| `general-mailbox-state-focused-20261021-026-r2` | 81 passed: strict schemas, exact compatibility and state preservation |
| `mailbox-rx-migration-focused-20261021-032` | 100 passed: RX plus native second/third/prefix/enqueue routes |
| `mailbox-availability-033` | 28 passed: native parameter/gain transfers, including beyond the old journal limit |
| `general-mailbox-control-focused-20261021-034-r2` | 107 passed: demand storage and retained active initializer contracts |
| `mailbox-availability-035` | 73 passed: counter tails, node reuse, native IRQ and deadline cases |
| `mailbox-final-txready-source0-rx-focused-20261021-036` | 78 passed/8 failed; the eight late archive expectations required the genuinely pending RX event |
| `mailbox-final-failed-20261021-036-r2` | Only those eight failed identities rerun: 8 passed |
| `mailbox-rx-tail-lifetime-focused-20261021-r1` | 3 passed: opaque callback LR and active/retired RX receipt lifetime |

Concurrent shared-device work and fixture edits changed some global
fingerprints. Original `tree_unchanged=false` flags remain unchanged; scoped
hash notes identify stable selected files. The audit's final five model-source
hashes are a snapshot, not a claim that every earlier case ran on that final
tree. Source0 and transport fields have no native GUI, SIM or DSP-job success
inferred from these fixtures.
