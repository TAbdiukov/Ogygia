# Original-firmware AT console

The console sends input to the loaded firmware's original AT parser on task 29. Its replies come from original transmit messages to task 28. The emulator does not implement substitute `AT`, `ATI`, `+CSQ` or `+COPS` handlers and never supplies a blanket `OK` for unknown commands.

The local stdin console is enabled by default, with a startup notice explaining how to enter commands. `--at-console` remains accepted; `--no-at-console` disables terminal input/output. From a packaged executable directory:

```powershell
./w5200emu-debug.exe C:/firmware/phone.bif --at-console --max-quanta 0 --output artifacts/devices/lg-w5200/at-session
```

Enter one command per line, for example `AT`, `ATI`, `AT+CSQ`, or `AT+COPS?`. A daemon stdin reader only queues lines; the emulation thread performs all guest interaction. No network listener is opened. Closing the phone window or Ctrl+C ends the run. `:quit` closes console input and cancels unsent lines while the phone continues running. Enable AT IO in the Emulation menu to reopen the console.

For scripted/headless operation, create a text file containing one command per line, or a JSON array of strings:

```json
["AT", "ATI", "AT+CSQ", "AT+COPS?", "AT+THISCOMMANDDOESNOTEXIST"]
```

```powershell
./w5200emu-debug.exe C:/firmware/phone.bif --headless --fresh-nvram --at-script commands.json --max-quanta 400 --output artifacts/devices/lg-w5200/at-script
```

Blank text-file lines and lines beginning with `#` after whitespace are ignored. Each command is limited to 250 printable ASCII characters. The transport appends the firmware's current S3 terminator; the initial session waits for the original task's CR initialization. Commands are serialized. Firmware quiet mode or commands awaiting unimplemented hardware may produce no terminal reply; after 500 quanta the console records an explicit emulator timeout and proceeds. That timeout is not a firmware `ERROR` or `OK`.

Every run writes `at-transcript.jsonl` in its output directory. Records identify `origin` as `host`, `firmware`, or `emulator`; firmware TX includes exact `raw_hex`, decoded text and the current command identifier. `snapshot.json`/`summary.json` include queued commands, active native work and completion counts. The default console prints firmware text verbatim; diagnostic console messages have an `[emulator]` prefix. With `--no-at-console`, scripted responses remain in the transcript and trace. The Emulation menu can enable or disable AT IO while the phone runs. Disabling IO discards pending terminal lines and ignores newly completed lines; it suppresses terminal replies without interrupting an active firmware command or cancelling scripted commands. Transcripts still retain the original responses. Re-enabling uses the same stdin reader and does not replay discarded lines. An unfinished terminal line is classified when Enter completes it, because a portable stdin reader cannot inspect partial lines.

Only colon-prefixed controls are emulator-owned:

| Control | Effect |
|---|---|
| `:help` | Show available local console controls. |
| `:status` | Show queued/active commands and transport state. |
| `:quit` | Stop accepting console input and cancel unsent lines; the Emulation menu can reopen IO. |

An unknown colon control produces a labeled emulator error. Other lines are passed unchanged to the original command parser, which owns command syntax and rejection.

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

The firmware's own G5200 identity is preserved despite the W5200 handoff name. Signal/operator replies reflect guest state under the local device model, not a live cellular network. The configured simulated SIM service-provider name, such as `Kaleidoscope`, is separate from network registration; it is not substituted into `+COPS` replies.

`tests/test_atconsole.py` covers input validation, stdin isolation, script parsing, original allocation/send contracts, exact context/scratch restoration, changed S3 handling, TX provenance, unknown-command errors and timeout labeling. Its optional `W5200_FIRMWARE` test runs all five commands through the integrated original firmware parser without embedding the image. `scripts/probe_at_console.py <firmware-path>` creates a standalone transcript and snapshot using the same integration.

With a ready SIM, original AT+CREG? now reports home registration and AT+COPS? returns the configured operator. ATD123; receives native NO CARRIER; AT+CLCC then reports no active call. This is local registration without network service; see [local-network.md](local-network.md).

Reset redirects the same terminal reader to a new original-firmware runtime and discards commands from the previous boot. AT scripts are not replayed. Each boot has its own transcript; see [reset and saved data](runtime-session.md).
