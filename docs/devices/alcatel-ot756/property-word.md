# OT-756 property-word input

## Current general halfword service

Policy `ot756-general-f804-halfword-input-v2` supplies the configured optional
`virtual_property_word` at exactly `0x0600F804`, width2. It accepts ordinary
callers, tasks, stack depths, CPU modes and interrupt-gate depths. Admission
checks the supported external image, remapped address domain, typed endpoint,
Board/library/profile ownership, and absence of an unfinished assist or active
bus transaction. It reads no caller frame or task metadata. The value remains
virtual data: its physical identity is unknown, and it is not an RNG, status,
ready bit, acknowledgement or time source. Writes and other widths/offsets
remain unsupported. No mutable component fields were added.

Memory-import policy `ot756-memory-imports-general-abi-v11` also permits this
owned endpoint as the source of one `move16` halfword. Other MMIO copy extents
remain unsupported. Preparation reads only the idempotent endpoint to bind an
exact uint16 `input_word`; completion re-proves the CPU, destination, endpoint,
profile value and transaction guards before one Board halfword read. It checks
that bus value against the bound word before writing RAM or returning. The
temporary word is excluded from retired import history, whose schema remains
unchanged. Zero-length imports still perform no source access, including when
this optional input is disabled.

Original `[03B5FC16,03B5FC80)` establishes a second consumer independently of
the historical task1002 route. Literal `03B89BEE` supplies bytes `9C53` at+6 and
`98AB0006` at+8. The native byte loads and XOR produce `04F80006`, the
little-endian address `0600F804`. Native `03B5FC76` sets count1 and
`03B5FC7C` calls `03B1B1C8`, reaching copied import `10EA6` with LR`03B5FC81`.
This is original binary evidence for the address and halfword width, not a
guess about hardware identity. The external image SHA-256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

Normal continuation098 reached this exact source/count from a full-battery
checkpoint and stopped at the former RAM-only source guard: SP`0314F9D8`,
destination`0314F9E4`, source`0600F804`, count1. Its historical whole-run FAIL
is preserved under `artifacts/devices/alcatel-ot756/native-nosim-resume-098/`.
The displayed camera artwork was identified by the user as the beginning of
the native boot animation; it is not evidence of Home or No-SIM output. The
new focused native fragment stops at `03B5FC80`, before the later material and
hash call. Post-fix native progress is recorded separately; this endpoint alone
does not establish a No-SIM or complete integrity result.

Focused validation covers **97 distinct passing checks**:24 new endpoint/copy
checks,30 migrated property checks and43 retained general memory-ABI checks.
Initial `f804-general-input-focused-20261023-001` recorded96PASS/1FAIL; its
single new fixture tried to pause at an import already owned by the earlier
Machine hook. The fixture now observes and delegates preparation transparently
while normal execution reaches `03B5FC80`. Rerun `...-001-r2` ran only that
node and passed. Both replacement-archive cases passed in the initial run;
no production change was made for the fixture repair.

Reports remain under `artifacts/shared/ot756-port/`. The scoped union is
`artifacts/devices/alcatel-ot756/hle-investigation/f804-general-input-2026-10-23/validation-union.json`,
SHA-256 `a68340d0cac1ac877cc38c6dd96ca92de105a73d752162c2fbc7c1d6723010dd`.
Global fingerprints changed during concurrent work; the endpoint, ROM service,
state source and retained selected modules stayed unchanged. The intentional
fixture repair and concurrent state-fixture metadata edits are preserved in
the audit. Full regression remains deferred.

## Historical v1 evidence

Status: the optional input has30 focused component cases plus7 selected
integration checks PASS. Fresh original-reset continuation002 completes the
first property's native consumer and then FAILS at a separate serial contract.
Home and native No-SIM output were unproved in those runs. Later
[Home acceptance](home-acceptance.md) has separate evidence; historical001's
F804 failure and the committed M3 result remain unchanged.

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
Home, input, gameplay, settings and packaging were outside this continuation's
acceptance; [compatibility status](OT756_STATUS.md) links their separate results
and limitations.

Source: `src/ot756/property_word.py`, profile/Board/CLI/state integration and
`tests/test_ot756_property_word.py`. The external image/reference C/runtime
artifacts remain outside commits; the reference C is not compiled.
