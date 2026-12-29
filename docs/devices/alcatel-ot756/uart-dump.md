# UART firmware acquisition

`scripts/dump_ot756_uart.py` reads bytes using the original OT756 binary
diagnostic service. It supports a raw emulator TCP endpoint or a physical
serial port. The client imports no emulator code, reads no local firmware,
uses no fixed scratch RAM address and uploads no executable. Its only RPCs
are native memory copy (command 3) and memory checksum (command 0x29).

The [native serial flash-read survey](native-serial-flash-read.md) records
the ROM anchors, prior single-block UART read, and remaining unknowns.
The [bounded repeat-read check](uart-repeat-read-check.md) records the fresh
UART attempt, native NOR programs, and the ROM comparison for two independent
reads from an earlier capture.

**Prerequisite:** the phone must have enabled its binary diagnostic service
on the connected UART. Ordinary Wired AT is a different service. Raw UART
transport, an AT `OK`, or the emulator's Force UART checkbox alone does not
establish diagnostic readiness. The client rejects an echoed negotiation,
unknown controls and ambiguous transactions instead of treating them as data.

The emulator now exposes optional [native boot accessory inputs](boot-accessory.md)
for a diagnostic cable and RTC/alarm wake. They supply hardware inputs consumed
by original firmware; their existence alone does not establish UART readiness.
The [activation investigation](uart-activation-evidence.md) records native cold
admission, the storage ordering/write-protection obstacle, and the separate
CPROT and CP14 magic-marker leads.
The [original-preserving input evidence](uart-original-preservation-inputs.md)
identifies reset bookkeeping and identity-correction writes, and records a
protected cold run that opens UART 0 with neither program nor erase operations.
That input checkpoint alone does not establish completed diagnostic reads.

The native protocol and command grammar are recovered from the supported
external image. Complete menu-to-UART activation and a full 16-MiB acquisition
are not yet accepted runtime scenarios. This tool is experimental until that
route is validated; its tests must not be described as a complete firmware
dump. PCB pin-to-UART identity, electrical levels, other firmware versions,
read protection and boot-ROM protocols remain unknown.

## Run

Use Python 3.11 or later. TCP needs only the standard library. For a physical
port, install `pyserial==3.5`; the
[pySerial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html)
describes port names, baud settings and control lines.

Start the emulator with the external image and attach a **raw UART** socket,
for example `--serial-socket uart0=127.0.0.1:9000`. Enable diagnostics through
the phone's native route before running the client. Avoid opening Wired AT
on the same controller. UART 0's Force option can request AT initialization
when unopened; it is not a diagnostic initializer. The script cannot switch
an inactive or AT-only port to diagnostics merely by sending the handshake.

First request a small, independently understood readable range:

```powershell
python scripts/dump_ot756_uart.py --tcp 127.0.0.1:9000 --region 0x03800000:0x100 --timeout 120 --output artifacts/devices/alcatel-ot756/uart-probe
```

The emulator's current lower flash bank is `0x02800000:0x800000`; the upper
bank is `0x03800000:0x800000`. Concatenating them in that order gives its
16-MiB image layout. This is an explicit emulator mapping, not an asserted
physical handset alias or automatic size detection:

```powershell
python scripts/dump_ot756_uart.py --tcp 127.0.0.1:9000 --region 0x02800000:0x800000 --region 0x03800000:0x800000 --timeout 120 --output artifacts/devices/alcatel-ot756/uart-full
```

For a physical port whose diagnostics are already active:

```powershell
python scripts/dump_ot756_uart.py --port COM3 --baud 38400 --transfer-baud 38400 --region ADDRESS:SIZE --output C:/captures/ot756.uartdump
```

Replace `ADDRESS:SIZE` with an established address range. Each `--region`
accepts decimal or `0x` numbers; repeat it in output order. There is no
assumed flash size, signature search, address-space sweep or target hash.
Neither the port name nor the client assigns UART 0/1: connect the actual
endpoint under test. Try the other port or another user-triggered stage only
after deliberately restarting the native diagnostic session.

Native diagnostic initialization selects 38400/8N1 in the examined image.
`--baud` controls the initial physical adapter rate; `--transfer-baud`
negotiates one of the five evidenced rates. TCP transports decoded bytes and
does not set a guest divisor. Host timeouts are configurable because emulation
can be slow; they do not change guest execution or clock rates.

`--handshake-settle` controls a separate quiet interval after the native
selector reply and host baud change, before the host ACK. It defaults to one
second; 0 explicitly disables it, and finite values through 3600 seconds are
accepted. Slow emulation can require a longer interval, for example
`--handshake-settle 60`. This wait is separate from `--timeout` and begins only
after successful selector negotiation. No request is sent during the interval.

Original `B3DE7E` sends `10 selector`, waits for its transmitter to drain through
`B77C3C`, and then calls `B78084` to configure the UART. The reply therefore
precedes configuration completion. The original driver temporarily disables
its FIFO even when selecting the initial 38400 rate again. Sending the ACK or
first RPC immediately can race this work. Native cold run008 received the real
`10 1E` reply, then failed closed when early host traffic overlapped that
configuration; it acquired zero data. The client now gives the phone this
configurable quiet interval. UART ownership/framing guards and traffic
accounting remain unchanged; the wait neither fabricates a handshake nor
establishes that readback succeeded.

The settle change passes 104 focused synthetic protocol/RPC/CLI checks. The
first selection skipped two existing external-image RPC fixtures; those two
were then run with `OT756_FIRMWARE` configured and both passed, with no skips.
Mocked wait-order tests prove host baud selection precedes the quiet interval
and the ACK follows it; they do not use elapsed wall time as firmware evidence.
Native handshaking and actual firmware readback remain separate acceptance.

## Integrity and outputs

The native transport uses DLE framing, doubled payload DLE bytes, alternating
sequence values 02/82, ACK/NAK and a payload XOR byte. The client bounds frame
size, tolerates fragmentation, rejects corrupt frames, requests retransmission
and ACKs/discards a repeated reply without counting it as a fresh sample.
An explicit request NAK permits resending the same frame. A transaction timeout
invalidates the session: an unnumbered ACK and one sequence bit cannot safely
resolve an arbitrary late reply. Restart diagnostics and use a new acquisition
directory after that failure.

With the default `--integrity checksum-repeat`, command 3 allocates its destination in the native reply buffer,
copies the requested source bytes and returns status. A separate command 0x29
computes the one's-complement 16-bit byte sum over the same source range. The
client verifies both replies and compares that sum with the received bytes.
This adds detection for some errors that preserve the transport XOR.

Explicit `--integrity repeat` omits the separate target checksum RPC. Native
frame XOR, command/status/length validation and repeated complete-block
agreement still apply. It never silently falls back from a failed checksum.
Both modes require at least two independent valid reads; the default is three.

By default, each block needs three valid independent reads and a strict
majority of identical complete blocks, with at least two matches. Corrupt,
failed or short reads do not vote. The maximum is five attempts per block.
Disagreement causes further reads within that bound; the client never combines
individual bytes from conflicting blocks or fills a missing range. Block size
defaults to 128 and is configurable from 1 to 1000 bytes. The maximum follows
the original dispatcher's allocation limit `0x405 - 29`; larger requests reject.
Progress is printed
on the host; no unverified LCD command is sent.

The output directory must be new. It contains:

- `firmware.bin.part` while acquiring, or after failure/interruption.
- `attempts.jsonl` with successful sample hashes, failures and accepted blocks.
- `manifest.json` with requested ranges, parameters, block hashes, counts,
  completed byte count and explicit incomplete/complete status.
- `firmware.bin` only after every requested byte is acquired and its saved
  block hashes and exact file length are rechecked; the manifest records the
  final SHA-256.

There is no resume mode. Existing acquisitions are never overwritten or reused
against a possibly different target. Keep all outputs under ignored `artifacts/`
or outside the checkout; `*.uartdump/` is also ignored.

XOR, additive checksums and repeated reads do not prove authenticity or defeat
systematic repeatable errors. SHA-256 protects the stored acquisition; it does
not independently certify bytes sent by the phone. The result is the **current
readable flash contents**, including current persistent data. A running phone
can modify that data. The emulator also has documented factory/battery overlays
and persistent NOR deltas. Historical original input bytes cannot be recovered
from bytes already changed or hidden by a projection. Comparing with an
independently held original image hash is a separate validation step.

After acquisition completes, the separate verifier compares every byte with
an independently held original. It refuses incomplete or locally changed
acquisitions, records all differing positions (with a bounded diagnostic sample)
and never repairs or masks differences:

```powershell
python scripts/verify_uart_firmware.py --acquisition artifacts/devices/alcatel-ot756/uart-full --original C:/firmware/ot756.bin --report artifacts/devices/alcatel-ot756/uart-comparison.json
```

## Native evidence and validation

The external supported image is 16 MiB, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Addresses below are evidence anchors for this image, not hardcoded client
entry points or permission to assume physical memory aliases.

| Evidence | Established behavior |
| --- | --- |
| Original `B3D932/B3D9B4`, `B3DED8`, `B3DE7E` instructions and reference inspection | Binary transport, escaping, raw XOR trailer, sequence/ACK policy and baud negotiation. Host sends `10 0A 10 selector`; native reply is `10 selector`, followed by host `10 06`. Selectors 0C/0D/0E/1F/1E map to 9600/19200/38400/57600/115200. |
| Command table raw `B8A37C`, original dispatcher `B46D18` | Command 3 selects `B5D1A8`; command 0x29 selects `B47C06`. Typed parameters avoid assuming native buffer addresses. |
| Original `B5D1A8` and copy import `AEEF40/EA572C` | Copy wrapper takes source, destination, byte count and swaps source/destination before the copy import. The emulator's existing memory-import HLE supplies the missing ROM copy implementation. |
| Original `B47C06` | Byte sum over `[start,end)`, returned as `(0xFFFF - sum) & 0xFFFF`. |
| Controlled original dispatcher execution | Actual encoded client requests run through original typed argument parsing, command dispatch and reply formatting. Only allocation and RTOS enqueue are declared fixture services; reply bytes and checksum results are not fabricated. Reads cover 128-byte upper ROM, 256-byte command table, 128 bytes at lower flash 02800000 and 128 bytes at protected lower flash 02FFC000. Lower-bank expectations use actual committed NOR ARRAY bytes; both copy and original checksum execute through the existing flash model. |
| Original menu `D8A34E/D8A55C` and config producer `B3E0D0` | List indices 4/5 label UART Test/UART Norm and request diagnostic selection 0/1 through config 0x1003. This is binary/reference evidence, not accepted complete physical menu navigation or a working UART session. |

Copy request payload:
`C0 03 02 <source:u32LE> 05 <count:u16LE> 01 <count:u16LE> 08`.
Tag 05 requests a native output-buffer allocation. The reply contains command
header, bounded 0A alignment tags, `03 <count:u16LE> <data>`, then
`08 <status:u32LE>`. Checksum request:
`C0 29 02 <start:u32LE> 02 <end:u32LE> 07`; reply:
`C0 29 07 <checksum:u16LE>`.

Focused validation uses these files:

```powershell
$env:OT756_FIRMWARE='C:/firmware/ot756.bin'
python -m pytest -q -p no:faulthandler tests/test_ot756_uart_protocol.py tests/test_ot756_uart_rpc.py tests/test_uart_acquisition.py tests/test_ot756_uart_dump_cli.py
```

Synthetic cases cover all byte values, frame splitting/noise/corruption,
duplicates, NAKs, ambiguous timeout, checksummed-data mismatch, repeated reads,
interruption/failure, saved-file corruption and noncontiguous ranges. A real
loopback TCP integration runs the full CLI against an explicitly synthetic
diagnostic peer and injects bad copied data with a valid transport checksum.
These establish client behavior, not real-handset or full emulator acceptance.
External firmware checks skip when `OT756_FIRMWARE` is unset; a configured
missing/wrong image fails. No reference C is compiled or included in output.

The 2026-10-29 focused run of those four files, with the external image explicitly
configured, passes **99 checks with zero failures/errors/skips**. This includes
the two controlled original-firmware checks. A closed TCP-port CLI smoke exits
1 with a concise acquisition error and creates no output directory. These are
the validation results for the client change; full regression and a complete
native UART firmware acquisition were not run for this checkpoint.

A separate bounded saved-route probe on 2026-10-29 starts at native Home
(GUI identifier 28), enters `###000#` through public keypad contacts and presses
Call. All eight press/release pairs reach the original input router; original
`D055FE` runs twice. After 2000 further ordinary opportunities, GUI identifier
93 is active, both UARTs remain unopened with no framing, and neither the
engineering menu nor diagnostic initializer observer fires. This establishes
an unsuccessful activation attempt, not a UART dump or general impossibility.
The ignored report is
`artifacts/shared/ot756-uart-dump-native-20261029/report.json`, SHA-256
`4a189f7321ef1e3e65f3663910f661b966048188ffd1d2fd34a517143d1314e0`.
Its matching archive/profile, firmware identity, physical input witnesses and
passive observations are recorded there. No guest RAM, CPU, native function
call or NV permission gate was injected for this probe.

Two further probes independently reload the same native Home archive/profile,
enter `###476#` or `000000*`, press Call and run the same 2000-opportunity tail.
Each records all eight native press/release pairs and finishes at GUI 93 with
both UARTs unopened and zero transferred bytes. The `###476#` route records
two `D055FE` entries; the `000000*` route records none. Neither reaches the
engineering menu or diagnostic initializer. Their ignored reports are:

- `artifacts/shared/ot756-uart-dump-native476-20261029/report.json`, SHA-256
  `712d74dd3b4d5edea7f954cf0482790d88289241dfc57f46bba105fdd5bd2d03`.
- `artifacts/shared/ot756-uart-dump-native-zero-20261029/report.json`, SHA-256
  `7af4464b8b00eb0aef724294f63b39baaf4ee1808792d5b01f1bf49831b8f9df`.

These three bounded unsuccessful routes leave native diagnostic activation
unresolved. They do not prove that every phone stage or menu route lacks it.

The focused native-RPC selection was rerun after adding the two lower-bank
extents to its original-dispatcher case: **30 passed, zero skips**, with the
external image configured and no emulator guard changes. The ignored JUnit
report is `artifacts/shared/ot756-uart-rpc-lower-flash.xml`. This confirms those
controlled lower-bank transactions; it does not establish a full-image dump
or solve diagnostic activation.

A final targeted probe uses the distinct R5 Home archive
`native-language-cold-nor-187-r5/progress-0014.ppst` and its matching profile.
It enters `000000*`, waits 1500 ordinary opportunities, presses Call and waits
2000 more. All physical key witnesses complete, but no secret-code parser,
engineering or diagnostic initializer observer fires; final GUI is 4095. Its
report is `artifacts/shared/ot756-uart-dump-native-r5-20261029/report.json`,
SHA-256 `b4172dc1c21535e7a360bd9d202b20a23603f946312217de9cf9071fa3d38590`.

R5 retains UART 1 controller framing, which prompted a separate read-only
preflight. It finds both native driver-open records absent and diagnostic
descriptor channel `FF`. UART 1's stored line 70/divisor 676 therefore does
not establish a live diagnostic service. No endpoint, Force override,
handshake or readback was attempted after that precondition failed. The report
is `artifacts/shared/ot756-uart1-live-wire-20261029/report.json`, SHA-256
`f994e4e867b6f17bc6dfe763ef3196fd58408756966897258feb55528fc21d6b`.
Native diagnostic activation remains the unresolved prerequisite for actual
UART acquisition in these saved routes.
