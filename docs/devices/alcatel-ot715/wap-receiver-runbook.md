# OT-715 terminal WAP receiver

## Wire evidence

The receiver serves fixed ASCII WML 1.1 cards and a form over connection-oriented
WSP. Task V3 used software clients on loopback. Physical browser compatibility,
including for browsers advertised as WAP 1.2.1, is **Unknown**.

| Item | Label | Basis |
| --- | --- | --- |
| WAP-191 identifies WML | Confirmed | The repository records the WML 1.3 document identifier. The offline Kannel 1.4.5 copy also cites the WAP-191 WML family in `gw/wml_definitions.h`. [Repository reference](../alcatel-ot756/openwave-wmlscript-file-access.md) |
| Exact WAP-192 document identifier for WBXML | Unknown | The offline sources used here supply WBXML format and token tables. The original document identifier and edition were unavailable for verification. |
| WML 1.1 public identifier `0x04`, WBXML 1.1 version byte `0x01`, and US-ASCII charset `0x03` | Confirmed | Offline Kannel `gw/wbxml_tokens.def`, `gw/wml_compiler.c` header writer and version table, and `wap/wsp_strings.def`. |
| WBXML page-zero elements and attributes, `STR_I`, `END`, and `EXT_T_2` for the unescaped form variable | Confirmed | Offline Kannel `gw/wml_definitions.h`, `gw/xml_definitions.h` and `output_variable` in `gw/wml_compiler.c`. The fixture encodes the variable with a string table offset. |
| WSP media short-integers `0x88` for `text/vnd.wap.wml`, `0x94` for `application/vnd.wap.wmlc`, `0x92` for `application/x-www-form-urlencoded` | Confirmed | Offline Kannel `wap/wsp_strings.def`. Source files were used for inspection. |
| WSP, WTP and WDP basis | Confirmed | The existing receiver runbook records WAP-230, WAP-224 and WAP-259 and the wire fields cross-checked against Kannel and Wireshark. Task V2 confirmed the OT-715 ROM's WSP 1.0 Connect and WTP version 0. [Transport sources](../alcatel-ot756/gateway-test-runbook.md#scope-and-sources) · [OT-715 ROM evidence](wap-bearer-boundary.md#v24-wtp-and-wsp-receiver-profile) |

The WML public identifier is paired with a reserved `example.invalid` system
identifier. The encoder reads the checked-in fixtures locally. The receiver
opens a UDP listener and replies to the sending peer. It performs no origin
fetch or DNS lookup. A non-loopback bind requires `--allow-nonloopback`.

## Select a receiver profile

| Setting | OT-715 | OT-756 | Label |
| --- | --- | --- | --- |
| WSP version | Require `1.0`. | Accept any `1.x` minor version as before. | Confirmed |
| SDU capabilities | ROM offer defaults are 8,000 bytes each. The receiver caps Server SDU at 8,000 and Client SDU at 1,200 before applying the peer's offer. | Receiver defaults are 309,248 bytes server and 1,200 bytes client. | Confirmed |
| Other peer capabilities | Log the observed protocol options, Method MOR and Push MOR alongside the ROM values `0xB0`, `3` and `1` when the peer sends them. ConnectReply only negotiates SDU sizes. | Existing SDU-only reply. | Confirmed |
| OT-715 SAR policy | Use SAR off with local group size 1 based on the traced WTP path. | | Inferred |
| OT-756 SAR policy | | SAR on with groups of three. | Confirmed |
| OT-715 factory UDP port | The initial loopback test uses the conventional connection-oriented port 9201. The factory value is open. | | Unknown |
| Bundled listener port and default media | 9201 and text WML. | 9201 and the existing XHTML upload fixture and receipt. | Confirmed |

The [OT-715 profile](../../../profiles/ot715.json) holds the baseline and its
evidence labels. Running with the default [OT-756 profile](../../../profiles/ot756.json)
preserves the existing XHTML and multipart exchange. `--port`, `--group-size`
and `--server-sdu-size` override the corresponding profile values.

**Confirmed.** The emulated KK188451 browser renders `application/vnd.wap.wmlc`
and rejects `text/vnd.wap.wml` in the inbound content-type decoder. For the
Ogygia Internet menu, use a copy of the profile with `default_content_type`
set to `application/vnd.wap.wmlc`. [ROM and W2 evidence](wap-transport-results.md#text-wml-rejection)

```powershell
$profile = Get-Content -Raw profiles/ot715.json | ConvertFrom-Json
$profile.default_content_type = 'application/vnd.wap.wmlc'
$compiledProfile = Join-Path $env:TEMP 'ogygia-ot715-wmlc.json'
$profile | ConvertTo-Json -Depth 5 | Set-Content -Encoding ascii -LiteralPath $compiledProfile
python -u scripts/wap_reference_receiver.py --profile $compiledProfile --output captures/ot715-wmlc --hex-dumps
```

For a text WML comparison, stop the compiled receiver and start a fresh
session with the bundled profile.

```powershell
python -u scripts/wap_reference_receiver.py --profile profiles/ot715.json --output captures/ot715-wml --hex-dumps
```

## Handset conformance check

**Inferred setup.** If a physical handset is available, use a lab bearer and
a receiver address the test handset can reach on a machine you control.
Use `--bind` with that numeric address and `--allow-nonloopback`. Set the
handset's gateway to that address and UDP port 9201, choose a local test
APN and plain connection-oriented WSP over GPRS. The exact OT-715 handset
menu labels, factory profile values and editable SAR controls are **Unknown**.

1. Open `http://origin.test/`. Record the first card and whether **Next card**
   moves to the second card within the deck.
2. Select **Open form** or open `http://origin.test/form` directly. Enter
   `Hi there+` and activate **Send**. The WML action posts `message` to
   `http://origin.test/submit`. The receiver logs the decoded ordered field
   pairs and returns the fixed **Form received** deck in the selected media.
3. Record the handset firmware, exact profile labels and settings, LCD text,
   run time, request URLs, negotiated SDUs, WTP TIDs, reply media and lengths,
   Result acknowledgments, and the decoded field log. Repeat from a fresh
   session in compiled mode and compare the two LCD and form results. Retain
   logs and datagram dumps outside commits.

## Limits and validation

**Confirmed host checks.** Both supplied decks and the acknowledgement
round-tripped through the encoder and an independent fixture decoder. Both
encodings passed a CLI loopback exchange covering Connect, two GETs, the
decoded POST log, and the acknowledgement deck. All six original receiver
tests passed unchanged as part of 28 focused host tests. No physical handset
check or emulator run was performed.

The receiver implements fixed fixture routes, ASCII urlencoded bodies up to
1,024 bytes and 16 fields, and a small WBXML encoder for the fixture vocabulary.
General WML compilation, DTD validation, charset conversion, segmented
outbound results, WTP retransmission timers, missing-PSN NACKs, WTP
concatenation and TID verification, WSP push, suspend, resume, redirects,
header code pages, WTLS, connectionless WSP and non-UDP bearers remain outside
the receiver. [Existing receiver limits](../alcatel-ot756/gateway-test-runbook.md#6-receiver-limits-and-validation)
