# OT-715 bounded offline DSP mailbox

`DspMailbox` implements bounded transactions observed in the original
firmware. The three startup exchanges are described here; later resource,
selector and sound setup are documented in the
[configuration transaction evidence](ot715-dsp-resource-setup.md).
Original ARM/Thumb queue producers, IRQ dispatch, receive copies,
callbacks, timer cancellation, packet parsing and error branches still execute.
This is a documented virtual DSP peripheral; it does not execute DSP code or
claim modem, radio or network functionality. LG W5200 does not use it.

## Register and native transport evidence

The supplied raw KK188451 firmware is authoritative. Copied addresses use raw
offset `00507188 + address`; physical `03C...` code uses offset minus `03A00000`.

| Address | Original instructions | Contract |
| --- | --- | --- |
| `06003804 + 4*n` | `5E50` calls native `03C39130`, whose `39136` stores a halfword and advances the destination by four | Outgoing halfword window, maximum 127 words in the observed native queue |
| Same window, read16 | `03C39142` reads at `39144` with four-byte source stride | Native outgoing-history and incoming-packet copies |
| `06003800`, write16 | `6022` writes `word_count << 8 | sequence` after the native history copy | Staged mailbox header; not by itself the publish strobe |
| `06004000`, write16 `0101` | `63C2` follows header publication | Observed one-packet transmit strobe |
| `0600400C`, status bit one | Source-zero handler `6264..627E` checks this cause and calls receiver `5F1E` | A response must exist before this cause is asserted |
| `06004000`, read16 | `6270` tests the low byte nonzero before receiving; `6288` tests bit nine afterward | Response packet count / receive indication; electrical details remain provisional |
| `06004000`, write16 | `6292` writes the previous value AND `FDFF` | Native response acknowledgement, after its receive copy |

The receive acknowledgement register is **`06004000`**, not `06003800`.
Resolving its literal at copied `6480` (`06004020`, then subtract `20`) is
essential: the mailbox header's high-byte word count naturally includes bit
nine, but the native acknowledgement touches a different register.

`5FBC` uses native sequence byte `0307FC34` for outgoing headers and increments
it. `5F1E` compares an incoming header's low byte with that same byte, then
increments it. The model therefore uses a shared eight-bit TX/RX sequence;
sequence wrapping is explicit modulo 256. The received high byte determines
the number of halfwords copied. Native code, not the device, updates RAM ring
pointers, frame descriptors and callbacks.

## Exact virtual DSP transactions

| Request halfwords | Offline behavior | Evidence and uncertainty |
| --- | --- | --- |
| `012B` | After a delay, return eleven halfwords: `0BA1`, then ten zeros | Native `253FE` requires low opcode `A1` and `2541E` reads the low byte of word ten. Zero selects a virtual DSP with no optional patch download. Other identity words are provisional opaque zeros, unconsumed on this branch. |
| `0437, 0001, 3024, 0001` | Accept after a delay, start a separate timed diagnostic operation, produce no unsolicited packet | Exact original `1C200` request is CONFIRMED. Interpreting opcode `37` as a write and address `3024` as the operation trigger is STRONG INFERENCE; real DSP semantics are UNKNOWN. |
| `0336, 0001, 3023` | Require the preceding start; after a transfer delay return `03E0, 0000, result`, where result is zero while the operation is pending and one once complete | Native `1C294..2A8` requires opcode `E0` and consumes word two. Exact virtual result and timing are HLE choices. Word one is explicitly provisional, accepted only under the verified self-test flag. |

The native `5808` receiver inspects bits 13:8 of `E0` word one. When its value
is not one, it accepts the packet only while native `030808E6 == 1`. Returning
zero deliberately uses that guarded diagnostic path. It is not a recovered
selector definition or a general response for arbitrary DSP reads. The machine
must provide a guard that verifies original live code and this flag for both
diagnostic requests. No guard means publications are rejected. The guard is
rechecked at publication, delayed completion and every incoming read.

With the `A1` final word zero, the original program skips `25A56`'s optional
identity comparisons and `25AB4`'s patch download. Those paths would interpret
the otherwise opaque identity words; this model does not claim them to contain
real DSP revisions or downloaded software. Unknown commands, changed lengths,
addresses, payloads and unverified contexts stop explicitly.

## Timing, ownership and strictness

Payload stores and header staging create no reply. The subsequent exact `0101`
strobe starts an operation, completed by `advance()` after `reply_ticks` (default
two). Diagnostic start schedules its own completion another `selftest_ticks`
(default two) later. Reads do not advance either clock. A result query before
the diagnostic deadline returns zero; a query without any prior start stops.
An overlapping start stops, as do writes during active transfers or unread
replies. These abstract delays are **TENTATIVE**, not measured DSP timing.

A completed response exposes its actual word count and sequence in `3800`,
the reply words in the window, and provisional control `0201`. Only then does
the device latch source-zero response bit one through `FrameTimer`. Native
status consumption clears that IRQ cause, while payload remains available
until the native copy reads every word and the original `6292` write clears
control bit nine. Early acknowledgement or overwrite is rejected. No host
write reaches a guest queue, timer flag, function return or application state.

Accesses are exact halfwords at the known stride. Unwritten and out-of-packet
slots remain blockers. When CPU context is available, publications, copies and
acknowledgements require their verified Thumb/SVC PCs. Strict/offline-disabled
mode rejects the device's responses. Trace category `dsp` records publication,
completion, reply and acknowledgement with deadlines and packet contents.

## Validation

The mailbox and command-service test files pass 33 tests with the external
image. They cover complete request/strobe/delay/response/acknowledgement,
early and missing diagnostic starts, read-only polling, split/bulk timing,
unknown requests, missing or invalidated guards, widths, ownership and combined
IRQ causes. An external-image test executes original receiver `5F1E`, including
the `03C39142` copy: it checks real native sequence increment, eleven-word copy,
ring pointer and frame descriptor stores. It does not replace the receiver or
inject its resulting RAM packet. These image checks skip without
`OT715_FIRMWARE`; they are not passing firmware checks in that case.

The reset integration test also executes both original self-tests, observes
their zero results and reaches the native startup barrier at `03C254DE`.
It verifies three completed TX transactions, two acknowledged replies, the
original A1 callback flag, absence of a deferred fatal flag and unchanged NOR
outside the native writable filesystem partition. No observer alters guest
results or task state. It passes with the external image.
