# Openwave file inputs on the Alcatel OT-756

Openwave 6.2.2.6.i.1.110 in TH42V-3EALRU1 recognizes `type="file"`. The stock
code builds a text element and a companion button whose chooser hook returns
immediately. The multipart builder skips an empty file value. A nonempty
value that resolves through the local loader can contribute a filename,
MIME type and file bytes. What reaches the wire remains unknown.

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

**Confirmed.** The builder stages `application/vnd.wap.multipart.form-data` at `0x03FA9A84` and boundary `--UP.Browser.Boundary` at `0x03FA9A6C`. Finalizer `0x03ED2DB0` selects the WAP binary serializer `0x03F3C3CC` for that MIME. The same finalizer has a text multipart serializer at `0x03F3C2CC` for other multipart MIME types. Request staging can set `multipart/form-data` at `0x03F577EE` if the header is absent. **Unknown.** Which representation survives bearer selection for this form.

| ROM fragment | Present at |
| --- | --- |
| `multipart/form-data` | `0x03FA6038`, `0x03FA9AE4`, `0x03FA9FA0` |
| `boundary` | `0x03FA164E` |
| `Content-Disposition` | `0x03FA0F7D` |
| `form-data` | `0x03FA9A60` |
| `filename=` | `0x03FA18AD`, `0x03FC51A9` |

**Confirmed.** In the compiled-child loop the multipart guard at `0x03EEC292` admits indexes `0–127`. The collected-pair loop has a separate path at `0x03EEC308`. Final serializers allocate and grow heap buffers from element lengths. Individual URL-escape lengths use signed 16-bit arithmetic at `0x03F5B2CC`. The integration supplies a 614,400-byte browser pool at `0x03E6E51A` and has a separate 262,144-byte heap initialization path at `0x03E81C48`. Both figures describe shared memory regions. **Unknown.** A fixed total body byte cap. A body must fit alongside the current page and intermediate buffers, and the effective maximum may depend on the bearer and available heap.

**Confirmed.** Task L can inspect `0x03F57946` before queuing. Here `r2` points to the descriptor, with method byte at `+0x18` and URL, headers and body handles at `+4`, `+8` and `+0x14`. The queued network handoff is `0x03EF0CD2` to `0x03F11044`, with request handle in `r0`, request code in `r1`, URL and header handles in `r2` and `r3`, and body handle at `[sp]`. `0x03F110B0` forwards the URL, serialized headers and body to `0x03ED54C0`. For a non-null body handle, `[handle]` is the data pointer and `[data - 4]` is the byte length, as read by `0x03ECBA74` and `0x03ECBA80`.

**Confirmed.** The staging code writes POST code `1` at `0x03F576AA`. Event `0x52` tests codes `1` and `3` at `0x03EF0CA4` and passes a newly allocated zero-length body at `0x03EF0CD2` for those codes. The request handle also goes through. **Inferred.** A named, empty file input can produce a multipart body containing only the ordinary fields before queuing, then pass an empty explicit body argument at the later handoff. **Unknown.** Whether a bearer uses the staged body through the descriptor or emits HTTP or WSP traffic. [F2 L3 handoff evidence](openwave-forms-l3.md)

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

The original fixture markup and pre-run probabilities are recorded with the campaign. [Task L fixtures and predictions](../../../scripts/ot756_campaign/forms_predictions.md)

See the [L3 campaign ledger and launcher](openwave-forms-l3.md) for the expanded fixture set and execution budget.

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

## Three cheapest observations

1. **L3 from the first loaded page.** Open `FP.XHTML`, save the first LCD frame, then focus and activate the field and companion button separately. Record the focus order, soft-key text and whether a new screen appears. Save a headless checkpoint before submitting.
2. **L3 from that checkpoint.** Submit the untouched multipart form. Read pairs and the type vector at `0x03F2AD10`, method, URL, headers and body at `0x03F57946`, and the actual explicit body handle at `0x03F11044` if reached. The ordinary text part distinguishes a file omission from an empty request. Use the same trace for `FU.XHTML` to check the URLencoded control case if needed.
3. **L3 with one declaration variant.** Open `FXP.XHTML` and compare MIME class, compiler result and the first frame with `FP.XHTML`. If a native bearer becomes available, serve the same authored bytes as class 18 and class 26 and compare the trace before attributing a difference to MIME.
