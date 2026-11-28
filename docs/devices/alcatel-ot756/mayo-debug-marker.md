# OT-756 MAYO debug marker

`MAYO` is a marker produced by the OT-756 firmware during debug-log
initialization. The firmware sends `M` and checks whether the debugger
consumes that word. If the output register clears before the countdown
expires, firmware sends `A`, `Y` and `O` and keeps the debug-log
output on ARM's Debug Communications Channel (DCC). The initializer
reads transmit status and never reads any input text.

## Where it runs

The native initializer is Thumb `0x03FC9448`, at file offset
`0xFC9448`. The supplied reference C labels it `sub_30FC9448`.
The native log wrappers at `0x03FC95A2` and `0x03FC95EE` call it
for a non-null packet when byte `0x5640` is clear. The initializer
populates the logging configuration and sets that byte to 1 before
its first DCC write. The same byte stays set after a timeout, so
these callers skip initialization on later packets while it remains set.

An image-wide case-insensitive ASCII scan found only the unrelated
`Mayo` in `Indian/Mayotte` at offset `0x7C9AB6`. No match appeared
in UTF-16LE or UTF-16BE. The initializer loads four separate character
values from instructions, which explains why a string search misses
the marker.

## How it chooses the log channel

The Thumb call sites `0x03FC94C0`, `0x03FC94EC`, `0x03FC94FA` and
`0x03FC9508` pass the 32-bit words `0x4D`, `0x41`, `0x59` and
`0x4F` to the ARM CP14 data write at `0x03FC967C`. The companion
instruction at `0x03FC9688` reads the DCC control register and tests
bit 1 (`W`). That bit indicates unread target-to-debugger output.
It clears when the debugger consumes the word. The separate DCC
receive register plays no part in this decision.
[Arm ARM7TDMI Technical Reference Manual, §5.8](https://documentation-service.arm.com/static/5e8e1323fd977155116a3129)

The initializer tentatively sets word `0x5660` to 1, waits for an
available transmit slot and writes `M`. The following bounded poll
loads its starting count of 4,661 from ROM. If the bit clears with
the counter still positive, firmware leaves the word at 1 and sends
the remaining letters, polling for availability before each. If the
counter reaches zero, firmware clears `0x5660` and returns 0 without
sending the remaining letters. A clear bit first seen on the zero
sample also takes this branch. This is an instruction-level poll
count. The other availability loops in the initializer have no
local countdown.

## What changes

| Result | Effect on later firmware logging |
| --- | --- |
| `M` consumed in time | `0x5660` stays 1. Packets whose tags match the configured filters go to the DCC writer at `0x03FC9522`, with framing type `0x11`. A separate helper at `0x03FC963A` can send a four-byte record with type `0x12` while the channel is enabled. |
| Countdown expires | `0x5660` becomes 0. Matching packets go to `0x03FC950E`, which writes each byte to the same address, `0x5664`. The downstream physical consumer of that address is unverified. |

## NOR reads over UART

Control of a UART does not make `MAYO` a NOR read command. On the
examined firmware the marker travels through the ARM debug interface,
which uses the debugger's scan chain independently of the handset
UARTs. The decompilation's references to `0x5660` select the logger's
output destination. Its timeout destination `0x5664` is in low
runtime RAM, outside the UART register banks. The examined native
UART initialization, receive, diagnostic dispatch and memory-copy
functions have no direct reference to the logger flag or fallback
cell. [Arm ARM7TDMI Technical Reference Manual, §5.8](https://documentation-service.arm.com/static/5e8e1323fd977155116a3129)
[OT-756 UART register evidence](uart.md#original-binary-contract)

A headless check on the original Wired AT service returned native
`OK` to `AT` both before and after the bare `MAYO` line. Over 600
emulator quanta after the marker, UART returned only its exact
echo. The DCC initializer, diagnostic UART initializer and
diagnostic dispatcher were unvisited. This check used the public
emulated serial endpoint from a saved Home state. The result is in
`mayo-wired-at/results.json` under the ignored audit directory,
SHA-256 `184e3d0c33e60d333646bf6510898df9e2597ffb488cc3973b6f68644d20ec74`.

An earlier emulation run using the separate native diagnostic
service read one 128-byte block from lower NOR over UART. All 128
bytes matched the original image. A separate run with read-only NOR
reached an armed UART 0 and performed no memory transaction.
Complete acquisition of an unchanged NOR image remains unverified.
[Native UART read evidence](uart-activation-evidence.md#native-uart-read-acceptance)
[Read-only UART checkpoint](uart-original-preservation-inputs.md#bounded-cold-run-evidence-29-october-2026)

## Validation

The findings apply to TH42V-3EALRU1. The supplied 16 MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The supplied C decompilation has SHA-256
`699666e3087874f0f315ab55db82328980b7d5b1ece7702b9a1fa06e57d3a01b`.
The initializer is at lines 1433329–1433370 of that copy. The branch,
immediates and CP14 register operands were checked against the binary.
The reference C was read only.

The existing initializer, sender and logger receive-path tests passed
79 checks against the external image. They use controlled native
fixtures and the emulator's immediate-drain DCC output model. Earlier
restored execution also recorded all four words and later framed
output. [Native CP14 evidence](debug-channel.md#historical-finite-caller-scopes)

Three additional headless cases executed the original initializer
with a controlled virtual value for only the DCC write-status bit,
after the original MRC and before its bit test. A clear fourth sample
after `M` sent all four words. A bit that cleared only on the
4,662nd sample, and one that stayed set through that sample, each
sent only `M` and returned 0. In both timeout cases an ensuing
matching 16-byte packet produced 16 original byte stores at
`0x5664` and no further DCC output.

The scratch probe and JUnit receipt are
`test_mayo_busy_status.py` and `busy-status-results.xml` under the
ignored `artifacts/devices/alcatel-ot756/mayo-audit/` directory. The
receipt SHA-256 is
`7fe7487eb38507cb249127f409bdbc992a6762e09d583f78ed7ea203e58685f1`.
No keypresses were used. Physical debugger timing and other firmware
revisions remain untested.
