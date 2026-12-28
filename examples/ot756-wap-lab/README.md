# OT-756 WAP upload lab

This lab runs Kannel 1.4.5 with a local HTTP upload origin and a separate
file browser for stock TH42V-3EALRU1 form tests. A physical handset needs
a packet-data route to the Docker host's UDP port 9201. The emulated
OT-756 can connect its native WAP stack to a WAP gateway through the host
Internet toggle. **Confirmed in L3.** The separate terminal receiver
saved the full factory JAR and returned a displayed receipt.
**Unknown.** Multipart interoperability with Kannel and HTTP forwarding
to this lab's origin. [OT-756 gateway setup](../../docs/devices/alcatel-ot756/gateway-test-runbook.md#browse-a-live-http-origin) ·
[Native terminal delivery](../../docs/devices/alcatel-ot756/bearer-adapter-results.md#u3-full-jar-delivery)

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

`WAP_HTTP_PORT` can change the host-side HTTP smoke-test port. Open the
read-only file browser at `http://127.0.0.1:8081/`
(`WAP_LIBRARY_PORT` overrides the host port). The handset
uses the WAP profile's gateway IPv4 address and UDP port 9201, with the
connection-oriented WAP mode and a working APN. The handset's page URLs
below stay the same across host addresses. Kannel sends them directly to
the local origin through the configured HTTP proxy. No public DNS entry
for `wap-origin.test` is needed.

## Develop without Docker

Run the HTTP origin and customer browser from the repository root using
Python 3.11 or newer. These commands use the standard library. Run the
first two in separate PowerShell terminals. Both use the same evidence
directory.

```powershell
python -u examples/ot756-wap-lab/upload.py serve --fixtures fixtures/openwave-forms --evidence captures/ot756-wap-lab
python -u examples/ot756-wap-lab/library.py --evidence captures/ot756-wap-lab
```

Open `http://127.0.0.1:8080/upload.xhtml` to test the form and
`http://127.0.0.1:8081/` to browse customers. For the native development
servers, Ctrl+C stops each foreground command. This workflow exercises
HTTP and storage directly. A live WAP test still needs the gateway and
packet-data bearer.

## Pre-upload the sample fixtures

From the repository root, run the seeder against the running HTTP origin.
It sends each original XHTML fixture as a multipart attachment and prints
the capture ID returned by the server. Repeating the command creates new
upload events. Search for `Ogygia-Fixture-Seed` in the customer browser to
find the files and their HTTP metadata.

```powershell
python examples/ot756-wap-lab/upload.py seed --fixtures fixtures/openwave-forms
```

Append `F0.XHTML` to seed only that attachment. You can also run the seeder
inside the Compose origin. From the lab directory, this starts the stack
and uploads F0. Port overrides let it run alongside the native development
servers. Browse the Compose customer UI at `http://127.0.0.1:8083/`.

```powershell
$env:WAP_HTTP_PORT = '8082'; $env:WAP_LIBRARY_PORT = '8083'; docker compose up --build --wait; if ($LASTEXITCODE -eq 0) { docker compose exec -T origin python /lab/upload.py seed --fixtures /fixtures F0.XHTML }
```

## Upload and browse files

Open `http://wap-origin.test:8080/FHUB.XHTML` on the handset for the
fixture menu. F0 and F2–F7 are served from the authored files. F7 keeps
its original local-file GET action. The served copy of F5 uses XHTML and
drops the probe script and submit hook. The fixtures on disk stay available
for exact-byte tests.

For a regular upload, open `http://wap-origin.test:8080/upload.xhtml`.
Enter the guest file URI in Openwave's File text field, confirm it, and
submit. The form requires no scripts, cookies, or sign-in. A desktop
browser can upload at `http://127.0.0.1:8080/upload.xhtml`. For a
command-line upload to the same endpoint:

```powershell
curl.exe --fail -F 'f=@C:/path/to/local-file.bin' http://127.0.0.1:8080/upload
```

The XHTML receipt includes a **Back** link to the form that submitted it.
The fixture pages and general upload form have bottom links back to the
fixture menu. The menu's **Back** link opens the general upload form.

Open the separate customer browser to see uploads grouped by client. Select a customer,
search by IP, user agent or filename, and open **Request details** for all
headers and the JSON receipt. Downloads are attachments. The viewer has a
read-only evidence mount and is published on loopback only. Older receipts
without customer metadata appear under **Earlier captures**.

Each event records the ordered HTTP headers the origin received, including
duplicates, the User-Agent, the direct HTTP peer, the observed client IP,
and WAP session data when available. Only the configured `wapbox` peer
can supply the client IP via `X-WAP-Network-Client-IP`. The user grouping
is derived from the observed IP, User-Agent and optional UA profile.
It is a correlation key. Shared NAT, device resets and IP changes can
merge or split groups. Kannel can rewrite headers, so the receipt reflects
the HTTP request it delivered. Keep this evidence private. Its headers
and form fields can contain credentials and identifiers.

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
because the stock companion button has no chooser.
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

Each upload event has its own directory under `uploads` in the evidence
folder. The origin logs its ID and writes `receipt.json`, the received
`body.bin` when available, and separate files for decoded attachments.
Original names and per-file SHA-256 hashes are recorded in the receipt.
The first F2 and small-control attachments retain the convenience names
`part.jar` and `part.xhtml`. Valid files are stored even when a fixture
hash differs. The verifier accepts the original binary WAP multipart
format and the HTTP multipart format produced by Kannel.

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
