# OT-715 WAP transport findings

The [startup and public-site validation](wap-startup-validation.md) covers
fresh-storage profile setup through the Optimization Slider. The retained
checkpoint runs below establish the earlier transport route separately.
That follow-up also identifies Profile 1's factory values, resolving the
factory-profile unknowns recorded by the earlier investigation below.

## Public 15pmm01.com gateways

On 2026-12-31 the shared gateway probe received a transaction-ID verification
request (`1c 80 01`) from each of the three published UDP endpoints. The
previous probe treated this acknowledgement as a failed Connect. Sending the
matching verification acknowledgement (`1c 00 01`) let each endpoint finish
the WSP connection. The test disconnects its separate session after the
reply. [Provider directory](https://15pmm01.com/wap/en/) ·
[WTP transaction verification](https://www.openmobilealliance.org/release/Browser_Protocol_Stack/V2_1-20110315-A/WAP-224-WTP-20020827-a.pdf#page=59)

Three headless KK188451 runs restored the same connection-oriented GPRS
browser checkpoint. All three gateways completed a native WSP session and
displayed gtrxac.fi in the phone's LCD. The browser received a compiled WML
deck, acknowledged it, then requested the page's logo. This route uses the
existing OT-715 transport.

A separate wire check used the guest's recorded Connect capabilities to test
11 URLs against the three gateways. It received 21 successful replies, three
redirects, two not-found replies and four bad-gateway replies. Three requests
timed out. These counts describe the first gateway reply per URL and gateway.
They do not establish that the handset followed each redirect or rendered each
page. [WSP status assignments](https://www.openmobilealliance.org/tech/affiliates/wap/wap-230-wsp-20010705-a.pdf#page=103)

## 1. Question and short answer

Can Openwave on the OT-715 fetch and submit WAP content through a local
receiver, and how does its route compare with the OT-756? **Confirmed.** On
the emulated KK188451 image, the native browser established WSP, displayed
the compiled WML fixture and submitted a urlencoded form to the loopback
receiver. **Confirmed.** The OT-715 rejected the text WML Reply during
content-type decoding, while the OT-756 rendered a text WML deck from a
separate loopback HTTP origin through its WAP gateway. **Confirmed.** The
OT-756 delivered exact local files in multipart entities through the
loopback terminal receiver. **Unknown.** OT-715 native file attachment.
[OT-715 delivery](wap-transport-results.md#stages) ·
[OT-756 browsing](../alcatel-ot756/bearer-adapter-results.md#live-wml-browsing) ·
[OT-756 attachment delivery](../alcatel-ot756/bearer-adapter-results.md#u3-full-jar-delivery)

**Confirmed** denotes a retained run or an addressed ROM finding.
**Inferred** denotes a conclusion from those findings. **Unknown** denotes
an open question. OT-715 ROM offsets are relative to `0x03A00000` and code
addresses omit the Thumb bit. [Image identification](wap-transport-recon.md#identification)

## 2. Mechanism from browser to bearer

1. **Confirmed.** The ROM identifies `BF51G-1CALCN1` at `0x03AF0028` and
   `KK188451` at `0x03C009E0` and `0x03C00A00`. Openwave `5.0.3.1` is at
   `0x03EC9F2C`, with build May 09 2002 13:08:20, ARM ADS 110723 and
   Revision #29 at `0x03EC9F34`. The encoder at `0x03E86F36–0x03E86F8E`
   emits `Alcatel-BF5/1.0 UP.Browser/5.0.3.1`. The inbound WSP Reply
   parser at `0x03E9464A` calls the media decoder at `0x03E9288C`.
   `0x03E929D8` selects compiled WML and `0x03E92A76` selects the default
   unsupported-media case for text WML. The compiled deck reaches the
   WBXML parser at `0x03EB8A54`. Its registered tag and attribute tables
   are at `0x03ED62E8` and `0x03ED65D0`.
   [Browser and markup](wap-transport-recon.md#browser) ·
   [Reply trace](wap-transport-results.md#text-wml-rejection)
2. **Confirmed.** The current-profile setter at `0x03E67ACE–0x03E67AD8`
   stores one index byte in record `0x910A`. The writer at
   `0x03E5C0A8–0x03E5C0E4` stores gateway record `0x910F` with one
   address-count byte and two six-byte entries, each with a big-endian
   port followed by IPv4 octets. `0x03E6681A–0x03E66832` reads entry
   offset `13 × profile + 6 × address + 1`. Record `0x910E` uses a
   `0x1EF`-byte stride and `0x03E68650` accesses the GPRS APN cache.
   **Unknown.** The factory address, port, connection mode, APN and
   profile-wide SAR settings remain open. The local receiver used port
   9201. [Profile records](wap-transport-recon.md#profile-records)
3. **Confirmed.** WDP registers GPRS, CSD and SMS at
   `0x03E62072–0x03E6213C`. The tested data descriptor was GPRS class 1,
   backend 0. WDP matches the peer and local port at `0x03EB60E0`.
   WTP uses a class-2 Invoke at `0x03EBABB0` and version bits 0 at
   `0x03EC1F7C–0x03EC1FA4`. The traced receive dispatch at
   `0x03EC1C5A–0x03EC1CB6` discards segmented types 5 and 6. WSP writes
   `01 10` (Connect, version 1.0) at `0x03EBB920–0x03EBB928` and encodes
   defaults from `0x03ED61A8` at `0x03EBA9CC–0x03EBAA2E`.
   **Inferred.** Use unsegmented datagrams for this path. **Confirmed.**
   The fixture receiver limits method replies to a 1,200-byte WSP PDU or
   the lower negotiated Client SDU. With the three-byte WTP Result header,
   its default UDP payload limit is 1,203 bytes.
   [Stack layers](wap-transport-recon.md#stack-layers) ·
   [Receiver limits](wap-bearer-boundary.md#receiver-values-for-the-initial-ot-715-fixture)
4. **Confirmed.** The stock wait queues browser event `(0x53, 2, 0)` at
   `0x03E84B0E` through `0x03E7A916`. The bearer-open path is
   `0x03E88010 → 0x03EB6050 → 0x03E622F2`. The stock fixture reached
   `0%`; the session run with the adapter reached browser start
   `0x03E87152 → 0x03EBAAE4` and the state-2 store at `0x03EBB440`.
   The method path tests session state at `0x03EBAD6E`, then calls WTP
   at `0x03EBAD8C → 0x03EC14F2`.
   [Handoff](wap-transport-recon.md#handoff) ·
   [Native session](wap-transport-results.md#session)
5. **Inferred.** V2 selected the WDP service access point above the native
   UDP wrappers `0x03E2E14A` and `0x03E2E166` and the lower command path
   at `0x03E561DE`. **Confirmed.** V4 used five platform calls.
   Open `0x03E622F2` takes R0 index and R1 local port. Close
   `0x03E6232C` uses R0 index. Status `0x03E62164` takes R0 index and
   writes availability and readiness through R2 and R3. Send
   `0x03E621BC` takes R0 index, R1 port, R2 peer, R3 data and `[SP]`
   length. Pull `0x03E6221E` uses the same index and port, with R2 peer
   output, R3 data destination and `[SP]` pointing to the capacity and
   actual-length word. The data peer record is 29 bytes with port at
   `+2` and IPv4 bytes at `+4`. [Calls and ABI](wap-bearer-boundary.md#v21-calls-and-events) ·
   [Boundary placement](wap-bearer-boundary.md#v23-adapter-placement)
6. **Confirmed.** The OT-715 adapter queues native status event `0x11`
   through `0x03E7A9AC`. Its pump at `0x03E6A864` checks the WAP task
   and stack and calls packet-ready `0x03E5ACF6` with the guest index
   and port. The pull respects the capacity, and the pump restores the
   caller registers and CPSR. The host socket, literal-IP loopback guard,
   JSONL trace and replay are shared. Host polling occurs after a
   quantum. The OT-715 menu controller also delivered the compiled
   fixture in the headless check. [Guest context](wap-bearer-boundary.md#guest-context-for-receive-and-status) ·
   [Implemented adapter](wap-transport-results.md#adapter-and-controls) ·
   [Menu controller run](../alcatel-ot756/speed-ledger.md#w2-media-decoder-follow-up)

## 3. Evidence table

| Claim | Label | Evidence |
| --- | --- | --- |
| The test image is the 6,291,456-byte KK188451 ROM with Openwave `5.0.3.1` and the native `Alcatel-BF5/1.0 UP.Browser/5.0.3.1` user-agent. | Confirmed | SHA-256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`. [Identification](wap-transport-recon.md#identification) · [ROM checks](#rom-and-reference-checks) |
| The current profile and packed gateway addresses have distinct records. | Confirmed | `0x910A` and `0x910F`. [Profile records](wap-transport-recon.md#profile-records) · [ROM checks](#rom-and-reference-checks) |
| The stock reserved-URL attempt reaches the WDP open and `0%` wait. The status and packet-ready paths use the native WAP task in the preflight. | Confirmed | Wait `0x03E84B08`, TCB `0x17A0`; the disposable receive probe reached pull with index 0 and local port 8502. [Preflight](wap-bearer-boundary.md#readiness-preflight) · [Wait and context commands](#ot-715-baseline-and-controls) |
| Both flag-off runs match their respective baselines. | Confirmed | OT-715 matched the normalized archive and wait LCD. OT-756 matched the normalized archive and all 15 changed NOR sectors. [Control digests](../alcatel-ot756/speed-ledger.md#v4-delivery-and-flag-off-controls) · [Control commands](#ot-715-baseline-and-controls) |
| The native browser establishes WSP and sends the same packets on W1 replay. | Confirmed | WTP TID `0x1521`, state 2 at `0x03EBB440` in context `0x030D03C8` at q157,364, Ack `18 15 21`. Live and replay traces matched byte for byte. [Session](wap-transport-results.md#session) · [W1 commands](#ot-715-delivery) |
| WSP Connect offers Client SDU 8,000, Server SDU 8,000, options `0xB0`, Method MOR 3 and Push MOR 1. | Confirmed | `0x03ED61A8` and the 485-byte W1 Invoke. The Reply returned Server SDU 8,000 and Client SDU 1,200. [Wire capabilities](wap-transport-results.md#session) · [ROM checks](#rom-and-reference-checks) · [W1 command](#ot-715-delivery) |
| The text and compiled WML Replies reach distinct firmware media branches. | Confirmed | WSP headers `04 20 01 88` and `04 20 01 94` both received WTP Ack `18 15 22`. Text reached `0x03E92A76`; the compiled branch reached `0x03EB8A54` and painted the first card. [W2 trace](wap-transport-results.md#text-wml-rejection) · [W2 commands](#ot-715-delivery) |
| The bundled receiver profile selects compiled WML. The default run and the menu-controller run display the compiled fixture. | Confirmed | The default run stops at q158,778 in 17.106 s. Both follow-ups retain the first-card LCD. [W2 follow-ups](../alcatel-ot756/speed-ledger.md#w2-media-decoder-follow-up) · [W2 commands](#ot-715-delivery) |
| The native form sends the entered value and displays the acknowledgement on the repeat. | Confirmed | TID `0x14D0`, 21-byte body `message=Hi%20there%2b`, decoded `[["message", "Hi there+"]]`. [POST evidence](wap-transport-results.md#lcd-and-post-evidence) · [W3 command](#ot-715-delivery) |
| The traced OT-715 local `file:` dispatch reads zero local file bytes. | Confirmed | `0x03E953EE` calls `0x03E5DF30`, which returns zero, and the caller takes the error branch to `0x03E954A8`. [Local URI trace](wap-transport-recon.md#file-input-support) · [ROM checks](#rom-and-reference-checks) |
| V1b measured cold reset to Home. A later run verified the offline browser-idle checkpoint and measured restore through the connecting screen. | Confirmed | 47.497 s to visible Home, idle at q153,120, and 0.501 s from Submit to `0%`. [Cold baseline and preflight](../alcatel-ot756/speed-ledger.md#v1b-cold-reset-and-browser-attempt) · [Baseline commands](#ot-715-baseline-and-controls) |
| The tested OT-715 receiver should use single-datagram replies with SAR off and local group size 1. | Inferred | The traced input dispatcher drops segment types, and the Connect and method send paths pass one packet handle. [WTP evidence and fixture policy](wap-bearer-boundary.md#v24-wtp-and-wsp-receiver-profile) |
| Device-wide file attachment, alternate SAR paths and the factory gateway settings are open. | Unknown | The WML table search, local-URI check and class-1 fixture cover the identified paths. [File input](wap-transport-recon.md#file-input-support) · [Profile records](wap-transport-recon.md#profile-records) · [SAR scope](wap-bearer-boundary.md#v24-wtp-and-wsp-receiver-profile) |

## 4. Cross-device table

| Question | OT-756 | OT-715 |
| --- | --- | --- |
| Which content types were used? | **Confirmed.** The native browser displayed the downloaded text WML deck and the local XHTML F2 form. The terminal receiver profile defaults to `application/vnd.wap.xhtml+xml`. [Live WML](../alcatel-ot756/bearer-adapter-results.md#live-wml-browsing) · [Receiver profile](../../../profiles/ot756.json) · [Reproduction](#ot-756-comparison) | **Confirmed.** W2 renders `application/vnd.wap.wmlc`, the current profile default, and rejects `text/vnd.wap.wml`. **Unknown.** Native XHTML and the listed image media were outside the rendering evidence. [W2](wap-transport-results.md#text-wml-rejection) · [Markup](wap-transport-recon.md#markup-and-content-types) · [Reproduction](#ot-715-delivery) |
| Can a stored file be attached? | **Confirmed.** The F2 file input and native `file:` reader delivered a 783-byte XHTML part in an 828-byte entity and a 108,981-byte JAR part in a 109,046-byte entity over loopback. [Staging and delivery](../alcatel-ot756/openwave-upload-route-findings.md#5-size-and-session-limits) · [Reproduction](#ot-756-comparison) | **Unknown.** Native file attachment remains open. The WML table search found no `type=file` entry and W4 did not run. **Confirmed.** The examined local `file:` URL path returns before a file read. [File evidence](wap-transport-recon.md#file-input-support) · [Reproduction](#rom-and-reference-checks) |
| How is WTP SAR handled? | **Confirmed.** The factory proxy uses port 9201, forced SAR and group size 3. The native factory JAR transfer completed with 27 group ACKs and zero retries. [U3 delivery](../alcatel-ot756/bearer-adapter-results.md#u3-full-jar-delivery) · [Limits](../alcatel-ot756/openwave-upload-route-findings.md#5-size-and-session-limits) | **Confirmed.** The traced WTP RX dispatcher discards segmented types 5 and 6. **Inferred.** The fixture uses SAR off and local group size 1. **Unknown.** Alternate bearer/profile SAR and factory settings. [Stack evidence](wap-bearer-boundary.md#v24-wtp-and-wsp-receiver-profile) · [Reproduction](#rom-and-reference-checks) |
| What are the WSP capability defaults? | **Confirmed.** The native U1 Connect used WSP 1.0 with Server SDU 309,248 and Client SDU 1,200. The later session accepted Server SDU 309,248 at `0x03F13564`. The receiver profile accepts WSP `1.x`. [U1](../alcatel-ot756/bearer-adapter-results.md#staged-delivery) · [Follow-up](../alcatel-ot756/bearer-adapter-results.md#gprs-browsing-follow-up) · [Reproduction](#ot-756-comparison) | **Confirmed.** Native WSP 1.0 offers both SDUs at 8,000, options `0xB0`, Method MOR 3 and Push MOR 1. W1 negotiated Server 8,000 and Client 1,200. The receiver profile requires WSP `1.0`. [Session](wap-transport-results.md#session) · [Reproduction](#ot-715-delivery) |
| Where are the handoff and bearer boundary? | **Confirmed.** The staged POST hands off at `0x03EF0CD2 → 0x03F11044`. Platform status/open/send/pull/close are `0x03E7BA88`, `0x03E7BC58`, `0x03E7BAEE`, `0x03E7BB6C`, `0x03E7BCDA`. Data-ready `0x03EE9BB4` takes index, selector and local port. [Bearer design](../alcatel-ot756/bearer-adapter-design.md#t1-calls-and-events-at-the-bearer-boundary) · [Reproduction](#ot-756-comparison) | **Confirmed.** The wait open chain ends at `0x03E622F2`; session start is `0x03E87152` and method handoff is `0x03EBAD8C → 0x03EC14F2`. Its WDP glue uses separate available and ready outputs and its data-ready route at `0x03E5ACF6` takes index and local port. [Calls and events](wap-bearer-boundary.md#v21-calls-and-events) · [Reproduction](#rom-and-reference-checks) |
| What speed baseline is recorded? | **Confirmed.** L3 Q3 recorded 6,869 epochs in 120.006 s. L3 D2 cumulative recorded 0.0377 wall s/op across 23,315 NOR operations. The verified WML paint took 88.538 s from the retained F2 checkpoint. [Q ledger](../alcatel-ot756/speed-ledger.md#l3-task-q-ledger) · [NOR rates](../alcatel-ot756/speed-ledger.md#observed-rates) · [Live-origin run](../alcatel-ot756/speed-ledger.md#l3-live-wml-origin) · [Reproduction](#ot-756-comparison) | **Confirmed.** V1b reached Home in 47.497 s, at 232.2 quanta/s to Home and 453.8 quanta/s across guest stepping. For 6,933 boot NOR halfword programs the median was 1.426 ms and mean was 1.621 ms. The later preflight restored browser-idle in 1.026 s. **Unknown.** Continuous cold Home-to-browser-idle timing and NOR erase cost. [V1b](../alcatel-ot756/speed-ledger.md#v1b-cold-reset-and-browser-attempt) · [Preflight](../alcatel-ot756/speed-ledger.md#v4-readiness-preflight) · [Reproduction](#ot-715-baseline-and-controls) |

The timing entries retain their original scheduler, workload and measurement
boundaries. In particular, OT-756 wall s/op includes restore, waits and
persistence, while the OT-715 NOR values time matched begin-to-complete
programs. [Speed ledger](../alcatel-ot756/speed-ledger.md#observed-rates) ·
[OT-715 timing method](../alcatel-ot756/speed-ledger.md#v1b-cold-reset-and-browser-attempt)

## 5. V4 delivery status

**Confirmed. Delivered with differences.** The original readiness-gated
attempt skipped W1–W4 and both flag-off controls because the verified
browser-idle archive, stage estimates and guest notification context were
pending. The follow-up preflight supplied those inputs. The executed V4
started each delivery run from q153,120 in the saved browser archive.
[Earlier gate](../alcatel-ot756/speed-ledger.md#v4-readiness-gate) ·
[Readiness verdict](wap-bearer-boundary.md#verdict) ·
[V4 caps and endpoints](../alcatel-ot756/speed-ledger.md#v4-delivery-and-flag-off-controls)

| Stage | Result | Label | Evidence and repeat |
| --- | --- | --- | --- |
| W1. Session and replay | Passed | Confirmed | State 2 and guest Ack; live and socketless replay ended at q157,624. [W1 commands](#ot-715-delivery) |
| W2. Text deck | Reply acknowledged, deck rejected | Confirmed | The LCD displayed `数据未被支持` (Data not supported). End q158,778. [W2 comparison command](#ot-715-delivery) |
| W2. Compiled deck and bundled-profile repeat | Passed | Confirmed | The 138-byte WSP Reply painted `WML check` and `First card. Next card`. End q158,778. [W2 command](#ot-715-delivery) |
| W3. Form POST | Passed on the repeat | Confirmed | The initial attempt received the POST, then hit the 90 s wall cap with the LCD acknowledgement pending at q160,435. The repeat received the matching value and painted the acknowledgement at q161,520. [W3 command](#ot-715-delivery) |
| W4. File leg | Not applicable: no file input found | Confirmed | V1 found no file input in the traced WML tables, so W4 did not run. Device-wide attachment capability is **Unknown**. [Static check](#rom-and-reference-checks) · [W4 record](wap-transport-results.md#stages) |

## 6. Reproduction commands

The commands are for the recorded external firmware, drivers, archives and
profiles. Run from the repository root in PowerShell. Use fresh output
directories and keep all ROMs, checkpoints and captures outside Git. The
headless delivery harness starts its own receiver on `127.0.0.1:9201`.
For any firmware repeat, retain the end checkpoint and record the actual
stop and resume command in the ledger. This summary uses retained evidence.

```powershell
$env:OT715_FIRMWARE = 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:PYTHONPATH = '.;src;scripts;.venv\Lib\site-packages'
```

### ROM and reference checks

The retained V2 audit and Thumb disassembler cover identity, profile records,
transport calls, WTP segmentation dispatch, the local URI and the WML media
branches. The final command checks both receiver profiles and the fixture wire
encodings. [V2 validation](wap-bearer-boundary.md#validation) ·
[Receiver validation](wap-receiver-runbook.md#limits-and-validation)

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath $env:OT715_FIRMWARE,$env:OT756_FIRMWARE
$tools = Join-Path $env:TEMP 'ogygia-ot715-v2'
py -V:Astral/CPython3.14.7 "$tools/check_v2.py"
py -V:Astral/CPython3.14.7 "$tools/check-fields.py"
py -V:Astral/CPython3.14.7 "$tools/rom_v2.py" d 03e86f36 03e86f8e
py -V:Astral/CPython3.14.7 "$tools/rom_v2.py" d 03e5c020 03e5c0e6
py -V:Astral/CPython3.14.7 "$tools/rom_v2.py" d 03e6681a 03e668c6
py -V:Astral/CPython3.14.7 "$tools/rom_v2.py" d 03ec1c5a 03ec1cb8
py -V:Astral/CPython3.14.7 "$tools/rom_v2.py" d 03e953b0 03e954aa
py -V:Astral/CPython3.14.7 "$tools/rom_v2.py" d 03e5df30 03e5df34
py -V:Astral/CPython3.14.7 "$tools/rom_v2.py" d 03e9288c 03e92ab2
py -V:Astral/CPython3.14.7 -m pytest -q tests/test_wap_reference_receiver.py tests/test_wap_reference_wml.py
```

### OT-715 baseline and controls

The cold run repeats the V1b 900 s and 250,000-quantum bounds. The short
stock repeat from the idle archive captures the `0%` frame. Substitute
`--context-probe` or `--ready-probe` for `--stop-at-wait` and use the
preflight caps of 120 s and 8,000 quanta for those independent diagnostics.
The last two commands repeat the V4 disabled comparisons. Use the ledger's
digest procedure and endpoint continuation commands with the saved archives.
[V1b continuation](../alcatel-ot756/speed-ledger.md#v1b-endpoint-continuation) ·
[Preflight caps and resume](../alcatel-ot756/speed-ledger.md#preflight-resume-commands) ·
[Control hashes](../alcatel-ot756/speed-ledger.md#v4-delivery-and-flag-off-controls) ·
[Control resume](../alcatel-ot756/speed-ledger.md#flag-off-control-resume-commands)

```powershell
$browserIdle = 'C:/tmp/ot715-ready-profile/browser-idle.ppst'
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-v1b-tools/run.py --firmware $env:OT715_FIRMWARE --out C:/tmp/ot715-v5-v1b-repeat --seconds 900 --epochs 250000
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-readiness-tools/verify-preflight.py --firmware $env:OT715_FIRMWARE --checkpoint $browserIdle --out C:/tmp/ot715-v5-wait --seconds 120 --epochs 8000 --from-idle --stop-at-wait
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-readiness-tools/verify-preflight.py --firmware $env:OT715_FIRMWARE --checkpoint $browserIdle --out C:/tmp/ot715-v5-control --seconds 24 --epochs 8000 --from-idle --stop-at-wait
py -V:Astral/CPython3.14.7 C:/tmp/ot756-task-t-512/observe-bearer.py --firmware $env:OT756_FIRMWARE --checkpoint C:/tmp/ot756-task-q/handoff.ppst --profile C:/tmp/ot756-task-q/handoff-profile.json --out C:/tmp/ot756-v5-control --epochs 512 --seconds 120
```

### OT-715 delivery

Load `Invoke-Ot715WapStage` from the V4 report. Create `$textProfile` using
the runbook's temporary copy steps before the text comparison. W1 replay
uses the retained W1 trace and the same browser archive. The window-controller
check uses its separate headless driver. [V4 function and replay](wap-transport-results.md#run-commands) ·
[Text profile](wap-receiver-runbook.md#select-a-receiver-profile) ·
[Window-driver command](../alcatel-ot756/speed-ledger.md#w2-media-decoder-follow-up)

```powershell
Invoke-Ot715WapStage session 24 12000
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-v4-tools/drive.py --firmware $env:OT715_FIRMWARE --checkpoint $browserIdle --out C:/tmp/ot715-v5-w1-replay --stage session --seconds 24 --epochs 12000 --wap-udp-replay C:/tmp/ot715-v4-w1/wap-udp.jsonl
Invoke-Ot715WapStage deck 36 14000 @('--receiver-profile', $textProfile)
Invoke-Ot715WapStage deck 36 14000
Invoke-Ot715WapStage form 90 24000 @('--submit-form')
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-v4-tools/trace-wml-window.py --firmware $env:OT715_FIRMWARE --checkpoint $browserIdle --out C:/tmp/ot715-v5-window --stage deck --seconds 36 --epochs 14000 --wap-udp-adapter 127.0.0.1:9201 --compiled
```

### OT-756 comparison

Use the form audit for the ROM and F2 controls, and the Task Q commands
for recorded handoff and passive timing. The Q3 `--plan` command is static.
Run the actual capture against a copy of the retained Task Q output,
including the staged archive and matching receipt. The historical Q3 driver
records its endpoint in the receipt. A new run needs a separately captured
end checkpoint. The L3 speed ledger retains the D2 cumulative rates and the
continuation command. Use the U1 and later GPRS reproduction for the Connect proposals
and accepted Server SDU. The WML harness starts the two loopback services
and records the matching native paint.
[Form and Q commands](../alcatel-ot756/openwave-upload-route-findings.md#8-reproduction-and-limits) ·
[D2 continuation](../alcatel-ot756/speed-ledger.md#resume-the-stock-control) ·
[U1 handshake](../alcatel-ot756/speed-ledger.md#l3-task-u1-f0-handshake) ·
[Later GPRS command](../alcatel-ot756/speed-ledger.md#live-browsing-command) ·
[Live-origin repeat](../alcatel-ot756/speed-ledger.md#l3-live-wml-origin)

```powershell
py -V:Astral/CPython3.14.7 scripts/audit_ot756_openwave_forms.py
py -V:Astral/CPython3.14.7 scripts/audit_ot756_openwave_forms.py trace --out C:\captures\forms-l3 --case F2
py -V:Astral/CPython3.14.7 scripts/audit_ot756_openwave_forms.py verify-f2-jar --campaign C:\captures\forms-l3 --firmware $env:OT756_FIRMWARE --out C:\captures\f2-jar
py -V:Astral/CPython3.14.7 scripts/audit_ot756_openwave_forms.py capture-q3-f2-jar --out C:\captures\f2-task-q --plan
py -V:Astral/CPython3.14.7 scripts/audit_ot756_openwave_forms.py capture-q3-f2-jar --out C:\captures\f2-task-q --seconds 120
py -V:Astral/CPython3.14.7 -u C:/tmp/ot756-wap-origin-render.py C:/tmp/ot756-v5-wml-repeat
```

## 7. Conflicts found

| Topic | Existing accounts |
| --- | --- |
| OT-715 media dispatch | V1b at `c88c8797` calls `0x03E92268–0x03E92296` “WML media dispatch” and leaves native rendering open. The W2 investigation calls that routine the outbound encoder and identifies `0x03E9288C` as the inbound decoder. [V1 markup](wap-transport-recon.md#markup-and-content-types) · [W2 branches](wap-transport-results.md#text-wml-rejection) |
| Browser-idle archive and V4 gate | The V1b cold run ended at Home and the earlier V4 gate records NOT READY and skipped stages. The later preflight records a restored offline browser idle and READY. [V1b endpoint](../alcatel-ot756/speed-ledger.md#v1b-cold-reset-and-browser-attempt) · [Earlier gate](../alcatel-ot756/speed-ledger.md#v4-readiness-gate) · [Preflight verdict](wap-bearer-boundary.md#verdict) |
| OT-715 negotiated SDUs | V2.4 leaves actual negotiated sizes and extras open. V4 records the Reply sizes and retains the `0x86` offer as bytes. [Static profile](wap-bearer-boundary.md#v24-wtp-and-wsp-receiver-profile) · [W1 exchange](wap-transport-results.md#session) |
| OT-756 receive register order | The Task T table at `292c24f9` lists R1 port and R2 selector at `0x03EE9BB4`. Task U identifies R1 selector and R2 port. The current T table gives the latter order. [Task U account](../alcatel-ot756/bearer-adapter-results.md#staged-delivery) · [Current T table](../alcatel-ot756/bearer-adapter-design.md#t1-calls-and-events-at-the-bearer-boundary) |
| OT-756 live-origin Result size | The browsing results describe a 1,830-byte WTP Result at epoch 431,832. The speed ledger describes a 1,833-byte WTP Result acknowledged at epoch 431,847 and records a forwarded UTF-8 charset parameter. [Browsing results](../alcatel-ot756/bearer-adapter-results.md#live-wml-browsing) · [Live-origin ledger](../alcatel-ot756/speed-ledger.md#l3-live-wml-origin) |
| OT-715 default Reply media | The earlier receiver profile at `c2c75c8e` selected text WML. The bundled-profile change at `f6d9b209` selects compiled WML and records a W2 repeat. [Current selection](wap-receiver-runbook.md#select-a-receiver-profile) · [Default-profile run](../alcatel-ot756/speed-ledger.md#w2-media-decoder-follow-up) |

## 8. Open items

- **Unknown.** OT-715 native file input and other attachment routes beyond
  the traced WML table and local URL handler. [File input](wap-transport-recon.md#file-input-support)
- **Unknown.** Factory gateway, port, connection mode and APN, alternate
  SAR paths and the separate GPRS link-error callback. A raw IP seam
  remains open. [Profile records](wap-transport-recon.md#profile-records) ·
  [Bearer unknowns](wap-bearer-boundary.md#v2b-evidence-needed)
- **Unknown.** OT-715 XHTML and image rendering, continuous cold browser-idle
  timing, NOR erase cost and physical handset conformance. [Recon](wap-transport-recon.md#open-items) ·
  [Timing](../alcatel-ot756/speed-ledger.md#v1b-cold-reset-and-browser-attempt) ·
  [Handset check](wap-receiver-runbook.md#handset-conformance-check)
- **Unknown.** The public WAP release, GPRS class and no-Java listings
  remain unverified for KK188451. [Header assumptions](wap-transport-recon.md#header-assumptions)
- **Unknown.** OT-756 multipart delivery on a physical handset and HTTP
  forwarding of the attachment by a separate gateway. [OT-756 delivery scope](../alcatel-ot756/openwave-upload-route-findings.md#7-delivery-status)

### Verification list

- Image hashes, ROM anchors, capability values, body lengths and timing
  boundaries checked against the retained evidence.
- Local links and anchors checked. PowerShell command blocks parsed and
  retained driver options checked without running firmware.
- Readiness skips, the W4 scope and unresolved findings retain their labels.
- No emulator ran for V5.
