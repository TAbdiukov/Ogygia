# OT-715 guest service channel survey

UART-2 static inspection of KK188451 (BF51G-1CALCN1), with addresses in
hexadecimal and the Thumb bit omitted from code addresses. The survey used
the external ROM and the repository's emulator source. It did not execute
guest code.

## Inputs

- **Confirmed.** The external `OT715_FIRMWARE` input was
  `C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat`, 6,291,456 bytes,
  SHA-256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
  The build label is at `0x03AF0028`. File offsets for the ROM addresses
  below are `address − 0x03A00000`. The low UART driver is copied from the
  block beginning at ROM `0x03F0C188` into low RAM at `0x5000`.
  Its copy descriptor starts at `0x03C40C2C`.
  [`OT715Machine.__init__`](../../../src/ot715/machine.py#L87) · [Low-driver address mapping](ot715-async-serial.md#timing-strictness-and-save-states)
- **Unknown.** Vendor protocol documentation and reference-side operation
  mapping. The requested directory `C:\Projects\w5200emu\third_party\reference\`
  is absent. The expected location for a matching decompiler listing is
  `third_party/reference/___103_KK188451 (BF51G-1CALCN1).dat.c`, using the
  ROM filename and repository's `.dat.c` convention. No names were supplied
  for vendor protocol references. Reference-dependent work is blocked at
  that directory.

## A. UART0 receive and dispatch

- **Confirmed.** The usual wired boot reaches the accessory initializer at
  `0x03DF1ABC` after detection at `0x03C20FDA`. The transport-open event
  reaches `0x03E243F2` and `0x03E25CA6`. The native UART0 low driver reads
  byte DATA through the helper at copied `0x7B34`, with IRQ 24 for RX.
  UART0 supplies serial bytes regardless of the host endpoint selected.
  [Wired accessory path](ot715-serial-accessory.md#original-producer-and-consumers) · [Low UART driver](ot715-async-serial.md#original-register-and-interrupt-evidence)
- **Confirmed.** The wired AT receive callback `0x03C4C1E0` appends bytes
  via `0x03C4C596` and queues firmware message `0x8014`, loaded at
  `0x03C4C22A`. The AT task receive loop starts at `0x03C4DED0` and calls
  `0x03C64CFA` at `0x03C4DF1C`. The dispatcher invokes line assembly
  `0x03C4D57C`, then calls `0x03C4C196`, which invokes the text parser
  `0x03C4C0A4`. Reply text enters the TX ring through `0x03C4B938`, with
  drain at `0x03C4C244`.
- **Confirmed.** The UART belongs to the AT text path after wired attach.
  The `+CPROT` branch can detach that AT consumer and select a different
  native receive path. The framed receive routine in section C
  belongs to the mode-16 branch.
  [B. Text commands and framing selection](#b-text-commands-and-framing-selection) · [C. Binary receive and operation evidence](#c-binary-receive-and-operation-evidence)

## B. Text commands and framing selection

- **Confirmed.** The prefix parser at `0x03C4D064` checks `A` and `T`
  individually. Token lookup at `0x03C4C61A` walks a trie using the string
  pool at `0x03C7D6E8` and halfwords at RAM `0x030E3AC8`. The copy-table
  entry at `0x03C40C14` maps that RAM table to ROM `0x03F3E698`. The
  132 terminal names below come from this traversal, with the common `AT`
  prefix omitted. At a node the first halfword's low 15 bits index a
  NUL-terminated edge string. A clear high bit marks a terminal with its
  token ID in the next halfword. The child indices start two halfwords
  after the node index. Terminal IDs span ROM `0x03F3E6CE–0x03F3EC40`.

~~~
%A %B &C &D &D1 &F &K &S &V &W &Y
+CALA +CALD +CAOC +CBC +CBST +CCFC +CCLK +CCWA +CEER
+CGACT +CGANS +CGATT +CGAUTO +CGCLASS +CGDATA +CGDCONT +CGMI +CGMM +CGMR
+CGPADDR +CGQMIN +CGQREQ +CGSMS +CGSN +CHLD +CIMI +CIWF +CLAN +CLCC +CLCK
+CLIP +CLIR +CMEE +CMGC +CMGD +CMGF +CMGL +CMGR +CMGS +CMGW +CMSS
+CNMA +CNMI +COLP +COPS +CPAS +CPBR +CPBS +CPBW +CPIN +CPMS +CPROT
+CR +CRC +CREG +CRES +CRLP +CSAS +CSCA +CSCC +CSCS +CSMS +CSQ
+FCLASS +FPR +FRH +FRM +FRS +FTH +FTM +FTS +GCAP +GMI +GMM +GMR +GSN
+ICF +IFC +IPR +PROV_WAP +TST +VTD +VTS +WS46
A D DL E H I L M O P Q S S0 S10 S12 S2 S3 S30 S32 S33 S4 S5 S6 S7 S8 S95 T V W X Z
\A \B \G \K \L \N
~~~

- **Confirmed.** `+CPROT` has token ID `0x2B` at ROM `0x03F3E9E6`.
  Its contiguous occurrence at `0x03C5BD84` is a response format, referenced
  by the formatter at `0x03C5B9EC`. That routine constructs capability
  responses for 0/V1.0/1 and 16/V1.1/16. In the mode-select path, token
  `0x2B` branches at `0x03C5C3A0` into `0x03C5BE7E`. The mode-16 branch
  passes selector `0x10` to `0x03E2448E` at `0x03C5BFDC`. That function
  detaches the AT consumer via `0x03C64C96` and opens the framed transport
  via `0x03E24C60`. The mode-0 branch instead reaches selector `0x12` at
  `0x03C5BFEA` and callback setup through `0x03E3D934`.
- **Inferred.** The fully specified mode-16 line is
  `AT+CPROT=16,"V1.1",16`, followed by the AT line terminator. This
  spelling follows the prefix and token checks above, the equals-form
  parser at `0x03C4C740`, the parsed argument comparisons at
  `0x03C5BEFE–0x03C5BF28`, and the version literal at `0x03C5C2E0`.
- **Unknown.** The exact bytes acknowledged on the serial wire after mode
  selection and which protocol sessions a connected host can complete.
  Static evidence from `0x03C5BF62–0x03C5BFBA` shows native message and
  reply dependencies before the switch. The names above establish parser
  vocabulary. They establish neither reply behavior nor a client allow-list.

## C. Binary receive and operation evidence

- **Confirmed.** For selector `0x10`, the open path `0x03E24C60` leads to a
  UART receive callback at `0x03E266A8`, registered through `0x03E272A2`
  using the pointer at `0x03E2732C`. The callback calls the frame receiver
  `0x03E279E2`, which checks for a leading `0x7E` and reads the following
  frame type. `0x03E2799A` picks the frame length rule.
  The data frame's 16-bit length is read big-endian at `0x03E278CC`.
  Successful frames reach the type dispatcher `0x03E26B28`. Its cases
  post message `0x4489` at `0x03E26C16` with the received type and
  associated bytes. The ID consumed by this switch is a link-layer type.

| Type IDs | ROM evidence | Read classification |
| --- | --- | --- |
| `0x02` | `0x03E27976–0x03E27992` checks length and records sequence. `0x03E26BC6–0x03E26BFC` allocates a variable-size message and copies received payload. | **Inferred** · not-read at this layer. It carries application payload whose operation remains unknown. |
| `0x0A`, `0x0B`, `0x0C` | `0x03E2791A–0x03E27974` compares or records link parameters. `0x03E26B66–0x03E26B90` routes fixed-size events. | **Inferred** · not-read. The established fields are link parameters. |
| `0x06`, `0x0D`, `0x0E`, `0x0F`, `0x15` | `0x03E279A6–0x03E279D2` selects short lengths. `0x03E26B70–0x03E26BC4` routes fixed-size events. | **Inferred** · not-read. The observed handler packages short link events and supplies no storage result. |

- **Confirmed.** The receive task's message switch at `0x03E2581A` sends
  `0x4489` through `0x03E25852` to `0x03E275F4`. For type `0x02` the
  branch at `0x03E27728` delivers payload to `0x03E273EA`, which copies
  it to a receive buffer and calls the registered event-4 callback at
  `0x03E27492`. The transport worker can pull buffered data via
  `0x03E24DDE → 0x03E27144` and pass it to `0x03E24B60`. That routine
  posts `0x5010` to the mailbox resolved as `0x5003`.
- **Confirmed.** Task dispatcher `0x03D4DBC4` routes `0x5010` through
  `0x03D4DC5C` to `0x03D0AA2E`. The latter decodes an application class
  at `0x03D0AA48`, branches on the application message kind at
  `0x03D0AA92`, and calls class methods after parameter decoding. The
  dispatcher compares the operation byte from the message at `+0x13`
  downstream, independently of the wire frame type. The 24-byte rows at
  `0x03D54C8C` describe argument layouts. `0x03D474AA` uses three-byte
  records from each row's first column. `0x03D4727C` uses 12-byte records
  from the other two columns below. Each record begins with the operation
  ID. These tables identify described payloads. Class method tables still
  determine operation semantics and availability.

| Class | Three-byte records, column +0 | Twelve-byte records, column +4 | Twelve-byte records, column +8 |
| --- | --- | --- | --- |
| `01` | `03D52CCF` · `80–86 89–8E` | `03D52CF8` · `80–88 8B–90` | `03D52DAC` · `80–87 8A–8C` |
| `02` | — | `03D53048` · `01–05 10–15 20–28 30–33 35 40 41` | `03D5318C` · `00–05 10–15 20–28 30–33 35 D1–D5 D7 E0–E8` |
| `06` | `03D5381E` · `80 82–85 87 88` | `03D53834` · `80–84` | `03D53870` · `80–87` |
| `0A` | `03D53A00` · `0A 80–90 94–96` | `03D53A40` · `0A–0E 80–8D` | `03D53B24` · `0A–0E 80–8D` |
| `0B` | `03D53E22` · `80–83` | `03D53E30` · `80–94` | `03D53F2C` · `80–93` |
| `10` | — | `03D540F0` · `80 81 C0–C4` | `03D54144` · `80–86` |
| `19` | `03D5423E` · `1E 1F` | `03D54244` · `1E–30` | `03D54328` · `1E–2A 80 81` |
| `1A` | `03D548E8` · `0A 1E 1F` | `03D548F4` · `0B–0E 1E–30` | `03D54A08` · `0B–0E 1E–2A 80` |

Every value in the table is hexadecimal. A dash denotes an empty column.
The table covers populated layouts in the `0x00–0x1A` class range consulted
by the service initializer at `0x03D0A870–0x03D0A898`.

| Application candidates | Evidence and read classification |
| --- | --- |
| Class `06`, query IDs `82`, `84`, `85` | **Inferred** · read, battery status and scale. Class registration at `0x03D424A6` installs method table `0x03D4F86C`. The query method `0x03D42974` returns a cached percentage, flags, or full-scale constant respectively, through `0x03D0A90A`. The original `+CBC` consumer uses the same three getters. [Battery consumer](ot715-virtual-battery.md#original-at-battery-consumer) |
| Class `01`, query IDs `81–83` | **Inferred** · read, sound service state. Registration at `0x03D186D2` installs `0x03D4F4B4`, the same method table that supplies the sound dispatcher at `0x03D1920A`. Query method `0x03D188F6` branches to `0x03D1893C`, `0x03D1894A`, or `0x03D1894E` for these IDs and loads fields into the reply. [Sound service evidence](ot715-game-audio-investigation.md) |
| Classes `19` and `1A`, operation `1E` | **Inferred** · read, indexed record data. Class methods `0x03D2CE6A` and `0x03D2D90A` reach the shared dispatcher `0x03D2DED4`. Case `1E` calls `0x03C6F508` at `0x03D2E4C2` with a record selector and reply buffers. The producer at `0x03C6B6B6` bounds the selector and fills those buffers. The selected database's phonebook or calendar identity remains unresolved. |
| Other listed application IDs and the alternate mode-0 service | **Unknown** · argument descriptors and operation numbers do not establish read semantics. The mode-0 path beginning at `0x03E3D934` has its own callback setup. No confirmed address-and-length memory or flash read was found. |

- **Inferred.** `+CPBR` is a text phonebook read candidate. Token `0x65`
  at `0x03F3E9BA` and `+CPBR:` response formats at
  `0x03C57908` and `0x03C5791C` point to indexed records with fields.
  This evidence is outside the binary ID table.

## D. Reset-time service entry

- **Confirmed.** In the supplied image the reset vector destination at
  `0x03C00020` is `0x03C005B0`. There is a conditional alternate ROM
  branch at `0x03C00820` to `0x03FE8000`, via the target literal at
  `0x03C0090C`. The decision at `0x03C007CC–0x03C00814` checks two flash
  halfwords and RAM markers at `0x03000004` and `0x03000570`. The raw
  image's initialized RAM word for the first marker fails the comparison
  at `0x03C007FC`. This decision contains no read of UART flags or modem
  inputs. The target address is inside the mapped image.
- **Confirmed.** The emulator starts at PC zero with the native vector
  alias. Its serial cable option supplies board accessory inputs and UART0
  modem levels for native wired attachment, with the later firmware handler
  at `0x03C20FDA`. There is no dedicated line-selected boot service option
  or helper-image load in the OT-715 launcher and machine startup paths.
  [`cli.build_parser`](../../../src/ot715/cli.py#L121) · [`OT715Machine.__init__`](../../../src/ot715/machine.py#L64) · [Virtual cable inputs](../../../src/ot715/machine.py#L165)
- **Unknown.** Whether a physical line-state-selected boot service exists.
  The alternate reset target is established, but its role, whether it
  represents a separately supplied helper, and any such helper's size are
  unknown. Inspection stopped at the target address.

## Verdict

| Question | Verdict | Evidence |
| --- | --- | --- |
| Guest main firmware offers a serial read-memory or flash operation | **Unknown** | [C](#c-binary-receive-and-operation-evidence) identifies application layout tables and several service getters. None of the classified paths exposes general memory or flash reads. |
| Guest firmware has a text-to-binary switch | **Yes** | [B](#b-text-commands-and-framing-selection) traces `+CPROT` dispatch and handoff. [C](#c-binary-receive-and-operation-evidence) identifies the framed receiver. |
| Emulator models a separate line-selected boot-time service entry | **No** | [D](#d-reset-time-service-entry) identifies the implemented native reset and virtual accessory path. Physical service-entry behavior remains open. |

## Reference cross-check

**Confirmed.** `docs/devices/alcatel-ot715/alcatel-serial-protocol-notes.md`
was absent. This cross-check used the two linked Gammu C files for the
reference facts and the same BF51G-1CALCN1 ROM as UART-2 for the targeted
comparisons. The emulator was not run. No vendor PC tool or helper image
was inspected.

### Reference wire format and operation IDs

| Item | Reference behavior and classification |
| --- | --- |
| Text switch | **Confirmed.** Gammu queries `AT+CPROT=?` and uses the last version the phone advertises. It sends `AT+CPROT=16,"V1.1",16` or `AT+CPROT=16,"V1.0",16` followed by CR. The arguments are the protocol selector, version string, and final numeric parameter, respectively. [Gammu version reply](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L255-L289) · [`ALCATEL_SetBinaryMode`](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L294-L330) |
| Link initialization | **Confirmed** · not-read. Gammu initializes AT and probes with `AT` followed by CR. It tries a binary Disconnect if AT initialization or the probe fails, then retries AT initialization. The binary path requests hardware flow control through `+IFC` before the capability query and switch. On success it installs the Alcabus handler, sets outgoing sequence to 0 and expected incoming sequence to 1, sends a six-byte Connect frame with parameter octets `0A 04 00`, and waits for Connect ACK. [AT initialization](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L560-L597) · [Binary switch](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L294-L330) · [Link initialization](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L223-L245) · [Connect layout](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L26-L43) |
| Data frame `0x02` | **Confirmed** · application carrier. Wire order is start marker, type, sequence, two length octets, payload, and the XOR of all preceding octets. Gammu transmits zero as the high length octet and uses only the low octet on receive. It copies payload bytes directly, with no stuffing. Its start marker and sequence-wrap limit are symbols in the supplied C file. Their numeric definitions are **Unknown** from these two files. [Frame transmit](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L18-L74) · [Frame receive](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L102-L179) · [Data message ID](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L4050-L4068) |
| ACK, control, and retry | **Confirmed** · not-read. The regular ACK carries the next expected sequence and is four bytes including the checksum. Gammu accepts a four-byte Control, a six-byte Connect ACK, and a three-byte Disconnect ACK. It resynchronizes the incoming counter on unexpected data sequence and does not validate the ACK sequence. A bad checksum produces a warning, then data still reaches dispatch and gets ACKed. The link code continues partial host sends. It polls for connect or disconnect completion with 1 ms sleeps and a counter cutoff at 10. There is no frame retransmission in this file. Control type numbers and higher-layer resend policy are **Unknown** from the two files. [Link send and wait](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L39-L99) · [Receive and ACK](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c#L113-L210) |
| Read-session setup IDs | **Confirmed** · not-read. Gammu attaches (`7C/20`), starts a session (`7C/80`), selects the database (`20` then `22` under its database selector), and begins transfer (`7C/81`). It waits for a follow-up reply after the second selection and after begin. The database selector is `64` for Calendar, `68` for To-do, or `6C` for Contacts. Begin uses `00`, `02`, or `01` respectively. These are application IDs within frame type `02`. [Database selectors](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L57-L69) · [Session IDs](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L340-L367) · [Session order](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L469-L509) |
| Read IDs `2F`, `30`, `1F` | **Confirmed** · read. Respectively, list record IDs, list available field IDs for a record, and fetch one field value. The operations are shared across the three databases. [Record IDs](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L685-L759) · [Field IDs](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L772-L830) · [Field value](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L938-L1029) |
| Read IDs `0B`, `0C` | **Confirmed** · read. List category IDs and fetch category text, for Contacts and To-do. The category list selectors are `96` and `9B` respectively. [List selectors](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L67-L69) · [Category list](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L1035-L1093) · [Category text](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L1160-L1198) |
| Serial settings | **Confirmed.** The driver recommends trying 19,200 baud after a switch timeout at another speed. It asks for bidirectional hardware flow control. Parity, data bits, stop bits, and physical DTR/RTS pin handling are **Unknown** from these two files. [Switch and speed hint](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L294-L324) · [Delegated AT setup](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L560-L595) · [UART-1 line cross-check](uart-exposure.md#line-settings-from-the-reference) |

### ROM comparisons

| Evidence | Result | BF51G-1CALCN1 finding |
| --- | --- | --- |
| R1 · Switch literal and handler | Match for V1.1. Mismatch for V1.0 with selector 16. Full wire strings not found. | **Confirmed.** The main ROM before `0x03FE8000` contains the `+CPROT:` response prefix at `0x03C5BD84` and separate `V1.1` strings at `0x03C5BD98` and `0x03C5C2E0`. The text trie token at `0x03F3E9E6` reaches handler `0x03C5BE7E`. Selector 16 at `0x03C5BEFE`, the version compare at `0x03C5BF0A–0x03C5BF14`, and the explicit third argument check at `0x03C5BF24–0x03C5BF28` establish the V1.1 form. `0x03C5BFDC` hands off to `0x03E2448E`. The V1.0 literal at `0x03C5C2E8` is reached through the selector-0 branch at `0x03C5BF2A–0x03C5BF36`. |
| R2 · Start marker and payload | Match in marker handling and byte copying. Length mismatch above 255 payload bytes. | **Confirmed.** `0x03E27A0C–0x03E27A10` requires `0x7E` at a frame start. `0x03E27A34` reads type and `0x03E2799A` selects the length rule. For type `0x02`, `0x03E278CC` reads bytes 3 and 4 as a big-endian length and `0x03E27976–0x03E27992` checks that length and extracts byte 2 as sequence. The receiver copies payload as bytes at `0x03E26AE4` and the sender passes payload bytes directly to the frame builder at `0x03E27276–0x03E2727E`. The ROM caps negotiated payload length at 260 at `0x03E27966–0x03E27972`. The supplied Gammu reader uses only the low length octet. |
| R3 · XOR checksum | Match in arithmetic. Mismatch in corrupt-data handling. | **Confirmed.** `0x03E27AC8` starts with `0xFF`, XORs each octet before the checksum and XORs `0xFF` again at `0x03E27B0C–0x03E27B12`. The two constants cancel, yielding the reference's zero-initialized XOR. TX stores it at `0x03E27D42`. RX compares at `0x03E2761A–0x03E27626`. Bad type-`02` data bypasses application dispatch and produces `0x15` at `0x03E27732–0x03E27744`. Gammu's reader still dispatches the data after logging the discrepancy. |
| R4 · Link control | Match in the observed control roles. Mismatch in ACK sequence validation. | **Confirmed.** ROM type `0x0A` enters connection processing at `0x03E27678`, and `0x0C` advances that state at `0x03E27692 → 0x03E27DB0`. The `0x0A` handler has a branch that emits a six-byte `0x0C` at `0x03E2768A–0x03E27690`. The ROM accepts the reference Connect parameters on the checks at `0x03E2793C–0x03E27972`, reducing the first parameter to 1 and the advertised 1024-byte length to 260. The receiver queues `0x06` or `0x0F` with the incremented data sequence at `0x03E27466–0x03E27486` and checks those types' incoming sequence at `0x03E276B6–0x03E27716`. Gammu's ACK path omits that check. |
| R5 · Application dispatcher | Match for the five read opcodes below. | **Confirmed.** Frame `02` reaches the application dispatcher `0x03D0AA2E` along the path in [C](#c-binary-receive-and-operation-evidence). The extractor at `0x03D0D5F2` reads class from payload byte 2 bits 7–2. The operation is payload byte 3, at offset `+0x13` in the firmware message. Class methods `0x03D2CE6A`, `0x03D2D90A` and `0x03D2CFB0` reach record dispatch `0x03D2DED4` and its jump table `0x03D2DF08`. Classes `1A` and `1B` share the category dispatcher at `0x03D2D062`. The revised rows below compare the actual arguments and results. |
| R6 · Session setup | Partial match in IDs. | **Confirmed.** The ROM descriptors have `20` and `22` in the second column for classes `19`, `1A` and `1B`, and `80` and `81` in both twelve-byte columns of class `1F` at `0x03D54F74`. **Unknown.** The complete reference attach/start/select/begin exchange and reply order for this ROM. Descriptor overlap alone does not establish it. |
| R7 · Separate boot entry | No corresponding reference evidence. | **Confirmed.** The unchanged [reset comparison](#d-reset-time-service-entry) at `0x03C007CC–0x03C00814` uses flash and RAM values. Native wired attachment at `0x03C20FDA` is a later path. The emulator's virtual cable supplies accessory and UART inputs to that path. **Unknown.** Whether separate physical hardware has a line-selected entry. |

**Confirmed.** UART-2's descriptor range needs one correction for these
reads. The loop at `0x03D0A870–0x03D0A898` scans 27 registration slots.
Registration at `0x03D0D400–0x03D0D41A` assigns the class byte separately
from the slot. Calls at `0x03D2CD82`, `0x03D2D7FE`, and `0x03D2CEA2`
register classes `19`, `1A`, and `1B`. The class-`1B` descriptor row at
`0x03D54F14` points to `0x03D5455A` (`0A 1E 1F`), `0x03D54564`
(`0B–0E 1E–30`), and `0x03D54678` (`0B–0E 1E–2A`). Those lists have
3, 23, and 17 entries, respectively.

**Inferred.** The reference's Calendar, To-do, and Contacts database labels
map to ROM classes `19`, `1A`, and `1B` from wire selectors `64`, `68`,
and `6C` in R5 and the matching record reads below. The category selector
test at `0x03D2CFF0–0x03D2D00E` independently matches Contacts `96` with
`1B` and To-do `9B` with `1A`. The read classifications use the ROM
handlers' arguments and results.

### ID re-classification

| Layer and IDs (hex) | UART-2 classification | Revised classification and ROM evidence |
| --- | --- | --- |
| Link `02` | Inferred not-read carrier, application operation unresolved | **Confirmed** · carrier. `0x03E27728 → 0x03E273EA` delivers the payload. The application operation is decoded separately in R5. |
| Link `0A`, `0C` | Inferred not-read, link parameters | **Confirmed** · not-read, connection request and acknowledgement from the state changes and response in R4. |
| Link `0B` | Inferred not-read, link parameters | **Confirmed** · not-read, link event. `0x03E27654–0x03E27658` routes it to the short `0E` reply at `0x03E276A2`. The exact reason for the event is **Unknown**. |
| Link `06`, `0F` | Inferred not-read, short link events | **Confirmed** · not-read, regular and alternate sequence acknowledgements from R4. The reference's symbolic Control name for `0F` is **Inferred** from the matching length and ACK handling. |
| Link `0D`, `0E` | Inferred not-read, short link events | **Inferred** · not-read, disconnect request and acknowledgement. `0x03E276AA–0x03E276B4` sends `0E` on `0D` in active states. Receiving `0E` clears link state at `0x03E27DD2–0x03E27DFE`. This matches the reference's teardown and three-byte acknowledgement roles. |
| Link `15` | Inferred not-read, short link event | **Confirmed** · not-read, checksum failure response, from R3. The supplied reference does not identify this type by number. |
| Classes `19`, `1A`, `1B`, op `1E` | Inferred read, indexed record data in `19` and `1A` | **Confirmed** · read, indexed record data in all three classes. The shared case at `0x03D2E474` calls the bounded producer via `0x03D2E4C2 → 0x03C6F508 → 0x03C6B6B6`. A corresponding Gammu opcode is **Unknown**. |
| Classes `19`, `1A`, `1B`, op `2F` | Unknown operation from descriptors. `1B` absent. | **Confirmed** · read, list record IDs. Case `0x03D2EA04` enumerates records through the call at `0x03D2EA66`, then copies 32-bit IDs and increments the reply count at `0x03D2EAB4–0x03D2EACE`. |
| Classes `19`, `1A`, `1B`, op `30` | Unknown operation from descriptors. `1B` absent. | **Confirmed** · read, list field IDs for a record. Case `0x03D2E1D6` resolves a 32-bit record ID, calls the field enumerator at `0x03D2E226` and returns a count and field-ID bytes at `0x03D2E272–0x03D2E278`. |
| Classes `19`, `1A`, `1B`, op `1F` | Unknown operation from descriptors. `1B` absent. | **Confirmed** · read, fetch a field value. Case `0x03D2E280` resolves a record ID and field selector, calls the field getter at `0x03D2E2B6`, and builds a typed field-value reply at `0x03D2E2D0–0x03D2E344`. |
| Classes `1A`, `1B`, op `0B` | Unknown operation from descriptors. `1B` absent. | **Confirmed** · read, list category IDs. `0x03D2D0B0–0x03D2D112` checks the class and list selector, calls the list getter and returns a count and category IDs. |
| Classes `1A`, `1B`, op `0C` | Unknown operation from descriptors. `1B` absent. | **Confirmed** · read, fetch category text. `0x03D2D11A–0x03D2D138` validates the lookup. `0x03D2D192` calls the getter for each requested category and `0x03D2D1AA–0x03D2D1D8` returns the text bytes with a bounded length. |
| Remaining IDs and mode-0 service | Unknown | **Unknown.** The reference describes a different mode selection. The remaining handlers and alternate mode-0 callback at `0x03E3D934` have no new read classification here. |

**Confirmed.** Gammu's `GetMemory` path for handset memory reads Contacts
records through the ID, field list, and field-value operations. Its file-part
getter is marked unsupported. In the matched ROM handlers, the lookup
inputs are record, field, or category IDs. No matched handler accepts a
general memory address and length. [Gammu contact getter](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L1487-L1507) · [File function table](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c#L4212-L4219)

### Revised verdicts

| Question | UART-2 | UART-2b | Evidence |
| --- | --- | --- | --- |
| Guest main firmware offers a serial read-memory or flash operation | Unknown | **Unknown** | R5 and the re-classification table establish record and category reads. The remaining application operations and mode-0 callback are unresolved. |
| Guest firmware has a text-to-binary switch | Yes | **Yes** | **Confirmed** by R1's mode-16 V1.1 handoff and R2's framed receiver. |
| Emulator models a separate line-selected boot-time service entry | No | **No** | **Confirmed** for the audited startup and cable paths in R7 and [D](#d-reset-time-service-entry). |

**Inferred.** The flash-backup gate for UART-4 remains unmet. The verified
reads provide record data, and the evidence identifies no operation for
the flash-read allow-list. A live read-session exchange is also **Unknown**.
