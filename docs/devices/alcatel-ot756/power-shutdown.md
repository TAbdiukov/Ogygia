# OT-756 shutdown caller contract

The original power leaf accepts its binary-verified normal cleanup caller
as well as the existing cold-start caller. Fourteen controlled native cases
execute the actual normal caller's final BL and the complete power leaf.
They declare the preceding cleanup complete. A physical power-key route,
whole normal cleanup, shutdown storage flush and subsequent cold reopen were
**NOT_RUN in this caller-contract batch**. Later [normal cleanup and physical
End-key evidence](runtime-errors-and-power.md) establishes those specific shutdown
routes. [Corrected-clock lifecycle stages](clock-lifecycle-2026-10-27.md) have
their own scope; this fragment check is not full lifecycle acceptance.

## Original instructions and virtual completion

**CONFIRMED — BINARY:** the supported external image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Original Thumb cleanup `[0x03B39D7C,0x03B39E34)` ends with BL at
`03B39E2E` to `03B42790`, producing entry LR `03B39E33`. Its separately
consumed literals `[0x03B39EA0,0x03B39EA4)` and
`[0x03B39EAC,0x03B39EB0)` contain `00005570` and `00005580`.
These upper ROM spans map to raw offsets by subtracting `03000000` within
the pinned ROM mapping `[03800000,04000000)`.

The unchanged power leaf `[03B42790,03B427B4)` pushes
`{r4,r5,r7,lr}` into a 16-byte frame, acquires its native gate, writes
halfword command `10` at `03B4279A`, executes original delay `BB9BEE`,
releases its gate, polls halfword STATUS at `03B427A6`, writes command1
at `03B427AE`, then reaches its own terminal loop at `03B427B0`.
The delay's nested BL leaves live LR `03BB9C01`; the saved leaf-frame LR
continues to identify the caller.

**VIRTUAL POLICY:** [PowerControl](../../../src/ot756/power.py) completes
preparation after two ordinary raw ticks. STATUS bit1 remains busy before
completion. Command1 requires a subsequent native zero-busy observation.
Neither the two-tick delay nor this status meaning is a recovered physical
power-controller specification. The endpoint does not skip the native delay,
poll, gate operations or terminal branch.

The [returning command-pulse helpers](power-command-pulse.md) retain their
separate contract. Supporting the normal caller does not add a general
command1 service or STATUS readback for other callers.

## Ownership and state

PREPARE requires exact original halfword context, Thumb/SVC execution, native
R4/R5 and initialization ownership, aligned writable frame and native gate
depth. Its live LR must equal the saved LR at `SP+12`, and must be one of
the two verified caller returns: cold `03B48A05` or normal `03B39E33`.
The normal route additionally verifies the complete preceding cleanup body
and both consumed literals. Poll and OFF retain their existing exact PC/LR,
SP, register, gate-depth and causal completion checks.

There are no new saved fields, profile switches or archive identities. The
owner remains `{sp, entry_gate_depth}`; validation derives the allowed caller
from its retained native frame. The existing policy identifier
`ot756-native-cold-shutdown-virtual-prepare-v1` and raw timing protocol remain
unchanged. This endpoint adds no NOR mutation, persistence operation or task
replacement. Ordinary device-time advancement remains effective while native
instructions run.

## Focused validation

The external-image checks use `OT756_FIRMWARE`; firmware is not bundled or
compiled from the reference C. The focused scope is:

- 14 new controlled cases: real final BL plus full native power leaf under
  mutable/read-only NOR; three adjacent save/load/resave continuations;
  seven atomic caller/code/literal refusals; two active-state provenance
  refusals. Source CPU/frame state, captured devices and timer counters remain
  unchanged by archives; replacement machines continue original instructions.
- 52 existing cold-power contracts, five selected startup/state cases and
  three reset/NOR-retention cases. These include retained read-only behavior
  and cancellation of unfinished NOR work by public reset.

Report093 preserves **73PASS/1FAIL/0ERROR/0SKIP** on unchanged fingerprint
`d960220d09100444ce520bfcebfaaf5d97f25a29175bdab3f24fa654863f72dd`.
All new14 and existing cold-power52 pass. Its sole failure is an old cold-reset
assertion counting generic SPI transfers after the default board-control ADC
endpoint became their owner. Actual native POWER_OFF had already been reached.

The unchanged test also fails identically against immutable runtime220 before
this power extension: native library calls8, generic transfers0, completed
native ADC transport cleanups9, ADC idle with no pending exchange, PC
`03B427B0`. The repair attributes those exchanges to `adc.calls`, retains the
minimum6 requirement, adds generic0/ADC-idle/no-pending assertions and preserves
all native OFF, Home-exclusion, storage and reset assertions.

Report095 runs **only that repaired case**, with **1PASS/0FAIL/0ERROR/0SKIP**
and unchanged final fingerprint
`aa12960690917d04b2835ac53a449c96d7da66cb2b64b533d93ec51b64769b48`.
The other73 passes were retained, not rerun under a claimed final full gate.
[Firmware regression](validation.md) records the complete suite.

## Evidence index

| Evidence | Local artifact or source | SHA-256 |
| --- | --- | --- |
| Original caller/leaf/literal proof | `hle-investigation/normal-shutdown-2026-10-24/original-shutdown-proof.json` | `ada8654f283fb25a95614647a268fe1796f5e5286082d975f09f077314a4d584` |
| Power implementation | [power.py](../../../src/ot756/power.py) | `75a9ed9631acff1ad4a2fbee00d190c77d1c9f8523157041b996fdeaf1a36b5d` |
| Controlled native cases | [test_ot756_normal_shutdown.py](../../../tests/test_ot756_normal_shutdown.py) | `24d0230b79340adc8cadce24a855adea47907a487399f46476f914e0a535a258` |
| Focused093, original failure retained | `artifacts/shared/ot756-port/focused-093-normal-shutdown.json` | `fd7952feb16e47995712a1bd5af83808e48878ab2512243f1345ced6953b8d60` |
| Immutable220 baseline failure and read-only counter signal | `hle-investigation/normal-shutdown-2026-10-24/immutable220-cold-result.json` | `c5714a45bf48825863c9bf6cc5b736021b6b69b384b05760ef8a1550d3d72206` |
| Focused095, repaired single case | `artifacts/shared/ot756-port/focused-095-cold-power-adc-owner.json` | `c79ede870091752642e816ea23ac40c68ff53544349aaf5168fc15009f83b9ec` |

The investigation paths are relative to the local ignored
`artifacts/devices/alcatel-ot756/` directory. Reports distinguish controlled
native execution from actual user-driven shutdown. No supplied firmware,
reference C, NVRAM or private capture is committed with this guide.
