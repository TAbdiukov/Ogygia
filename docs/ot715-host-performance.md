# OT-715 instruction observer throughput

The September 2026 OT-715 investigation measured substantial host overhead in
two global instruction hooks: NOR array restoration and executable-memory alias
invalidation. Both correctly ran before every instruction, but entered Python
even when their work queues were empty. This was independent of firmware
assertions and trace output. No guest CPU budget or device timing was increased.

## Evidence and measured limits

With tracing disabled, a fresh original-firmware reset lasting 350 deterministic
quanta produced 529,200 calls to each observer. A profiled run spent 3.325 host
seconds overall; the exact-PC OT compatibility observers ran only 1,057 times
and accounted for 0.022 seconds. NOR data reads and MMIO still have meaningful
cost, so this change does not promise the same speedup throughout the phone UI.

The production implementation was then measured with the same source, firmware,
native alignment/history observers and default device timing. The older ABI1
helper selected the full Python pending-hook fallback; a separately built new
helper selected the native pending flag. The table is one short, unprofiled
sample on the development computer, not a frame-rate or MHz specification.

| Workload | Python pending hooks | Native pending hooks | Ratio |
| --- | ---: | ---: | ---: |
| 1,000,000-instruction isolated RAM loop | 2.695 s | 0.344 s | 7.83x |
| Original firmware reset, 350 quanta | 3.075 s | 0.924 s | 3.33x |

Both reset runs ended at device tick 349, PC `03C12FE2`, with 5,458 MMIO reads
and 199 writes. Their CPU registers/CPSR, all mapped low RAM, 2 MiB initialized
RAM, 6 MiB NOR, milestones and IRQ/timer/serial/flash/frame/board-event/DSP/mailbox
snapshots matched exactly. Both repair flags were inactive at the end.
The original external firmware SHA-256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Ignored diagnostic artifacts are under `artifacts/ot715-host-profile/`, including
`production-pending-results.json`; firmware and captures are not repository inputs.

## Ordering and compatibility

`NativeHooks.pending_code_hook()` is a generic, permanently installed
instruction hook. A producer arms a native flag when it queues work. The native
observer crosses into Python only while that flag is set. The consumer disarms
before draining, so a nested producer can rearm without losing new work.
Publication, guest execution and draining remain on the same host thread.

The observer stays installed before code translation. It runs at the next
**actual** instruction, including an already translated successor or a
nonsequential target reached by a load into PC. Nothing is deferred to block end
and no successor address is guessed. Existing NOR repair at run boundaries and
alias cache invalidation remain intact. The generic C helper knows nothing
about Alcatel, LG, flash commands or address maps.

The callback uses Unicorn's existing guarded Python wrapper, preserving
exception/interrupt propagation and hook lifetime retention. Closing the hook
disarms it and removes its retained callback. The DLL adds optional
`phoneemu_pending_code_filter` and `phoneemu_pending_code_size` exports while
retaining ABI1. An older helper uses Python for this feature and continues
using its native alignment/history support; a missing helper retains all Python
paths. Diagnostics expose the selected feature through
`native_hooks.snapshot()['pending_code']`; an individual hook exposes `backend`
and `active` for inspection. The standard native-helper build packages the new
exports without a separate build mode.

## Focused validation

The focused selection passed **101 tests, zero skips**, in 2.09 seconds:
`test_pending_code_hooks.py`, `test_memory_alias.py`, `test_ot715_flash_bus.py`,
`test_native_hooks.py` and `test_native_build.py`. Alias and flash tests run both
Python and native pending hooks, with explicit backend assertions. They cover
ARM/Thumb already translated successors, branch targets, status loads into PC,
self-modifying executable aliases, transient flash overlay restoration,
exceptions/interrupts, close/lifetime, rearming during drain and old-DLL fallback.

On Windows, the fixture-only `PHONEEMU_TEST_NATIVE_DLL` variable selects a staged
helper while another process still holds the canonical DLL. Native pending-hook
cases skip explicitly if the extension is absent; those skips are not a native
validation result. The measured run used a new staged DLL and had no skips.
The existing live emulator DLL was not replaced during this validation.

This change adds no HLE, guessed hardware behavior, firmware patch or CPU timing
policy. Full firmware/LG regression and packaged builds belong to the enclosing
integration checkpoint; these focused results do not substitute for them.
