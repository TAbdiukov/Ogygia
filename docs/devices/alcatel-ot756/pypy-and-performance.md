# OT-756 Python runtime and timing measurements

## PyPy experiment, 2026-10-25

The supplied Windows PyPy 8.0.1/Python 3.12.15 executes the original OT-756
instructions. It also normally restores the independently cold-booted187R5
Home snapshot. CPython 3.14.7 and PyPy use the same Unicorn 2.1.4 engine DLL,
immutable runtime235, exact external image, starting CPU/RAM/NOR/card state,
quantum 1000 and 32 device ticks per epoch. No guest input is supplied.

Each trial warms 200 epochs and measures 500, with two fresh replacements per
interpreter. Setup, image loading, snapshot restore and final hashing are
outside the measured interval. Results:

| Interpreter | Trial 1 | Trial 2 | Mean |
| --- | --- | --- | --- |
| CPython 3.14.7 |4.763s |5.804s |5.284s |
| PyPy 8.0.1/Python 3.12.15 |9.130s |7.218s |8.174s |

PyPy takes 1.547× as long in this bounded Home workload. Both trials match
complete CPU banks/CP15, writable mapped bytes, IRQ state, LCD RGB, committed
NOR sectors and work counters exactly. This is neither a general comparison
of Python implementations nor a complete boot or GUI FPS benchmark. CPython
remains the supported default.

The isolated environment is under the ignored
`artifacts/shared/ot756-pypy-20261025/venv/`. The project-pinned Pillow 12.3 and
pygame-ce 2.5.8 do not provide compatible wheels for this PyPy ABI in the tested
package index; attempting source installation reaches unavailable MSVC build
dependencies. Pillow 13.0 supplies a compatible official PyPy wheel and is used
only in this experimental environment, outside the CPU timing interval. No
pygame-ce binary is available there, so GUI operation is not accepted.
[Pillow's platform documentation](https://pillow.readthedocs.io/en/stable/installation/platform-support.html)
describes its tested interpreter/platform combinations.

Unicorn's installed Windows wheel is tagged CPython abi3, but contains pure
Python ctypes bindings and its C ABI DLL, without a Python extension module.
The experiment copies exactly those bindings/DLL into the isolated environment;
no CPython extension is reused and no import stub is substituted. Dependency
pins and the ordinary project environment remain unchanged. This is a manual
compatibility experiment, not a claim that `pip install .` supports this PyPy.

Ignored evidence: native238/239 `report.json`, the benchmark script and
`artifacts/shared/ot756-pypy-20261025/comparison.json`. Native results end at
Q131528/35,345,407 instruction entries/5239 IRQs in both interpreters.

## Why the handset's MHz is not the host cost

Unicorn translates ARM instructions; Python owns the board, peripheral
transactions, scheduling of device events, evidence checks and host adapters.
A guest instruction can consequently trigger many host operations. PyPy does
not replace Unicorn's ARM translator. The measured result does not establish
a physical OT-756 CPU frequency or instruction/cycle ratio.

A separate 200-epoch Home cProfile sample makes 4,164,422 Python calls in 5.752
profiled seconds. About 3.34 seconds are outside the CPU-run wrapper. Repeated
frame/queued/deadline timer structure, history and ownership validation is
prominent: 14k scalar-history record checks and 94k scalar-field validations
occur in this short sample. The 49k instruction callbacks and1474 MMIO read
callbacks add further overhead. The backend emu_start's exclusive time is
0.095 seconds; its cumulative 2.41 seconds includes nested callbacks.

Profiling adds overhead, so these times are not a new speed benchmark and
cumulative entries must not be added together. They identify validation and
Python/C transitions as optimisation targets. Bounds, live ownership, code
identity, event causality and save-state rejection must remain effective when
batching or moving this work into native helpers.

A separate 10-second external sample of corrected-clock continuation248
contains 199 stacks with zero sampling errors. Of these, 142 are inside the
MMIO-read callback and 123 inside the Source1 clock's read path; these are
overlapping categories. The original busy poll repeatedly validates its code,
active IRQ frame and 32 retained service records. Its existing early-yield
optimization deliberately stays disabled after SIM initialization because SIM
completion has actual-instruction fences. Removing that protection would change
execution semantics. Batching the live reads/comparisons is a safer target.

The external sampler briefly pauses the process while reading stacks, so this
sample is not a throughput measurement. Its raw report is
`artifacts/shared/ot756-profile-tool/live-248-profile.txt`, SHA-256
`451a1877995962f0cde26ed6bdebea09916ae8d702afe63898e86463e75b280b`.
An earlier nonblocking stack read failed with Windows partial-read error299;
that tool failure is retained separately and is not a guest failure.

## Guest clock discrepancy

Native237's identical Home continuations establish a separate internal rate
error. The original free-counter helpers treat 32768 counts as one time unit;
the native mode4 timer converts one second to 650/3 GSM frames. The legacy
virtual board instead supplies one frame per 1024 raw counter ticks. At 32 ticks
per epoch, 1024 opportunities advance one native counter-second but only 32
frames, or 48/325 native timer-seconds: a relative disagreement of 325/48,
approximately 6.7708. A 64-tick probe gives exactly the same relative error.

Original time-helper results and saved state agree with the counter oracle;
no coalesced frames or errors occur. The 32-tick run takes 9.549 host seconds,
showing that slow host execution is additional to the internal timer mismatch.
The corrected relative grid is 49152/325 counter ticks per frame, using integer
floor/ceiling arithmetic. Existing archives retain their legacy policy rather
than silently retiming active transactions. The current clock validation and
runtime default are recorded in [status](OT756_STATUS.md).

Neither this relative correction nor increased device ticks establishes
real-time host pacing or a recovered oscillator frequency.
