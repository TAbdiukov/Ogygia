# OT-756 Task U loopback delivery check

**Confirmed in the live-origin check.** Openwave rendered a WML deck
fetched from a separate HTTP origin through the loopback gateway.
[Live WML browsing](#live-wml-browsing)

**Confirmed.** U1, U2 and U3 passed on loopback. The terminal receiver
saved the exact multipart entities and files for F0 and the factory JAR.
Openwave displayed both replies.
[U2 follow-up](#u2-post-connect-follow-up) · [U3 delivery](#u3-full-jar-delivery)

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
queued data through `0x03EE9BB4` when the WAP task next enters `0x03E6E424`
or reaches its native mailbox receive at `0x03F21D30`. After a successful
send the receive hook allows up to 12 epochs for host polling before the
task enters an empty mailbox wait. Delivery after the task blocks without
another native wakeup remains **Unknown**.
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

This table records the earlier rerun. The follow-up below supersedes the U2 result.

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

**Confirmed.** The flag-off control matched the normalized Task T state
hash and NOR-sector hash over all 15 changed sectors. The 512-epoch cap
stopped the run with zero NOR operations.
[Control and hash method](speed-ledger.md#l3-task-u-rerun)

## U2 post-Connect follow-up

| Stage | Result | Label | Evidence | Resume command |
| --- | --- | --- | --- | --- |
| U2. Small POST | Delivered | Confirmed | WTP TID `0x03BD`, exact 828-byte multipart entity, exact 783-byte `F0.XHTML` part, and native paint of the fixed XHTML reply. | [Live rerun from F2/loaded.ppst](speed-ledger.md#rerun-u2-from-the-loaded-form) |
| U3. Full body | Delivered | Confirmed | Exact 109,046-byte entity and 108,981-byte factory JAR, 27 group ACKs, zero retries and native reply paint. | [Fresh U3 delivery and reproduction](#u3-full-jar-delivery) |

**Confirmed in the Windows smoke.** The runner restored the native
handoff checkpoint and paired receiver state, then completed the F0
upload with an exact entity, matching attachment and native reply paint.
[Native smoke evidence](speed-ledger.md#native-u2-smoke-and-checkpoint-restore)

**Confirmed.** Replay of the original F0 Submit reached the POST handoff
at `0x03F11044` at epoch 465,424 and queued the method at `0x03F42286` at
465,441. Proxy selection at `0x03F40884` returned `-1` at 465,442.
The branch at `0x03F40886` led to `0x03F4BB54` from `0x03F408B6`, clearing
the request before the first Connect. At 465,574, proxy selection returned
`0` and the profile check at `0x03F4088E` returned `1`. The native
ConnectReply handling proceeded with the earlier POST already cleared.

**Confirmed.** WSP state `2` at `0x0331AB80` and browser request handling
are separate. In the original run the receiver returned SDU capabilities
only. The ROM tests for page `0x10` at `0x03F4138E–0x03F41392`. The updated
receiver acknowledges the handset's exact `x-up-1` offer. The first reply
took the reconnect branch at `0x03F08D2A`. A follow-up with only the
receiver change recorded the second reply at the host socket, and the
adapter indicated and pulled only one reply. With the mailbox receive
hook at `0x03F21D30`, the guest pulled both replies and acknowledged the
second Connect. The connecting frame persisted when the original POST had
already been cleared.

**Inferred.** The browser's early proxy selection failure explains the
stale connecting view in U2. Once profile selection succeeded, the first
method still needed a fresh browser request. The driver now checks a
native GET through the initialized proxy, reloads F2, and enters the
file URI again before native Submit. The live run recorded the same early
selection failure on the first GET and success on the fresh GET and POST.
The reason the profile was initially unselectable in the restored form
state remains **Unknown**.

**Confirmed.** The successful run observed the handshake's two Connects,
the reopened session ID `2`, Server SDU Size 309,248, and Client SDU Size
1,200. It observed the native POST handoff at epoch 474,646, the outbound
927-byte Invoke at 474,678, and the native method Reply at `0x03F1549E`
at 474,683. The saved entity SHA-256 is
`1449b2a623f5958a0fad34756e5130b7f8e980c231ddc07e26b743ac0bb74a1a`.
The saved part SHA-256 is
`f954441891946b906926b02ba107b3e9c90070f706fc27d4c171b15744b145bd`.
Both match the separately saved staged entity and fixture. The guest
parsed the expected reply and painted `Upload received` and
`783 bytes. SHA-256 f9544418.` in `frame-07-browser-paint.png`.
[Run caps, hashes and checkpoints](speed-ledger.md#l3-u2-post-connect-follow-up)

## U3 SAR transaction expiry

**Confirmed.** Both initial U3 attempts reached 8,230 of 109,046 multipart
bytes. In the 12-hour attempt the receiver ACKed PSN 6 at 11:10:26.729
local time. PSN 7 arrived at 11:19:40.692, about 554 seconds later. The
receiver expired the unfinished transaction after 120 seconds and dropped
PSNs 7–9 for TID `0x03BD`. The browser remained in WSP state 2 and the
runner reached its inactivity stop.

**Confirmed.** The host trace recorded ACK 6 at epoch 476,498. The guest
did not pull it at `0x03E7BB6C` until epoch 504,789, when the WTP refill
at `0x03F60D80` took the offset `0x2026` (8,230). The guest sent PSN 7
at epoch 504,833, 44 epochs after that refill entry.

**Confirmed on the host.** The receiver now gives unfinished SAR
transactions a separate inactivity limit and retains their WSP session
while reassembly is active. The U3 runner uses its own configured
inactivity cap for that limit. Replaying the captured gap produced ACK
for PSN 9 and raised accepted entity bytes to 12,345. A synthetic
109,046-byte transfer with repeated 554-second gaps preserved the full
entity and part byte for byte. Completed transactions use a 120-second
idle lifetime.

**Confirmed in native L3.** A bounded rerun from the pre-POST checkpoint
received PSNs 7–9 and sent ACK 9 at epoch 504,845, then received PSNs
10–12 and sent ACK 12 at epoch 504,902. The receiver reached 16,460
entity bytes with five group ACKs and zero retries. A later checkpoint at
epoch 508,785 retained both the receiver's reassembly and the pending
ACK 12.
[Caps, checkpoint and resume command](speed-ledger.md#native-u3-receiver-timeout-validation)

**Unknown.** The native scheduler event that made the queued ACK
available to the guest after that interval.

## U3 full JAR delivery

**Confirmed in L3.** The fresh Windows run at `e4a17abb` used the retained
F2 form, typed `file:/UD/JAVA/A5173381.JAR`, and submitted the form after
the native GET check and F2 reload. Session 2 used a 309,248-byte Server
SDU and 1,200-byte Client SDU. Its native POST handoff at `0x03F11044`
occurred at epoch 476,344. The 109,141-byte WSP request carried the
109,046-byte WAP multipart entity on TID `0x03BD`. The trace contains
PSNs 0–80 in order, 27 group ACKs for PSNs 0, 3, …, 78, and zero POST
retries. PSN 80 ended the transaction. The full run took 9,139.523 seconds
with neither cap reached.

| Verified bytes | Length | SHA-256 |
| --- | ---: | --- |
| Multipart entity | 109,046 | `ac385de13eab744364596010eaf8b88410f5607b0aca8755102401a3fdfeda8f` |
| `A5173381.JAR` from field `f` | 108,981 | `b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa` |

**Confirmed.** The entity decoded from the trace matched the staged
entity byte for byte. The attachment matched the factory archive in the
verified firmware, and the receiver receipt reports the same hashes.
The guest reached its method Reply at `0x03F1549E` at epoch 843,514 and
ACKed the Result at 843,516. `frame-07-browser-paint.png` shows
`Upload received` and `108981 bytes. SHA-256 b0336b64.`.

**Confirmed.** The wire body is complete. The driver recorded 27 entries
at `0x03F60D80` and zero at the send-rejection probe `0x03F1B29A`.
The full native body-reader trace and installer hooks were disabled for
this run. Short native reads, installer hit counts, physical handset
delivery and WAP-to-HTTP multipart forwarding remain **Unknown**.
[Run, timings and checkpoints](speed-ledger.md#native-u3-full-jar-delivery) ·
[Handset setup](handset-file-upload.md)

## U4 installed JAR delivery

**Confirmed in L3.** From the post-reboot slot 3 save, Openwave loaded F2
after a native GET in WSP state 2. Both runs sent the 828-byte small POST
after resuming its guest/receiver pair and painted the matching reply.

The full case used the installed `MetalGear.JAR` from committed guest NOR.
With the stock Openwave heap, the original serializer failed to allocate
the 309,037-byte multipart entity. The run stopped before WSP handoff.
With the opt-in virtual 1 MiB arena at `0x04000000`, the native serializer
staged the full entity and the native sender delivered it to the loopback
receiver. The browser parsed the receiver's expected XHTML and painted it
at the end of the run. [Campaign objectives and commands](u4-runbook.md#mission-objectives-and-acceptance) ·
[Both run records](speed-ledger.md#u4-slot-3-native-runs)

| Verified bytes | Length | SHA-256 |
| --- | ---: | --- |
| Staged and received multipart entity | 309,037 | `6097b62043b01cfdc5e49df8a39027d90dd86649bad415e10b2221078c8ad36b` |
| Received JAR, matching the guest NOR archive and host comparison input | 308,970 | `8c1ee36f7b5b7f60b675c735ace915dae01f355740b2867a0096764fb624d974` |

The 309,132-byte WSP request used 227 segments on TID `0x209F`, with PSNs
0 through 226 in order, 76 unique group ACKs, and zero POST retransmissions.
The measured request left 116 bytes below the negotiated Server SDU of
309,248 bytes. Adapter totals for the full continuation were 235 outbound
and 80 inbound UDP datagrams, with zero adapter errors. The full stage ran
uninterrupted. The deliberate paired resume applies to the small POST.
Native body-reader and installer hooks were disabled for this run.

## Validation

- **Confirmed.** The U2 follow-up passed the five targeted pytest suites
  with 73 tests and 12 subtests. The new checks cover the exact Openwave
  header-page offer, the native callback return site, and the mailbox
  polling deadline. The live round trip used the verified OT-756 firmware.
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
| These earlier multipart attempts stopped before the POST sender. | Confirmed | They sent Connect and Ack with no POST body. The later work traced browser request initialization and completed both uploads. [U2 diagnosis](#u2-post-connect-follow-up) · [U3 delivery](#u3-full-jar-delivery) |

The window's **Internet** menu starts off and uses the same WDP adapter
with the default gateway at `127.0.0.1:9201`. It can also use a gateway
chosen at launch. [OT-756 Internet controls](README.md#internet)

## Live WML browsing

| Observation | Label | Evidence |
| --- | --- | --- |
| The WAP gateway fetched the actual content requested by the handset. | Confirmed | The native GET addressed a separate loopback HTTP origin. The origin handled `GET /start.wml` with status 200 and served a 1,823-byte deck. The WAP gateway returned those bytes in a 1,830-byte WTP Result at epoch 431,832. |
| Openwave rendered the downloaded WML. | Confirmed | A continuation from the post-reply checkpoint showed the title “WAP origin”, the distinct origin text and its “Next card” link. The first frame had shown the local F2 form. The follow-up allows the native receive and display work to complete. [Checkpoints and capture](speed-ledger.md#l3-live-wml-origin) |
| Browser compatibility on other sites and gateways varies. | Unknown | The firmware check used a controlled HTTP origin and one WML deck. The gateway supports HTTP(S) GET and redirects to configured origins. The supplied Kannel lab and native secure-site negotiation were outside the run. |
