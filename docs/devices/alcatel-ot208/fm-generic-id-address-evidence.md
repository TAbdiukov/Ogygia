# Final generic FM ID address failure

This is a default-off narrow extension of the user-approved unresponsive FM
startup interface. At constructor wiring, the actual whole-phone run has not reached
this generic probe. Its caller/stack requirements are predictions from native
instructions plus isolated execution, to be checked against runtime before
selection. Physical pin levels and tuner identity/presence remain UNKNOWN.

## Native evidence

CONFIRMED binary: `081A54F4` initializes its local ID byte toFA and its absence
result toFF. After the earlier FM initialization, `08122FA4` calls `08122E00`.
That function initializes a separate output byte to0, requests register06 at
address20 with one received byte, then copies the output byte to its caller.

`081907BC` is a separate generic two-wire implementation. Its address call at
`08190804` enters `081AAAE4`, whose pin literals `08231B78/79` areAD/AE
(GPIO45/46 with the driver's tag bit). It sends address20 MSB-first and calls
the GPIO getter with saved return`081AAB3B`. A nonzero acknowledgment result
branches through the native STOP function `08100D90`, increments retry count
and retries while that count is at most5. There are six actual attempts. The
address-failure path never reaches the receive-byte function`081AAA8C`; the
initialized destination byte remains0. Mutex release and the final return
follow afterward. No tuner register byte is supplied by the emulator.

The original-image C was searched as supporting evidence. Invariant prefixes
match generic reader`sub_190A60` (C around line428583) and byte transmitter
`sub_1AB380` (around line457423). The C agrees on the six-attempt loop, address
failure branch, STOP, conditional receive loop and direct GPIO sample. Its
addresses differ from the unlocked image; executed unlocked instructions remain
authoritative. No reference C is compiled.

The later native wrapper compares its resulting ID with80. Other values keep
the firmware's own FF absence result. Native code at`08079A58` stores that
result to657C. This is a conditional static prediction until actual execution;
the prepared model does not write the ID buffer, absence flag or return value.

## Guard boundary

`VirtualFMIDNoAck` is disabled by default. It requires all375 earlier native
FM startup requests (2625 address failures) to be complete under the separate
authoritative legacy model, preserving that model's counters and records.
Its own six samples have independent monotonic records.

It delegates earlier legacy calls and admits only DIN3 H16 at`080E35FC` with
saved return`081AAB3B`. It validates the native MMI task registration, exact
register06/one-byte request, acquired native mutex state, expected saved caller
chain and native retry counter0..5. These frame requirements are deliberately
strict and still await actual-arrival comparison. Each sample requires fresh
GPIO-write epochs and all28 real generic address20/release/clock stores; it
cannot reuse the legacy transmitter's different waveform.

The representative4000 supplies only virtual GPIO46=1 at the address
acknowledgment phase. The exact six native extraction PCs discard all other
fifteen unknown DIN3 lanes, leaving R0=1 and CPSR33. The guard permits no guest
or device write before that boundary. It provides no successful address
response, tuner byte, GPIO input latch, firmware patch or RTOS substitution.
Generic DIN3 reads and all other callers remain diagnostic.

Constructor callbacks are `memory_read`, `registers`, `gpio_snapshot`,
`mmio_history`, and `legacy_snapshot`; prefer the legacy model's compact
`trace_snapshot`. Machine routing must place this guard before the legacy FM
guard, which otherwise diagnoses its exhausted request budget at the same
address/PC. A pending sequence must also receive normal write preflight and
instruction observation. The Machine now constructs this separate guard under
the existing explicit `fm_serial_policy=virtual-no-ack` selection, after the
legacy model's two finite startup extensions. It binds the actual legacy
`trace_snapshot`, actual GPIO snapshot and dedicated GPIO access history.
Strict policy constructs neither FM input owner. Wiring supplies no admission:
the exact frame, waveform and complete375/2625 legacy proof must pass first.

## Checks

Configured component validation runs with the external unlocked image. The
native loop fixture declares an already-acquired ordinary software lock and
starts at`081907FE`, after the generic driver's prefix. It executes all six
actual address transmissions, masks, failure branches, STOP calls and retry
increments with unchanged ROM and no callee stubs. It stops at`08190834`, before
native mutex release, and therefore does not claim a full driver return or
whole-phone boot. No receive-byte path runs and no store touches the initialized
ID output byte. An exhaustive native differential checks all32768 combinations
of the other DIN3 bits, preserving the generic saved return and converging to
the same extracted value and flags. Pure checks reject stale legacy history,
wrong frame/counter/buffer/pins/code, old waveforms and escaped pending values.

`tests/test_ot208_fm_id_integration.py` checks real constructor selection and
bindings, rejects the unproved initial Machine frame before any input, then
executes the same six-attempt fragment through actual Machine instruction
gates and GPIO-history callbacks. An explicitly labelled test double supplies
only the earlier legacy epoch; independent RAM describes the already-acquired
native lock. Incomplete legacy counts or a pending legacy sequence stop before
the first input. Pending native extraction blocks another device's write before
mutation. This remains isolated fragment evidence, not actual whole-phone
generic-ID arrival or GUI acceptance.

Validation with the external unlocked package: eight new Machine integration
checks pass. The existing FM constructor/routing and prepared generic-ID
component suites add36 passing checks, including the six-attempt native loop
and exhaustive32768-lane differential. No supplied image or reference C is
added to the repository.
