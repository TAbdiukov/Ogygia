# OT-715 WAP transport reconnaissance

## Pre-flight

**Confirmed.** V1 stopped at the pre-flight gate. All seven named OT-756
files were present at `e541b1b052d3a8ae6ea1c34c32da07d5ebbb3467`.
The original U1 handshake failed at the 60-minute wall cap. Later runs
established WSP and rendered WML from a loopback HTTP origin. Subsequent
runs completed both multipart POST checks through the terminal receiver.

| Stage | Result | Label | Evidence |
| --- | --- | --- | --- |
| Deliverable inventory | All seven present | Confirmed | [Upload findings](../alcatel-ot756/openwave-upload-route-findings.md), [bearer design](../alcatel-ot756/bearer-adapter-design.md), [bearer results](../alcatel-ot756/bearer-adapter-results.md), [runbook](../alcatel-ot756/gateway-test-runbook.md), [speed ledger](../alcatel-ot756/speed-ledger.md), [receiver](../../../scripts/wap_reference_receiver.py), [receiver tests](../../../tests/test_wap_reference_receiver.py). |
| L3 form staging | Passed for XHTML and factory JAR | Confirmed | F2 staged an 828-byte XHTML entity and a 109,046-byte factory JAR entity in `e2898833` and `fc81a03a`. The evidence audit passed in `141197ff`. [Upload findings](../alcatel-ot756/openwave-upload-route-findings.md#3-evidence-table) |
| Q1–Q3 handoff, reader and passive observation | Passed within the recorded scope | Confirmed | Q1 observed the staged handle and length. Q2 copied the exact body through EOF with a harness call. Q3 observed the bearer lookup and zero hits at the POST senders. `93631d4a`, `129c42aa`. [Upload findings](../alcatel-ot756/openwave-upload-route-findings.md#3-evidence-table) |
| S reference receiver | Passed fixture validation | Confirmed | Six receiver tests passed. The synthetic 109,046-byte loopback entity matched byte for byte with 26 group acknowledgments. `e97e9a4f`. [Runbook validation](../alcatel-ot756/gateway-test-runbook.md#6-receiver-limits-and-validation) |
| T bearer design and passive replay | Design and replay checks passed. Native GPRS open was unobserved. | Confirmed | The replay stopped at the 512 post-handoff epoch cap after reaching the GPRS and CSD status callbacks. `292c24f9`. [Bearer design](../alcatel-ot756/bearer-adapter-design.md#t6-task-u-run-plan-and-caps) |
| U adapter fixture tests and flag-off control | Passed | Confirmed | All 11 adapter and receiver tests passed. The flag-off guest state and NOR matched Task T. `a7f7226f`, `b384223a`. [Flag-off control](../alcatel-ot756/speed-ledger.md#l3-task-u-flag-off-control) |
| U1 original F0 handshake | Failed at the 60-minute wall cap | Confirmed | The receiver sent ConnectReply and the guest pulled it. The receive indication reversed the selector and local port. WSP remained in state 1 and the guest sent no acknowledgment. `a7f7226f`. [Staged delivery](../alcatel-ot756/bearer-adapter-results.md#staged-delivery) |
| U2 small multipart POST | Delivered in the later run | Confirmed | The exact 828-byte entity and 783-byte F0 part arrived, and the browser displayed the reply. [U2 follow-up](../alcatel-ot756/bearer-adapter-results.md#u2-post-connect-follow-up) |
| U3 full multipart POST | Delivered in the later run | Confirmed | The exact 109,046-byte entity and 108,981-byte factory JAR arrived with 27 group ACKs, and the browser displayed the reply. [U3 delivery](../alcatel-ot756/bearer-adapter-results.md#u3-full-jar-delivery) |
| Follow-up WSP session and GET | Passed | Confirmed | The corrected adapter established WSP in a live run and an offline replay. The live receiver returned the follow-up GET Result and the guest acknowledged it. `b384223a`. [Follow-up results](../alcatel-ot756/bearer-adapter-results.md#gprs-browsing-follow-up) |
| Live WML browsing | Passed | Confirmed | The native browser rendered the deck fetched from a separate loopback HTTP origin. `40f50766`. [Live WML evidence](../alcatel-ot756/speed-ledger.md#l3-live-wml-origin) |

## Identification

**Confirmed.** V1b authorized continuing with the OT-756 multipart POST
checks open. Inspection and the headless run used one external image,
`___103_KK188451 (BF51G-1CALCN1).dat`, 6,291,456 bytes. Its SHA-256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The ROM contains `BF51G-1CALCN1` at `0x03AF0028` and `KK188451` at
`0x03C009E0` and `0x03C00A00`. Raw offsets for the addresses in this
report are relative to `0x03A00000`. Code addresses omit the Thumb bit.

## Browser

**Confirmed.** The Openwave copyright is at `0x03ECF720`. The version
string at `0x03EC9F2C` is `5.0.3.1`. The build record at `0x03EC9F34`
contains May 09 2002 13:08:20, ARM ADS 110723 and Revision #29.

**Confirmed.** The WSP User-Agent header encoder at
`0x03E86F36–0x03E86F8E` emits `0xA9` followed by
`Alcatel-BF5/1.0 UP.Browser/5.0.3.1` and a zero terminator. Its model
getter at `0x03E5CC6A` loads `Alcatel-BF5/1.0` from `0x03E5CE04`.
The separator and browser name are at `0x03ECE253`.

## Markup and content types

| Item | OT-715 evidence | Label |
| --- | --- | --- |
| Outbound media encoder | `0x03E92268–0x03E92296` maps `text/vnd.wap.wml` at `0x03E9261C` and `application/vnd.wap.wmlc` at `0x03E92648` to `0x88` and `0x94`. | Confirmed |
| Inbound WML support | WSP Reply decoder `0x03E9288C` maps compiled WML to internal type 1 at `0x03E929D8` and text WML to unsupported type 0 at `0x03E92A76`. The compiled fixture rendered in W2; the text reply reached the unsupported-media LCD. The WBXML public-ID decoder at `0x03EB4CA8` checks WML 1.0 and WML 1.1 identifiers at `0x03EB5094` and `0x03EB50B4`. [W2 comparison](wap-transport-results.md#text-wml-rejection) | Confirmed |
| Image media names | The pointer table at `0x03ECF9CC` lists GIF, JPEG, TIFF, PNG and `image/vnd.wap.wbmp` (string at `0x03ECFA0A`). | Confirmed |
| XHTML and images | Native acceptance and rendering of the named image media and XHTML remain open. The ROM search found no XHTML MIME match in the traced dispatch. | Unknown |
| Tag and attribute tables | `0x03EB8A66–0x03EB8A98` registers the 55-entry tag table at `0x03ED62E8` and 136-entry attribute table at `0x03ED65D0`. Both tables are registered for selectors 0 and `0xFF`. The 8-byte tag rows at `0x03ED63A0`, `0x03ED63E0` and `0x03ED6498` map `input`, `postfield` and `wml` to `0x2F`, `0x21` and `0x3F`. | Confirmed |
| Named input types | Attribute-start rows `0x03ED68A0`, `0x03ED68A8` and `0x03ED68C0` recognize `type=password`, `type=phonenum` and `type=text`. The table establishes recognized tokens. The corresponding runtime widget behavior remains open. | Confirmed |

## File-input support

| Item | OT-715 evidence | Label |
| --- | --- | --- |
| File input or attachment | No `type=file` entry was found in the registered WML tables. The `enctype` strings contain `application/x-www-form-urlencoded` at `0x03ED6B01` and `multipart/form-data` at `0x03ED6B2B`. No file widget or file body producer was identified. Other parser or attachment paths remain open. | Unknown |
| Local `file:` URL | The scheme dispatch tests the literal at `0x03E95670` from `0x03E953B0`. It calls `0x03E5DF30` at `0x03E953EE`. That function returns zero, and the caller takes the error branch to `0x03E954A8`. This route reads zero local file bytes. | Confirmed |

## Profile records

| Item | OT-715 evidence | Label |
| --- | --- | --- |
| Property dispatch | ROM strings name `proxy.current` at `0x03EC92F1`, `proxy..*.address..*.wdp` at `0x03EC934F`, bearer name at `0x03EC9367`, and GPRS APN, username and password keys at `0x03EC9448`, `0x03EC9464` and `0x03EC9485`. The current-profile setter at `0x03E67ACE–0x03E67AD8` saves one profile-index byte to record `0x910A`. The property row at `0x03EC913C` calls the WDP accessor at `0x03E67DF8`. The GPRS APN accessor at `0x03E68650` uses the profile index and allocates a `0x65`-byte cache row. | Confirmed |
| Gateway layout | `0x03E5C0A8–0x03E5C0E4` writes record `0x910F` as one address-count byte followed by two six-byte entries. Each entry contains a two-byte big-endian port and four address octets, as decoded at `0x03E668AE–0x03E668C4`. The read offset is `13 × profile + 6 × address + 1` at `0x03E6681A–0x03E66832`. `0x03E5C020–0x03E5C034` writes the separate browser profile record `0x910E` using a `0x1EF`-byte stride. | Confirmed |
| Factory selections | The selected factory profile, gateway address and port, connection mode, APN and any profile-wide SAR settings remain open. The receiver's 9201 is a fixture choice. No ROM evidence tied 9200 or 9201 to this image's factory profile. | Unknown |

The factory-selection row records this investigation's original boundary.
The [startup follow-up](wap-startup-validation.md#native-observations) resolves
the active Profile 1, its bearer flags, homepage and port-9201 gateway values
through native record reads. APN and broader SAR behavior are outside that
follow-up's managed settings.

## Stack layers

| Layer | OT-715 evidence | Label |
| --- | --- | --- |
| WDP | `0x03E62072–0x03E6213C` registers GSM GPRS, CSD and SMS. `0x03E621BC` sends and `0x03E6221E` pulls a packet. The data peer descriptor is 29 bytes, with port bytes at `+2` and IPv4 bytes at `+4`. The browser checks the peer and port at `0x03EB60E0`. | Confirmed |
| WTP | `0x03EBABB0` calls the Invoke path with class 2. The builder at `0x03EC1F7C–0x03EC1FA4` writes WTP version bits 0. The traced receive dispatch `0x03EC1C5A–0x03EC1CB6` accepts types 1–4 and drops segment types 5 and 6. The traced path supports multiple complete PDUs per datagram at `0x03EC1CEA–0x03EC1D54`. | Confirmed |
| WSP | `0x03EBB920–0x03EBB928` writes Connect type `0x01` and version `0x10` (WSP 1.0). The default block at `0x03ED61A8` and encoder at `0x03EBA9CC–0x03EBAA2E` yield Client SDU 8,000, Server SDU 8,000, options `0xB0`, Method MOR 3 and Push MOR 1. The base bytes are `03 80 BE 40 03 81 BE 40 02 82 B0 02 83 03 02 84 01`. | Confirmed |
| SAR fixture policy | Use a single datagram for the initial fixture because the traced WTP dispatcher drops segment types and the Connect and method paths pass complete packet handles at `0x03EBABB0` and `0x03EBAD8C`. Device-wide SAR support and alternate-path limits remain open. | Inferred |

[Bearer calls and capability decoding](wap-bearer-boundary.md#v24-wtp-and-wsp-receiver-profile)

## Handoff

| Item | OT-715 evidence | Label |
| --- | --- | --- |
| Wait and bearer request | `0x03E84B0E` queues browser event `(0x53, 2, 0)` through `0x03E7A916`. The open path is `0x03E88010 → 0x03EB6050 → 0x03E622F2`. The data status at `0x03E6219E–0x03E621B2` uses an availability word and a ready-state byte. | Confirmed |
| Session and method entry points | Browser session start at `0x03E87152` calls `0x03EBAAE4`. The WSP method path tests the session state at `0x03EBAD6E` and passes the packet to WTP at `0x03EBAD8C → 0x03EC14F2`. | Confirmed |
| Connecting LCD | The readiness follow-up displayed `0%` after reserved-URL confirmation and the GPRS unavailable screen when the stock bearer failed. [V1 readiness follow-up](#v1-readiness-follow-up) | Confirmed |
| Staged request | The stock path reached bearer open. A captured WSP Connect datagram, negotiated session and staged method request remain open. | Unknown |

## Speed baseline

**Confirmed.** One deterministic, headless run started at PC and quantum
zero with fresh NOR and the virtual SIM inserted. The driver used the
native milestone runner's matrix contacts and release checks. Home OK
entered the carousel, then the driver used Up, OK and OK, following the
earlier Internet → Homepage route. The early contacts were observed by
the native UI handler. The captured LCD did not verify either menu label
during this attempt. [Earlier route](ot715-direct-typing.md#reproduction-and-validation)

| Stage | Result | Label |
| --- | --- | --- |
| Reset to visible Home | **47.497 s** from the reset observer, quantum **11,008**, 6,933 completed NOR programs. Process start to the recorded Home sample took 48.816 s including emulator construction. | Confirmed |
| Home to Openwave initialization | The word at `0x030D28F8`, set by the initializer at `0x03E9569E`, was still 0 at quantum 11,244 and was 1 at 12,268. This brackets the change between **1.677 and 9.939 s** of active guest stepping after Home. | Confirmed |
| Home to visible browser idle | No verified browser screen or browser-idle checkpoint. After navigation and additional physical contacts, the endpoint again showed the date, clock and Home artwork. The reason the browser did not paint remains open. | Unknown |
| Emulator rate | **232.2 quanta/s** while stepping to Home and **453.8 quanta/s** across all guest stepping in this run. The two rates include different amounts of native NOR and UI work. | Confirmed |
| NOR operation cost | The 6,933 matched boot halfword programs took **1.426 ms median**, **1.621 ms mean** from begin to completion; range 1.231–16.105 ms. The whole run completed 8,586 halfword programs with zero failures. | Confirmed |
| Cap and checkpoint | The **900 s wall cap** stopped the run at quantum **127,152**. `end.ppst` preserves the observed Home endpoint with Openwave initialized. The 250,000-quantum cap did not fire. | Confirmed |

**Confirmed.** The reserved URL was not submitted, so Part C remains
unrun in V1b. That run supplied a Home baseline and a diagnostic
checkpoint. The ledger records the archive hash, exact stop and resume
command.
[OT-715 V1b ledger](../alcatel-ot756/speed-ledger.md#v1b-cold-reset-and-browser-attempt)

## V1 readiness follow-up

**Confirmed.** Waiting for each native menu transition after restoring
V1b Home exposed Internet → EnterAddress. The initial configuration list
had one checked profile named `CMCC`. The original profile reached the
GPRS fallback prompt when the reserved URL was submitted. A new native
fixture profile with homepage `http://origin.test/`, IP
`127.0.0.1` and channel GPRS led to a foreground browser page that
read `GPRS暂时无效` (GPRS temporarily unavailable). The browser's
Right menu opened its own EnterAddress editor from that offline idle page.

**Confirmed.** The endpoint was saved as `browser-idle.ppst` at quantum
153,120 and restored with the same LCD frame. Using Right, Down three
times and OK reached the native browser editor. Submission of the
reserved address takes two OK presses after typing. The first opens
actions, and the second confirms the selected OK. The stock run
reached `0x03E84B08` and painted `0%` before returning to the offline
page. It did not reach the WSP Connect entry. The readiness diagnostics
separately verified the correct task and stack context for status and
receive. [V4 readiness evidence](wap-bearer-boundary.md#readiness-preflight) ·
[Checkpoints and measured costs](../alcatel-ot756/speed-ledger.md#v4-readiness-preflight)

## Header assumptions

**Confirmed.** The assumption that every OT-756 prerequisite had passed was
wrong. The original handshake failed at its cap and the two multipart
checks remain open. V1b expressly allowed this recon to proceed.

**Unknown.** The public WAP 1.2.1, GPRS class 10 and no-Java listings remain
unverified for this image. The ROM does establish WSP 1.0 for the traced
Connect path. That session field and the product's WAP release are separate
properties.

## Open items

| OT-756 fact | OT-715 counterpart | Label |
| --- | --- | --- |
| TH42V-3EALRU1 contains Openwave `6.2.2.6.i.1.110`. | BF51G-1CALCN1 / KK188451 contains Openwave `5.0.3.1` and emits the `Alcatel-BF5/1.0 UP.Browser/5.0.3.1` user-agent. [Browser](#browser) | Confirmed |
| The traced form stages a local `file:` URI into a multipart entity. | The traced `file:` entry rejects the request before a read. [File-input support](#file-input-support) | Confirmed |
| F2 uses a native file widget. | Native file-input or other attachment support remains open. [File-input support](#file-input-support) | Unknown |
| The traced factory proxy record sets UDP 9201 and forced SAR with group size 3. | The WDP record layout is decoded. Its factory values and profile-wide SAR settings remain open. [Profile records](#profile-records) | Unknown |
| The known bearer handoff stages a POST. | The reserved URL reached the WDP open and `0%` wait. The stock run did not send WSP Connect. A live staged WSP request remains open. [V1 readiness follow-up](#v1-readiness-follow-up) | Confirmed |
| The speed ledger records capped, checkpointed runs. | V1b measured boot, throughput and NOR completion. The follow-up verified the browser-idle restore and measured the path from the restored archive to the wait frame. [Speed baseline](#speed-baseline) | Confirmed |

**Unknown.** Factory gateway address, port, APN and file-attach support
remain open. The reserved-page session and delivery checks belong to V4.
[Current readiness verdict](wap-bearer-boundary.md#verdict)
