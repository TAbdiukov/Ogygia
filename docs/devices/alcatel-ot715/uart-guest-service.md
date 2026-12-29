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
