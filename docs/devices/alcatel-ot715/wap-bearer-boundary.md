# OT-715 WAP bearer boundary

**Confirmed.** Static inspection used the external 6 MiB image with SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The image contains `BF51G-1CALCN1` at `0x03AF0028`, the Openwave copyright
at `0x03ECF720`, browser version `5.0.3.1` at `0x03EC9F2C`, and its May 9,
2002 build string at `0x03EC9F34`.
Code addresses below are native Thumb addresses with the low bit omitted.
Raw offsets for the cited ROM data are its addresses minus `0x03A00000`.

**Confirmed.** V1 stopped at pre-flight before producing a browser checkpoint
or a speed baseline. V2 used static inspection and ran zero firmware sessions.
[V1 pre-flight](wap-transport-recon.md#pre-flight)

## V2.1 Calls and events

**Confirmed.** The OT-715 GPRS descriptor registers backend selector 0 at `0x03E620D6`.
Openwave matches it against the 40-byte backend rows beginning at
`0x03ED60C8` via `0x03EB5D86`. OT-756 entries below identify the comparable
roles in its own firmware. [OT-756 calls and events](../alcatel-ot756/bearer-adapter-design.md#t1-calls-and-events-at-the-bearer-boundary)

| Role | OT-756 | OT-715 evidence and ABI | Label |
| --- | --- | --- | --- |
| Enumerate and select | `0x03F12260`, R0 index | `0x03E62140` takes R0 optional count output and returns the capability table at `0x030BEBCC`. `0x03EB6044` takes R0 index and returns its eight-byte descriptor. | Confirmed |
| Status | `0x03E7BA88`, R0 index, R1 selector, returned status | `0x03EB6168 → 0x03E62164`, R0 index, R1 unused by the platform routine, R2 available word out, R3 ready word out. `0x03E841FA–0x03E8421C` consumes the two outputs separately. | Confirmed |
| Open | `0x03E7BC58`, R0 index, R1 selector, R2 port | `0x03EB6076 → 0x03E622F2`, R0 index, R1 local port. At `0x03E62316–0x03E62326` the data path records the index at `0x030BF170`, port at `0x030BF172`, sets the request byte at `0x030BEF7A`, and calls the lower service with R0 zero. | Confirmed |
| Close | `0x03E7BCDA`, R0 index, R1 selector, R2 zero | `0x03EB60A2 → 0x03E6232C`, R0 index. The browser wrapper supplies R1 port for the data row. The platform close uses R0 and clears `0x030BEF7A`. The class 1 branch returns at `0x03E62348`. | Confirmed |
| Send | `0x03E7BAEE`, R0 index, R1 selector, R2 local port, R3 peer, stack data and length | `0x03EB6148 → 0x03E621BC`, R0 index, R1 local port from the caller, R2 peer descriptor, R3 data pointer, `[SP]` length. The class 1 path uses the bound socket at `0x030BF17C`, ignores the passed port in the lower send, and loads peer IPv4 bytes at `+4` and port bytes at `+2`. Platform return is 0 on success or −1 on failure. The data-row wrapper at `0x03EB614C–0x03EB6154` frees the packet and returns 0. | Confirmed |
| Opened or bearer state change | `0x03E6C5BC`, R0 state, R1 platform slot | `0x03E69808 → 0x03E56B7A`, R0 halfword from incoming record `+0x10`. The success branch creates and binds a native socket at `0x03E56B92` and `0x03E56BAC`, then calls `0x03E56508` with R0 = 2. `0x03E56BDA → 0x03E5AAFC` queues browser event `(R0 = 0x11, R1 = 0)` on the immediate notification path. The browser handles `0x11` at `0x03E84BA8` and refreshes the status masks at `0x03E84CB8`. | Confirmed |
| Closed or data-bearer error | `0x03E6C5BC` for state change, `0x03EE9BBC` for link loss | `0x03E56A98(R0, R1)` is a data teardown path. It closes the native socket at `0x03E56AE2` when state is 2, can post `(0x11, 0)` at `0x03E56AF6`, and calls `0x03E56508` with R0 = 3 at `0x03E56B4C`. Open failure selects state 0 at `0x03E56DAA` and can signal `(0x0A, 0x1E03)` through `0x03E56DDC`. | Confirmed |
| Separate GPRS link-error callback | `0x03EE9BBC`, R0 index, R1 selector, R2 port | No counterpart found. `0x03E5AD02 → 0x03EB5EBC` dispatches backend `+0x14`, but its checked producer at `0x03E563A4` uses the SMS index from `0x030BF2D8`. The selector-0 row points at the `bx lr` stub `0x03EB5D30`. An independent GPRS error indication and its arguments remain open. | Unknown |
| Datagram ready | `0x03EE9BB4`, R0 index, R1 translated selector, R2 local port | `0x03E69828 → 0x03E5ACF6 → 0x03EB5E38`, R0 index from native record `+0x50`, R1 local port from `+0x52`. The first wrapper sign-extends R0 to 16 bits. The WDP handler prepares a packet and calls the pull entry below. | Confirmed |
| Pull datagram | `0x03E7BB6C`, R0 index, R1 selector, R2 port, R3 peer out, two stack arguments | `0x03EB5E72 → 0x03E6221E`, R0 index, R1 local port, R2 peer output, R3 destination, `[SP]` pointer to the 32-bit capacity/actual length. It fills a 29-byte peer descriptor with type 4, byte 1 zero, then the port and IPv4 address for the data case. Status is 0 on success. The WDP receive path uses the port and peer for matching at `0x03EB60E0`. | Confirmed |
| Local-address query | `0x03E7BD20` | `0x03EB603E → 0x03E624DA`, R0 index, R1 pointer to 29-byte output. It zeros the descriptor and returns with those bytes for classes 1 and 2. `0x03E86DE8–0x03E86E14` can add the local port from the browser context when building a header. | Confirmed |

## V2.2 Bearers and readiness

| Question | Finding | Label |
| --- | --- | --- |
| Which bearers register? | `0x03E62072–0x03E6213C` conditionally adds `GSM_GPRS` (class 1, backend 0) and `GSM_CSD` (class 2, backend 0), then adds `GSM_SMS` (class 8, backend 3). Names start at `0x03E62420`, `0x03E6242C`, `0x03E62434`. The first two use configuration bytes, so a fixed bearer index is insufficient evidence of class. | Confirmed |
| Which bearer should the fixture use? | Select class 1 by its descriptor. Classes 1 and 2 reach the same datagram provider at `0x03E621D8–0x03E6220C`. The browser's SMS check at `0x03E84250` accepts classes 4 and 8. | Inferred |
| What makes GPRS available and ready? | `0x03E6219E–0x03E621B2` reports available from `u32[0x030BEF74]`. It writes ready = 1 only with available = 1 and `u8[0x030BEFBD]` equal to 2 or 4. Actual send at `0x03E621E0–0x03E621E6` requires state 2. If availability changes, `0x03E56698–0x03E566B8` updates the word and requests browser event `0x11` or sets the deferred notification byte. | Confirmed |
| Which endpoints and context matter? | The data send reads the selected peer descriptor and bound socket. Openwave puts its WDP connection at browser object `+0x60` at `0x03E87BD8`. `0x03EB6050` reads its bearer and port, and `0x03EB60E0` matches inbound port and peer. Receiver placement must preserve the guest tuple while using the configured host loopback endpoint. | Inferred |
| What should qualify as leaving the transport wait? | Require a selected class 1 descriptor, a native WDP connection with a peer and local port, and readiness visible to the browser through `0x11` and the two status outputs. For a session, require the guest to reach the ConnectReply state-2 store at `0x03EBB440`. These follow from `0x03EB6050`, `0x03E841C8`, the send gate, and the WSP transition. | Inferred |
| What shows on the LCD? | `0x03E84B08–0x03E84B1A` queues browser event `(0x53, 2, 0)`. The stock reserved-URL attempt displayed `0%` and then a GPRS fallback prompt. With the GPRS-only fixture profile it displayed `0%` and then the offline error page. The successful-session clear transition is open. | Confirmed |

## V2.3 Adapter placement

| Layer | Finding | Label |
| --- | --- | --- |
| WDP service access point | Highest practical candidate. Use five platform entries for open, close, status, send and pull, and the two native event routes for packet-ready and bearer-state changes. Schedule delivery at an observed safe guest context. This leaves WTP/WSP encapsulation, peer matching and the original connection object in firmware. The basis is the dispatch at `0x03EB5DD4–0x03EB5E06` and notification at `0x03E84BA8`. | Inferred |
| UDP socket abstraction | The paired operations are `0x03E2E14A → 0x03E2979C` and `0x03E2E166 → 0x03E298F8`. Both wrappers convert the signed socket handle by `-(id+1)`. Send tests protocol `0x11` at `0x03E297BC`. The paired socket creation and bind calls are `0x03E56B92` and `0x03E56BAC`. | Confirmed |
| Raw IP ingress | No counterpart found for a raw IP injection seam in the traced WAP path. | Unknown |
| Modem command level | The lower path at `0x03E561DE` allocates a message, stores bytes `0x8C/0x02` at `+0x13/+0x14` and submits through `0x03E55E7C`. The native path also creates a data context before exposing socket readiness. The higher WDP boundary is a better fit for a single loopback conformance fixture. | Inferred |

## V2.4 WTP and WSP receiver profile

| Item | Finding | Label |
| --- | --- | --- |
| WSP version and WTP framing | `0x03EBB920–0x03EBB928` writes WSP Connect `01 10` (WSP 1.0). `0x03EBABAC–0x03EBABB0` calls the WTP Invoke path with class 2. `0x03EC1F7C–0x03EC1FA4` clears the WTP version bits to 0. | Confirmed |
| Base WSP capability offer | The selector-0 row at `0x03ED616C` supplies a 16-byte WSP block starting at `0x03ED61A8`. `0x03EB622A–0x03EB6240` selects and copies it, and `0x03EBA6D2–0x03EBA6E8` loads the defaults. The encoder at `0x03EBA9CC–0x03EBAA2E` proposes `0x80` Client SDU 8,000, `0x81` Server SDU 8,000, `0x82` option byte `0xB0`, `0x83` value 3 and `0x84` value 1. The base capability bytes are `03 80 BE 40 03 81 BE 40 02 82 B0 02 83 03 02 84 01`. | Confirmed |
| Extra and negotiated capabilities | Tags `0x85` and `0x86` are serialized only with non-null arguments at `0x03EBAA36–0x03EBAA4E` and `0x03EBBD52–0x03EBBD66`. ConnectReply parsing at `0x03EBB240` can replace sizing at `0x03EBB282` and `0x03EBB290`. The actual extra capabilities and negotiated sizes for the V4 fixture remain unknown. | Confirmed |
| Segment handling on the traced path | The type-2 connection installs WTP RX pointer `0x03EC1CBD` at `0x03EB6558–0x03EB655A`. Its dispatch at `0x03EC1C5A–0x03EC1CB6` handles types 1 through 4 and frees packets with other types, including Segmented Invoke and Segmented Result. The loop at `0x03EC1CEA–0x03EC1D54` extracts multiple complete PDUs from a single datagram. The traced Connect and method send calls at `0x03EBABB0` and `0x03EBAD8C` each pass one complete packet handle to `0x03EC14F2`. | Confirmed |
| Any other SAR path or profile? | No counterpart found for OT-756's forced-SAR setting, group size, or group refill sender in the traced OT-715 connection-oriented path. Device-wide SAR support and maxima for other paths remain unknown. | Unknown |
| Initial V3 receiver behavior | Use an unsegmented ConnectReply and a small unsegmented method Result that fit one datagram and the negotiated Client SDU budget. Leave grouped SAR outside the OT-715 fixture profile unless a new firmware observation establishes it. This follows from the type dispatch and the ROM SDU offer. | Inferred |

## V2.5 Host core and device glue

| Area | Finding or design | Label |
| --- | --- | --- |
| Reusable host I/O | `endpoint`, `_connect_udp`, `replay_events`, and the I/O parts of `WapUdp` already implement a literal-IP loopback guard, nonblocking datagram socket, exclusive JSONL trace, absolute-epoch replay and outbound comparison logging. These operate on host bytes. [OT-756 adapter source](../../../src/ot756/wap_udp.py) | Confirmed |
| Epoch boundary | OT-756 polls after advancing the positive device epoch in `_advance_epoch`. Guest delivery occurs later in `pump`, with an OT-756 WAP task and register check. [OT-756 machine source](../../../src/ot756/machine.py) | Confirmed |
| Smallest shared change | Extract the endpoint, socket, trace and replay routines into a `phoneemu` host transport that receives the epoch explicitly and returns ingress bytes or a receive error. Keep the model's call-site guard, guest route, pending callback and cleanup in its adapter. Reuse the host poll/replay convention after an OT-715 positive epoch and deliver only at a verified guest execution point. OT-756 can keep its current constructor, flags, cutoff semantics, and scheduler order while forwarding host I/O to the extracted code. | Inferred |
| OT-715 glue | Key selection on the verified image, bearer class and native caller. Translate the two status words and state notification, preserve each packet's guest peer and local port, bound the pull by the 32-bit capacity and write the original descriptor shape. Handle close by clearing that session's queued data. This follows from `0x03E62164`, `0x03E621BC`, `0x03E6221E`, `0x03E6232C`, and `0x03E5ACF6`. | Inferred |
| Runtime contract | The readiness preflight exercised both notification contexts and observed open, ready status and Connect-entry order for the fixture profile. Host enqueue and wake behavior and the native Connect round trip through the adapter remain open. [Readiness preflight](#readiness-preflight) | Confirmed |

### OT-756 regression for the extraction

**Confirmed.** Since V2 (`ff1d9d25`), V3 (`4cd74954`) changed the terminal
receiver, its profiles, fixtures, tests and runbook. The OT-756 adapter,
emulator runtime and replay driver have no changes in that range. V3 passed
28 host-side WAP tests and both CLI loopback modes. [V3 validation](wap-receiver-runbook.md#limits-and-validation)

**Inferred.** The flag-off replay is deferred until the shared host transport
extraction or a change that can affect OT-756 guest execution. V3's receiver
runs outside that flag-off path.

**Inferred plan for that change.** Run the existing Task T driver with
`OT756_FIRMWARE` set to the verified TH42V-3EALRU1 image. Use `handoff.ppst` and its sibling
profile as in the flag-off command in the ledger. Use a fresh output directory
and leave the adapter disabled. Require restore epoch 466,839, POST handoff
at 466,869, zero completed NOR operations, and stop at 467,381 under the
512 post-handoff epoch cap. Keep the 120-second wall cap and save the end
checkpoint and receipt. The regression passes only when both ledger hashes
match. [Flag-off command, hash procedure and resume command](../alcatel-ot756/speed-ledger.md#l3-task-u-flag-off-control)

| Expected digest | SHA-256 | Label |
| --- | --- | --- |
| Saved state excluding the manifest creation time | `c81ee8afc542eb651e266e52ee2e8f8d51911b71506adf53269c30959e49d104` | Confirmed |
| All 15 changed NOR sectors | `2e46b84e6cb76b8af42d7d96ef4131ead111e47048ea2a52bac514bea5fa544f` | Confirmed |

The flag-off comparison covers the disabled path. Repeat the host-side live
loopback, trace, replay, pull-bound and callback-order tests with the extracted
core to cover the enabled path. No extraction is part of V2.

## V2.6 V4 run plan

| Stage | Planned stop and checkpoint | Cost and cap | Label |
| --- | --- | --- | --- |
| Restore V1 browser idle | Restore the matching firmware, SIM, NOR and deterministic timing policy from the validated offline browser archive. | Confirmed measurement 1.026 s. Initial cap 4 s. | Inferred |
| Enter and confirm the URL | Open the native browser menu with Right, move Down three times, open EnterAddress and append `origin.test/` to the native `http://` prefix. Press OK to open actions and OK again to submit. Verify the LCD and retain the editor archive. | Confirmed measurement 5.974 s between restored LCD capture and Submit. Initial cap 18 s. | Inferred |
| Reach the connecting wait | Observe the wait event at `0x03E84B0E`, the WDP open and the `0%` paint. Use the pre-submit archive for a run that needs to observe the first open with the adapter enabled. | Confirmed measurements 0.235 s to the wait branch and 0.501 s to the first `0%` frame from Submit. Initial cap 2 s. | Inferred |
| Session round trip | Start from the browser-idle or pre-submit archive with the explicit loopback fixture. Require WTP Invoke with WSP Connect, receiver ConnectReply, native WSP state 2 and guest Ack. Checkpoint on milestone or cap. | Time to a real fixture round trip is Unknown. The synthetic readiness check reached only the Connect entry. Measure the exchange during W1. | Unknown |

**Inferred planning.** The first three caps round up three times the
measured OT-715 stage costs and give 24 s through the initial wait.
Apply the 4 h hard cap. Keep the W1 exchange measurement separate from
the stock wait. Record the cap, end checkpoint and resume command for each
V4 stage. [Measured preflight](#readiness-preflight) ·
[OT-715 speed ledger](../alcatel-ot756/speed-ledger.md#v4-readiness-preflight)

## V2b Evidence needed

The original verdict referred to V4 preconditions. V2 recorded the following
condition at `ff1d9d25`.

> A runnable V4 requires the missing V1 browser checkpoint and timing baseline, and a verified way to deliver OT-715 status and receive notifications on the correct guest context.

The table records the seven original **Unknown** rows and the separate timing
blocker as assessed in V2b. **Inferred planning only.** Static allowances below assume one ROM
image, the existing disassembly tooling and the addressed entry points in
V2. They require zero guest epochs. At the interim 13 epochs/s and 114 ms
per NOR operation, a 512-epoch window with no NOR work would take about
40 seconds of host time running the guest. This excludes the wait to reach
the observed event and restore, trace and save overhead. The actual V4
stage caps still depend on V1 measurements and the shared 4 h wall limit.

| Original row or blocker | Evidence that would settle it | Method | Expected cost |
| --- | --- | --- | --- |
| V2.1 Separate GPRS link-error callback | Resolve callers of `0x03E5AD02` and the selector-0 error slot, then follow the class-1 teardown and failed-open branches. An addressed GPRS producer and argument setup would establish a distinct callback. A complete dispatch audit can establish that the selected path uses the existing state/error events. | Static first. If an indirect producer remains unresolved, one bounded drop/close observation from an established session can confirm the exercised path. | Allow 30–60 min for the static audit. A later observation can share the session checkpoint and use a short window after the induced link loss. Time to reach that event is Unknown. |
| V2.2 What shows on the LCD? | Trace `(0x53, 2, 0)` from `0x03E84B0E` to the localized string and paint routine, then correlate the LCD entry and clear transition with native event IDs and WSP state. | Static for the resource and branch mapping. Bounded run for the actual displayed text and clear event on the chosen language and profile. | Allow 30–60 min for the event and resource lookup. Capture frames in the browser-to-wait and session windows. Time to the first wait paint is Unknown. |
| V2.3 Raw IP ingress | Identify an addressed IP-frame entry, its buffer contract and dispatch to the same UDP socket path, or close the reachable ingress call graph for this path. | Static. A separate raw-IP run is outside the WDP fixture plan. | Allow 1–2 h below the paired UDP wrappers and their input dispatch. Zero added guest time for V4. |
| V2.4 Any other SAR path or profile? | Enumerate alternate bearer/profile routes and their WTP dispatch tables. Look for segment types 5/6, group or sequence state, and a reassembly path. A positive live witness would be a segmented message and matching reassembled bytes on an identified alternate path. | Static first. A bounded alternate-profile run is relevant only if the ROM audit finds a candidate. | Allow 1–2 h for the profile and dispatch inventory. Alternate-profile runtime and maximum sizes are Unknown. Zero added guest time for the initial unsegmented fixture. |
| V2.5 Runtime contract still needed and guest-context blocker | Trace the producer, queue/drain and pull call chain. On the selected profile, record current TCB, task entry, SP and processor mode at the indication, queue drain, status query and pull, plus open-to-ready ordering. Require the indicated receiver to pull once with the matching port and peer. The WSP round trip is the last row below. | Static for native call paths and task candidates. Bounded checkpoint diagnostic for confirmation of the virtual callback context and event order. | Allow 1–2 h for the two producer-to-consumer traces. The diagnostic can stop after both callbacks or a cap and preserve its checkpoint for V4. About 40 seconds for a 512-epoch post-event window by the planning rate. Time to the events is Unknown. |
| V2.6 Restore V1 browser idle and checkpoint blocker | A V1 browser-idle archive with firmware hash, SIM/NVRAM and timing policy, the matching LCD frame and a successful restore with a recorded resume command. | Bounded V1 boot-to-browser run and a restore check, after the V1 pre-flight is resolved. Archive metadata can be checked offline. | One boot-to-browser capture and one verification restore. Earlier OT-715 sparse-backend trials measured 41–49 s to Home under two separate host conditions. Browser navigation, save and restore costs for V1 are Unknown. [Earlier Home measurements](ot715-boot-measurement.md) |
| V1 timing baseline blocker | A V1 receipt with cold boot to Home, Home to browser idle, elapsed seconds, epoch delta, and completed NOR operations. Record NOR wall cost for an attributable window if operations occur. | Measure during the bounded V1 run that produces the checkpoint. | Same boot-to-browser run as above. Time and epoch counts for V1 are Unknown. Use measured stages to set the V4 caps. |
| V2.6 Session round trip | From the matching wait checkpoint, correlate native Invoke/Connect, receiver ConnectReply and guest ACK. Record offered and accepted capabilities and the state-2 store at `0x03EBB440`. | Bounded run through the loopback fixture once the readiness blockers are settled. | One restored Connect exchange. A short post-event trace can also satisfy the context check. Time to first Connect and the complete exchange is Unknown. |

### Guest context for receive and status

**Confirmed in ROM.** The V2.1 **Datagram ready** and **Pull datagram** rows
are one synchronous path. The message dispatcher at `0x03E6A8D8` calls
`0x03E697B8`, which reaches `0x03E69828` for ready data. The original call
through `0x03E5ACF6` reaches the pull at `0x03EB5E72` on that call stack.
The V2.1 **Opened or bearer state change**, **Closed or data-bearer error**
and **Status** rows use a different notification path. `0x03E5AB26` enters
the browser queue through `0x03E7A9AC`. Its drain at `0x03E7AA46` dispatches
through `0x03E7AB3C` to `0x03E84B9C`, where event `0x11` leads to the
status refresh at `0x03E84CB8`. The dispatcher can also reach a queue drain
through `0x03E6A908 → 0x03E5AB40`. V2.2's availability row identifies
when the producer signals a status change.

**Inferred.** The native producer and consumer contexts can be determined
statically by following those dispatchers back to registered task entries
and their wait loops. The earlier direct-typing observation of WAP task
`0x17A0` concerns browser layout. For V2.3's proposed scheduling point and
V2.5's runtime contract, validate the actual task, stack, and scheduling
boundary in the target checkpoint. Compare both receive and status paths
because the receive is a direct call and status can pass through a queued
event. [Earlier native WAP task observation](ot715-direct-typing.md#reproduction-and-validation)

### Receiver values for the initial OT-715 fixture

| Value | Setting and basis | Label |
| --- | --- | --- |
| WSP version | `1.0` from the `01 10` Connect in ROM at `0x03EBB920–0x03EBB928`. | Confirmed |
| ROM SDU offer | Client 8,000 bytes and Server 8,000 bytes from `0x03ED61A8`. | Confirmed |
| Receiver SDU limits | V3 defaults to an 8,000-byte Server SDU limit and a 1,200-byte Client SDU limit. The receiver uses the smaller value when the peer proposes less. Actual guest-negotiated values remain open for V4. | Confirmed |
| SAR | Off for the initial fixture because the traced WTP receive dispatch discards segmented types. The V3 OT-715 profile implements this choice with local group size 1. | Inferred |
| Maximum method reply per datagram | At most 1,200 bytes of WSP, including its headers, or the lower negotiated Client SDU. The three-byte WTP Result header gives a maximum UDP payload of 1,203 bytes at the V3 default. This is the receiver's limit. | Confirmed |

[V3 OT-715 profile](../../../profiles/ot715.json) · [Receiver sizing and framing](../../../scripts/wap_reference_receiver.py)

## Validation

**Confirmed.** The static audit checked the external ROM hash, addressed
identity strings, WSP configuration bytes and 15 Thumb call edges. The
existing OT-756 adapter and receiver suites passed all 16 host-side tests.
Offline digest recomputation matched the ledger for both retained OT-756
archives, Task T and the repeated flag-off control. The proposed bounded
OT-756 regression and the optional OT-715 emulator run were skipped.

**Confirmed.** V2b checked the V3 source and profile, the changes since V2,
and the notification call sites against the external ROM. V2b ran zero
emulator sessions.

## Readiness preflight

**Confirmed.** The paced menu run restored the V1b Home archive and
observed the Internet carousel, the native address editor, bearer open
and connecting wait for `http://origin.test/`. With the original profile,
the LCD then read `GPRS暂时无效。是否切换到WAP/GSM?` (GPRS temporarily
unavailable. Switch to WAP/GSM?). The later loopback-profile run used
native settings to set homepage `http://origin.test/`, gateway address
`127.0.0.1` and channel GPRS. Activation led to a settled foreground
browser page reading `GPRS暂时无效`. Right opened the browser's own
menu, and a separate restore reproduced that LCD frame and reached the
browser toolkit address editor. The receiver port 9201 is the V3
fixture setting. [Checkpoints and timing](../alcatel-ot756/speed-ledger.md#v4-readiness-preflight)

| Blocker | Evidence | Label |
| --- | --- | --- |
| Browser checkpoint | The verified offline browser archive is `browser-idle.ppst` at quantum 153,120. The independent continuation used the foreground browser menu and saved a native editor checkpoint with the exact reserved URL. | Confirmed |
| Stage sizing | The restore, input and Submit-to-wait measurements are in V2.6. The wait probe captured the native `0%` screen, and the stock continuation returned to the unavailable page. | Confirmed |
| Status and ready ordering | On the stock queued `0x11` event the worker drained at `0x03E7AA46 → 0x03E7AB3C` and queried GPRS index 0 at `0x03E62164`. In the disposable ready probe, native open came at quantum 156,488, status refresh at 156,650 and the Connect entry at 156,679. The fixture changed the two native output words from `[1, 0]` to `[1, 1]` at `0x03EB616C`, then stopped at `0x03E87152` before executing that instruction. The task was TCB `0x17A0`, with status SP `0x0307BE90` and Connect-entry SP `0x0307BE30`. | Confirmed |
| Receive context and tuple | In a separate disposable probe, a real queued record at `0x03E6A8D8` was dispatched once as synthetic notification `0x43C9`. Native code passed index 0 and local port 8502 to `0x03E5ACF6` and the original pull at `0x03E6221E`, all at quantum 156,512. The fixture supplied three fixed bytes and source `127.0.0.1:9201` at the lower receive call. The original pull returned those bytes and peer descriptor at `0x03EB5E76` within its 8,036-byte capacity. The dispatch and pull ran on TCB `0x17A0`, with SPs `0x0307BF28` and `0x0307BEC8` in Thumb supervisor mode. | Confirmed |

**Confirmed in ROM.** `0x03E697BE–0x03E697D8` maps message `0x43C9`
to `0x03E6980E`. The original state gate at `0x03E69810–0x03E6981E`
allowed the fixture on the observed state 4. The worker entry for TCB
`0x17A0` was `0x03E6A993`, with a 7,000-byte stack starting at
`0x0307A418`. The status and receive calls used that stack.

**Inferred.** Use the native WAP worker dispatch for the receive indication
and the original status queue for readiness. Keep their two paths distinct
in the WDP glue. The context probe observed native peer-descriptor assembly
at pull. An established connection's peer match, the host queue and wake
behavior, and the ConnectReply round trip are V4 observations. The two
reversible probes used isolated checkpoints and no host sockets.

**Confirmed.** This follow-up changed documentation only. The OT-756
flag-off replay remains due with the adapter change. The V4 receiver,
adapter and delivery stages were outside preflight.

## Verdict

Boundary feasibility: PASS (Inferred. Seven stack-facing contacts plus one guest scheduling point, within the roughly dozen-contact limit and above the modem.)

V4 readiness: READY (Confirmed browser-idle restore, measured restore-to-wait stages, and observed guest contexts for status and receive. The next transport run is W1.)
