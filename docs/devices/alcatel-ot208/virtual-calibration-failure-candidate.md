# Explicit virtual calibration failure

The user explicitly approved these virtual failure inputs on2026-11-02 after
the real consumer stopped at`080EB408`,63,148,617 admissions. The explicit
`calibration_policy=virtual-failure` selection is enabled in the active unlocked
profile and requires unlocked/ui-first/DSP-boot-peer. Component and default
profiles remain strict. `--set calibration_policy=strict` disables this policy.
This approval covers the three deliberate inputs below, not arbitrary RF/DSP
measurements, recovered hardware errors or successful calibration.

## Proposed test inputs and exact boundary

`VirtualCalibrationFailureInputs` would provide the following explicitly virtual
fault inputs, once, in this exact native state1 read sequence:

| Native PC | Halfword address | Virtual test value |
| --- | --- | --- |
| `080EB408` | `500000B0` | `7FFF` |
| `080EB410` | `500000B6` | `0000` |
| `080EB414` | `500000B8` | `0000` |

These are deliberate test choices. `7FFF` is a signed positive value greater
than1280, selecting an existing native branch. It is not a recovered error
code, absent-radio indication, physical ADC sample or DSP calculation. The two
zero companion words likewise have no claim to physical accuracy. Real ADC,
DSP and radio behavior remains **UNKNOWN**.

Admission requires the exact external unlocked image and captured initial
native command7 metadata, unchanged live consumer/failure-branch code and
copied callback dispatcher, native state1 without its cancellation flag, exact
source/shadow/callback registers and bounded saved caller frame. Other PCs,
widths, read order, requests and later measurement reads are rejected. No
acknowledgement, clock event, register clobber, return value or cleanup is
manufactured by this policy. Its inputs use the separately explicit profile
selection; it is not an opaque-register guard. Before the
new command7 is captured, historical bootstrap reads delegate to their original
owner. After capture, other requests, callers and later measurements stay strict.

## Isolated native branch proof

The external native fragment begins at`080EB406`. It reads all three words,
saves them at`459C8`, `459B8` and`459BE`, then compares the signed first word
against1280 at`080EB420`. The test value selects the branch at`080EB422`
to`080EB44C`. Native code restores the saved BFE controls, writes state12
through`080EB4B6/556`, queues its normal MCU callback and reaches the normal
function return boundary. The selected path does not read the two companion
shadow values before returning. Other calibration paths use those companion
measurements; this option does not authorize such paths or supply their data.

Eight isolated executions vary every possible unknown CALRCOUT high-three-bit
lane in the saved register shadow. The native restore echoes that lane only
to its read-only hardware field, which the BFE model discards. Each execution
still reaches state12 with the same known writable controls. No referenceC
is compiled; all executed instructions come from the external image. The
caller, saved controls and request metadata are independent fixture setup,
not a complete native boot or real producer proof.

## Cleanup and practical limits

Static raw/C evidence shows state12's common exit at`080EBA42..60` sets
`BB5D4=15`, restores`BB5C2`, loads the normal TX FIR table through`080EC6F0`,
releases a reference-counted DSP clock lease through`08197EB4`, and invokes
RF serial configuration at`080EC464`. There is no established UI error message
or no-radio status code on this path. RF-disabled operation, home-screen
progress and completion of the cleanup in the live emulator are **UNKNOWN**.

The actual live machine preserves unknown CALRCOUT bits in RAM`45A08`.
The selected failure branch reads that shadow at`080EB4AE` before restoring
`80500404`. This input policy does not release that unknown lane or itself add
a RAM-read exception. The separate [bounded restore](bfe-failure-restore-evidence.md)
now validates the exact read-only echo and known-register clobber while retaining
the RAM uncertainty. Other restore and RMW consumers remain diagnostic.
Changing the measurement input alone is not a complete UI solution.

Validation:31 candidate checks passed with the external unlocked package
configured, including the eight native branch executions, disabled default,
exact request/frame/code/read-order guards and explicit virtual-input labels.
**CONFIRMED controlled continuation:** the approved three inputs execute in the
actual cold-created machine at`runs/cold-unlocked-debug-windows-20261102`.
Native code selects its failure branch and initially stops at the guarded saved-RAM
read`45A08` at`080EB4AE`,63,148,671 admissions. The separate restore then
completes without releasing that lane. Native state12 is reached, but before its
next cleanup callback a separate frame-control consumer asserts because its
MCU-written marker remains1. No DSP completion is invented to satisfy that
consumer. This is not full cleanup, physical calibration or a GUI/input milestone.
All changes remain uncommitted under the user's major-visible-milestone hold.
