# OT-756 bank-0 card timer

## Native dependency

Original-reset117 receives the test card's ATR through native source8. Its
second callback reaches original ATR-complete`03B4519E`, calls`03B41EF8`
with argument15, and stops at the halfword current-counter read`03B41F04`
from`0600900C`. This is a timer dependency of the native SIM state machine,
not an absent-card response. See [SIM evidence](sim-card.md#native117-inserted-reset-reaches-atr-completion).

**CONFIRMED — binary expectations:**

| Original instructions | Software behavior |
| --- | --- |
| `03B41D3C` initializer | Bank0 receives control83; bank1/2 receive separate initialization. No bank0 reload/current write is proved. |
| `03B41EF8..03B41F28` | Read current before clock-on; subtract3×argument modulo65536, program compare B, enable/mode bits4000/3000, then request shared clock5. |
| `03B420B0` source21 handler | Read one status snapshot; service A mask02 then B mask04 independently. Both paths can run for simultaneous causes. |
| A service | Rewrite compare A or disable its channel; short/out-of-range remaining distance is clamped to decimal10 (`CMP/MOVS #0xA` at`03B4215E/62`). |
| B service | Clear bits12..14 before invoking original callback`03B45226`. |
| `03B41E76` | Request clock5 off when no bank A/B active bits remain. |

Register values and addresses above are hexadecimal. Source/clock/bank indices,
argument15, multiplier3 and clamp10 are decimal. These observations support a **STRONG INFERENCE** of a
16-bit down-counter and channel compares. Physical reset count, prescaler,
clock rate, latch acknowledgement and all bank1/2 active modes remain UNKNOWN.
Code storage/execution mapping is in [timer evidence](timer-evidence.md).

## Bounded virtual policy

`ot756-gated-bank0-downcounter-compare-v2` models bank0 only. Zero initial
count, three bank counts per32 raw board ticks, and channel acknowledgement
are explicit **virtual policy**. The ratio preserves a rational phase across
small epochs; clock5 off freezes both phase and count. Host elapsed time,
reads, interrupt masks and requested CPU work do not create ticks. With the
current32-tick diagnostic opportunity, argument15 produces a45-count deadline
after15 gated opportunities; this is not physical clock calibration.

Current/status are halfword registers. Compare A/B keep separate immutable arm
receipts and modular deadlines; a target equal to current selects the next full
65536-count wrap. Skipping equality during a large epoch still detects expiry.
Expiry also requires a later native instruction entry and positive epoch after
arming. Status masks02/04 and source21 retain the cause across controller masks
and stopped clocks. A compare rewrite or explicit channel disable acknowledges
only that channel. Reads never acknowledge. Exceptions use native vectors.

Known running bank0 mode83 is supported without an explicit bank0 reload write.
Unknown reload interpretation, other running modes and active bank1/2 clocks
stop diagnostically. Their ordinary stored configuration is not a running
timer implementation. Uninitialized standalone free-counter use is independent.

States retain gated ticks/fraction, channel receipts, latched status, existing
free-counter epochs and interrupt ownership. The fresh host attachment is
excluded and cannot be restored from an archive. Dedicated schema/alias,
feasible arm-time, clock and cause checks precede RAM preparation. Historical
omission is limited to clock5 off, no active compares and no21/22/23 owner or
cause. The exact24/13 historical identity prefixes remain intact; one preceding
complete core is appended, giving25/14. Loading does not observe time, arm a
timer, assert an IRQ or modify guest memory.

## Validation

**173 distinct selected checks pass**, with no skipped or unresolved failed
identity. This is focused coverage; full repository regression remains deferred.
The final union is035:5,036:10+17,037:88+2 and038:51. The27 runtime cases
exercise original programming and the full controlled handler, separate A/B
acknowledgement, clock/fraction preservation, wrap crossing, read purity,
retirement fences and current archives.037 adds36 state cases and54 retained
timer cases;038 covers historical catalogs and representative archives.

Reports live under ignored `artifacts/shared/ot756-port/`. Each JSON records
the exact Python/pytest command, explicit selectors, external firmware path,
source pins and original result; the associated XML supplies check identities.
All commands use `-p no:faulthandler`. Historical selectors are retained in
those reports rather than expanded into a full-regression command here.

| Report basename (`.json`) | Original result | SHA256 |
| --- | --- | --- |
| `board-profile-focused-20261023-035` | 5PASS | `7e65684786565a7a15f5283101ca18cafa4ee0dd8d8d1b73ecc51fd2aeb98fb3` |
| `timer-bank0-focused-20261023-036` | 2PASS/1FAIL | `16b83c625137d860e99ee171e0981ef0fe35f2a8a6c94656eddbff54e517034e` |
| `timer-bank0-focused-20261023-036-r2` | 10PASS/1FAIL | `092597da13dc48ad818c8db59ab7371a1858d977eab566a843e5330bf101d97d` |
| `timer-bank0-focused-20261023-036-r3` | 17PASS | `eaf4d3ee7e2605ae7c16f58fef1df98a28e4bc5cfcfe9c53854699f2d1eef518` |
| `timer-bank-state-focused-20261023-037` | 88PASS/2FAIL | `8d7096689ff56081b35342543e63ce9dc0fdd16040c361e5a1144445a9e7ea3f` |
| `timer-bank-state-focused-20261023-037-r2` | 2PASS | `f27df7ece2b2a57ddbae445deb8b4002d3a84bc1c5e3b24b2d475a8092eb7bea` |
| `timer-historical-state-focused-20261023-038` | 51PASS | `e0d4a0ab1bf2de45ab53521f1fc8a386f7d436de2dd9fd5d4b4d65c7e824202c` |

Original failures remain preserved. The controlled handler's null callback
enters original diagnostic code rather than returning; the fixture now declares
the existing native `03BB9A6F` callback (`BX LR`), without a host return hook.
036-r2 then failed only on a nonexistent fixture cleanup method after successful
archive/handler assertions. The corrected remaining17 cases and exactly two
failed037 continuations pass. No production change was needed for either
fixture repair, and repeated identities are counted once.

Every report's before/after executable/test fingerprint is unchanged within
that run.035/036/037/038 use
`9c45b99d9b463e2d8667e2e7b41bc744ac35ae7b5eefef5dd0ebd91e41cd3306`;
036-r2/037-r2 use
`f4c320448b3ca8097ec34b4e6851778352cf71ea57228163cb4aff6fc36170e0`;
036-r3 uses
`f97c2add1562e0cebc6223bf38e56c9b1301dff76a65ca43fb30d87dc5543209`.
The split reflects the two fixture repairs. Production SHA256 values remain:

- `src/ot756/timers.py`: `8c4c50388700224d8f88a4d80c44f302431f5f3a8fd16669f3ef3f8104d0e7a3`.
- `src/ot756/state.py`: `78dc4147d2b833e21f79a9be9f3fbc0337de60df48880bd6838dea2e2a5592f3`.
- `src/ot756/board.py`: `6af89d1ab734a71e703ba4dae2579be58a3e162dd8b717f794ebe8f5522e98ef`.

The XML union audit is ignored
`hle-investigation/timer-bank0-2026-10-23/focused-distinct-audit.json`
under `artifacts/devices/alcatel-ot756/`, SHA256
`0e3bcdc91b23d3b2a57e9f5104252eb3d213513b85c479d41164c3bddf6addbe`.
It records173 distinct passing identities and no unclosed failure.

Follow-up039 passes nine representative cases after nine passive test observers
exclude only the fresh `_machine` host attachment from deep copies. All three
new bank fields and every original assertion remain included.040 passes seven
registry checks across all registered devices after the capability metadata
update. The timer batch therefore covers **189 distinct selected identities**;
neither follow-up is full firmware regression. Exact commands and fingerprints
are in`timer-host-observers-focused-20261023-039.json` and
`timer-definition-focused-20261023-040.json`.039 SHA256 is
`81945d36690ac1b15fe878a3fb5c6d35b949b8627bde1338f7590b1b0e6e3503`.
040 SHA256 is`4170b705fae5876b2723faf42e5d8d61052cdd4b274be2bb67556f33ef54c61c`;
its final metadata tree is
`e94b754023174e595928614090192030eeb909e8bbd3cf9fd93b8acfcd9cd650`.

## Native118: timer delivery and SIM file access

**CONFIRMED — ordinary saved-reset continuation with HLE.** Normal117p32 load
preserves CPU/work and inserted-card state; no reset, presence change or guest
event is supplied. The firmware passes the original current read, consumes both
ATR bytes and visits the bank0 handler129 times. The first eight are explicitly
correlated with actual source21 dispatch.
The first eight observed status words are04 and each handler returns natively
to low214/218. The observer does not capture their outer2B8 successor, so a
complete architectural IRQ21 return is **UNVERIFIED**; native nesting can leave
that conservative observer incomplete. All eight tracked card IRQ8 rows do
complete their original interrupted-register/CPSR return.

The shared card records94 commands,128 transmitted bursts,1120 retired byte
events and one reset. Original firmware reads13 files, including IMSI, language,
service table, operator display and three SMS records; no APDU/header/RX bytes
remain pending. This establishes native card communication beyond ATR under
the virtual policy. It does not establish network registration or Home.

The whole run is **FAIL1**,106738Q/23633719 instruction entries/3897 IRQ entries.
Its next stop is source1 halfword read`06004010` at original`00016E3A`,
SP`0003C27C`, LR`00000214`, Thumb/SVC CPSR`60000033`. The current guard expects
a canonical nonnested frame; actual nested geometry still needs passive proof.
The LCD retains the camera-themed boot-animation frame, SHA256
`f0f8a63587241268f947f9872833effda21a1e68cc22417a92019e1e9871d02f`.
No finalization or observer errors occur; all hooks are removed.

Ignored`native-sim-resume-118/run-manifest.json` SHA256 is
`09bcdbddf8b9b7d231ca098713fe77884da2e76f25b135adbe3f139d15706d0c`.
Its unchanged executable/test fingerprint is the final`f97c2add…` tree above.
The closed trace contains458 records, including94 commands/94 responses;
the shared Trace's per-key suppression remains active. Latest safe118p74
is105992Q, archive SHA256
`bc43eca7b36bac7af005042cd4bfbe8885d937c5f3f5b90305baff52b8a80de3`,
sidecar`f6adfa439b5e919ebb1a07cf0b2aa981b380a2b5eed7f39636f031f845217190`.

Reproduce with the reviewed ignored runner and exact source checkpoint:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/sim-production-candidate-2026-10-23/run_native_sim_resume.py resume $env:OT756_FIRMWARE --archive artifacts/devices/alcatel-ot756/native-sim-reset-117/progress-0032.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-sim-reset-117/progress-0032.json --output artifacts/devices/alcatel-ot756/native-sim-reproduction-new --max-quanta 100000 --progress-every 1000 --lcd-capture --trace bootstrap,assertion,cpu,external_link,sim,card_channel
```

This is local investigation tooling, not a packaged dependency. The public
[SIM launch and NOR-only persistence procedure](sim-card.md#reproduction-and-remaining-acceptance)
remain separate. Full repository regression remains deferred.

## Passive119: next nested source1 boundary

Normal118p74 continuation reproduces exactly the same stop/work as118. A passive
pre-FIRST hook confirms native depth2 and PUSH words`2D35,1,06002800,214` at
`3C27C`. The immediate52-byte ARM frame occupies`[3C28C,3C2C0)` with saved
CPSR33, return PC`03B44DC6` and LR`03B45231`: source1 preempts the original
bank21 callback. Root TCB`1B7C` and its separate task frame`03154A8C` remain
intact. CPU/work/clock/IRQ/RAM comparisons prove the observation changed none
of them; no MMIO read, synthetic frame or callback is supplied. The original
Trap remains, with no finalization errors. Ignored
`native-source1-entry-119/source1-frame-probe.json` SHA256 is
`5f4c945e8fd919c28840d0a7e834454350f38f00f5e08f166a2dd23c334ebfe4`.
This identifies the next bounded context extension; it does not pass that guard.

The later [Source1 family extension](source1-nesting.md) passes that actual
depth2 status transaction in120 and continues20000Q without a trap. Native
card commands and NOR compaction continue; the camera frame remains. Home is
not reached, and whole120 is BUDGET_EXHAUSTED2 rather than a boot pass.
