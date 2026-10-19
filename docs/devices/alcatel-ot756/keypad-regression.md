# OT-756 keypad regression closure — 2026-10-19

The requested layout is pushed in `8bf26fc`: **Call / End (alt)** has its own
bottom row, below the numeric keypad. Accept and Deny retain an empty center
cell. This is host placement; the extra contact's fitted physical location
remains unknown. The previous explicit instruction to skip testing was
superseded by the user's request for a full run and repairs of any failures.

## Full repository attempt

All three external firmware inputs were configured and independently checked:

| Variable | Bytes | SHA-256 |
| --- | ---: | --- |
| `W5200_FIRMWARE` | 4,896,900 | `a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed` |
| `OT715_FIRMWARE` | 6,291,456 | `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462` |
| `OT756_FIRMWARE` | 16,777,216 | `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880` |

The reviewed ignored wrapper invokes the complete configured `tests` roster:

```powershell
$env:W5200_FIRMWARE='C:\firmware\W5200P16_7_V309_040827.bif'
$env:OT715_FIRMWARE='C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
$env:OT756_FIRMWARE='C:\firmware\OT756\TH4_010_KT18EK00_355178001642896_TH42V-3EALRU1_full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -n 4 --dist=loadfile --junitxml=artifacts/shared/ot756-port/ot756-keypad-full-20261019-001.xml -q
```

**FAIL: 12,678 passed, 5 failed, 34 skipped, 0 errors; 12,717 total.**
Pytest console time is 2472.02 seconds; wrapper host time is
2474.578084399982 seconds. Both identities are clean revision
`8bf26fcec517c74e96d9730ef689b7faf0181c62`, with unchanged source/test/config
fingerprint `4ae0222bd6da7bbe3fa903cee19bf688840c21310032f02cdc2453328b861010`.

The five failures expose stale test doubles:

- Four parameterizations of
  `test_cli_optional_local_observer_does_not_change_guest_result_or_default_route`
  in `tests/test_ot756_native_m3_tool.py` omit `dsp_mailbox`,
  `card_channel_config` and `error_log_timestamp` from the fake machine summary.
  All fail first at `cli.py`'s required `summary['dsp_mailbox']` lookup. The real
  machine provides all three. Repair adds distinct fixture markers and checks
  their preservation in both summary and manifest, retaining every existing
  observer/default-route assertion.
- `test_strict_board_preserves_width_and_never_uses_write_as_ready` in
  `tests/test_ot756_machine.py` supplies no CPU adapter. Mailbox dispatch now
  reads PC before deciding ownership, so the fake raises `AttributeError`
  instead of the expected diagnostic `Trap`. Repair supplies only the unrelated
  PC used by its existing diagnostic context. Width and no-ready assertions
  remain in place.

Production execution, device policies and success/error assertions are not
relaxed by these fixture repairs.

The 34 skips are **23 optional native-export checks** (17 pending-group,
6 sparse-code), **8 Windows privileged-symlink checks**, and **3 module
collection skips because NumPy is unavailable**:
`test_ot715_c_sound_analysis`, `test_ot715_percussion_comparison` and
`test_ot715_ringtone_comparison`. No skip is caused by a missing firmware image.
The LG native Composer preview/stop/repeat/cleanup case passes, with JUnit
test-case time 301.797 seconds. Optional acoustic comparisons remain unverified.

Ignored evidence: `artifacts/shared/ot756-port/ot756-keypad-full-20261019-001`
with `.json`, `.log` and `.xml`, plus
`artifacts/shared/ot756-keypad-regression-2026-10-19/full-summary.json`.
The raw full result remains **FAIL**; a subsequent focused pass does not
rewrite it into a clean full-suite pass.

## Affected-case repair check

**PASS: all 5 originally failing cases; 0 failures/errors/skips.** With the
same three external firmware variables configured, run:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_native_m3_tool.py::test_cli_optional_local_observer_does_not_change_guest_result_or_default_route tests/test_ot756_machine.py::test_strict_board_preserves_width_and_never_uses_write_as_ready --junitxml=artifacts/shared/ot756-port/ot756-keypad-repair-20261019-001.xml -q
```

Console time is 1.00 seconds; wrapper host time is 1.6490925999823958 seconds.
Before/after fingerprints are identical:
`93d96af21a972321d29c4ab940b6ae8ec90660d5f61e66090f709981ab443af8`.
The parent is `8bf26fc` with the two test repairs and evidence-only definition
metadata dirty; production source is unchanged. This is four observer cases
plus one strict-board case, not the complete two modules or another full run.
Ignored report/log/XML use prefix
`artifacts/shared/ot756-port/ot756-keypad-repair-20261019-001`.

The user requested rerunning the specific failures. That closes their repair
checks; **no second full run or clean full-suite pass is claimed**. Subsequent
changes in this batch are documentation only and do not alter that tested
source/test/config fingerprint. The final documentation revision is the
commit containing this record, separate from the tested parent/dirty identity.
Final static review resolves all 285 relative file links in eight changed
Markdown files, parses the definition/ledger JSON, and confirms the same
`93d96af2…` fingerprint after documentation edits. Both fixture diffs retain
their original assertions; added assertions check preserved summary ownership
and unchanged mailbox state.

## Host-only keypad check

**PASS: 18 checks, zero failures.** A separate SDL dummy-video/audio fixture
constructs, presents and closes the actual `OT756Window`, `OT756HostKeyMap` and
`Keypad`. It verifies the bottom full-width alternate row, empty call-key
center cell, 24 unique controls, gray/green/red icons, label fit, Phone/Original
physical numpad mappings with Num Lock on/off, independent manual/host and
mouse/keyboard contact ownership, focus release and close cleanup.

Fixture body time is 0.1001992 seconds. This uses a synthetic sparse matrix
object and synthetic solid RGB LCD image: **no firmware is loaded and no native
CPU executes**. It is not an LCD capture, key admission, menu, SIM or boot pass.
Windowed reset/save/load acceptance remains unverified. The fixture's synthetic
image-identity assertion is not binary evidence.

Ignored report:
`artifacts/shared/ot756-keypad-regression-2026-10-19/host-smoke/report.json`,
SHA-256 `63da9b997f09ecd9c26b708eb570c889ba11af1052be9cc6ef6f62fbd5c07dee`;
script SHA-256
`eaada038488eee43d781cf3f81d4d856d329dddcfb55fcb72bda87d2ea29d4a9`.

M4 remains partial; M5/native keypad IRQ acknowledgement, No-SIM, SIM insertion,
Home, gameplay and settings durability are not established by this regression
work. G1 has no clean full-suite pass; G2/G3 remain unexecuted acceptance gates.
