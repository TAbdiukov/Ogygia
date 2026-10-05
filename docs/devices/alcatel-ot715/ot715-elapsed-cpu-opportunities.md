# OT-715 elapsed CPU opportunity experiment

The established interactive pacer can advance several board phases after one
CPU work batch. A passive October 5 cold reset reached 42,016 phases in 7,403
batches (5.675 phases/batch); common provider readiness bit8 arrived only at
phase 42,016. The native cold SIM/file cache chain completed normally at
`D11114(R1=0) -> D111B8 -> D13AD8`. Its queue count and initialization mode
were zero; this was not the queued SIM refresh path. No readiness RAM or
firmware instructions were changed.

This establishes a pacing difference from deterministic execution, where a
default normal phase permits 1,000 requested instructions at selector `0000`
or 6,000 at selector `0010`. It does not establish electrical ARM frequency or prove that
this difference causes every slow startup stage. Fresh NOR formatting and host
MMIO cost are separate contributors that require isolated measurement.

## Non-default experiment

`OT715Machine(..., elapsed_work_pacing=True)` bounds **normal** elapsed board
catch-up by the phase allowance already computed by `VirtualClock.advance_slice`.
The default remains `False`. With default batching, one normal CPU allowance may
advance at most one board phase; split batches retain the existing fractional
phase remainder. Work scaling and the provisional selector 6:1 relationship are
applied once, exclusively to CPU instruction allowances.

Existing device deadlines and unconsumed frame IRQ causes still bound time.
A proved device wait or native CPU sleep permits independent device advancement
to those same deadlines. Sleep contributes no compare-counter CPU work in this
experiment. Unused opportunity is not accumulated into a retrospective burst
after wake-up. An early IRQ-gate yield still consumes its ordinary requested
allowance: committed instruction counts must be measured separately, and no
unmeasured remainder is refunded. Register reads themselves advance no time.

This is a **maximum board-advance bound**, not a cycle model or a guaranteed
committed instruction rate. The CPU can still execute between host tick arrivals.
It may expose host under-throughput as slow guest progression and audio/display
misalignment instead of allowing independent peripherals to outrun CPU work.
It does not make a slow host execute faster. Promotion requires uninterrupted
fresh-reset A/B measurements, native calibration/service/audio/IRQ validation,
and host audio alignment; component tests alone are insufficient.

The machine snapshot records the experimental selection and work policy.
Save-state configuration identity must distinguish the non-default selection,
and restoration retains the existing integer/fractional clock state.
See [virtual-clock policy](ot715-virtual-clock.md),
[elapsed event boundaries](ot715-elapsed-frame-boundary.md), and
[host performance](ot715-host-performance.md).

## Focused validation

The 19 standalone accounting tests cover the default/experimental distinction,
fractional batching, selector transitions, requested versus abbreviated work,
independent wait/sleep progression, deadline/IRQ clipping and deterministic
isolation. The affected clock, pacing, frame and poll suites passed 178 tests
with the external firmware before the additional native-delay parameter case.
The original `CF107E/CF1048` free-counter delay fixture subsequently passes
under both policies. These are focused/component results, not fresh-reset boot
performance or a complete device regression run.

The uninterrupted experimental fresh reset reached native Home in 5.461 guest
seconds but 72.032 host seconds. Startup audio began at 1.621 guest/14.076 host
seconds and ended at 4.673 guest/56.866 host seconds. Thus its score retained
the established guest duration while host audio/display delivery lagged. This
trial does not justify promotion: bounding guest advancement exposes host
throughput limits and does not itself accelerate execution. The selection stays
non-default; these elapsed results are distinct from subsequent unthrottled
host-performance trials.
