# Native SIM task frames and later APDUs

## Runtime evidence — 2026-11-04

**CONFIRMED:** the original unlocked firmware changes its SIM call-stack depth
as initialization advances. The fifth command's actual frame is `000245F4`,
where the first four used `000245D4`. Further observed frames include
`00024594`, `000245BC`, `0002457C`, `00024564` and `00024554`. All belong to
the actual registered SIM task: TCB `00024860`, stack `00024060..00024860`,
size `800`, entry `0816C711`.

**DISPROVED:** `SP+74` is always a saved return address. At the fifth native
setup it contains the previous status `00009F16`. Retaining that fixed-depth
interpretation would reject genuine firmware work. The older first-four
guards and receipts remain exact; they are not rewritten retrospectively.

The coherent external `sim-task-frames-20261104-021300` continuation records
the original fifth SELECT `3F00`, sixth SELECT `7F20` and seventh STATUS
`A0 F2 00 00 16`. The latter receives exactly22 local-card bytes through native
DMA, IRQ and cleanup, with status `9000`. Its primary caller return is
`080F67C3`, despite being a receive operation. Each saved boundary has its own
archive hash; the run records `source_changes=[]`.

The following `sim-native-files-20261104-022000` continuation also records
`source_changes=[]`. Firmware selects MF and EF `2FE2`, then reads exactly10
ICCID bytes using `A0 B0 00 00 0A`. The native destination contains
`98100000002080000010`, the deliberately synthetic local identity. Later
commands reselect MF and DF `7F20`; these operations do not establish a network
subscriber or authentication.

The coherent `sim-init-coherent-20261104-023500` continuation captures the
sixteenth automatic GET RESPONSE `A0 C0 00 00 0F` with return `080F6835` and
finishes before the twenty-first INS, after20 native commands. Its final
archive SHA256 is
`c31e7d8d2289294d465f0d4ef28d15c1832ff639cf55c5e7e53b8ee07ad77722`;
`source_changes=[]`. An earlier bounded diagnostic run stopped during an armed
deadline gate and its save was correctly rejected. That diagnostic is not
used as a resumable archive.

## Binary and supporting C

**CONFIRMED from the unlocked binary:** `081A91A0` pushes the T0 arguments and
loads R6 through the saved R3 pointer. `081A26E4` calls that routine and returns
at `081A2715`. The APDU wrapper has two distinct calls:

| Original call | Return | Meaning established by the code |
| --- | --- | --- |
| `080F67BE` | `080F67C3` | Primary APDU; either send or receive |
| `080F6830` | `080F6835` | Constructed automatic GET RESPONSE |

**DISPROVED:** every receive uses the second call. Actual STATUS uses the
first. The second call is admitted only for a receive GET RESPONSE command;
it cannot lend its caller proof to STATUS or SELECT.

The supplied original C `sub_F6414`, lines266,344–266,472, corroborates this
structure: line266,393 calls the requested APDU; after checking the status
class, lines266,424–266,431 construct and call GET RESPONSE. Its addresses
differ from this unlocked image. This is supporting evidence, not compiled
code, and the actual binary/execution determines the guards. The existing
MT6223C primary DMA evidence still governs retained START, byte direction,
DREQ, native STOP/ACK and exact access widths; a different stack frame does
not change any device semantics.

## Guard and history scope

The first real setup STOP captures a prospective `native_frame` receipt for
command5 and later. It contains the actual SP, registered task/stack/entry and
the two immediate caller returns. Subsequent setup/configuration, logger and
INS guards must match that same receipt, original caller code, header/P3 and
direction through the saved native argument. Configuration and DMA_RUN stack
offsets follow their original prologues. No later diagnostic reconstructs a
missing receipt. First-four tokens retain their original schema and frame.

Each logger epoch retains its own register entry and uses that historical SP
for all26 original stores. Five copied unknown low halfwords remain unknown
until actual CPU stores overwrite their ten bytes. A changed current SP does
not move, erase or retire an older epoch's uncertainty. Functional CPU/DMA
reads still reject those unknown bytes. Every previous transfer, source hash,
STOP/ACK, activation, timestamp and spent input budget remains intact.

This is the same finite, labelled local TEST SIM policy. It adds no subscriber
credentials, network, guessed response length, status padding, arbitrary INS
success or physical card timing. Later essential behavior stays diagnostic.
**UNKNOWN/open:** native SIM initialization and a SIM-present Home screen are
not established by these captures.

## Validation

Focused regressions use the actual external firmware and coherent archives.
They execute unchanged setup/logger and STATUS transfer, check exact native
destination/P3, compare complete normal save/load round trips and retained
histories, and reject altered task/frame/callsite/code, wrong widths,
replay and malformed prospective receipts. Isolated metadata mutations are
explicitly test doubles; they are not runtime or physical-input acceptance.
