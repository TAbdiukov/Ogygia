# Current-table scalar-rule learning, 2026-10-28

`RepeatedCounterMMIO.learn_scalar_read` now uses an optional native lookup of
the current canonical poll and scalar-rule tables. The lookup returns the first
matching poll `(pc, offset)` and rule `(pc, cpsr, offset)`, or the respective
current table count on a miss. It changes no table and retains no successful
lookup or authorization. Every invocation scans the current entries afresh.

Python retains every existing argument, live-source and decoded-instruction
proof, including exact scalar types, code width/alignment, full CPSR, address
operand and source-halfword value. Publication, capacity failures and the
original order remain in Python: an available poll slot is reserved before a
full scalar table declines the rule. Live sources retain their existing
lifetime and relearning behavior. The official immutable ARM register ordering
is also reused instead of allocating it again for each proof.

The additive ABI1 export uses the existing validated scalar/counter layouts;
no structure size or existing native execution path changes. Its Python binding
holds the GIL throughout the synchronous read-only scan. Missing exports and
replaced or foreign tables keep the original sequential Python scans. The fast
path requires the exact original scalar and counter objects allocated by the
mapper, so even injected exact ctypes views with overlapping backing retain
the old mutation/lookup ordering. Replaced table/row field descriptors and
attribute accessors also retain every original Python observation.
Out-of-bounds table counts also fall back;
the C entry independently bounds both counts to 128.

No guest instruction, MMIO transaction, diagnostic threshold, callback,
peripheral deadline or work allowance is omitted by this change. The native
read filter still proves live instruction bytes, full CPU context, effective
address and value ownership on each original load.

## Component measurement

The comparison extracts the committed original learner from `c789360` and
executes it against the same canonical structures as the candidate. CPython
3.14.7 and the local Zig 0.14.1 compiler were used. Each row performs 20,000
successful relearnings, targeting the last existing table entry, in
original/candidate/candidate/original order. Complete scalar and counter
structure bytes match after every leg.

| Entries in each table | Original median process CPU | Candidate median process CPU |
| ---: | ---: | ---: |
| 1 | 0.53125 s | 0.4453125 s |
| 32 | 1.5078125 s | 0.3984375 s |
| 96 | 3.1484375 s | 0.40625 s |
| 128 | 4.171875 s | 0.3515625 s |

These are component results under concurrent development/host activity. They
do not establish corresponding whole-phone gains, and the late-slot workload
does not represent every learning call. The earlier prototype still allocated
the register list on each call and regressed the one-entry case; it is not the
final implementation or evidence to add to these results.

The final matching native DLL has SHA256
`9eefcd419bd9f3767ca6a55c66f343bb5bb8aeab77d0b78725b61f6e1c70a61c`.
Its source hash, compiler commands, complete samples and reproduction tools are
retained outside commits under
`artifacts/devices/alcatel-ot715/scalar-rules-20261028/` (`native/build.json`,
`benchmark.py`, `benchmark.json` and `run_checks.py`). The isolated build avoids
replacing the normal DLL while another process has it loaded.

## Validation

The final matching helper passes **249 focused tests, zero skips**, covering
scalar learning/live sources, cached and counter MMIO, repeated writes,
committed polls, request latches and native hooks. The new cases exercise
first-match selection among duplicate/partial keys, current-table mutation,
invalidation, full-table failures and their partial count publication,
read-only/bounded native lookup, foreign accessor order and exact ctypes
replacement with aliased storage, and replaced ctypes table/row accessors.
Existing scalar tests retain original-load
execution, changing live code/operands/CPSR, source ownership, full transaction
rings and diagnostic boundaries.

These checks are synthetic and need no firmware. They do not constitute a
firmware boot, playback or complete-suite result. Firmware continuation and
whole-route measurements are recorded in the
[aggregate follow-up evidence](optimization-followup-2026-10-28.md).

The focused command uses the ignored runner to build and select the isolated
matching helper:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot715/scalar-rules-20261028/run_checks.py `
  tests/test_scalar_rule_lookup.py tests/test_scalar_mmio.py tests/test_live_scalar_mmio.py `
  tests/test_native_hooks.py tests/test_counter_mmio.py tests/test_committed_poll.py `
  tests/test_cached_mmio_reads.py tests/test_request_latch.py tests/test_repeated_counter_mmio.py
```
