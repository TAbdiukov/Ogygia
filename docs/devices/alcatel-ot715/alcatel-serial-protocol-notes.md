# Alcatel serial protocol notes

## Sources

**Confirmed.** The following Gammu `master` files were fetched on 2026-12-29
UTC. The GitHub views loaded. The raw URLs supplied the complete text for
line references.

| Gammu file | Fetched (UTC) | Use |
| --- | --- | --- |
| [`libgammu/phone/alcatel/alcatel.c`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c) | 2026-12-29 | Supported models, text handoff, and record reads |
| [`libgammu/protocol/alcatel/alcabus.c`](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c) | 2026-12-29 | Link transmit and receive behavior |
| [`libgammu/protocol/alcatel/alcabus.h`](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.h#L13-L51) | 2026-12-29 | Marker, type IDs, sequence limit, and link state |
| [`libgammu/phone/alcatel/alcatel.h`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.h#L43-L105) | 2026-12-29 | Version and session state definitions |

## Text to binary

1. **Confirmed.** Gammu initializes AT and probes with `AT` plus carriage
   return (CR). If either fails, it attempts a binary disconnect and
   repeats AT initialization.
   [`alcatel.c:560–597`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L560-L597)
2. **Confirmed.** Before switching, Gammu requests bidirectional hardware
   flow control. It queries `AT+CPROT=?` plus CR and selects the last version
   in the successful reply. It sends `AT+CPROT=16,"V1.1",16` or
   `AT+CPROT=16,"V1.0",16` followed by CR. A switch timeout at another baud
   rate prompts a 19,200-baud hint. Physical parity, stop bits and DTR/RTS
   handling are **Unknown** from these files.
   [`alcatel.c:255–320`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L255-L320)
3. **Confirmed.** On handoff, Gammu installs Alcabus, initializes the TX
   sequence to 0 and expected RX sequence to 1, then sends Connect with
   parameter bytes `0A 04 00`. It waits for a connection acknowledgement
   before opening a database session.
   [Handoff](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L321-L334) · [Connect payload](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L28-L38) · [Sequence setup](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L223-L238)

## Frames, acknowledgement and timeouts

- **Confirmed.** A data frame has this order: marker `7E`, type `02`,
  sequence, high length byte, low length byte, payload, checksum. Gammu
  transmits zero in the high length byte and reads only the low byte.
  It copies payload bytes directly, without byte-stuffing. The last byte
  is the XOR of every preceding byte, including the marker.
  [`alcabus.h:13–36`](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.h#L13-L36) · [`alcabus.c:44–74`](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L44-L74) · [`alcabus.c:113–171`](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L113-L171)
- **Confirmed.** Data counters wrap after `3D` to 0. For an unexpected data
  sequence Gammu adopts the received value before advancing. It dispatches
  data and sends an ACK containing the next expected sequence. After
  sending ACK sequence 0, it expects 1. A bad XOR produces a warning and
  still takes the data path. The receive code does not validate ACK
  sequence. Control `0F` receives no reply and leaves a pending wait in place.
  [`alcabus.h:35–36`](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.h#L35-L36) · [`alcabus.c:44–63`](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L44-L63) · [`alcabus.c:146–217`](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L146-L217)
- **Confirmed.** The link code continues partial host sends. There is no
  frame retransmission in that code. Connect and disconnect poll for a
  reply with 1 ms sleeps until a counter reaches 10. The counter starts
  from the last host send's byte count. The AT probe passes timeout
  argument `2`, the switch uses `4`, and database reads use `64` per wait.
  The helper's timeout units and retry policy are **Unknown** from these files.
  [Link waits](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L79-L98) · [AT probe](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L586-L594) · [Switch waits](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L303-L312) · [Database timeout](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L47-L50) · [Database waits](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L752-L761)

**Confirmed.** Link types are hexadecimal. Lengths include marker and
checksum. A `no` classifies control traffic or a carrier whose payload
determines whether it reads.
[`alcabus.h:13–36`](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.h#L13-L36) · [Transmit lengths](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L28-L74) · [Receive lengths](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L124-L159)

| Type | Role | Frame length | Reads only? yes/no |
| --- | --- | --- | --- |
| `02` | Application data carrier | 6 + payload length | no |
| `06` | Data ACK | 4, including a sequence byte | no |
| `0A` | Connect | 6 | no |
| `0C` | Connect ACK | 6 | no |
| `0D` | Disconnect | 3 | no |
| `0E` | Disconnect ACK | 3 | no |
| `0F` | Control | 4 | no |

## Application reads

**Confirmed.** Gammu attaches, opens a session, selects a database in two
steps, and begins transfer. It waits for an extra reply after the second
selection and after begin. Calendar, To-do, and Contacts use selectors
`64`, `68`, and `6C`, with begin values `00`, `02`, and `01` respectively.
The table lists application selectors and opcodes within frame type `02`.
[Selector definitions](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L57-L69) · [Setup fields](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L340-L367) · [Setup order](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L467-L509)

| Selector/opcode (hex) | Role and source | Reads only? yes/no |
| --- | --- | --- |
| `7C/20`, `7C/80` | Attach and start session | no |
| Database/`20`, Database/`22` | Select database | no |
| `7C/81` | Begin transfer | no |
| Database/`2F` | List record IDs, with further reply blocks when indicated. [`alcatel.c:685–761`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L685-L761) | yes |
| Database/`30` | List field IDs for a record. [`alcatel.c:772–830`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L772-L830) | yes |
| Database/`1F` | Fetch a typed field value. [`alcatel.c:938–1029`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L938-L1029) | yes |
| Contacts or To-do/`0B` | List category IDs. [`alcatel.c:1035–1093`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L1035-L1093) | yes |
| Contacts or To-do/`0C` | Fetch category text. [`alcatel.c:1160–1198`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L1160-L1198) | yes |

**Confirmed.** The reference's handset `GetMemory` fetches contact records.
The driver's file-part read is unsupported. These sources identify no raw
flash read.
[Contact handler](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L1487-L1507) · [File-part entry](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L4212-L4219)

## Phone families and machine profiles

- **Confirmed.** The driver lists BE5 (501 and 701), BF5 (715), and BH4
  (535 and 735). The header associates BE5 with V1.0 and 715, 535, and 735
  with V1.1, grouping the latter three under BF5 in that comment. Both
  files place 715 in BF5. Neither list names the OT-756.
  [Driver families](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L12-L23) · [Header versions](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.h#L57-L69)
- **Inferred.** The family listing alone suggests applicability to the
  emulated BF51G-1CALCN1. **Confirmed.** UART-2 and its cross-check establish
  the V1.1 switch at `0x03C5BE7E → 0x03E2448E`, the dispatcher at
  `0x03D0AA2E`, and five matching reads. This ROM uses both data length
  bytes and rejects bad checksums. Full session compatibility and any raw
  flash read remain **Unknown**.
  [UART-2 ROM comparison](uart-guest-service.md#rom-comparisons) · [Verdicts](uart-guest-service.md#revised-verdicts)
- **Confirmed.** `ot715` exposes wired UART0 at `0x0600A000`. OT-756 uses
  the same base for its wired and raw UART0 endpoints with a separate native
  attachment path. The OT-715 cable's guest line timing and modem inputs
  are documented in UART-1.
  [UART banks](uart-exposure.md#2-uart-banks) · [Line settings](uart-exposure.md#line-settings-from-the-reference)
- **Inferred.** Keep endpoint and UART association, accessory inputs and
  line settings, text switch, framing limits, ACK and timeout rules, and
  the read-operation allow-list in machine profiles keyed by `ot715` and
  `ot756`. These are the points of variation exposed by the two UART
  paths and the reference comparison. A flash address map belongs there
  if a flash read is established. OT-756's framing, read IDs and flash
  read availability are **Unknown** here.
  [OT-756 UART guide](../alcatel-ot756/uart.md#original-wired-at-and-force-checkbox-acceptance) · [UART-2 ROM comparison](uart-guest-service.md#rom-comparisons)
