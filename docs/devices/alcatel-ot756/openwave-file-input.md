# Openwave file inputs on the Alcatel OT-756

Openwave 6.2.2.6.i.1.110 in TH42V-3EALRU1 recognizes `type="file"`. The stock
code builds a text element and a companion button whose chooser hook returns
immediately. The multipart builder skips an empty file value. A nonempty
value that resolves through the local loader can contribute a filename,
MIME type and file bytes. **Confirmed in L3.** The loopback receiver saved
the exact XHTML and factory JAR attachments as binary WAP multipart.
[Upload route findings](openwave-upload-route-findings.md) ·
[U3 wire evidence](bearer-adapter-results.md#u3-full-jar-delivery)

## Static findings

**Confirmed** means visible in the verified ROM or explicitly attributed to earlier L3 evidence. **Inferred** describes the expected behavior of a fixture. **Unknown** marks an unresolved branch or observation.
The external image SHA-256 is `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`. ROM addresses use base `0x03000000`. Task K used static inspection only.

### K1. Document dispatch

**Confirmed.** Built-in MIME rows at `0x03F8064C` have stride `0x24`, MIME pointer at `+0`, flags at `+0x0C`, alias at `+0x10` and the Thumb callback at `+0x14`.

| Class | MIME | Row | Callback entry |
| ---: | --- | --- | --- |
| 29 | `text/vnd.wap.wml` | `0x03F80A60` | `0x03EB4B50` |
| 18 | `application/vnd.wap.xhtml+xml` | `0x03F808D4` | `0x03EB4B50` |
| 19 | `application/xhtml+xml` | `0x03F808F8` | `0x03EB4B50` |
| 26 | `text/html` | `0x03F809F4` | `0x03EB4B50` |
| 16 | `application/vnd.wap.wmlc` | `0x03F8088C` | `0x03EB4DAC` |

**Confirmed.** All five rows have flags `2`. The four source types enter `0x03EB331C` with the same mode (`r0=0` at `0x03EB4B60`), compile via `0x03F62574`, and return class 16 on success at `0x03EB4B6A`. HTML and XHTML-MP share the compiled form classifier, renderer and action path described below. WML source shares the entry and compiled representation, with WML's own `go` and `postfield` markup.

**Confirmed.** `file:` lookup at `0x03EF12CC` uses local MIME classification at `0x03EF1964`. Earlier L3 lookup returned class 26 and exact bytes for `file:/UD/HTML/FX.XHTML`. The XML prolog and DOCTYPE are in the body and cannot select a different MIME-table callback. **Unknown.** Whether declarations inside that common compiler change acceptance or normalization for a particular page. [Earlier L3 lookup](openwave-jar-guest-save.md#task-e-openwave-lookup)

### K2. Input-type decoding

**Confirmed.** Element dispatch at `0x03EC23E0` uses named rows at `0x03F7DF5C` and compiled token rows at `0x03F7E396`. The `input` row at `0x03F7E0A4` and WML token `0x2F` both map to base kind `0x1B`. The shared classifier at `0x03F3FFC8` reads attribute `0x70` and compares case-insensitively against a packed keyword block referenced at `0x03F4015C`.

| `type` value | ROM string | Decoded kind |
| --- | --- | --- |
| `text`, omitted or unrecognized | Default branches at `0x03F40004` and `0x03F400BE` | `0x1B` |
| `password` | `0x03F7E7A8`, editor check at `0x03F2BA6E` | `0x1B` with password masking |
| `checkbox` | `0x03F7E608` | `0x1D` |
| `radio` | `0x03F7E614` | `0x21` |
| `button`, `image`, `submit` | `0x03F7E61C`, `0x03F7E624`, `0x03F7E62C` | `0x23` |
| `reset` | `0x03F7E634` | `0x22` |
| `hidden` | `0x03F7E5B0` | `0x1E`, or `0x09` when disabled |
| `file` | `0x03F7E63C` | `0x24` at `0x03F400AE` |
| `phonenum` | `0x03F7E644` | `0x25` |

**Confirmed.** This is the full set of string comparisons on the `input` kind branch, plus the separate password test. `file` is present. The WML attribute vocabulary at `0x03FA5A84` has `type=text` and the literal spelling `type=pasword`. The compiler vocabulary at `0x03FBFC00` includes `type=password` and `type=text`. **Unknown.** Which out-of-grammar `type` values each source syntax preserves through compilation.

### K3. Focus, activation and picker hooks

**Confirmed.** Focus scan `0x03EB8718` records the current element, tests its focusability at `0x03EB88A4`, and uses further eligibility checks at `0x03F290FC`. Activate key `0xD4` reaches `0x03EB9398` from `0x03EB81E0`. The selected kind then controls the action.

| Kind | Focus and activation |
| --- | --- |
| `0x1B` text and password | Focusable unless disabled. `0x03EC1800` calls `0x03F2A96C` to toggle the native text editor. Editing keys reach `0x03F2A3F4`. |
| `0x1D` checkbox, `0x21` radio | Focusable when enabled. `0x03EC184A` toggles selection state. |
| `0x22` reset | Enabled activation at `0x03EB95D2` calls the form reset at `0x03EB74AC`. |
| `0x23` button, image, submit | Uses the activation action returned at `0x03EC187E`. The action can submit the form. |
| `0x1E` hidden, `0x09` disabled/omitted | No interactive focus or editor. |
| `0x24` file | Layout `0x03F5A73A` preserves the original kind and calls the constructor twice, at `0x03F5A760` and `0x03F5A7A4`, for a `0x1B` text element and a `0x1C` button. Missing `name` disables focus at `0x03EC015A` and the corresponding button path. The text element uses the text activation path. The button takes the file branch at `0x03EB94DA`. |
| `0x25` phonenum | Layout `0x03F5A770` constructs the same two element kinds in reverse order. The editor has a phone-mode check. The button calls `0x03E75126` at `0x03EB95A6`. That hook returns immediately. |
| `0x45` select | Separate from `input`. Keys reach `0x03F2A9C0`. Activation at `0x03EC17CA` calls the popup route `0x03F2B918`. Presentation checks at `0x03F5AE70` recognize `popup`, `spin`, `radio` and `list`. These are browser option controls. |

**Confirmed.** The file-button call at `0x03EB959A` passes an identifier, value and `accept` to `0x03E75124`, whose entire body is Thumb `bx lr`. The `device:picker` route at `0x03F58AC0` calls the same hook. The result handler calls `0x03E75120`, which returns zero. The direct call and return paths have no branch to an MMS attach, wallpaper, ringtone or gallery selector. The known `internal:mms` handler at `0x03F379A8` delegates to `0x03ED121C` on a separate route. **Unknown.** Other browser routes into those phone menus. [Separate MMS route](openwave-jar-guest-save.md)

### K4. Submission and transport boundary

**Confirmed.** Action preparation at `0x03EFC1A8` calls the attribute scanner at `0x03EEBED0`. It accepts `href` or `action`, compares `method` with `post` case-insensitively at `0x03EEBF38`, and otherwise uses the GET branch. It compares `enctype` with `multipart/form-data` at `0x03EEBFDE` or accepts the compiled WML equivalent. `0x03EEC026` clears multipart for GET. The ordinary POST content-type default is `application/x-www-form-urlencoded` at `0x03FA9FB4`. `text/plain` and other `enctype` strings take the ordinary branch in this scanner. GET passes the encoded fields to the URL resolver at `0x03EF0760`.

**Confirmed.** Widget collector `0x03EBF078` calls `0x03F2B384`. It requires a `name` for input pairs. The text side of a file control carries bit 3 (`0x03EF84DE`, read at `0x03F2B456`). The pair collector at `0x03F2AD10` writes `name=value` pairs and, when requested, a parallel vector with `f` for file values and `n` for ordinary values. `0x03EEC1FC` builds from compiled `postfield` children or a collected pair buffer and calls `0x03F48090` per field.

| Builder path | Output |
| --- | --- |
| URLencoded at `0x03F48268` | Joins `name=value` with `&`. This branch treats a collected file value as a string. An included empty value is `upload=`. |
| Ordinary multipart at `0x03F48234` | `form-data` disposition with quoted `name`, a `text/plain` part and the supplied value bytes with the trailing NUL removed at `0x03F48250`. On the pair-buffer path the splitter copies the collected value as supplied, so an already escaped value can remain escaped. |
| File multipart at `0x03F48104` | For type `f`, URL-decodes the value at `0x03F48134` and makes a quoted basename from the last `/` for `filename`. An empty value adds no part at `0x03F481E4`, including no filename-only header. A nonempty value is passed to local read `0x03EF121C`. On success the builder adds its MIME and bytes at `0x03F4821A`. A read failure returns `-1` and aborts the body build at `0x03EEC2CC`. |

**Confirmed.** The builder stages `application/vnd.wap.multipart.form-data` at `0x03FA9A84` and boundary `--UP.Browser.Boundary` at `0x03FA9A6C`. Finalizer `0x03ED2DB0` selects the WAP binary serializer `0x03F3C3CC` for that MIME. The same finalizer has a text multipart serializer at `0x03F3C2CC` for other multipart MIME types. Request staging can set `multipart/form-data` at `0x03F577EE` if the header is absent. U2 and U3 preserved the WAP binary representation on the loopback wire. [U3 delivery](bearer-adapter-results.md#u3-full-jar-delivery)

| ROM fragment | Present at |
| --- | --- |
| `multipart/form-data` | `0x03FA6038`, `0x03FA9AE4`, `0x03FA9FA0` |
| `boundary` | `0x03FA164E` |
| `Content-Disposition` | `0x03FA0F7D` |
| `form-data` | `0x03FA9A60` |
| `filename=` | `0x03FA18AD`, `0x03FC51A9` |

**Confirmed.** In the compiled-child loop the multipart guard at `0x03EEC292` admits indexes `0–127`. The collected-pair loop has a separate path at `0x03EEC308`. Final serializers allocate and grow heap buffers from element lengths. Individual URL-escape lengths use signed 16-bit arithmetic at `0x03F5B2CC`. The integration supplies a 614,400-byte browser pool at `0x03E6E51A` and has a separate 262,144-byte heap initialization path at `0x03E81C48`. Both figures describe shared memory regions. **Unknown.** A fixed total body byte cap. A body must fit alongside the current page and intermediate buffers, and the effective maximum may depend on the bearer and available heap.

**Confirmed.** Task L can inspect `0x03F57946` before queuing. Here `r2` points to the descriptor, with method byte at `+0x18` and URL, headers and body handles at `+4`, `+8` and `+0x14`. The queued network handoff is `0x03EF0CD2` to `0x03F11044`, with request handle in `r0`, request code in `r1`, URL and header handles in `r2` and `r3`, and body handle at `[sp]`. `0x03F110B0` forwards the URL, serialized headers and body to `0x03ED54C0`. For a non-null body handle, `[handle]` is the data pointer and `[data - 4]` is the byte length, as read by `0x03ECBA74` and `0x03ECBA80`.

**Confirmed.** The staging code writes POST code `1` at `0x03F576AA`. The send loop in the event `0x52` dispatcher tests codes `1` and `3` at `0x03EF0CA4` and passes a newly allocated zero-length body at `0x03EF0CD2` for those codes. The request handle also goes through. **Inferred.** A named, empty file input can produce a multipart body containing only the ordinary fields before queuing, then pass an empty explicit body argument at the later handoff. See how the later WSP paths choose their body below. [F2 L3 handoff evidence](openwave-forms-l3.md)

### K5. Other attributes and encoding

**Confirmed.** The file-button path reads `value` (`0x4F`) and `accept` (`0x50`) at `0x03EB9506` and `0x03EB9512`. The editor reads `maxlength` (`0x6E`) at `0x03F2BA44`. Element info reads and stores `tabindex` (`0x7D`) at `0x03F2B8C2`. `script` maps to kind `0x09` in the named render table. `link` occurs in the compiler vocabulary but is absent from that render table.

**Confirmed.** Case-insensitive ASCII searches found neither `onsubmit` nor `windows-1251`. The 17-row charset table at `0x03FC4A4C` includes ISO-8859-5 and UTF-8. The form escape helper `0x03F06C2C` feeds byte values to `0x03F5B180`, emits `+` for space in form mode and uses uppercase hex digits at `0x03FBF28C`. **Unknown.** The earlier character conversion, Windows-1251 fallback, full `tabindex` ordering and whether `onsubmit`, script contents or `link` have effects outside the examined render path.

## Reproducing the static checks

From the checkout root, set `OT756_FIRMWARE` to the external TH42V-3EALRU1 image.
The script verifies the image and emits MIME rows, short ROM strings,
instruction anchors and decoded Thumb call targets.

```powershell
$env:PYTHONPATH = 'src'
python scripts/audit_ot756_openwave_forms.py
```

The [original Task L predictions](../../../scripts/ot756_campaign/forms_predictions.md)
describe proposed fixtures. For the checked-in F2 multipart fixture, F6
encoding control and execution budget, use the [L3 campaign ledger and launcher](openwave-forms-l3.md).

**Confirmed in L3.** F2, F4 and F5 render a field and a separate `Перейти...` button backed by the same compiled element. F3 renders a field alone. In F2, the button called the picker stub and returned without a chooser. Submitting the manually typed `file:/UD/HTML/F0.XHTML` loaded the fixture and staged its bytes in an 828-byte binary WAP multipart POST. The separate explicit body argument at the network entry had zero length. **Unknown.** Whether a bearer would transmit the staged bytes. [L3 control and submission evidence](openwave-forms-l3.md)

**Confirmed in ROM.** At `0x03EB959A`, the picker stub receives three C-string pointers. R0 is a decimal field identifier, R1 is the `accept` attribute, and R2 is the markup's `value` attribute. These arguments come from the compiled widget. The submission path separately collects the edited field value, tests file kind `f` at `0x03F48104`, URL-decodes it at `0x03F48134`, and calls the local loader from `0x03F481FA`. At `0x03EF121C`, R0 is the URI handle, R1–R3 are output slots, and `[SP]` supplies the output flag pointer. For a `file:` URI, `0x03EF12CC` passes the suffix after `file:` to local lookup. On success the builder adds the file bytes at `0x03F4821A`.

The multipart encoder takes the quoted `filename` from a separate copy of the decoded field value. At `0x03F481FA` it passes the full decoded URI to the synchronous loader. The normalizer at `0x03F1F2B4` prepends the selected HTML directory only when the suffix after `file:` starts with `//`. It takes the absolute path branch at `0x03F1F356` for `file:/UD/JAVA/A5173381.JAR`. If the HTML directory is unset, the normalizer opens `/UD/HTML/TEST.XHTML` to choose it before checking the slash count. The retained synchronous JAR read shows that probe followed by a successful open under `/UD/JAVA`. The later F2 Submit trace confirmed that the absolute JAR URI reaches the same resolver from the native form and that the staged multipart part contains the exact archive. [Slash traces](openwave-file-access.md#slash-forms-in-the-queued-resolver) · [F2 factory JAR result](openwave-forms-l3.md#f2-factory-jar-result)

Use `file:/UD/HTML/F0.XHTML` in the text element to reproduce the F2 multipart trace. Bare paths and `file://` spellings have separate behavior and were outside that form trace. F3 gives a text-only comparison, while F6 and F7 exercise URLencoded and GET paths. [Running native call traces](openwave-forms-l3.md#native-call-traces)

### Shared resolver with WMLScript

The multipart encoder passes the decoded field value to the synchronous loader at `0x03EF121C`. Its call at `0x03EF1268` enters the same `file:` resolver at `0x03EF12CC` as the queued worker's call at `0x03EF16DE`. WMLScript's `URL.loadString()` queues that worker via `0x03F4E81C`. Both loaders can call the alternate lookup at `0x03EF1194`. They share the path normalization, directory and sidecar lookup, and content reader at `0x03EBC364`. The file-picker button uses the separate stub at `0x03E75124`.

The F2 Submit trace placed all 783 bytes of `F0.XHTML` in an 828-byte staged WAP multipart body. On separate restores of that same F2 confirmed-edit checkpoint, a harness-supplied WMLScript function executed through the stock VM and its native request worker. These controls performed zero NOR operations.

| WMLScript request | Native result |
| --- | --- |
| `file:/UD/HTML/F0.XHTML` as `text/html` | Opened the same path and returned a string with the matching 783-byte response. |
| Same URL as `text/plain` | Read the same file. The text response callback at `0x03F4E9AC` rejected its `text/html` MIME and returned integer 406 with no body. |
| F7's exact URL with the dotted query as `text/html` | Tried the same query-bearing sidecar as F7, reached no content read, and returned integer 33 with no body. |

The multipart builder appends the resolved bytes and MIME to the form body. `URL.loadString()` supplies a text value or an error through the VM. F6's URLencoded form sends the file-field value as a string, while F7's GET appends the value to the destination URL and navigates through the queued worker. [WMLScript file access](openwave-wmlscript-file-access.md#native-script-evidence) · [F7 lookup and error payload](openwave-forms-l3.md#f7-local-get-error-33)

## Transport, headers and attachable set

**Confirmed (ROM and retained F2).** `0x03EF0CD2` is the `BL` into `0x03F11044`. The receipt's `[SP] = 0x032FE7DC` is the explicit zero-length allocation for POST. The request handle at R0 is `0x032FE7B8`. `0x032FE79C` is the loader's file handle before `0x03F3C54A` copies it into the multipart entity. Capture the entity handle from the staged descriptor's `+0x14`.

**Confirmed (ROM).** `0x03F110B0 → 0x03ED54C0 → 0x03F42170` passes both handles. The primary queue stores the request at session `+0xA0` (`0x03F42286`) and the explicit buffer at `+0xAC` (`0x03F422A6`), with secondary slots `+0xCC` and `+0xD8`. The Post PDU builder at `0x03F14950` copies the explicit buffer at `0x03F14A2E` using the length passed by its caller.

**Confirmed (ROM).** The session send path `0x03F42792 → 0x03F159D0 → 0x03F15400 → 0x03F1B1E0` also queries body size at `0x03F1B244`. `0x03ED56E8` matches the transaction identifiers and passes the retained request to `0x03EF1F00`. The first identified staged-body reader loads `+0x14` at `0x03EF1F50` and reads the length. The fill at `0x03F1B314` reaches `0x03EF1F86`, which copies up to the remaining bytes from the requested offset into the send buffer. `0x03F15DB6` and `0x03F15E4E` provide further buffer fills through the same callback.

**Inferred.** The simpler reading of F2's two header dumps is padding and unused capacity. Both decode the same three live entries, value handles and aggregate `0x65` length. The header writer at `0x03F3D06A` stores the field code as one byte, and the 56-byte allocation has 12 bytes beyond its three counted slots. **Unknown.** The stores or allocation history responsible for the differing padding bytes.

**Inferred from ROM.** The explicit-only Post path via `0x03F42744 → 0x03F13374` would build a bodyless PDU with F2's empty argument. **Confirmed in L3.** The earlier Task P run stopped at entry. U3 used the session-oriented sender and delivered the 109,046-byte binary entity over loopback. **Unknown.** What an HTTP proxy receives after forwarding. [F2 staging](openwave-forms-l3.md#f2-factory-jar-result) · [U3 wire evidence](bearer-adapter-results.md#u3-full-jar-delivery)

**Confirmed (ROM and receipt).** `0x03F3C3CC` writes entry count, header length and data length as WSP uintvars (high seven-bit groups first, high bit marks continuation). Decode the Content-Type value first (a NUL-terminated media string in F2), then the remaining WSP headers within the header length. Read exactly `data length` bytes next and repeat to the entity end. F2 starts `01 3C 86 D3 35`, giving one entry, 60 header bytes, 108,981 data bytes and data offset 65. The 56-byte request-header allocation is separate. [WAP WSP §8.5](https://www.openmobilealliance.org/tech/affiliates/wap/wap-230-wsp-20010705-a.pdf#page=100)

**Confirmed (ROM and receipt).** `0x03F480DA` stores base `form-data`, `0x03F480E4` stores the quoted collected field name (`0x89`), and `0x03F481C4` stores the quoted basename (`0x88`) from a separate URL-decoded path copy, cut after the last `/`. `0x03F48210` inserts the loader MIME as `0x17` before the append. The serializer at `0x03EB5118` emits disposition with both parameters (`AE 1E 80 …` in F2). The ordinary header walk at `0x03EB5180` serializes the stored base disposition again (`AE 01 80`, parameterless `form-data`).

**Confirmed (ROM).** A missing MIME handle or `CSmime` marker fails lookup, and a failed nonempty load aborts the multipart build. There is no default `application/octet-stream` part on that route. A nonempty MIME from a selected sidecar can be written as literal type text by `0x03F1442C` if the body member also opens.

**Inferred (MIME translation).** A gateway that translates the binary entity to `multipart/form-data` would supply a boundary, one `Content-Disposition: form-data; name="f"; filename="A5173381.JAR"`, `Content-Type: application/java-archive` and the original part bytes. A gateway can also forward the binary entity unchanged. Treatment of the redundant header by a particular gateway is **Unknown**. [RFC 7578 §4](https://www.rfc-editor.org/rfc/rfc7578.html#section-4)

**Confirmed (ROM).** `0x03EF121C` checks `file:` and succeeds only with a body handle. `0x03EF12CC` requires MIME, tries optional charset, then calls `0x03EBC29C` twice (`0x03EF1302`, `0x03EF1322`), both with the URI suffix after `file:` and member key `body`. Each must return zero (success). `0x03F1F4C8` opens `<stem>.dsc` and `0x03F1F538` selects the keyed MIME/member. `0x03F1F8AC` falls back on `-2` to directory/member lookup (`0x0001D7C8`). The eventual read at `0x03EBC364` checks the actual byte count. The alternate provider at `0x03E73498` returns zero.

The table concerns part construction. **Inferred** rows require a matching, readable `body` member. Directory fallback types the selected filename via the document shortcuts or the first matching media row at `0x03F7B680`. A sidecar supplies its own MIME. [Local reads](openwave-file-access.md#resource-formats) · [Resolver and storage evidence](openwave-jar-guest-save.md#sidecar-and-directory-selection)

| Directory and suffix or class | Attachable and part Content-Type |
| --- | --- |
| `/UD/HTML` `.XHTML` | **Confirmed in F2** for `F0.XHTML`, `text/html`. |
| `/UD/HTML` `.WML`, `.WMLC`, `.WMLSC` | **Inferred** yes, `text/vnd.wap.wml`, `application/vnd.wap.wmlc`, `application/vnd.wap.wmlscriptc` respectively (shortcuts `0x0001D9F8–0x0001DA32`). |
| `/UD/JAVA` `.JAR` | **Confirmed in F2** for `A5173381.JAR`, `application/java-archive`. |
| `/UD/JAVA` standalone `.JAD` | **Confirmed** prior `HEXCHECK.JAD` browser lookup failed. **Inferred** no part by ordinary lookup, which checks for `body` against key `jad` at `0x0001D94C`. Media 35 maps to `text/vnd.sun.j2me.app-descriptor` if selected by metadata. A same-stem JAR can win a `.JAD` URL lookup. |
| `/UD/PHO` `.JPG`, `.GIF`, `.PNG`, `.BMP`, `.WBP` | **Inferred** yes, `image/jpeg`, `image/gif`, `image/png`, `image/bmp`, `image/vnd.wap.wbmp` respectively. Prior reads support JPEG, GIF and PNG. Native `.JPA`/`.PIC`/`.ANI` media 24/8/21 lack MIME rows, so **Inferred** no part via that fallback. |
| `/UD/SOUND` `.MID`, `.IMY`, `.AMR`, `.MP3`, `.WAV` | **Inferred** yes, `audio/midi` (type 4) or `audio/sp-midi` (5), `audio/iMelody`, `audio/AMR`, `audio/mp3`, `audio/wav`. Prior reads support MIDI. **Inferred** no ordinary `.SEQ` part because media 1 lacks a MIME row. |
| `/UD/INBOX` typed `.MID`, ordinary `.BIN` | **Inferred** yes for typed MIDI (`audio/midi`, prior `MIDICTRL.MID` read) and no part for an unmapped `.BIN`. **Confirmed** `JARTEST.BIN` failed browser lookup despite exact native filesystem readback. **Unknown** whether the `CSmime` gate (`0x03F1F6F8`) or an earlier selection gate failed in that run. |

**Confirmed (ROM).** The loader allocates the sized file buffer through `0x00015402 → 0x03EEA2B0`. The multipart serializer grows a separate browser-heap buffer at `0x03F3C4EE`. The retained F2 load records a 614,400-byte browser pool and a separate 262,144-byte region. Both explicit PDU builders narrow explicit length to 16 bits (`0x03F13396`, `0x03F159F2`). The session sender checks the full-width body length plus PDU overhead against a session limit at `0x03F1B270` and tests send-buffer space when a capability flag is clear (`0x03F1B27C`). It has a separate oversized-buffer branch at `0x03F1B358`. One refill branch narrows the read offset to 16 bits at `0x03F15E1A`. The configured send buffer defaults to 1,450 bytes (`0x03F5FD5C`). **Unknown.** The effective attachment ceiling depends on the link and available memory. The [session analysis below](#session-mode-and-size-limits) traces the default proposal and the two refill paths. [WAP WSP §8.3](https://www.openmobilealliance.org/tech/affiliates/wap/wap-230-wsp-20010705-a.pdf#page=77)

The retained JAR receipt has no staging snapshot. [Task Q](#function-level-body-read) prepares that capture and extends the stock observation window past the handoff.

**Confirmed (ROM).** The companion button checks widget kind `0x24`, fetches `value` and `accept`, and calls `0x03E75124` directly at `0x03EB959A` with decimal field ID, `accept`, and `value`. The hook is one Thumb `bx lr` (`70 47`). The result hook at `0x03E75120` returns zero. No registered callback or `accept` value changes this route, so the conditional fixture is unnecessary.

**Inferred (untested on hardware).** Open a form that renders a named file input and submits multipart POST. Open the file input's text editor, type the exact stored guest URI with a single slash after `file:`, for example `file:/UD/JAVA/A5173381.JAR`, confirm the text, then activate the form's Submit control. [Native F2 form steps](openwave-forms-l3.md#f2-factory-jar-result)

## Session mode and size limits

**Inferred (L3).** An ordinary factory-profile GPRS POST uses connection-oriented WSP once a bearer opens. It can read the retained multipart entity through the callback described above. The F2 checkpoint was still disconnected. Actual delivery to a gateway is **Unknown**.

**Confirmed (L3 ROM).** The POST branch requires a non-null explicit body handle at `0x03F426BC`. Stock POST supplies a zero-length allocation. `0x03F4243C → 0x03F407E8` selects the explicit-only connectionless sender at `0x03F42744` if the cached browser-session word at `+0xC0` is nonzero. With a zero word, connectionless POST requires both bearer class 4 or 8 and a successful `browser:bearer.sms.wspcl` lookup (`0x03F1F020`, `0x03F1F088`). The initialization path caches the selector result at `0x03F544EE`. Otherwise POST enters the session sender at `0x03F42792`. A null handle takes the GET-family branch. The connectionless path would have no F2 entity bytes to copy.

**Confirmed (L3 ROM and read-only F2 checkpoint).** Factory proxy records 7 and 8 say destination port `9201`, `forcewtpsar=t` and `sargroupsize=3` (ROM record keys `0x03336D1D–0x03336F69`). F2's `memory/03000000.bin` retains those values for proxy 7 at `0x0331A2CC`, `0x0331A2F0` and `0x0331A3FC`. Session `0x0332932C` has a zero connectionless word, bearer index `0xFFFF` and proxy link `0x03398AE4` selecting 7. WSP state at `0x0331AB80` is 0. WTP instance `0x0331ABCC` has SAR enabled and forced at `+0x198/+0x199`, and group budget 4,215 at `+0x1A4`. `0x03F1051C → 0x03F1B56C` sets the force flag and group budget from the profile. The receive path at `0x03F5FCD8` keeps SAR enabled when forced. [WAP WTP segmentation and reassembly](https://www.openmobilealliance.org/release/Browser_Protocol_Stack/V2_1-20050204-C/WAP-224-WTP-20020827-a.pdf#page=35)

**Confirmed (L3 ROM).** The form creates `application/vnd.wap.multipart.form-data` at `0x03EEC24C` before transport selection. The finalizer `0x03ED2DB0` uses `0x03F3C3CC` when the Content-Type starts with `application/vnd.wap.multipart`, and `0x03F3C2CC` for other multipart types. `0x03F577EE` fills an absent Content-Type on the multipart branch with `multipart/form-data`. Both WSP Post branches preserve F2's WAP media type.

**Unknown (L3).** Whether a native HTTP path exists for this browser. Both identified Post branches build WSP PDUs for F2's `http:` action URL. The ROM has `GET`, `POST`, `content-length` and `HTTP/1.1 ` strings near `0x03B1DE50`, with pointers at `0x03FFC320`, but no link was established from browser profile selection to a formatter, request line, Content-Length write or body send. **Inferred.** A WSP gateway that accepts the whole entity can forward the WAP type and bytes or translate them to `multipart/form-data` for an HTTP proxy or origin. A gateway-side capture distinguishes those cases.

**Confirmed (L3 ROM and checkpoint).** WSP Connect writes Server SDU Size (capability 1, the outgoing PDU limit) from session `+0x18` at `0x03F140CC`. F2 has 309,248 bytes there and in the default at `+0x3C` of `0x0331AB70`. Initialization at `0x03F150B0` uses the usual profile defaults unless the WTP halfword at `+0x10` is nonzero and SAR is off, when it uses 1,450 outgoing and 4,096 incoming. ConnectReply can replace the outgoing value at `0x03F13564`. [WAP WSP capability negotiation](https://www.openmobilealliance.org/tech/affiliates/wap/wap-230-wsp-20010705-a.pdf#page=81)

**Confirmed (L3 ROM).** `0x03F1B270` compares the full-width sum of the WSP prefix (method, URL and headers) and retained entity length against the session limit. `0x03F1B27C` also requires the sum to fit the send buffer if SAR is off. The usable buffer is `proxy..%d.maxsndbuf` (1,450 by default at `0x03F5FD5C`) minus bearer overhead and four bytes. With the checks passed and the send latch set, a fitting PDU reads from offset zero at `0x03F1B314`. Its 16-bit copy count fits. A larger PDU with SAR enabled and the send latch set takes `0x03F1B358 → 0x03F614A0`. Streaming requires a nonzero WTP class. The session Post passes class 2 at `0x03F15418`. The segment sizing uses the smaller of 1,405 and the configured send buffer, less bearer overhead and four bytes, and refuses a computed batch over 256 segments. Send and receive routines include `0x03F61858`, `0x03F604C8` and reassembly at `0x03F5F914`/`0x03F5FA34`.

**Confirmed (L3 ROM).** A positive requested count selects `0x03F15DB6`, which requests that 16-bit chunk size at the full 32-bit offset. The normal group refill at `0x03F60D80` supplies a positive count, 4,115 with the F2 group budget, and loads the full offset from the transaction at `+0x54`. The segment sender advances that word at `0x03F61830–0x03F61838`. A zero count with an existing buffer selects `0x03F15E4E`, which attempts to append up to 1,066 bytes and narrows its starting offset at `0x03F15E1A`. A zero count with no buffer does no body read. **Unknown.** Whether the narrow branch is reached during an accepted F2 JAR send.

| L3 entity bytes | Default send buffer, with session check passed | Body offset arithmetic |
| ---: | --- | --- |
| 783 | **Inferred** single fill with ordinary F2 framing. This is a size control. F2 with the 783-byte F0 file actually stages 828 bytes, also expected to fit. | **Confirmed** zero starting offset in the single fill. |
| 1,450 | **Confirmed** SAR required or refused. | **Confirmed.** Wide refill preserves the offset. Narrow refill offsets also fit. |
| 1,451 | **Confirmed** SAR required or refused. | **Confirmed.** Wide refill preserves the offset. Narrow refill offsets also fit. |
| 65,535 | **Confirmed** SAR required or refused. | **Confirmed.** Wide refill preserves the offset. Both the last byte and EOF fit in the narrow branch. |
| 65,536 | **Confirmed** SAR required or refused. | **Confirmed.** Wide refill preserves the offset. Narrow refill can wrap an EOF read at 65,536 to zero. |
| 109,046 | **Confirmed** SAR required or refused. | **Confirmed.** Wide refill preserves offsets above 65,535. Narrow refill wraps any such offset. **Unknown** which callback sequence a real gateway would drive. |

**Confirmed (L3 ROM).** Both Post builders narrow the separate explicit length to 16 bits at `0x03F13396` and `0x03F159F2`. A 65,536-byte explicit buffer would become 0 bytes and a 109,046-byte one would become 43,510. The stock F2 POST has explicit length zero. Its retained 109,046-byte entity plus the WSP prefix fits the factory proposal and requires SAR at the default send-buffer size. A smaller peer limit can still reject it.

**Confirmed (L3 ROM).** If the full PDU exceeds the session limit, or exceeds the usable send buffer with SAR off, `0x03F1B28E–0x03F1B2B8` frees the unsent PDU, emits transport event `0xA0` and returns internal `0x2002`. The matched browser event maps to reason `0x0B` at `0x03F41514`. The initial rejection sends no bytes of that POST. A later failure can leave a partial WTP transmission because the segmented sender can send its first group before subsequent refills. **Unknown.** The LCD page for the size error. The earlier “Connecting via GPRS…” frame records the attempt to open a link.

### Remaining transport observations

- **Confirmed in L3.** U2 and U3 establish the negotiated limit, wire multipart representation and exact reassembled bytes for the reference receiver. **Unknown.** Complete native refill arguments and short body-reader returns. Where HTTP translation is available, capture its Content-Type, part headers and payload at the proxy or origin. [U3 wire evidence](bearer-adapter-results.md#u3-full-jar-delivery)
- **Unknown (L3, bearer or handset required).** Exercise a peer limit below the F2 entity plus headers, then a limit high enough for segmentation. Record whether the gateway sees a partial transaction, the final browser error, and the handset page. Check any claimed native HTTP profile for a device-side request line before attributing HTTP to the handset.

[Pre-run transport predictions](../../../scripts/ot756_campaign/transport_predictions.md)

## Function-level body read

**Confirmed (L3 ROM).** At the Task P callback target `0x03EF1F00`, R0 is the
retained request handle, R1 the destination pointer, R2 the full-width body
offset, and R3 the requested count. R1 zero queries length. On the direct
branch, request `+0x14` supplies the body handle, `0x03EF1F6A` checks EOF,
and `0x03EF1F78` clips the count to bytes remaining. The call at
`0x03EF1F86` passes destination, source plus offset, and clipped count to
`0x03F44448`. The body reader returns the copied count in R0. A nonzero `+0x10` selects
another body callback. With a destination, the target at request
`+0x4C → +0x18` can also trigger a callback before that check.

**Confirmed (L3 ROM).** The outsize branch begins at `0x03F1B358` and calls
`0x03F614A0` at `0x03F1B36C`. The 1,450 default comes from the ROM word
at `0x03F5FDA8` in the routine starting at `0x03F5FD5C`. Task P traces
profile selection, serialization and size checks. Its small F0 control
can take the initial fill at offset zero. The large case needs refills,
which use the same reader but can supply a narrower offset.

**Confirmed (L3 Q1).** The user saved the 109,046-byte staged entity at
`0x03F57946`. The stock window from `0x03F11044` ran 2,000 epochs in
32.3 seconds. At epoch 466,967, task `0x1CBC` read the handle and the
allocation header at `0x03ECBD74` and `0x03ECBD7A` (LR `0x03EC8A45`).
No payload reads or hits at the monitored sender or refill sites occurred.
Activity after the window remains **Unknown (L3)**.

**Confirmed (L3 ROM).** At `0x03F32AE6`, the form constructor sets request
`+0x4C` to ROM table `0x03FA7BCC`, with a zero callback at `0x03FA7BE4`.
The initial RAM-only Q2 guard stopped before copying. It now reads that ROM word.

**Confirmed (L3 Q2, harness-driven).** The retry restored the staged
checkpoint. All 76 reads matched the staged 109,046 bytes and the expected
copy offsets, including offsets above `0xFFFF`. The final request at offset
108,750 returned 296 bytes. A read at EOF returned zero and made no copy.
The staged and reassembled bodies shared SHA-256
`ac385de13eab744364596010eaf8b88410f5607b0aca8755102401a3fdfeda8f`.
The maximum body the browser can assemble remains **Unknown (L3)**.

**Confirmed (L3 Q3, passive).** The window ran 6,869 epochs in 120.006 s.
The stock POST reached `0x03F11044` at epoch 466,869. At 467,020,
`0x03F12260` looked up index 0 and `0x03F12268` returned record
`0x033CBC4C`, class 1 (LR `0x03F1F08F`). The other 28 sites, including both
POST senders and the body reader, had zero hits. The ROM predicate accepts class 4 or 8.

**Inferred (L3).** The lookup is consistent with the factory session route.
**Unknown (L3).** The active bearer, overhead/latch, negotiated SDU/SAR,
transaction offsets and actual refill arguments need a live bearer.
Direct refill calls remain blocked.

No stage observes a network connection or a gateway. [L3 commands and ledger](openwave-forms-l3.md#task-q-handoff-and-body-copy)
