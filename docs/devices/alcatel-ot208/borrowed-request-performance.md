# Borrowed request guards: native continuation performance

A private read-only lookup avoids copying accepted request/pre-store/commit
records solely for synchronous pipeline guards. The public
`DSPRuntimeRequestEpoch.request_snapshot_for()` still returns detached copies.
Every captured `_progress()` retains its original deep-copy boundary. No input
budget, model field, validation result cache, graph alias or native request is
changed.

The fast path requires the exact core owner class, an exact bound-method type,
and the original query function anchored when its module is defined. Subclasses,
instance overrides, transparent callable proxies and class replacements made
before the pipeline is imported use their existing query callback. Qualification
only selects the optimization; it does not reject a caller.

## Measured native window

Reference source was the immutable
`research/checked-key-sim-continuation-20261104/source`, tree
`5996a21cb4a7546a860f20b8bb08c4f37057fa22`. The external candidate and complete
source manifests are in `research/performance-borrowed-request-20261104` under
the external OT208 runtime directory. Only the private pipeline helper/call and
module-level original-function anchor changed.

Each fresh process normally loaded the same genuine `last-state.ppst` from
`runs/persistent-cold-first-replied-twelve-20261104-150000`, SHA256
`bcaa37637178ef22b31b1340c3e2285dc47190dc5c8f44bb522133ce2758cd79`.
Its exact `proof.json` profile was retained. The firmware was the external
ALNL1 unlocked package, SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.

The balanced order was reference, candidate, candidate, reference. Native
`Machine.run()` executed exactly 25,000 admitted instructions with ordinary
IDLE early-return/deadline handling and full ordered diagnostic recording.
The timer covered execution only, excluding construction, load, fingerprint,
save and restore. No contact, policy change or additional virtual input was
supplied.

| Run | Process CPU seconds | Elapsed seconds |
| --- | ---: | ---: |
| Reference 1 | 19.250000 | 28.559564 |
| Candidate 1 | 11.796875 | 12.477022 |
| Candidate 2 | 13.046875 | 13.632894 |
| Reference 2 | 17.265625 | 18.555189 |

Median process CPU time fell from 18.2578125 to 12.421875 seconds: **31.964%**
for this window. The two paired reductions were 38.718% and 24.434%. Elapsed
time was more sensitive to concurrent host load; its median reduction was
44.582%. This is not an overall emulator, frame-rate or cold-boot speed claim.

All four controls had exactly the same complete 83,801-node canonical model
graph, ordinary memory/NOR blobs, CPU/registers, clocks, aliases, histories and
counters. Each complete archive normally restored to that same fingerprint:
`85ea1e42c2d37c45d815fa65753c588fee25b18cfd76c3294e8acb04a4feb4d2`.
All 245 ordered diagnostic events were byte-identical (10,554,796 bytes),
SHA256 `b57fa8c3a7b2873827dbefe1f7715f680a19fc11025e101078aa3e06918fbfa8`.
No comparator or history clipping/deduplication was introduced.

CPU admissions were 85,836,808 to 85,861,808; device ticks were 147,789,479 to
147,814,479. Actual accepted MCU requests increased from 1,144 to 1,148.
Virtual receive words remained 3,429, native key callbacks 1, keypad edges 4,
all contacts released, and the first-tone test-input count 2. Request histories
remain pending in their original owner; this establishes no DSP/RF result,
completion, physical sound or timing. All native hook exception fields were
`None` before/after, all four standalone logs were free of backend diagnostics,
and source/import guards found no changes.

## Contracts and diagnostic scope

The external focused 12-case contract run passed (48.96 seconds), and the
applied repository rerun passed all 12 without skips (26.24 seconds). The three
changed Python files compiled. Both contract runs used explicit
`-p no:cacheprovider -p no:faulthandler`. It checks public deep detachment, fresh
malformed-history rejection after an earlier successful lookup, missing/invalid
serial behavior, instance/subclass overrides, transparent callable proxies and
a class replacement before first pipeline import.

An earlier run with pytest's default faulthandler printed
`Windows fatal exception: access violation` during constructor register access
(`phoneemu/cpu.py:282 _read_register`, `:279 cpsr`, `:164 __init__`). The same
message was then reproduced under an identical one-case constructor/coherent-load
witness in **both** reference and final candidate. Both witnesses executed their
assertions, retained exact seed state and had no native hook exception; exit 0
alone is not treated as a clean diagnostic log. The cause remains unresolved.
This optimization does not fix or suppress it. The four standalone native
controls and the explicit-flag contract run did not emit that message. Original
and comparison logs are retained separately in the external evidence directory.

## Reproduction

External artifacts: `candidate-final2-manifest.json`, `comparison.json`,
`native-worker.py`, `run-final-tail.py`, per-run `proof.json`, full fingerprints,
archives, ordered events and constructor witness logs. Reference file SHA256:

- Pipeline: `d5a8156383215acdf0f315578f6672be0a4ecbb118ee49d1ff315e8aac2d40fe`.
- Epoch: `3f5fcfda400d0c06cbe07bf7d976a295c0df773034f4e82d2c0c7e0358f10688`.

Measured candidate SHA256:

- Pipeline: `c5daaba210454e980c682b760e12b93bfc805557e99b6daa86625c0d90a75d95`.
- Epoch: `d0db10c3543fbf6ba709416fe7b0839a37fcb460d62bf80b5f0d2c8c270e9bad`.

Set `OT208_UNLOCKED_FIRMWARE` to the external package and
`OT208_BORROW_REQUEST_STATE` to the genuine seed archive, then run:

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -p no:faulthandler tests/test_ot208_borrowed_request_guards.py
```

The test requires those external inputs; missing inputs skip the firmware-backed
cases and must not be reported as passes. Its host-only subclass/import-order
fixtures do not reconstruct a guest request or create native input credit.
