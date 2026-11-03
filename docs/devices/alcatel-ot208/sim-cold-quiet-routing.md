# Cold SIM DMA control routing

## Actual blocker and binary evidence — 2026-11-04

**CONFIRMED:** a new source-consistent TEST SIM reset reaches the original W32
`80030518=0` store at `08187C48` before card activation or DMA programming.
CPU84,397,236/device95,922,318 is the coherent boundary before that store.
The future SIM DMA transfer owner had intercepted this reset-idle control
write because its transfer callbacks were already bound. It incorrectly tried
to validate it as a transfer start. This was an emulator routing regression,
not a new card response or a need for an invented hardware result.

The unlocked binary `08187C40..08187C50` computes the selected channel and
executes W32 STOP0 at `08187C48`, W32 ACK8000 at `08187C4E`, then `BX LR`.
The actual cold caller is `080F6EB8`. The supplied original C `sub_188034`,
lines419,925–419,932, independently stores0 at offset24 and8000 at offset32.
The primary MT6223C DMA description, printed pages55–58, distinguishes these
commands from START8000 and transfer completion. No new status interpretation
is introduced.

The transfer owner now attempts its complete native start guard only for the
actual start value8000. An integer STOP0 delegates to the pre-existing strict
`DMAIdleStatus`, which still requires known quiet state, no accepted transfer,
exact W32 values and STOP-before-ACK ordering. Unsupported widths/values and
START-register reads remain diagnostic. The transfer owner still rejects an
untyped control value. This route creates no request, transfer, byte, status,
IRQ, event, completion or input credit.

## Fresh runtime receipts

`test-sim-cold-routing-20261104-023439` starts from native reset with the tagged
16-byte local BCCH fixture and no injected contact or guest-memory repair. It
uses a separate immutable copy of the checked V35 source, with only the cold
routing condition overlaid. The original checked source is unchanged. The
run records `source_changes=[]`.

| Coherent archive | CPU/device clock | SHA256 |
| --- | --- | --- |
| `cold-quiet.ppst` | 84397236 / 95922318 | `e67e6003cf51259d670c984f02cd6031c85e4ad766800b0f6ae07c0e544c3d84` |
| `cold-quiet-complete.ppst` | 84397240 / 95922322 | `b28c9fdd13df545bfcf29356e8151940cb37e74b1ac3c34793b2a93dd0a7f2b4` |
| `first-atr.ppst` | 85842900 / 97367982 | `f31aaf77bcd54b78e429d4c2e47354dcfe5dfda41829b9302c8881a09e130e05` |

All three normal save/load comparisons are complete and equal. The four
original quiet-helper instructions leave ordinary RAM and future card/DMA
histories unchanged; only the existing idle owner's STOP/ACK receipts advance.
The subsequent actual ATR, second activation and native SIM commands execute
normally. Native BCCH READ16 succeeds;46 APDUs complete before a separate
unissued DSP bit0 consumer at `080ED036` stops diagnostically.

A later host-type guard retains the legacy rejection of noninteger START
values. It was added after the immutable reset copy; the source versions are
not conflated. The regression re-executes the genuine four-instruction native
quiet sequence through the current normal Machine and compares its complete
archive round trip. The earlier failed reset has diagnostics only, not a
claimed resumable trap archive.

## Validation and limits

The focused suite checks real native Board routing and complete archives,
unissued future ownership, wrong width/value/type, ordering, retired idle
authority, strict reads and unchanged real-start guards. The combined cold
routing and original first-transfer suites pass54 cases without skips.
These receipts establish control routing and native SIM progress, not physical
DMA timing, a SIM-present Home screen or a physical host-key transition.
