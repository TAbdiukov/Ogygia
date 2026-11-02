# State1 failure restore of saved CALRCOUT controls

The user approved the explicit virtual calibration-failure test inputs for the
unlocked bring-up. Those inputs are not physical samples or recovered hardware
error codes. This separate guard supplies no measurement: it permits one exact
native restore to echo already saved unknown bits into their read-only field.
Its configuration method remains disabled by default.

## Evidence and exact scope

**CONFIRMED raw:** in the exact external ALNL1 unlocked image, the state1
consumer stores the supplied first test word7FFF in ordinary RAM `459C8`,
compares its signed value against1280 and branches to the native failure path.
The selected path restores the BFE controls and then selects state12. Its
CALRCOUT portion is:

| PC | Native operation |
| --- | --- |
| `080EB4AE` | H16 RAM read `R1 = [R4+1C]`, with R4=`459EC`: saved `45A08`. |
| `080EB4B0` | H16 write `R1` to `[R0+4]`, with R0=`80500400`: `80500404`. |
| `080EB4B2` | Replace R1 with the known saved misc halfword at `45A0A`. |
| `080EB4B4` | Guard boundary before the independent known misc write. |
| `080EB4B6` | Subsequent native code selects state12. |

The complete native helper at `080EB304+788` and copied dispatcher at
`40001868`, sourced from external `0827DDF8+B4`, are checked against the exact
verified unlocked input. Its composed SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The saved callback returns at SP+44 and SP+6C must remain `400018D1` and
`400017B3`. The observed runtime frame is SP=`40005C04`; the guard validates a
bounded frame matching the earlier native backup and virtual-input frame.

**CONFIRMED documentation:** the manufacturer's
[MT6223 Rev2.10 CALRCOUT table, page301](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=301)
defines the high three bits of `80500404` as read-only. Their physical value
remains **UNKNOWN**. The existing BFE model retains the known writable low13
bits and discards writes to the read-only lanes. The restore does not turn
those written lanes into a measurement result or learn their saved RAM value.

## Guard contract

`OpaqueBFEBackup.configure_failure_restore(failure_snapshot, enabled=False)`
opts in separately from the initial backup. Admission requires the completed
initial two-store backup, all unknown RAM bitsE000 still present, no known
overwrite, the exact native read, unchanged helper/caller/frame, and the same
known saved controls/misc representative. Native state must remain1. The exact
approved input sequence7FFF/0/0 must already have completed in this frame, with
matching image identity and native measurement-shadow values. Another state,
input sequence, width, caller, partial overwrite or repeated restore traps.

The persistent RAM-read hook admits only this exact H16 read and arms the
shared instruction gate before its next native instruction. The gate accepts
only `B4B0`, `B4B2`, `B4B4`. The Board preflight accepts only the exact H16
restore echo at `B4B0` and rejects every unexpected store before the BFE owner
can mutate known controls. The global guest-write observer separately verifies
the same echo. Both observations and actual writable-field retention are
required before continuing. Their relative callback order does not matter.

At `B4B4`, R1 must equal the known saved misc halfword; R0 and every other
context register must remain unchanged, and flags must equal their known
pre-store values. The RAM bytes and persistent unknown mask remain unchanged.
Generic guest reads, functional reads and instruction fetches still cannot
consume the saved unknown lanes. This exception authorizes no success-path
restore, later RMW, physical calibration output or radio response.

## Validation limits

All eight possible high-three-bit values were executed through the actual
external native `B4AE..B4B4` fragment. Each produces the same final registers,
flags and known writable controls. The actual bus echo changes only in the
read-only lanes, and each original RAM word remains unchanged. No reference C
was compiled and no firmware bytes are embedded in the tests.

The focused tests also check both write-callback orders, strict default,
provenance/code/frame/state failures, wrong widths/values, repeated operations,
missing owner/callbacks, unexpected stores, register/flag divergence, persistent
unknown consumption and Board preflight before mutation. Separate full-machine
fixtures execute the native initial save and restore, verify shared-gate
cleanup and prove that a later ordinary read still traps.

These are bounded component/integration proofs. Subsequent state12 cleanup and
GUI/input progress require their own actual runtime evidence; the guard does
not claim to complete them.

**CONFIRMED cold continuation:** the full source run
`runs/cold-unlocked-failure-restore-20261102` completes the restore with both
callback validations and known R1 clobber, preserving unknown maskE000. It
then reaches the independent frame-control assertion at63,148,761 admissions,
before the next state12 cleanup callback. No guest state or assertion is patched.

Validation:108 focused checks passed with the external unlocked input configured
(43 new restore checks,4 new machine integration checks and61 existing backup
checks). The changes remain uncommitted under the user's milestone freeze.
