# OT-715 bounded DSP resource setup and selector

These transactions extend the default OT-only offline mailbox. They do
not emulate DSP instructions or the modem, and do not change LG W5200. Unknown
packets, parameter variants and unverified native consumers remain blockers.

## Resource setup: 045D,0004,03FE,A000

**CONFIRMED native contract:** after the [action timer](ot715-action-timer.md)
expires, original action-eight callback `03CC7CE0` publishes this four-halfword
packet through `03CDB73C -> 00014ABC`. The address words come from the descriptor
created by `03C1E0AE`: base `03FEA000`, end `03FF8FB8`. The scalar four and the
physical DSP interpretation of this range remain unknown.

After publication, the original code queues callback `03CC7CD9` in the native
completion ring `03093E7C`, incrementing producer `03093E78`. It registers no
reply opcode. The action dispatcher's return at `CCA6..CCB6` reports outstanding
completion work; IRQ handler `632A -> 63C8..63D0` calls registered `C9A5`, which
wakes the worker through `16742`.

The worker's empty-RX branch `C6C8..C6CC -> C7AA -> C876` still drains that ring.
Its frame helper `16996 -> 55A2` reads hardware counters, not a DSP response.
The original callback `CC7CD8 -> C1E1D6` therefore enables the selector queue
without an incoming acknowledgement. The emulator must not call it directly.

**Explicit offline HLE:** after the preceding native diagnostic has completed,
the exact setup transaction retains its three parameters after the mailbox
delay and produces no reply or response IRQ. Its physical DSP work is omitted.
Native code, descriptor and exact-image guards authorize this behavior.

## Selector request: 027C,FF06

**CONFIRMED native contract:** `03C1A080` stores requested selector six at
`030806E2`, marks the request unavailable at `030806E3`, retains callback
`03C1E0FB` at `030806D8`, and publishes the two-halfword request. Initializer
`03C1A108` registers incoming opcode `A8` with parser `03C1A0C9` through
`03C1A284`.

The parser `03C1A0C8` treats the incoming second word's low byte as the selected
value and high byte as status. It reports result zero only when the low byte
matches the retained request and the high byte is zero. Echoing request `FF06`
would report failure. The original parser releases its own power/clock hold
bits and marks the interface available before invoking its saved callback.

The incoming route is available before general DSP readiness: `C6A4` admits
opcode `A8` at `C6EA`; copied table `31808` routes it to `03CD8C17`, which forwards
the packet through `03C1A1C4`. The hardware task's original `03C1A312` dispatcher
later calls the registered parser. No guest task, selector callback, event1916
or UI reply is invoked or fabricated by the host.

**Explicit offline HLE:** only this exact selector request, after completed
resource setup, receives delayed response `02A8,0006`. Selection is virtual;
the physical meanings of selector six and request byte FF remain unknown.
The guard verifies original code and tables, the retained selector/callback,
queue readiness and pending request throughout TX and native RX copying.
The two-tick latency is provisional device time, not measured hardware timing.

## Silent configuration: 035E with original table values

**CONFIRMED native contract:** producer `03C02A94` copies two halfwords from
its input into a three-word packet headed by literal `035E` at `03C02B6C`.
The observed input is the native configuration at `0307EBF8`, containing
`8000,0000`. The next observed transaction uses `8300,0000`. Original
table `03C464D8..03C46504` has three distinct rows: `8000,0000`,
`8300,0000` and `8304,0000`. Caller `03C02FB0` selects those words from the original table;
after publishing at `03C0306A`, it schedules its own RTOS timer through
`03C03086 -> 03C02CE0`. This path does not wait for a DSP reply.

**Explicit offline HLE:** retain only those three table configurations after a delayed
transaction and completed selector six. Do not generate audio samples, an RX
packet, timer completion or callback. The words' physical meaning remains
unknown. Other configuration values still trap. Live producer, literal, timer
caller and configuration guards keep this exception local.

The later inserted-SIM run also produces a native bit15-clear transition from
`8000,0000` to `0000,0000`. Its separate bounded policy, source/state guards and
original-instruction evidence are documented in
[ot715-dsp-audio-disable.md](ot715-dsp-audio-disable.md).

## Validation

All instruction evidence comes from the external raw image with SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Copied low-code offsets are `00507188 + PC`. No firmware or reference inputs
are included in this repository or distributions.

Device tests cover ordered setup, elapsed-time completion, no setup reply/IRQ,
selector reply acknowledgement, strict mode, changed code/request state and
unknown neighboring packets. Eight external-image cases run the original
selector parser and release helpers on both execution backends. They stop at
the original callback entry to observe its result, including wrong-selector
and nonzero-status failures; they do not substitute any guest instruction.

A real-reset probe reaches setup at tick1168, next request at1179 and original
RX forwarding at1181. The mailbox reports five completed transactions, three
replies and three native acknowledgements. Protected NOR remains unchanged.
This establishes the hardware-to-native-queue path, not a recognizable UI or
complete sound initialization.

The longer selector probe proves both original selector completions. At tick
5722 native `03C043B2` consumes event1916, calls `03C043A2` and restores event
set1005. Pending hardware-service work is then consumed. The next command is
the configuration above at tick5728. The original counter wait before this
transition expires normally; no delay-loop bypass or clock change was needed.
Six additional external-image cases execute the original configuration packet
producer on both backends and observe its original queue-publisher entry.

The first configuration completes in a real-reset run, which then reaches the
second table row at tick5937/251 context switches. Its original software timer
continues the sound state machine; protected NOR remains unchanged. No native
playback completion or GUI frame is established by this checkpoint.

The subsequent missing1706/1702/1700 sound parameters and bounded0243 signed
configuration are documented in [sound resources](ot715-sound-resources.md).
Their provisional calibration and per-enqueued-packet authorization are
separate from the fixed ROM035E configurations above.
