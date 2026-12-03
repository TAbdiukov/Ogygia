# OT-756 virtual time allowances

Virtual clock configuration controls guest behavior. Requested CPU work,
completed instructions, board ticks and host elapsed time are separate.
The physical oscillator and real-time host pacing remain unverified.

| Launch profile | Frame grid | Epoch policy | Quantum | Raw ticks per opportunity |
| --- | --- | --- | ---: | ---: |
| Fresh runtime | `counter32768` | `instruction-budget` | 2,000 | 4 |
| `--legacy-clock` | `legacy1024` | `legacy-yields` | 1,000 | 32 |

An explicit `--quantum` overrides either launch profile. Diagnostic
`OT756Profile()` and `load_profile()` retain their own defaults for
reading captured profiles, including legacy archive fields. Load each
archive with its matching saved profile and clock identity.
[Compatibility status](OT756_STATUS.md)

The observed native cold-to-Home, saved Home-to-Menu and Menu-to-off
stages are independently verified. Corrected-clock cold Home has 4,473
safe observer samples in fresh009 against an 8,001-sample criterion.
[Lifecycle evidence](clock-lifecycle-2026-10-27.md) · [Native Home observer](native-home-context.md)

The diagnostic API `machine.run(1, quantum=1000, device_ticks=1024)`
accepts a temporary allowance of 1–65,535 raw virtual ticks per ordinary
completed epoch. The profile value applies when the argument is omitted.
Invalid values fail before CPU or device changes. A NOR instruction
retry advances no epoch. Saving retains the accumulated clocks, pending
transactions and CPU state. Subsequent runs use their own invocation
allowance or the saved profile default. Record temporary tick and work
allowances with any measurement.

Every clocked device keeps its existing event order. Native causes,
acknowledgements and IRQ/timer callbacks run normally. Crossing several
frame boundaries retains the existing coalescing policy.
The graphical session advances one configured epoch per iteration.
OT-756 realtime mode is unavailable.

## Initial instruction-budget candidate evidence, 26 October

`instruction-budget` counts model instruction admissions and separately
completed scoped BX instructions across imported-library and IRQ-admission
yields. Rejected pre-instruction attempts and host model services have
no invented instruction cost. The completed-instruction meter remains
a separate diagnostic. The epoch policy is independent of the frame grid.

A genuine busy-status yield may end an epoch early for its normal delayed
ACK. Existing SIM and external-link instruction fences still apply.
The run loop bounds consecutive internal yields without native progress
to 32, then stops diagnostically. An ordinary completed boundary saves
without additional continuation fields. Partial epochs reject save and
recursive execution.

The measurement tool accepts explicit `--epoch-policy` and `--quantum`
after a normal matching archive load and saved-profile warmup. It records
the prospective override without altering existing CPU, clocks, deadlines
or watchdog history. Use `--release-after-ticks 2048` to compare the
same physical Select input schedule in raw board time. Omission keeps
the receipt-based release path. An explicit `--config` uses diagnostic
profile parsing for exactly the captured identity.
[Native menu measurements](clock-menu-2026-10-27.md)

Firmware-backed checks cover the original imported-memory veneer, vector
entry, positive busy-poll epoch, NOR retry and archive equivalence under
both grids. The bounded self-return test covers the 32-yield diagnostic.
The recorded epoch-policy selection passes 213 cases. Separate focused
checks cover the prospective measurement-tool overrides.

## Native TX-ready busy cycles, 27 October 2026

The instruction-budget policy can omit only full ordinary Source0 TX-ready
busy orbits at `16BEE/16BF0/16BF2`. It requires a real busy-status
receipt with matching demand, generation, SP, LR, status and epoch.
Live registers, flags, code, mailbox/event/body proofs and both frames
must qualify. The later native ready-status read acknowledges the demand.
Nested TX, RX and active SIM/external-link fences retain their established
limits. A saved ordinary TX prefix requires actually retired LDRH/LSLS/BPL
and the native return to `16BEE`.
[Partial SIM proof](partial-sim-poll-yield.md)

The recorded Q6416 continuation compares 42 epochs. Baseline and accepted
path complete 585,489 and 570,636 instructions respectively, with
1,344 ticks and 28 IRQs each. All 48 physical blobs, banked CPU/CP15,
execution adapter and represented causal state agree. Newly created SIM
entry stamps retain their actual offsets after the omitted work. Earlier
receipts remain exact. The firmware-backed TX, nested, archive and SIM
fence selection passes 316 distinct checks with no skips. The complete
proof is external at
`clock-validation-20261027/source0-tx-native-complete-closure.json`,
SHA-256 `79f68533b61ce73aea4a54270774efbb9cf194cefd2a03f66d4222033a645558`.

## Native237: relative clock mismatch and host speed

Original free-counter helpers treat 32,768 counts as one time unit.
The native mode4 timer uses `floor(650 * delay / 3) + 1` frame counts.
The legacy 1,024-tick frame grid therefore runs frame-derived units at
48/325 of the free-counter rate, a discrepancy of about 6.77.

| Identical native237 start, 1,024 opportunities | Host wall seconds | Raw ticks | Serviced frames | Counter units | Frame units |
| --- | ---: | ---: | ---: | ---: | ---: |
| 32 ticks/epoch | 9.5486 | 32,768 | 32 | 1 | 48/325 |
| 64 ticks/epoch | 16.6741 | 65,536 | 64 | 2 | 96/325 |

Both use immutable runtime235, the same healthy R5 Home archive and
1,000 requested instructions per opportunity without contacts. Native
counter returns agree with the counter oracle. Both preserve the ordinary
archive and show zero errors or frame coalescing. Actual instruction work
differs. The result describes relative guest clocks and measured local
host cost, with no physical MHz or visible RTC calibration. The proof is
external at `artifacts/devices/alcatel-ot756/native-timing-home-237-r3/relative-clock-proof.json`,
SHA-256 `a90b73cff7967876d1039ee5fea4fb249ab361549cd4407501160918819f30aa`.

## Corrected relative grid

`counter32768` uses integer boundaries:

- `frame = floor((ticks - origin) * 325 / 49152)`
- `due_ticks = origin + ceil(frame * 49152 / 325)`

Source1, queued/absolute timers, timestamps and mailbox/Source0 receipts
share the grid. Original native queue programming, delivery and
acknowledgement remain active. The legacy grid and its archive identity are
distinct. Native time conversion, rational boundaries and state validation
have focused firmware-backed coverage.

## Historical logger and reset boundaries

The corrected-grid Source1 logger route requires the exact native caller
ancestry, live parent generation and frame, and guarded publication.
The native248/254 failures establish why task-origin qualification alone
was insufficient. The captured read was in `ack-pending`; the outer
epoch recorded `ack-ready` at its later observation point. The logger,
queued disable, Source0 cleanup and reset paths have separate evidence.
[Logger ABI](error-log-timestamp.md#source1-caller-and-corrected-clock-continuation) · [Native timer disable](queued-error-disable.md) · [Lifecycle validation](clock-lifecycle-2026-10-27.md)

## UART timer bank2

Native UART transmit work uses bank2 at `0x06009200`. The original
programmer converts character duration with `floor(13 * delay / 32)`
and subtracts six counts for buffered transmit. The model uses
`203125/16384` bank2 counts per raw tick. Initial phase zero is a virtual
policy. Bank0 retains its independent `3/32` diagnostic ratio.

Both timer banks use native shared-clock request 5. The bank2 IRQ23
handler clears one channel and posts its callback. Status masks
`0x2` and `0x4` latch separately, and a status read preserves them.
Native release checks all three banks. Active bank1 modes remain
diagnostic.

Bank2 archives retain gated ticks, status and compare receipts. The
narrow legacy migration accepts an unobserved bank2 phase only when there
is no active compare, source23 ownership/cause or armed native callback.
Existing bank0 and frame-grid identity are preserved. Focused checks
exercise the original timer conversion, bank2 IRQ and nested-clock archive
restoration. Saved native Wired AT acceptance has its own scope.
[Native Wired AT evidence](uart.md#original-wired-at-and-force-checkbox-acceptance)
