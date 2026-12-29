# Service utility v1.11 read path

## Scope and inventory

**Confirmed.** UART-6 inspected the two supplied files offline. Python
3.15.2, pefile 2024.8.26 and Capstone 5.0.7 were available. The work used
streamed hashing, memory-mapped PE access, and bounded x86 disassembly of
native host code. Neither the utility nor the emulator was run. Embedded
applications were treated as opaque byte ranges. The client and profiles
were outside the change.

| Input | Bytes | SHA-256 |
| --- | ---: | --- |
| service utility v1.11 | 147,759,104 | `24bf6fbe4c76c01d713c98228566bf78964bd944c378f7667e386c41b88266bc` |
| D2XX DLL | 176,128 | `391644ee8db7dd5fe5ceaf612ea963280a54e4f4e03af8faf2008c35039a3c06` |

**Confirmed.** Both files are i386 PE32 (machine `014C`, magic `010B`),
subsystem 2. Timestamps below are COFF header values. Addresses in the
code survey are preferred virtual addresses. File offsets are identified
explicitly.

| PE field | service utility v1.11 | D2XX DLL |
| --- | --- | --- |
| Image base and entry RVA | `00400000` and `0007C560` | `10000000` and `00006D73` |
| COFF timestamp | `2A425E19` (1992-06-19 22:22:17 UTC) | `44742B4B` (2006-05-24 09:45:47 UTC) |
| Characteristics | `818E` | `2102` |
| Resource directory RVA and size | `084DF000`, `0DE8` bytes | `0002A000`, `03DC` bytes |
| Resource entries and summed payload sizes | 48 leaves, 22,940 bytes | 2 leaves, 826 bytes |
| Overlay | 0 bytes | 0 bytes |
| File and product version | v1.11 supplied with the input | `3.01.07` from version resource at file offset `0280A0` |

**Confirmed.** Section locations and raw sizes come from the section
headers. About 91.4% of the utility lies in `.easy0`. The table describes
storage regions, with no assignment of the bulk region to individual
handset images.

| Input | Section | RVA | File offset | Raw size (hex) |
| --- | --- | --- | --- | --- |
| Utility | `.easy0` | `00001000` | `00001000` | `080D8000` |
| Utility | `Themida` | `080D9000` | `080D9000` | `00406000` |
| Utility | `.easy1` | `084DF000` | `084DF000` | `0022A000` |
| Utility | `.pasy2` | `08709000` | `08709000` | `0000098B` |
| Utility | `.import` | `0870A000` | `0870A000` | `00002000` |
| Utility | `.vmdyn` | `0870C000` | `0870C000` | `00001000` |
| Utility | `.vmstack` | `0870D000` | `0870D000` | `00002000` |
| Utility | `.vmtbl3C` | `0870F000` | `0870F000` | `00001000` |
| Utility | `.vmtbl3D` | `08710000` | `08710000` | `00001000` |
| Utility | `.vm3Cref` | `08711000` | `08711000` | `004DF000` |
| Utility | `.vmcode` | `08BF0000` | `08BF0000` | `000FA000` |
| DLL | `.text` | `00001000` | `00001000` | `00020000` |
| DLL | `.rdata` | `00021000` | `00021000` | `00005000` |
| DLL | `.data` | `00026000` | `00026000` | `00002000` |
| DLL | `.rsrc` | `0002A000` | `00028000` | `00001000` |
| DLL | `.reloc` | `0002B000` | `00029000` | `00002000` |

**Confirmed.** The large-section SHA-256 values cover the full raw section
ranges above. The hashes do not identify individual payloads inside them.

| Section | SHA-256 |
| --- | --- |
| `.easy0` | `9b7ada3df72b79e0095e93c28bf66b4a041b032263e2d43d944873ddf949d6c7` |
| `Themida` | `c901309d48c3b79de3fa96c406de7c327cf52c9f1602497eeab707e69db6294f` |
| `.easy1` | `cebdc6877e28b760f6713a48aa3a27c7e9066b1d237d7e6431e52ce830adf390` |
| `.vm3Cref` | `ad07be69889699990481a7d838c61d58df8cc7d07321585c41b1b20b3b2e514b` |
| `.vmcode` | `94c51585a8406d8d1e3ec8b0640f65612b6b9175cd9012054b4239719cc0376c` |

**Confirmed.** The utility names 16 D2XX imports in the IAT at
`084C38B0–084C38EC`. All 16 are present among the DLL's 75 exports.
The DLL also exports `FT_OpenEx` (ordinal 27), `FT_SetLatencyTimer`
(29) and `FT_GetLatencyTimer` (30). The full export inventory is in the
local artifacts.

| D2XX imports | Host thunks (same order) |
| --- | --- |
| `FT_Open`, `FT_Close`, `FT_Read`, `FT_Write` | `469298`, `4692A0`, `4692A8`, `4692B0` |
| `FT_SetBaudRate`, `FT_SetDataCharacteristics`, `FT_SetFlowControl`, `FT_ResetDevice` | `4692B8`, `4692C0`, `4692C8`, `4692D0` |
| `FT_SetDtr`, `FT_ClrDtr`, `FT_SetRts`, `FT_ClrRts` | `4692D8`, `4692E0`, `4692E8`, `4692F0` |
| `FT_Purge`, `FT_SetTimeouts`, `FT_GetQueueStatus`, `FT_ListDevices` | `4692F8`, `469300`, `469308`, `469310` and `469318` |

**Confirmed.** Filtered strings were counted across the small PE
resources and utility import section, plus the DLL's read-only data
section. These bounds keep the sweep out of bulk sections and embedded
application data. The utility yielded 48 ASCII and 47 UTF-16LE matches.
The DLL yielded 34 ASCII and zero UTF-16LE matches. The local inventory
retains 80 of the 129 hits with offsets under
`artifacts/devices/alcatel-ot715/uart6/`. Examples are the read option at
file offset `080D7189`, port control at `080D6DC3`, and speed options
115200, 270833 and 406250 at `080D6FF6`, `080D6FFE` and `080D7006`.

## Read handler and shared port setup

**Confirmed.** Resource `RCDATA/TMAINFORM/0` has file offset `080D6740`
and size 3,226. It links the Start control to `Button_StartClick` at
file offset `080D72AF`. Read is radio item 1. The startup reference at
`0047C59A` resolves to class table `0047681C` and method entry `00476A6C`.
The Start handler `0047BF7C` schedules callback `0047BD2C`. The worker
selects item 1 at `0047BE07–0047BE0C` and calls full backup at
`0047BE3C → 0047B290`.

| Shared step | Evidence |
| --- | --- |
| Select and open | **Confirmed.** The worker reads the port selection at `0047BD5B–0047BD72`. The D2XX branch enumerates by index with flags `40000002` at `0046940C` and opens the selected numeric index with `FT_Open` at `00469434`. The index comes from enumeration. |
| Initial format and reset | **Confirmed.** Worker `0047BD77–0047BD89` supplies 115200 and format arguments `8, 0, 0`. The D2XX setup calls ResetDevice at `00469791`, SetTimeouts at `004697A4` with 1,000 ms for both directions, and SetDataCharacteristics at `004697B9` with stored data bits, stop bits and parity fields. **Inferred.** The worker's initial arguments correspond to 8N1. |
| Flow and baud | **Confirmed.** The setup passes flow mode 0, XON `11` and XOFF `13` to SetFlowControl at `004697CC`, then calls SetBaudRate at `004697DD` with the stored baud. Mode 0 selects disabled flow control. Later speed changes are visible in the detection path at `00478FA6–0047902B`. |
| Modem lines and purge | **Confirmed.** The D2XX setup conditionally clears RTS at `004697F5` and sets RTS at `00469800` with no intervening sleep. The shared purge routine has mask 2 at `00469681` and mask 1 at `00469692`. DTR set and clear wrappers call the DLL at `004696B9` and `004696C6`. **Unknown.** A DTR transition required on the read path, or the configured latency timer value. |

## Preliminary exchange

**Confirmed.** The shared worker calls `0047AE7C` before selecting Read.
One route sends an initial single-byte probe at `0047AEC5` and sleeps
200 ms at `0047AECF`. At `004754FF–00475559` the code supplies 115200,
2400, then 115200. The format arguments are `8, 0, 2` at 115200 and
`8, 0, 0` at 2400. It sends fixed binary control blocks of 11 and 3
bytes at `00475510` and `0047553D`, with 200 ms sleeps after each and
another 200 ms after the return to 115200. The receive calls at
`0047557F`, `004755B9` and `004755F7` request 16, 1 and 2 bytes.
`004755C4` checks `10` in the one-byte reply.

**Confirmed.** The common setup uploads an application before the flash
read. `0047AF30 → 00475630` passes a source span at file offset
`00088B7C` of 4,965 bytes (`1365`). Its SHA-256 is
`3a0e792a91100fe3e22dc33905f7c954e187ef4d9c0d182c805ec643909bfd0a`.
This is the input length to the host sender, distinct from total
serial traffic. A second application-send call site
`0047AFD1 → 004764BC` takes a length from a descriptor returned by
`0047637C`. **Unknown.** Its selected image and length on an actual
handset. The survey did not inspect the application bodies.

## Read command, replies and output

| Item | Static evidence |
| --- | --- |
| Request shape | **Confirmed.** The loop at `0046B593–0046B5BA` sends decoded opcode `11`, then a little-endian 16-bit length and little-endian 32-bit address. The field writers are `0046A91C` and `0046A960`. The path can XOR each byte with `AA` when its transport flag is set, at `0046A8DC–0046A99A` for scalars, `0046A824` for buffers and `0046A8BF` on receive. This is byte masking. The read request has no separate start byte, sequence byte or checksum field. |
| Reply shape | **Confirmed.** `0046AE38` accepts decoded marker `1A`, then reads a little-endian 16-bit payload size. It waits for size plus five bytes total, with payload beginning at byte 3 and a two-byte checksum after it. `0046AC50` computes the negative sum of payload bytes modulo 65,536. `0046AEA6` compares it with the transmitted value. The read packet path shows fixed byte positions and no byte-stuffing. |
| Reply control and errors | **Confirmed.** `0046AEAF` sends decoded `FF` on checksum disagreement. `0046AED0` sends `01` after a valid response. If the reply routine returns failure, `0046B5E0` and `0046B606` each send `FF` and make one further receive call. The repeat asks for another reply to the current read. The read-wait helper at `0046A7C4` polls with 1 ms sleeps on idle and a limit of ten increments of its software timer counter. **Unknown.** That counter's interval on a physical connection. |
| Address and chunking | **Confirmed.** `0047B2FF` reads a detected base and size and `0047B33A` optionally reads a second region. `0046B544` computes the end as base plus size. The word at `0047DF3C` is `2000` (8,192 bytes). `0046B584–0046B58F` shortens the last request and `0046B61F–0046B625` advances by the returned length. The BF5-labelled detection branch at `00478DFB–00478E0C` uses bases `03C00000` and `03A00000`. **Unknown.** The regions reported by an OT-715 plugged into the utility. |
| Progress and disk output | **Confirmed.** `0046B55F–0046B576` supplies current offset to the progress callback `00477854`. `0047B3DF` builds a container and `0047B4B0` writes its returned byte count to the chosen `.FullBackup` file. `0046BE88–0046BE93` builds magic `45 33 46` and version 1. `0046BE9C–0046BF9F` assembles a `0804`-byte header with four fixed-width UTF-16 fields. The formatter appends a 16-bit check and builds data blocks from chunks of up to `2000` bytes. The writer also detects create and short-write failures. |

## Classification and profile implications

**Confirmed.** Classification **C**, different entry mechanism. The
utility reaches its read loop through an application upload. The
following deltas compare the observed host paths.
[OT-715 ROM comparisons](uart-guest-service.md#rom-comparisons) ·
[Alcabus reference](alcatel-serial-protocol-notes.md)

| Item | service utility v1.11 | OT-715 evidence |
| --- | --- | --- |
| Entry | **Confirmed.** Binary bootstrap and application sender at `0047AE7C` and `0047AF30`. | **Confirmed.** V1.1 `+CPROT` selects the native framed receiver. |
| Framing | **Confirmed.** Helper-side read request `11` and reply `1A` with additive check, with optional `AA` wire mask. | **Confirmed.** Native Alcabus begins with `7E` and uses XOR across the frame. |
| Text `CONNECT` | **Confirmed.** The traced setup waits on byte counts and binary values. It shows no text `CONNECT` check. | **Confirmed.** UART-4 captured the bare word. **Unknown.** Live binary Connect ACK. |

**Inferred.** Candidate fields for a future `ot756` profile are local
D2XX selection by index, initial 115200/8N1, staged baud and line
settings, helper-dependent entry, a binary reply parser, and detected
address ranges. These derive from the utility's host code and the
supplied OT-756 listing. The bounded static search did not locate a
literal OT-756 entry in the readable model strings. **Unknown.** Which
branch the OT-756 accepts and whether a native OT-756 session can
supply the same reads.

## Updated unknowns

| UART-4 item | OT-715 status after this survey |
| --- | --- |
| Raw flash read | **Unknown.** The utility has one on its uploaded-application path. The native BF51G-1CALCN1 profile has no established flash read. |
| Address map | **Unknown.** Host detection includes a BF5-labelled branch. Its region lengths and applicability to this handset have no native-session confirmation. |
| Physical line settings and modem behavior | **Unknown.** Static D2XX and bootstrap settings are known for the utility. The physical OT-715 cable and timing requirements remain unverified. |
| Binary application operations | **Unknown.** The helper-dependent opcode has no established mapping to the OT-715 main firmware's dispatcher. Its known record reads remain unchanged. |
| CONNECT and Connect ACK | **Confirmed.** UART-4 recorded bare `CONNECT`. **Unknown.** The native Connect ACK after that response. The utility's read path supplies no matching exchange. |
