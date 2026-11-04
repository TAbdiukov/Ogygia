# Fresh class-identity validation performance

## Scope

The optional native companion accelerates the complete live class-namespace
scan used by the existing FT17 busy-poll witness. It changes no guest access,
instruction, timer, device response, file content, storage completion or native
request history. Firmware remains an external input with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The supplied phone/reference C is not compiled.

This is a fresh comparison on every observation, not a successful-result cache.
Under the GIL, it checks the current namespace size and every original key/value
identity with `PyDict_Next`. It accepts only exact tuple grammar, ordinary
metaclasses and exact string keys, with no hash/equality/descriptor callbacks.
Any changed value, changed order, foreign input or unavailable companion declines
to the original Python loop. That fallback retains its order-independent map
qualification, callbacks and diagnostics. Shadowed `vars`, `len` or `any`, and
changed captured-shape objects, also retain the original loop.

All following checks remain: instance/method ownership, dispatch predicates and
module globals, code identity, memory bounds, native stack/caller/frame state,
interrupt eligibility, pending operations, original service stores, and a real
complete native orbit before whole-cycle remainder handling. The change does
not alter which native cycles the witness may omit.

The Windows x64 CPython companion retains its existing 3.11 stable imports.
It obtains the optional 3.12+ `PyType_GetDict` function from the running runtime;
older/unsupported runtimes keep Python validation. The namespace is read-only
and the public API's new reference is released on all paths. See the
[CPython API](https://docs.python.org/3.14/c-api/type.html#c.PyType_GetDict) and
[reference ownership in CPython 3.14](https://github.com/python/cpython/blob/v3.14.0/Objects/typeobject.c#L404-L409).
The current GIL-held loader pins companion metadata, source hash and DLL hash.

## Profiling, 4 November 2026

A continuously observed native Actraiser transfer used the actual Interfacing
menu, session, original filesystem calls and exact 2,000-instruction/four-tick
profile. A bounded host-only `cProfile` capture covers Q141201–141300: 99 native
opportunities, 19,449 instructions, 396 raw ticks and 97 NOR completions. No
clock, allowance, native call start or request history changes.

Under profiling, 17.707 seconds include:

| Work | Cumulative seconds | Interpretation |
| --- | ---: | --- |
| NOR polling witness | 9.748 | Approximately 55% of this profiled sample |
| Full class-namespace scans | 5.219 | Over three million generator iterations |
| Instance/method ownership checks | 1.887 | Preserved unchanged |
| Persistent flash writes | 2.428 | Includes compression, flush and replacement |
| File-transfer stack guard | 0.620 | Approximately 3.5%; not the main target |

Profiler overhead especially affects Python generators. These proportions are
diagnostic, not unprofiled throughput measurements. The capture automatically
disabled after its bound. Artifacts are
`jar-push-20261104/shared-menu-install-001/live-profile-100.{pstats,txt,json}`.

## Matched native measurements

Both variants normally restore the same complete queued-NOR archive, SHA-256
`4a24a7fa933412a567b48fd1e020ce3b8e7045d83bf2024af2de1fd7435026b2`,
and its exact captured 16,000-instruction/32-tick `counter32768`,
`instruction-budget` profile. They use the same new history companion and
separate writable backing files. Each performs 400 ordinary opportunities,
without quantum/tick overrides. This profile differs from the live import;
no saved clock is retimed.

| Order | Python wall / CPU seconds | Native scan wall / CPU seconds |
| --- | ---: | ---: |
| Python then native | 42.168 / 37.078 | 36.272 / 30.984 |
| Native then Python | 31.237 / 28.000 | 31.593 / 27.891 |
| Mean | 36.702 / 32.539 | 33.933 / 29.438 |

The mean is **7.5% less elapsed time and 9.5% less process CPU time**, or
1.082× wall/1.105× CPU throughput, for this bounded native storage workload.
The reverse pair alone is essentially tied, showing ordering/background
variation. The live upload and a regression process were concurrent; this is
not a whole-file, full-boot, game-FPS or end-to-end speed claim.

Every leg starts and ends in the same complete guest state: CPU banks/CP15,
every mapped byte, StateGraph/blobs, counters, profile, devices and histories.
Each leg has 19,915 class scans, 207 NOR completions (19,483→19,690),
Q27708→28108, 1,527,566 instruction entries, 85 IRQs and 12,800 raw ticks.
No diagnostic field is normalized away. The reports and source/DLL hashes are
in `class-shape-benchmark-001/`, `class-shape-benchmark-002/` and
`class-shape-benchmark-summary.json` under `jar-push-20261104/`.

A separate untimed audit confirms the optimized path is used: 119 restored
opportunities produce 167 native `True` proofs, zero declines and two actual
NOR completions. Shapes match after both load/snapshot and work/snapshot.
An isolated 10,000-call scan measurement is 1.183→0.151 seconds (7.85×);
that narrower gain must not be substituted for the native workload above.

## Checks and continuous live use

The related class/history/NOR cycle, mode2, Main and fallback selection passes
190 checks with external firmware and the new companion, without skips.
After adding noncanonical-validator fallback hardening, the final identity and
retired-history selection passes 78 checks, including 23 identity cases.
These selections overlap. Tests cover immediate add/remove/rebind detection,
order fallback, custom metaclasses/keys/tuples, missing companions, shadowed
validation builtins, foreign validator accessors, live stock-class mutations,
and stable namespace reference counts on repeated matches and declines.
The extra loader-type guard does not change the canonical C comparison.

The tested predicate is reversibly installed at a clean host pump boundary in
the existing import at Q177822. Before/after full CPU, RAM, StateGraph, active
transfer (including saved CPU), IRQ/poll witnesses, counters and profile match
exactly. Instructions116633138, ticks711288 and NOR121841 remain unchanged
across the switch. The previously loaded retired-history validator and its
counters remain in place. No file transfer, native call age, allowance,
ownership token, device or clock is reset or reconstructed.

The private helper binding is loaded from the checked companion; the original
Python bindings remain available for rollback. Evidence is
`shared-menu-install-001/live-class-shape-adoption.json`. Live installation and
reboot/play acceptance remain a separate [Java evidence record](jar-transfer-evidence.md).

A second bounded diagnostic profile at Q180958–181057 records 18,690
instructions, 396 raw ticks and 96 NOR completions. The former class-scan
generator is absent; 8,585 fresh native scans take0.248 cumulative seconds
under profiling. Other guards remain. This confirms use of the new path,
not a throughput comparison with the earlier, different native work window.
Artifacts: `shared-menu-install-001/live-profile-post-100.*`.

## Rejected method-search experiment

A follow-up tried replacing the repeated generator/`next` owner search in
`_stock` with an explicit loop. It retained every ordered `isinstance` query
and fresh method, bound-owner and function identity check. Canonical method
table, builtin and metaclass guards selected the loop; foreign bindings kept
the original search. Twelve focused mutation, accessor, builtin-shadow and
changed-ancestry checks passed without skips. No C or native helper changed.

The same 400-opportunity queued-NOR workload and companion used above produced:

| Order | Original wall / CPU seconds | Candidate wall / CPU seconds |
| --- | ---: | ---: |
| Original then candidate | 26.125 / 25.203 | 28.255 / 27.031 |
| Candidate then original | 35.767 / 33.406 | 38.011 / 34.531 |

All four starting states match, and all four final states match, including
complete CPU/RAM, StateGraph/blobs, devices, request histories, clocks and
counters. Every leg makes 19,915 method scans and the same 207 NOR completions.
The candidate takes **7.1% more elapsed time and 5.0% more process CPU time**
across the two pairs. Its qualification work outweighs the allocation saving
in this workload, so the candidate and its temporary test file were removed.
Production `_stock` remains unchanged; the accepted native class-scan result
above remains 7.5% less elapsed time and 9.5% less CPU time. No live process,
release binary or ready-to-play asset was changed. Reports and the archived
experiment are `method-search-pair-{001,002}/`, `method-search-summary.json`
and `method-search-experiment/` under `jar-push-20261104/`.
