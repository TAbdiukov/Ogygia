# Serial interfaces

The shared Interfaces menu and launcher expose two **raw byte wires**,
`uart0` and `uart1`, through Console, Command line and loopback TCP. They use
the existing model's two native H16 UART register banks. This does not activate
an AT service or implement any AT command. Host bytes become receive data only
when explicitly submitted; the firmware must poll its original registers.

For example, add `--serial-socket uart0=127.0.0.1:0` to a normal launch. The
Interfaces menu shows the allocated address. `--serial-list-ports` lists the
contracts without loading firmware. `--serial-stdio uart0` reserves stdout for
wire output and sends launcher diagnostics to stderr.

**CONFIRMED:** independent channels preserve byte order, exact guest H16 widths,
bounded host receive backpressure, loopback endpoint ownership and diagnostic
unknown registers. Detaching an endpoint preserves already accepted device
bytes. Loading or attaching skips historical transmit captures and does not
replay them. Host sockets, terminals and output cursors are excluded from phone
states; Reset/Load closes endpoints and rebinds the same host manager.

**UNKNOWN:** receive interrupt delivery, physical baud/flow control, firmware AT
service activation and an end-to-end native AT exchange. Host receive input is
rejected while the native receive-interrupt bit is enabled. Existing essential
unknown interrupt causes still stop diagnostically. Nothing returns an invented
`OK`, modem reply or network response.

The host-wire and loopback checks use labelled independent UART fixtures. They
are transport tests, not evidence of firmware AT operation or physical serial
hardware. See `tests/test_ot208_uart.py` and
`tests/test_ot208_uart_interface.py` for these separate scopes.

An [isolated native receive experiment](uart-native-receive-lookahead.md)
executes the unlocked binary's actual cause4 branch and six native RBR reads.
It records a reference-C contradiction and early interrupt acknowledgement.
This component is not enabled in normal endpoints and adds no production
receive-interrupt or AT acceptance claim.
