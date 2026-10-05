# Native IRQ gate read filter

The host profile identified hundreds of thousands of Python callbacks for the
established counted interrupt gate. The validated filter is enabled by default
for the supported OT image; `native_irq_gate=False` retains its diagnostic
reference path. LG continues to use its existing mapper. This
filter changes host callback placement, not CPU work, peripheral time, register
values, IRQ policy or firmware instructions. Whole-phone performance and state
equivalence were measured before default promotion.

`ot715.irq_gate_reads.IRQGateReads` owns the OT addresses and evidence. The
generic `phoneemu.native_hooks.CounterMMIORead` and optional ABI1 DLL extension
provide increment, saturating decrement and peek operations on an unsigned live
scalar. Gate semantics remain those documented in [ot715-interrupts.md](ot715-interrupts.md):
counted entry/release is a strong inference, saturation is provisional, and
overflow still stops. No new hardware behavior is inferred from this optimization.

A context is learned only after its original guarded Python read succeeds. It
must be an aligned single unsigned LDRH whose live instruction bytes match the
external reference image, with the original effective-address register and
constant displacement. Every fast read checks live PC, full CPSR, instruction
bytes and effective address before changing the scalar. Thumb immediate LDRH
and the established ARM AL/no-writeback/zero-offset form are supported. Other
loads, changed code, fragmented or unaligned accesses and unsupported contexts
keep their original callback path. The low vector/gate page is checked against
raw offset `0x200000`; executable flash aliases are checked against their
original image offsets. Unproved copied code remains slow.

The controller reads the same live scalar as the native helper. An outermost
release with a currently eligible IRQ or FIQ falls back before mutation to
`IRQBoundary`, which cancels and natively replays the original single load.
Masked pending lines remain pending. Counter overflow, polling warning at
repeat 4096, and blocker at repeat 65536 also retain the original callback.
Detailed IRQ or MMIO tracing disables the filter entirely.

Each fast transaction retains its PC, CPSR, value and polling repeat count in a
64-row native batch. The next slow access or observer drains it before exposing
history; the 65th transaction falls back before mutation. Diagnostic reads are
live even within a CPU slice. Writes clear polling history. Pending unchanged
DSP-cache reads force an ordered drain before a counter transaction, and pending
counter rows cannot be overtaken by a DSP-cache hit. Time stays constant during
the original CPU slice and timer reads do not gain time.

The filter is armed only around `OT715Machine._run_cpu` and disarmed before
IRQ replay. Direct CPU execution and host reads retain the complete path. Save
states flush counts and the serializable gate-depth mirror, exclude ctypes
pointers and learned host caches, and rebind the restored integer to a fresh
scalar. Optional helper absence retains guarded Python behavior; the existing
`map_mmio` API and LG mapper are unchanged.

The existing host setting `native_poll_cache=false` disables both the DSP poll
cache and this counter filter. Support and current enablement are separate.
Disabling flushes and detaches the scalar; enabling preserves depth and reseeds
polling repeats from actual bus history. Save/load restores the strict saved
host-policy boolean, including a disabled policy and nonzero nesting depth.
When an older helper lacks this extension, the original native unchanged-value
cache is retained. Full trace still uses original callbacks.

MMIO trace selection and execution-position capability are reconstructed from
the current host session, rather than restored as guest data. Loading an
untraced state into a traced session therefore retains its requested MMIO logs
and the diagnostic fallback. Early, unreleased version2 development archives
that serialized these host fields reject atomically under the shared graph's
host-resource guard; no migration exception or additional version change is
introduced. The focused state module passed 28 tests with no skips in 40.03 seconds,
including both cross-trace-policy routes and strict development-archive rejection.

History drains copy the serialized depth mirror without recomputing source
routing; empty drains return immediately. Actual controller changes and CPU
slice entry still refresh interrupt eligibility. The optional
`phoneemu_counter_mmio_clear_polls` export invalidates only learned polling
valid bits in a bounded native loop. Older helpers retain the equivalent Python
loop. This avoids one Python/ctypes iteration per poll key on every guest write;
it does not clear values, counters, rules or buffered history.

Validation on 2026-10-05: the final focused run passed 43 tests in 4.91 seconds with the
external reference firmware available. This covers actual ARM/Thumb loads,
counter results, original-code/context guards, ring order, threshold fallback,
eligible release/replay, direct CPU/host fallback, same-slice diagnostics,
detailed-trace disablement, replay disarm, native/Python invalidation equality,
old-helper fallback, saved-host-policy toggles/reseeding, strict booleans and
default-mapper isolation. Save-state validation is a separate run.

Two quiet, uninterrupted native-filter fresh resets reached the same native
Home stage at phase 9536 in 31.561 and 31.276 host seconds. The current Python
gate path took 51.084 and 54.387 seconds; the preceding reference took 57.418
and 57.709 seconds. Full private CPU banks, mapped memory, NOR and bounded bus
history matched. The native filter reduced median host duration by about 40.4%
against the current Python gate path; it did not change guest deadlines.

An explicit-filter normal-window reset also completed native Home and the
original audio START/STOP/RELEASE lifecycle: 28.744 host / 24.392 guest seconds,
compared with the prior current-path 40.644 host / 24.745 guest seconds. First
nonblank display appeared at 4.957 host / 3.551 guest seconds; startup audio was
submitted from host 6.859 to 10.420 seconds. Elapsed-mode guest differences
reflect independent host pacing and are separate from deterministic identity.
This is a host-throughput improvement, not a physical clock measurement or a
resolution of the remaining long guest startup/readiness waits.
