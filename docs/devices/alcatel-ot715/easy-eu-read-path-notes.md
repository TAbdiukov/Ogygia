# Easy-EU read path

## Scope and inventory

**Confirmed.** UART-6 inspected the two supplied files offline. Python
3.15.2, pefile 2024.8.26 and Capstone 5.0.7 were available. The work used
streamed hashing, memory-mapped PE access, and bounded x86 disassembly of
native host code. Neither the utility nor the emulator was run. Embedded
applications were treated as opaque byte ranges. The client and profiles
were outside the change.

| Input | Bytes | SHA-256 |
| --- | ---: | --- |
| Easy-EU v1.11 | 147,759,104 | `24bf6fbe4c76c01d713c98228566bf78964bd944c378f7667e386c41b88266bc` |
| D2XX DLL | 176,128 | `391644ee8db7dd5fe5ceaf612ea963280a54e4f4e03af8faf2008c35039a3c06` |

**Confirmed.** Both files are i386 PE32 (machine `014C`, magic `010B`),
subsystem 2. Timestamps below are COFF header values. Addresses in the
code survey are preferred virtual addresses. File offsets are identified
explicitly.

| PE field | Easy-EU | D2XX DLL |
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

| Item | Easy-EU | OT-715 evidence |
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

## Exact session steps

**Confirmed** unless marked otherwise. This order follows the D2XX path and its successful Read branch. Steps 19–20 apply to the alternate bootstrap path. Addresses are preferred virtual addresses.
[Shared port setup](#read-handler-and-shared-port-setup) · [Preliminary exchange](#preliminary-exchange) · [Read and output](#read-command-replies-and-output)

1. `0047BD5B–0047BD72` reads the selected port. `0047BD77–0047BD89` stages the initial 115200 baud and format arguments `8, 0, 0`.
2. `0046940C` enumerates D2XX devices by index using `40000002`.
3. `00469434` opens the selected index with `FT_Open`. The worker checks the port through `0047BDA1–0047BDA8` before starting the exchange.
4. `00469791` resets the D2XX device.
5. `004697A4` gives D2XX 1,000 ms in each direction.
6. `004697B9` applies the stored framing values. **Inferred.** The staged values correspond to 8N1.
7. `004697CC` sets flow mode 0 with XON `11` and XOFF `13`.
8. `004697DD` applies the stored baud rate.
9. `004697F5` conditionally clears RTS and `00469800` sets it with no intervening sleep. **Unknown.** A read-path DTR transition. The wrappers are at `004696B9` and `004696C6`.
10. `0047AEC5` passes the probe byte `AA` to the serial writer and `0047AECF` sleeps 200 ms.
11. `0047AED4 → 004754A0` starts the primary bootstrap. `004754ED` requests a purge in both directions through `0046A73C`. The D2XX purge call sites are `00469681` and `00469692`, with masks 2 and 1.
12. `004754FF` sets 115200 baud with format arguments `8, 0, 2`.
13. `00475510` sends the first 11-byte bootstrap block and `0047551A` sleeps 200 ms.
14. `0047552C` sets 2400 baud with format arguments `8, 0, 0`.
15. `0047553D` sends the 3-byte bootstrap block and `00475547` sleeps 200 ms.
16. `00475559` returns to 115200 with format arguments `8, 0, 2`, then `00475563` sleeps 200 ms.
17. `0047557F`, `004755B9` and `004755F7` wait for 16, 1 and 2 response bytes at successive stages. `004755C4` checks `10` in the one-byte reply.
18. `0047AF30 → 00475630` sends the fixed-span application when the primary bootstrap succeeds, then rejoins shared setup.
19. On the alternate route, `0047AF79–0047AF85` checks the bootstrap result and requires the separate probe at `0047AF7E → 00476434` to succeed.
20. `0047AFD1 → 004764BC` sends the descriptor-selected application. `004764D6` resolves its span and `004764E7` submits it. `00476505` checks for `AB` and `00476521` waits for five accumulated reply bytes.
21. `0047BDC5 → 00478C4C` detects the flash regions and can change speed. `0047BDD7` and `0047BDE9` complete the shared setup and phone information exchange.
22. `0047BE07–0047BE0C` selects Read, and `0047BE3C → 0047B290` enters the backup handler.
23. `0047B2FF → 0046B51C` starts the first detected range. `0046B544` calculates the exclusive end from the detected base and size.
24. `0046B55F–0046B576` updates progress from the current offset. `0047DF3C` supplies the 8,192-byte limit and `0046B584–0046B58F` shortens the final request.
25. `0046B59C–0046B5BA` sends opcode `11`, then a 16-bit length and a 32-bit address, both little-endian. `0046A8DC–0046A99A` applies the transport byte mask when enabled.
26. `0046AE52` starts the reply wait. `0046A7C4` polls with 1 ms sleeps when idle and a limit of ten software timer increments. **Unknown.** The interval per increment.
27. `0046AE5B–0046AE7B` checks for `1A` and reads the 16-bit length, the payload and the two-byte checksum.
28. `0046AE8E–0046AEA6` compares the received checksum with the negative sum of the payload bytes.
29. `0046AEAF` sends `FF` on checksum disagreement. `0046AED0` sends `01` on success.
30. If the reply routine returns failure, `0046B5E0` and `0046B606` each request another reply with `FF`. `0046B62A–0046B62E` stops the loop on failure.
31. `0046B61F–0046B625` advances the address by the returned length. The handler can enter the same loop for a second detected range at `0047B33A`.
32. `0047B3DF → 0046BE24` assembles the `.FullBackup` header, checks and data blocks from the completed ranges.
33. `0047B47D–0047B4B0` obtains the destination, creates the file and writes the assembled byte count. `0047B4B8–0047B4BF` checks for a short write.
34. `0047BEC1` calls the shared session cleanup. `0047BED4` waits 50 ms before the port cleanup call at `0047BEE0`.

## Uploaded-application inventory

**Confirmed.** The direct-call audit of the native read and shared setup routines found `0047AF30 → 00475630` and `0047AFD1 → 004764BC`.
The former is the only fixed-offset application send found in that audit. The latter obtains its span from the descriptor table.
The audit matched decoded call targets and skipped the other mode branches.

**Confirmed.** The initializer at `0047678C` sets the pointer at `004A28C8` to table address `004802D8` at `00476795`. The table's file offset is `000802D8`.
`0047639E–004763AF` checks the pointer and reads the count. `004763BF–004763EB` walks nine-byte records holding a selector, byte length and table-relative offset.
The table has 14 records and 14 distinct values observed in the dispatch.
In the shared read bootstrap, `00476441` and `004764D6` show two distinct values observed in the dispatch.
The upload call itself supplies a fixed selector, with one distinct value observed in that dispatch. It resolves the 866-byte span. The preceding probe resolves the 381-byte span.

**Confirmed.** The inventory contains 15 distinct file-backed spans, one fixed and 14 described by the table. Offsets and lengths come from the host call or descriptor metadata. The bodies were streamed into SHA-256.

| Source | File offset | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| Fixed call | `00088B7C` | 4,965 | `3a0e792a91100fe3e22dc33905f7c954e187ef4d9c0d182c805ec643909bfd0a` |
| Descriptor | `0008035A` | 381 | `c87246eaac24843d9ed24be6ccc6a4c56f8187293ad364d289a02562de865f97` |
| Descriptor | `000804D7` | 866 | `00a1a826d39240f93b132f79514341dc1bbf432848098659afa50230d5f9809d` |
| Descriptor | `0008083C` | 689 | `65d8681ef6506171cd04948ffc1d528961cea0fb713f7c2cb70024556814163c` |
| Descriptor | `00080AED` | 1,037 | `b521d7fb584346090334343c4e6634bcc10114fb8c2280342b46b3a908188140` |
| Descriptor | `00080EFA` | 697 | `ae71319c1097901daad9848f832b6701ba5a031c7869e626512a102efcf7b20e` |
| Descriptor | `000811B3` | 749 | `c0e94f89239e7fad18cdb829463fb5210c61777de862f34d3bee3a50c0a4313f` |
| Descriptor | `000814A0` | 1,345 | `d00dc429d2390204c6664d3838383f660244de5f0b472568d86ee8b860925a37` |
| Descriptor | `000819E1` | 4,325 | `04a839b82476a3acaf83703540ab3851d2e0b4d9eaa3d8efb586ebe314e91f90` |
| Descriptor | `00082AC6` | 4,045 | `8fa50e1da10071157b8600219862a1bc30574a8f1f18543d584c722e8e5699f7` |
| Descriptor | `00083A93` | 4,329 | `2edb86a69033cc4894dc61e6a59db5823ea93b70e1a5a41eab710e6d403e9650` |
| Descriptor | `00084B7C` | 4,381 | `9e8f923559e9a031aa6277ad94400241e3cf307903433c910292e8c6081ef03c` |
| Descriptor | `00085C99` | 3,893 | `3d35fb3dd20ae864c76d5e80a901f9079d765cd6c080ac17ff40ed555384ce7f` |
| Descriptor | `00086BCE` | 4,033 | `769c24f6d0d3bc231f944f48248d4429fefd72b9cd9b9c040d45584094e388ea` |
| Descriptor | `00087B8F` | 4,033 | `5c2c949ee54e011f27e602ee3787820eb8466a8f28aa1a70c067491bc6bdd601` |

**Inferred.** The selections appear tied to bootstrap variants and may vary by handset.
`0047AEDD–0047AF85` branches on the bootstrap result and alternate probe before the operation selector at `0047BE07`.
The fixed selectors at both observed call sites support a shared setup purpose.
**Unknown.** Which handset models correspond to the 14 entries and how the entries beyond the traced read setup are used.

[EEU-2 application format and read-session timing](easy-eu-application-notes.md).
