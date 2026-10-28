# Shared sound setup regression during shutdown, 28 October 2026

The reported `key_cancel` trap at `03CD85E4` is reproduced on source `3e1ab65`
with the external KK188451 image, SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The generic file-prestart observer was added in `e66bda2`, after the earlier
native shutdown acceptance. The recent scalar lookup does not change these
sound ownership modules.

## Two setup messages, two incorrect ownership assumptions

From the retained native Home checkpoint at tick 12,000, holding the physical
C/back contact reaches the exact reported trap at tick 13,483. A later A307
file descriptor is already copied, but the current queued2A09 message still
belongs to the earlier generated C cue. Its retained publication identifies
the actual node, body, request and generated source; the reader still holds
`CUE_PACKED_PARAMETERS`, not the later file's bytes. The generic file observer
incorrectly inferred current callback ownership from `pending_descriptor`.

Routing that message correctly exposes a second failure at tick 13,568: the
actual later Drum setup has the correct untouched file bytes and empty ring,
but the radio reference has already retired. The ordinary file-cancellation
guard expects radio1. The existing post-C melody-wake START already supports
this specific completed canceled-C/RF origin with radio0.

The repair preserves both existing owners:

- At the initial setup arm only, an exact current key publication takes the
  existing complete key guard before generic file observers. Admission checks
  the current node/body, request, publication/source/code proof, initial return,
  live state1 and new generation. Candidate sender-preemption and published
  messages retain their original checks. Ordinary file dispatch order remains.
- The exact first A307 wake setup must prove its completed C/RF origin, current
  zero clock flags/count and every ordinary file source/ring/parameter witness.
  The generic observer then declines ownership and restores its temporary
  setup count. It retains no file-cancellation token. The actual nine-word
  wake START still receives its full existing live RF/staging/code proof.

There is no general radio0 allowance, fabricated completion, clock reference,
sound buffer, reply, return or skipped guest instruction. Later/replayed file
histories and unsupported VOX descriptor overlap remain strict. No archive
schema or device timing/default changed.

## Regression and native acceptance

The new `test_ot715_shared_sound_setup.py` passes **25 tests, zero skips** with
external firmware. The two positive original-instruction regressions also run
against the original dispatcher/file-observer functions in a separate process;
both fail with the exact reported source/clock trap before the repair.

Coverage includes the original shared setup with pending SEQ replacement,
preempted publication, wrong node/body/source/request, malformed RF/clock
ownership, ordinary SEQ/VOX delegation, first wake setup plus its actual START,
later-history replay rejection and archive restoration of the consumed key
publication while the file remains pending. A corrupted live RF heap can still
defer at the earlier boundary, but the later actual START rejects it; deferral
is not transport authorization.

The existing terminal shutdown/auxiliary-power/retired-history selection passes
**85 tests, zero skips**. These are separate from fresh physical-contact runs:

| Current native route | Terminal tick | Original wait counter | Result |
| --- | ---: | --- | --- |
| Fresh SIM Home, physical held C | 18,736 | 2,333 → 2,337 | Powered off |
| Fresh no-SIM warning view, physical held C | 17,416 | 2,168 → 2,172 | Powered off |

Both start at the original reset with fresh isolated NOR and unchanged default
clock/work policies. Both produce/reserve/complete0129 once, take the original
counter-four exit, commit the final0001 store and stop at `03C0B294`. Host audio
is closed and no auxiliary OFF deadline remains. Source hashes stay unchanged
during each capture. The final TX/power-store implementation required no change.

The existing C-sound capture tool reports `capture_completed=true`,
`native_powered_off=true`, no fatal branch and no exception for both routes.
Its overall acoustic `success` remains false/exit1 because the immediate C cue
is genuinely canceled before DATA, as already documented. That separate
criterion is not reported as passing or bypassed by this shutdown repair.

Use the ordinary source command with a new output directory:

```powershell
.\.venv\Scripts\python.exe -O scripts/trace_ot715_c_sound.py <external-image> --context home --contact held --sim --hold-quanta 20000 --tail-quanta 1500 --max-quanta 40000 --timeout 600 --output <new-directory>
```

Use `--no-sim` for the warning-view route. Raw reports, exact failing predicate
captures, the checkpoint reproducer and test logs remain ignored under
`artifacts/devices/alcatel-ot715/shutdown-review-20261028/`, including
`baseline-checkpoint-3/failure-diagnostic.json`, `fixed-checkpoint-2/report.json`,
`baseline-shared-setup.json`, `fresh-home/report.json`, `fresh-no-sim/report.json`
and `terminal-checks.log/.xml`. Firmware and generated artifacts are not committed.
