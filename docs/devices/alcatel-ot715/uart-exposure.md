# OT-715 emulator UART exposure

UART-1 source review at revision `ab8e4525f0b191354c1e5db39d3645dda6203afc`,
with BF51G-1CALCN1 as the target. “Epoch” means a completed OT-715 quantum.
The launch examples are for future use. This review used source and local
artifacts only.

## 1. Host endpoints

From the repository root in PowerShell, set the external firmware path for
the commands below.

~~~powershell
$env:OT715_FIRMWARE = 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
~~~

| Mode | Endpoint | Direction | Start command | Caveats |
| --- | --- | --- | --- | --- |
| **Confirmed** · `--at-socket wired[=HOST:PORT]` | Raw TCP stream, one client | Both | `.\.venv\Scripts\python.exe run.py $env:OT715_FIRMWARE --machine alcatel-ot715 --sim --headless --deterministic --max-quanta 40000 --output artifacts\devices\alcatel-ot715\uart-socket --at-socket wired=127.0.0.1:7150` | OT-715 uses `wired`. Bind to loopback explicitly. Omitted address settings use host preferences `at_socket_host` and `at_socket_port`, which default to loopback and port 0. Port 0 prints an assigned port. TCP preserves bytes including CR and LF. [`ATSocket.poll`, `ATInterfaceManager.enable_socket`](../../../src/phoneemu/at_interfaces.py#L220) · [`cli._main`](../../../src/ot715/cli.py#L308) |
| **Confirmed** · `--at-stdio wired` | Process stdin/stdout, via terminal or inherited streams | Both | `.\.venv\Scripts\python.exe run.py $env:OT715_FIRMWARE --machine alcatel-ot715 --sim --headless --deterministic --max-quanta 40000 --output artifacts\devices\alcatel-ot715\uart-stdio --at-stdio wired` | OT-715 accepts redirected pipes and files. A parent may provide a pipe, including a Windows pipe handle, or a POSIX tty/pty. Input maps LF and CRLF to CR even when redirected. Windows interactive input uses a line editor. Redirected stdout carries guest TX bytes and diagnostics go to stderr. [`_PosixIO.__init__`, `_WindowsIO.__init__`, `ATStdio._input`](../../../src/phoneemu/at_stdio.py#L84) · [`stdio_output`](../../../src/phoneemu/at_stdio.py#L45) |
| **Confirmed** · `--at-console wired` | Emulator's graphical AT terminal | Both, through the line editor and display | `.\.venv\Scripts\python.exe run.py $env:OT715_FIRMWARE --machine alcatel-ot715 --sim --max-quanta 40000 --output artifacts\devices\alcatel-ot715\uart-console --at-console wired` | OT-715 works with a display. Enter submits Latin-1 text with a CR suffix. Output is rendered in the terminal. Headless rejects this option. [`ATTerminal._key`, `ATTerminal.poll`](../../../src/phoneemu/at_terminal.py#L118) · [`validate_requests`](../../../src/phoneemu/at_interfaces.py#L73) |
| **Confirmed** · `--trace async_serial` | `trace.jsonl`, plus UART counters in `summary.json` | Observe events on both banks | `.\.venv\Scripts\python.exe run.py $env:OT715_FIRMWARE --machine alcatel-ot715 --sim --headless --deterministic --max-quanta 40000 --at-socket wired=127.0.0.1:7150 --trace async_serial --output artifacts\devices\alcatel-ot715\uart-trace` | The trace can run alongside a live endpoint or on its own. Events such as `rx_completed` and `tx_completed` include byte values. Repeated events are sampled, so use the socket for a complete transcript. [`AsyncSerialPort._event`, `AsyncSerialPort.advance`](../../../src/ot715/async_serial.py#L341) · [`Trace.__call__`](../../../src/phoneemu/trace.py#L89) · [`OT715Machine.snapshot`](../../../src/ot715/machine.py#L823) |
| **Confirmed** · in-process UART methods | Python buffers on the machine's UART objects | Both | In-process API, with no standalone launch option | `wired_serial` and `async_serial` each expose `receive` and `drain_tx`. The packaged host bridge wraps only `wired_serial` and checks cable availability before RX. [`OT715Machine.__init__`](../../../src/ot715/machine.py#L194) · [`AsyncSerialPort.receive`, `AsyncSerialPort.drain_tx`](../../../src/ot715/async_serial.py#L321) · [`WiredATPort.receive`, `WiredATPort.drain_tx`](../../../src/ot715/at_interface.py#L43) |
| **Confirmed** · separate raw channels, native COM, dedicated named pipe or pty, and AT-script replay | Unavailable as OT-715 endpoints | None | No OT-715 start command | The definition advertises only `wired`. `uart0` and `uart1` are invalid channel IDs on OT-715. The OT-715 parser registers the shared `--at-*` options without the `--serial-*` aliases, and has no `--at-script`, COM, named-pipe server, or pty allocator option. [OT-715 definition](../../../devices/alcatel-ot715/definition.json#L33) · [`cli.build_parser`](../../../src/ot715/cli.py#L121) · [`add_at_arguments`, `validate_requests`](../../../src/phoneemu/at_interfaces.py#L46) |

**Confirmed.** A launch request for any live `wired` mode sets the
`serial_cable` machine profile field, which defaults to false. The adapter
requires the supported image with active factory-resource compatibility.
After cable attachment, the window menu **Interfacing → Wired AT** offers
**Console**, **Command line**, and **Socket**. The cable action supplies the
virtual boot-time accessory inputs. Endpoint ownership is exclusive. Channel
discovery uses
`.\.venv\Scripts\python.exe run.py --machine alcatel-ot715 --at-list-channels`.
[`cli._main`](../../../src/ot715/cli.py#L184) · [`WiredATPort.unavailable_reason`](../../../src/ot715/at_interface.py#L13) · [`ATInterfaceManager._check_open`](../../../src/phoneemu/at_interfaces.py#L390) · [`SharedPhoneWindow._activate_interface`](../../../src/phoneemu/window.py#L951)

## 2. UART banks

- **Confirmed.** OT-715 UART0 is the wired service/AT port at `0x0600A000`,
  with guest RX/TX IRQs 24/25. The ROM's wired open path begins at
  `0x03E25CA6`, and the copied bank selector at `0x766C` uses the
  `0x0600A000` literal at `0x7A48`.
  [`OT715Machine.__init__`](../../../src/ot715/machine.py#L199) · [Wired accessory evidence](ot715-serial-accessory.md#original-producer-and-consumers)
- **Confirmed.** OT-715 UART1 is the decoded SIR/Infrared bank at
  `0x0600A800`, with RX/TX IRQs 26/27. The base literal is at `0x7A4C`
  in the copied driver. The guest selects SIR at `0x03C1F264`. It has no
  advertised host channel. The synchronous board controller at
  `0x06009800` and auxiliary SIM controller at `0x0600C300` are separate
  peripherals.
  [`OT715Machine.__init__`](../../../src/ot715/machine.py#L190) · [`AsyncSerialPort.BASE`](../../../src/ot715/async_serial.py#L12) · [`AuxSerialPort.BASE`](../../../src/ot715/aux_serial.py#L13) · [Native SIR evidence](ot715-async-serial.md#the-reported-infrared-trap)
- **Confirmed.** OT-756 UART0 uses `0x0600A000`. It offers both `wired`
  and raw `uart0` on the same exclusive bank, with its own native
  wired-service initialization.
  [`uart.BASES`](../../../src/ot756/uart.py#L22) · [`Uart0Interface`, `WiredATInterface`](../../../src/ot756/uart_interface.py#L57) · [OT-756 definition](../../../devices/alcatel-ot756/definition.json#L168)
- **Confirmed.** OT-756 UART1 uses `0x0600A800` and offers independent
  raw `uart1`. Native initialization still governs the bank's readiness.
  [`uart.BASES`](../../../src/ot756/uart.py#L22) · [`Uart1Interface`](../../../src/ot756/uart_interface.py#L100) · [OT-756 UART guide](../alcatel-ot756/uart.md)

## 3. Buffering and epochs

- **Confirmed.** On RX, the host poll stages bytes in `rx_wire`, up to
  4,096 queued bytes, and returns its accepted count. A disabled UART accepts
  zero. The character deadline moves each byte into the guest RX FIFO, where
  a guest DATA read consumes it. Full RX FIFO drops the arriving byte, sets
  receive-status bit `0x08`, and counts an overrun. On TX, guest DATA stores
  enqueue bytes, with a separate shift byte. A full TX FIFO store traps.
  The completed TX queue holds 4,096 bytes and drops its oldest byte on
  overflow. Both guest FIFOs have 16 entries with FEN set, one with it clear.
  FIFO level interrupts and a 32-bit-period RX timeout give the original
  driver service opportunities.
  [`AsyncSerialPort.capacity`, `_interrupt_state`, `read`, `write`, `receive`, `advance`](../../../src/ot715/async_serial.py#L81)
- **Confirmed.** TCP and stdio stage up to 65,536 bytes per direction and
  use 16,384-byte I/O chunks. TCP retains unaccepted RX while connected, sends
  pending TX before and after a drain, and disconnects a slow client when its
  TX staging stays full. Windows stdio pipe output caps an individual write
  at 4,096 bytes. The GUI queues 65,536 input bytes, offers at most 4,096 per
  poll, and retains the newest 262,144 output bytes for display.
  [`ATSocket.__init__`, `ATSocket.poll`](../../../src/phoneemu/at_interfaces.py#L134) · [`ATStdio.__init__`, `ATStdio.poll`](../../../src/phoneemu/at_stdio.py#L301) · [`_WindowsIO.write`](../../../src/phoneemu/at_stdio.py#L254) · [`ATTerminal.poll`](../../../src/phoneemu/at_terminal.py#L155)
- **Confirmed.** Host polling happens before each CPU slice. UART character
  completions are processed during the device advance after that slice.
  The next host poll can drain completed TX. One poll can move up to 4,096
  queued UART bytes per direction across the host adapter, including backlog.
  In deterministic timing the default budget is one board tick per completed
  quantum, with zero or bounded advances in some waits. Elapsed timing uses
  a variable board advance and stops catch-up at pending UART deadlines.
  [`OT715Machine.run`, `OT715Machine._advance_devices`](../../../src/ot715/machine.py#L662) · [`VirtualClock.advance_slice`](../../../src/ot715/clock.py#L57) · [`bounded_board_ticks`](../../../src/ot715/pacing.py#L15) · [`AsyncSerialPort.advance`](../../../src/ot715/async_serial.py#L341)
- **Inferred.** With the wired defaults of 19,200 baud and 8N1, each
  character takes `(5,200/3) × 10 / 19,200 = 65/72` board ticks. At one
  board tick per epoch, a continuously queued direction can complete up to
  two bytes in an individual epoch, averaging at most `72/65 ≈ 1.108`
  bytes per epoch. These are character completions before guest FIFO loss.
  The per-poll host transfer limit is a separate queue limit.
  [`AsyncSerialPort._character_phase`, `AsyncSerialPort.advance`](../../../src/ot715/async_serial.py#L115) · [Wired baud evidence](ot715-serial-accessory.md#dsr-and-fixed-baud-attachment)

## 4. Line settings and modem signals

- **Confirmed.** Guest divisor and line settings change modeled timing and
  data width. Divisor bytes take effect on the line-control strobe. Word width
  masks the data, and the parity-enable and stop-bit fields affect character
  duration. The bridge exchanges decoded bytes. It does not sample
  electrical waveforms or synthesize physical parity/framing errors.
  The 19,200-baud clock is compatibility policy tied to divisor `0x29`.
  [`AsyncSerialPort._bit_phase`, `_character_phase`, `_data_mask`, `write`](../../../src/ot715/async_serial.py#L115)
- **Confirmed.** UART flag bits model CTS, DSR and DCD, with a latched modem
  interrupt outside SIR. The virtual cable asserts CTS and DSR and leaves
  DCD clear. The host endpoints carry no modem-control signals, and the model
  has no externally driven RTS/DTR interface. Socket connect or disconnect
  does not alter guest modem levels.
  [`AsyncSerialPort.set_modem_inputs`](../../../src/ot715/async_serial.py#L167) · [`OT715Machine.__init__`](../../../src/ot715/machine.py#L205) · [`ATInterfaceManager.poll`](../../../src/phoneemu/at_interfaces.py#L498)

## 5. Checkpoints

- **Confirmed.** Both UARTs' registers, guest FIFOs, wire queues, shifter,
  deadlines, RX latch, modem and IRQ state belong to the `.ppst` state
  graph. Load validates the port configuration and rebinds IRQ lines. The
  saved identity includes the cable policy. Older states predating the
  dual-UART model have a different configuration identity.
  [`state.configuration`, `state.after_load`](../../../src/ot715/state.py#L74) · [`AsyncSerialPort.validate_state`](../../../src/ot715/async_serial.py#L385) · [`savestates.load_state`](../../../src/phoneemu/savestates.py#L467)
- **Confirmed.** Any of the three live modes can be reopened after a
  compatible cable-enabled restore. The CLI's windowed load path rebinds
  the manager, closing live consoles, sockets and stdio ownership and
  discarding host-side queues. Already accepted bytes can still be in the
  restored UART queues. The OT-715 CLI has no headless checkpoint-load
  option. An in-process runner can load a state and explicitly open the
  endpoint afterward.
  [`cli.build_parser`](../../../src/ot715/cli.py#L121) · [`cli._main`](../../../src/ot715/cli.py#L360) · [`ATInterfaceManager.rebind`](../../../src/phoneemu/at_interfaces.py#L542) · [`WiredATPort.reset_host_buffers`](../../../src/ot715/at_interface.py#L51) · [`restored_exchange`](../../../scripts/validate_ot715_serial.py#L138)
- **Confirmed.** The local V1b `end.ppst` matches the archive digest in the
  speed ledger. Its `manifest.json` graph has null accessory pins and a
  UART0 with zero modem inputs and no active line or divisor. Its captured
  profile lacks the virtual cable needed by `wired`, and a cable-enabled
  machine requires a matching checkpoint identity.
  [V1b checkpoint record](../alcatel-ot756/speed-ledger.md#v1b-cold-reset-and-browser-attempt) · [`state.configuration`, `state.after_load`](../../../src/ot715/state.py#L74)
- **Unknown.** Live restore compatibility of this particular V1b archive
  with the audited source revision. The archive inspection read only its
  manifest.

## 6. Wall-time estimate and endpoint choice

- **Inferred.** The supplied V1b boot baseline of about 232 quanta per
  wall-second gives `232 × (72/65) ≈ 257 bytes/s` per direction at the
  deterministic wired defaults, with a continuously queued stream. This is
  a modeled link estimate before guest scheduling, framing overhead or
  pauses. V1b took 47.5 s to reach Home. Its 1.43 ms median NOR program time
  applies to a separate device path.
  [V1b measurements](../alcatel-ot756/speed-ledger.md#v1b-cold-reset-and-browser-attempt) · [Section 3](#3-buffering-and-epochs)
- **Unknown.** Sustained backup payload throughput. V1b timed boot, and the
  [guest survey](uart-guest-service.md) leaves flash-read availability open.
- **Inferred.** Use loopback TCP on `wired` for the emulator leg of the
  future client. It preserves bytes in both directions, works headlessly and
  gives the client its own connection and transcript. Cold-boot with the
  virtual cable for the first conformance check. If a later check needs
  resume, capture a compatible cable-enabled checkpoint and begin a new
  host session after restore. Keep the endpoint selection in the future
  `ot715` profile.
  [Host endpoints](#1-host-endpoints) · [Checkpoints](#5-checkpoints)

## Line settings from the reference

The classifications apply to the OT-715 `wired` loopback TCP endpoint.
The Gammu line evidence is limited to the two C files cited in the
[reference wire format](uart-guest-service.md#reference-wire-format-and-operation-ids).

| Setting | Status | Emulator comparison |
| --- | --- | --- |
| Baud | Ignored | **Confirmed** for host TCP. The reference suggests 19,200 baud after a switch timeout. The socket takes bytes without a host baud field. The guest's fixed-baud cable path uses divisor `0x29` with 19,200-baud model timing. [Wired attachment](ot715-serial-accessory.md#dsr-and-fixed-baud-attachment) · [UART timing](../../../src/ot715/async_serial.py#L115) |
| Data bits | Needed | **Inferred.** Binary framing needs all eight bits preserved. The guest model applies its word-width mask, and TCP preserves full octets. The two reference files leave physical serial word width **Unknown**. [UART data mask](../../../src/ot715/async_serial.py#L128) |
| Parity | Ignored | **Confirmed** as a host TCP setting. The guest model uses parity enable for character duration. The bridge transfers decoded bytes and supplies no parity errors. The reference's physical parity is **Unknown**. [Character timing](../../../src/ot715/async_serial.py#L122) |
| Stop bits | Ignored | **Confirmed** as a host TCP setting. The guest model uses the stop-bit field for character duration. The reference's physical stop-bit count is **Unknown**. [Character timing](../../../src/ot715/async_serial.py#L122) |
| Hardware flow control, RTS/CTS | Mismatch | **Confirmed** at the host interface. Gammu asks for bidirectional hardware flow control before switching. The TCP stream has no RTS/CTS state. The virtual cable supplies asserted CTS to the guest, and TCP and UART buffering remain separate. [Cable modem inputs](../../../src/ot715/machine.py#L205) · [Buffering](#3-buffering-and-epochs) |
| DSR | Needed | **Confirmed** for native wired attachment. ROM `0x03C64804–0x03C6480C` checks DSR and the virtual cable asserts it. The two reference files leave host-side DSR policy **Unknown**. [DSR attachment](ot715-serial-accessory.md#dsr-and-fixed-baud-attachment) |
| Physical DTR and direct RTS handling | Unknown | **Unknown** for the reference serial backend. **Confirmed** for the emulator interface, which supplies no host-controlled DTR/RTS conductors. [Line model](#4-line-settings-and-modem-signals) |

**Inferred.** The RTS/CTS mismatch matters to a host client that requires
physical flow-control signals. A byte client on loopback TCP has the
guest's CTS and DSR through the virtual cable. **Unknown.** Whether the
reference's complete initialization works unchanged against this firmware
and endpoint. [Guest comparison](uart-guest-service.md#rom-comparisons)
