# Rejected host code-cache deduplication, 2026-10-28

The duplicate-invalidation candidate was implemented and measured, then removed.
`AddressSpace.write_code` retains its existing behavior. The guarded prototype's
complexity and alias-layout regression do not justify enabling it.

The corrected historical 500-quantum OT-715 profile in ignored
`optimization-port-20261028/baseline-profile-normal/profile.txt` contains 5,800
host code writes and 11,600 `ctl_remove_cache` calls, costing 0.301 and 0.139
seconds cumulatively, respectively. These costs overlap. Shared code writes
invalidate their target and encounter that target again while visiting shared
executable mappings. This is a real component target, not a demonstrated
whole-phone performance problem.

The prototype deduplicates exact spans within one host write. It retains the
initial invalidation, distinct executable aliases, partial spans and their
original order. A fresh per-invocation set avoids retaining any successful
invalidation across writes. The host write and generation increment remain
unchanged, with no omitted guest instructions or device progress.

Conservative fallback checks cover the exact ARM backend and attribute accessor,
cache-control methods, encoder/scalar checker, loaded native entry point,
ctypes argument/result conversions and error callback. Current shared mapping
entries also require exact tuple/region/permissions/offset types. Foreign
descriptors decline before their normal attribute accesses. This protects
callbacks installed by a host write or while visiting foreign descriptors.
The resulting prototype adds 62 lines to the memory implementation.

A focused CPython 3.14.7/real-Unicorn replay compares the original method from
`c789360313e48fff2031890576a6a1b91fcc4749` with the final prototype in
baseline/candidate/candidate/baseline order. Each leg performs 100,000 four-byte
host writes to shared executable storage; mapping, 1,000 warmup writes,
snapshots and call observation are outside timing. The second layout also
maps two executable aliases. Each leg checks unchanged CPU state, exact
source/alias bytes and all host-write increments.

| Layout | Baseline process CPU, two legs | Prototype process CPU, two legs | Median before → after | Native invalidations per write |
| --- | --- | --- | --- | --- |
| Shared executable region | 2.031250 / 1.687500 s | 1.562500 / 1.828125 s | 1.859375 → 1.695313 s | 2 → 1 |
| Same storage, two executable aliases | 3.125000 / 4.671875 s | 4.640625 / 5.328125 s | 3.898438 → 4.984375 s | 4 → 3 |

The no-alias median is 8.8% lower, but the alias median is 27.9% higher. Host
activity and trial variation limit attribution; these are component results,
not a whole-phone comparison. The reduced native call count alone does not
justify shipping the change.

The rejected prototype passes **79 focused tests, zero skips**. Those checks
cover actual ARM/Thumb execution through already-translated source and two
aliases, offset/nonexecutable aliases, crossing writes, partial spans, empty
writes, callback/conversion fallbacks, dynamic callback replacement and
callbacks installed by host writes or foreign descriptors. They are historical
checks of the rejected implementation and do not establish complete fallback
coverage. Subsequent review found that a class-level `MemoryRegion.permissions`
property replacement could be invoked early by the admission checks, and
injected integer subclasses in descriptor bounds would require further
protection. These issues were not repaired after rejection.

The final prototype, test file, diff, replay and final results remain ignored
under `artifacts/devices/alcatel-ot715/code-invalidation-20261028/` as
`prototype-memory.py`, `test_memory_code_invalidation.py`, `prototype.patch`,
`benchmark.py` and `component.json`. The memory source was restored to its
original implementation; no runtime optimization, geometry hint or persistent
authorization cache from this experiment is enabled.
