# Random overlapping keyboard boot checks (2026-10-21)

## Result and limits

**21 physical-key runs passed**, with 2,552 randomized host transitions and
5,012 original GUI key messages, including recovery/liveness checks. Up to nine
host keys were held simultaneously. Every run reached its native boot readiness
condition and accepted two subsequent physical digits with different original
LCD frames and a native held count returning to zero. No normal-key stall was
reproduced in this selection.

**Three legacy-input controls also passed.** They admit the former overlapping
logical downs, and their GUI traces reached nine logical holds. Their passing
boot/later-input checks mean this experiment does **not** causally establish
that the [scanner correction](boot-key-rollover.md) fixed the originally reported
intermittent stall. The correction's independent original-scanner evidence
remains valid; it is a different claim from reproducing and eliminating a freeze.

The LG runtime under test is unchanged from `b04180d`. Input is the external
`W5200P16_7_V309_040827.bif`, SHA-256
`a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`.
Each case starts with separate fresh, writable NVRAM. These results cover this
image, storage baseline and simulated SDL events, not all firmware/settings or
physical keyboard operation by a person.

## Physical-key scenarios

| Policy / phase | SIM | Seeds | Random changes per seed | Result |
| --- | --- | --- | --- | --- |
| Current / first valid key map | Present | 0, 1 | 64 | 2 passed |
| Current / cold reset | Absent | 10–15 | 128 | 6 passed |
| Current / first nonblank startup frame | Present | 0 | 256 | 1 passed |
| Current / first nonblank startup frame | Present | 20–25 | 128 | 6 passed |
| Current / GUI entry | Absent | 30–35 | 64 | 6 passed |
| Legacy / first valid key map | Present | 0, 1 | 64 | 2 passed |
| Legacy / first nonblank startup frame | Present | 7 | 256 | 1 passed |

An initial six-contact chord is followed by seeded staggered press/release
changes, then releases of every remaining source. The 23-key mixed set covers
digits, directions, volume, softkeys, Call, Confirm and both Enter aliases.
Power, the known unsupported Voice Memo shortcut, accessory states and host
save/reset/SIM controls are excluded from the random set because they have
separate stop/restart or unsupported-feature semantics. This is not a claim
that every arbitrary host-key combination is harmless.

`scripts/stress_boot_keys.py` posts KEYDOWN/KEYUP to the real Pygame window path.
It retains default native execution and the normal elapsed clock. A seed fixes
the intended event sequence and relative posting schedule; CPU/load differences
can still change guest interleaving. Each report records actual posting times,
quanta, virtual ticks and whether Home rendering had begun at the trigger.
The first valid key map can appear during the initial Home draw, so that phase
also exercises the end of startup. Other phases begin earlier.

The oracle waits for all native key-helper completions **and GUI receipts**.
SIM cases require original Home rendering followed by a flush, live Home/input
state and native SIM/registration readiness. Random menus/dialing can legitimately
leave Home; ordinary short End presses may close them, and are recorded. No reset
is used. No-SIM cases require native GUI/visible-frame readiness and an installed
digit resource. Both then require two independently observed digit down/up pairs,
native held count 1→0, two changed firmware frames and continued native ticks.
Corrected-policy runs additionally retain at most one logical/native held key.

Large bursts need hundreds of original callback/guest slices to drain. The runner
allows a separate bounded 30-second quiet boot/liveness interval after draining;
a total-budget exit is not automatically labelled a permanent firmware stall.
Completed physical runs took 16.99–69.52 seconds under concurrent validation load.

## Direct-typing hack scope

All 21 physical-key runs above use **Allow any input off**. The option's separate
original SMS editor checks passed **2 tests in 36.17 seconds**: startup enabled
and disabled, normal mapped navigation, ignored disabled W, live enabling, and
exact `WwЖé!` delivery with changed original frames. See [text input](text-input.md).

Exploratory boot fuzz with `--allow-any` also injected unrelated `w` TEXTINPUT
commits during startup. Two runs exhausted their original 90-second budgets;
one still had the native startup audio-initialization graph and no usable input
map, and another reached Home too late for both probes. Hundreds of physical
callbacks consumed most of those budgets. These are not passing cases and do
not establish a permanent stall or a firmware-only cause. The same seed-0
physical sequence with typing disabled passed. At the user's direction, this
hack-enabled boot interaction was left unresolved and excluded from the
firmware verdict; no text-admission or firmware behavior was changed to hide it.

Earlier harness pilots misidentified poisoned/non-RAM key descriptors. The final
trigger validates native GUI entry, confirmed RAM or firmware address bounds,
and the descriptor's actual key code. Those pilot outputs and the interrupted
hack-fuzz attempt are not included in the counts above.

## Reproduction and retained evidence

```powershell
.\.venv\Scripts\python.exe scripts/stress_boot_keys.py C:\Firmware\W5200P16_7_V309_040827.bif --output artifacts/devices/lg-w5200/random-boot/recheck --seeds 20 21 22 23 24 25 --phase welcome --changes 128 --seconds 90
```

Use `--no-sim`, `--phase cold`, `--phase gui` or `--phase mapped` for the other
admission phases. `--policy legacy` is an explicit diagnostic using the former
host queue method, with the same boot/liveness oracle and no ordering assertion
that would prejudge that control. `--allow-any` is a separate opt-in hack/text
stress, not the default physical-key test.

Per-seed reports retain scheduled/posted inputs, native receipts, callback/text
state, held counters, progress timeline, recovery actions, two probe results and
final PNG. Failures also retain normal diagnostic RAM snapshots. Firmware,
NVRAM and runtime artifacts remain external/ignored. The aggregate physical
report is `artifacts/devices/lg-w5200/random-boot/physical-summary.json`.
Folders are `current-mapped-final`, `current-cold-nosim`,
`current-welcome-control`, `physical-welcome`, `physical-gui-nosim`,
`legacy-welcome-256` and `legacy-mapped-control` beneath that directory.

Final focused host/input/validator checks passed **255 tests in 10.12 seconds**,
including 16 schedule/admission checks. The separate native editor checks above
used `W5200_FIRMWARE`; they did not skip. No emulator runtime code changed in this
follow-up. Logs: `random-boot/unit-tests-final.log` and
`allow-any-recheck/firmware-rerun/` under the ignored LG artifacts directory.
