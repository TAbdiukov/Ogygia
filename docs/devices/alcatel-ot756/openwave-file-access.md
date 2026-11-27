# OT-756 Openwave local file access

## Openwave browser access to local files

Openwave can read internal files on the original OT-756 firmware. Its
native local loader returned the complete factory GulosTale JAR, a MIDI,
a 3GP video, GIF and JPEG images, and built-in XHTML. Both the
extensionless GulosTale name and its full JAR filename work in the
firmware's single-slash absolute form. The loader also read both tested
JARs in the standard `/UD/JAVA` directory.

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
[JAR and JAD retest](#jar-and-jad-retest) for the traced script results.

The path helper `0x03F1F2B4` prefixes a `//` resource name with the
chosen HTML directory. Firmware probes `/UD/HTML/TEST.XHTML` to select
`/UD/HTML`. The tested snapshot selected `/SDM/HTML`. A single leading
slash reaches the native filesystem with an absolute stem. The helper
bounds the name to its 99-byte buffer.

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

## WMLScript VM access to local files

### WMLScript hex preview without Save As

The original VM read a local factory XHTML file as text and formatted
its first four characters as `3C 3F 78 6D`. The script put that string
in the browser variable `hex`. A compiled WML card's variable token
expanded to the same text using Openwave's document resolver. The
native Save As dispatcher and callbacks were never entered.

The probe started standards-format compiled WMLScript through its
original firmware entry point on the later initialized browser
snapshot. Each case used a fresh disposable instance. The script
made an ordinary `URL.loadString` call and the probe let the original
async worker open the file and deliver its response. The tests used no
keypresses and made no changes to the firmware.

| Local URL | Requested MIME | Native result |
| --- | --- | --- |
| `file://a_wap.xhtml` | `text/html` | Opened `/SDM/HTML/a_wap.XHTML`. All 1,922 response bytes matched the factory file. The VM received a string. |
| `file://a_ok` | `image/gif` | Rejected the MIME argument before queuing a request or opening the 276-byte GIF. |
| `file://a_ok` | `text/html` | Opened the GIF, then returned status 406 and no script body when the returned MIME disagreed. |
| `file:/SDM/UD/SOUND/tada` | `audio/midi` | Rejected the MIME argument before queuing a request or opening the 192-byte MIDI. |

The formatting script used `String.charAt` and a printable ASCII lookup
to calculate two hex digits per character. The standard String library
has no numeric character-code function. The firmware compiled a WML
card containing `$(hex)`, and its resolver expanded the resulting token
against the browser's live variables. Page-driven script launch and
LCD layout remain unverified. See §§9.3, 9.5, 10.14 and 11.2 of the
[WMLScript standard libraries](https://www.openmobilealliance.org/tech/affiliates/wap/wap-194-wmlscriptlibraries-20000925-a.pdf)
and §10.3.1 of the [WML 1.3 specification](https://www.openmobilealliance.org/tech/affiliates/wap/wap-191_104-wml-20010718-a.pdf).

The tested path supports a hex preview of known ASCII text served with
its matching text MIME type. The same MIME checks exclude the factory
3GP type listed above.

No working inline JavaScript or `javascript:` execution path was
established in this Openwave 6.2 build. Openwave lists ECMAScript among
its version 7 additions. The OT-756 dispatches compiled WMLScript
responses as `application/vnd.wap.wmlscriptc`. None of the 37 inventoried
factory XHTML pages invokes a script, and the factory ROM file catalogues
contain no compiled WMLScript file. Launching a compiled script from a
local file URL remains unverified.
[Openwave Mobile Browser 7 datasheet](https://www1.lasalle.edu/~beatty/430/wireless/toolkit/client_tech_and_sdk/pdf/DS_MobileBrowser7.0_0103.pdf)

### JAR and JAD retest

The same compiled WMLScript probe called `URL.loadString` for the
factory archive, the factory descriptor URL and the standalone copy.
None entered the Save As dispatcher or callbacks.

| Request | Requested MIME | Native result |
| --- | --- | --- |
| `file:/SDM/UD/JAVA/gulostale.JAR` | `application/java-archive` or `application/java` | Invalid script value. No request queued and no file opened. |
| `file:/SDM/UD/JAVA/gulostale.JAR` | `text/vnd.sun.j2me.app-descriptor` | Opened the JAR. The response callback compared its canonical MIME `application/java` and returned integer 406 with no script body. |
| `file:/SDM/UD/JAVA/gulostale.JAD` | `text/vnd.sun.j2me.app-descriptor` | The local worker opened `gulostale.JAR`. The same MIME check returned integer 406 with no script body. |
| `file:/UD/JAVA/HEXCHECK.JAD` | `text/vnd.sun.j2me.app-descriptor` | The local worker checked the directory and `HEXCHECK.dsc`, then returned its lookup error 33. The script received the error and no body. |

The standalone copy was created with the original native file API as
Java descriptor media type 35. The probe independently reopened it
through the filesystem and checked the bytes against the factory ROM.
Omitting the suffix from `file:/UD/JAVA/HEXCHECK` produced the same
lookup error. The Openwave local MIME table includes media type 35 as
`text/vnd.sun.j2me.app-descriptor`. The tests establish a lookup
failure for this file. The `A5173381.JAD` factory link was also tried.
The worker selected `A5173381.JAR` and exceeded the call budget before
returning a result to the VM.

In a separate response control, the probe supplied the genuine
318-byte descriptor and its matching MIME to the native response
handler at `0x03EF1B54`. The MIME check passed. The script returned a
string with all 318 original bytes, SHA-256
`a58eb3371748105f5708f5b98b8669feed2d8e8abc77fe04e78559e50791e8a2`.
This control exercised response handling and VM delivery. Its body came
from the probe fixture.

The results are in `wmlscript-java-read/`, `wmlscript-java-link-read/`,
`wmlscript-standalone-jad-v2/`, `wmlscript-standalone-jad-stem/` and
`wmlscript-jad-response-control/`, each with a `results.json` in the
ignored audit directory.

### Native script evidence

- The script initializer at `0x03EF5C80` validates the compiled program
  and its named entry. The VM dispatcher `0x03F0C048` calls
  `URL.loadString` at `0x03F5B834`. For a nonempty argument it
  requires a single `text/*` MIME type.
- The queue at `0x03F4E81C` adds the MIME to the Accept header.
  The worker at `0x03EF15A4` calls the local loader at `0x03EF12CC`.
  The response callback at `0x03F4E9AC` checks the returned MIME
  before supplying the body to the VM continuation.
- The formatting probe exercised `WMLBrowser.setVar` at
  `0x03F2126C` and read the value back through `0x03F08754`.
  The compiler at `0x03EB4B50` produced the WML variable token.
  The probe passed that token, the compiled string table, and the live
  variable context to the document resolver at `0x03F2563C`.
  The read traces and formatting result are in
  `wmlscript-compiled-read/results.json` and
  `wmlscript-hex-preview/results.json` under the ignored audit directory.
