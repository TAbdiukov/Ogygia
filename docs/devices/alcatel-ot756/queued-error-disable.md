# Native error-handler timer cancellation

The supported 16 MiB image is SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
This contract supports the original error handler's call of the existing
queued-timer programmer. It leaves the firmware's error decision intact.

**CONFIRMED — binary instructions:** `B5CC04` handles the flagged public log.
Its initialized error branch calls `B7E138` at `03B5CC5C`. Native instructions
remove the queue's entries, clear its head, mark it dirty and call the copied
programmer through `03B6B724`. The programmer clears dirty/cancel, stores its
disabled cache and executes halfword stores0/`8000` at `0001BD1E/20`.

| Backing | Raw file interval | Runtime interval | State/permissions |
| --- | --- | --- | --- |
| Original counter programmer | `[00FDB238,00FDB29C)` | `[0001BCDC,0001BD40)` | Thumb/code literals in `rwx` RAM after native relocation; invalidated by reset |
| Original cancel-all caller | `[00B7E138,00B7E17C)` | `[03B7E138,03B7E17C)` | Original Thumb code/literals in `rx` NOR ARRAY backing; command writes remain bus-owned |

These are individual byte-verified mappings, not a physical alias inferred
from decompiler addresses. C labels `30B7E138` and `30B5CC04` are navigation
anchors only.

The additional caller retains actual SP`0003C29C` and LR`03B7E175`, separately
from the ordinary Source1 programmer frame. Its live proof requires the owned
root Source1 handler, current TCB/R10, gate depth1, actual countdown zero and
the completed original IRQ log's event`10`/tag`AC20` ring receipt. The full
92-byte PUSH/return ancestry and relevant original caller, copied programmer,
logger and source code are checked again. An unknown or nested error-handler
caller still fails diagnostically. Ordinary nested programming retains its
separate existing contract.

The existing clean empty-list, width, value, transaction lease and reprogramming
checks remain. A pending due generation cannot be canceled through this route.
**Virtual policy:** the existing counter model commits its disabled backing
only after the second native STRH. It adds no IRQ, ACK, task call or guest RAM
write. The additive `error_return` receipt preserves the actual caller/SP;
retired validation uses scalar provenance and never reopens expired frames.
No instance fields, clocks or state identity defaults are added.

## Validation and remaining clock boundary

**CONFIRMED — controlled routine fixtures:** focused117 passes all20 cases in
the isolated260+counter-delta tree. Original Source1/logging instructions run
first; the error handler's gate/thread-query results and empty queue are
declared prerequisites. Original cancel/programmer/POPs, both frame grids,
half-pair archives, live mutations and scalar-only retirement are checked.
The combined sound/state tree passes all320 selected checks in focused123,
including22 cancellation cases. Two added cases execute the original nested
Source1 prefix and programmer on both frame grids at the error caller's same
stack address. The caller's original LR selects the additional error grammar;
SP alone does not. Ordinary nested programming retains its existing proof and
no `error_return` receipt. See [current validation](validation-2026-10-26.md).

**CONFIRMED — native reset-lineage continuation:** native266 normally loads
healthy254p3 from original reset241. The initial canonical manifest and all45
blob bytes equal that source. Native list cancellation commits write38 with
SP`3C29C`, caller`03B7E175` and words0/`8000`; its previously active future
program is disabled. Source0's acknowledged generation remains36. The run then
stops at the next unsupported access after622 opportunities:

```text
PC 03B39D6E, Thumb/SVC, LR 0001650D, SP 0003C2A8
LDRH R0,[R6,#14h], R6=06000800 -> 06000814
```

**STRONG INFERENCE — binary:** this is a reset request path. The following
original instructions clear configuration bit0, set it, store the halfword,
then loop at `03B39D7A`. The physical reset semantics and its lifecycle policy
remain **UNKNOWN**. It is separate from normal shutdown through `B39D7C`.

The native countdown at`5020` expires before this error path. Original
`B476B4` decrements it and requests the flagged log at zero. **CONFIRMED — C:**
the `CD66DA` main loop refreshes it through `B476CE(28h)`; the checked binary
setter computes `1000*(argument>>2)`. Why that refresh is not reached on this
continuation remains unresolved. No counter is refilled by the host.

Native264 tested the existing invocation-only8000-instruction allowance with
the same32 raw ticks and saved profile. It still reaches this countdown expiry
at frame13976, after more actual polling instructions. This experiment changes
no launch default. The exact corrected325/49152 frame/raw-counter joins hold
through both runs, but corrected-grid Home, completed IRQ unwind and a new
default configuration remain unaccepted. Failed final CPUs are not resumed.

Ignored evidence is in
`artifacts/devices/alcatel-ot756/hle-investigation/queued-error-disable-20261025/native266-counter-disable-proof.json`,
SHA-256`0f5f37bb3de10571a9aab27cc94ff12d0027583fae2ad2ed3892390b93837e2d`.
It pins the native manifests, healthy source equality, implementation and
focused result. Full regression remains deferred.
