# OT-756 Task U loopback delivery check

**Confirmed in the live-origin check.** Openwave rendered a WML deck
fetched from a separate HTTP origin through the loopback gateway.
[Live WML browsing](#live-wml-browsing)

**Task U rerun — Not delivered.** U1 passed on loopback. U2 stopped before
the native Submit action, and U3 remained unrun.
[Current stage results](#task-u-rerun)

## Adapter and evidence boundary

| Claim | Label | Evidence |
| --- | --- | --- |
| The adapter uses the Task T WDP interface for the factory GPRS candidate `(0, 0)` on firmware `TH42V-3EALRU1`. | Confirmed | Scoped hooks in `src/ot756/wap_udp.py` at `0x03E7BA88`, `0x03E7BC58`, `0x03E7BCDA`, `0x03E7BAEE` and `0x03E7BB6C`. The firmware loader validates the full image before any guest code executes. [Task T interface](bearer-adapter-design.md#t1-calls-and-events-at-the-bearer-boundary) |
| The receive indication takes R0 bearer index, R1 selector and R2 local port. | Confirmed | `0x03E6E64A–0x03E6E650` and `0x03E6E6BA–0x03E6E6C0` supply those registers. The stronger check of the call sites also corrects the order in the Task T table. |
| The flag-off control reproduces the Task T emulated state and NOR. | Confirmed | Both controls stopped at epoch 467,381 after 512 post-handoff epochs, with zero NOR operations. The saved guest state and NOR hashes match after excluding the archive creation timestamp. [Flag-off control and resume command](speed-ledger.md#l3-task-u-flag-off-control) |

The adapter is opt-in for headless OT-756 execution. Pass
`--wap-udp-adapter 127.0.0.1:9201` to the device launcher or checkpoint
driver. A literal non-loopback address requires `--allow-nonloopback`.
The socket contacts the configured host fixture. The native peer address
is retained for the guest's WDP matching. The Task S receiver is terminal,
saves received parts locally, and returns a built-in page. [Receiver and handset test](gateway-test-runbook.md)

The default trace is `wap-udp.jsonl` in the output directory.
`--wap-udp-trace` selects a different new file. The trace records inbound
and outbound lengths, payloads in hex and absolute epoch numbers. Host
ingress is sampled at positive epoch boundaries. The adapter presents
queued data through `0x03EE9BB4` when the WAP task next enters `0x03E6E424`.
The paired RX pull checks the guest buffer capacity
before copying bytes. This prototype uses synchronous virtual readiness
and open/close results. The profile property query at `0x03E7BD20` and
all native WTP, WSP and HTTP handling use original firmware code.

Pass `--wap-udp-replay <trace>` in place of `--wap-udp-adapter` to feed
inbound entries at their recorded epochs with no socket. Use the same
starting checkpoint and input sequence for a round-trip comparison.
Replay traces outbound datagrams again for comparison. An archive stores
guest state. The host socket, ingress queue and receiver session live
outside it.

## Staged delivery

**Original Task U outcome — Not delivered.** U1 exchanged WTP datagrams
with the Task S receiver. The guest never established its WSP session during
that 60-minute run. The follow-up below retains the original results and
records the later successful browser check.

| Stage | Result | Label | Evidence | Resume command |
| --- | --- | --- | --- | --- |
| U1. Handshake | Failed at the 60-minute wall cap | Confirmed | F2 staged the 828-byte entity from the 783-byte F0 file. The receiver logged Connect and sent ConnectReply. The guest pulled the reply, remained in WSP state `1` at `0x0331AB80`, and never reached `0x03F13564`. The final LCD said “Идет соединение GPRS...” | [Resume U1 observation or replay from the start checkpoint](speed-ledger.md#l3-task-u1-f0-handshake) |
| U2. Small POST | Unrun after U1 failed | Unknown | No receiver entity comparison or reply display was observed. The staged F0 entity SHA-256 was `1449b2a623f5958a0fad34756e5130b7f8e980c231ddc07e26b743ac0bb74a1a`. | Pending an established U1 session. |
| U3. Full body | Unrun after U1 failed | Unknown | The factory JAR upload, group acknowledgements, retransmissions and length checks remain unobserved. | Pending U2. |

**Confirmed.** The first datagram was a 1,179-byte WTP class 2 Invoke,
TID `0x03B9`, carrying the native WSP 1.0 Connect at epoch 465,674.
Its first four bytes were `0a03b912`. The receiver assigned session ID
`1` and proposed the values offered by the guest, Server SDU Size
309,248 and Client SDU Size 1,200. Its 16-byte Result was sampled at
epoch 465,675 as `1683b902010900048192f00003808930`. The guest received
one indication at `0x03ED5274` and made one pull at `0x03E7BB6C`, but
transmitted no acknowledgment. The negotiated limit on the guest is
**Unknown**. The state-2 store at `0x03F15652` follows successful
ConnectReply capability processing in the ROM.

| Finding | Label | Evidence |
| --- | --- | --- |
| The U1 build reversed the port and selector in the receive indication. | Confirmed | Open and send received selector `0` and local port `8502`. The U1 indication at `0x03ED5274` instead showed R1 `8502`, R2 `0`. At `0x03ED52E8–0x03ED52EE` the firmware takes its downstream port from the saved R2 and selector from the saved R1. The committed adapter uses R1 `0`, R2 `8502` for this case. |
| The reversal accounts for the observed stall before ConnectReply processing. | Inferred | The passed port becomes `0` and fails the native local-port comparison at `0x03F12350–0x03F12354` against the connection opened on `8502`. The receipt shows the pull and zero hits at the ConnectReply SDU store. |
| Whether the corrected indication completed the round trip in the original U1 run. | Unknown | The campaign stopped on that failure. The change initially passed fixture tests, and firmware validation came in the later follow-up. [Current browsing evidence](#gprs-browsing-follow-up) |

## Task U rerun

| Stage | Result | Label | Evidence | Resume command |
| --- | --- | --- | --- | --- |
| U1. Handshake | Passed | Confirmed | Native Connect, receiver ConnectReply, native Ack, and state `2` at `0x0331AB80`. The run stopped at epoch 466,146 in 21.573 s of the 60-minute wall cap. Network-free replay reached the same state and produced a byte-identical datagram trace. | [U1 and offline replay commands](speed-ledger.md#task-u-rerun-commands) |
| U2. Small POST | Failed at the 4,096-epoch form-return cap in 159.114 s of the 90-minute wall cap | Confirmed | A native GET established WSP before Submit. WSP reached state `2`, but the original F2 form did not return at the readiness check and the final LCD showed “Идет соединение GPRS...”. Zero hits at `0x03F42792` and `0x03F15400`, zero POST receipts and no browser reply. | [U2 reproduction and saved-state continuation](speed-ledger.md#task-u-rerun-commands) |
| U3. Full body | Unrun after U2 stopped | Unknown | Delivery of the 109,046-byte entity and the 108,981-byte factory JAR part remains unobserved. Short-body or length-mismatch events, group ACKs and retransmissions for this submission are also unobserved. | Pending U2. |

**Confirmed.** U1 restored the retained F0 checkpoint after the path
`file:/UD/HTML/F0.XHTML` had been entered and its form staged. The expected
828-byte entity SHA-256 was
`1449b2a623f5958a0fad34756e5130b7f8e980c231ddc07e26b743ac0bb74a1a`.
The first datagram was a 1,179-byte WTP class 2 Invoke with TID `0x03B9`
and leading bytes `0a03b9120110` at epoch 465,673. The receiver's 16-byte
Result arrived at epoch 465,674. The WSP 1.0 ConnectReply returned session
ID `1`, Server SDU Size 309,248 and Client SDU Size 1,200. The
native Server SDU store at `0x03F13564` observed 309,248 at epoch 466,036.
The guest sent `1803b9` at epoch 466,038. The run stopped on the state-2
success condition. The recorded handshake carries no POST SAR traffic.
[Trace and checkpoints](speed-ledger.md#l3-task-u-rerun)

**Confirmed.** In U2 the native release at `0x03F418E0` and platform
close at `0x03E7BCDA` ran at epoch 450,028. The saved browser view
descriptor at `0x03392D10` changed from a seven-tag table at `0x032FE37C`
to a one-tag table at `0x032FE7A4`. The request count at `0x03392BA8`
and dispatch flag at `0x03396DAC` were both zero at the stopping
checkpoint. The checked driver saves the cap phase and document
identities in the receipt. The trial receipt used the generic
`execution error` label for that gate timeout. Earlier native F0 Submit
runs staged the expected entity before encountering the separate
post-Connect wait described below.
[Earlier F0 attempt](#gprs-browsing-follow-up)

**Unknown.** Which native event will clear the connecting view while
retaining the typed form, and whether a subsequent native Submit from
that state produces the expected entity and displayed reply. The
loopback receiver had no U2 entity to compare. The captured results
do not establish a receiver-side multipart or SAR limit.

**Confirmed.** The current flag-off control matched the normalized
Task T state hash and NOR-sector hash over all 15 changed sectors.
The 512-epoch cap stopped the run with zero NOR operations.
[Control and hash method](speed-ledger.md#l3-task-u-rerun)

## Validation

- **Confirmed.** The adapter and Task S receiver suites passed all 11
  tests. The adapter tests cover loopback selection, live trace and
  offline replay by epoch, the receive buffer bound, the ready indication
  argument order and rejection of out-of-order traces.
- **Confirmed.** The source launcher exposes the opt-in options in OT-756
  help. The stock flag-off run and its state comparison are recorded in
  the ledger. [Flag-off state comparison](speed-ledger.md#l3-task-u-flag-off-control)
- **Unknown.** A physical handset and its packet-data service were outside
  the recorded result.

## GPRS browsing follow-up

| Observation | Label | Evidence |
| --- | --- | --- |
| Correcting the selector and local-port order allows connection setup. | Confirmed | The live Task Q checkpoint run sent Connect and acknowledged ConnectReply. The firmware accepted Server SDU Size 309,248 at `0x03F13564` and reached state `2` at `0x0331AB80`. The offline F0 replay reached the same state. |
| The task that sends a request can differ from the task that handles its response. | Confirmed | The GET probe sent from GUI task `0x1BBC` at `0x03E7BAEE`. The incoming packet reached the host, then only task `0x1CBC` entered `0x03E6E424`. The sending-task guard left the packet queued. The corrected guard identifies the WAP task by its ROM entry `0x03E82DDD` in the native task stack descriptor and delivers in that task. The next GET probe acknowledged ConnectReply. |
| The first request can establish WSP while the browser issues no method. | Confirmed | The staged F0 run reached WSP state `2` and the browser's ConnectReply decision at `0x03F08CE0`. It released the bearer through `0x03F418E0 → 0x03E7BCDA` before `0x03F42792` was observed. The driver gives the first GET time to send and then queues one follow-up GET if the session is established and `0x03F15400` has not been reached. |
| A subsequent native GET operated over that session. | Confirmed | The live receiver logged `http://origin.test/upload` in session `1`, TID `0x03BA`. It returned a 291-byte WTP Result. The guest sent the Ack and reached `0x03F1549E`. The “Input probe” LCD frame still showed the original F2 form at the capture boundary. [Run artifacts and commands](speed-ledger.md#l3-gprs-browsing-follow-up) |
| Multipart delivery in the follow-up remains open. | Unknown | The live small and factory JAR attempts sent Connect and Ack. The receiver captured no POST body, and the instrumented staged runs did not reach the session POST sender. The reason the original requests did not issue a method has yet to be established. |

The window's **Internet** menu starts off and uses the same WDP adapter
with the default gateway at `127.0.0.1:9201`. It can also use a gateway
chosen at launch. [OT-756 Internet controls](README.md#internet)

## Live WML browsing

| Observation | Label | Evidence |
| --- | --- | --- |
| The WAP gateway fetched the actual content requested by the handset. | Confirmed | The native GET addressed a separate loopback HTTP origin. The origin handled `GET /start.wml` with status 200 and served a 1,823-byte deck. The WAP gateway returned those bytes in a 1,830-byte WTP Result at epoch 431,832. |
| Openwave rendered the downloaded WML. | Confirmed | A continuation from the post-reply checkpoint showed the title “WAP origin”, the distinct origin text and its “Next card” link. The first frame had shown the local F2 form. The follow-up allows the native receive and display work to complete. [Checkpoints and capture](speed-ledger.md#l3-live-wml-origin) |
| Browser compatibility on other sites and gateways varies. | Unknown | The firmware check used a controlled HTTP origin and one WML deck. The gateway supports HTTP(S) GET and redirects to configured origins. The supplied Kannel lab and native secure-site negotiation were outside the run. |
