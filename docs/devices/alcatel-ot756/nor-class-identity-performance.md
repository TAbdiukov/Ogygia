# Fresh class-identity validation performance

## Scope

The optional native companion accelerates the FT17 busy-poll witness's live
class-namespace comparison. It checks the current namespace on every
observation. Under the GIL, it uses `PyDict_Next` to compare exact
string keys and original value identities. Foreign metaclasses, shape or
binding changes, and an unavailable companion use the original Python
qualification path. The fallback retains order-independent comparison
and existing diagnostics.

All per-instance and method ownership checks, native code/stack/frame
validation, IRQ/event fences, original service stores and the required
first complete native orbit remain in force. The performance change
supplies no guest work, status or timing outside that existing witness.

The Windows x64 CPython helper retains 3.11 stable imports and obtains
`PyType_GetDict` from the running 3.12+ runtime when available. It reads
the class namespace and releases the API's new reference on every path.
The loader validates companion source and DLL identities.
[CPython API](https://docs.python.org/3.14/c-api/type.html#c.PyType_GetDict) · [Reference contract](https://github.com/python/cpython/blob/v3.14.0/Objects/typeobject.c#L404-L409)

## Profiling, 4 November 2026

In a continuous native Actraiser import through the normal Interfacing
menu, 99 opportunities at the captured 2,000-instruction/four-tick
profile perform 19,449 instructions and 97 NOR completions. Of 17.707
profiled seconds, the NOR witness accounts for 9.748 cumulative seconds.
Class-namespace scans account for 5.219 seconds. These overlapping
profiled costs identify the optimization target.
Evidence is external in
`jar-push-20261104/shared-menu-install-001/live-profile-100.{pstats,txt,json}`.

## Matched native measurements

Alternating pairs restore the same complete queued-NOR archive and its
captured 16,000-instruction/32-tick corrected profile, with separate
backing files and the same helper. Each leg runs 400 ordinary opportunities.
The external image SHA-256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The start archive SHA-256 is
`4a24a7fa933412a567b48fd1e020ce3b8e7045d83bf2024af2de1fd7435026b2`.

| Order | Python wall / CPU seconds | Native scan wall / CPU seconds |
| --- | ---: | ---: |
| Python then native | 42.168 / 37.078 | 36.272 / 30.984 |
| Native then Python | 31.237 / 28.000 | 31.593 / 27.891 |
| Mean | 36.702 / 32.539 | 33.933 / 29.438 |

Mean wall time falls 7.5% and mean process CPU time falls 9.5% in this
recorded storage workload. The reverse pair is nearly tied. All four
endpoints match full CPU/banks/CP15, mapped bytes, graph and blobs,
histories, counters, clocks and pending device state. Each has 19,915
class scans, 207 NOR completions, 1,527,566 instruction entries, 85 IRQs
and 12,800 raw ticks. A separate untimed replay confirms 167 accepted
native proofs with zero declines and two NOR completions. The observed
gain is scoped to the saved storage window.

Comparison records and pinned source/DLL hashes are under
`jar-push-20261104/class-shape-benchmark-summary.json` and its two paired
run directories.

## Checks and continuous live use

The firmware-backed companion selection covers 190 class/history/NOR,
mode2, Main and fallback checks. The overlapping final identity/history
selection covers 78 cases after loader hardening. Exact mutation and
noncanonical-owner cases verify fresh qualification, original fallback and
stable reference counts.

The normal live transfer adopts the checked predicate at host boundary
Q177822. Full CPU, RAM, saved transfer CPU, graph, deadlines, IRQ and poll
witnesses compare equal across adoption. A later bounded profile confirms
8,585 native scans in 0.248 cumulative profiled seconds while the transfer
continues. The profile measures a different work interval from the
initial diagnostic capture.
[Java installation evidence](jar-transfer-evidence.md)

## Rejected method-search experiment

An explicit repeated-method loop preserved native state and all 207
NOR completions in the same 400-opportunity experiment. It took 7.1%
more wall time and 5.0% more process CPU time across two ordered pairs.
The original method search remains in production. External evidence is
`jar-push-20261104/method-search-summary.json`.
