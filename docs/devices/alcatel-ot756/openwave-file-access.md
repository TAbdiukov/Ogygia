# OT-756 Openwave local file access

## Openwave browser access to local files

Openwave can read internal files on the original OT-756 firmware. Its
native local loader returned the complete factory GulosTale JAR, a MIDI,
a 3GP video, GIF and JPEG images, and built-in XHTML. Both the
extensionless GulosTale name and its full JAR filename work in the
firmware's single-slash absolute form. The loader also read both tested
JARs in the standard `/UD/JAVA` directory. The F2 multipart form used the
absolute GulosTale URI and staged the exact archive with zero Java import
hits through the network handoff. [F2 factory JAR result](openwave-forms-l3.md#f2-factory-jar-result)

See the [WMLScript file-access report](openwave-wmlscript-file-access.md)
for local reads made from scripts.

### Short factory URLs

Enter the complete address in **WAP → Enter address**, replacing the
pre-filled `http://` when present. The counts are typed characters,
including punctuation and the `file:` prefix. The short browser
resource names below use two slashes. The absolute media and Java paths use one
slash and the directory case shown. The all-lowercase directory form
`file:/sdm/ud/sound/tada` returned no body. See
[native address entry](direct-typing.md#native211-actual-url-form-and-paired205-direct-typing).

| Address to type | Characters | Factory file returned |
| --- | ---: | --- |
| `file://a_ok` | 11 | Small browser icon, `a_ok.GIF` |
| `file://a_wap` | 12 | WAP icon, `a_wapicone.GIF` |
| `file://a_games` | 14 | Games download help, `a_games_download.XHTML` |
| `file://a_default` | 16 | Built-in Tips index, `a_default.XHTML` |
| `file://a_wap.xhtml` | 18 | Built-in WAP help, `a_wap.XHTML` |
| `file:/SDM/UD/PHO/OK` | 19 | Album image, `OK.GIF` |
| `file://a_games.xhtml` | 20 | Games and applications help, `a_games.XHTML` |
| `file:/SDM/UD/PHO/Panda` | 22 | Album image, `Panda.JPG` |
| `file:/SDM/UD/VID/Blind` | 22 | Factory video, `Blind.3GP` |
| `file:/UD/JAVA/A5173381` | 22 | GulosTale via its Java directory link |
| `file:/UD/JAVA/56183B5F` | 22 | Stock SpeedDevils archive, `56183B5F.JAR` |
| `file:/SDM/UD/SOUND/tada` | 23 | Short MIDI chime, `tada.MID` |
| `file:/SDM/UD/SOUND/Jolt` | 23 | MIDI tune, `Jolt.MID` |
| `file:/SDM/UD/JAVA/gulostale` | 27 | Direct factory GulosTale archive, `gulostale.JAR` |

Keep the suffix where shown. A bare stem can select a different factory
file with the same prefix. Each table entry returned the expected factory
file in direct native loader checks. Display, playback, and export remain
untested by these checks.

[Download the local factory files ZIP](factory-url-payloads.zip). It contains
the 13 distinct payloads from all 14 addresses and a `manifest.json` mapping
each address to its file, original storage location, MIME type, size, and
SHA-256. Both GulosTale addresses point to one copy of the JAR. The archive
was recovered from the supplied firmware and sits beside this report in
the local checkout. The archive is excluded from Git.

### Scope

Access means the browser's original local-resource function returned a
body whose bytes can be compared to the firmware. Rendering, playback,
installation and saving a copy from the phone UI are separate behaviors.
The validation called firmware functions directly. It used no keypresses
or physical handset. The standard Java location below is the native
installer's `/UD/JAVA` directory. The factory `/SDM/UD/JAVA` resource
directory is checked separately. See [Java installation](jar-transfer-evidence.md)
and [Java archive and OBEX evidence](java-obex-export.md). The
[JSR-75 audit](jsr75-fileconnection-audit.md) covers the distinct
`file:` interface from inside a Java app.

The original image is TH42V-3EALRU1, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
It identifies the browser as Openwave `6.2.2.6.i.1.110`, port
`6.2.ALCATEL`. The manufacturer describes the WAP address-entry menu
in §11.1 of the [OT-756 manual](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf).

### Confirmed reads

The native wrapper returned success, a body, and the listed content type.
Each body matched the corresponding factory resource by length and SHA-256.
ROM offsets are raw and end-exclusive.

| Category | URL passed to the loader | Content type | Bytes | Raw ROM interval |
| --- | --- | --- | ---: | --- |
| Factory Java | `file:/SDM/UD/JAVA/gulostale` or `file:/SDM/UD/JAVA/gulostale.JAR` | `application/java-archive` | 108,981 | `[0x9EDFBE, 0xA08973)` |
| Music | `file:/SDM/UD/SOUND/Arpeggio.MID` | `audio/midi` | 255 | `[0x92E399, 0x92E498)` |
| Video | `file:/SDM/UD/VID/Blind.3GP` | `video/3gpp` | 285,681 | `[0x9A54A4, 0x9EB095)` |
| GIF image | `file:/SDM/UD/PHO/Urban_Bridge.GIF` | `image/gif` | 7,304 | `[0x8C0840, 0x8C24C8)` |
| JPEG image | `file:/SDM/UD/PHO/OneTouch.JPG` | `image/jpeg` | 6,895 | `[0x8BA45C, 0x8BBF4B)` |
| Built-in page | `file://a_default.XHTML` | `text/html` | 3,048 | `[0xA17DEB, 0xA189D3)` |

The JAR's SHA-256 is
`b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`.
The probe did not start JBlend. The `gulostale.JAD` URL also returned
that same JAR. The browser selected by stem and opened `gulostale.JAR`
in that lookup. The separate factory JAD is 318 bytes and starts at raw
`0x9EDE80`.

### Files in writable NOR

The browser content callback at `0x03EBC364` returned success and the
complete body for both `file:/UD/JAVA/A5173381.JAR` and
`file:/UD/JAVA/56183B5F.JAR` from the later browser snapshot. The
higher-level loader at `0x03EF121C` independently returned the same
bodies as `application/java-archive`. The stock GulosTale link resolved
to the same 108,981-byte ROM JAR. Stock SpeedDevils is stored directly
in NOR and returned 112,211 bytes, SHA-256
`2e9f64313420280f1d3bff667e2a4d7f1374eadcdc03f50c3c2ed6f90509ef03`.
All 30 ZIP members passed CRC checks after independent reconstruction
from both factory NOR and the saved NOR sectors.
See [the underlying Java storage evidence](java-obex-export.md#jblend-launch-and-preservation-sources).

The same browser callback read the complete 13,176-byte
`file:/UD/SOUND/MELO/Bambousaie.MID` and 107,285-byte
`file:/UD/VID/FUN/Aviator.3GP`. Both hashes matched the independently
reconstructed native NOR files.

The earlier snapshot stalled in a NOR program-status poll during
descriptor lookup. The later snapshot reached native MIME lookup
and returned the JAR and media bodies. This difference was between
controlled emulator states. The complete higher-level Java loads also
needed a larger execution budget than the direct content calls.

### Viewing and saving loaded content

The [JAR guest-saving report](openwave-jar-guest-save.md) covers the stock
Save Items rejection, alternate URL suffixes and native guest filesystem
saves.

Openwave dispatches the loaded body by its MIME type. The handset manual
describes **Save Items** for images and sounds, and a separate **Snapshot**
action for the displayed screen. It also describes media downloads into
Media Album and Java downloads through the application workflow. The
documented actions and firmware branches traced here provide no raw or
hex view. See §§11.5, 12.6 and 14.3 of the
[OT-756 manual](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf).

| Response type | Normal handling | Native Save As result |
| --- | --- | --- |
| MIDI (`audio/midi`) | Typed media handling with the audio flag set. | Accepts native type 4. Builds a `.MID` path. |
| 3GP (`video/3gpp`) | Typed media handling. | Accepts native type 19. Builds a `.3GP` path. |
| JAR (`application/java-archive`) | Stages a Java archive through the MIDP application download workflow. | Rejects before creating a file. |
| JAD (`text/vnd.sun.j2me.app-descriptor`) | Parses and validates the Java descriptor through the Java download workflow. | Rejects before creating a file. |
| Generic binary (`application/octet-stream`) | Reaches the unsupported-content branch in the traced document dispatcher. | Rejects before creating a file. |

Save As uses a source name or label for the basename. The native name
callback strips its suffix, and the media path builder adds the suffix
for the MIME-selected storage type. Direct calls with the suggested
names `tada.bin`, `Blind.raw`, and `OK.tmp` produced
`/UD/INBOX/tada.MID`, `/UD/INBOX/Blind.3GP`, and `/UD/INBOX/OK.GIF`.
These are the staging paths. Changing the suggested name did not change
the file type or introduce a generic binary save.

The MIDI data callback and native close both succeeded in a disposable
phone instance. Reopening the staged `tada.MID` through the original
filesystem returned all 192 original bytes. This verifies the typed
byte copy and file readback in that instance. No NOR program or erase
completed, so the check covers staging before persistent storage.
The 3GP data callback opened `/UD/INBOX/Blind.3GP` and accepted three
8,192-byte chunks. The fourth call reached the probe's execution limit
while scanning NOR metadata. Full clip readback remains unverified.

The factory `gulostale.JAD` URL in the earlier lookup test returned JAR
bytes. The JAD row above covers a response with the actual JAD MIME type.
The native Java installer handoff is present, while installation from
one of the local URLs and the menu steps for saving those particular
objects remain unverified.

#### Native handling evidence

- The local response at `0x03EF1900` uses `0x03EB4C94` to classify its
  MIME, then reaches the response dispatcher at `0x03F32808`. The MIDI
  class 41 and 3GP class 54 use the media branch at `0x03EC71B0`. JAR
  class 1 and JAD class 28 go to `0x03EC6FC0` and `0x03EC6F04`. Those
  Java handlers use typed staging and can queue `internal:midpota/jad`.
  Descriptor processing calls the native Java module for its property
  list and validation.
- The Save As action dispatcher `0x03EF4C64` calls `0x03F5EDA8` for
  the selected item. The callback table at `0x03F7BB8C` identifies
  `saveas.name` at `0x03E74A86`, `saveas.content` at `0x03E74B54`,
  and `saveas.data` at `0x03E74C04`. The header callback rejects JAD
  type 35 and JAR type 36 with `-102`. The data callback uses the media
  creator at `0x03C43648` via `0x03E737F4` and writes bytes through
  `0x03C444FE`. The path builder at `0x03C417DA` selects the suffix.
- Controlled calls to the unchanged MIME classifier, Save As callbacks
  and path builder used the later initialized browser snapshot below.
  The results are in `save-handler-validation/callbacks.json` and
  `save-path-validation/callbacks.json` in the ignored audit directory.
  These calls used scratch state and completed no NOR programs or erases.
  The MIDI write and readback and the bounded 3GP write are in
  `save-midi-readback/callbacks.json` and
  `save-video-readback/callbacks.json`. The latter recorded 328 native
  NOR operations in the disposable instance before the budget ended.

### Local links and hex displays in HTML and XHTML

The browser maps `text/html` and the supported XHTML MIME types to
the same native compiler at `0x03EB4B50`. Small plain HTML and XHTML
test pages compiled successfully. An `<a href>` kept a local MIDI URL
as a destination. An `<img src>` kept the local GIF URL as an image
reference. An `<object data>` kept the MIDI reference and its supplied
fallback text. The compiler opened no files in any of these cases.

Separate calls through the native resource path at `0x03EF0614` read
both targets and matched their original bytes.

| Local resource | Returned body | Inline image check |
| --- | --- | --- |
| `file://a_ok` | 276 bytes, `image/gif` | Admitted by MIME image flag `0x04`. |
| `file:/SDM/UD/SOUND/tada` | 192 bytes, `audio/midi` | MIME image flag is clear. |

The image consumer at `0x03EF8A3C` uses that flag to choose eligible
image data. A link or inline object does not turn the referenced bytes
into text. No byte-to-hex operation was found in the examined
document or media paths.

An XHTML page can carry a hex display as ordinary text. A host-side
control converted the 192 MIDI bytes into 24 rows inside `<pre>`. The
original compiler preserved every row. The first row holds the MIDI
header.

```text
0000: 4D 54 68 64 00 00 00 06
```

The controlled calls tested document compilation and resource handling
on the later initialized browser snapshot. The direct bitmap probe
returned no image object in the saved address-entry state. The native
image port requires an active browser view. Handset page submission and
LCD layout remain untested. In the ignored audit directory,
`xhtml-small-files/` contains `tada-hex.xhtml` and the compiler results.
The resource and bitmap results are in
`xhtml-small-resources/fetch-results.json` and
`xhtml-small-image/fetch-results.json`.

### Openwave readback of an OBEX receive

On the finished stock L3 C2 state, the synchronous resource wrapper
opened `/UD/HTML/FX.XHTML` for both `file:/UD/HTML/FX.XHTML` and
`file:/UD/HTML/FX`. Both results were status 200 and `text/html`
(class 26). All 305 bytes matched the C2 archive stored by the native
provider and verified in cold NOR. The relative `file://FX.XHTML`
looked only under `/SDM/HTML` because the root probe found no
`/UD/HTML/TEST.XHTML`. It returned no body. The factory
`file://a_default.XHTML` returned the expected 3,048 ROM bytes from
the same starting state. The probe observed resource lookup and returned bytes.
A later native navigation took the same C2 bytes through markup
compilation and class-16 dispatch. The corrected retry completed
without the previous unmapped read. Both the C2 and ROM control
captures changed from the Tools menu to the same infrared activation
warning. The readiness retry dismissed the warning, observed native
browser readiness and reached the GPRS-unavailable screen. A later
keypad run opened the Go To URL editor. Both exact URLs subsequently
reached its scheme rejection before a target open, document dispatch or
Java boundary. A later stock link selection rendered the ROM control and
painted fragments of the C2 archive in the browser view.
[Foreground local-link results](#foreground-local-link-results).
[Task E receipts](openwave-jar-guest-save.md#task-e-openwave-lookup)
and [full editor-checkpoint retry](openwave-jar-guest-save.md#full-editor-checkpoint-retry).

### Local links and bookmarks

**Confirmed from ROM.** Stock HTML contains an anchor to
`file://a_default.xhtml` at mapped address `0x03A0A6E6`. The browser
gets the selected document tag at `0x03EB93C0`. An ordinary anchor
(tag `0x0A`) takes the `0x03EB9490` branch. The resolver at
`0x03EBFA58` also handles compact tags of kind `0x03`. The stock bookmark markup at `0x03FB4BCC`
includes the selected entry's `href`. Whether the bookmark editor
accepts these two `file:` URLs remains unknown.

**Inconclusive under L3.** In `C2_ACTIVE_WAP_L3_LINK`, both cases
started with the Go To URL form's Edit softkey still painted over the
bound native modal, view 481. Each left-softkey contact was acknowledged.
The final LCD showed the modal with `http://` and its Confirm softkey,
still in view 481. Both cases timed out waiting for browser view 1 at
epoch 180,767, before the fixture response or link selection. There was
no submission, target open, dispatch, rejection or Java boundary visit.
The receipt is `navigation-results.json`, SHA-256
`43ca614fed52efafaeee2fe1faed197af042ca76c9ba05a28ed235e7910f7b61`.

**Retry inconclusive under L3.** In `C2_ACTIVE_WAP_L3_LINK_RETRY`, both
cases resumed after modal confirmation and observed the original inline
End event at epoch 164,070. The controlled HTTP response call returned.
Both cases reached the 900-second limit while waiting for a foreground
link. The LCD and pixel write count were unchanged from the
after-edit capture, which still showed Go To URL. There was no link
selection or Java visit, so neither target was tested for rendering or
rejection. The HTTP response receipt recorded the call's return. It
cannot establish where the source page stopped between response handling,
compilation and foreground dispatch. The retry `navigation-results.json`
has SHA-256 `73954980fbc194d982977f91a7b5daa71ccfc29a2bebd48b3909973a4ead88e2`.

The revised [local-link probe](../../../scripts/audit_ot756_openwave_link.py)
uses the native local worker at `0x03EF15A4` and the existing
`file://a_wap.xhtml` resource. At the original compiler entry it replaces
one verified copy of the 1,922-byte ROM help body with the same-length link
fixture. The original source is at raw ROM `[0xA37B5F, 0xA382E1)` and
must match byte for byte before substitution. The script checks the
matching compiled-document dispatch and confirms the link in the active
document before pressing the stock Select key. It records the source
response, parser and dispatch separately from target opens, exact target
parser input, LCD paint, rejection and Java visits.

**Local-worker retry inconclusive under L3.** In
`C2_ACTIVE_WAP_L3_LINK_LOCAL_2`, both cases ended inline editing and
queued one request. The host URL check stopped each case at epoch
197,870, before the local worker ran. The foreground document, final
LCD and pixel count still matched the Go To URL form. Neither link was
selected and no Java boundary was recorded. The retry receipt
`navigation-results.json` has SHA-256
`cdc1419aa720abeba2ad9d75acaf12e09875caaa45214ce7464cecdca45fba0d`.

The earlier `native-calls-v2/short-browser-names.json` receipt records
`file://a_wap.xhtml/` as the canonical URL and a successful read of the
1,922-byte help page. The queue path calls the same native URL normalizer
at `0x03F33C90` before enqueueing. That explains the mismatch with the
probe's comparison against `file://a_wap.xhtml`. The failed receipt did
not capture the queued string. The probe now records it and accepts the
two exact spellings of that source. It also recognizes the documented
`file://a_default.xhtml/` spelling when attributing a ROM-control link or
error.

**Fixture compiled under L3, foreground navigation inconclusive.** In
`C2_ACTIVE_WAP_L3_LINK_LOCAL_3`, both cases queued `file://a_wap.xhtml/`
at epoch 197,870. The local response arrived at 198,132 and the original
parser returned class 16 with document handle `0x032FF180`. Dispatch
reported status 200 and class 16. The active view still referenced
the original Go To URL tag table `0x032FEB54` at epoch 206,494. The final
LCD was byte-identical to the browser-ready capture and showed Select
and Cancel. Neither target opened and no Java boundary was recorded.
The receipt SHA-256 is
`d433cef7aa228726ea8884facd16f70b0fb1dd70612f039fd37a0922a0cec649`.

Ending inline editing left the address form active. The probe now presses
the displayed Cancel softkey and checks that a different document has
returned before enqueueing. The old direct call to the worker also
skipped the native event continuation. The revised probe identifies the
request at `0x03EF13D4`, lets browser event `0x52` call the local worker at
`0x03EF0C56`, then checks the native continuation at `0x03EF0CD6` and the
fixture's anchor in the foreground document. It records document admission
and presenter events. The prior run did not capture the exact presentation
gate.

**Cancel confirmed under L3, request stalled.** In
`C2_ACTIVE_WAP_L3_LINK_LOCAL_4`, both cases returned to Browser menu with
row 7 selected at epoch 178,211. They queued the exact canonical fixture at
209,387 under controller `0x032FD144`, then stalled waiting for event
`0x52`. The active tag table stayed at `0x032FF218` and the final LCDs
matched the menu after Cancel. Neither target opened and no Java boundary
was recorded. The receipt SHA-256 is
`57ec5248ee02313c6a2a4c8cc9f3a9f46b6833b249886ed0608eadeb6c7f768e`.

The native event producer at `0x03EC2740` appends to the toolkit queue
at `0x03396DBC`. Normal browser UI processing calls the GUI pump at
`0x03E6E424`, which consumes the queue through `0x03EC27EC`. An earlier
inline typing check observed a handset contact prompting that same queue
to drain. The failed link run's receipt predates queue-state logging, so
the live packet and GUI guards at timeout are unknown. The probe now
verifies the fixture request at the queue head and the exact event packet
`(0x52, 1, 0)`. It calls the original GUI pump from the guarded GUI frame
when its gates permit it. With the event still queued and row 7 visible,
it can press Up once after restoring the frame. It records queue and
worker observations and saves `fixture-stall.ppst` on a stall after safe
frame restoration.

**LOCAL_5 installed both fixtures under L3.** The guarded GUI pump
processed event `0x52` on task `0x1BBC` at epoch 209,388 in both
cases. The local responses and stock compiler completed and the fixtures
reached the class-16 presenter with status 200. Both active tag tables
changed from `0x032FF218` to `0x032FF924`. Both final LCDs matched the
Browser menu after Cancel, with row 7 highlighted and 874,026 pixel
writes. The old probe reached the 1,200-second cap without pressing
Select. Neither target was opened, rejected, rendered, or passed to Java.
The completed receipt has SHA-256
`67f9d32474619b06fab5121bc06851940cf69fb86a814f8bda3c50124d1c2e81`.

**Confirmed offline from both stall checkpoints.** Each compiled fixture
has six tags and already has index 4 selected. Its kind-`0x03` tag
stores locator `0x00DC000F` at payload offset `0x08`. The locator points to
the `0xDC` anchor token 15 bytes into the compiled WBXML body. Its
`href` attribute references that case's exact target URL in the string
table. The previous probe inspected only kind-`0x0A` anchors and
kind-`0x17` actions. The stock browser's Select handler passes a kind-3 locator to
the WBXML resolver at `0x03EFEAC4`. The revised probe records that action
separately from a matching native target request. Rendering still requires
the expected target bytes and a matching Openwave LCD paint.

Add `--resume-fixtures C2_ACTIVE_WAP_L3_LINK_LOCAL_5` to reuse saved
fixtures alongside `--resume-form C2_ACTIVE_WAP_L3_ROM_INLINE_SUBMISSION`.
The probe checks the earlier receipt, active native anchor and durable
C2 bytes before using each saved fixture. A case with no published
fixture snapshot starts from the retained form. The offline `--plan`
validated both LOCAL_5 snapshots and let both cases skip fixture setup
in the subsequent guest runs.

**LOCAL_6 activated the ROM link under L3.** The stock Select action
resolved the compact anchor at `0x03EFEAC4` and queued
`file://a_default.xhtml/` at `0x03EF13D4`. Openwave read the exact
3,048-byte ROM-control body, compiled it and dispatched it as class 16
with status 200. It then opened `/SDM/HTML/a_directorymenu.GIF` and
stopped at Ogygia's GIF import stack guard. The final LCD showed
**Local link check / Open target**, the fixture. The ROM outcome is
**compiled, display unverified**. There was no browser rejection
or Java boundary visit.

**LOCAL_6 C2 was interrupted under L3.** Ctrl+C stopped observation
843 epochs after restoring the fixture. The Select contact was
acknowledged, but the receipt contains no target request, open,
rejection, or Java boundary visit. Its final LCD also showed the
fixture. The completed receipt has SHA-256
`55c50a84db3de6b2d7b0549bb87cded70f97a6a3ac37885b0b9583164b217128`.

**Offline follow-up.** The [GIF service](gif-library.md#virtual-library-policy)
now accepts word-aligned native SP and aligns its own callback frame.
The link probe binds a later paint to the compiled body of the exact
target request. A later emulator stop preserves any verified compiler
and dispatch result in the receipt. Both LOCAL_5 fixture starts passed
`--plan` again.

#### Foreground local-link results

**Confirmed under L3 in LOCAL_7.** The stock Select action followed both
anchors from the retained fixtures. Openwave used the exact target bytes
for compilation and dispatched each compiled document with status 200
and class 16. The probe observed the LCD paint for the matching active
document. Neither case reentered Go To URL or recorded a browser
rejection, a local loader error, a Java boundary visit or a NOR write.

| Target | Final LCD | L3 request epoch | L3 final epoch | Wall seconds |
| --- | --- | ---: | ---: | ---: |
| `file://a_default.XHTML` | Factory Tips page with its directory and settings icons | 245,806 | 253,978 | 340.78 |
| `file:/UD/HTML/FX.XHTML` | Raw ZIP fragments, including `PK`, `META-INF/MANIFEST` and `README.TXT` | 240,942 | 242,494 | 187.80 |

The ROM control opened `/SDM/HTML/a_directorymenu.GIF`, passed the former
[GIF stack guard](gif-library.md#virtual-library-policy) and painted
the page. C2's `rendered` receipt describes the browser paint. The
LCD shows a text rendering of portions of the archive byte stream.
The archive was already verified byte-for-byte in cold NOR.

Keep `C2_ACTIVE_WAP_L3_LINK_LOCAL_7/navigation-results.json`, SHA-256
`9c0f1aacdc8b773768e9e2ba68c6815268c21e1de76a88411d89d96e8ea770b5`,
and `03-of-20-browser-paint.png` and `04-of-20-after.png` from each
case. Each final PNG matches its browser-paint PNG byte-for-byte.

### Lookup limits

| Request | Native result |
| --- | --- |
| `file://abcd` | The browser recognized `file:` and looked under its HTML root. The wrapper returned zero with no body. A blank screen is compatible with a recognized scheme and a missing resource. |
| `file:///SDM/UD/JAVA/gulostale.JAR` | The path helper prepended the HTML root and attempted lookup below `/SDM/HTML//SDM/UD/JAVA`. The wrapper returned no body. |
| `file:/SDM/UD/JAVA` and `file:/UD/JAVA` | The native lookup returned no body for either directory name. |
| `file:/UD/JAVA/*` | The native loader attempted the literal `/UD/JAVA/*.dsc` lookup and returned no body. |
| `file:/SDM/TONES/alarmclock.SEQ` | The resource exists and holds 48 bytes in ROM. Its native type `0x01` has no browser MIME entry. The wrapper reached the fallback and returned zero with no body. |

The factory `/UD/JAVA/A5173381.JAR` entry holds a link to the ROM JAR.
The factory SpeedDevils entry `56183B5F.JAR` contains a complete JAR
directly in NOR. Their existence is established independently of the
browser. See [Java storage evidence](java-obex-export.md#jblend-launch-and-preservation-sources).

A disposable instance held a standalone copy of the original
`gulostale.JAD` at `/UD/JAVA/HEXCHECK.JAD`. The native filesystem opened
the copy and read back all 318 bytes. Openwave's local worker reached
the same directory but returned no document. See the
[JAR and JAD retest](openwave-wmlscript-file-access.md#jar-and-jad-retest) for the traced script results.

The path helper `0x03F1F2B4` prefixes a `//` resource name with the
chosen HTML directory. Firmware probes `/UD/HTML/TEST.XHTML` to select
`/UD/HTML`. The tested snapshot selected `/SDM/HTML`. A single leading
slash reaches the native filesystem with an absolute stem. The helper
bounds the name to its 99-byte buffer.

### Slash forms in the queued resolver

Headless trials restored the same F7 checkpoint for each URL. The browser had selected `/SDM/HTML` as its HTML root. The single-slash form opened and compiled the exact fixture from `/UD/HTML`. The other three spellings of the fixture returned local error 33.

| Supplied URL | URL at queued lookup | Native lookup stem |
| --- | --- | --- |
| `file:/UD/HTML/F0.XHTML` | `file:/UD/HTML/F0.XHTML` | `/UD/HTML/F0` |
| `file://F0.XHTML` | `file://f0.xhtml/` | `/SDM/HTML/f0.xhtml` |
| `file://UD/HTML/F0.XHTML` | `file://ud/HTML/F0.XHTML` | `/SDM/HTML/ud/HTML/F0.XHTML` |
| `file:///UD/HTML/F0.XHTML` | `file:///UD/HTML/F0.XHTML` | `/SDM/HTML//UD/HTML/F0.XHTML` |

The factory control `file://a_default.XHTML` opened `/SDM/HTML/a_default.XHTML` and reached the local response before the GUI pump hit the observation cap. The single-slash fixture trace entered worker `0x03EF15A4` and resolver `0x03EF12CC`, then used resource lookup `0x03EBC29C`, normalizer `0x03F1F2B4`, directory member lookup `0x03F1F8AC` and sidecar probe `0x03F1F4C8`. After local response entry `0x03EF1900`, content callback `0x03EBC364` read the fixture through native open `0x03B2DCC8`. The trials performed zero NOR operations.

### Resource formats

The Alcatel resource route checks resource metadata and resolves a
directory entry. The response uses native media types. The mapping
table at `0x03F7B680` includes Java archives and descriptors, common
images and audio, 3GP/MP4, vCard/vCalendar and MMS. The table alone
establishes the mapping for those types. The separate generic fallback
at `0x03E73498` simply returns zero. It supplies no further lookup if
the Alcatel route misses. The confirmed reads establish a local resource
route across several directories. They do not establish arbitrary file
access, playback or a browser export command.

### Validation

The original URL normalizer `0x03EF02C4` and local-object loader
`0x03EF121C` ran on disposable instances of the initialized browser
snapshot `native-browser-init-200/progress-0020.ppst`, SHA-256
`d6744755d92b14fb3f21891cc66eab9794cfd768045dc7515b6d0652a6237484`.
The probes passed arguments in scratch RAM and used the emulator's
existing support for missing mask-ROM primitives. The native loader
entered the Alcatel resource branch at `0x03EF12CC`, also used by the
queued document request path. File opens were observed at
`0x03B2DCC8`. Successful reads completed without programming or erasing
NOR. Direct calls to `0x03EBC364` supplied the literal name after
`file:` and a native buffer with the known original file size. The
callback has its own success result and checks the actual read length.
The NOR reads and the missing-file controls also used the
later `native-wap-enter-address-211/progress-0005.ppst` snapshot, SHA-256
`8a7ae7464b6a043532b57dab4d6002423e4c3ebe42a7f6e70084c7c8a0c723c4`.
Results are under the ignored local directory
`artifacts/devices/alcatel-ot756/openwave-file-audit/`. The focused ROM
library, flash, and logical sound inspection suite passed 245 tests
with the external firmware.

The short-address checks reused the same native loader and snapshots.
The bodies were checked against factory ROM or reconstructed NOR by
SHA-256. The per-address traces are in `native-calls-v2/short-*.json`
and `native-calls-later/short-standard-java.json` under that directory.
