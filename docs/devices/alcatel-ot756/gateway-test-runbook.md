# OT-756 WAP 1.x receiver and handset delivery test

## Scope and sources

**Confirmed.** OMA's release references identify **WAP-230** as Wireless
Session Protocol (WSP), **WAP-224** as Wireless Transaction Protocol (WTP),
and **WAP-259** as Wireless Datagram Protocol (WDP). The specification
PDFs were unavailable in the checkout and local reference inputs. Only
the publication identifiers were checked online. The receiver's field
encodings come from the implementations and ROM evidence below.
[OMA architecture references](https://www.openmobilealliance.org/release/MMS/V1_1-20040715-A/OMA-WAP-MMS-CTR-V1_1-20040715-A.pdf#page=6) ·
[OMA release file index](https://www.openmobilealliance.org/release/Browser_Protocol_Stack/V2_1-20110315-A/)

| Wire behavior | Evidence used |
| --- | --- |
| Plain UDP/WDP. UDP 9201 carries WTP and connection-oriented WSP. UDP 9200 is the connectionless WSP port. | **Confirmed in source.** [Wireshark WAP transport and port table](https://github.com/wireshark/wireshark/blob/v4.4.0/epan/dissectors/packet-wap.h) |
| WTP version 0, class 2, Invoke/Segmented Invoke, Result and Ack. TID direction bit, GTR/TTR/RID and the group Ack's PSN TPI. | **Confirmed in source.** Wireshark's PDU fields and Kannel's `wtp_pdu.def`, `wtp_resp.c` and `wtp_pack.c` in the 1.4.5 source package agree on the fields used here. The OT-756 code at `0x03F5FDC0–0x03F5FDCC` also flips the TID direction bit on receive. [Wireshark WTP dissector](https://github.com/wireshark/wireshark/blob/v4.4.0/epan/dissectors/packet-wtp.c) · [Kannel 1.4.5 source archive](https://www.kannel.org/download/1.4.5/gateway-1.4.5.tar.gz) |
| WSP Connect/ConnectReply, Get, Post, Reply and Disconnect, the SDU capability IDs, status and header codes. | **Confirmed in source.** Wireshark's PDU and capability dissectors and Kannel's `wsp_pdu.def`. The handset's Server SDU proposal is written at `0x03F140CC` and the peer value is stored at `0x03F13564`. [Wireshark WSP dissector](https://github.com/wireshark/wireshark/blob/v4.4.0/epan/dissectors/packet-wsp.c) · [Firmware session evidence](openwave-file-input.md#session-mode-and-size-limits) |
| Binary form multipart, including both Content-Disposition entries. | **Confirmed in retained F2 and ROM.** WSP uintvars delimit the entry count, headers and part payload. The writer at `0x03EB5118` emits the parameterized disposition, and the header walk at `0x03EB5180` emits a second, parameterless one. [Task P multipart evidence](openwave-file-input.md#transport-headers-and-attachable-set) |

**Confirmed in code and the loopback check.** The receiver is terminal. It treats
the request URI as capture metadata, saves the received POST entity and
its decoded parts, and responds to the same peer. Get always serves a
built-in form. The POST reply is a short ASCII XHTML-MP page with the byte
count and eight SHA-256 hex characters for the first named file, or the
first part if none are named. There is no DNS lookup, HTTP fetch, proxy
forwarding, or third-party test endpoint.
[Receiver](../../../scripts/wap_reference_receiver.py) ·
[Test client and receiver checks](../../../tests/test_wap_reference_receiver.py)

**Confirmed in L3.** The fresh U3 run delivered the exact factory JAR
through this receiver and painted its XHTML reply. **Unknown.** Delivery
on a physical handset. [Native U3 result](bearer-adapter-results.md#u3-full-jar-delivery) ·
[Short handset guide](handset-file-upload.md)

## 1. Start the receiver

Run from the checkout with Python 3.10 or later on Windows or Linux. The
listener defaults to `127.0.0.1:9201`, the factory group size of 3 and a
Server SDU Size of 309,248 bytes. The SDU limit counts the full WSP PDU.
`--group-size` caps the number of segments in a receive group. The handset
marks the end of a group, so it can also send a shorter group.

```text
python scripts/wap_reference_receiver.py --output captures/wap-reference --hex-dumps
```

For the handset test, bind the listener to the machine's reachable lab
interface. Substitute the interface's literal IP address for `LAB_IP`.
The flag explicitly opts in to receiving packets on that interface.

```text
python scripts/wap_reference_receiver.py --bind LAB_IP --port 9201 --allow-nonloopback --output captures/wap-reference --hex-dumps
```

On a cloud VM you control, allow **inbound UDP 9201** in both the cloud
network rules and the VM's host firewall. Scope the source to the
controlled bearer or lab egress address range. If you also capture the
connectionless profile as a diagnostic, allow **inbound UDP 9200** from
the same source range in both places. The reference receiver listens on
9201 for this run. Use a packet capture or a separate fixture listener to
observe 9200. When the VM uses address translation, bind its local
interface address and use the address reachable from the handset as the
gateway address. Keep the logs, dumps and received files outside commits.

## 2. Set the handset profile

**Inferred setup.** Use the controlled lab APN or other provisioned bearer
that can reach the gateway address. Select the active WAP profile, set
its gateway to the receiver's reachable IPv4 address, use UDP port 9201,
and select connection-oriented WSP (plain WTP/WSP). The DNS name in the
form is `origin.test`. The terminal receiver handles the request locally,
so it needs no public DNS record or origin service.

**Confirmed static search.** The image was TH42V-3EALRU1, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Addresses below are mapped ROM addresses, using base `0x03000000`.
The search covered ASCII and UTF-16 literals for profile, gateway, proxy,
IP address, port, connection type, bearer, and APN. Provisioning keys,
diagnostic strings and display labels have different evidence.

| Profile field | Setting for this test | ROM string evidence and display label |
| --- | --- | --- |
| WAP profile | Select the lab profile. | **Confirmed** `WAP Proxy` at `0x03E7D534` and `browser:pxlogical..%d.name` at `0x03E7D50C`. Actual editor label and menu path **Unknown**. |
| Gateway address | Receiver's reachable IPv4 address. | **Confirmed** provisioning key `browser:pxlogical..%d.pxphysical..0.pxaddr` at `0x03E7D568`. `IP of Proxy:` at `0x03F7B288` is next to maintenance strings. `IP Address` at `0x03F80124` is in a certificate-name table. Actual profile editor label **Unknown**. |
| Gateway port | `9201`. | **Confirmed** provisioning key `browser:pxlogical..%d.pxphysical..0.port..0.portnbr` at `0x03E7D594` and factory record `pxlogical..7.port..0.portnbr9201` at `0x03336D41`. Actual editor label **Unknown**. |
| Connection type | Connection-oriented WSP, plain UDP. | **Confirmed** ROM tokens `CL-WSP` at `0x03FC29CD` and `CO-WSP` at `0x03FC29D4`. The latter also occurs at `0x03FA57AC`. Actual editor label and option wording **Unknown**. |
| Bearer and APN | The lab's provisioned GPRS bearer and APN. | **Confirmed** `GSM-GPRS` at `0x03E7DE40`, `APN` at `0x03E7DE54`, and `phone:napdef..%d.nap-address` at `0x03E7F260`. Exact profile editor labels **Unknown**. |

**Confirmed in ROM and retained L3.** The factory proxy records also set
forced SAR and group size 3. How the physical handset applies those
defaults to an edited profile is **Unknown**. If the profile editor does
not expose a separate port or connection type, record the options it
does show and check the actual destination port in the packet capture.
[Factory proxy and SAR records](openwave-file-input.md#session-mode-and-size-limits)

## 3. Prepare the local files

1. Copy [SUPLOAD.XHTML](../../../fixtures/openwave-receiver/SUPLOAD.XHTML)
   and the exact [F0.XHTML](../../../fixtures/openwave-forms/F0.XHTML) to
   `/UD/HTML`. `SUPLOAD.XHTML` contains a POST with `multipart/form-data`,
   a named file input `f`, and the action `http://origin.test/upload`.
   The documented handset recipe is a named OBEX PUT into `User Data → HTML`
   with the `.XHTML` leaf name and byte Length. This IrDA route on a
   physical handset is **Unobserved**. [Named PUT procedure](jar-guest-save-findings.md#c2-over-obex-file-transfer)
2. Create a deterministic medium control named `S20K.XHTML`, record its
   byte count and hash, and copy it under `/UD/HTML` the same way. The
   command works in PowerShell and Linux shells.

   ```text
   python -c "from pathlib import Path; from hashlib import sha256; p = Path('captures/wap-input/S20K.XHTML'); p.parent.mkdir(parents=True, exist_ok=True); data = b'<html><body><p>' + b'A' * 20480 + b'</p></body></html>' + bytes([10]); p.write_bytes(data); print(len(data), sha256(data).hexdigest())"
   ```

3. Leave the factory JAR in its original `/UD/JAVA` location. Record the
   phone model, firmware version and selected profile. **Confirmed in
   L3.** `A5173381.JAR` is the factory GulosTale file used by F2.
   [Factory fixture evidence](openwave-upload-route-findings.md#3-evidence-table)

## 4. Submit and compare

1. Start the receiver and begin a timestamped gateway-side packet capture
   for the lab peer if available. Start a fresh WAP session. Record the
   handset's exact menu labels, gateway IP and port, and connection type.
2. Open `SUPLOAD.XHTML` using the handset's available local document or
   link route. **Confirmed in L3.** The tested Go To URL editor rejected
   `file:` addresses, and a stock local link worked. If local navigation
   is unavailable on the handset, open `http://origin.test/upload` over
   the lab WAP profile. The receiver returns the same form on Get.
   [Native URL and local link evidence](openwave-file-access.md#foreground-local-link-results)
3. Edit the **File text field**, enter the full URI with one slash after
   `file:`, confirm the edit, and select **Send**. In L3 the companion
   button returned without a chooser. Submit these cases in order. Open
   the form again after each reply.

   | Order | File URI | Part result to compare |
   | --- | --- | --- |
   | 1 | `file:/UD/HTML/F0.XHTML` | 783 bytes, `f9544418` digest prefix for the checked-in fixture. Earlier F2 staged an 828-byte entity. |
   | 2 | `file:/UD/HTML/S20K.XHTML` | About 20 KB. Compare the exact host-side count and SHA-256 from preparation. |
   | 3 | `file:/UD/JAVA/A5173381.JAR` | 108,981 bytes, `b0336b64` digest prefix. Earlier F2 staged a 109,046-byte entity. |

4. For each case, record the UTC submit time, exact screen text (including
   any connection or error page), the Connect/ConnectReply result, and
   RX/TX log lines for the TID, PSNs, trailer flags, ACKs and Result. Keep
   the `WSP Post` and `part` lines and the `post-*` receipt directory. If
   the reply appears, record its byte count and digest prefix, then compare
   the saved **full** hash with the source. A `receipt.json` records a
   completed capture, with the wire entity in `entity.bin` and each part
   in a numbered file. The submitted filename remains in metadata.

**Unknown — live handset delivery remains Unobserved.** A matching saved
part establishes receiver delivery for that trial. A matching reply screen
also establishes delivery of the result back to the browser. Where useful,
compare a captured factory entity with Task Q's full entity hash
`ac385de13eab744364596010eaf8b88410f5607b0aca8755102401a3fdfeda8f`.
The independent part hash tests byte preservation even if multipart
headers differ. [Task Q comparison and limits](openwave-file-input.md#function-level-body-read)

## 5. Triage

| Observation | What it narrows down |
| --- | --- |
| No datagram seen | **Inferred.** Check bearer activation, active profile, destination address and port, cloud network rules and host firewall. A packet seen only on 9200 points to the connectionless profile. |
| Handshake only | **Inferred.** Compare the ConnectReply's TID, negotiated SDU and result Ack. Then check whether the form opened, the field retained its typed URI, and the browser sent a new Invoke. |
| Partial body | **Inferred.** Compare the last PSN, GTR/TTR, group Ack and any missing or repeated segments. Check the group cap, total WSP PDU size and incomplete-transfer inactivity limit. **Confirmed in L3.** A former 120-second timeout expired a valid transfer during a long group gap. [SAR timeout evidence](bearer-adapter-results.md#u3-sar-transaction-expiry) |
| Reply not displayed | **Inferred.** A completed receipt narrows the issue to the return path or browser handling. Correlate the Result TID and its Ack, check the XHTML media type, and capture the resulting screen. |

## 6. Receiver limits and validation

**Confirmed in the implementation.** This receiver handles one WSP
session per UDP peer and a bounded set of transactions. It matches
segments by peer, TID and PSN, waits for a complete group, and replays
recent ACKs or a cached Result when a duplicate arrives. It decodes the
Client and Server SDU Size capabilities, the required media values and
the form disposition parameters. It acknowledges Openwave's exact offer
of header code page `0x10` (`x-up-1`) and retains method header bytes as
wire evidence. Other length-delimited capabilities are skipped. The group
size setting is local to this receiver.
[Openwave negotiation and U2 trace](bearer-adapter-results.md#u2-post-connect-follow-up) ·
[Native U3 SAR trace](bearer-adapter-results.md#u3-full-jar-delivery)

**Unsupported.** Missing-PSN NACK generation, retry timers, segmented
outbound replies, WTP concatenation and TID verification exchanges,
other WTP transaction classes for application requests, live group-size
negotiation, WSP resume/suspend/push/redirect, header code-page decoding,
WTLS, connectionless WSP service, and non-UDP WDP bearers. The receiver
does not implement general HTTP or MIME multipart translation. For the
listed unsupported fields and any real handset choices outside the
captured profile, wire values or behavior are **Unknown** in this test.

Run the test-only client against the receiver state machine with:

```text
python -m unittest discover -s tests -p test_wap_reference_receiver.py -v
```

**Confirmed on Windows.** Six receiver unit tests passed. A separate UDP
loopback run of the CLI returned 26 group ACKs and an XHTML Result, saved
the exact 109,046-byte synthetic entity and attachment, and wrote datagram
hex dumps. Linux execution, a physical handset and the emulator were not
run for Task S.

The Task Q staged entity is external to the repository. The segmented
test builds a 109,046-byte entity with a deterministic 108,981-byte
synthetic part and the same 65-byte part offset. It checks the received
entity digest against the synthetic source and compares every part byte.

## Browse a live HTTP origin

`scripts/wap_browsing_gateway.py` accepts the phone's connection-oriented
WAP 1.x GET and fetches the requested page from an HTTP(S) origin. The
gateway listens on loopback. List each origin you want to browse with a
separate `--origin` argument, including its scheme and port when the port
is nonstandard. Relative links stay within their origin. Links and redirects
to a different origin require that origin in the list.

For example, if you are serving WML on a local HTTP server at port 8080,
start the gateway from the repository root in a separate terminal.

```powershell
python -u scripts/wap_browsing_gateway.py --origin http://127.0.0.1:8080
```

1. In the OT-756 window, select **Internet → Enable Internet**.
2. Open the phone's native WAP browser and enter the page's HTTP URL, such
   as `http://127.0.0.1:8080/index.wml`. If the connection establishes before
   the page is requested, open the URL again. The headless browsing check
   makes this follow-up request automatically when the first establishes
   WSP without sending a method.
3. Look for the gateway's `WSP Get` and `HTTP GET` entries. The latter
   shows the upstream status alongside the resulting WSP size.

For a separate WAP 1.x gateway, open **Internet → WAP gateway…** and enter
its DNS name or numeric IP address and UDP port. Select **Allow remote gateways**
if needed. Choose **Probe** to send one WTP Invoke with WSP Connect from a
temporary UDP socket. A matching, complete ConnectReply confirms that the
gateway answered the handshake. Ogygia acknowledges the reply and sends
Disconnect. A timeout leaves the cause unknown. Choose **Save** to remember
the endpoint and the non-loopback setting across Ogygia restarts. If Internet
was already enabled, reopen the page to start a session at the new address.
Internet starts off by default. The dashboard's **Launch settings…** can
enable it at startup and edit the same saved gateway.

Use `--wap-udp-adapter HOST:PORT` to override the saved gateway for one
launch. Add `--allow-nonloopback` for a gateway outside loopback. Headless
mode uses the command-line setting and opens the connection at startup
when the adapter flag is present.

The Python browsing gateway forwards GET, supports redirects and negotiates
up to 4,093 bytes per WSP reply in a single loopback datagram. It preserves
the supplied WML, compiled WML, XHTML, HTML and supported image bytes.
Larger replies produce a gateway error. An external gateway can supply
additional WAP behavior. The upload-conformance receiver in the earlier
sections continues serving its built-in pages and saving test uploads.
[WSP codes used by the gateway](https://www.kannel.org/download/1.4.5/gateway-1.4.5.tar.gz) ·
[Native WML verification](bearer-adapter-results.md#live-wml-browsing)

### Kannel comparison

**Not run.** The Windows test host had no runnable bearerbox/wapbox,
Docker, or installed WSL distribution. Kannel 1.4.5 source was used for
wire-format inspection. Group size 3 and multipart handling in a running
Kannel fixture remain **Unknown**. The existing lab uses a controlled
HTTP origin. For a separate loopback comparison, adapt the following
sketch with a loopback origin on port 8080. Every directive below is
**Unverified** for this test. [Existing Kannel lab](../../../examples/ot756-wap-lab/README.md)

```text
group = core                           # Unverified
admin-port = 13000                     # Unverified
admin-interface = "127.0.0.1"           # Unverified
admin-password = "<local test value>"  # Unverified
wapbox-port = 13002                    # Unverified
wdp-interface-name = "127.0.0.1"        # Unverified
http-proxy-host = "127.0.0.1"           # Unverified
http-proxy-port = 8080                 # Unverified

group = wapbox                         # Unverified
bearerbox-host = "127.0.0.1"            # Unverified
smart-errors = false                   # Unverified
```
