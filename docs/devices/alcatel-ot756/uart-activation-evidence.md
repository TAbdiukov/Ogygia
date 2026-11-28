# Native UART activation investigation

These observations use the external 16-MiB image with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Static analysis navigates the original binary with the reference C; no reference
C is compiled. This evidence does not establish a complete UART acquisition.

The failed cold runs below precede the
[original-preserving board-input selection](uart-original-preservation-inputs.md).
Later static analysis locates the first nineteen volume programs in startup
history/counter updates after accessory initialization, and the factory updates
in native identity correction. The unconditional filesystem initializer is not
by itself proof that those writes are unavoidable. The newer input checkpoint
opens UART 0 under read-only NOR without those program/erase operations.

## Cable startup and storage ordering

The optional [boot accessory](boot-accessory.md) inputs reach original native
startup admission. A fresh cold run with RTC source 8, diagnostic cable source
`1000`, original factory bytes and raw voltage ADC 500 publishes native source
`1008` and accepted mask `18`. The original alarm branch skips the early logo.
The host records the admission; it supplies no accepted word, branch or LCD data.

Original `B48830` nevertheless calls configuration/filesystem initializer
`B3651E` at `B48C14` before accessory initializer `B4A0D0` at `B48C52`.
The later GPIO hotplug task installs its handlers through `B476DC -> B4A24A`.
An early externally asserted IRQ cannot be treated as an initialized accessory
service. The UART1 transfer body `B394F2` has no discovered direct branch or
entry-pointer reference in the supplied image; its existence is not an
activation procedure.

Read-only cold run `run-005` stops before either UART opens. Its primary
exception is an undefined instruction at Thumb address zero. Passive existing
exception diagnostics retain the preceding instruction addresses and CPU
registers: configuration worker `B6EFBC` takes the error-9 return from
`B7F38C`, returns through `B80EE0`, then `B7BF0C` pops PC zero. The later public
logger context rejection at `B72062` is a secondary failure. Removing that guard
would not resolve the earlier failure or activate UART.

Writable comparison `run-006` passes the protected run's failure point. It
completes 24 native program operations across three lower-NOR sectors before
its 25th program remains busy. Native instruction work continues while the
legacy epoch/tick count stays at 29,634 / 3,793,152. The run is stopped through
its host stop file. Its exit zero means a deliberate host stop, not successful
boot. The legacy retry path does not advance device epochs; the existing
`instruction-budget` policy has separate continued-status-read support.

The writable comparison has changed the flash ARRAY. It cannot establish a
byte-for-byte original-image dump, and those changes must not be repaired or
masked using the reference image. Read-only NOR deliberately returns native
protection failures; silently acknowledging discarded writes would manufacture
storage success. These observations leave an original-preserving activation
route unresolved.

The ignored evidence root is
`artifacts/devices/alcatel-ot756/uart-cold-acquisition-20261029/`:

| Artifact | SHA-256 |
| --- | --- |
| `run-005/summary.json` | `06bcf7798159eea873fad3643efa584f4e7022b2cbfd8fa6ecea8ba4d0c6d8dc` |
| `run-005/trace-tail.jsonl` | `e8974b2033bdd80af78fb5d316ffc1fe4884b6e3d57a4119a4a9316fdfaa26e1` |
| `run-006/summary.json` | `576aee5698ac83e61211b9ad81f66d5c8ccd72be03d1c30558e0612a3334013d` |

These runners use ordinary execution and public UART endpoints, without host
RAM/ROM reads, CPU edits, injected native calls, archives or generated replies.
The fault trace observes architectural registers and existing instruction
history only. No client attaches to either unopened UART; no firmware data is
acquired in these runs.

## Magic-word and AT protocol leads

The original debug sender emits `M`, `A`, `Y`, `O` using four CP14 DCC output
operations. This establishes a debug-channel marker, not a UART input password.
No plaintext UART magic word is established by that sequence.
The [MAYO report](mayo-debug-marker.md) traces the native countdown and the
effect on later debug logging.

A separate saved-Home probe uses the public original Wired AT endpoint. Native
`AT` returns `OK`; `AT+CPROT=?` advertises modes 0/V1.0/1 and 16/V1.1/16;
`AT+CPROT?` returns `ERROR`. The exploratory reader times out after bare
`AT+CPROT=16`, recognizes only `OK`/`ERROR`, and does not retain partial bytes
for that last transaction. Consequently the setter outcome is ambiguous. No
later AT command is sent, and the probe is disposed.

Static setter `C0F9AC` accepts mode 16 and optional V1.1/16 parameters, then
switches through `D37574` after a native IPC exchange. This is not a direct call
to diagnostic initializer `B3E0E4`. The primary
[Gammu Alcatel implementation](https://github.com/gammu/gammu/blob/master/libgammu/phone/alcatel/alcatel.c)
uses the matching advertisement and the full setter
`AT+CPROT=16,"V1.1",16` for Alcabus personal-data synchronization. Its
[Alcabus transport](https://github.com/gammu/gammu/blob/master/libgammu/protocol/alcatel/alcabus.c)
has different framing from the recovered DLE diagnostic service. CPROT support
therefore does not by itself prove memory-read or firmware-dump access.

The ignored probe report
`artifacts/shared/ot756-native-cprot-20261029/report.json` has SHA-256
`86b9f3d441f49dd32ca4332fd42b5c70e93f453db0e34d9d70a1fe95a5df7276`.
Its saved Home flash state is also unsuitable for claiming an untouched
original image.

## Native UART read acceptance

Run `015` uses the matching identity/reset inputs with **writable** NOR and
retains every native write. It keeps the normal 2000-instruction/four-tick
invocation policy. Register-only diagnostic hooks establish that command worker
`100C` initializes successfully, publishes healthy status zero, and receives
its native semaphore release. Its priority is 48; UART task `1005` has priority
21. Higher-priority startup work continues before `100C` returns from its wait.
There is no observed extra command-envelope or authentication requirement.

The UART client negotiates selector `1E`/115200 with a 60-second quiet interval
before ACK, then sends one command-3 read of 128 bytes at `02800000`. Native
framing accepts and ACKs it. The client's 600-second response deadline expires
before startup work finishes; it fails closed without retransmitting or
resetting the request. Later native execution reaches `B471EA`, `B46D18`, the
copy wrapper, response enqueue and UART transmit. A separate TCP receiver sends
zero bytes and captures two identical, valid sequence-`02` retransmissions of
that pending response. Each has native command/status/length validation and a
128-byte data span.

The acquired block's SHA-256 is
`e9175db65a9789096ca9cb5524d3abc2107df03e3c9ba3af1aca628f9c5d3bd2`.
A separate post-acquisition byte comparison finds **zero differences** from
original file offsets `0..127`. The 292-byte raw wire capture has SHA-256
`1d4dd446b501f251deff12b107dc8736ba6b032ae1cfd50f1efffff0a7bc50ca`.
These are two retransmissions of **one independent native read**. They do not
satisfy independent repeated-read acquisition, complete-image capture or
whole-image equality. Writable run `015` has completed 24,539 native programs
across seven sectors when deliberately stopped; its whole ARRAY must not be
assumed identical to the reference.

The ignored evidence is under
`artifacts/devices/alcatel-ot756/uart-cold-acquisition-20261029/passive-015/`:
`validated-wire-evidence.json`, `wire-rx.bin`, `pending-copy-0000.bin`, and
`partial-original-comparison.json`. The last report has SHA-256
`3e4b2d1e5be3b96b345b40f7ca58ddcaae535654b6651e1f5641f624ac331c24`.
The original file is supplied only to that separate comparison, never to the
UART receiver. No bytes are repaired, masked or obtained from emulator memory
APIs.
