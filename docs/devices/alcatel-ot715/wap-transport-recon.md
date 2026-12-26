# OT-715 WAP transport reconnaissance

## Pre-flight

**Confirmed.** V1 stopped at the pre-flight gate. All seven named OT-756
files were present at `e541b1b052d3a8ae6ea1c34c32da07d5ebbb3467`.
The original U1 handshake failed at the 60-minute wall cap. Later runs
established WSP and rendered WML from a loopback HTTP origin. The small
and full multipart POST checks remained open.

| Stage | Result | Label | Evidence |
| --- | --- | --- | --- |
| Deliverable inventory | All seven present | Confirmed | [Upload findings](../alcatel-ot756/openwave-upload-route-findings.md), [bearer design](../alcatel-ot756/bearer-adapter-design.md), [bearer results](../alcatel-ot756/bearer-adapter-results.md), [runbook](../alcatel-ot756/gateway-test-runbook.md), [speed ledger](../alcatel-ot756/speed-ledger.md), [receiver](../../../scripts/wap_reference_receiver.py), [receiver tests](../../../tests/test_wap_reference_receiver.py). |
| L3 form staging | Passed for XHTML and factory JAR | Confirmed | F2 staged an 828-byte XHTML entity and a 109,046-byte factory JAR entity in `e2898833` and `fc81a03a`. The evidence audit passed in `141197ff`. [Upload findings](../alcatel-ot756/openwave-upload-route-findings.md#3-evidence-table) |
| Q1–Q3 handoff, reader and passive observation | Passed within the recorded scope | Confirmed | Q1 observed the staged handle and length. Q2 copied the exact body through EOF with a harness call. Q3 observed the bearer lookup and zero hits at the POST senders. `93631d4a`, `129c42aa`. [Upload findings](../alcatel-ot756/openwave-upload-route-findings.md#3-evidence-table) |
| S reference receiver | Passed fixture validation | Confirmed | Six receiver tests passed. The synthetic 109,046-byte loopback entity matched byte for byte with 26 group acknowledgments. `e97e9a4f`. [Runbook validation](../alcatel-ot756/gateway-test-runbook.md#6-receiver-limits-and-validation) |
| T bearer design and passive replay | Design and replay checks passed. Native GPRS open was unobserved. | Confirmed | The replay stopped at the 512 post-handoff epoch cap after reaching the GPRS and CSD status callbacks. `292c24f9`. [Bearer design](../alcatel-ot756/bearer-adapter-design.md#t6-task-u-run-plan-and-caps) |
| U adapter fixture tests and flag-off control | Passed | Confirmed | All 11 adapter and receiver tests passed. The flag-off guest state and NOR matched Task T. `a7f7226f`, `b384223a`. [Flag-off control](../alcatel-ot756/speed-ledger.md#l3-task-u-flag-off-control) |
| U1 original F0 handshake | Failed at the 60-minute wall cap | Confirmed | The receiver sent ConnectReply and the guest pulled it. The receive indication reversed the selector and local port. WSP remained in state 1 and the guest sent no acknowledgment. `a7f7226f`. [Staged delivery](../alcatel-ot756/bearer-adapter-results.md#staged-delivery) |
| U2 small multipart POST | Unrun after U1. Delivery still open after later attempts. | Unknown | The follow-up received no F0 POST body to compare. `a7f7226f`, `b384223a`. [Follow-up results](../alcatel-ot756/bearer-adapter-results.md#gprs-browsing-follow-up) |
| U3 full multipart POST | Unrun after U1. Delivery still open after later attempts. | Unknown | The follow-up received no factory JAR POST body. The grouped send and receiver byte comparison for the guest entity remain open. `a7f7226f`, `b384223a`. [Follow-up results](../alcatel-ot756/bearer-adapter-results.md#gprs-browsing-follow-up) |
| Follow-up WSP session and GET | Passed | Confirmed | The corrected adapter established WSP in a live run and an offline replay. The live receiver returned the follow-up GET Result and the guest acknowledged it. `b384223a`. [Follow-up results](../alcatel-ot756/bearer-adapter-results.md#gprs-browsing-follow-up) |
| Live WML browsing | Passed | Confirmed | The native browser rendered the deck fetched from a separate loopback HTTP origin. `40f50766`. [Live WML evidence](../alcatel-ot756/speed-ledger.md#l3-live-wml-origin) |

## Header assumptions

**Confirmed.** The assumption that all prerequisite stages had passed was
wrong. The synthetic receiver comparison passed and the later browsing
checks passed. The original U1 failed, and U2 and U3 remain open.

## Open items

Parts A, B and C were skipped at pre-flight. There is no OT-715 run,
timing measurement, checkpoint, cap result or resume command for V1.

| OT-756 fact | OT-715 counterpart | Label |
| --- | --- | --- |
| The verified image is TH42V-3EALRU1 and includes Openwave `6.2.2.6.i.1.110`. | Firmware identity, SHA-256, browser build and user-agent. | Unknown |
| F2 stages a multipart entity using a file input and a local `file:` URI. | Markup and attribute tables, input types, accepted content types, file-input support and local URL reads. | Unknown |
| The traced factory proxy record supplies port 9201, forced WTP SAR and group size 3. | WAP/GPRS record layout and factory values, WDP/WTP/WSP layers, WSP version and capability proposal. | Unknown |
| The passive capture shows a native POST handoff and a GPRS connecting screen. | Request entry point, wait-state string, staged request and the result of navigating to `http://origin.test/`. | Unknown |
| The ledger contains capped checkpoint runs with timings and resume commands. | Cold boot to idle, idle to browser, epoch rate, NOR cost and checkpoint. | Unknown |
