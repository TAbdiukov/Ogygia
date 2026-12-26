# OT-756 bearer boundary for a loopback WAP receiver

TH42V-3EALRU1, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The target is the [Task S receiver](gateway-test-runbook.md) on
`127.0.0.1:9201`. **Confirmed** means a ROM instruction, decoded table, or
recorded L3 observation. **Inferred** means a design or conclusion from
those facts. **Unknown** means the boundary still needs evidence. Addresses
are native unless marked as raw image offsets. Thumb entry addresses omit
the low bit except for literal function pointers.

## T1. Calls and events at the bearer boundary

**Confirmed.** The queued handoff is `0x03EF0CD2 → 0x03F11044` with R0
request handle, R1 method, R2 URL handle, R3 headers handle, and `[SP]` the
explicit body handle. F2's explicit body allocation has length zero. The
WSP session path at `0x03F42792 → 0x03F159D0 → 0x03F15400 → 0x03F1B1E0`
uses the retained request to read the separate staged entity. For the
flat WTP send, `0x03F1B440` calls `0x03F1B548 → 0x03F104F4` with R0 the
WTP context and R1 the packet handle. The group sender also calls
`0x03F1B548` at `0x03F61858`. `0x03F104F4` dispatches through context
`+0x10` and `0x03F1B54E` checks the result against `0xABED`. The platform
send's success return is zero. Keep the firmware's existing translation
and timer logic above that platform call.
[Handoff and sender analysis](openwave-file-input.md#transport-headers-and-attachable-set)

**Confirmed.** Native bearer slots are 16 bytes in the runtime registry
at `0x03399620`. The halfword at slot `+2` selects a backend row with
stride `0x28` at `0x03FBF7C4`. `0x03F122B8` matches the selector byte at
capability record `+5`. The GPRS slot points to backend row 0. The
following names describe the functions established by their callers.

| Operation | Label | Entry, arguments and result |
| --- | --- | --- |
| Select and query bearer | Confirmed | `0x03F12260` takes R0 index and returns the descriptor whose byte `+4` is class. `0x03F4B1BC` calls `0x03E7BA88` with R0 bearer index and R1 profile selector. `0x03F4B1C0` stores the returned status in the profile candidate's third byte. |
| Acquire bearer | Confirmed | `0x03F41938 → 0x03F12414`, R0 native connection record. `0x03F12414` increments the global byte at `0x03399614`. On the first reference the call at `0x03F12454` enters `0x03E7BC58` with R0 bearer index, R1 selector from connection `+0x36` and R2 local port from `+0x34` for the data backend. `0x03E7BCB8–0x03E7BCD4` records the selected slot and can call `0x03E6B2CC` with R0 platform context index to activate it. Completion is asynchronous. |
| Release bearer | Confirmed | `0x03F418E0 → 0x03F123C0`, R0 native connection record. `0x03F123C0` decrements the reference byte and at zero calls `0x03E7BCDA` with R0 index, R1 selector, R2 zero. The class 1 path calls `0x03E6C5BC` with R0 zero and R1 platform slot. Class 2 also calls `0x03E6CB42` on its release path. |
| Send datagram | Confirmed | `0x03EF3E38` takes R0 native connection record and R1 packet handle. At `0x03F12384`, R0 is the bearer slot, R1 the local port, R2 the peer descriptor at connection `+0x38`, R3 the packet handle, and `[SP]` the selector from `+0x36`. Backend row 0 `+0x10` gives `0x03F11754`. Its platform call `0x03F1177A → 0x03E7BAEE` takes R0 index, R1 selector, R2 local port argument, R3 peer descriptor, `[SP]` data pointer, `[SP+4]` length. The class 1/2 path uses the socket datagram send at `0x03D3F698` and returns zero on the success branch. At `0x03F123A4`, backend `-2` maps to `0xABED`, otherwise the wrapper returns `0xFFFF`. |
| Datagram-ready indication | Confirmed | The platform event path checks message `0x5506` at `0x03E82D56` and calls `0x03E6E5F4` at `0x03E82D7C` with R0 bearer index, R1 local port loaded via the socket-to-context mapping, and R2 context index. At `0x03E6E64A–0x03E6E650`, the data branch calls `0x03EE9BB4 → 0x03ED5274` with R0 index, R1 translated profile selector returned by `0x03E805B4`, and R2 local port saved in R7. |
| Pull received datagram | Confirmed | `0x03ED52B4 → 0x03E7BB6C` passes R0 index, R1 selector, R2 port, R3 peer descriptor output, `[SP]` guest data destination and `[SP+4]` pointer to the length/capacity word. On a successful nonempty read, `0x03ED52E8–0x03ED52EE → 0x03F12464` passes R0 bearer slot, R1 local port, R2 source descriptor, R3 guest packet handle and `[SP]` selector, preserving the argument roles through row 0 `+0x0C` and `0x03F11720 → 0x03EF3E58`. The latter calls `0x03F10404 → 0x03F12344` to match the connection by port, peer and selector before invoking its native receive callback at `0x03EF3EA0`. |
| Opened/state change and closed | Confirmed | `0x03E6C5BC` takes R0 requested platform state and R1 platform slot. It writes the state byte at `0x032FBF12 + slot` and posts a guest message via `0x03F21FEC`. Its words at `+0x10/+0x14/+0x18` are `3/9/slot`, with actual platform state, requested state and a flag at `+0x1C..+0x1E`. The close route passes state zero. The WAP selector consumes ready status 3 from `0x03E7BA88` and performs the native context updates described below. |
| Error or link-loss indication | Confirmed | `0x03E6E666` takes R0 bearer index, R1 local port and R2 context index. `0x03E6E6BA–0x03E6E6C0` passes R0 index, R1 translated selector and R2 local port to `0x03EE9BBC → 0x03ED52F8`. The latter selects the backend `+0x14` callback with R0 bearer slot. Row 0 is `0x03F11794 → 0x03EF3EA8`, which invokes the active connections' indication callback. A separate initial send limit rejection issues WTP event `0xA0` at `0x03F1B2A8`. |
| Full asynchronous open/error sequencing | Unknown | The success-side platform message order and any additional socket-close or send-completion notification needed by a working F2 session were unobserved. `0x03E7BC58`, `0x03E6C5BC` and `0x03ED52F8` are the observation points for those contracts. |

## T2. Bearer classes and the connecting wait

| Class or gate | Label | Evidence |
| --- | --- | --- |
| Class 1, GSM-GPRS | Confirmed | The registered table at `0x033CBC4C` has an eight-byte row at index 0. Its name pointer is `0x03F7BA44` (`GSM-GPRS`), class 1 and backend selector 0. `0x03E7BA62` reports three registered descriptors. In Q3 and the Task T replay, `0x03F12260` took index 0 and returned `0x033CBC4C`. |
| Class 2, GSM-CSD | Confirmed | Index 1 at `0x033CBC54` points to `0x03F7BA4D` (`GSM-CSD`), class 2 and backend selector 0. Both data classes enter the socket path at `0x03E7BB26` for send and `0x03E7BC0E` for receive. |
| Classes 4 and 8, SMS eligibility | Confirmed | `0x03F1F08E–0x03F1F098` accepts only 4 and 8 for the separate `browser:bearer.sms.wspcl` check. Index 2 at `0x033CBC5C` points to `0x03F7BA55` (`GSM-SMS`), class 8 and backend selector 3. Class 4 has no matching row in this three-entry registry. Its selectable configuration in this image is **Unknown**. |
| Class for the loopback fixture | Inferred | Use class 1. The native index 0 maps to GSM-GPRS, it already enters the datagram provider, and the F2 selector at `0x03F407E8` excludes it from the SMS-only path. |
| Ready status | Confirmed | `0x03E7BA88 → 0x03E80592 → 0x03E7AAD2` maps the selected profile to a platform context. For class 1, `0x03E7BAD2–0x03E7BAE4` returns 3 when `u32[0x032FBF08 + 4*slot] == 1` and `u8[0x032FBF4F + slot] == 2`. The first condition alone gives 2. The default for a data candidate without those prerequisites is 1. `0x03F41F0C` prefers status 3, and `0x03F41F4E–0x03F41F58` has a fallback for 2, 3 or 4. Selection alone can therefore precede readiness. |
| Address and native connection context | Confirmed | `0x03F41974` reads the bearer/address construction via `0x03EEAB50`. It checks the result, nonzero port at `0x03F419A0`, and matching provider selector at `0x03F419B6`. `0x03F419DA → 0x03F54BF8` creates or replaces the context, and `0x03F419F2` stores 1 at the browser session's `+8`. `0x03F544F2–0x03F5451E` verifies that the connection's bearer and nonzero port match the selection and rebuilds the context when needed. `0x03F42A40 → 0x03F41F94 → 0x03F42030` is a subsequent session-start route. |
| Transport send latch | Confirmed | WTP `+0x19A` is the latch tested at `0x03F1B294`. In the saved disconnected F2 state it was already 1 (`0x0331AD66`). The WSP state word at `0x0331AB80` and platform socket handles at `0x032FC0A8` were zero. The latch alone gives no bearer readiness. |

**Confirmed in the retained observation and the Task T replay.** The
earlier LCD showed “Идет соединение GPRS...”. In Task T, task `0x1CBC`
entered the POST handoff at epoch 466,869. At 467,020, `0x03F4B1BC` called
the status callback for `(index 0, selector 0)` and `(index 1, selector 1)`.
The post-run snapshot's three-byte candidate records at
`0x033294CC` are `00 00 02` and `01 01 01`. The GPRS status reached 2 and
the CSD status was 1. The open wrapper, socket handles, WSP Connect and
send/receive sites remained unobserved. The hypothesis that the stock
POST would reach `0x03E7BC58` within this window was not met.
[Task T run ledger](speed-ledger.md#l3-task-t-bearer-boundary)

**Inferred.** The useful end of the connecting wait is a selected,
usable bearer with a peer/local endpoint and a current native context,
followed by an observed WSP Connect/ConnectReply for the session case.
The successful LCD transition and its exact callback are **Unknown**.
The same connecting string also appeared after F7's local error, so the
screen alone does not establish a network milestone.
[F7 display evidence](openwave-forms-l3.md#error-payload-and-browser-display)

## T3. Candidate adapter layers

| Layer | Label | Fit for the loopback test |
| --- | --- | --- |
| WDP service boundary in the Openwave platform integration | Inferred | Highest practical layer. Intercept the class 1 operations at `0x03E7BC58`, `0x03E7BCDA`, `0x03E7BA88`, `0x03E7BD20`, `0x03E7BAEE` and `0x03E7BB6C`. Keep the native data-ready indication at `0x03EE9BB4` and the native failure indication at `0x03EE9BBC` as injection candidates. These eight contact points cover lifecycle, readiness, address, send, pull and two notifications. The original WTP/WSP logic and multipart body reader remain responsible for the wire bytes. |
| Underlying UDP socket abstraction | Confirmed seam, inferred cost | `0x03E7BB58 → 0x03D3F698 → 0x03D3897C` is a send operation on a socket ID. `0x03D3899C` checks protocol `0x11` for this path. `0x03E7BC24 → 0x03D3F6B4 → 0x03D38AD2` is the paired receive operation. Their wrappers convert the stored 16-bit socket ID by the `-(id+1)` convention and enter the common network return wrapper `0x03D3EE0E`. Adapting here preserves more platform code and additionally requires native socket creation, readiness messages and context lifecycle. A raw guest IP injection seam is **Unknown**. |
| Modem and packet-data command path | Inferred | Activation below the provider enters `0x03E6B2CC`, with a native lower-service call at `0x03E6B346 → 0x03DF5D42`. Reproducing that service would require packet context and modem/task behavior beyond the datagram test. The host's current AT/UART TCP endpoints serve serial channels. [OT-756 UART endpoints](uart.md) |

**Inferred.** Start with the WDP service boundary on one explicitly
virtual GSM-GPRS context. Use the selected guest address and port record
for native receive matching and map its peer to `127.0.0.1:9201` only
inside the fixture. Preserve the native connection registry and queue
updates. If the eight contacts are insufficient to publish a coherent
ready context and deliver a receive indication, stop and document the
missing contract before expanding downward.

## T4. Native HTTP-direct reachability

**Unknown for Openwave.** The `http:` F2 action still goes through the
WSP selector `0x03F4243C → 0x03F407E8` and the two WSP POST call sites
`0x03F42744` and `0x03F42792`. Neither the inspected selection path nor
the retained transport traces connects it to an HTTP-direct formatter.

**Confirmed.** Real native HTTP formatting code uses the strings from
`0x03B1DE50–0x03B1DE9B`. Data at `0x03FFC320` is copied to
`0x033CE95C` via the initialized-data scatter copy. The retained F2 RAM
contains those exact pointers. `0x03B13CC4–0x03B13CDA` selects `GET`,
`HEAD`, or `POST`. In the request builder at `0x03B13D3C`, the calls
at `0x03B13E3A/48/5C/6A` feed the method, separator, request target and
CRLF through `0x03B14B12`, which dispatches a buffer/length write through
the stream object's function table at `0x03B14B3C`. Raw lower image
offsets `0x7053C0` and `0x7053F0` contain native trampoline targets
`0x03B13C2D` and `0x03B13D3D` for this separate entry family.
[Initialized-data mapping](copied-data.md#binary-evidence-and-mappings)

**Inferred.** This HTTP code expects a stream-style interface. Its
reachability from a stock Openwave profile, its deployed TCP connection
path, and delivery of an F2 entity over that interface remain **Unknown**.
The formatter's existence gives no reason to add TCP to the WAP loopback
prototype. A direct profile choice and call into the stream opener and
request writer would change that decision.

## T5. Minimum behavior for the two transport milestones

| Milestone | Label | Required behavior and evidence |
| --- | --- | --- |
| Make one data context usable | Inferred | Report virtual status and address through the observed bearer callbacks. Keep the native reference count and connection matching fields coherent. Publish readiness in guest task order after the corresponding request, through the actual status/indication contract. Confirm the transition from selected to configured at `0x03F41974` and then a real Connect send through `0x03E7BAEE`. |
| Round-trip Connect | Inferred | Copy each outgoing WTP datagram into a host-owned buffer before returning success from `0x03E7BAEE`. Back in guest scheduler context, signal RX availability for the matching bearer, port and selector. At `0x03E7BB6C` fill the native receiver's buffer, source descriptor and returned length within its supplied capacity. Log the matched native receive and guest acknowledgment. The receiver must see the guest's Connect and the handset path should reach the negotiated Server SDU store at `0x03F13564`. |
| Keep guest data ownership | Confirmed | `0x03F10684–0x03F10690` reconstructs the packet data pointer at descriptor `+4`. `0x03F11766–0x03F11770` passes its `u16` used length (`+8`) and data pointer to the platform. `0x03F11782/88` releases the native buffer after the call. On receive, `0x03ED5294` allocates the guest packet and `0x03ED52BE` stores the returned used length before native dispatch. Preserve those allocations and releases. |
| Keep wire bytes and native fields distinct | Confirmed | Guest halfwords and words use ARM little-endian loads. At `0x03E7BB3A/44`, the platform copies the four address bytes from peer `+4` and two port bytes from `+2`, then loads the values for the socket call. `0x03E7BC32–0x03E7BC4A` builds the reciprocal IPv4 receive descriptor. WTP TID bytes are assembled high byte first at `0x03F5FDC0–0x03F5FDCC`. **Inferred.** Leave the WTP/WSP bytes opaque and let the host socket API construct UDP. Verify the native port/address representation with the first matching real loopback round trip. |
| Deliver the whole 109,046-byte entity | Inferred | Keep factory forced SAR and group size 3. The Task S default Server SDU 309,248 must cover the entity plus WSP request framing. The 1,450-byte default send buffer still requires segmentation for this entity. Preserve UDP datagram boundaries and feed group ACKs and Result in order through the native receive path, one delivery at a time. Keep native guest timer progress while polling the host socket without blocking the guest. Verify receiver entity SHA-256 `ac385de13eab744364596010eaf8b88410f5607b0aca8755102401a3fdfeda8f` and the 108,981-byte part SHA-256 `b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`. |
| Active values only a live run can establish | Unknown | The selected virtual endpoint's exact readiness notification order, the overhead return at `0x03F10474`, latch and SAR at the live send, ConnectReply cap, actual refill arm and full offsets at `0x03F60D80/0x03F15DB6/0x03F15E1A`, and whether the stock browser renders the receiver's XHTML reply. Q2 verified the body reader, and the passive Q3 and T windows left those transport outcomes unobserved. |

[Task P SDU and refill analysis](openwave-file-input.md#session-mode-and-size-limits) ·
[Task Q function and transport observations](openwave-file-input.md#function-level-body-read) ·
[Task S receiver limits](gateway-test-runbook.md#6-receiver-limits-and-validation)

## T6. Task U run plan and caps

**Confirmed.** The passive Task T replay restored Task Q `handoff.ppst`
at epoch 466,839. It reached the handoff at 466,869 and stopped at 467,381
with zero NOR operations. The 512-epoch cap stopped the run. Wall time was
8.497 seconds to the stop and 8.831 seconds through checkpoint save. This
was the only Task T replay. The ledger holds the artifact and resume
details. [Exact replay record](speed-ledger.md#l3-task-t-bearer-boundary)

**Inferred plan.** Keep stock NOR and `runtime-default` L3. Match the
external firmware and sibling profile before loading. Prefer an existing
Task Q `handoff.ppst`, which starts before the queued POST and avoids both
the file editor waits and cold WAP preparation. The multiplier below is
the requested ×3 planning allowance applied once. There is no measured
wall time for an adapted handshake or upload yet.

| Stage | Input and stop condition | Expected cost and wall cap |
| --- | --- | --- |
| Prepare or reuse the native F2 request | Reuse `handoff.ppst` and its receipt with the exact staged entity hash. If it is missing, restore the clean campaign's `F2/loaded.ppst`, confirm the factory URI, save `jar-path-confirmed.ppst`, then activate native Submit and save the new staged checkpoint. Use the current `verify-f2-jar --save-handoff` flow for the original pair of stages. | With the retained staged input, no editor work. The prior cold campaign preparation was about 66 minutes. The retained warm F2 estimate splits at about 370 s and 259 s, or about 1,110 s and 777 s with ×3. The current preparation helper caps each restore at 600 s. If the staged input is missing and those caps cannot be met, a Task U checkpoint-and-resume driver with caps of 1,200 s for edit and 900 s for staging is needed before retrying. |
| Bounded first adapter check | From the verified staged checkpoint, run to the matching POST entry and then at most 512 epochs. Trace the two status queries, context creation and first datagram request. Require a guest-supplied Connect before extending the run. | About 26 s using ×3 on the measured passive replay. Use a 120 s wall cap and the 512 post-handoff epoch cap. Save at the stopping point. |
| Session round trip | Start the Task S receiver on loopback and continue the same live adapter/receiver pair. Record Connect, ConnectReply, guest acknowledgment and the native negotiated size store. | **Unknown** expected cost. Use a 300 s wall cap from first Connect. Stop and save on success, cap or a missing callback. |
| Full POST and reply | In that session, capture the grouped POST, native refill offsets, reassembled entity hash, file-part hash and reply/ACK. If restarting from a guest save, restore from the pre-session staged checkpoint with a fresh receiver session. | **Unknown** expected cost. Use a 600 s wall cap after the negotiated handshake. Save the end checkpoint, receiver receipt and stopping reason even if the result is partial. |

Record the controlling cap, epoch and wall duration, closest confirmed
guest boundary, and exact resume command in the speed ledger for each
actual Task U run. A guest checkpoint preserves native state. Live host
UDP sessions need their matching live peer or a fresh session from the
staged checkpoint. [Existing F2 and Task Q commands](openwave-forms-l3.md#task-q-handoff-and-body-copy)

## Verdict

**GO for a gated Task U WDP prototype.** The traced platform interface has
separate datagram send and receive calls above the modem, and the proposed
single-bearer adapter has eight candidate contacts. The first acceptance
gate is a native ready context and a bidirectional WSP Connect transaction
on loopback. If that gate requires additional modem behavior or an unknown
callback before a valid datagram can travel both directions, stop Task U
at that boundary. The full POST remains a separate conformance check.
