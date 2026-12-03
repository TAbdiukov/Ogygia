# OT-756 Python runtime and timing measurements

CPython is the supported runtime. Interpreter, device-clock and host-latency
measurements answer different questions. Native work, board ticks and host
wall time are tracked independently.

## PyPy experiment, 2026-10-25

The Windows comparison uses CPython 3.14.7 and PyPy 8.0.1/Python 3.12.15
with the same Unicorn 2.1.4 DLL, immutable runtime235 and exact restored
native187R5 Home checkpoint. Each trial warms 200 epochs and measures 500 at
quantum 1000 and 32 ticks per epoch without input. Loading, saving and hashing
are outside the measurement.

| Interpreter | Wall time for the two trials | Mean |
| --- | --- | --- |
| CPython 3.14.7 | 4.763 / 5.804 s | 5.284 s |
| PyPy 8.0.1 / Python 3.12.15 | 9.130 / 7.218 s | 8.174 s |

Both runtimes reach Q131528, 35,345,407 instruction entries and 5,239 IRQs.
Banked CPU/CP15, writable mapped bytes, native LCD RGB, NOR and work agree.
PyPy takes 1.547 times the wall time on this bounded native workload.
The measured scope is restored Home on the tested host.

The isolated environment manually uses the pure-Python Unicorn ctypes
bindings and the same C ABI DLL. The tested project-pinned Pillow and
pygame-ce wheels did not support the PyPy ABI. Pillow 13.0 was available
for the experiment, and the evidence covers headless execution.
Evidence is external under `artifacts/shared/ot756-pypy-20261025/` and the
native238/239 reports.

## Why the handset's MHz is not the host cost

Unicorn translates ARM instructions. Python owns the board, peripheral
transactions, scheduling, evidence checks and host adapters. The cost
depends on the native route and especially on Python callbacks from Unicorn.
Host timings do not establish the hardware CPU frequency or clock ratio.

In a documented 200-epoch Home sample, cProfile records 4,164,422 Python
calls over 5.752 seconds, including about 49,000 instruction callbacks and
1,474 MMIO-read callbacks. Timer geometry, ownership and retained-history
checks account for part of that cost. The backend's 0.095 seconds exclusive
time excludes nested callbacks. Profiler overhead and overlapping cumulative
times constrain the interpretation.

A separate corrected-clock continuation248 sampler finds 142 of 199 stacks
inside MMIO reads and 123 inside the Source1 read path. The original poll
rechecks live code, the active frame and the retained 32 service records.
Its early-yield path remains guarded by the SIM instruction fences.
Evidence is external at
`artifacts/shared/ot756-profile-tool/live-248-profile.txt`
(SHA-256 `451a1877995962f0cde26ed6bdebea09916ae8d702afe63898e86463e75b280b`).

## Guest clock discrepancy

Native237 shows that the legacy 1,024-tick grid advances the native
queued-timer rate at 48/325 of the free counter's rate. The corrected runtime
grid uses 49152/325 raw ticks per frame and exact integer arithmetic. Legacy
archives require their matching saved clock policy. The timing relation is
independent of the wall time consumed on the host.
[Virtual clock evidence](virtual-time.md#native237-relative-clock-mismatch-and-host-speed) · [Corrected grid](virtual-time.md#corrected-relative-grid)
