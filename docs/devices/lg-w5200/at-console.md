# Original-firmware AT console

The [timer/input scheduling correction](scheduling-stalls.md) covers stalls
after malformed AT exchanges and continuous AT traffic starving native input.
`ATTHISDOESNOTEXIST` retains the original firmware's `ERROR` response.

The console sends input to the loaded firmware's original AT parser on task 29. Its replies come from original transmit messages to task 28. The emulator does not implement substitute `AT`, `ATI`, `+CSQ` or `+COPS` handlers and never supplies a blanket `OK` for unknown commands.

The implemented channel ID is `native`, labeled **Native AT**. Its dedicated
interactive terminal, command-line stdin/stdout and single-client TCP socket share
the same firmware byte adapter, with one endpoint owner. Endpoints start Off. Use **Interfacing** or:

```powershell
.\w5200emu-release.exe C:\firmware\w5200.bif --at-console native
.\w5200emu-release.exe C:\firmware\w5200.bif --at-stdio native
.\w5200emu-release.exe C:\firmware\w5200.bif --headless --max-quanta 0 --at-socket native=127.0.0.1:5200
```

Enter sends CR from the editor; raw transport preserves supplied bytes and
terminators, including fragmented input. It does not serialize by guessed AT
responses. The original initializer owns S3/session readiness. Native callbacks
retain checked stack/context guards; TX observation never consumes guest messages.
Closing a terminal releases its endpoint. Reset/load closes endpoints and drops
host staging. See [shared AT settings and lifecycle](../../shared/at-interfaces.md).

`--at-script` retains diagnostic text lines or a JSON string array. It supplies
the firmware's current S3, serializes commands and records labeled emulator
timeouts after 500 quanta. It cannot share `native` with a live endpoint. Blank
text lines and lines beginning with `#` after whitespace are ignored; commands
allow 250 printable ASCII characters.

```powershell
.\w5200emu-release.exe C:\firmware\w5200.bif --headless --fresh-nvram --at-script examples/at-basic.txt --max-quanta 400
```

Every run retains `at-transcript.jsonl`: host, firmware and emulator origins are
separate, and firmware TX records contain exact `raw_hex`. Emulator diagnostics
never appear in socket output. Colon-prefixed input is ordinary guest input;
there are no stdin/debug-console AT controls.

## Native transport evidence

The supplied image has these verified interfaces (names use original file offsets; actual BIF execution addresses subtract the eight-byte header):

- Task 29 event `0x5C01`, payload beginning with `01`, invokes `sub_A6EE4` / `sub_9DACC(1)` to open the original AT session. It requests task-28 port binding through event `0x5B04`.
- Task 29 event `0x5B08` invokes `sub_A6BCC`, taking a payload of one length byte followed by serial input bytes. The normal task loop then performs original command parsing.
- `sub_29740` allocates the real native message and records its pool ownership. `sub_296D8` sends it to task 29. The host borrows a checked native task stack, uses a small descriptor scratch area, and restores that area plus the complete CPU context only after the same task returns on the same stack.
- Original `sub_9CF54` / `sub_9D008` output event `0x5B07` to task 28, with a one-byte length followed by response bytes. A read-only queue-send observer captures those bytes. It does not consume, skip, or replace the guest's message.

This is a logical serial transport at an evidenced firmware message boundary. It does not assert that the existing `0x80400000` MMIO block is the physical AT UART, and does not claim cycle-accurate UART/IRQ wiring.

## Validated original responses

The external supplied firmware produced the following in `artifacts/devices/lg-w5200/at-console-probe/at-transcript.jsonl`, with five completed commands and restored native contexts:

| Command | Original reply, excluding command echo |
|---|---|
| `AT` | `OK` |
| `ATI` | `LG Electronics Inc.`; `LG-G5200 GSM Mobile Station`; `Revision: (Date: Aug 27 2004, Time: 09:12:17)`; `OK` |
| `AT+CSQ` | `+CSQ: 0,0`; `OK` |
| `AT+COPS?` | `+COPS: 0`; `OK` |
| `AT+THISCOMMANDDOESNOTEXIST` | `ERROR` |

A separate SIM-absent run in `artifacts/devices/lg-w5200/at-sim-absent` verified `AT+CMEE=1` returning `OK`, followed by both `AT+CPIN?` and `AT+CIMI` returning the original `+CME ERROR: 10`. All three commands completed with the native context restored. These queries do not return a fabricated SIM identity when the card is absent.

The firmware's own G5200 identity is preserved despite the W5200 handoff name. Signal/operator replies reflect guest state under the local device model, not a live cellular network. The SIM service-provider name in EF-SPN is separate from network registration. The local registration policy supplies a checked operator record after readiness, and the original AT formatter then produces `+COPS`; it does not replace reply bytes with a host-generated name.

`tests/test_atconsole.py` covers exact raw fragments, bounded host staging, script parsing, original allocation/send contracts, exact context/scratch restoration, changed S3 handling, TX provenance, unknown-command errors and timeout labeling. Its optional `W5200_FIRMWARE` test runs all five commands through the integrated original firmware parser without embedding the image. `scripts/probe_at_console.py <firmware-path>` creates a standalone transcript and snapshot using the same integration.

With a ready SIM, original AT+CREG? now reports home registration and AT+COPS? returns the configured operator. ATD123; receives native NO CARRIER; AT+CLCC then reports no active call. This is local registration without network service; see [local-network.md](local-network.md).

Reset closes the active endpoint and discards host staging from the previous boot. AT scripts are not replayed. Each boot has its own transcript; see [reset and saved data](runtime-session.md).

## Shared endpoint validation, 2026-10-06

`tests/test_at_firmware_endpoints.py` exercised the external original image
through the shared manager: a loopback socket, followed by the dedicated SDL
terminal on the same guest. Both endpoints returned original `OK` for `AT` and
the original LG identity for `ATI`. Exact response bytes were matched against
the read-only task-28 TX transcript. Closing the terminal released ownership,
and the external image hash remained unchanged. The final two-device endpoint
selection passed both cases. Its final run used SDL's dummy display for protocol
checks. These tests establish
byte routing and terminal lifecycle, rather than visual layout.

The LG native transport selection passed 28 checks with external firmware,
including the five documented diagnostic queries and raw fragmented `AT`/`ATI`.
An original `ATS3=10` exchange changed guest S3; a subsequent LF-terminated raw
`AT` returned original `OK`. Raw messages carry at most 255 bytes per native RX
event, preserving their ordering and supplied terminators. No host result parser
serializes interactive traffic. CPU/task/stack restoration and original message
allocation remain guarded. Host staging is bounded and excluded from save
states; output overflow closes the endpoint explicitly without stopping guest
execution or replacing firmware responses.
