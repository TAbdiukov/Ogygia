# Overlapping keyboard keys during startup

## Scope and evidence

The reported symptom was startup occasionally stalling after multiple keyboard
keys were pressed. Investigation found that the host sent overlapping logical
key-down messages directly to the firmware, bypassing the original scanner's
single-key selection. The correction applies to keyboard, clickable keypad and
scripted input through the LG model. It does not delay keys until Home or change
the firmware, task scheduler, timer or startup state.

Evidence uses the external `W5200P16_7_V309_040827.bif`, SHA-256
`a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`.
No firmware or reference C is included or compiled. The source checkpoint
preceding this work was `06539cc`.

## Original scanner contract

The original logical scanner at runtime `0x0104C7BC` receives a stable bitmap
from its hardware-facing scanner. Its live map at `0x08007D14` contains the
identity mapping for bits 0 through 29. The selected-key byte is at
`0x08007D32`; value 30 means no key. Sampled and previously dispatched bitmaps
are at `0x08007D34` and `0x08007D38`.

| Original instructions | Observed behavior |
| --- | --- |
| `0x0104C7DE..0x0104C7F4` | Select the lowest set bitmap bit |
| `0x0104C7F6..0x0104C7FC` | Compare the complete bitmap with the preceding sample |
| `0x0104C7FE..0x0104C810` | Release the old selection before pressing the new selection |
| `0x0104C842..0x0104C848` | Store the new selection and dispatched bitmap |

A changed nonselected bit also causes an UP/DOWN pair for the same selected
key. An unchanged bitmap emits nothing; an empty bitmap releases the selection.
The logical helper at `0x0104C670` ignores sentinel 30. Power, volume, digits,
softkeys and navigation share this 30-bit selection. Accessory codes 250–253
are independent.

For example, pressing phone 3/code16, then phone 1/code6, then phone 2/code11
produces `16 DOWN, 16 UP, 6 DOWN, 6 UP, 6 DOWN`. Previously the host produced
`16 DOWN, 6 DOWN, 11 DOWN`, leaving three simultaneous logical holds.

`tests/test_key_scanner_firmware.py` independently executes the unchanged
original scanner with controlled stable bitmap inputs. Only the hardware-facing
bitmap return and the logical callback observation boundary are isolated. These
checks do not claim to emulate physical scan timing or debounce. They verify
selection, state stores, unchanged/empty input, held-key restoration and
power/volume/navigation cases before native message allocation.

**Confirmed:** The GUI raw-key handler at `0x011BFC9C` checks the held count at
`0x08141962` and branches to its return path when a down event finds four or
more held keys. It also skips handling when current key resources are null.
**Inferred layout:** the held-key list is four one-byte key codes at
`0x08141963..0x08141966`, not four larger GUI resource records. The
[Phase 1 static investigation](native-input-capacity-phase1.md#gui-held-key-admission)
records the instructions and guarded append paths; it performed no dynamic run.

This makes impossible overlapping logical holds especially inappropriate while
startup replaces input resources. Early chord probes and a WELCOME-time held
chord did not consistently reproduce a permanent boot stall: several completed
normally. Those negative controls do not establish the precise cause of every
reported freeze. The confirmed defect is the bypassed scanner selection
contract; the fix and regressions enforce that contract directly.

## Host correction

`NativeCallbacks.queue_key` now tracks held host sources for matrix codes
0–29 and queues the original scanner's ordered releases and presses. Two host
bindings for the same phone contact, such as Enter and Numpad Enter, hold one
bitmap bit until both sources release. Duplicate downs and unmatched ups do
not create contacts. Releasing a selected key restores the lowest remaining
held key. Codes outside the matrix retain their existing callback path.

The original helper still allocates and sends all messages, and the original
GUI consumes them. Callback context restoration and timer delivery are unchanged.
Reset constructs an empty matrix; normal save-state controls release host
sources before saving. Direct API saves retain pending selection and source
ownership so execution can resume correctly.

LG save-state configuration now identifies `native-single-selection-v1`.
Earlier archives lack the contact tracking needed to balance already delivered
or pending overlapping downs and are rejected before replacing the active
machine. Create fresh save states after resetting; persistent NVRAM remains
usable. The historical retired-AT metadata variants must also carry the current
matrix policy.

## Validation

Use an external image:

```powershell
$env:W5200_FIRMWARE='C:\Firmware\W5200P16_7_V309_040827.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_native_callbacks.py tests/test_key_scanner_firmware.py tests/test_boot_keys_firmware.py -q
```

An unset `W5200_FIRMWARE` skips original-firmware checks; skipped checks are not
passes. Local probes, logs, NVRAM and captures remain under the ignored
`artifacts/devices/lg-w5200/boot-keys` and `key-review-*` directories.

The boot regression uses the normal elapsed clock. Cold/no-SIM input must reach
the original Insert SIM frame; WELCOME/SIM input must reach the original Home
render, a subsequent LCD flush and native SIM/registration readiness. Both then
require a later physical digit to change the original frame, a native held count
of one followed by zero, and empty host contact tracking. The startup chord is
Down/Up/Right, with ten independently expected scanner transitions. Substituting
the old raw-queue method fails this message-order assertion. Early cold messages
can be consumed before installation of the raw-key handler, so absence of a raw
handler observation at that stage is valid; the later digit must exercise it.

Initial fake-clock experiments advanced time too quickly during the smaller SIM
service slices and exhausted their boot budgets; they are not boot passes. An
earlier real-clock cold test reached Home but incorrectly required a raw-handler
observation for messages consumed before installation. That test assertion was
corrected; production boot behavior was not changed to satisfy it.

The rebuilt release passed its native runtime self-tests and an independent
500-quantum, 49-tick no-SIM chord/digit run: all 15 baseline milestones passed,
all 12 expected native GUI messages arrived in order, and no key source,
selection or callback remained pending. Its final original framebuffer hash was
`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`, matching
the established digit-1 baseline. This bounded executable run is an input and
Insert SIM check, not a full SIM/Home boot claim. The clean package audit checked
1,036 files and found no supplied firmware or runtime captures in the package.

Release executable SHA-256:
`7b908d47fa51f4e8c5d4ef69582614fa3053f50b3123e83a87fd2dcf5bb865fe`.
The Names regression also passed, and normal SDL navigation reached native Stone
Axe game 1/phase 2 with 14 callbacks, seven updates and seven changed frames in
an eight-second sample. These are scoped regressions, not complete menu/game or
physical-timing coverage. Package evidence is in `boot-keys/package-chord/validation.json`;
the game sample is in `boot-keys/game-review-stone-axe-8s/benchmark.json`.

Final focused validation on 2026-10-21: **312 passed, 5 skipped in 129.50 s**.
This includes both final boot cases, independent scanner execution, callback and
frame causality, Names, rotation/host input, reset, held-alias state restoration,
legacy-state rejection, deferred audio and bundled device contracts. All LG
firmware checks in this selection ran with `W5200_FIRMWARE` set. The five skips
were OT-715 save-state checks because `OT715_FIRMWARE` was unset. This was not the
entire repository suite. Log: `boot-keys/final-verified-tests.log`.

## Random stress follow-up

The [random-key investigation](random-boot-stress.md) subsequently passed 21
physical-key boots with 2,552 randomized transitions, up to nine simultaneous
host contacts and two new responsive digit presses per run. Three legacy
controls also passed, so the original intermittent freeze still lacks a causal
before/after reproduction. Direct typing passed its separate native SMS checks;
hack-enabled boot fuzz was left unresolved and excluded at the user's request.
