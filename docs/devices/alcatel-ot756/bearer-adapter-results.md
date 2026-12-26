# OT-756 Task U loopback delivery check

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
queued data through `0x03EE9BB4` when the guest next enters `0x03E6E424`
in the sending task. The paired RX pull checks the guest buffer capacity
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

**Not delivered.** U1 exchanged WTP datagrams with the Task S receiver.
The guest never established its WSP session during the 60-minute run.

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
| Whether the corrected indication completes the round trip, and whether any later gates remain. | Unknown | The native connection lookup return was outside the U1 probe set. The corrected register order and offline replay passed fixture tests. The campaign stopped at the failed U1 and the corrected receive path has no firmware run. |

## Validation

- **Confirmed.** The adapter and Task S receiver suites passed all 11
  tests. The adapter tests cover loopback selection, live trace and
  offline replay by epoch, the receive buffer bound, the ready indication
  argument order and rejection of out-of-order traces.
- **Confirmed.** The source launcher exposes the opt-in options in OT-756
  help. The stock flag-off run and its state comparison are recorded in
  the ledger. [Flag-off state comparison](speed-ledger.md#l3-task-u-flag-off-control)
- **Unknown.** Physical bearer delivery and a successful firmware run
  with the corrected adapter are outside the recorded result.
