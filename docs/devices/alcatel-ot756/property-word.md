# Task1002 property-word input

Status: the optional input has30 focused component cases plus7 selected
integration checks PASS. Fresh original-reset continuation002 completes the
first property's native consumer and then FAILS at a separate serial contract.
Home and native No-SIM output remain unproved. Historical001's F804 failure
and the committed M3 result remain unchanged.

Confidence: **TENTATIVE — MODEL_POLICY** for the virtual data value and its
physical meaning; **CONFIRMED — BINARY** for the read/consumer; and
**CONFIRMED — NATIVE_RUN_WITH_HLE / PASSIVE_OBSERVER** for002's bounded native
continuation. Controlled fixtures use synthetic task/frame prerequisites and
are separate from original reset.

## Native input and policy

Original task1002 calls CD6FA4 through CD7064. Its first material input is
CD7EC8→CDA1C8(0): CDA1D4 executes `LDRH r0,[r0,#4]` with r0=0600F800,
then CDA1DA stores that halfword on the native stack. There is no adjacent
ready/status poll or zero-is-absent branch. The later native routine allocates
and loads its factory buffer, calls the original correction algorithm, frees
the buffer and returns the resulting halfword as data.

`ot756.property_word.PropertyWordInput`, policy
`ot756-task1002-owned-f804-input-v1`, supplies one explicitly configured
halfword only at that original read. Profile field `virtual_property_word`
defaults to `null`/disabled; an enabled value must be an exact integer in
0..65535. Booleans, floats and out-of-range values are rejected. Configure it
through the model's external `--config` profile; the chosen input and runtime
profile stay outside commits. No physical identity, fuse value or reset default
is recovered by enabling this option.

The guard requires the exact supported image/current original instructions and
literals, including [03CDA1C8,03CDA238), both F800 and5F3 literals, Thumb/SVC,
PC03CDA1D4/LR03CD7ED1/SP0314F4C8, gate0 and no foreign bus transaction. The
initialized dynamic currentTCB pool slot must own the native1002 profile,
stack [0314E948,0314F5C8), entry03CD66DB and r10. Required r0/r3/r4/r5 and
sparse caller fields prove the live property/material/startup ancestry.
Inherited r1/r2/r6/r7, saved scratch words and unused stack padding stay opaque.
An ordinary pending IRQ cause is not confused with an active native handler.

Only an exact owned RomLibrary supplies the image/original-code/RAM proofs.
The endpoint returns data without changing CPU registers/flags, guest RAM,
time, IRQs, callbacks, queues, NOR or import accounting. The original LDRH and
STRH consume it. Correction, allocation, material acquisition, native hashing
and verification decisions remain firmware instructions. All writes, other
offsets and the other known F804 callers remain strict.

## Stateless restoration and validation

The component stores only its machine reference. It has no pending protocol,
receipt, counter or history: an archived original LDRH may repeat the same
idempotent input. Restoration validates graph/profile ownership without
reopening expired task or stack memory. The state configuration includes
`property_word_policy` and the profile value; a different policy or value is
rejected before replacement construction/adoption.

The30 component checks include disabled/default and exact-value types,
idempotent nonmutation, code/task/frame/gate/handler/foreign-lease rejection,
sparse reads, original wrapper/leaf PUSHs followed by LDRH/STRH, and replacement
archives before and after the load. Their native fragment stops at CDA1DC
before allocation, with no injected allocator return. Seven selected existing
CLI/default-route, board/state/reset checks pass separately in the same batch.

All37 pass with0 failures/errors/skips in23.206 JUnit seconds/24.0845639 host
seconds, with unchanged executable/test fingerprint
`5368bb0c9be9509f7f5e8c3a3c68f50a08445783315320fa56c38b14d283d741`.
The report is ignored under
`artifacts/shared/ot756-port/m4-property-word-v1-focused-001.{json,xml,log}`.
This is selected coverage, not a full regression or a sum with earlier batches.

## Fresh native continuation002

002 uses fresh writable NOR/original CPU reset, no seed or CPU/RAM archive,
P1024/ticks32/Q1000/max40000 and the same unchanged fingerprint. The passive
observer is SHA-256
`a07dd6afaf202d35f87d2d44ae4e3d91b8063f58d6450bf59cce34ad079e62d8`.
Its explicit input is the first encoder-compatible virtual candidate recorded
in ignored `input-choice.json`; compatibility with those check bytes is not
proof of the physical value or the complete native integrity target.

Twelve retained stages have matching original instruction identities,
currentTCB1FFC and no omission. Original LDRH changes only r0/PC, then original
STRH stores the configured word. Native allocation returns a nonzero buffer,
factory loading and correction execute, the corrector returns0, cleanup clears
the local buffer pointer, and CDA22C/CD6FBE return the configured halfword.
This proves the first-property path under the named virtual input. It does
not prove the later four-byte or NOR-derived nine-byte properties, their
physical interpretation, a final digest/comparison or integrity success.

Whole002 **FAILS exit1** at the existing E0/F0/EA serial owner: its unsupported
original count-wrapper return rejects the halfword06009800=0 write at
PC0001632A/LR00016327/SP0314F468/CPSR40000033. The native B4 material request
has reached copied162D8 with its own task/frame; it is not silently admitted
by the older receive-error contract. No reply, generic ready aperture or
successful serial result is supplied.

Work is32,179returnedQ/32,187,000requested/11,506,687instruction entries;
23,418imports/984,623bytes; NOR144completed/noPending remains boot metadata.
The128×160 native startup-logo capture is unchanged, SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
The independent closed-run audit is **PASS_INTEGRITY**, while its native status
stays **FAIL**; Home is NOT_PROVED and native No-SIM is NOT_OBSERVED.
Concurrent offline GPU work makes this run unsuitable as a wall-time baseline.

Ignored002 evidence is under
`artifacts/devices/alcatel-ot756/m4-property-continuation-002/`.
Property journal SHA-256:
`966b0c249f1c945da07cbf82087beeeb0e09396babf6538ad95da7dcba9860df`;
summary SHA-256:
`c1c1315302bfd12af0a8b4193457296059b29500dbe50d24ea17698a8427afc4`;
closed-run audit SHA-256:
`e8fdcd7d76a8665c5373860c31207a1b017962794161f066773422cb0383911b`.
No endpoint-only M4 milestone commit follows this continuation. Full G1,
Home, input, gameplay, settings and current packaging remain separate limits.

Source: `src/ot756/property_word.py`, profile/Board/CLI/state integration and
`tests/test_ot756_property_word.py`. The external image/reference C/runtime
artifacts remain outside commits; the reference C is not compiled.
