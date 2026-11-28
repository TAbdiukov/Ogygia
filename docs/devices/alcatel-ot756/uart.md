# OT756 UART and original wired AT service

The separate experimental [UART acquisition client](uart-dump.md) uses recovered
native binary diagnostic commands for memory copy/checksum. It requires an
already active diagnostic service; basic AT acceptance below does not validate
that mode or establish a complete firmware dump.

**Interfacing** offers **Wired AT (original firmware)**, **UART 0 (raw bytes)**
and **UART 1 (raw bytes)**. Each supports Console, Command line or TCP socket.
Wired AT and raw UART 0 use the same UART bank and cannot have competing
host endpoints. UART 1 is separate; the 9800 counted SPI controller is not UART.

Choose Wired AT and start its native service, or send a command: bounded host
input waits for real initialization. The console shows when it is waiting to
open the guest connection, opening it, or waiting for the UART after the
native open returns. It shows the normal input queue once the guest UART and
parser are ready. Reopening the console can reuse the live guest connection.
The original OT756 allocator, request queue,
AT task, UART interrupt/software rings, parser and replies execute. Basic `AT`
returns the firmware's `OK`; no host AT interpreter or OT715 ABI is substituted.
Other commands follow the firmware, but cellular/RF services are not accepted by
this evidence.

The raw UART 0 **Force UART enabled** checkbox also requests that same original
wired initializer when its driver has not opened. It can be checked before the
port opens; the request waits for a proved native receive boundary and input
waits for actual framing/parser readiness. No guessed framing or IRQ unmasking
is supplied. An already initialized raw controller remains raw. UART 1's checkbox
only overrides wire enable/clock after its native driver has configured it;
use the phone's Infrared route first. It does not initialize an unknown IrDA
framing mode or create an optical peer.

Unchecking removes the virtual wire override. It does not close the native
service or discard accepted device bytes. Endpoint attachment and checkbox state
are host choices, reconstructed after reset/load rather than serialized. An
activation still borrowing a native frame must finish before saving; a completed
activation and its native queues/timers can be saved normally. Electrical cable
pins and physical connector detection remain unknown.

```powershell
w5200emu firmware.bin --serial-list-ports
w5200emu firmware.bin --at-console wired
w5200emu firmware.bin --headless --max-quanta 0 --at-socket wired=127.0.0.1:9000
w5200emu firmware.bin --serial-console uart1
```

`--serial-*` and `--at-*` are aliases for selecting these endpoints; they do not
add a parser. Console Enter sends CR; TCP is a byte stream. Command line reserves
stdout for native bytes and sends emulator diagnostics to stderr. Headless
budget 0 runs until a native stop or host interrupt.

## Original binary contract

The original B719A0 driver selects byte banks 0600A000/0600A800 and publishes
them at 031645E8 + channel*10DC. B77D18 installs receive wrappers 14040/1404C
on IRQ24/26, and transmit wrappers B71988/B71994 on IRQ25/27. The receive
wrappers execute copied 13EAC. Its DATA reads, original B711E4/B71308 ring
operations and deferred B7152C callback remain native instructions. Hardware
FIFO bytes are not copied into those software rings by host code.
The original 13D7C buffered transmitter fills the hardware FIFO from its native
software ring; the original TX interrupt handler drains the remaining ring.
First-level interrupts retain the ARM return frame in the interrupted task's
allocation, while nested interrupts save it inline below the IRQ-stack top.
Both layouts, the original saved-PC offset and task-stack lifetime are checked.

Byte registers are DATA+00, receive status/error clear+04, line control+08,
divisor high/low+0C/+10, CONTROL+14, FLAGS+18, and interrupt status/modem
acknowledgement+1C. The original driver consumes FLAGS busy bit3, RX-empty
bit4 and TX-full bit5. It reads DATA before receive error bit2, discards an
errored byte, and clears the receive error register. Reading interrupt status
never consumes a receive byte or acknowledges transmit progress.

The decoded FIFO policy is virtual: a 16-byte FIFO when line bit 4 is set
(otherwise one byte), half-full receive and half-empty transmit thresholds,
and a receive timeout of 32 bit periods. No modem transitions, electrical cable state, loopback,
IrDA PHY or physical clock frequency is inferred. The supported native
framing/divisor determine byte duration; default divisor 29h/8N1 takes 32
board ticks. Clocks 2/3 and UART enable pause wire progress without catch-up.
Host polling and register reads advance no guest time. Input first enters a
bounded 4096-byte wire queue and reaches the hardware FIFO only at subsequent
ordinary device epochs. TX bytes reach the host only after transmission.
Interrupt levels follow their native enable bits and FIFO state; masking a
source or stopping the wire clock preserves the owning cause.

An optional profile setting, `virtual_uart_clock_multiplier`, selects an exact
integer from 1 to 64. The default 1 retains the existing timing and is omitted
from profile snapshots. Higher values multiply only the UARTs' local source
clock advancement at each existing device epoch. Native divisors, frame bits,
enable/clock gates, FIFO limits, receive timeout, interrupt levels and byte
accounting continue to apply. General board timers and CPU execution are not
accelerated by this setting. Every transmitted byte still comes from the native
driver; the option supplies no parser, firmware data or acknowledgement.

This is an explicit virtual timing policy; the physical UART source frequency
has not been recovered. For example, multiplier 16 with four board ticks per
opportunity advances six 8N1 characters at the native 115200 selection
(divisor 0Dh). Delayed native interrupt handling can still cause FIFO overrun;
this arithmetic does not establish a successful dump or safe sustained rate.
Nondefault timing binds the state identity exactly and cannot adopt historical
timing archives. Select it before reset rather than changing a running profile.
Archive preflight passes the already identity-validated profile to its detached
hardware validator. Fresh reset archives with multipliers 1, 16 and 64 roundtrip
and reject a receiver with a different multiplier (**3 external-image checks**,
no guest execution or memory fixtures).

The focused clock/profile/CLI run passed **146 tests**. A separate retained
default UART catalog/identity and explicit ADC identity selection passed
**9 tests**, with 66 unrelated cases deselected. New clock checks use only
declared host hardware queues and forbid guest memory access; they cover phase,
framing/divisor scaling, clock/enable pause, timeout, FIFO overflow and state
identity. Native cold UART throughput and full-image hash acceptance remain
separate runtime checks.

## IrDA/SIR register route

Original B49096/B490FA tails program channel 1's byte prescale A820=6 and
set/clear CONTROL bits 1/2. These sites are admitted with their own original
code, bank and native stack/handle proof. The existing initialized UART/FIFO
state remains authoritative; no separate optical peer or IrLAP response is
supplied. Controlled tests execute the real PUSH and register tails over an
already native-configured UART, including disable, native UART close and
re-enable. They do not claim a full allocator/power sequence, visible Infrared
activation or a natural timeout callback. The mode bit is stored faithfully;
the host transports remain decoded byte streams.

## State and ownership

The current state identity explicitly includes the two-port UART policy and
its exact queues, phases, accounting and four lazy IRQ owners. Construction
and old-state adoption do not arm a port or replay a byte. Old archives may
omit the controller only under an exact prior identity with IRQ24..27 unowned
and cause-clear, without new A000 or IrDA prescale storage. The complete old
28/17 configuration catalogs retain their exact order, with the preceding
current core appended once to produce 29/18. Existing A800 configuration,
including control 79h, survives unchanged. Its first genuine native DATA store
can adopt that framing; loading performs no transfer or IRQ replay. Host sockets,
terminals and their staging buffers stay outside archives; reset and load
close endpoints and rebind fresh model-owned adapters. Disconnecting an endpoint
does not clear already accepted hardware/wire bytes.

Each native UART register access still compares all **31 original code spans,
4180 live bytes**, in their original failure order. Canonical immutable image,
machine, library and address-space owners can batch these comparisons through
`AddressSpace.first_mismatch`, using the shared-memory C comparator when
available. Only immutable expected bytes are cached; current code spans, ROM
layout, copy ranges and method ownership bind that cache. Custom readers or
libraries, mutable images and unsupported translations keep the original
per-span checks. Guest stores and alias writes are observed on every comparison,
independently of the host write-generation counter. Native frame, IRQ, task and
register checks remain in place.

Actual immutable firmware bytes receive one SHA-256 check per UART controller.
A host-only weak ownership pin authorizes later reuse; the public `firmware`
tuple is metadata and cannot authorize coherently forged bytes. Every access
checks the exact current image/raw backing and retained pin. Replacement,
mutable or fake owners fail closed. Fresh and restored controllers establish
their own cryptographic pin; successful live-code results are never cached.

The focused proof/image suite passed **99 tests**, including guest stores,
alias/remap changes, first-failure equivalence, custom callbacks, forged pins
and spoofed hash metadata. The retained external-image native UART suite passed
**36 tests**, and the configured native archive roundtrip passed separately.
These are controlled checks, not a complete UART acquisition.

A separate isolated external-image guard benchmark compared the same 31 spans
and 4180 live bytes. Median code-proof time changed from 209.35 to 17.91
microseconds. Including the prior repeated 16 MiB image hash, the measured
image/code pair changed from 84.73 milliseconds to 19.18 microseconds. This
benchmark executes no firmware, task, UART traffic or dump and does not measure
native throughput. Its report is
`artifacts/shared/ot756-uart-dump-runner-20261029/code-proof-benchmark/optimized-report.json`,
SHA-256 `f1de02bb3f2c9b9eccaa43bd56640c566e24566c82ce96e1965a1a3b86f872a3`.

General clock/GPIO/configuration storage uses the same immutable-image
optimization independently of UART. `Board._storage_guard` hashes actual
canonical `FirmwareImage` bytes once per Board, retaining authorization only in
a host-only weak ownership map. Every access still checks the exact image,
data and raw backing, bus arguments, current CPU context, pending transaction,
architectural store lease and configuration dictionary. A pinned Board cannot
adopt a replacement, mutable or fake owner. Public cache attributes and spoofed
hash metadata cannot authorize canonical bytes. Fresh/restored Boards establish
their own pin; no saved fields or state identities change. Unpinned foreign
test-image owners retain their original SHA callback on every access and never
acquire canonical authorization.

This changes host validation cost only: native idle/power requests, register
storage, clocks, CPU instructions and interrupts still execute normally. No
native power command, sleep bypass, task pause or memory response is added.
The focused pure image/clock/cable checks passed **105 tests**; the retained
UART/general-services selection passed **54 tests** with the external image
enabled and no skips. An isolated storage-guard benchmark measured median
82.62 milliseconds before and 13.12 microseconds after, preserving CPU state,
configuration and host memory-generation count. It executes no firmware or
hardware write and does not measure full UART throughput. Report:
`artifacts/shared/ot756-uart-dump-runner-20261029/board-storage-guard-benchmark/report.json`,
SHA-256 `327dfa5cdb1c9d17cdbec715a0fdd94a7fc1926486310e2c79dfcffb73e76703`.

## Validation

The external supported image was used for the following focused runs. Counts
overlap retained checks and must not be added together.

| Run | Result and scope |
| --- | --- |
| [076](../../../artifacts/devices/alcatel-ot756/hle-investigation/uart-native-2026-10-24/076-host-interruption.json) | Host-interrupted slow controlled BUSY fixture; no firmware pass/failure claimed. Its CPU allowance was reduced without changing the wire clock. |
| [077](../../../artifacts/shared/ot756-port/ot756-uart-focused-20261024-077.json) | 246 passed, 5 failed: malformed live configurations were correctly rejected at save before an older corruption fixture could forge an archive. |
| [078](../../../artifacts/shared/ot756-port/ot756-uart-state-focused-20261024-078.json) | 130 passed: 50 current/old UART archive cases and 80 selected historical checks. |
| [079](../../../artifacts/shared/ot756-port/ot756-uart-repair-focused-20261024-079.json) | 37 passed, 2 failed: all 12 IrDA and five repaired corruption cases passed; two new TX fixtures lacked the dispatcher in-service mask. |
| [081](../../../artifacts/shared/ot756-port/ot756-uart-tx-focused-20261024-081.json) | 2 failed: native TX returned and drained its ring, exposing an incorrect declared ARM-frame location. The original first/nested frame geometry and saved-PC offset were then corrected. |
| [083](../../../artifacts/shared/ot756-port/ot756-uart-irq-state-focused-20261024-083.json) | **86 passed, 0 failures/errors/skips**: 36 UART cases, including both banks, first/nested IRQs, bootstrap-frame proof and atomic frame negatives, plus all 50 UART archive cases. |
| [084](../../../artifacts/shared/ot756-port/ot756-uart-registry-focused-20261024-084.json) | **5 passed, 0 failures/errors/skips** after the descriptive metadata update: bundled discovery, state-adapter registration and raw UART capabilities. |

Run 083 retained unchanged fingerprint
`72a8d51ac0b68ea508944874453b8eb31042b3f48645b2e7c2b8840d8e4af54c`.
Its report SHA-256 is
`4c70a003feba1d0790e7326d382f02b1f04a85dc01f2e52f63ec506f52d7d955`.
The earlier failures and interruption remain in their original reports.

Those early controlled fragments and TCP-byte checks predate the native AT
acceptance below; they do not establish a fresh boot-to-UART or optical peer.
The handler fixtures declare task/ring allocations, in-service masks and ARM
frames; they do not claim a natural UART vector entry or architectural unwind.
Full regression remains deferred.

## Native Infrared receive-drain admission

[Native204](../../../artifacts/devices/alcatel-ot756/hle-investigation/native204-semantic-audit/closed-native-rx-flush-blocker.json)
used a SIM-present Home archive and seven public contacts to reach Tools,
Infrared record 19 and the original generic 35 initializer. Native channel 1
opened and executed the SIR mode writes, then the original receive-drain
helper stopped at B4918E. The run ended with raw status 1 after 5769
opportunities and no finalization errors. All six saved archives, each with
39 blobs, retained valid CPU/save-work metadata; the runtime and loaded DLL
pins stayed unchanged. No timer booking, completed activation, timeout or
re-enable is established by that failed run.

The original B4917A helper reads DATA before checking RX-empty. Its DATA load
into R3 at B4918E is immediately overwritten by the FLAGS load at B49190;
after draining, original B712B4 resets the software receive ring. These two
sites now use the existing hardware FIFO with their original code, consumed
channel stride/state-table inputs and actual task-owned frame checked.
Real bytes are removed and their IRQ level changes normally. At this specific
discard-first load only, an empty FIFO returns its existing latch or virtual
zero sample without changing receive accounting or creating a byte. The
immediate original overwrite makes that sample unconsumed. Other empty DATA
contexts still reject. No optical response or AT reply is supplied.

[Focused090](../../../artifacts/shared/ot756-port/ot756-uart-flush-focused-20261024-090.json)
passed **64 checks with zero failures, errors or skips**: 16 new drain/guard
cases, 36 retained UART cases and 12 retained IrDA cases. The native-drain
fixtures execute original instructions over declared task/ring inputs;
they do not establish completion of the full physical Infrared scenario.
The combined runtime/test fingerprint stayed
`efe0b75c139b5ffe56729f348058a10ee386b9d6dcf54444d4ed7468da79afee`.
The report SHA-256 is
`f0b02be264bd15fd606733a6561e287e28c1abfb19f0d3f1373a56d0b270c9ea`. Full regression remains deferred.


## Original wired AT and force-checkbox acceptance

**CONFIRMED - native saved-route execution:** run 249 starts from the SIM-present
R5 Home with UART 0 unopened, using the unchanged legacy profile (1000 requested
instructions and 32 device ticks per opportunity). The host requests original
`D37380(1,0)` only at a proved completed native receive. The original allocator,
5400 request/task route, UART 0 RX interrupt/software ring, `C04048/C040B0` parser
and native transmit run normally. After 2871 opportunities the wire contains
`AT\r\r\nOK\r\n`. The real producer returns connection 1 after 1617 opportunities
and 55 real IRQ entries; its complete CPU/banks/CP15, receive frame and output are
restored. The initial safe checkpoint independently matches the unborrowed
receive CPU witness. All three saved archives and 132 blobs pass CRC/hash,
CPU and save-work verification.

Run 253 repeats the unopened-bank route through the **raw UART 0 checkbox**,
without pressing the separate Wired AT Start action. It first saves the same
native `OK` milestone at 2871. It then sends NUL/FF plus `junk` and CR, waits for
wire drain and 100 ordinary opportunities, sends a CR-resynchronized `AT+ZZZ`,
receives the firmware's `ERROR`, and sends a fresh `AT`. The later native `OK`
completes at 3305. The exact reply stream is:

```text
AT\r\r\nOK\r\n\x00\xffjunk\r\rAT+ZZZ\r\r\nERROR\r\nAT\r\r\nOK\r\n
```

UART 0 accounts 21 received and 42 transmitted bytes, with no overrun in this
paced case. All five archives and 221 actual blobs, CPU/save-work metadata,
source/runtime pins and loaded DLL remain valid. The junk spacing is ordinary
guest execution, not a manufactured native completion. Parser/error/reply bytes
are firmware-owned; the host neither recognizes commands nor injects results.
Large wire bursts separately use the bounded FIFO's modeled overrun/error/drop
policy rather than a host exception. These cases validate basic AT, one bounded
unintended-byte sequence, one unknown command and recovery. They do not accept
all AT commands, RF/network services, electrical cable detection, an optical
peer, or a mouse-to-device end-to-end scenario.

The preserved failed attempts remain distinct: 242 exposed the native UART 0
modem FLAGS helper, 245 reached bank2 timer programming, and 250 accepted initial
Force UART 0/AT but stopped later at the UART empty helper called by bank0 IRQ 21. The
last addition admits that original read with its 24-byte parent plus 8-byte helper
frame, original consumed slot/registers, interrupted ARM frame, source 21 cause
and timer ownership checked. Its status semantics do not change. Controlled
cases execute the original handler/helper and deferred enqueue; their declared
IRQ prerequisites do not claim complete architectural dispatch/unwind.

Validation history is retained without adding overlapping selections:

- 103: 184 pass/two stale fixture failures; 103-r2 passes the two repaired cases.
- 104 modem selection: 41 pass. The global fingerprint changed through an
 unrelated added NVRAM test; every captured OT756 source/test hash stayed equal.
- 108: 126 pass/one old menu-caption assertion; 108-r2 passes the exact updated
 `Interfacing` assertion. All 127 distinct selected cases pass.
- 110: 45 retained pass/22 new fixture misses caused by uninstalled UART IRQs
 preempting a declared handler body. 110-r2 passes all 22 after masking only those
 fixture-only uninstalled sources, preserving their causes and CPSR.I clear.
 No production guard or CPU allowance was relaxed. All 67 distinct cases pass.

The console-status replay resumed saved Home at quantum 130,828 and
submitted `AT` through the console's polling path with no SDL window.
It showed the wait for the native open, the open itself at 132,082,
and a ready guest UART at 132,878. A fresh console instance reused
that guest connection. Both submissions received native `OK`, and
the guest produced one connection return across the two submissions.
The ignored receipt is `wired-at-console-status/results.json` under
`artifacts/devices/alcatel-ot756/mayo-audit/`, SHA-256
`8bd1b07ad0a6e4688bac018b16c1bc740e2f837cb808e9e3d5055a5c5a182dba`.
The 118 focused AT, UI and UART checks passed with the external firmware.

Ignored native proofs (relative to
`artifacts/devices/alcatel-ot756/hle-investigation/`):

- `native249-semantic-audit/closed-original-native-at-ok-proof.json`, SHA-256
 `f5f314ede802daf4d3176991d31e19912bcc6315b3ca3bcefb2d21316d28ca16`.
- `native250-semantic-audit/closed-force0-initial-ok-recovery-blocker-proof.json`,
 SHA-256 `4abf7a4ad0618dc462ed9db8731a1f208086ac0dfc9c8a6be6503e745f33a3c0`.
- `native253-semantic-audit/closed-force-uart0-native-error-recovery-proof.json`,
 SHA-256 `2d13f771c0ed3a7ad96db169663728beaf03dea8ca4efa9913d2af3c6bb4e93e`.

The 253 executable fingerprint is
`92f91548e0a604092c7445cfd5c506a1b354845eb4ec7353a5a45ebb93b81f99`;
the loaded native helper SHA-256 remains
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.
The final metadata-only 110-r3 selection passes all five registry/adapter/channel
checks with no failures, errors or skips. Full regression remains deferred for
this milestone.
