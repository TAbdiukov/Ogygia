# OT-756 WAP upload lab

This lab runs Kannel 1.4.5 with a local HTTP origin for the F0 and F2 form
tests on stock TH42V-3EALRU1. The phone needs a working packet-data bearer
with a route to the Docker host's UDP port 9201. A physical handset and
bearer are required for the live test. The L3 emulator has no packet-data
bearer. See the [Openwave findings](../../docs/devices/alcatel-ot756/openwave-file-input.md#function-level-body-read).

Kannel receives connection-oriented WSP over WTP and issues HTTP requests
to the lab origin. Its upstream proxy is the origin itself, which serves
only the lab URLs and does no forwarding. The gateway's administrative and
inter-box ports are unpublished. Keep the WAP listener on loopback for
local setup, or bind it to an interface reachable only by the authorized
lab bearer. The default port and proxy arrangement are documented by Kannel.
[Kannel configuration guide](https://kannel.org/download/1.4.5/userguide-1.4.5/userguide.html)

## Start the stack

Use Docker Compose with Linux containers. From the repository root in PowerShell:

```powershell
$env:WAP_EVIDENCE_DIR = Join-Path (Get-Location).Path 'captures/ot756-wap-lab'
New-Item -ItemType Directory -Force $env:WAP_EVIDENCE_DIR | Out-Null
# For a live test, set WAP_BIND_IP to the Docker host's reachable lab IPv4 address.
# Its default is 127.0.0.1. Keep the same environment in the capture terminal.
Set-Location examples/ot756-wap-lab
docker compose config -q
docker compose up --build --wait
docker compose logs --tail 30 bearerbox wapbox origin
curl.exe --fail http://127.0.0.1:8080/healthz
```

`WAP_HTTP_PORT` can change the host-side HTTP smoke-test port. The handset
uses the WAP profile's gateway IPv4 address and UDP port 9201, with the
connection-oriented WAP mode and a working APN. The handset's page URLs
below stay the same across host addresses. Kannel sends them directly to
the local origin through the configured HTTP proxy. No public DNS entry
for `wap-origin.test` is needed.

## Capture the WSP/WTP exchange

In a second PowerShell terminal with the same Compose directory and evidence
folder, start this before opening the browser. Use a fresh WSP session so
the capture includes Connect and ConnectReply.

```powershell
$pcap = 'ot756-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.pcap'
docker compose run --rm --no-deps capture -w "/evidence/$pcap" 'udp port 9201'
```

The capture service uses the bearerbox network namespace and records both
directions with full packet lengths. Press Ctrl+C when the trials finish.
Keep capture files and receipts outside commits. They may contain device
identifiers and attachment data.

## Run the controls and JAR test

| Case | Open on the handset | Submit | Expected at the origin |
| --- | --- | --- | --- |
| F0 | `http://wap-origin.test:8080/F0.XHTML` | Leave the defaults and select Send. | URL-encoded fields including `marker=F0` and `note=probe`. |
| Small multipart control | `http://wap-origin.test:8080/F2-small.XHTML` | Edit the File **text field**, type `file:/UD/HTML/F0.XHTML`, confirm, then select Send. | All 783 fixture bytes. The original L3 staged entity was 828 bytes. |
| F2 JAR | `http://wap-origin.test:8080/F2.XHTML` | Edit the same text field, type `file:/UD/JAVA/A5173381.JAR`, confirm, then select Send. | All 108,981 factory JAR bytes. The original L3 staged entity was 109,046 bytes. |

For the small control, copy the exact
[F0.XHTML fixture](../../fixtures/openwave-forms/F0.XHTML) to `/UD/HTML`
using the handset's available file-transfer method. F0's URL-encoded
control needs no local attachment. The large case assumes the factory
JAR is still at its original path. Enter the file URI in the text editor
because the stock companion button has no chooser. The served forms use
the repository fixtures with only their form actions rewritten.
[F0 and F2 firmware observations](../../docs/devices/alcatel-ot756/openwave-forms-l3.md)

Record the handset display, case, and UTC time of each submit. In
Wireshark, start with `udp.port == 9201` and inspect the WSP and WTP layers.
For each case record
Connect/ConnectReply, the accepted Server SDU Size, POST and reply, and
for F2 the WTP transaction ID, segment sequence, ACKs or aborts and any
reassembly error. The large staged entity plus WSP framing must fit the
accepted SDU. WTP segmentation/reassembly and HTTP multipart translation
are separate observations.
[Wireshark WSP fields](https://www.wireshark.org/docs/dfref/w/wsp.html),
[Wireshark WTP fields](https://www.wireshark.org/docs/dfref/w/wtp.html)

## Verify the origin receipt

Each submitted HTTP body has its own directory under `uploads` in the
evidence folder. The origin logs its ID and writes `body.bin` and
`receipt.json`, plus `part.xhtml` or `part.jar` when a part can be decoded.
Keep failed receipts as well. The verifier accepts the original binary WAP
multipart format and the HTTP multipart format produced by Kannel.

```powershell
docker compose logs --tail 30 origin
$captureId = '<F2 capture ID from origin log>'
docker compose run --rm --no-deps origin verify "/evidence/uploads/$captureId"
Get-FileHash -Algorithm SHA256 (Join-Path $env:WAP_EVIDENCE_DIR "uploads/$captureId/part.jar")
docker compose logs --no-color --timestamps bearerbox wapbox origin |
    Set-Content -Encoding utf8 (Join-Path $env:WAP_EVIDENCE_DIR 'services.log')
docker compose down
```

The required F2 SHA-256 is
`b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`.
The verify command re-extracts the part from the raw HTTP body, compares it
with the saved part, and checks both length and SHA-256. It exits 2 on
failure. Compare the hash of the extracted JAR with the expected JAR hash.
Kannel can change multipart boundaries and headers, so the translated HTTP
body can differ from the staged L3 entity even when the JAR is exact.

## Interpret the result

- A matching F0 receipt shows that the bearer and gateway can carry a small
  POST to the origin.
- A matching small multipart receipt checks the file loader and gateway
  multipart handling without requiring a large segmented transaction.
- An F2 pcap with a correlated matching JAR receipt establishes delivery for
  that handset, profile, and gateway. A pcap without an origin receipt
  leaves delivery unresolved. Use the last Connect, POST, ACK, abort or
  origin event to identify where progress stopped.

The packet capture shows wire behavior. Internal latch and refill branches
still require a correlated passive firmware trace.
