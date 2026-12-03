# Native timer history and wired AT validation

<a name="ot-756-performance-and-integration-closure-2026-10-25"></a>
<a name="native-timer-read-optimization"></a>
<a name="at-and-uart"></a>
<a name="clock-policy-and-remaining-blocker"></a>
<a name="regression-and-packages"></a>

## Matched Home-to-menu comparison

The optional Windows CPython companion scans current retired timer
records in C, with the same original callbacks, frame guards and
ownership rules. Unsupported inputs and runtimes use Python validation.

Both runs load the same accepted Home state, press and release Select
and reach native menu 264 after 2,384 opportunities.

| Matched measurement | Python history checks | Native history checks |
| --- | ---: | ---: |
| Wall seconds | 59.8337732 | 47.3178857 |
| Process CPU seconds | 57.6875 | 45.890625 |
| Newly written native pixels | 20,480 | 20,480 |
| Final saved blobs | 39 | 39 |

The single ordered pair measures 20.92% less wall time and 20.45%
less CPU time with the helper. CPU banks, CP15, work, IRQs, inputs,
LCD and every saved byte match. The timing applies to this workload.
[Benchmark and source identities](performance.md#short-native-home-to-menu-comparison)

The measured PyPy sample took 1.547 times the CPython runtime for a
bounded native Home sample. That comparison is independent of the
native timer-history pair.
[Interpreter comparison](pypy-and-performance.md)

## Wired AT and raw UART

The original wired producer, allocator, queue, UART0 receive, parser
and transmitter answer `AT` with `OK`. The UART0 force action starts the
same service and shows bounded NUL/FF recovery, `ERROR` for `AT+ZZZ`, and
`OK` on the next command. UART1 force still needs original framing
initialization. Its connector behavior remains unknown.
[Serial and AT evidence](uart.md)

The corrected-clock relative ratio is `325/48`. The original logger
and archive clock owners keep their distinct context rules.
[Clock policy](virtual-time.md) · [Native IRQ logger](error-log-timestamp.md)
