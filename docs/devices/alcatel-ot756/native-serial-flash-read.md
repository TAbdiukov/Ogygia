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
