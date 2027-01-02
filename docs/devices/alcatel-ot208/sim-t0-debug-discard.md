# First SELECT diagnostic discard (2026-11-03)

CONFIRMED: the external ALNL1 image's first native SELECT stages header
`A0 A4 00 00 02`, programs DMA5 for the ordinary-memory bytes `7F 20`, and
reads H16 `80140074` at `081A9482` and H16 `80140070` at `081A9486`.
The supplied primary manual does not define those two registers. The family
header's `SIM_STATUS` name for +74 does not recover its value or semantics.

Both values enter the original logger at `081CA308`. The actual message filter
disables output. Isolated execution with independently varied halfwords follows
the same 84 instruction boundaries and 26 native stack stores, and converges
in all registers and flags at `081A9496`. This is supporting proof of a narrow
discard, not evidence that the physical registers contain zero.

`OpaqueSIMT0Diagnostics` is intrinsically disabled and selected only with the
explicit local test-card policy. It requires the original code windows, actual
SIM task/frame/callers, completed native ATR consumption, exact first SELECT
header, three real DMA configuration stores without a start, and disabled
logger filters. It supplies zero representatives only at those two H16 reads.
The CPU executes the unchanged logger; no call, callback, queue, IRQ, timing,
card result, DMA transfer or assertion is replaced.

The low two bytes of five native stack words remain unknown, at caller-SP
offsets `0`, `-24`, `-64`, `-68` and `-100`. Three exact internal native copies
are permitted once. Other guest/model reads and instruction fetches remain
diagnostic. Subsequent genuine CPU writes release only the bytes they cover.
This uncertainty and its store history survive complete save/load. The later
essential +74 consumer at `081A94B0` is not admitted.

The source C corroborates the diagnostic call and following command issue;
its family/source offsets differ from the composed runtime image. Raw native
execution is the authority for the addresses, stack offsets and caller path.

External evidence is under `runs/test-sim-cold-20261103-224812/`:

- `first-t0-debug-read/pre-read.ppst`: coherent pre-read archive, CPU
  86,030,330 / device 97,555,412, SHA256
  `305403362a48f75aa0a6b4c58f71aae3494ae9e7fae4d170fb93f55da9f38627`.
- `first-t0-debug-read/isolated-logger-proof.json`: deliberately varied isolated
  inputs, never live controller values.
- `first-t0-command/pre-store.ppst`: genuine subsequent native instruction
  command boundary `081A94A6`, CPU86,030,441 / device97,555,523, SHA256
  `88b59b5697527fc498c601db5b53face341d5c1c7496d9e731bab86cf89054f4`.
  Its source manifest reports no changes during this continuation. No DMA
  start or APDU result has occurred at this boundary.

## First SELECT with persisted storage

**Native observations.** A headless cold boot with read-only saved storage
reached `081A9482` immediately before the reported U16 access. Its low RAM
matched the windowed crash dump byte for byte. With SP `245D4`, the word
at SP+`74` was `40003E05`. The caller at `081A26E4` allocates that word
as part of its local area and leaves it untouched before calling the T=0
routine. The saved returns are still `081A2715` at SP+`54` and
`080F67C3` at SP+`9C`.

**Guard and virtual input.** The logger now checks the registered SIM task,
the live native caller code and the saved receive-length argument through the
same frame validator used for later commands. The existing two opaque U16
representatives and the five unknown stack halfwords retain their original
scope. The regression loads the real cold checkpoint using
`OT208_PERSISTED_SIM_FIRST_SELECT_STATE` and `OT208_UNLOCKED_FIRMWARE`.
Keep the capture's `pre-read.ppst` beside `pre-read/diagnostic.json`.
It checks both logger reads, the 26 native stores, the first SELECT and
GET RESPONSE, and a full save-state round trip at the next activation.

The read-only cold replay reached 84 completed local-card commands and
saved an ordinary checkpoint before DIN3 sample 2233. The next native timer
IRQ interrupted FM bit extraction at `080E360C`, before the last two shifts.
That checkpoint established SIM startup through the logger and both ATRs.
The [FM spill evidence](fm-irq-spill-evidence.md#persisted-sim-startup-at-sample-2233)
and [receive-credit evidence](receive-job-terminal-audio-evidence.md#earlier-credit-interval-during-persisted-sim-startup)
describe the next two boundaries reached by the same replay.

The continuation from the checkpoint reached native SIM Idle at
CPU91153381/device154749173 after 139 local-card commands and zero key
events. The actual 128×128 frame displayed **Searching...** with Radio and
Dir. The native UI held screen `2AF9`, exit `08020985` and softkey UP
handlers `08193E25`/`0809EE21`. A fresh process restored the save and ran
another 32,079,699 device ticks. It still held the same screen and handlers
at CPU93482111/device186828872, after passing the receive credit boundaries
at1644 and2192 with active startup audio. A second restore ran to its
1200-quantum budget at CPU99711417/device266028224. The initial receive job
had issued all2740 commands and consumed their native results, with both
wrap cursors zero.
Searching was still the native screen, and the run saved an ordinary state.
The local card and receive test inputs are emulator policies. The screen
and callbacks are firmware output.

Validation: 33 focused component/native/Machine tests include both store-hook
orders, independent unknown-lane variation, strict negative contexts, genuine
normal-loader execution and a complete-state roundtrip. Old strict/no-ATR
owners retain their separate behavior.

## Actual next-command epoch

The native SELECT subsequently completed through the local card model and
unchanged driver, then staged GET RESPONSE `A0 C0 00 00 16`. Its next coherent
diagnostic boundary is `get-response-debug/pre-store.ppst`, CPU86,176,770 /
device97,701,852, SHA256
`70214db644cde953746d97c44ef4e30c8cad9dfd5a9cd84c83ff7043aad1efed`.
This continuation reports no source changes. All ten earlier unknown bytes
had already been overwritten by genuine native writes; that fact is retained
as overwrite-count10, rather than clearing uncertainty at logger return.

An independent original-code differential at this second boundary again
follows all84 boundaries and26 stores, converges in registers/NZCV, and leaves
the same five low halfwords unknown. Known arguments differ: the native header
length is5, receive length22, header pointer2468C and instructionC0. R7 is still0,
so the separate essential +74 poll remains unvisited and unsupported.

The owner admits this second discard only after the actual first SELECT and
its native STOP/ACK, fresh six-store DMA history and current GET RESPONSE
header/frame match. It retains the entire first diagnostic entry/frame/card/
DMA/store proof in its already-declared epoch history before capturing the
second. Cumulative reads/stores become4/52; new unknown bytes remain guarded
through normal full-state save/load. No third command epoch is admitted.
The combined first/second diagnostic group passes40 checks with zero skips.
