# Guarded analog delay resource 1118

The aligned full-reset capture stopped at tick 7293 when original function
`03C0711A` requested missing factory resource `1118`. The policy below applies
only to the exact supported OT-715 image in its default compatibility profile.
Strict OT-715 and LG W5200 are unchanged.

## Confirmed native contract

The raw image is authoritative. Its compiled tag-11 index table gives offsets
`004E`, `004F`, `0050` for fields `1117`, `1118`, `1119`, respectively: `1118`
is exactly one byte. The C representation identifies the same consumer, but
omits some native timer-handle checks.

Original `03C07142` checks timer slot 9 at `0307FF7A + 18` against `FFFF`. An
already active slot skips the lookup. Otherwise the native resource wrapper
at `03C2184A` obtains `1118`, and `03C07150` reads it with `LDRB`. The call at
`03C07156` passes slot 9, the unsigned magnitude, and event `160D` to the shared
helper `03C070DE`.

That helper explicitly compares the magnitude with zero at `03C070E6` and
branches to its original return at `03C07118` when it is zero. A nonzero value
would allocate a 20-byte message through `03C38BAE`, fill the native message
fields and submit the delayed event through `03C38DE4`, using the original
per-slot unit table. No MMIO transaction occurs on the zero branch.

The neighboring callback requests `1117` for slot 8/event `160E`. This is useful
context, but that field remains unsupported because it has not been requested
by the observed execution. No unrelated analog data is supplied.

## Provisional compatibility policy

The virtual board supplies `1118 = 00`. This deliberately disables creation of
the one delayed analog event by taking an existing native branch. Its physical
purpose and genuine factory magnitude remain **UNKNOWN**. This is not a claim
that charging, all battery events, or all analog timers are disabled. Existing
timer handles and other callers of the shared helper retain native behavior.

`AnalogDelayGuard` verifies the original consumer/helper bytes, literal pool,
unit table, resource wrappers and compiled metadata. It checks the exact field
pointer, inactive slot, native arguments and caller/stack progression before
counting the zero-return path. Nonzero data or a changed native request stops
explicitly; no result, register, branch, message, timer state or MMIO value is
replaced. The new byte occupies its existing fixed metadata extent, so it does
not shift any subsequent resource or affect the tag-13 alignment padding.

The snapshot reports loads and completed native no-schedule returns. Trace
category `hle` emits `analog_delay_disabled` only after that return is reached.
It does not mark a boot or UI milestone.

## Validation

The external-firmware tests execute the original getter, length lookup, byte
load, conditional helper and return. They check that no message allocation or
timer submission occurs, NOR instruction bytes and timer handles remain
unchanged, nonzero magnitudes are rejected without being zeroed, modified
native contracts stop, and unrelated shared-helper callers still reach their
ordinary allocator. They also cover an already active slot, strict `1117`
lookup and idempotent removal of the three owned observers.

A full-reset probe exposed a host logging error after the zero branch: the
payload name `event` collided with the real trace writer's positional argument.
The payload now uses `event_id`. Regression coverage runs the native return with
the actual `Trace` writer, with the category both enabled and filtered out. A
one-off AST scan found no other explicit duplicate trace argument names in the
OT-715 modules. The earlier no-op fixture logger did not catch this error.

No complete reset run is performed by this focused test file. Later boot
progress and any new boundary belong in `OT715_STATUS.md` after an integration
run has actually established them.
