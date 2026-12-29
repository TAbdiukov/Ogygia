# OT-756 native serial flash-read survey

**Confirmed.** The stock OT-756 ROM contains a binary UART diagnostic
operation that can return flash bytes. Command `0x03` has an evidenced
read form that copies a source range into a service-allocated reply
buffer. Command `0x29` can separately checksum the same range. Read-only
here describes the flash source for these requests. Session startup and
ordinary handset activity have their own storage effects.

## Image and scope

**Confirmed.** Static inspection used the external 16 MiB
`TH42V-3EALRU1` image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
`C:\firmware\ot756.bin` and the version-qualified local copy matched that
digest. Addresses below are guest instruction addresses unless marked as
file offsets. For upper-bank addresses in this survey, subtract
`0x03000000` to obtain the raw file offset. The survey used static
disassembly and existing repository evidence. No emulator, physical
serial session, or Easy-EU application body was involved in this pass.
[Image and execution mapping](README.md#run-and-configuration) · [ROM mapping](../../../src/ot756/machine.py#L28)

## ROM evidence

| Evidence | Static result |
| --- | --- |
| Native UART activation | **Confirmed.** Accessory callbacks at `0x03B3E16A` and `0x03B3E186` publish channel 0 and 1 respectively. The diagnostic initializer at `0x03B3E0E4` opens the selected channel. This establishes a native service path. The virtual input descriptions document its emulator-side setup. [Boot accessory evidence](boot-accessory.md) |
| Diagnostic transport | **Confirmed.** The native diagnostic path uses DLE framing and the baud negotiation routine at `0x03B3DE7E`. Its call at `0x03B3DEC4` drains TX before the driver reconfiguration call at `0x03B3DED2`. Prior byte and line-setting evidence is recorded with the acquisition client. [Native transport evidence](uart-dump.md#native-evidence-and-validation) |
| Dispatch | **Confirmed.** `0x03B46D3C` loads the native command-table address `0x03B8A37C`. Raw file offset `0x00B8A388` holds `0x03B5D1A9` for command `0x03`. Raw offset `0x00B8A420` holds `0x03B47C07` for command `0x29`. The low bit of each pointer selects Thumb. |
| Read request and reply | **Confirmed.** The command-3 wrapper at `0x03B5D1A8` orders the arguments as destination, source, and byte count for the copy call at `0x03B5D1B0`. In the documented read form the destination is the allocated reply payload. The dispatcher compares the allocation with `0x405` at `0x03B46E72–0x03B46E76` and invokes the allocator at `0x03B46E84`. The existing client bounds the data to 1–1,000 bytes and checks returned length and status. [Read form and integrity](uart-dump.md#integrity-and-outputs) · [Client request and reply](../../../scripts/ot756_uart_rpc.py#L19) |
| Copy implementation boundary | **Confirmed.** The native call reaches `0x03AEEF40`, then the copied Thumb veneer at `0x00010E8C` and the import pointer `0x0400E769`. The supplied dump contains the wrapper and veneer. **Inferred.** The byte-copy ABI follows from original callers. Ogygia supplies the import with its documented HLE in earlier emulator checks. [ROM import contract](rom-library.md#current-general-abi) |
| Independent checksum | **Confirmed.** Command `0x29` iterates source bytes at `0x03B47C10–0x03B47C1C` with the end address excluded. `0x03B47C1E–0x03B47C24` returns `(0xFFFF - sum) & 0xFFFF`. |
| Wired AT comparison | **Confirmed.** The `+CPROT` setter at `0x03C0F9AC` calls `0x03D37574` at `0x03C0FAFA` and `0x03C0FB08`. These are distinct from the diagnostic initializer. The `+CPROT` capability and this call path establish no flash-read transaction over Wired AT or Alcabus. [AT protocol evidence](uart-activation-evidence.md#magic-word-and-at-protocol-leads) |

## Previously recorded readback

- **Confirmed, controlled dispatcher.** The existing external-image checks
  exercised native request parsing, dispatch and reply formatting for
  copy and checksum. They covered both mapped banks, including lower NOR
  at `0x02800000` and `0x02FFC000`. The tests provided allocation and
  enqueue fixtures. [Controlled dispatcher test](../../../tests/test_ot756_uart_rpc.py#L181) · [Recorded results](uart-dump.md#native-evidence-and-validation)
- **Confirmed, emulator UART.** Earlier cold run `015` returned one native
  128-byte command-3 read at `0x02800000`. The original request timed out
  while startup work continued. A passive receiver then captured two
  retransmissions of the pending reply. These were one independent read.
  The captured block matched original file offsets `0–127` byte for byte.
  This survey independently checked the original prefix against the
  recorded block SHA-256
  `e9175db65a9789096ca9cb5524d3abc2107df03e3c9ba3af1aca628f9c5d3bd2`.
  Run `015` used writable NOR and recorded native startup programs.
  [Native UART read acceptance](uart-activation-evidence.md#native-uart-read-acceptance)
- **Confirmed, emulator mapping.** Ogygia maps file offsets
  `[0, 0x800000)` at `0x02800000` and `[0x800000, 0x1000000)` at
  `0x03800000`. These ranges describe the emulator. The previous wire
  comparison covers only the stated lower-bank prefix. [Acquisition ranges](uart-dump.md#run)

## Unknowns

The [bounded repeat-read check](uart-repeat-read-check.md) separately verifies
two independent reads from the archived upper-bank capture and records a
fresh run that stopped after the first request ACK.

| Item | Remaining evidence needed |
| --- | --- |
| Full native acquisition | **Unknown.** Completion of an independently repeated, end-to-end 16 MiB read and whole-image comparison. |
| Startup preservation | **Unknown.** A complete acquisition session in which startup and background activity leave the original flash unchanged. Prior preserved-NOR evidence reaches UART opening. The successful block comes from a writable startup. [Preservation evidence](uart-original-preservation-inputs.md#bounded-cold-run-evidence-29-october-2026) |
| Physical service port | **Unknown.** Physical cable wiring, activation and UART selection on a handset, the handset's readable flash ranges or protections, and applicability to other firmware versions. |
| Alternate protocols | **Unknown.** A corresponding flash-read path through Wired AT or Alcabus. |

**Validation.** Verified the input SHA-256, both command-table entries,
the copy import chain, checksum loop, allocation ceiling, UART callback
channel stores, both `+CPROT` call sites, and the original prefix hash.
Firmware-backed runtime checks were skipped for this static survey.

## Protocol specification

**Confirmed.** Both commands use the native checksummed diagnostic session.
The frame is `10 <seq> <escaped payload> 10 03 <xor>`, with no outer length
field. The first frame in each direction uses sequence `02`, followed by
`82`, then `02` again. Each payload byte `10` is transmitted as `10 10`.
The final byte is the XOR of the unescaped payload, transmitted as one raw
byte. TX builds the byte stream at `0x03B3D932/0x03B3D9B4` and alternates
the sequence at `0x03B3DA22–0x03B3DA30`. RX accepts both sequence values
at `0x03B3DFA4–0x03B3DFBA` and handles escaping and the trailer at
`0x03B3E032–0x03B3E086`. At `0x03B3DE30–0x03B3DE60` a valid frame
gets `10 06` (ACK), a bad XOR gets `10 15` (NAK), and the repeated receive
sequence is ACKed without redispatch. A link ACK confirms receipt of a
frame. Completion is established by the command reply. [Client link](../../../scripts/ot756_uart_protocol.py#L115)

**Confirmed.** The following layouts are the unescaped payloads. `u16le`
and `u32le` are two- and four-byte little-endian values. `C0` is the
diagnostic message class and the next byte is the command index. `C0` is
accepted at `0x03B3DDE6`, the request is queued at `0x03B3DE2A`, and the
dispatcher selects the command at `0x03B46D3C–0x03B46D5A`.

| Read form | Request | Reply | ROM evidence |
| --- | --- | --- | --- |
| **Confirmed.** `0x03` copy | `C0 03 02 <source:u32le> 05 <N:u16le> 01 <N:u16le> 08` (14 bytes). `05` sets the reply buffer size and `01` supplies the copy count. Use the same `N` in both. | `C0 03 [0A × p] 03 <N:u16le> <N data bytes> 08 <status:u32le>` (`N+10+p` bytes). `p` is 0–3 and aligns the data pointer to four bytes. The wrapper returns status `00000000` when its copy call returns. | Address decoding `0x03B47016–0x03B47060`, buffer length and alignment `0x03B46F36–0x03B46F9A`, count tag `0x03B46FDA–0x03B47004`, status emission `0x03B46EFE–0x03B46F08` and `0x03B4711C–0x03B4712E`, copy wrapper `0x03B5D1A8–0x03B5D1B6`. |
| **Confirmed.** `0x29` checksum | `C0 29 02 <start:u32le> 02 <end:u32le> 07` (13 bytes). The opcode takes two addresses and `end` is exclusive. There is no count field. | `C0 29 07 <checksum:u16le>` (5 bytes). The result is `(0xFFFF - sum(bytes[start:end])) & 0xFFFF`. There is no separate status or length field. The native routine returns `FFFF` for equal endpoints. | Byte loop and result `0x03B47C06–0x03B47C24`, result tag and serialization `0x03B46EF2–0x03B46EFC` and `0x03B47110–0x03B4711A`. |

**Confirmed.** For the `C0 03` form above, the first pass reserves `N+6`
for the buffer at `0x03B46DD0–0x03B46DF2`, 5 bytes for status at
`0x03B46E0E–0x03B46E1A`, and 18 more at `0x03B46E60`. The `C0` class
takes the branch at `0x03B46E6A` directly to the limit check. The largest
buffer is therefore `0x405 - 29 = 1000` bytes. The client accepts
1–1,000 bytes and checks both returned length and status. `0x29` has no
copy allocation and its ROM loop has no 1,000-byte cap. The current client
checksums the same 1–1,000-byte range as the copy and requires ordered,
non-wrapping endpoints. [Client RPC implementation](../../../scripts/ot756_uart_rpc.py#L12)

**Confirmed.** Native accessory selection opens diagnostics at
`0x03B3E0E4` at 38400/8N1. The checksummed probe is `10 0A 10 <selector>`.
The guest replies `10 <selected rate>`, drains its TX, and changes baud
before the host sends `10 06`. Selectors `0C`, `0D`, `0E`, `1F`, `1E` mean
9600, 19200, 38400, 57600, 115200 respectively. `0x03B3DF42–0x03B3DF98`
handles the probe and activates the binary receive state on that ACK.
The dispatch path then accepts `C0` messages directly. Use the client's
settle interval between the selector reply and host ACK, as the guest sends
its reply before reconfiguring the UART (`0x03B3DEBE–0x03B3DED2`). This
session uses its native binary probe from the outset. [Negotiation evidence](uart-dump.md#run)

**Confirmed.** Archived `client-020` sent two separate `0x03` requests
and received two valid replies in one negotiated session. The alternating
sequence and ACK cleanup at `0x03B3DFC2–0x03B3E008` retire each exchange.
The typed dispatcher resets per-request bookkeeping at `0x03B46D1C–0x03B46D36`.
**Inferred.** These paths support serially repeating valid reads and
checksums in a healthy session while advancing the address, with no
per-range reset or probe. **Unknown.** Sustained live use of both commands
through the complete image, including timeout-free session duration.
[Archived transactions](uart-repeat-read-check.md#independent-comparison-of-the-earlier-wire-evidence)

## Background write investigation

**Confirmed.** All 2,242 admitted programs in EEU-8 landed within the
native filesystem volume `[0x02800000,0x02EC0000)`. The descriptor at
`0x03B84E30` gives base `0x02800000`, sector size `0x20000`, and 54 sectors.
Native writer `0x03B70304` uses that geometry. The archived log includes
no erase requests. Comparing the two hashed NOR files used for EEU-8
(`run-018/phone.nv` and `run-01/isolated.nv`) found only cleared bits,
affecting 4,184 bytes in 2,109 halfwords. Each changed halfword has a
matching program address. [NOR layout](storage-evidence.md#native-volume-and-protection-boundary)

| Volume sector | Guest base | Logged halfword programs | Bytes changed from the starting NOR |
| ---: | --- | ---: | ---: |
| 0 | `0x02800000` | 2,222 | 4,170 |
| 11 | `0x02960000` | 6 | 4 |
| 13 | `0x029A0000` | 12 | 8 |
| 21 | `0x02AA0000` | 1 | 1 |
| 49 | `0x02E20000` | 1 | 1 |

**Confirmed.** The eight-byte record headers and 32-byte payload extents
account for all changed bytes. Sector 0 grew from 72 to 79 headers, with
56 modified header bytes and 4,114 changed bytes in recorded payload extents.
Its appended headers include logical records `0x0276` and `0x027A`.
Matching older headers in sectors 11, 21 and 49 changed flag `1E` to `02`.
The sector footers stayed unchanged. Native replacement code calls
`0x03B6B804` at `0x03B6FC48` and reaches the writer wrapper `0x03B70284`
from `0x03B6B888`. [Record layout](storage-evidence.md) ·
[Earlier journal and replacement evidence](uart-original-preservation-inputs.md#later-writes-remain-possible)

**Confirmed.** There are independent ways for startup to reach this writer.
Original `0x03B48C14` invokes filesystem initialization before accessory
initialization at `0x03B48C52`. Earlier boot `007` logged 1,551 programs and
two erases with zero UART 0 RX bytes. In boot `015`, 16,795 NOR programs had
completed by quantum 31,783, before the recorded diagnostic dispatch at
31,821. The storage worker at `0x03B6EFBC` owns the queue referenced at
`0x03161594`. The established queue and reclaim observations show that
storage work can continue after the queue first reads zero. The native
flush status at `0x03B35174` accounts for both sources of work.
[Cold boot traces](uart-activation-evidence.md#cable-startup-and-storage-ordering) ·
[Queue and reclaim measurements](speed-ledger.md#full-l3-archive-campaign)

**Confirmed.** For these valid requests, `0x03B46F8A` binds the copy
destination to the allocated reply in RAM, and `0x03B5D1B0` invokes the copy
import with flash as source. Ogygia's import reads the lower array or mapped
upper ROM and stores to the reply buffer. `0x29` loads bytes at `0x03B47C10`
and serializes its result to the reply at `0x03B47114–0x03B47118`. These paths
contain no NOR writer or storage-queue call. [Import destination and source guards](../../../src/ot756/rom_library.py#L289) ·
[Import completion](../../../src/ot756/rom_library.py#L320)

**Inferred.** EEU-8's programs are background filesystem work. The changed
records, proven independent startup write route, and disjoint read path
support that attribution. The ACK preceding the writes establishes timing
only. **Unknown.** EEU-8 did not record the writer's PC, task, or queue/reclaim
state at each program, so the exact producers and mix of queue and reclaim
remain open. No dynamic check was needed to distinguish the valid command
path from the filesystem write path. The observed NOR changes still fail
the acquisition track's unchanged-persistence requirement for that boot.

## Coverage

**Confirmed.** The firmware loader fixes the input size at 16,777,216 bytes
(16 MiB). Acquire the two mapped banks in this order, with the end addresses
excluded. The upper bank includes the supplied reset vectors at
`0x03C00000` (file offset `0xC00000`).
[Firmware identity and layout](../../../src/ot756/firmware.py#L8) ·
[Lower bank](../../../src/ot756/flash.py#L22) · [Upper bank](../../../src/ot756/machine.py#L28)

| Guest range | File offsets |
| --- | --- |
| `[0x02800000,0x03000000)` | `[0x000000,0x800000)` |
| `[0x03800000,0x04000000)` | `[0x800000,0x1000000)` |

**Inferred.** Both commands cover the full mapped image by address. The
request forms have two 32-bit endpoints for checksum or one 32-bit source
plus a bounded count for copy. The copy import's source guards span both
whole banks, and the checksum loop uses ordinary byte loads. In ARRAY mode,
lower-bank reads use the full bank extent independently of the smaller
writable volume. The earlier controlled dispatcher fixture exercised both
commands in both banks, including the write-protected lower span
`0x02FFC000–0x02FFC07F`. There is no indicated image region excluded by the
read paths. Keep each chunk within one bank and keep the lower bank idle in
ARRAY mode. At 1,000 bytes each bank takes 8,388 full blocks and a 608-byte
tail, or 16,778 blocks for the whole image before retries and repeats.
[NOR read conditions](../../../src/ot756/flash.py#L149) ·
[Controlled tests](../../../tests/test_ot756_uart_rpc.py#L181)

**Unknown.** A byte-for-byte full-image acquisition in an unchanged emulator
session has yet to be demonstrated. Live reads return the current array,
including pre-existing deltas or an enabled factory overlay. Coverage here
is the supplied image. Physical handset testing requires a separate review
of flash write endurance and irreversible failure risks.

**Validation.** Offline checks verified the external ROM hash, dispatcher
and writer instruction anchors, the host framing and reply parsers, the
archived two-reply comparison, and the NOR before/after sector and record
counts. Derived JSON and offline scripts are in the ignored
`artifacts/devices/alcatel-ot756/rom-a1/` directory. No emulator run was
started, so no cap fired and no checkpoint was created.
