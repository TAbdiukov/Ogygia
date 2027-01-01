# OT-715 WAP startup and public-site validation

## Scope and inputs

The supported KK188451 image already has a working native WSP 1.0/compiled-WML
route through the opt-in UDP adapter. Its previous blanket “unsupported” label
was stale. Fresh storage selects a carrier profile whose homepage is
`http://wap.monternet.com`; a public gateway returned HTTP 403 for that URL.
Preparing a usable guest profile belongs to the existing Optimization Slider.

The 2027-01-01 headless checks used CPython 3.15 with `PYTHON_JIT=1`, deterministic
timing, the local test SIM and the original external 6,291,456-byte image:
SHA-256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The starting repository revision was `7405d945`, with the startup/profile and
validation changes described here. Firmware, NOR, wire logs and LCD captures
remain external inputs and outputs.

## Native observations

The original UI task reaches startup boundary `0x03DE0D28` from `0x03DAD699`.
The existing guarded startup operation runs the native record APIs on that
task's stack and restores its saved registers, CPSR and scratch bytes. The
partial reader `0x03C127D0` and writer `0x03C12990` take selector, buffer,
byte count and record offset in R0–R3. Native filesystem work owns NOR writes.

| Field | Record, offset and exact byte count | Factory value | Optimized value |
| --- | --- | --- | --- |
| Active profile | `0x910A + 0`, 1 byte | 0 (Profile 1) | 0 (Profile 1) |
| Profile 1 GSM availability | `0x910E + 1`, 1 byte | 1 | 0 |
| Profile 1 GPRS availability | `0x910E + 0x13F`, 1 byte | 1 | 1 |
| Profile 1 homepage | `0x9108 + 0`, 100 bytes | `http://wap.monternet.com`, zero-padded | `http://gtrxac.fi/`, zero-padded |
| Profile 1 gateway | `0x910F + 0`, 13 bytes | `02 23f1 0a0000ac 23f1 0a0000ac` | `02 23f1 7f000001 23f1 7f000001` |

The native GPRS/GSM menu and the registration code at `0x03E62072` identify
the availability bytes. The profile stride is `0x1EF`. The homepage stride is
100 bytes; native edits use either narrow text or `80`-prefixed UTF-16BE.
The gateway row contains the address count and two big-endian port/IPv4 pairs.
[Earlier record and bearer evidence](wap-transport-recon.md#profile-records)

Cold firmware runs read the factory values, apply the preset, commit phone
storage and open the native browser. A separate cold boot uses only that NOR
with **No action** and fetches the preset homepage again. Against the loopback
receiver, both boots draw **WML check / First card. Next card** with the same
100×132-pixel crop SHA-256:
`7434f9aeb96825544100cd801fbb77f8fa14d98801d92f483971741ad5ae9a9b`.
The crop omits the status-bar clock. Another cold boot with original defaults
reads back the optimized bytes before restoring the managed factory values.

## Virtual compatibility policy

Optimized startup selects Profile 1 and GPRS only. It replaces an empty or
factory homepage and an empty or factory gateway. Configured homepage and
gateway values remain intact, as do all four other profiles, APN, credentials,
security settings and unrelated browser fields. The regression checks the
unchanged bytes and both narrow and wide homepage representations. Original
defaults restore only the fields listed above. First-startup, every-startup,
No action and read-only-storage rules are the existing slider rules.

`127.0.0.1:9201` is a guest placeholder. **Internet → WAP gateway…** selects
the actual host UDP endpoint, and **Enable Internet** opens it independently.
The existing bridge substitutes for the GPRS bearer and forwards datagrams
unchanged. It supplies no radio registration, carrier credentials or cellular
service. The guest WTP/WSP stack, markup parser and display remain native.

## Public sites

### Static gateway compatibility

`GatewayPreset.ot715_compatible` records `True`, `False` or `None` (unverified).
The retained verdicts live in
[`phoneemu.wap_compatibility`](../../../src/phoneemu/wap_compatibility.py).
Endpoint normalization and table lookup perform no DNS or network I/O.
Directory cache reads and refreshes recompute the field from those project
facts rather than accepting an outdated cached verdict or inferring one from
the provider's service description.

The three 15pmm01 endpoints are verified compatible. No retained handset
failure currently justifies labelling one of them incompatible; the Lite
Hutch3G result is a site/gateway failure. Other endpoints, including arbitrary
loopback services and the invite-only gateway, remain unverified.

Both the phone's Internet gateway editor and the Dashboard's OT-715 launch
settings show these states in their lists and for the selected endpoint.
An incompatible endpoint is labelled in amber in the list and remains
selectable and saveable. The verdict is scoped to OT-715; switching the
Dashboard to another device removes its OT-715 label. The existing manual
Probe action remains independent.

### Page checks

The supplied HTTP roots were checked with the native Alcatel user-agent.
All five responded with WML or a redirect to WML. A gateway must compile that
text for the OT-715; the firmware rejects text WML at its media decoder.

The headless validator cold-reboots with committed NOR between sites and
enters URLs through the original keypad and opt-in native text routines.
It records the actual GET, WSP status and media type, native compiled-WML
decoder at `0x03E929D8`, WBXML parser at `0x03EB8A54`, and the LCD frame.
Internal address-screen WML does not establish a network-page parse. A
compiled gateway error page also does not count as a successful site.

| Requested root | Gateway observation |
| --- | --- |
| [gtrxac.fi](http://gtrxac.fi/) | WAP Lite returned successful compiled WML and the browser displayed the page and fetched its WBMP logo. |
| [wap.ad](http://wap.ad/) | WAP Lite returned successful compiled WML and the browser displayed the page with its inline input field. |
| [Bs0Dd](http://wap.bs0dd.net/) | WAP Lite returned successful compiled WML and the browser displayed the Bs0Dd WAP language selection with English. |
| [UltraATA](http://wap.ultraata.net/) | WAP Lite returned successful compiled WML and the browser displayed ATA Database and its URL input. |
| [Hutch3G](http://wap.hutch3g.eu/) | The standard WAP Gateway returned the root redirect (`0x32`). The native browser followed it to `/index.wml`, received successful compiled WML (`0x20`) and fetched `/img/title/logo.wbmp`. WAP Lite and Extra Lite returned Bad Gateway (`0x62`). |

These results concern the requested starting pages. Downloads, submitted
forms, every linked page and complete WTP segmentation are outside this check.
Public-site and gateway availability can change.

## Reproduction and retained validation

```powershell
$env:OT715_FIRMWARE = 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
$env:PYTHON_JIT = '1'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_ot715_startup_settings.py tests/test_ot715_wap_firmware.py tests/test_ot715_wap_udp.py tests/test_ot715_wap_window.py

# Visits all five supplied roots, starting with fresh phone storage.
.\.venv\Scripts\python.exe scripts/validate_ot715_wap.py --firmware $env:OT715_FIRMWARE --output C:\captures\ot715-wap --gateway 91.216.248.124:9201 --allow-nonloopback

# Check another preset or repeat one site using the committed NOR.
.\.venv\Scripts\python.exe scripts/validate_ot715_wap.py --firmware $env:OT715_FIRMWARE --output C:\captures\ot715-hutch --nvram C:\captures\ot715-wap\phone.nv --gateway 176.103.221.33:9201 --allow-nonloopback --site http://wap.hutch3g.eu/
```

`sites.json`, per-site `wap-udp.jsonl`, native diagnostic reports and LCD PNGs
are written beneath the selected output directory. A nonzero exit can mean a
gateway/site error, a budget limit or a navigation diagnostic; inspect the
retained evidence before interpreting it as an emulator failure.

The focused suite passed **170 tests and 12 subtests**, with no failures or
skips. It included the native startup/NOR round trip, loopback browsing and
NOR-only cold reboot, shared window/slider controls, device definitions and
WAP transport/receiver checks. Its log is retained at
`C:/tmp/ot715-wap-work/pytest-final.log`. Public-site captures and wire evidence
are under `C:/tmp/ot715-wap-work/sites-media/` (WAP Lite) and
`C:/tmp/ot715-wap-work/hutch-primary/` (standard gateway). Lite's Hutch3G
failure is retained separately from the standard gateway's success.
After tightening the network-media condition, both firmware browser tests
passed again in 119.16 seconds; the strengthened transaction-ID/image summary
test also passed. These reruns overlap the focused suite rather than adding
distinct firmware scenarios. Their logs are retained as
`C:/tmp/ot715-wap-work/pytest-media-final.log` and the isolated wire-test output.

Earlier navigation-driver attempts stopped when a site focused an inline
form, or captured the address screen before network rendering finished.
Those attempts do not establish full-site rendering. An initial unit-test
process hit a Windows permission error cleaning the shared pytest temporary
directory; the rerun with an isolated temporary directory passed.

The full multi-device firmware regression and packaged builds were not run
for this Python startup/profile change.

The static-compatibility follow-up builds on `122c5788` and passed **150 tests**
with all five external firmware inputs configured, with no failures or skips,
in 6.40 seconds.
The checks cover static compatible/incompatible/unverified states, absence
of DNS and sockets during classification, cache refresh and older-cache
readback, selectable incompatible entries, phone-menu and Dashboard rendering
at narrow and wide sizes, model switching, shared WAP controls and firmware
library/media routes. Incompatible test entries are synthetic fixtures, not
claims about additional public gateways. The initial UI-only run passed
103 tests and skipped 11 requiring firmware; the configured rerun covers them.
The log and headless SDL screenshots are retained under
`C:/tmp/ot715-wap-work/pytest-compat-checked/` and
`C:/tmp/ot715-wap-work/pytest-compat-ui/`, with the final console log at
`C:/tmp/ot715-wap-work/pytest-compat-checked.log`.
