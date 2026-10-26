# Native factory policy slots

The supported image uses two persistent policy slots in lower NOR, separate
from the native 54-sector volume. Their writable interval is exactly
`[0x02FE8000,0x02FF8000)`: two 32-KiB slots at `02FE8000` and `02FF0000`.
The emulator models this recovered software geometry as **virtual policy**.
Physical chip geometry, locking and timing remain unknown.

## Original software evidence, 27 October 2026

The external raw image is 16 MiB, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Reference C was used only to navigate the original binary; it was not compiled.

Original `B36750` bounds a queued operation 9 payload to `0x7FFC` bytes.
`B3670C` constructs `{base, stride=0x8000, count=2}` and calls the native
unlock implementation through `033C12F0`. That original copied implementation
at `0003C900` sends `FF/60/D0/FF` at each slot base. Its 0x36 bytes match raw
`7FFD2C` / lower-NOR `02FFFD2C`, SHA-256
`efb0a5613aa8700134ff0a91b30d19587962bcc2ce684957f32b1a2b13d665bb`.

Original `B367F6` selects slot 0 unless its signature at `02FEFFFE` is
`D0D0`; otherwise it selects slot 1. It programs the selected signature at
slot+`7FFE`, marker byte at slot+`7FFC`, and payload at the slot base. The
marker progresses `FE → FC → F0`; the byte at+`7FFD` remains outside that
marker write. Between `FC` and `F0`, `B7026C` erases the other slot through
the original writer's `FF/20/D0` sequence. Reader `B367AA` enforces the same
`7FFC` bound and chooses the first slot with a `D0D0` signature. The supplied
image initially has a valid `F0/D0D0` marker/signature in slot 1.

The original writer at `0003C500` matches raw `7FF92C` / lower-NOR
`02FFF92C`. The erase sequence at `0003C642` matches raw `7FFA6E` /
`02FFFA6E`. These original instructions remain outside the writable interval.
The adjacent loader source `[02FF8000,02FF9608)` and factory/code tail,
including the original FT17 code near `02FFF844`, retain immutable backing.

Ignored native evidence under `clock-validation-20261027/` includes
`factory-policy-q2000-repro-001/`: native operation 9 receives payload
`03013EC0`, length `5F3`, unlocks both slot bases and attempts to program
`D0D0` at `02FEFFFE`. The previous volume-only model returns protection
status `92`; original code then calls `B355B4(4)`, logs event 12/tag `B44C`,
sets storage error state 2 and clears storage-ready byte `03161598`.
The later task 5001 SDK write, handle `501A`, receives status `13` at the
original `B34FE0` not-ready gate, returns `10003C00` and enters flagged error
diagnostics. This chain explains why allowing the original byte-lane load
alone did not restore usable startup. It does not authorize a manufactured
success return, storage-ready write or fatal-reset timer cancellation.

## Persistence and archive boundaries

Normal volume unlock units remain 0–53. Factory unlock units 64 and 65 name the
two 32-KiB slots independently; container sector 63 is not an unlock unit.
Committed sector 63 is stored as one 128-KiB delta record, with its prefix
`[02FE0000,02FE8000)` and suffix `[02FF8000,03000000)` required to match the
original image exactly. The full-battery projection remains a separate
immutable host view outside the slots.

Factory programs and erases use the existing owned command, status,
one-to-zero program, tick-completion, suspension, read-only and durable-file
rules. A completed durable operation updates the backed ARRAY projection
through a constructor-owned host observer and owner attachment. Both are
excluded from archives, and either supplied attachment is rejected before
memory preparation. Restoration validates saved ARRAY bytes against the committed
projection before rebuilding host bookkeeping; it does not repair a modified
saved view.

The current policies are `ot756-status-volume-factory-slots-v2` and
`ot756-protected-nor-tail-factory-array-retry-v6`. The complete pre-factory
identity is appended after the unchanged historical catalog. Old identities
may retain genuine protected-error status, but cannot carry factory sector
deltas, factory unlock units, pending factory work or changed factory ARRAY
bytes. These checks run before saved memory is prepared. Portable NVRAM
decodes a complete 8-MiB bank and validates every protected hole and boundary;
only volume and bounded factory bytes can differ.

A separate comparison against the frozen pre-factory runtime verifies exact
catalog prefixes for all 16 combinations of external processor, battery,
sound and clock policies. With processor and sound enabled, legacy identities
increase from 21 to 22 and corrected-clock identities from 3 to 4. With sound
enabled and processor unavailable, those counts increase from 31 to 32 and
from 2 to 3. The added entry is always the complete preceding current identity;
the comparison executes no guest instructions.

Focused factory state/NVRAM validation passes 45 cases with external OT-756
firmware configured, no failures or skips, in 42.96 seconds. This includes the
retained portable storage unit tests. Its report is
`factory-state-nvram-focused-002.xml`; the preceding failed fixture batch is
preserved separately. Retained camera, sound, clock-grid, archive and OT-756
portable-runtime checks add 99 passes in 183.13 seconds. That batch's nine
LG/OT-715 skips are then covered by a separate cross-device portable-runtime
run with all three external firmware paths configured: 13 passes, no skips,
in 34.11 seconds (four OT-756 cases overlap). Four additional current/historical
archive cases reject supplied host callback/owner attachments in 11.13 seconds,
with no failures or skips. Thus 157 distinct selected cases passed across these
batches.

The separate flash/execute selection covers 158 distinct cases. Its first
149-pass/9-failure batch exposed stale host-only constructor fixtures; the
repaired 69-case subset closes those nine cases without changing their owner
checks. Eleven commit-owner checks prove that a replaced host attachment cannot
publish or persist a completion. Another 120 NOR-property/general byte-lane
archive checks pass with external firmware configured and no skips.

Native pre-error checkpoint continuation then completes two original operation9
updates normally, at Q3081 and Q4057, returning zero through the actual
`B6F176` caller with matching task and stack. Both other-slot erase calls and
actual `20/D0` transitions are observed. The final durable slot 0 is erased;
slot 1 contains the exact 1523-byte native payload and `F0/D0D0` marker.
Protected prefix/suffix bytes remain original, storage stays ready, and no
`B355B4` error callback occurs. The immutable ignored
`factory-native-closure-prefix.json` has SHA-256
`9ac40a06f5ff107e794d6abd1b0c52ae2b173127c6a80d469282b4abe61fb1b0`.
It records the bounded raw-command prefix honestly: the second payload exceeds
that prefix, while its erase, normal return and complete disk readback have
independent evidence. Native Home, fresh boot and the corrected-clock lifecycle
remain separate validation gates.
