# Easy-EU application format and read-session timing

**Confirmed.** This is an offline interoperability study of an isolated,
inert file span. The bytes were read and measured without transformation
or writeback. No Easy-EU, uploaded application, or emulator code was executed.

## Format and scope

**Confirmed.** The primary bootstrap sends the fixed span at file offset
`00088B7C`, 4,965 bytes, with SHA-256
`3a0e792a91100fe3e22dc33905f7c954e187ef4d9c0d182c805ec643909bfd0a`.
The hash matches EEU-1. Offsets below are relative to that span.
[Uploaded-application inventory](alcatel-easy-eu-read-path-notes.md#uploaded-application-inventory)

**Inferred.** The visible entry is little-endian ARM machine code with a
Thumb continuation. At offsets `+0000` and `+0004`, the words decode as a
PC-relative address calculation and an indirect branch that enters
Thumb at `+0008`. The opening eight bytes form an executable entry stub.
A separate file-format header remains **Unknown**.

**Confirmed.** The visible entry uses device-dependent data from outside
the span before handing off to the application body. **Unknown.** The
body's message table, implementation and timing. The findings about
messages and optimization come from the host-side read path in EEU-1.

## Protection classification

Offsets below are relative to the fixed Easy-EU span unless marked as
ROM addresses.

| Evidence item | Result | Observation |
| --- | --- | --- |
| a. Flatter byte distribution | **Confirmed.** Absent in the sample. | The 4,829 stored bytes at `+0088–+1364` have Shannon entropy of 5.8575 bits per byte, 225 distinct values, and a largest bin of 23.359%. The equal-length BF51G-1CALCN1 UART ROM sample at `03E26B28–03E27E04` has 6.7917 bits per byte, 243 distinct values, and a largest bin of 5.115%. The stored sample is less uniform. [ROM receiver evidence](../devices/alcatel-ot715/uart-guest-service.md#rom-comparisons) |
| b. Continuous disassembly at the entry target | **Confirmed.** Present for the entry. **Unknown.** The application body. | The branch at `+0004` enters a coherent Thumb instruction stream at `+0008`. The later handoff at `+0076` branches through a register after preparation. The body was outside the disassembly check. |
| c. Self-contained transform | **Confirmed.** Absent. | The entry prepares bytes before the handoff, but the read at `+0054` uses a fixed device-memory address instead of a span-relative input. The file does not supply that input. |
| d. Pass/fail integrity or length gate | **Confirmed.** Absent in the visible entry. | The comparisons leading to branches at `+0044`, `+005E`, and `+006E` control repetition in the entry. No separate checksum, signature, or length admission gate is visible through the handoff at `+0076`. |

**Confirmed.** Classification **(c)**. The external input in item c is
decisive. EEU-2's description of a protected body came from this
dependency. **Unknown.** The purpose or strength of the encoding.

### Stop point

**Confirmed.** On entry to the uploaded span, the startup path reaches
the device-memory read at `+0054` before the application handoff at
`+0076`. Further analysis would require the value supplied by the handset
at runtime. Device handlers and instruction counts remain **Unknown**.
Static reading of this file ends here.

## Dependency resolution

**Confirmed.** The handoff address is fixed. `+0054` loads a device byte.
`+0074` loads the branch register from an inline literal and `+0076`
branches through that register. The branch destination is independent of
the byte read at `+0054`.

**Confirmed.** The entry uses that byte during application preparation,
before the handoff. This is a dependency of the instruction bytes at the
destination. The fixed address alone leaves those bytes unresolved.

This is a **hard limit for reading the application from the supplied
file**. The address is known, and the application handlers and their
instruction counts remain **Unknown**. Static inspection ends at the
handoff.

## Patch resolution

**Confirmed.** The OT-756 `TH42V-3EALRU1` ROM was checked against its
documented SHA-256. The window at file offset `00088B7C` differs from
the Easy-EU span, and the ROM contains no match for the span's entry
sequence. The entry inspection used the original Easy-EU span, verified
against the SHA-256 above.
[OT-756 firmware identity](../devices/alcatel-ot756/README.md#run-and-configuration) ·
[Uploaded-application inventory](alcatel-easy-eu-read-path-notes.md#uploaded-application-inventory)

**Confirmed.** The handoff follows device-dependent decoding of the
protected application body. The inspection stopped at that dependency.
The source-value lookup in the OT-715 notes remains unassessed. Device
handlers and instruction counts remain **Unknown**.

## Read-session messages

| Decoded host byte | Trigger and host-visible reply | Device-side evidence |
| --- | --- | --- |
| `AA` | **Confirmed.** Step 10 passes it to the serial writer before either application upload. Steps 10–17 cover the subsequent bootstrap exchange. The notes establish no separate reply to `AA` alone. | **Confirmed.** Its host transmission precedes the fixed application's upload at step 18. **Unknown.** The pre-upload receiver's handler. |
| `11` | **Confirmed.** Steps 25–28 send a little-endian 16-bit count and 32-bit address after the opcode. The host accepts `1A`, a little-endian 16-bit length, that many payload bytes, and a two-byte little-endian check equal to the negative sum of the payload modulo 65,536. | **Inferred.** The exchange is a range read, from the caller's range arguments and its use of the result in the backup. **Unknown.** The application handler and its access method. |
| `FF` | **Confirmed.** Steps 29–30 send this byte after a bad check or a failed receive. The host then accepts another reply for the current request. | **Inferred.** The host usage implies a request to repeat a reply. **Unknown.** Whether the application resends buffered bytes or reads the range again. |
| `01` | **Confirmed.** Step 29 sends this byte after a valid reply. The host can advance to the next chunk without requiring a separate status reply to the acknowledgement. | **Inferred.** Its host role is acknowledgement. **Unknown.** The application's bookkeeping or other response. |

[Exact session steps](alcatel-easy-eu-read-path-notes.md#exact-session-steps) ·
[Host reply parser](alcatel-easy-eu-read-path-notes.md#read-command-replies-and-output)

## Chunk and timing model

**Confirmed.** The host requests at most 8,192 bytes per chunk and
shortens the final request. Its receive routine uses a ten-increment
software-timer limit and requests a 1 ms sleep during idle polls. Steps
10, 13, 15 and 16 request four 200 ms sleeps during the primary bootstrap.
**Unknown.** Wall time per software timer increment and the application's
memory access, copy, checksum or wait-state cost.
[Exact session steps](alcatel-easy-eu-read-path-notes.md#exact-session-steps)

**Inferred.** A successful full exchange has `7 + (8,192 + 5) + 1 =
8,205` serial bytes. With 8N1, one start bit, eight data bits, and one
stop bit give `8,205 × 10 / 115,200 = 0.712 s` of serialization. With
8N2 at the same baud, `8,205 × 11 / 115,200 = 0.783 s`. These exclude
turnaround, scheduling, retries and device work. The four bootstrap
sleeps total `4 × 0.200 = 0.800 s` once per primary setup. The poll limit
is a timeout threshold for receipt. It contributes no fixed ten-tick
delay to every successful chunk.

**Inferred.** Serial transmission is the likely dominant known
per-chunk cost. For a core running at `f` MHz, device work would need
`0.712 × f × 10^6` cycles per chunk to equal the 8N1 wire time at
115,200 baud, or about `87 × f` cycles per payload byte. At an illustrative
10 MHz this is roughly 7.1 million cycles per chunk, or 870 cycles per
byte. This is a break-even calculation. **Unknown.** The actual core
rate and device-side instruction count, and whether device or host stalls
exceed that threshold on a handset.

See the [OT-715 compatibility check](../devices/alcatel-ot715/easy-eu-ot715-applicability.md#ot-715-compatibility) for the handset-specific application comparison.

## Optimization candidates

All savings are **Inferred** from the host sequence and the stated model.
They apply to a future compatible read session.

| Where it saves time | Candidate and estimated saving | Code implications |
| --- | --- | --- |
| Serial baud | If the handset and session already support 270,833 or 406,250 baud, the 8N1 line time for 8,205 bytes falls from 0.712 s to `82,050 / 270,833 ≈ 0.303 s` or `82,050 / 406,250 ≈ 0.202 s`. That saves **0.409 or 0.510 s per full chunk**. Both speeds appear in the utility UI. | Host selection only when the receiver already supports it. A new receiver rate would require application-side support. Actual support for this span is **Unknown**. [Speed choices](alcatel-easy-eu-read-path-notes.md#scope-and-inventory) |
| Fixed bootstrap sleeps | Replace a fixed wait only when session readiness is observable. If all four 200 ms delays could finish at 100 ms, `4 × (200 − 100) = 400 ms` saved per session. The four delays contain 800 ms total. | Host wait policy. The readiness conditions and physical settling time are **Unknown**. [Bootstrap steps](alcatel-easy-eu-read-path-notes.md#exact-session-steps) |
| Host polling | Wake on bytes available where the local transport supports it. With an ideal 1 ms polling period and uniform arrival phase, avoiding two scheduled poll waits saves `2 × 0.5 ms ≈ 1 ms` per chunk. | Host timing only. OS wake latency and actual poll counts are **Unknown**. |
| Chunk-size overhead | Prefer full 8,192-byte chunks where the range permits. Replacing two 4,096-byte exchanges with one 8,192-byte exchange eliminates 13 overhead bytes, or `13 × 10 / 115,200 ≈ 1.13 ms`, plus one request/reply turnaround. | Host chunk sizing at the observed limit. Larger chunks require receiver compatibility evidence and may require application changes. CPU cost per request is **Unknown**. |
| Redundant status reads | Reuse a queue-status result while it remains valid. Eliminating one duplicate check per chunk would save about 1 ms if that check takes 1 ms. Keep the read checksum and acknowledgement. | Host only. Duplicate-call count and driver-call latency are **Unknown**. |
