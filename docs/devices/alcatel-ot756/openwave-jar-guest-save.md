# OT-756 Openwave JAR saving in guest storage

On the tested firmware, normal Openwave navigation sends a local JAR to
the Java download handler, even with a `.BIN` suffix in the URL. The
stock Save As path rejects JAR content. A separate test used the original
resource loader and filesystem functions to save a factory JAR under a
custom `.BIN` filename in `/UD/INBOX`. The copy tests used disposable guest
storage and no keypresses.

## Stock handset saving

The user manual describes **Save Items** for images and sounds and
describes application downloads under **Games & Applications**.
These are separate routes in the firmware.
[Alcatel OT-756 manual, §§11.5 and 14.3](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf)

- An address entered in the browser or passed from `WMLBrowser.go`
  uses ordinary document navigation. The worker at `0x03EF15A4` passes
  the JAR response to `0x03F32808`, which sends MIME class 1 to the Java
  download handler at `0x03EC6FC0`. The earlier navigation probes
  stopped at that handler. [Native navigation evidence](openwave-wmlscript-file-access.md#browser-navigation)
- Save As uses a separate path. The browser writes `saveas.name` and
  `saveas.content` before it can send the body through `saveas.data`.
  The name callback at `0x03E74A86` supplies the basename. The content
  callback at `0x03E74B54` rejects JAR media type 36 with `-102`
  before the file creator can run. Changing the proposed filename
  leaves the content classification intact.
  [Native Save As evidence](openwave-file-access.md#viewing-and-saving-loaded-content)

The custom-name test passed the MIME from a real GulosTale response to
the original Save As callbacks. The name `custom.bin` prepared basename
`custom`. The content callback returned `-102` and cleared the save
context. The original Save Items setup at `0x03F5F0D8` returned 19466
before file creation or writing. With the same name and the factory
MIDI response, setup accepted type 4 and selected
`/UD/INBOX/custom.MID` as the staging path.

### Media Album and Java management

The user manual lists launch, information, download, delete and
classification for installed Java applications. The documented
Album rename and folder operations cover images, sounds and videos.
Neither list exposes an operation to duplicate a JAR under a chosen
filename. [Games & Applications options](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf#page=43)
[Media Album options](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf#page=36)

In the supplied decompilation, Album rename at `0x03C43B1A` resolves
the existing file ID and builds the new path with the old directory
and extension and the requested basename. This operation renames
the file in place. The direct GUI caller of the native media-copy
routine `0x03C44274` takes only its image and sound branches for
that action. The lower-level routine can handle a Java category,
whose completed-file notification can itself enter the installer.
[Native completed-file notification evidence](jar-transfer-evidence.md#original-completed-file-producer)

## Non-navigating resource read

The synchronous resource wrapper at `0x03EF0614` normalizes the URL
and obtains the resource through `0x03EF121C`. It returns the body
handle, the header MIME, the native MIME class, and the response status
to its caller. Browser resource helpers use this internal operation
before deciding how to consume the returned object.

The wrapper returned status 200, class 1 and the original
`application/java-archive` MIME for the ROM GulosTale JAR, its
`/UD/JAVA/A5173381.JAR` link, and the NOR SpeedDevils JAR.
All three bodies matched the known archive hashes. The navigation
dispatcher, Java download handler and Save As call counts stayed at
zero.

### Static resolver and raw-read boundary

`0x03EF12CC` receives a `file:` URL handle. Its first two callbacks through `0x03F4D140` obtain the member's MIME and optional charset via `0x03EBC1F8` and `0x03EBC154`. The repeated size lookups at `0x03EF1302` and `0x03EF1322` use the same ROM literal `body` at `0x03F7F480`. The resolver returns success and supplies MIME, charset, byte count and an auxiliary byte to its caller. The path normalizer `0x03F1F2B4` keeps single-slash paths absolute and roots double-slash paths in `/UD/HTML` or `/SDM/HTML`, selected by the `/UD/HTML/TEST.XHTML` probe. Media type 36 maps to `application/java-archive`. The selected member and its metadata determine that MIME.

The synchronous caller `0x03EF121C` uses the returned byte count to call `0x03EA5F74` at `0x03EF1276`. The veneer enters copied `0x000153F4`, which allocates the destination and calls the copied veneer `0x00011DC4` from `0x00015424`. That veneer targets the original reader `0x03EBC364` directly. The reader opens the selected member, reads the requested byte count and checks the actual count. Both copied spans match the original image and the retained snapshot. The synchronous path returns the body handle to its caller.

Ordinary navigation sends a successful local result through `0x03EF1900`, which classifies the archive MIME as 1. The document dispatcher calls the Java download handler `0x03EC6FC0` at `0x03F3295C`. Changing the URL suffix to `.BIN` can still select the same JAR member and dispatch class. The multipart encoder is a separate synchronous consumer at `0x03F481FA`. It places the returned body and its MIME into the form part at `0x03F4821A`. The native F2 replay verified that flow for `file:/UD/JAVA/A5173381.JAR`. The staged part matched all 108,981 factory archive bytes, and the monitored Java import sites recorded zero hits through the network handoff. [F2 factory JAR result](openwave-forms-l3.md#f2-factory-jar-result)

## Guest filesystem save

The probe kept the original resource body locked and passed slices
of its guest memory directly to the native filesystem writer.
The generic file open at `0x03B2DCC8` created the explicit
`/UD/INBOX/GULOSAVE.BIN` path with the same exclusive-create mode
used by the stock media creator. The write entry at `0x03B2E80C`
reported the accepted length. The path retained its `.BIN` suffix
while the loaded resource retained its JAR MIME.

### Factory archive through EOF

On the settled Home snapshot, the original scheduler ran the
filesystem jobs while the probe supplied 512-byte slices of the
native GulosTale body. The filesystem accepted all 108,981 bytes and
closed `/UD/INBOX/GULOSAVE.BIN`. After the first native storage drain,
the original file reader reopened that path and matched every byte
through EOF. The second drain also reported idle. The file ID was
`0x80000677` and its SHA-256 was
`b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`.
The only observed browser call in the monitored paths was the local
resource loader. Java download, installer notification, and Save As
stayed unvisited.

The original harness indexed `java_install_requested` after the two
idle checks and full readback. Native file transfer emits that field
only for Java-package operations, so the generic receipt raised a
`KeyError` before the harness could serialize the in-memory NOR.
The [corrected check](../../../scripts/ot756_guest_save_receipt.py)
accepts the missing field and still rejects an actual installer
request or incomplete readback. The check passed against the retained
native receipt. The full rerun was stopped before persistence, so a
fresh-boot read from a retained backing remains unverified.

### Earlier write limits

With direct calls on the saved browser task, the first attempt
accepted 32,768 of 108,981 bytes through eight complete write calls.
The ninth call exhausted the execution budget before it returned.
Reconstructing that attempt's scratch NOR found no committed
`GULOSAVE.BIN` entry. A scheduled retry on the same browser snapshot
passed the earlier stall and accepted at least 98,304 bytes.

### Complete same-instance control

A separate control created a genuine 305-byte archive with a manifest
and a text file at `/UD/JAVA/WAPCHK.JAR`. The archive contained no
executable classes. The original Openwave wrapper reopened it from
guest storage and returned status 200, class 1 and
`application/java-archive`. The guest filesystem wrote the full body
to `/UD/INBOX/JARTEST.BIN` and closed it successfully. Reopening the
custom name returned all 305 bytes through EOF. The archive matched
SHA-256 `89ad9a1af450e0595787b4921e9a62de39e075566246b3954aa7b6325aa97d34`
and both ZIP members passed CRC validation. No Java handler, installer
notification or Save As callback ran. The native queue still reported
busy in this first complete readback.

### Custom extension and an occupied destination

A separate run loaded the same 305-byte guest fixture with the
original Openwave resource wrapper and wrote its body to
`/UD/INBOX/WAPCOPY.ARC`. Native lookup returned distinct file IDs
`0x80000676` for the source and `0x80000677` for the copy. A second
exclusive create at the same destination returned `0x10003467`.
The existing destination retained its file ID. Native reads through
EOF confirmed that the source and copy still contained the same
305 bytes. Both ZIP members passed CRC validation.

The watched calls recorded the local resource loader. Navigation,
Save As, the completed-file notification and Java installation were
unvisited. The native queue still reported busy. This establishes a
separate guest file and collision behavior in the running instance.
The probe recorded counts, IDs and a digest without writing an
archive file to the host.

## Alternate extensions in Openwave

Changing the suffix in a `file:` URL left the resolved file and MIME
unchanged in six resource queries. The test left both source files in
place. The native opens and response hashes identify which file each
query returned.

| Requested path after `file:` | Opened file | Response |
| --- | --- | --- |
| `/SDM/UD/JAVA/gulostale` with `.BIN`, `.TXT`, `.ZIP`, `.MID` or `.JAD` | `/SDM/UD/JAVA/gulostale.JAR` | 200, `application/java-archive`, class 1, exact 108,981-byte archive |
| `/UD/JAVA/56183B5F.BIN` | `/UD/JAVA/56183B5F.JAR` | 200, `application/java-archive`, class 1, exact 112,211-byte archive |

A separate normal navigation run queued
`WMLBrowser.go("file:/SDM/UD/JAVA/gulostale.BIN")` through the original
VM and navigation worker. The worker opened `gulostale.JAR` and
dispatched the same MIME class and body length. The test stopped at
the entry to the Java download handler, before installation. The VM's
resource body slot stayed empty during navigation.

### Lookup of an actual guest BIN file

After the filesystem read back the 305-byte archive at
`/UD/INBOX/JARTEST.BIN`, the Openwave resource wrapper returned a
null handle for that exact URL, the bare stem, and the same stem with
`.JAR`. For each query, the native trace showed the `.dsc` probe and
the directory open. Openwave never opened the `.BIN` file itself.

As a control, the same native writer saved the 192-byte factory
`tada.MID` as `/UD/INBOX/MIDICTRL.MID`. Openwave opened that file
and returned status 200, class 41 and `audio/midi`, with the same
SHA-256 as the factory source. This confirms that the directory and
the way the test created the file were usable by Openwave.

## What starts the copy in the RTOS

No stock initiator for an ordinary, independently named guest copy of a Java
archive was found in the paths examined. Stock JAR navigation opens
`/FILO/tmp/ota_opwv_tmp.JAR` in the Java installer workflow. The larger-budget
trace reached the staging writer with the whole archive and ended before the
write returned. The earlier independent copy used guest scheduling for
filesystem work after the harness supplied the destination. This audit leaves
open whether a failed or interrupted installation can leave the browser's
temporary resource in storage.

| Area | Status | Finding and coverage |
| --- | --- | --- |
| H1. Type tables | Confirmed | Decoded both complete ROM tables and enumerated the 25 MIME rows registered in the initialized browser state. Traced `0x03EB4C94`, the immediate document dispatch at `0x03F32808`, and the local fallback. See [MIME tables](#mime-tables-and-immediate-dispatch). |
| H2. Java handler exits | Unresolved | The JAR route chose a firmware-owned staging stem. Static inspection followed all branches of the entry function and its immediate staging, validation, status and cleanup calls. The terminal storage inventory for the six requested outcomes remains incomplete. See [Java staging and exits](#java-staging-and-exits). |
| H3. Loader callers and messages | Unresolved | Full-image direct-call and literal scans exposed another direct caller of `0x03EF121C`, a content-reader veneer, and a document response callback. Resolved the worker event `0x52` and Java notification `0x5318`. Computed calls, all veneer users and the complete task message sets remain open. |
| H4. Other producers | Unresolved | The completed move/receive and copy routines converge at `0x03C42D06`. Traced that link from the OBEX file provider. The later audit separates named PUT from response-header generation. Other requested producers remain unverified. |
| H5. Settings and flags | Not found | Followed the Java handler's context flags, space and directory selection in `0x03F47580` and the MIME and Save As branches in `0x03E73B6C–0x03E74D10`. No setting that chooses an ordinary JAR filename or changes JAR dispatch was found in those paths. The persistent settings store and menu/property readers were outside this search. |
| H6. Adjacent typed saves | Confirmed | The Save As callbacks select a media type from MIME and supply the bytes to the filesystem. MIDI, GIF and 3GP have separate evidence below. Only MIDI has complete readback in the retained controls. |
| H7. HTTP response fixture | Not found | Searched `src/ot756`, `devices/alcatel-ot756` and the OT-756 guide for HTTP/WAP gateway, GPRS, PPP and packet-data support. Found no host HTTP response fixture wired to the guest browser. An end-to-end request with a chosen `Content-Type` and its resulting save are unverified. |
| H8. Re-reading | Confirmed | Followed `0x03F1F2B4`, `0x03F1F4C8`, `0x03F1F538`, `0x03F1F778` and `0x03F1F8AC` and checked retained BIN and MIDI traces. The directory opens in both tests. Only the recognized typed file reached the content open. The exact directory entry rejection predicate remains open. |

### Confirmed

- The ROM literal at `0x03EC70CC` points to `internal:midpota/jad`, and the
  pointer at `0x03EC70D0` selects `0x03F47A38`. Classes 1 and 28 select the
  Java handlers in the normal document dispatcher.
- The native Java receiver consumes `0x5318` and routes to `0x03B012AC`.
  Prior completed-file runs establish Java installation and registration for
  that producer. The browser OTA path uses the Java interface via `0x03E72922`
  and `0x03E7293C` to check suite properties. Its separate resource-move
  stage constructs a name from the suite identity. [Installer receiver and registry evidence](jar-transfer-evidence.md#construction-and-dispatch-guards)
- The headless OT-756 keypad API exists. `board.keypad.set_host_key` drives
  physical contacts, and a bounded Back-key check reduced the native editor
  count from seven to six. The OT-756 CLI has no general `--input-script`
  option. The comparison below used a compiled `WMLBrowser.go` input on a
  saved browser state. It observed the original browser code with no patch or
  supplied save filename. It did not exercise the Install prompt's keys.

### Inferred

- The fixed staging stem, Java MIME selection, manifest extraction and
  `internal:midpota/*` continuation explain the JAR write as an installer input.
  A residual temporary resource could result from an interrupted create or
  write, or from a later error that leaves the resource pending cleanup. It
  would take a native filesystem inventory after each exit to distinguish those
  cases and establish whether any complete archive survives.
- The BIN result is consistent with extension/media admission after the native
  directory lookup. A descriptor and the typed-directory fallback offer
  distinct ways to identify the body. The trace covers an absent descriptor
  for the BIN fixture and does not settle the behavior with a real descriptor
  or the first failing comparison for its directory entry.

### Unknown

The session did not establish all post-exit filenames, the complete
browser/download message map, receive-side naming and validation for every
producer, persistent routing settings, PNG and JPEG save readback, end-to-end HTTP,
or cold-boot visibility of any browser OTA staging artifact. Resolving those
needs a stock run through the installer prompts with before/after native
directory and registry enumeration, followed by a drain and reboot. A stock
transport or verified handset capture is needed for HTTP and wireless receive
results. Addresses serve as names here. The 16 MiB input is the complete
supplied NOR image. The emulator supplies the missing mask-ROM primitives
through its existing compatibility layer.

### Java staging and exits

`0x03EC6FC0–0x03EC70C8` has one physical return at `0x03EC704A`.
`0x03F47580` queries free space through `0x03E6ECF8`, appends
`/ota_opwv_tmp` to the returned temporary directory, and selects the Java
destination directory separately through `0x03F47204`. `0x03F47738` takes the
temporary stem, archive MIME and body. It checks for a previous resource,
can remove it through `0x03EBBCC8`, and calls `0x03EBBF64` and `0x03EBC5E8`
for creation and writing. The resource layer has a `.dsc` path and a MIME to
extension path at `0x03F1F778`. The latter calls `0x03C4535E` with the media
byte from table row 29 for `application/java-archive` (36, `.JAR`).
`0x03ECC8C8`, `0x03ECC40C` and `0x03F47B68`
then access archive metadata, parse properties and check the suite. The
larger-budget trace observed opens of `/FILO/tmp/ota_opwv_tmp.dsc` and
`/FILO/tmp/ota_opwv_tmp.JAR`, and entry to the resource writer with all
108,981 bytes. It did not establish how many bytes were accepted or what
survived a filesystem drain. The confirmation callback and Java result
processing continue after the entry function returns.

The parsed properties generate a second staged member before the
confirmation continuation. After `0x03F47B68` succeeds, the call at
`0x03EC706E` enters `0x03F477E0`. It reads the same resource stem from
context `+8` and calls `0x03F47738` at `0x03F477FE` with member
`jad`, MIME `text/vnd.sun.j2me.app-descriptor`, and the flag that skips
deleting an existing resource at `0x03F47764`. Static path selection
therefore yields `/FILO/tmp/ota_opwv_tmp.JAD` alongside the JAR and a
new keyed record in the same descriptor. This branch occurs even for
a standalone archive that entered without a separate descriptor.

The post-validation branch at `0x03F4795E` calls `0x03F473C8`. It joins the
Java directory and the derived suite stem, checks for an existing destination,
and can delete that destination resource at `0x03F47400` before calling
the move at `0x03F4740C`. Resource move `0x03EBBEC0` calls
`0x03F1FEAC` with mode 1 at `0x03EBBF36`. Resource delete
`0x03EBBCC8` uses mode 2 at `0x03EBBD26`. Both form the directory
and stem, enumerate filenames, and compare the stem at `0x03F1FF8C`.
The matched entry's suffix is passed at `0x03F1FFB2` to
`0x03F1FC7C`, which renames at `0x03F1FD5C` or deletes at
`0x03F1FD70`. The operation applies to matching members that are present,
including the `.JAR`, generated `.JAD` and `.dsc` for this resource.
The rename is a sequence of per-file operations. A later refusal can
therefore leave a partially moved resource.

Stem generation at `0x03F47104`
uses the Java naming interface `0x03E729A2 → 0x03CF0A1C → 0x03B00E1A`.
The last routine calls the same CRC helper `0x03B00DAE` used for suite identity.
`0x03B00D34` formats it as eight uppercase hexadecimal digits. This predicts
a suite-derived `.JAR` name under the Java directory through the typed
resource path. The exact filename and resulting file IDs require a successful
stock run past the prompt.

| Outcome | Checked path | Guest file afterwards |
| --- | --- | --- |
| Success | After both stage writes, `0x03EC70B8` makes the `internal:midpota/jad` continuation with callback `0x03F47A38`. The suite resource move is a later branch through `0x03F473C8` and `0x03EBBEC0`. | The resource has `body` and `jad` members with the common stem. Static code selects a suite-derived destination. The final filenames, registry entry and temporary-resource removal were unobserved. |
| User cancel | `0x03F47A38` checks context status byte `+0x1C`. If nonzero it takes the stage handle at `+8` and calls resource deletion at `0x03F47A9A`, after closing or cancelling the outstanding transfer where applicable. | This branch requests deletion of the matching staged `.JAR`, `.JAD` and `.dsc` that exist. The status set by the user action and final directory contents were unobserved. |
| Verification failure | Archive/metadata parse failure at `0x03EC7040` reports status 6 at `0x03EC7044` and goes to the return. A failure from `0x03F47B68` branches to context cleanup at `0x03EC7062`. | The first stage writer has returned success. Both exits bypass the generated JAD call. `0x03F4708C` releases context handles. Neither immediate exit contains an explicit stage delete. A later static pass found the [Openwave initialization sweep](#t7-java-stage-exits-and-the-initialization-sweep). |
| Descriptor mismatch | Property comparisons at `0x03F47B96` and `0x03F47BA8` can branch to status 5. This is relevant to the common JAD/JAR validation path. The standalone JAR entry initializes its context separately. | A separately staged file is possible before this branch. No mismatch fixture or terminal listing established whether it remains. |
| Storage full or later write error | At `0x03F475BE` the preflight compares the body length against free space and returns 1 when the length exceeds it. `0x03EC7000` goes to reporting and context cleanup. A later writer error takes the status-6 branch at `0x03F477B8`. Both stage calls have error edges to `0x03EC7076`. | The preflight bypasses new file creation. The first writer can already have replaced an older stage. If the second writer fails, the JAR stage was already made. No direct rename or delete occurs in the common error block. |
| Already installed | Java suite checking is called at `0x03F47C00`. If the later resource move is reached and finds a resource at the suite-derived stem, `0x03F47400` deletes it before the move. The browser also has old-version presentation strings. | The prior installed resource and temporary files must be checked separately. Browser replacement admission and final files were unobserved. [Native replacement evidence](jar-transfer-evidence.md#native-registration-completion-and-replacement) |

The native code can name the staging stem, delete the resource and continue
into the Java installation route. A stock action that moves a leftover from
this route into the Album or assigns it a new ordinary filename was not found
in those calls or the Album copy caller at `0x03DC2FB4`.

### Adjacent paths

- **Typed browser saves.** `0x03E74B54` searches all 31 local MIME rows and
  checks media 35 and 36 before `0x03E737F4` can create a file. The data
  callback uses `0x03C43648` and `0x03C444FE`. It uses the MIME label for
  admission, selects a suffix with `0x03C417DA`, and writes supplied chunks.
  No ZIP or media-signature check was found in that callback chain. Display,
  player, and receive validators are separate. The basename is selected by
  the Save Items source or label and has its suffix stripped before path
  construction. Recorded staging paths were `/UD/INBOX/tada.MID`,
  `/UD/INBOX/Blind.3GP` and `/UD/INBOX/OK.GIF`. JPEG and PNG map to native
  media 15 (`.JPG`) and 16 (`.PNG`). Those rows share the ordinary staging
  category used for the three tested paths. `0x03E73822–0x03E7382C` selects
  a separate category for vCard and vCalendar, whose destination was not
  exercised. No PNG or JPEG Save As write or final folder was observed.
  The receive audit below traces both Inbox and vCard/vCalendar paths. Individual writes and
  later validation for those media were outside the session.
  [Typed controls](openwave-file-access.md#viewing-and-saving-loaded-content)
- **Completed media receive.** `0x03C43D84` and `0x03C44274` can notify the
  Java callback for category 28. The completed move/receive scan yielded ten
  direct call sites and a literal pointer at raw offset `0x701738`. In the
  OBEX bank that pointer belongs to the veneer at `0x02F0172C`, called from
  receive completion at `0x02EF56B4`. Named PUT reaches path preparation
  for Java types in the 74-row configuration. Completion, destination and
  payload validation for those types remain unverified.
  [Named PUT and response-header evidence](java-obex-export.md#named-put-admission)
- **Other receive producers.** The scope and remaining evidence gaps differ
  by transport.

  | Producer | Search evidence and limit |
  | --- | --- |
  | Messaging attachments | The MIME tables contain MMS class 10 and local row 28. The `0x03C43D84` direct callers were enumerated. No attachment-to-Java call chain or destination was established. |
  | WAP push | The built-in table contains connectivity, MMS and DRM MIME entries. The literal `wap.push` scan had no hit. Binary message dispatch and attachment storage from WAP push remain untraced. |
  | Bluetooth | No `Bluetooth` ASCII literal was found over the 16 MiB image. Hardware and transport dispatch coverage is open. |
  | OMA descriptors | `application/vnd.oma.dd+xml` occurs at `0x03FC41E5` and `0x03FC8350`. The strings alone leave receiver binding, validation and naming open. |
- **Network delivery.** HTTP would supply a response `Content-Type` before
  MIME classification. The Save As callbacks are a verified typed write
  boundary for controlled media inputs. Whether a stock HTTP response reaches
  that boundary with its body and header was untested. This concerns a
  network-delivered body and cannot establish a local JAR copy.

### Implication for an emulator save action

| Option | Requirements and handset comparison |
| --- | --- |
| Stock initiator | Requires a stock action or event whose firmware-selected destination is an ordinary guest file and whose output can be read back. No such initiator was identified here. A verified one would exercise the same action on both emulator and handset. |
| Explicit emulator save | Requires a requested destination, the native resource read and filesystem calls, and close/drain/readback. The emulator supplies the copy action and filename. The write runs in the original guest filesystem. The tested handset actions did not expose this combination. |
| Reuse of Java staging | Requires observations of a complete, readable file and its lifetime across Java outcomes, plus a supported way to move it before cleanup. The handset controls staging and the installer can remove it. An emulator that captured it outside that lifetime would add a host preservation action. |

### Evidence appendix

The audit uses execution-view addresses for named code and tables. The static
[inventory script](../../../scripts/inspect_ot756_openwave_routes.py) checks the
firmware identity and scans the full interval of raw offsets
`[0x000000, 0x1000000)` for Thumb-1 `BL`, ARM immediate `BLX`, even-aligned
absolute words with and without the Thumb bit, and ASCII strings. Its displayed
address is raw offset plus `0x03000000`. At the OBEX secondary mapping an
execution address is raw offset plus `0x02800000`. The scan emits candidates
from code and data. Relative tables, copied code, computed calls and overlays
require separate analysis.

#### MIME tables and immediate dispatch

`0x03EB4C94` searches 29 built-in MIME names at `0x03F8064C` with stride
`0x24`. The alias byte at `+0x10` makes row 2 return class 1. A match in
the runtime extension registry at `0x032FA68C` returns its index plus 30.
The two prefix branches after the registry map `text/` to class 27 and
`multipart/` to class 23. The classifier ends at class 0 on a miss. The flags
at built-in offset `+0x0C` or registered-row offset `+4` affect the dispatcher.
In `0x03F32808–0x03F329A0`, statuses `0xCC` and `0xCD` go to cleanup at
`0x03EC6E24`. Otherwise flags `0x20` and `0x800` enter `0x03EC71B0` before
the `0x400` rendering test at `0x03F3285C` can call `0x03F32CFC`. The
remaining fall-through compares the class byte and uses the cases below.

| Built-in class or row | MIME | Immediate targets in the inspected dispatcher and table |
| --- | --- | --- |
| 0, 3, 4 | Unknown, `application/octet-stream`, `application/smil` | Default rejection `0x03F32964` for the unchanged class. |
| 1, alias row 2 | `application/java`, `application/java-archive` | `0x03EC6FC0`, Java staging. |
| 5, 6 | `application/vnd.phonecom.mmc-wbxml`, `application/vnd.phonecom.mmc-xml` | Class 5 enters `0x03EC70D8`. Row 6 has parser `0x03EB4B7C`. |
| 7, 8, 9 | `application/vnd.uplanet.cacheop-wbxml`, `text/vnd.wap.connectivity-xml`, `application/vnd.wap.connectivity-wbxml` | Class 7 calls `0x03EB2A68`. Row 8 has parser `0x03EB4B2C`. Row 9 has `0x03EB4A28` and a completion case at `0x03F328D0`. Cache and provisioning writes were outside the file-save check. |
| 10–15 | `application/vnd.wap.mms-message`, `application/vnd.oma.drm.message`, `application/vnd.oma.drm.content`, `application/vnd.wap.multipart.{alternative,mixed,related}` | Default at the unchanged class. MMS, DRM and multipart consumers outside this dispatcher are untraced. |
| 16, 17 | `application/vnd.wap.wmlc`, `application/vnd.wap.wmlscriptc` | `0x03EC71B0` and `0x03EC7554` respectively. Class 16 has parser `0x03EB4DAC`. |
| 18, 19, 26, 29 | `application/vnd.wap.xhtml+xml`, `application/xhtml+xml`, `text/html`, `text/vnd.wap.wml` | Shared parser `0x03EB4B50`. The unchanged class has no dedicated case at `0x03F32808`. |
| 20, 21 | `image/bmp`, `image/vnd.wap.wbmp` | `0x03EC71B0` through flag `0x20`. |
| 22–25 | `multipart/{alternative,mixed,related}`, `text/css` | Default at the unchanged class. |
| 27 | `text/plain` | Parser `0x03EB4BA0`. The unchanged class has no dedicated case. |
| 28 | `text/vnd.sun.j2me.app-descriptor` | `0x03EC6F04`, Java descriptor handling. |

The local mapping at `0x03F7B680–0x03F7B870` has 31 rows of 16 bytes.
It holds the MIME pointer at `+4`, flags at `+8` and media type at `+12`.
Static rows and runtime classes differ. The following includes every row,
with the registered class read from the initialized address-entry snapshot.
All registered rows enter `0x03EC71B0` through flag `0x800`. This is a
response handler. The evidence for ordinary file writes is in the separate
Save As callbacks.

| ROM row | MIME | Media | Registered class |
| --- | --- | --- | --- |
| 0, 1 | `audio/iMelody`, `text/x-imelody` | 0 | 30, 31 |
| 2–4 | `image/jpeg`, `image/jpg`, `image/pjpeg` | 15 | 32–34 |
| 5 | `image/gif` | 14 | 35 |
| 6 | `image/png` | 16 | 36 |
| 7 | `image/vnd.wap.wbmp` | 12 | 37 by registry order, built-in 21 wins a direct MIME match |
| 8, 9 | `image/bmp`, `image/x-bmp` | 13 | Built-in 20, registered 38 respectively |
| 10, 11 | `text/x-vCalendar`, `text/x-vCard` | 28, 27 | 39, 40 |
| 12–15 | `audio/midi`, `audio/x-midi`, `audio/mid`, `audio/x-mid` | 4 | 41–44 |
| 16 | `audio/sp-midi` | 5 | 45 |
| 17, 18 | `audio/AMR`, `audio/x-amr` | 3 | 46, 47 |
| 19, 20 | `audio/wav`, `audio/x-wav` | 7 | 48, 49 |
| 21–24 | `audio/mp3`, `audio/x-mp3`, `audio/mpeg`, `audio/x-mpeg` | 6 | 50–53 |
| 25 | `video/3gpp` | 19 | 54 |
| 26, 27 | `video/mpeg4`, `video/mp4` | 20 | Unregistered in this state |
| 28 | `application/vnd.wap.mms-message` | 31 | Built-in 10 |
| 29, 30 | `application/java-archive`, `text/vnd.sun.j2me.app-descriptor` | 36, 35 | Built-in 1, 28 |

For `file:` URLs, `0x03EF12CC` uses Alcatel resource lookup. `0x03F1F4C8`
probes the `.dsc` sidecar and `0x03F1F8AC` can fall back to native directory
resolution. MIME comes from the resource metadata and media mapping and is
classified on the response at `0x03EF1964`. The fallback at `0x03E73498`
returns zero. In the retained BIN control the native file API reopened
`/UD/INBOX/JARTEST.BIN` and read 305 bytes. Browser lookup only showed
`/UD/INBOX/JARTEST.dsc` and `/UD/INBOX`. The MIDI control showed these same
types of probe followed by a real `MIDICTRL.MID` open and 192-byte class 41
response. The browser was able to use `/UD/INBOX` through its typed resolver.

#### Loader references and message boundary

- `0x03EF0614` has direct calls at `0x03EB0B5C` and `0x03EF755C`.
  `0x03EF121C` has calls at `0x03EF0696` and `0x03F481FA`.
  The latter call sits in `0x03F48090–0x03F482E0`. On success it sets
  response field `0x17` through `0x03ED35B4` and passes the body and response
  handle to `0x03ED2D54`. This span supplies no filesystem destination.
  `0x03EF12CC` has calls at `0x03EF1268` and `0x03EF16DE`. The scan
  found no exact absolute pointers to these three entries.
- Direct calls to `0x03EBC364` were found at `0x03EC2BE4`, `0x03ECC922`,
  `0x03ECCA20`, `0x03ECCA6C`, `0x03ECCAD4`, `0x03ECCB16`, `0x03F04096`,
  `0x03F0678C`, `0x03F39584`, `0x03F39670` and `0x03F471F0`. The word
  `0x03EBC365` at `0x03FD132C` belongs to an interworking veneer starting
  at `0x03FD1320`. The emulator trace reached the reader with LR `0x00015429`,
  matching the call from `0x00015424` through copied veneer `0x00011DC4`.
  The copied veneer and `0x03FD1320` independently point to the same reader.
- `0x03EF0C48` compares its event with `0x52` and calls `0x03EF15A4` at
  `0x03EF0C56`. The ROM response pointer at `0x03FA7BC4` is `0x03F32809`.
  The same browser event dispatcher has cases for `0x09`, `0x0A`, `0x0F`,
  `0x11`, `0x48`, `0x49`, `0x4B`, `0x4C`, `0x4D`, `0x4F`, `0x51` and
  `0x78`. These are internal events. The Java module path separately
  consumes `0x5318` in the `0x5316–0x531B` message family and can emit
  observer event `0x86` on success or `0x87` on failure.
  The direct WMLScript probe drives the worker without delivering event
  `0x52` through the RTOS. It recorded no native module send for the four cases.
  [Native Java message evidence](jar-transfer-evidence.md#original-completed-file-producer)

#### Headless comparison

The [navigation tracer](../../../scripts/trace_ot756_openwave_navigation.py)
loads a fresh disposable copy of the recorded address-entry snapshot for each
URL. It writes the input WMLScript and arguments to scratch memory and uses
read-only hooks to record the native paths. Calls borrow the saved task's
stack. The direct-worker comparison holds interrupts during the harness calls.
The separate scheduled comparison restored the saved CPU state after posting
navigation and exhausted its budget without reaching the worker. Neither
comparison is an end-to-end stock installer run.

```text
GulosTale  03F32808  200 application/java-archive class 1    108981 bytes
           03EC6FC0  -> 03F47738 -> 03EBBF64 /FILO/tmp/ota_opwv_tmp
           03B2DCC8  /FILO/tmp/ota_opwv_tmp.JAR (modes 0x18, then 0x02)
           03EBC5E8  resource write entry with 108981 bytes
           budget at 00000018 before the write returned
tada.MID   03F32808  200 audio/midi              class 41     192 bytes
           03EC71B0  media response handler
a_ok.GIF   03F32808  200 image/gif               class 35     276 bytes
           03EC71B0  media response handler
Ear3.PNG   03F32808  200 image/png               class 36     814 bytes
           03EC71B0  media response handler
Cam000034.JPG  03F32808  200 image/jpeg          class 32     672 bytes
               03EC71B0  media response handler
alarm.SEQ  /SDM/TONES/alarmclock.dsc and directory probes, no SEQ content open
           03E73498  generic fallback returns zero
           03F32C14  -> 03F32808 class 16, generated browser document
```

The first JAR run stopped at `0x00016122` during staging creation after 1,500
quanta per call. The 12,000-quantum retry reached the writer. The first PNG
and JPEG runs stopped inside directory work on `/UD/PHO/ICO`. The 5,500-quantum
reruns reached both full responses. The `.SEQ` control has a known guest file
and no browser MIME entry. Its later class-16 dispatch had an 811-byte body
and a null MIME handle. The trace does not identify that body as the `.SEQ`
file. The media and `.SEQ` controls recorded no JAR handler, Save As or media
file writer calls. The static scan and the new JSONL traces are under the
ignored `artifacts/devices/alcatel-ot756/stock-jar-runtime-check/` directory.

With the project installed, `OT756_FIRMWARE` selects the external image.
The navigation tracer also takes an initialized `.ppst` and the adjacent JSON
containing its `profile`. This run used `native-wap-enter-address-211/progress-0005.ppst`
(SHA-256 `8a7ae7464b6a043532b57dab4d6002423e4c3ebe42a7f6e70084c7c8a0c723c4`).

```powershell
python scripts/inspect_ot756_openwave_routes.py
python scripts/trace_ot756_openwave_navigation.py $snapshot --quanta 12000 file:/SDM/UD/JAVA/gulostale.JAR
python scripts/trace_ot756_openwave_navigation.py $snapshot --quanta 5500 file:/UD/PHO/ICO/Ear3.PNG file:/SDM/UD/SOUND/tada.MID file:/SDM/TONES/alarmclock.SEQ
```

The focused browser input, browser target, Java install, Java install status
and native file-transfer tests passed **245 checks with zero skips** with
`OT756_FIRMWARE` set. Worker budgets and unexercised scenarios above are
separate from those passes.

## Receive and response typing

The simplest explanation is that different producers supply different
metadata. Named OBEX PUT uses the peer name and optional Type header,
creates an Inbox file and can move it after closing to the session's
destination. Browser Save Items types a fetched response from its MIME
label, chooses Inbox or the contact/calendar folder, and builds the name
from a sanitized label or a generated timestamp. A local `file:` load
gets its MIME from a matching sidecar record or from the selected
directory filename's suffix. Format-specific checks can run after
initial typing. The retained Save Items callback receipt confirms all
192 bytes of a MIDI in Inbox. A stock network menu-to-durable-file result
and an end-to-end OBEX receive remain open.

| Work | Status | Evidence and limit |
| --- | --- | --- |
| S1. OBEX table | Confirmed | All 74 rows, the resource-backed 71-row gate, path suffixes and the separate destination-category switch. Phase 4 found the inline ROM source. [OBEX type inventory](java-obex-export.md#receive-type-table) |
| S2. Named PUT | Confirmed | Separated destination lookup, initial Inbox creation, body write, post-close validation and category move. Physical or provider-level completion is open. [Named PUT evidence](java-obex-export.md#named-put-admission) |
| S3. Directory entries | Unresolved | Isolated the stem, member and MIME checks in copied RAM code. The four fixture records and branch-level failure traces were absent from the retained evidence examined. |
| S4. Sidecar | Confirmed | The binary writer and reader agree on the header extent, record fields and lookup order. No new sidecar was retained for a byte-level check. |
| S5. Browser storage selection | Confirmed | The static map covers all 31 MIME rows and both save categories. |
| S6. Other producers | Unresolved | MMS handler and category destinations, OMA table references and WTAPublic slots identified. The producer-to-filesystem chains remain open. |
| S7. Internal URLs | Confirmed | Prefix test, 77 registered targets and the five MIDP handler delegates identified. Runtime entry context remains open. |
| S8. Java staging exits | Confirmed | Static first stage, generated JAD member, immediate error branches, callback cleanup and suite move. Terminal persisted files remain open. [Static Java exits](#java-staging-and-exits) |
| D1. Named PUT calls | Confirmed | Both table lengths reproduce admission and rejection to the first path boundary. No native create or write was observed. |
| D2. Storage-selection calls | Confirmed | All 31 header results matched the static table. The 29 admitted rows reached the creator boundary and produced matching path-builder outputs. |
| R1. Java staging run | Unresolved | The truncated fixture reached native staging creation and the writer. The checkpoint is mid-write. Installation, cancellation and cleanup remain open. |
| R2. Browser response run | Unresolved | All four inputs reached the media handler with the declared class. Save Items availability and file creation remain open. |

### Confirmed

The retained named PUT results end at destination lookup. Static analysis
then identifies the category-1 create, body writer and post-close move.
The earlier interpretation of `0x02EF4E48/0x02EF4E4C` as PUT
admission was incorrect. Those instructions belong to response-header
production in the same provider.

At the browser document input, the same 305-byte archive reached the media
handler as MIDI, GIF, or 3GP according to the response header. The matched
factory MIDI reached the same handler and class as the archive supplied as
MIDI. All four inputs used a URL ending in `.JAR`.

### Inferred

Ordinary received files can follow the Inbox-to-session-folder rename
after a write and the applicable validation. A rejected media body can
fail at completion before rename, or a saved file can later fail when a
consumer tries to open it. The dispatch traces alone leave both outcomes
possible. The Java session adds a further installer callback.

### Unknown

A completed mismatched OBEX transfer, the final placement and file identity,
menu availability for a mismatched browser response, and retained Java OTA
files remain open. The scoped ROM and direct-call checks do not establish
absence of another producer.

### Evidence appendix for receive and response typing

This pass used the supplied 16 MiB TH42V-3EALRU1 image with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
ROM locations use raw offset plus `0x03000000`, or plus
`0x02800000` in the OBEX bank. The resolver at `0x0001D7C8` is an
exception to those ROM mappings. Its copied instructions and veneer
targets came from the retained `memory/00001000.bin` member of
`native-wap-enter-address-211/progress-0005.ppst`, read directly as an
archive. Address-based names describe behavior inferred from the
instructions. No symbols were needed. Earlier reports, traces,
and backings were read as retained. The emulator was not run for this pass.

#### Sidecar and directory selection

`0x03EBBF64` normalizes the input path, passes the stem to `0x03F1F4C8`,
and can create the body using the MIME-to-extension selector at
`0x03F1F778`. The create writes a keyed sidecar record via `0x03F1FACC`
at `0x03EBC014`. `0x03F1F47C` and `0x03F1FA84` read and write the 36-byte
header. Records start at offset `0x24`. `0x03F1FACC` seeks to the end
before appending a one-byte length and a string with two `#` separators.
The string's fields are
the resource member key, MIME, and caller-supplied auxiliary string. The
writer bounds the field lengths to 9, 150, and 93 bytes respectively and
updates the header's 16-bit record extent at `+0x20`. The reader at
`0x03F1F538` iterates these records and `0x03F1FA00` splits the fields.
The stage caller supplies the `body` member and the archive MIME. The
selector uses the MIME row's media byte to obtain the actual extension from
`0x03C4535E`. The keyed record stores the MIME string and the member key.
There is no separate native-media or extension field in that record. The
path selector derives the extension from the MIME when taking a recognized
row. The header also has a word at `+0x0C` set by the record writer at
`0x03F1FB98` and a word at `+0x10` tested during resource cleanup at
`0x03EBBD1A`. Their higher-level meanings remain unconfirmed.

`0x03F1F8AC` prefers a matching sidecar record. With handle `0xFF` it
probes for the descriptor, then calls the record reader. Only an effective
result of `-2` at `0x03F1F8FA–0x03F1F904` enters the copied directory
resolver through `0x03EA5FFC`. Other results return before enumeration.
The fallback reads batches of four 80-byte records. At `0x0001D882` it
takes the name at `+0x14`, finds the last dot, and at `0x0001D89E` compares
the requested stem-length prefix. At `0x0001D8B0` it tests for `.dsc`
before ordinary member selection. At `0x0001D936–0x0001D96E` it compares
the requested member key with the key associated with the candidate
extension by `0x03F1F0A0`, or with `body` when there is no dedicated
mapping. The explicit `.jad` association returns key `jad`. The selected
name is joined to the directory at `0x0001D97E–0x0001D9D2`. The fallback
uses that name to obtain MIME, and the caller classifies the resulting
label. The persisted NOR format below uses separate 76-byte records.

| Fixture name | How created | Retained type evidence |
| --- | --- | --- |
| `/UD/JAVA/WAPCHK.JAR` | Generic native open with mode 28, native write and close. | Browser reported the archive MIME and class 1. The generic creator did not take a media byte. |
| `/UD/JAVA/HEXCHECK.JAD` | Native media creator with category 28 and type 35, followed by write and close. | The prior trace recorded file ID `0x80000676` and 318 bytes from an independent filesystem read. Type 35 is the create argument. |
| `/UD/INBOX/MIDICTRL.MID` | Generic native open and writer, with the MIDI filename supplied by the fixture. | Browser response class 41. The suffix maps to native type 4. |
| `/UD/INBOX/JARTEST.BIN` | The same generic open, write and close route with an explicit `.BIN` name. | Independent readback matched all 305 bytes. No browser response MIME was recorded. |

The offline comparison examined `/UD/JAVA` and `/UD/INBOX` in all 21
`.nv` files outside the embedded worktree under the retained
`openwave-file-audit/` directory. Sixteen decoded and contained none of
the four fixture names. Four had incompatible delta identities or
policies. The scheduled factory run's backing had an unsupported NOR
sector state or footer. The compatible `wmlscript-persisted-jad` and
`openwave-jar-guest-save-small-durable` deltas had `/UD/INBOX` table 711
with count zero and `/UD/JAVA` table 712 with four entries. The factory Java
table retained the two link
names. In those 76-byte records `A5173381.JAD` has file ID `0x8000015D`,
directory key `0x8021FFFD` and logical record `0x03F2`. `A5173381.JAR` has
ID `0x8000015E`, key `0x8021FFFC` and logical record `0x03F3`. Each has
size 26 and the same bytes `00 86 00 00 01 00 00 00` at `+0x16–+0x1D`.
Those equal bytes do not distinguish the two Java media types. The
retained fixture traces establish the names and the type evidence in the
table. None captures their enumeration bytes or complete persisted
flags. Independently, the move code at `0x03C43D30` reads the name and
associated metadata. `0x03C42676` shows one actual type modifier, the
metadata bit `0x80` that upgrades a suffix-derived MIDI type 4 to 5.

For `JARTEST.BIN`, the first missing mapping in the static MIME chain is
the suffix lookup at `0x03C422CA`. The inspected comparison routine
`0x03C422CA–0x03C42674` has no `.BIN` case. If the candidate gets
through stem and member selection, the call at `0x0001DA3C` reaches
`0x03F1F6F8` and gets the `CSmime` fallback marker instead of a media
MIME. The retained trace reaches directory open and returns no browser
handle. It does not show whether this call ran or an earlier predicate
rejected the candidate.

For `HEXCHECK.JAD`, `0x03C42614` maps the suffix to 35 and local row 30
supplies the descriptor MIME. The first candidate-specific gate to
check is the member comparison at `0x0001D94C`, which can skip `jad`
if this call asks for `body`. The trace shows the descriptor probe,
directory open and error 33, with no MIME check or local-loader body
open. The earlier `HEXCHECK.JAD` filesystem opens in the receipt are
from fixture creation and independent readback. The trace does not record
the requested member or selected
enumeration row. A missing or rejected entry, a member mismatch, and
failure after candidate selection remain distinguishable possibilities.
The factory `gulostale.JAD` example shows that the browser can select a
same-stem JAR in a directory containing both members. It does not
identify the first failing comparison for the standalone JAD.

#### Save Items category and suffix

`0x03E74B54` scans all 31 local MIME rows, including rows absent from the
normal document response registry. It records the row, flags and media byte
in the save context. It rejects JAD and JAR before file creation. For the
other media, `0x03E737F4` and its fallback at `0x03E73768` both choose
category 1, except media 27 and 28 use category 27. `0x03C417DA` maps
those to `/UD/INBOX` and `/UD/VCARDVCAL` respectively and appends the
canonical suffix. `0x03E734B2` sanitizes the proposed basename. When the
name is unavailable or the create gives one of the handled refusal codes,
`0x03E73768` can generate a timestamp plus a counter using the format
`%02u-%02u,%02u:%02u-%01u`. The following names are the canonical typed
paths. Their existence after a save depends on the caller reaching create
and the writer accepting its data.

| Row | MIME | Response class | Native media | Category and canonical path |
| ---: | --- | --- | ---: | --- |
| 0 | `audio/iMelody` | 30 | 0 | 1, `/UD/INBOX/<stem>.IMY` |
| 1 | `text/x-imelody` | 31 | 0 | 1, `/UD/INBOX/<stem>.IMY` |
| 2 | `image/jpeg` | 32 | 15 | 1, `/UD/INBOX/<stem>.JPG` |
| 3 | `image/jpg` | 33 | 15 | 1, `/UD/INBOX/<stem>.JPG` |
| 4 | `image/pjpeg` | 34 | 15 | 1, `/UD/INBOX/<stem>.JPG` |
| 5 | `image/gif` | 35 | 14 | 1, `/UD/INBOX/<stem>.GIF` |
| 6 | `image/png` | 36 | 16 | 1, `/UD/INBOX/<stem>.PNG` |
| 7 | `image/vnd.wap.wbmp` | 21 (built-in) | 12 | 1, `/UD/INBOX/<stem>.WBP` |
| 8 | `image/bmp` | 20 (built-in) | 13 | 1, `/UD/INBOX/<stem>.BMP` |
| 9 | `image/x-bmp` | 38 | 13 | 1, `/UD/INBOX/<stem>.BMP` |
| 10 | `text/x-vCalendar` | 39 | 28 | 27, `/UD/VCARDVCAL/<stem>.VCS` |
| 11 | `text/x-vCard` | 40 | 27 | 27, `/UD/VCARDVCAL/<stem>.VCF` |
| 12 | `audio/midi` | 41 | 4 | 1, `/UD/INBOX/<stem>.MID` |
| 13 | `audio/x-midi` | 42 | 4 | 1, `/UD/INBOX/<stem>.MID` |
| 14 | `audio/mid` | 43 | 4 | 1, `/UD/INBOX/<stem>.MID` |
| 15 | `audio/x-mid` | 44 | 4 | 1, `/UD/INBOX/<stem>.MID` |
| 16 | `audio/sp-midi` | 45 | 5 | 1, `/UD/INBOX/<stem>.MID` |
| 17 | `audio/AMR` | 46 | 3 | 1, `/UD/INBOX/<stem>.AMR` |
| 18 | `audio/x-amr` | 47 | 3 | 1, `/UD/INBOX/<stem>.AMR` |
| 19 | `audio/wav` | 48 | 7 | 1, `/UD/INBOX/<stem>.WAV` |
| 20 | `audio/x-wav` | 49 | 7 | 1, `/UD/INBOX/<stem>.WAV` |
| 21 | `audio/mp3` | 50 | 6 | 1, `/UD/INBOX/<stem>.MP3` |
| 22 | `audio/x-mp3` | 51 | 6 | 1, `/UD/INBOX/<stem>.MP3` |
| 23 | `audio/mpeg` | 52 | 6 | 1, `/UD/INBOX/<stem>.MP3` |
| 24 | `audio/x-mpeg` | 53 | 6 | 1, `/UD/INBOX/<stem>.MP3` |
| 25 | `video/3gpp` | 54 | 19 | 1, `/UD/INBOX/<stem>.3GP` |
| 26 | `video/mpeg4` | 0 (unregistered) | 20 | 1, `/UD/INBOX/<stem>.MP4` |
| 27 | `video/mp4` | 0 (unregistered) | 20 | 1, `/UD/INBOX/<stem>.MP4` |
| 28 | `application/vnd.wap.mms-message` | 10 (built-in) | 31 | 1, `/UD/INBOX/<stem>.MMS` |
| 29 | `application/java-archive` | 1 (built-in) | 36 | Rejected before create. Resource suffix `.JAR`. |
| 30 | `text/vnd.sun.j2me.app-descriptor` | 28 (built-in) | 35 | Rejected before create. Resource suffix `.JAD`. |

All 29 admitted rows share the label-based streaming writer from
`0x03E74C04` to `0x03C444FE`. The inspected path uses lengths and
counts for the write. A search of the name, header and data callbacks
beginning at `0x03E74A86`, `0x03E74B54` and `0x03E74C04`, the
create path at `0x03E737F4` and the writer at `0x03C444FE` found no
body signature branch in this storage decision. Playback, rendering and
pre-menu validation have separate consumers. The Java installer path
parses archive structure and properties after staging, as documented above.

#### Other producers and internal URL metadata

The receive search covered raw offsets `[0x000000, 0x1000000)`. It examined
Thumb `BL`, ARM immediate `BLX`, and even-aligned address words with and
without the Thumb bit. The ten direct calls to `0x03C43D84` are
`03DD4510`, `03DD4724`, `03DD4D6C`, `03DD4E48`, `03DDF9BC`,
`03DF6CB8`, `03DFF024`, `03E0D8B0`, `03E30FE0` and `03E310CE`.
The single direct `0x03C44274` call is `0x03DC2FB4` in Album copy.
Raw offset `0x701738` resolves through the OBEX veneer to completion.
Computed calls and copied message dispatch can add edges outside this scan.

| Producer | Confirmed route or destination | Scope of unresolved attribution |
| --- | --- | --- |
| MMS | `internal:mms` delegates at `0x03F379A8` to `0x03ED121C`, which scans three selector rows at `0x03FA65DC`. The native move has MMS category cases 21–25 for `/UD/MMS/F`, `M`, `K`, `L` and `LIST` at `0x03C43F1A–0x03C43F2A`. | No link from those browser selectors or a received attachment identifies one of the audited direct calls. Which folder a received MMS attachment uses remains open. |
| WAP push | Registered `internal:wapprov` points to `0x03F387AC`. Connectivity and MMS MIME rows exist in the browser table. | No `wap.push` ASCII literal in the full-image scan and no resolved push-to-filesystem edge in the audited calls. Binary routing remains open. |
| Bluetooth | No case-insensitive `bluetooth` ASCII hit in the full-image scan. | No Bluetooth producer was identified among the audited calls or veneers. The search does not cover code that identifies a transport numerically. |
| OMA descriptor | `0x03FC3B30` points to `0x03FC41E5`, and `0x03FC7C74` points to `0x03FC8350` followed by `0xF7`. Both are MIME data entries. | The direct address-word and call scans did not identify an OMA-specific handler that reaches either native filesystem endpoint. |

Several direct callers have fixed categories. `0x03DD4724` uses 11
(`/UD/PHO/FRA`), `0x03DFF024` uses 6 (`/UD/SOUND/PRG_MELO`),
`0x03E0D8B0` uses 4 (`/UD/SOUND/REC`), and `0x03E30FE0` and
`0x03E310CE` use 20 and 19 (`/UD/EMS/DATA` and `/UD/EMS`). Other
callers take the category from a record or stack input. These are
observations of the immediate callers and preserve the unknown producer
identity.

The browser's WMLScript descriptor array at `0x03FBF58C` terminates after
seven libraries. The WTAPublic descriptor at `0x03FBF580` has ID `0x0200`
and the following three slots. The VM lookup at `0x03F0C524` bounds the
function index by that count. The three slots expose telephony and
contacts operations. [VM interface evidence](openwave-wmlscript-file-access.md#registered-vm-interfaces)

| Slot | Handler and argument count | Platform operation |
| ---: | --- | --- |
| 0 | `0x03F5F630`, one | Make a call through `0x03F111C4`. |
| 1 | `0x03F5F6A4`, one | Send touch tones through `0x03F1124C`. |
| 2 | `0x03F5F598`, two | Add a phonebook entry through `0x03F11138`. |

`0x03ECAB00` recognizes the `internal:` prefix. The dispatch routine
at `0x03ECA6A8` has a preliminary path at `0x03F35E28`. Its table
fallback at `0x03ECA8E6–0x03ECA964` visits 94 records of 16 bytes in
`[0x03FA8CA8, 0x03FA9288)`. It compares the recorded prefix length at
`0x03ECA902`, takes the argument tail after the matched prefix, and
calls the stored handler at `0x03ECA92A`. The final zero-length row
points to `0x03F386FC`. This table contains 77 `internal:` targets
and also covers other schemes.

The MIDP handlers delegate one step further. `jad` calls
`0x03EE90F0`, `dwnld` calls `0x03EE8E94`, `done` calls
`0x03EE8E80`, `msg` calls `0x03EE9270`, and `begin` calls
`0x03EE8E6C`. The `internal:midpota/inst` literal at `0x03FA87FD`
has no exact row in the 94-record dispatch table. The decoder searches
the full 16 MiB for additional `internal:` literals. Handler
admission from a content context remains open.
[Static inventory script](../../../scripts/inspect_ot756_receive_tables.py)

| Registered literal | Handler | Row flag |
| --- | --- | ---: |
| `internal:cookieclr` | `0x03F36A44` | 1 |
| `internal:ccmenu` | `0x03F36A5C` | 1 |
| `internal:main-menu` | `0x03F37A90` | 1 |
| `internal:forward` | `0x03F36BE8` | 1 |
| `internal:about` | `0x03F3629C` | 1 |
| `internal:advanced` | `0x03F36344` | 1 |
| `internal:error-text` | `0x03F36BAC` | 1 |
| `internal:apperr-text` | `0x03F36404` | 1 |
| `internal:error-noresp` | `0x03F36B98` | 1 |
| `internal:e2e-expired` | `0x03F36B64` | 1 |
| `internal:loop` | `0x03F37988` | 1 |
| `internal:register` | `0x03F37DB4` | 1 |
| `internal:home-edit` | `0x03F3711C` | 1 |
| `internal:home-enter` | `0x03F36FF0` | 1 |
| `internal:key-press-timer` | `0x03F37834` | 1 |
| `internal:scroll-mode` | `0x03F37F98` | 1 |
| `internal:security-menu` | `0x03F38084` | 1 |
| `internal:security-prompt` | `0x03F380B4` | 1 |
| `internal:send-link` | `0x03F380D4` | 0 |
| `internal:show-url` | `0x03F38204` | 0 |
| `internal:goto-url` | `0x03F36C1C` | 1 |
| `internal:clearmenu` | `0x03F35AF4` | 1 |
| `internal:prev` | `0x03F37D40` | 0 |
| `internal:suck-url` | `0x03F382A4` | 1 |
| `internal:help` | `0x03F36D60` | 0 |
| `internal:insecure` | `0x03F376B4` | 1 |
| `internal:syserr-text` | `0x03F3832C` | 1 |
| `internal:flush-cache` | `0x03F37ECC` | 1 |
| `internal:exit` | `0x03F36BC0` | 1 |
| `internal:yesno` | `0x03F389D0` | 1 |
| `internal:prompt-user` | `0x03F37D4C` | 1 |
| `internal:encryption` | `0x03F36B78` | 1 |
| `internal:keycheck` | `0x03F37774` | 1 |
| `internal:set-conn-prompt` | `0x03F3813C` | 1 |
| `internal:///goto?` | `0x03F376C8` | 1 |
| `internal:gototil?` | `0x03F37724` | 1 |
| `internal:password` | `0x03F36418` | 1 |
| `internal:authfail` | `0x03F36418` | 1 |
| `internal:realm` | `0x03F37F24` | 0 |
| `internal:wallet` | `0x03F36588` | 1 |
| `internal:togWallet` | `0x03F365F0` | 1 |
| `internal:bookmarkmenu` | `0x03F36608` | 1 |
| `internal:mark-url` | `0x03F37B2C` | 1 |
| `internal:saveas` | `0x03F37F30` | 1 |
| `internal:title-region` | `0x03F38604` | 1 |
| `internal:httpSendReferer` | `0x03F37678` | 1 |
| `internal:objects` | `0x03F37C34` | 1 |
| `internal:WMLS:dialog-` | `0x03F36A84` | 1 |
| `internal:mmc-retry` | `0x03F37F24` | 1 |
| `internal:mmc-error` | `0x03F37BDC` | 1 |
| `internal:clear-history` | `0x03F35D78` | 1 |
| `internal:saveDispObject` | `0x03F36290` | 1 |
| `internal:wapprov` | `0x03F387AC` | 1 |
| `internal:settings` | `0x03F381C4` | 1 |
| `internal:circuit-prompt` | `0x03F36870` | 1 |
| `internal:circuit-linger` | `0x03F3676C` | 1 |
| `internal:historyNav/list` | `0x03F36EF4` | 1 |
| `internal:historyNav/start` | `0x03F36F8C` | 1 |
| `internal:historyNav/jump` | `0x03F36E94` | 1 |
| `internal:historyNav/next` | `0x03F36F5C` | 1 |
| `internal:historyNav/prev` | `0x03F36F74` | 1 |
| `internal:historylist/list` | `0x03F36D7C` | 1 |
| `internal:historylist/start` | `0x03F36E34` | 1 |
| `internal:historylist/jump` | `0x03F36DB8` | 1 |
| `internal:historylist/next` | `0x03F36E04` | 1 |
| `internal:historylist/prev` | `0x03F36E1C` | 1 |
| `internal:mms` | `0x03F3799C` | 1 |
| `internal:display-cert-fatalerr` | `0x03F389BC` | 1 |
| `internal:display-cert-err` | `0x03F389A8` | 1 |
| `internal:display-cert` | `0x03F388F4` | 1 |
| `internal:ca-management` | `0x03F3883C` | 1 |
| `internal:objmgr` | `0x03F37BF0` | 1 |
| `internal:midpota/jad` | `0x03F37B88` | 1 |
| `internal:midpota/dwnld` | `0x03F37B80` | 1 |
| `internal:midpota/done` | `0x03F37B78` | 1 |
| `internal:midpota/msg` | `0x03F37B90` | 1 |
| `internal:midpota/begin` | `0x03F37B70` | 1 |

### Compute budget and the copied filesystem code

At `0x00016110–0x00016124`, copied Thumb code loads a pointer, offset and
length, calls `0x00010E8C` at `0x0001611E`, then returns zero. The stopped
PC `0x00016122` is `movs r0,#0` immediately after the copy helper. The
bytes match the firmware at raw offset `0xFD566C` for the function entry.
The helper is the existing ROM copy primitive used for directory work.
A stop at that address is compatible with repeated copying during a scan.
It does not identify a polling loop. A separate NOR status poll would need
its own instruction and transaction trace. [ROM copy contract](rom-library.md#original-mask-rom-import-bridges)

The initial address-entry snapshot loaded in 2.64 s. A short sampling run
using 10,000 instructions and 32 device ticks per quantum recorded 31
quanta in 3.18 s (9.76 quanta/s). End-of-quantum PCs were spread across
native tasks and IRQ service. The most common was `0x03E37600` in 7 of 31
samples. `0x00016122` was absent in that baseline. This measures a restored
browser waiting for input. It does not measure the cost of a staging write.
No new timing acceleration was enabled. Native mask-ROM compatibility
from the saved profile remained active.

Named PUT direct calls took 0.03–0.11 s each including ROM mapping. They
do not run the emulator's scheduler, so quanta/s is unavailable for them.
The OBEX type-table decode, including the image read and validation, took
0.08 s. The final static directory comparison and table scan took 0.48 s
with two retained backings. Neither static check used scheduler quanta.

### Direct Save Items selection

The [selector probe](../../../scripts/audit_ot756_save_selection.py) passed
the proposed name `WAPCHK.raw` and each of the 31 MIME labels separately
through the original name and header callbacks. For every admitted row it
stopped at the media creator's entry, then ran the original path builder
using those same arguments. All 29 recorded the category and path shown
above. Java returned `-102` in both cases before the creator. The saved
context recorded normal document class 0 for both MP4 headers while the
separate Save Items callback admitted each as media 20. There were zero
NOR operations. This tests categorization and naming, with no body write.

The pass recorded 324 direct-call quanta in 11.92 s including the 2.43 s
restore, or 27.17 quanta/s over the whole run. A call used at most ten
10,000-instruction slices with a one-second elapsed limit. There were no
capped calls. Quanta only measure this probe and do not equate to
stock elapsed time.

### Open questions for runtime validation

1. **OBEX provider initialization.** The later static pass resolved the
   [ROM resource and default](java-obex-export.md#t1-rom-resource-and-retained-backings).
   A future live session can confirm the handle and table count at
   `0x02EF585E` and `0x02EF4372` after the stock provider opens.
2. **Complete named PUT.** At `0x02EF511A`, `0x02EF54AE` and
   `0x02EF5528`, use an initialized writable provider, a selected
   Album subfolder, a valid named MIDI and a valid JPEG. Deliver Name,
   Length, optional Type, Body and End-of-Body on the same session.
   Record the Inbox file ID, validation result, destination name, and
   full readback through EOF after the original completion. A physical
   IrDA comparison also needs the negotiated transport session.
3. **Directory entries and first failure.** At `0x000159D0`,
   `0x0001D89E`, `0x0001D94C` and `0x0001DA3C`, compare the four
   fixture paths above, with and without the final extension. Record
   each complete 80-byte record, requested member, comparison return,
   MIME and output path. Compare with the corresponding committed
   76-byte records and the factory paired JAD/JAR control.
4. **Sidecar precedence.** At `0x03F1F8AC` and `0x03F1F538`, use an
   ordinary same-stem media file with a valid matching sidecar record,
   a missing record, and an absent sidecar. Record the actual MIME,
   chosen member suffix, fallback result, and the raw 36-byte header.
   This would distinguish a descriptor metadata decision from a
   directory-derived one in a full local load.
5. **Stock Save Items.** From an active browser document, deliver a
   valid matching MIDI and GIF at `0x03EF1B54`. Record menu availability,
   the calls at `0x03E74B54` and `0x03E74C04`, the name and folder
   at `0x03E737F4`, and readback after close and storage drain.
   Repeat with an occupied canonical name to identify the name fallback.
6. **Other producers.** For one genuine MMS attachment, one provisioning
   push and one OMA descriptor response, record the first consumer
   callback and any `0x03C43D84` or `0x03C44274` call stack with
   the category and path. The anchors are `0x03ED121C`,
   `0x03F387AC` and the MIME references `0x03FC3B30/0x03FC7C74`.
   A confirmed supported Bluetooth transport would need the analogous
   native receive ID and file closure evidence.
7. **Internal context.** At `0x03ECA8D0` and `0x03ECA92A`, compare
   the stock locally generated `internal:midpota/jad` continuation
   with the same URL in an ordinary document. Record whether the
   preliminary handler, table handler or a context refusal takes
   control, and which installer context is present.
8. **Installer exits.** At `0x03EC6FC0`, `0x03F47738`,
   `0x03F47A9A` and `0x03F473C8`, compare a valid installable suite
   accepted or cancelled, a truncated archive, a conflicting JAD,
   insufficient space before create, a later writer failure, and an
   already installed suite. Record writer counts and the `.JAR`,
   `.JAD` and `.dsc` listings before staging, at the branch, and
   after the original tasks drain. Include the final Java identity
   and filename for success or replacement.

#### Supplied document responses

The [response probe](../../../scripts/trace_ot756_typed_response.py) used
a native `WMLBrowser.go` request for `http://example.test/WAPCHK.JAR` on
the saved browser state. It supplied status 200, a Content-Type header,
and the body at `0x03EF1B54`. This is emulated network input at the
original browser response boundary. No physical request or gateway
exchange occurred. The probe supplied no output filename or destination.

| Declared Content-Type | Supplied body | Class and length at `0x03F32808` | Quanta | Run wall (s) | With restore (s) | Quanta/s |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `audio/midi` | 305-byte archive | 41, 305 bytes | 51 | 14.69 | 19.96 | 3.47 |
| `image/gif` | Same archive | 35, 305 bytes | 49 | 11.96 | 17.42 | 4.10 |
| `video/3gpp` | Same archive | 54, 305 bytes | 50 | 14.41 | 19.78 | 3.47 |
| `audio/midi` | Factory `TaDa.mid` | 41, 192 bytes | 51 | 14.50 | 19.80 | 3.52 |

The GIF trace recorded the response input, dispatch and media entry.

```text
03EF1B54  response input
03F32808  status=200 mime=image/gif class=35 length=305
03EC71B0  media handler, caller 03F3291F
```

Each response returned to the caller after visiting `0x03EC71B0`. Getting
this far did not require a body matching the declared format. The probe
did not see the Java installer at `0x03EC6FC0`, the Save Items handler
or either Save As data callback. Read-only projection of all four final
checkpoints still showed the stock address editor, including for the
factory MIDI. A request initiated from an active browser view would allow
a check of downstream media validation, the Save Items menu and complete
file readback.

The jobs ran in parallel with a 14 s elapsed cap, checked between quanta,
and periodic checkpoints. The run column includes the final checkpoint
write, which can finish past the cap. All four reached their observation
endpoint. The probe used 10,000 instructions and 32 device ticks per
quantum with no timing acceleration.

#### Truncated-archive staging checkpoint

The response probe supplied the archive with its 22-byte ZIP end record
removed and declared `application/java-archive`. The dispatcher reported
class 1 and 283 bytes, then entered `0x03EC6FC0`. The first segment reached
stage preparation. The first resume opened `/FILO/tmp/ota_opwv_tmp.JAR`
and returned zero from the staging create check at `0x03F4778E`, then
entered the writer with the full supplied length.

```text
03F32808  status=200 mime=application/java-archive class=1 length=283
03EC6FC0  Java handler
03B2DCC8  /FILO/tmp/ota_opwv_tmp.dsc
03B2DCC8  /FILO/tmp/ota_opwv_tmp.JAR
03F4778E  stage create result=0
03EBC5E8  /FILO/tmp/ota_opwv_tmp length=283
```

| Segment | Elapsed cap (s) | Run wall (s) | With restore (s) | Quanta | Quanta/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial | 14 | 14.43 | 17.02 | 1,037 | 71.87 |
| First resume | 26 | 26.43 | 28.82 | 1,118 | 42.30 |
| Second resume | 26 | 26.47 | 28.69 | 211 | 7.97 |

All three segments reached their caps. Each resume started from the prior
checkpoint with the response call still in flight. The probe had 993 of
1,037 end-of-quantum samples at `0x00016122` initially, and 860 of 1,118
on the first resume. It used the saved profile's `legacy-yields` policy.
The emulated copy import at `0x00010E8C` can yield a quantum at its return
PC. Those samples count repeated copy boundaries and cannot measure the
CPU time spent copying. The second resume clustered in a different
RAM routine, including `0x0003C708–0x0003C776`. That routine polls bit 7
of a NOR halfword and takes status/error branches. The saved flash
counter advanced by 59 completed operations through the first resume
and by 165 more on the second. The NOR code was making progress.

The [offline inventory](../../../scripts/inspect_ot756_receive_tables.py)
compared the ROM baseline with both resume backings. All three showed an
empty `/FILO/tmp` and `/UD/INBOX` and the same four `/UD/JAVA` records.

| Existing `/UD/JAVA` file | Bytes | File ID |
| --- | ---: | --- |
| `A5173381.JAD` | 26 | `0x8000015D` |
| `A5173381.JAR` | 26 | `0x8000015E` |
| `56183B5F.JAD` | 330 | `0x80000040` |
| `56183B5F.JAR` | 112,211 | `0x80000041` |

The inventory covers committed directory records. The trace confirms
staging creation and writer entry. The final checkpoint was inside the
write, so no durable stage size or file ID, write return, validation
result, prompt, or cleanup was observed. The successful accept and cancel
branches were outside this case.

### Adjacent paths and emulator tooling

| Option | Requirement and comparison with real-device behavior |
| --- | --- |
| Stock-path copy | Requires a verified stock initiator and final readback. No independently named archive copy is established. |
| Typed save via emulated response | The response fixture supplies a URL, header, and body. A stock Save Items result additionally needs an active document and user selection. Firmware must choose the name and category. This response boundary skips the physical bearer and gateway. |
| OBEX receive | Requires a transport adapter that reaches the provider with an authorized session, then writes and completes the object. Direct admission does not establish physical IrDA behavior or complete storage. |
| Staged-file capture | Requires an observed write return, stage lifetime and complete readback. Host capture would add a preservation action to the handset's temporary install workflow. |
| Explicit emulator save | Pairs the stock reader and native filesystem with an emulator-supplied destination and verifies with close, drain and readback. The host action supplies the copy initiator. |

## Phase 4 static follow-up

This pass reads the same TH42V-3EALRU1 image, the retained browser snapshot
and existing receipts. No emulator invocation or timing change was used.
The decision at the end applies to ordinary preserved user data, including
whether the writer reaches close and whether the original bytes survive
there.

| Item | Status | Coverage and remaining evidence |
| --- | --- | --- |
| T1. Resource `0x8400` | Confirmed | Inline ROM item starts with `01`. This image enables the 74-row table when the provider opens successfully. Settings/provisioning writer not found in the inspected paths. [ROM chain and backings](java-obex-export.md#t1-rom-resource-and-retained-backings) |
| T2. Type and directory records | Confirmed | Covered all 74 type rows, 17 template records, four runtime additions, move gate, collisions and the Java callback. [Provider tables and move policy](java-obex-export.md#t2-directory-policy-and-the-retained-type-pointer) |
| T3. Receive validators | Confirmed | Covered selector dispatch and depth for named PUT. Decoder completeness and exact results for a live Java session remain unverified. [Close validator evidence](java-obex-export.md#t3-close-checks-that-named-put-can-reach) |
| T4. Media response and Save Items | Unresolved | Confirmed the class-dependent registration/presentation branch and both writer callers. Visible prompt, selectable object and complete readback in one stock session remain unobserved. |
| T5. Internal handler admission | Unresolved | Confirmed the tested argument parsers and the dispatch's use of fields. Purpose of the fourth word and reachability from an ordinary script or local page remain open. |
| T6. Resolver | Unresolved | Confirmed comparison order and the conditional first failures of both fixtures. Retained traces lack actual enumeration bytes and the resolver return packet. |
| T7. Stage lifetime | Confirmed | Found an Openwave initialization sweep of `/FILO/tmp` and separated the Java exit paths. No periodic sweep or stock Album/OBEX view of the directory found in the searched routes. Runtime survival after interrupted writes remains unobserved. |

### T4. Media response, object selection and the save continuation

`0x03EC71B0` uses the MIME-class flags returned by `0x03EB4D88`.
The prelude hooks the response into the current document and can retain
the response URL and an object handle (`0x03EC71F8–0x03EC72D6`).
A flag of `0x20` or `0x800` enters the media-object path at
`0x03EC72E4`. It associates the response with the URL using
`0x03EC73CC–0x03EC73E0`, stores the URL in variable `x`, and derives
variable `y` from the last path segment before the query string. It
prepares a built-in page and calls the existing presentation path through
`0x03EA6378` or the queued continuation at `0x03F32A08` and
`0x03F329A4`. The retained typed-response receipts reached the handler
and ended in address entry. Entry alone records neither playback nor
a displayed prompt.

| Response class or flag combination | Handling in `0x03EC71B0` |
| --- | --- |
| 16, compiled WML, flags `0x0002` | The explicit class branch at `0x03F328DA` enters this handler. It skips the media-object path and copies the normal document/status block at `0x03EC7498`. |
| Built-in BMP/WBMP 20/21 and registered image classes 32–36, 38 | The object branch carries the image response and selects internal page `0x505F`. The common non-audio branch writes `tmp:hasAudio=false` at `0x03EC7414–0x03EC7430`. A displayed image and a Save Items row depend on document and decoder state. |
| iMelody 30–31 and audio 41–53 | Flag `0x8` selects page `0x5092` at `0x03EC73EA`. This prepares an audio-object presentation. No direct audio start or body write was found in the handler itself. |
| vCalendar/vCard 39–40 | Object path with page `0x505F` and the non-audio presentation state. Import and save acceptance have separate continuations. |
| 3GP 54 | Flags `0x0C10` take the object path before the `0x400` dispatch can take the direct rendering path. Page `0x505F` is chosen through the non-audio branch. Video playback was not observed. |
| MP4 ROM rows 26–27 | The ROM flags would use the same object combination if registered. The retained runtime did not register these rows, so ordinary MP4 headers in that state did not enter this branch. |
| Java class 1 or 28 | The dispatcher routes to the separate OTA handlers, outside this media-object branch. |

The Save Items list has its own object and selection state. The dispatcher
at `0x03EF4C64` parses the numeric command and consults browser state at
`0x03398BE4`. It can open/build a list at `0x03F31958`, advance the
selected index, or call `0x03F5EDA8` at `0x03EF4CEE`. The latter indexes
36-byte entries, distinguishes object kinds 1–4, obtains existing object
data or schedules its object continuation, then passes the selected object
to `0x03F5F0D8` at `0x03F5EE9C`. That setup clears and fills
`saveas.name`, `saveas.content`, and `saveas.data`, checks the available
storage resource, and prefers an available proposed name with a fallback to
the supplied source name. This sets up the UI and stream handlers. It does
not call the native filesystem creator directly.

The related internal URLs have distinct jobs. `internal:objects` manages
the browser's current object-display preferences.
`internal:objmgr` delegates to the object-manager subcommand table and
uses the current object-session handle if present.
`internal:saveDispObject` obtains the current displayed object through
`0x03F32F24`; missing/blocked/non-saveable state reaches error IDs in the
`0x4C04` family. A valid object can reach `0x03EF4D70` and save setup.
`internal:saveas` builds or forwards the save continuation; entering that
handler alone does not prove an active object, body delivery or storage.

The image-wide scan of alignable Thumb BL, ARM BLX and even/odd
pointer literals found one direct caller of the timestamp fallback
`0x03E73768`, at `0x03E73874` in `0x03E737F4`. It is used when the
proposed name is unavailable or unsuitable (including create results 3
and 8). An already occupied accepted name reaches the separate native
look-up/delete/recreate branch after result 5.
The only BLs to `0x03E737F4` are the first eligible body chunk at
`0x03E742A4` and the complete-body callback at `0x03E74C44`; subsequent
stream chunks use `0x03C444FE` directly. These callbacks require an armed
save context. No call to the save creator, the fallback or its callback
chain was found on the automatic response path within
`0x03F32808–0x03F329A0` or `0x03EC71B0–0x03EC7554`. Automatic Java
staging is a different writer. Whether a script or local page can supply
the state required by a stock Save Items action remains open.

### T5. Internal URL argument and context checks

The preliminary path at `0x03F35E28` is a special-case resolver before
the 94-record prefix table. It handles `mms:` and its
`mms:done` continuation. The branch at `0x03F35E52` can also admit an
HTTP/HTTPS URL under the owning MMS browser context (type 8). The
later `device:` and `app:` comparisons call `0x03E73402` with the
current document context. A handled result at `0x03ECA8D4` skips the table. The
prefix scan takes length from row `+8`, handler from `+4`, and passes
the matched tail and an argument object at `0x03ECA924–0x03ECA92A`.
The instruction slice through `0x03ECA964` never reads row `+0x0C`.
The only aligned ROM address reference to the exact 94-row table base
`0x03FA8CA8` was its literal at `0x03ECA9E4`. The flags are therefore
documented as 0/1 metadata with no demonstrated role in this dispatch.
Their purpose in any other consumer is unresolved. In particular, flag 1
does not establish a privilege check or a guarantee that page navigation can
provide the handler's required session state.

| Internal route | Tail and state consumed |
| --- | --- |
| `saveas`, `0x03F37F30` | Accepts a null or text suffix and rebuilds the continuation URL. Downstream `0x03EF4C64` parses a decimal command in 0–6 and checks state. The alternate branch at `0x03F37F8C` delegates to `0x03EBCC10`. |
| `saveDispObject`, `0x03F36290` | Uses the current displayed-object handle at context offset `0x26C`, plus eligibility flags and its saved data handle. No filename selection from the URL suffix in this wrapper. |
| `objects`, `0x03F37C34` | Empty/default tail renders current options. The question-mark path compares `?select` at `0x03F37CBC` and sets the object, image and sound disable preferences according to whether the remaining text contains `1`. |
| `objmgr`, `0x03F37BF0` | Supplies the session handle at context `+0x48` to `0x03EE9350`. Its table at `0x03F7EE64` has prefixes `?`, `/fu?`, `/sess/init`, `/launch`, `/ut/sel?`, `/ut/dsel?`, `/ut/stat?`, `/ut/inp?`, and `/ut/cnf?`. |
| `mms`, `0x03F3799C` | Forwards to the three-row tail table at `0x03FA65DC`: `/playSlides`, `/pauseSlides`, and `/splash`. The first two use MMS slide state; the third selects page `0x5605`. |
| `wapprov`, `0x03F387AC` | Empty tail returns the prompt or returns Home after the retry threshold. A `?` tail passes its parameter to `0x03F118B0`. The checker at `0x03F108F8` reads `wapprov:sec`, checks the supplied input against the pending provisioning state, then uses `wapprov:message` on success. No file destination is taken here. |
| `midpota/{begin,dwnld,done,msg}` | The wrappers return built-in pages `0x5078`, `0x5079`, `0x507A`, `0x507B` respectively. For example, the descriptor handler can supply fragment `#domainCheck` to the message page. These wrappers do not create a file. |
| `midpota/jad`, `0x03F37B88` | `0x03EE90F0` takes the Java context attached at the browser controller's `+0x30`, prepares the prompt variables through `0x03F46BB4`, and selects page `0x5077`. The stock OTA continuation supplies that context. |

At `0x03ECA6B2`, when request `+0x24` bit 19 is set, the
pre-table branch can reject on the low three flags at document `+0x2C`.
With that request bit set, the reconstructed URL must match `device:`
or the conditional `internal:goto-url` prefix to reach `0x03ECA71E`.
Otherwise that branch returns at `0x03ECA714`. The ordinary branch
takes the existing URL handle at `0x03ECA71A`. This gate uses request
and document state rather than the table's fourth word. A stock script
schedules navigation through the browser controller. The flags carried
by ordinary script and local-page requests to each target remain
unverified, as do the required object or Java session handles.
The exact externally reachable subset remains **Unresolved**. The
related static scope was `0x03ECA6A8–0x03ECA9E8`, its preliminary handler,
the table and the handler/argument paths above. Dynamically assembled
strings and callers were outside the direct address scan.

### T6. Copied resolver and first-failure boundaries

The `file:` read at `0x03EF1300` supplies **`body`** to
`0x03EBC29C`. That function normalizes the path at `0x03EBC2C0`;
`0x03F1F2B4` removes the final extension on the ordinary absolute-path
branch. The request packet passed to `0x03F1F8AC` contains a member key,
MIME buffer and output path. The copied resolver bytes at
`0x0001D7C8–0x0001DB4C` were disassembled directly from the retained
`memory/00001000.bin`. The lookup order is:

1. The sidecar probe and sidecar record reader run first. Effective
   result `-2` at `0x03F1F8FC` is the fallback case.
2. The copied resolver requires a last slash with a nonempty stem after it
   (`0x0001D7F4–0x0001D806)), splits the path, opens the directory at
   `0x0001D846`, and requests batches of four records at `0x0001D86A`.
3. For each 80-byte record, it reads the name at `+0x14`. At
   `0x0001D89E` the folded comparison uses the requested stem length,
   so this is a prefix test. Then it requires a dot and checks `.dsc`
   at `0x0001D8B0`. The scan tracks whether earlier candidates occurred.
4. For a normal explicit member key, `0x0001D936–0x0001D96E` compares
   the suffix-derived key or the default `body`. A missing member
   buffer or an ordinal/enumeration request takes separate branches.
   The result byte at request `+0x18` has to identify a selected member
   for the local read to proceed.
5. It builds a full path shorter than `0x68` bytes and fills MIME at
   `0x0001DA3C` if requested (earlier shortcuts handle known document
   extensions). It writes the output pathname at `0x0001DAB4` on a successful selection.
   The wrapper at `0x03EBC30A` checks the selection byte before opening.

For a standalone **HEXCHECK.JAD** present in the enumeration, the first
candidate-specific rejection is `0x0001D94C`: the key derived from
`.JAD` is `jad`, and the ordinary local reader asks for `body`. This
explains why a paired same-stem JAR can resolve while the standalone JAD
cannot through that path. The retained trace does not show whether this
row was actually enumerated. An earlier missing or rejected row remains
possible.

For **JARTEST.BIN**, a present same-stem row can pass the member test as
`body`. The first static **typing** failure is the missing extension
mapping at `0x03C422CA` under `0x0001DA3C`. `0x03F1F6F8` writes
`CSmime` and returns zero, so this is not itself a fatal resolver return.
That condition can lead to an unrecognized browser MIME after resolution.
The recorded absence of a later body open also allows an earlier
enumeration, selection or wrapper failure. The first failing predicate in
the retained run is **Unresolved**.

For a future direct-call comparison the minimum enumeration input is a
successful directory open, one successful short batch with count 1,
and an 80-byte record whose NUL-terminated basename starts at `+0x14`.
The inspected candidate walk does not consume the other fields for a
normal basename request. Supply `body\0` or `jad\0` at request `+0`, the MIME buffer
(`0x97` bytes) at `+4` and path buffer (`0x68` bytes) at `+0x0C`.
The normal wrapper leaves the optional charset output at `+8` null.
Use no sidecar for the fallback control. Compare
`HEXCHECK.JAD` under the two keys, `JARTEST.BIN` under `body`, and
a recognized same-stem MIDI control. Testing the unmodified directory API
end to end requires compatible persisted records and a mounted
filesystem. Synthetic enumeration inputs would only test the resolver's
local predicates. No such call was made in this pass.

### T7. Java stage exits and the initialization sweep

The table describes changes this invocation makes to its own stage.
Existing files can survive a preflight failure. A writer error can leave
created members before all bytes become durable.

| Exit or continuation | Expected stage members and cleanup edge |
| --- | --- |
| JAD-side parse failure at `0x03EC6F16–0x03EC6F22`; either preflight refusal at `0x03EC6F56` or `0x03EC7000` | Creates no member before return. Existing stage files are untouched by these exits. |
| Initial stage error at `0x03EC6F66` or `0x03EC7076` | Initial JAD or JAR writer can remove the old stem at `0x03F4776A` and create its member and descriptor at `0x03F4778A` before write/close fails. Partial JAD or JAR and DSC are possible. The common cleanup at `0x03F4708C` releases context; it has no explicit new-stage deletion. |
| Descriptor parses and writes successfully at `0x03EC6F5E` | Stage holds JAD and DSC before the URL/prompt continuation; its JAR is fetched later. `0x03F46B9E` creates the archive member for that fetch. `0x03F47898` writes the incoming chunks. |
| Direct JAR parse or validation rejects at `0x03EC7040` or `0x03EC705E` | First writer returned success. JAR and DSC remain on the immediate path. Generated JAD was never requested. |
| Generated JAD write fails at `0x03EC7076` after the call at `0x03EC706E` | JAR and DSC already exist; JAD can be absent or incomplete. The writer's preserve-existing flag skips deletion at `0x03F47764`. |
| Size/domain mismatch or archive write error in the JAD continuation, `0x03F478A0` and `0x03F47914` | JAD/DSC may coexist with a partial or complete archive. The immediate error path reports/disconnects. A subsequent cancellation/status callback can delete the matching stem. |
| Successful stage before confirmation, `0x03EC70B8` | Direct JAR path has JAR, generated JAD and DSC. A successful later suite move at `0x03F4795E` moves matching members individually. A failed move or an occupied destination requiring replacement can leave a mixed stage/destination state. |
| Cancel or nonzero recorded status, `0x03F47A4A–0x03F47A9A` | The callback requests deletion of the staged stem. Deletion enumerates and removes matching existing members. The zero-status branch takes no stage-delete edge here. |

Openwave initialization at `0x03E6E4E4 → 0x03EB2F80 →
0x03EB2FC4` calls `0x03E6EC78`. It ensures the browser directories
exist, then calls `0x03EA5850` for `/FILO/tmp` at `0x03E6ECB8`.
This veneer targets the native directory clear `0x03B74344`. Its
helper `0x03B743F0` reads 76-byte file entries, skips flagged entries
at `0x03B744D6`, releases eligible file records at `0x03B7451A`
and updates the directory record at `0x03B74592`. This is a best-effort
sweep at **Openwave initialization**, distinct from the next OTA install's
same-stem delete. It does not establish the exact boot/menu moment when
the browser initializes on hardware or error-free cleanup of every entry.

**No scheduled/idle sweep was found** by an image-wide search for
`/FILO/tmp`, `ota_opwv_tmp`, the directory-clear veneer literal and
direct calls to `0x03E6EC78`, plus inspection of the browser initialization
and OTA exits above. The runtime root table at `0x033CBBBC` comes from
`0x03FF9580` and includes `/FILO/tmp`, reached at initialization.
Address arithmetic and independently constructed path strings can escape
these scans.

The native filesystem opens this directory by explicit path. The browser
resource layer has an explicit-path route to the same filesystem. The ordinary absolute-path normalization branch at
`0x03F1F356` does not impose a `/UD` prefix. An explicit `file:` request
there would still need to survive cleanup and resolve the requested
`body` with a recognized MIME. Java MIME then follows OTA handling.
No stock Album or OBEX browse root exposing `/FILO/tmp` was found in
the provider directory records at `0x02F03614`, its runtime builder
`0x02EF3F86–0x02EF4338`, or the category and path switches at
`0x03C417DA–0x03C41D8E` and `0x03C43E4C–0x03C443EC`.
This supports an internal work directory with a temporary lifetime.
Persistence between sessions would not establish an ordinary export path.

## Phase 4 decision gate

Stock L3 establishes durable MIDI receives and preserves complete archive
bytes through five ordinary provider type and folder combinations. A
separate MIDI replay establishes cached lookup and EOF before queued writes
finish. [Phase 6A run evidence](java-obex-export.md#phase-6a-stock-runs-and-campaign).

| Candidate | Evidence | Limits | Decision |
| --- | --- | --- | --- |
| Explicit native save | **Confirmed.** GULOSAVE.BIN matched the full factory JAR through native EOF and two drains. WAPCOPY.ARC matched the 305-byte source at a separate ID and survived a duplicate-create refusal. | Both actions were initiated by the harness. The GULOSAVE run published no backing and WAPCOPY still had pending writes at readback. | **Use for a guest-resident source when the preservation action can be host-initiated.** [Native save receipts](#guest-filesystem-save). |
| Typed direct create | **Confirmed in L3.** The direct bridge matched the cold XHTML bytes and file ID in comparisons with named PUT cases C2, H1 and C7. The bridge saved 2,214 NOR operations in each pair. H3 saved them outside collection and completed the same two collection passes as C7. | The host chooses the input type. The cost comparison covers the tested volume layout. Cold output for the other three direct suffixes and browser lookup of the direct rows remain unverified. | Host bridge for explicitly selected archive storage. [GulosTale comparison](#gulostale-cold-nor-comparison). |
| OBEX non-Java | **Confirmed in L3.** Named PUT preserved the exact archive through XHTML, WML, WMLC and WMLSC in HTML and JPA in Camera. H1 stored the valid 644-byte JAR as `Hello.XHTML` with zero monitored Java visits. | The harness selected the native directory directly. Optical transport, bookmark acceptance and collision after preflight remain open. Go To URL rejected both tested `file:` addresses before lookup. | Ordinary provider storage. [L3 Hello controls](java-obex-export.md#l3-hello-controls) and [foreground link results](openwave-file-access.md#foreground-local-link-results). |
| OBEX Java | **Confirmed in L3.** H2's same bytes named `Hello.jar` passed selector 40. The validator assigned the suite basename, category 28 moved the file to Java, and the original JBlend service reported installation success. | **Unknown** after cold restart. The bound stopped before queued writes drained. A paired JAD/JAR case is also untested. | Installer-linked receive. [L3 Hello controls](java-obex-export.md#l3-hello-controls). |
| WMLScript | The JAR text-load tests produced no byte-safe archive value, and navigation reached the Java download handler. | Registered VM interfaces cover the inspected runtime only. | **Close for the tested JAR copy route.** [VM evidence](openwave-wmlscript-file-access.md#wmlscript-routes-to-local-jars). |
| Save Items / Save As | The JAR content callback rejected the response even with a different filename. A typed MIDI control reached staging. | Other media and declared response types are separate cases. | **Close for JAR response saving.** [Stock handset saving](#stock-handset-saving). |
| OBEX GET | The named GET handler refused the tested JAR and JAD requests before opening storage. | Export of a separate ordinary file under another suffix and wired transport remain unverified. | **Close for direct JAR/JAD export through the tested GET handler.** [GET type check](java-obex-export.md#file-type-check). |
| Staging leftover | Completed first-stage writer can leave JAR/DSC after parse or validation failure. | Browser initialization sweeps the directory. The new OTA writer and cancellation paths can remove the stem. Stock Album/OBEX browsing does not expose it in the inspected paths. | **Drop as an ordinary export candidate.** A durability-only run could test the cleanup boundary, using a confirmed completed stage and directory checks before and after browser reinitialization. |

### Open runtime questions for this decision

1. Observe a final-name collision created after provider preflight.
   Compare the later no-replacement rename, Inbox cleanup and original
   file record. C5 already established rejection of an occupied name
   at open.
2. At `0x03EC71B0`, `0x03F5EDA8`, `0x03F5F0D8` and
   `0x03E737F4`, compare valid matching media and the same stock save
   action for a differently typed body. Expect either a visible
   selectable row with complete committed readback or a trace of the
   first presentation/eligibility gate that prevents it.
3. At `0x0001D86A`, `0x0001D94C`, `0x0001DA3C` and
   `0x03EBC30A`, observe the actual standalone fixture entries using
   the member controls above. This would distinguish enumeration
   absence, member mismatch and MIME fallback in the original traces.
4. If Java install preservation is pursued separately, at
   `0x03B0264E`, `0x03C4424C` and `0x03B025BC`, deliver a
   known-valid pair to the initialized Java provider directory. Expect
   the type-specific acceptance bytes and a queued `0x5318`, then
   observe service handling and what survives on disk.
5. For temporary-file lifetime, at `0x03EC7040`, `0x03E6ECB8` and
   `0x03B7451A` compare a completely written stage after parse failure
   with its inventory after Openwave initialization. Expect the sweep
   to remove eligible entries. A skipped/protected or failed entry
   would need its exact directory flags and clear result.


## Phase 5 scheduled storage

This pass compares the browser's 305-byte guest copy and a genuine factory
MIDI through the named OBEX file provider. The
[provider snapshot inventory](java-obex-export.md#phase-5-scheduled-receive-control)
records the initial table and directory evidence.

| Item | Status | Evidence |
| --- | --- | --- |
| P0. Starting state | Confirmed | Both IrDA checkpoints have an initialized 74-row provider. The earlier browser checkpoint has zero provider state. |
| P1. Run cost | Confirmed through the original copy's readback boundary | Both modes reproduced the 305-byte native readback. The samples below also profile the still-busy durability drain. |
| P2. NOR timing option | Confirmed at the NOR transaction level | The optional poll hook uses the stock commit and ready-status path. The isolated erase/program comparison matched exactly. |
| P3. Scheduled equivalence | Unresolved | The native readback prefix matches through the first busy query. A committed-image and directory-record comparison requires two drained runs. |
| P4. Resumable provider harness | Confirmed | The harness resumed an active named open, accepted all three native Body chunks, and checkpointed the completion wait. The stock tables have no Inbox selection. |
| P5. MIDI acceptance | Confirmed with modified NOR timing | Resuming the one-job checkpoint completed the move to Melody. Native readback and committed NOR both matched the factory MIDI. Stock completion remains unverified. [Continuation evidence](java-obex-export.md#timing-modified-continuation) |

### Timing method

The original Phase 5 runs used one `Machine.run` quantum at a time with an
allowance of 10,000 instructions and 32 virtual device ticks. They retained
the checkpoint's legacy-yields epoch policy. Stage 5D replays named PUT
with the current runtime budget and stock NOR. A copy import can end the
quantum at its continuation. The path under test uses `0x0001611E` to call the byte-copy
veneer at `0x00010E8C` and resumes at `0x00016122`. Quanta ending there
sample the import boundary and charge the wall time of the entire quantum.
They include dispatch and device-epoch overhead. Kernel idle samples use
the bootstrap idle task `0x1A3C` at `0x03B7FCA6` and its short callee.
These endpoint categories are separate from the storage worker's own task
`0x1DFC`, including its status-poll endpoints at `0x0003C708–0x0003C776`.

The stock `NorFlash` model starts a halfword program with three device ticks
of busy time and an erase with twenty. Command, address, lock and data
checks precede the busy interval. The original writer polls bit 7 at
`0x0003C708`. A regular epoch advances flash and the other device models
by 32 ticks in their normal order. Both busy durations fit in one such
epoch, so simply shortening three ticks to one would retain the first
busy-poll epoch.

The diagnostic harness enables this timing change with `--fast-nor`. At
the ready-bit status read at `0x0003C708`, the hook checks the copied
writer against the stock ROM slice and can complete an unsuspended busy
operation whose address matches register r5 and the model's status owner.
The original diagnostic reached the normal completion path through
`NorFlash.advance(0)`. The harness and emulator menu now call the shared
completion code directly, which programs the original halfword or erases
the original range, persists the candidate and publishes ready status
`0x80` with zero additional device ticks. Earlier ready visibility can
change when native tasks run or read the clock. The per-operation compressed
NOR delta, flush, fsync and atomic replacement remain in the cost of every
durable commit.
[Fast NOR controls and benchmarks](performance.md#home-to-main-menu-latency-and-fast-nor)

### Guest-copy reference and first drain checkpoint

The retained `openwave-jar-custom-name/small-control/results.json`
records successful readback of both 305-byte archives, source ID
`0x80000676`, destination ID `0x80000677` and an exclusive-create
retry returning `0x10003467`. Its storage query returned busy mask 2.
The receipt records zero NOR operations and no scratch backing, so
it supplies a native-return reference and cannot supply the committed
image for the two-mode comparison. The historical helper masked IRQs
around its borrowed calls. The scheduled replay keeps the starting
task's IRQ mask and waits for the original worker.

A 180-second **timing-modified** trial reproduced those native results,
including response status 200, two identical readbacks through EOF, the
same IDs and busy mask 2. It reached the first sleep in the extra
durability drain with 320 programs completed. Of its 5,600 quanta
(32.4 quanta/s measured inside the run calls), 4,689 ended at the copy
import continuation and accounted for 116.6 of 172.8 seconds in those
calls. One ended within the poll range (2.5 seconds), and none ended
at the identified kernel-idle PCs. The dominant cost before the
durability drain is the series of copy-import yields. After the drain
begins, work moves to the native storage task.

The 240.65-second stock trial and the 180.19-second timing-modified
trial each completed 27 calls through the first durability query. The
entire call journals match, including return registers and output bytes.
Both then capped during their first drain sleep. The stock trial
completed 78 NOR operations over 5,638 quanta (24.51 quanta/s).
Its copy return at `0x00016122` accounted for 4,689 quanta and 136.5 of
230.1 seconds in run calls. The NOR poll range accounted for 56 quanta
and 30.2 seconds. Neither trial recorded a kernel-idle endpoint.

The longer **timing-modified** trial reached the same native copy result,
then hit its 900-second cap in the 25th drain sleep. It completed 6,983 NOR
operations, of which 6,964 were shortened programs. Its 25,499 quanta
took 888.9 seconds inside run calls (28.69 quanta/s). The largest endpoint
group was the storage worker's call at `0x00013AAA → 0x00010E8C` and return
at `0x00013AAE` (17,440 quanta, 438.3 seconds). The browser-side copy return
at `0x00016122` accounted for 4,689 quanta and 91.7 seconds, and the NOR
poll range accounted for 17 quanta and 35.1 seconds. Long quanta in the
writer can include many committed operations in this mode.

The isolated NOR device check issued the same erase and halfword program
to separate disposable backings. Both paths returned `0x80` for each
completed operation and produced identical durable delta and array bytes.
That check measures the individual modeled transactions. The scheduled
guest copy is the equivalence check for directory metadata, identifiers
and firmware returns.

### Stop condition and open questions

Both official MIDI trials hit their caps in the provider's original
storage wait. The longer stock and timing-modified copy replays were
stopped at that gate, before a pair of drained images was available.
The last timing-modified copy progress sample recorded 30,500 quanta
and 13,408 NOR operations during its 31st drain sleep. This did not
measure a copy cycle lasting an hour. Durable equivalence remains
unverified. Treat `--fast-nor` as a diagnostic experiment with its
timing change disclosed.

The later continuation completed the timing-modified MIDI control.
Its storage query reached zero, and the original reader and the committed
NOR backing each produced the exact 192-byte factory MIDI at
`/UD/SOUND/MELO/CTL.MID`. The continuation took 644.46 wall seconds.
The original 305-byte copy comparison remains open.

1. Resume the L3 stock Melody checkpoint inside `0x02EF5528` with
   `CTL.MID` already accepted. Observe whether the queue reaches zero at
   `0x03B35174`, whether the wait at `0x03B30D42` retires, and whether
   `0x03C365D8` accepts selector 5 and `0x03C43D84` moves the same
   file ID. Compare the stock native readback through EOF and the committed
   Melody entry with the completed timing-modified receive.
2. Replay the two 305-byte copies from the same address-entry checkpoint.
   At `0x03B35174` wait for zero, then require identical full committed
   NOR banks, native directory and file records, file IDs, and call
   returns. The early match covers the first 27 calls. A difference
   after that would make the timing flag unsafe for this replay.
3. At `0x02EF5C50`, bring up an ordinary IrDA OBEX File Transfer session
   and select Melody via SETPATH before sending the same named MIDI.
   Observe the stock provider calls, final wire response and committed
   readback. That would extend the direct-provider evidence to the
   transport path.

### Stage 5D stock scheduler and storage cost

The original provider script supplied `quantum=10000, device_ticks=32`
per call. The historical re-enable profile omits the epoch policy and
therefore restores `legacy-yields`. With that policy the emulator skips
the whole-cycle witness, so the eligible count and the admitted count
were both zero for each established L1/L2 run. The old receipts did not
have yield counters. `--fast-nor` controls a separate first-poll diagnostic.

| Retained receipt | Lineage | Quanta | NOR operations | Wall s/op |
| --- | --- | ---: | ---: | ---: |
| `provider-reenable-stock` | L1 | 9,450 | 2,113 | 0.5684 |
| `provider-reenable-fast` | L2 | 30,452 | 9,862 | 0.1218 |
| `provider-reenable-fast-completion` | L2 | 59,127 | 50,162 | 0.0368 |
| `provider-fast-02` activation | L2 | 49,815 | 27,941 | 0.0782 using 2,183.9 s across both segments |
| `copy-fast-03` | L2 | 25,499 | 6,983 | 0.1289 |
| `copy-fast-observe` | L2 | 5,600 | 320 | 0.5631 |
| `copy-stock-observe` | L1 | 5,638 | 78 | 3.0853 |
| `copy-stock-01` | L1 | 229 | 0 | — |
| `copy-trace-False` / `copy-trace-True` | Stock NOR, epoch settings unverified | 229 / 211 | 0 / 0 | — |
| `settle-idle-01/warm-stock` | L1 | 16,276 | 148 | 3.6537 |
| `settle-idle-01/warm-fast` | L2 | 16,364 | 1,438 | 0.3765 |
| `settle-interrupt-01/warm-stock` | L1 | 460 | 0 | — |
| `settle-native-wait-01/warm-stock` | L1 | 17,593 | 1,172 | 0.3075 |
| `settle-short-01/profile-host` | L1 | 7,761 | 834 | 0.7208 |
| `settle-short-01/proof-eager` | L1 | 6,934 | 128 | 4.1751 |
| `settle-short-01/proof-lazy` | L1 | 6,934 | 128 | 3.9397 |
| `settle-smoke-01` stock cases | L1 | 2,456–3,009 | 0 each | — |
| `settle-smoke-01` fast cases | L2 | 2,350–3,094 | 0 each | — |

`copy-fast-limit` and `copy-stock-03` retain backing files without run
receipts. The Inbox guard rejected directory selection before entering
the guest. The campaign's file comparisons are offline. The activation
receipt's wall field is shorter than its accumulated scheduler time, so
the table uses the separately recorded two-segment wall interval. A rate
at a cap describes the work reached and includes pre-write wall time.

`--epoch-policy runtime-default` restores the input under its saved
profile and selects 2,000 instructions, 4 ticks and `instruction-budget`
for continuation. It retains the archive's `legacy1024` grid, existing
deadlines and peripheral policy. `--epoch-policy checkpoint` keeps the
original diagnostic schedule by default. In the campaign the fast NOR
reference cases keep that schedule when the stock cases use L3. The
schedule and admitted counts are included in resumable receipts.

The re-enable worker at TCB `0x1DFC` has stack base `0x0314DB38`, size
`0x3E8` and Thumb entry `0x03B6EFBD`. The copied writer at `0x0003C418`
matches the ROM slice. The 295.49 s smoke reached 12,065 epochs, 48,260
ticks and 6,766 stock NOR operations. The witness admitted 770 yields in
mode 1 and 5,996 in mode 2, all on `0x1DFC`. Mode 0 remains covered by
the original short equivalence proof. At the smoke cap the queue held 18
jobs and reclaim was 0. [Witness conditions and baseline](nor-busy-poll-yield.md#storage-hook-cost).

The L3 continuation capped inside End-of-Body after 878.09 cumulative
wall seconds and 23,315 stock NOR operations. Worker `0x1DFC` admitted
1,098 mode-1 and 10,264 mode-2 yields. Main `0x1FFC` admitted another
82 and 11,871, respectively. The measured run includes time alongside
verification work. At least 11,345 additional operations completed
after the first sample with queue 0 and reclaim 3.

During the continuation a live receipt read collided with Windows'
checkpoint replace. The staged receipt already matched the published
archive SHA-256, and the audit resumed from that pair. The harness now
retries transient Windows replacement failures and validates a staged
receipt against the archive before recovering it.
[Final cap and resume commands](speed-ledger.md).

#### Directory and program cost model

The [read-only estimator](../../../scripts/ot756_campaign/storage_cost.py)
overlays the committed archive sectors on the original image. The re-enable
input bank SHA-256 is
`1883b61f7b5ccd48cf236b8278c94c02263cbefc732b0a39e461d5521042a4ec`.
Logical 679 allocates 7,104 bytes in 2,048, 2,048, 1,792, 736 and 480-byte
extents, plus a 64-byte extent list. Each parent occupies 92 bytes,
with the table reference at +0 and the row count at +26. Each child
occupies 76 bytes.

| Path | Logical | Rows | Allocated bytes | Extents in order | Extent list bytes |
| --- | ---: | ---: | ---: | --- | ---: |
| `/UD/INBOX` | 711 | 0 | 0 | No live record | 0 |
| `/UD/HTML` | 710 | 0 | 0 | No live record | 0 |
| `/UD/SOUND/MELO` | 733 | 36 | 2,912 | 2,048 / 384 / 480 | 32 |
| `/UD/SOUND/LINK` | 732 | 78 | 6,400 | 2,048 / 2,048 / 768 / 608 / 608 / 320 | 64 |
| `/UD/PHO/CAM` | 723 | 7 | 1,216 | 1,216 | 0 |
| `/UD/PHO/IMA` | 727 | 41 | 3,296 | 2,048 / 992 / 256 | 32 |
| `/UD/PHO/LINK` | 728 | 106 | 8,160 | 2,048 / 2,048 / 2,048 / 1,760 / 256 | 32 |

For a new name, the create at `0x03C43648` accounts for two distinct
logical metadata records, the parent index and the Inbox table. Body
write adds one logical payload record, across as many physical fragments
as needed. Cross-directory rename `0x03B306F2` budgets three metadata
records, the parent index and both file tables. It uses a 92-byte parent
write at `0x03B309F4–0x03B30A0A` on the allocation branch and reads or
writes 76-byte table entries around `0x03B30ADE–0x03B30B2E`. The model
keeps the payload identity on rename. Optional link work at
`0x03C44128–0x03C44136` can add another table. On the cleanup branch,
`0x03C439F8 → 0x03B318F4 → 0x03B315BC` updates the parent and folder
table and retires the payload if allocated. At most two metadata records
plus the payload are involved in the modeled Inbox deletion, with no link
record. These counts describe distinct logical objects. The exact request
sequence, including whether an empty source table can be retired with
fewer programs, requires a write-attributed run.

The scenario charges two parent updates and three file-table replacements
plus two in-place halfword pairs for staging and close, as in the JPEG.
It budgets one parent update and one table replacement per side of a
cross-directory move, using the live fragments that span each parent row
and the largest existing file-table fragment for a representative rewrite.
It charges 30 bookkeeping programs per such rewrite. The optional link
case budgets two jobs touching two fragments each. The payload floor is
the size rounded up to a halfword. The scenario adds eight bookkeeping
programs on its first 2 KiB job, then a 2 KiB copy and 32 bookkeeping
programs on every append. Body buffering, repeated list growth, shared
fragments and reclamation can move the measured total outside this scenario.

Applied to the L3 JPEG record sizes and observed job structure, these
assumptions predict 11,939 against 11,358. The link allowance is high by
1,220 programs and the file-table allowance is low by 633. The payload
estimate uses the measured second-fragment copy. The large-archive append
assumption remains unverified. The L2 Melody total exceeds the
5,522–9,738 program estimates by 40,424–44,640 operations. The starting
queue held 23 jobs and the completed L2 run went through reclaim state 3.
Background writes and reclamation are the simplest explanation for the
gap. Repeated replacements or link work specific to this receive could
also contribute. The total cannot identify the per-file share.
[Estimates by destination](speed-ledger.md#d3-halfword-programs).

#### Stage 5D open questions

1. Finish L3 at `0x02EF5528` with the original CTL.MID and Melody
   selection. Observe the selector-5 native check, category-5 move, both
   Java visit counts, EOF and the cold backing SHA-256. Compare the two
   completed banks with [the receipt comparator](../../../scripts/ot756_campaign/compare_receive.py).
   A proved change solely at file-row +4 is timing-derived. A changed
   file ID, payload or unclassified live row is recorded independently.
2. Use L3's resulting `finished.ppst` and factory CTL2.MID in another
   Melody PUT at `0x02EF511A`. Compare distinct worker requests at
   `0x03B6F108`, operations and wall time with CTL.MID. A smaller
   queue or shorter reclaim interval would help identify a one-time cost.
3. Use selector 43, 44, 45, 46 or 30 at `0x03C365D8` with the full
   archive fixtures and the stock directory row. Observe whether common
   reader preparation succeeds, the basename survives the move, both
   Java visit counts remain zero and the exact bytes survive cold reload.
   Attribute the storage requests by logical ID and reclaim state to
   test the folder and large-body predictions.

#### Phase 6A cost refit

The pre-refit range in the speed ledger is 5,522–9,738 halfword programs
at 192 bytes and 5,579–9,795 at 305 bytes. The CTL2.MID heartbeats place
the bulk of the 192-byte transfer work near 11,800–12,000 operations,
before the queue-zero part of collection. Across the full warm L3 run
the storage worker `1DFC` accounted for 12,588 admitted NOR polls and
`1FFC` for 27,044. Their sum exceeds the 39,629 completed operations by
three. The poll counts show ownership and the queue timeline bounds the
phases. Exact program attribution would require operation-aligned traces.

**Confirmed.** Collection recurred although the warm run started from
queue 0 and reclaim state 5. **Inferred.** About 26,000 operations in
each completed L3 control are attributable to collection, separate from
payload and metadata. The smoke ledger stops at 64 operations with no
provider return or collection interval, so none of its rows measures
transfer-only cost or tests the archive predictions.
[Speed ledger](speed-ledger.md#d4-and-d5) and
[case results](java-obex-export.md#task-d-ledger-interpretation).

The short CTL3.MID replay records seven jobs at `0x03B6F108` on `1DFC`
before the provider's move. The observer decoded the original request
pointer at `SP+0x18` and the native input length at `SP+0x14`.

| Logical record | Jobs · input length | Programs | Observed copied bytes |
| --- | --- | ---: | ---: |
| Parent index 679 | 92 B update at offset 2,944 | 1,057 | 1,956 |
| Inbox table 711 | 76 B create, 4 B update, 4 B in-place, 76 B update, 4 B in-place | 164 | 112 |
| Payload 1007 | 192 B write | 104 | 0 |
| Total before End-of-Body return | Seven jobs | 1,325 | 2,068 |

The 92-byte parent update copies 978 old halfwords and commits 1,057
programs. The payload uses 96 halfwords and eight additional programs.
By provider return, the earlier queue had reached zero and the native move
had published ten more jobs. This later metadata work is the missing
dominant component. The short replay stops before the ten jobs are
consumed, so their exact record and link-table distribution is unresolved.
The fit budgets 10,475–11,275 programs after provider return for Melody
and adjusts other destinations for their live table and link extents.
The archive forecasts assume the same filesystem staging and adjust
for destination metadata. Rejection budgets staging, Inbox retirement
and repeated replacement. An operation-aligned trace through the
post-move jobs at `0x03B6F108` would distinguish extra records, link-table
writes and fragment copies.

| Destination | 305 B accepted, transfer-only programs | 305 B rejected with cleanup |
| --- | ---: | ---: |
| HTML | 8,891–10,745 | 2,504–3,686 |
| Camera | 11,441–12,241 | 2,504–3,686 |
| Image | 11,857–12,657 | 2,504–3,686 |
| Recorded Melody | 10,871–11,671 | 2,504–3,686 |

These predictions use the committed CTL.MID finished state. The HTML
108,981-byte append scenario estimates 119,197–121,051 transfer programs.
Fragment recopy frequency at that size is provisional. Add
25,000–27,000 operations separately for each observed collection pass.
At the measured warm rate of about 42 ms per operation, a 38,000–40,000
operation durable control takes about 1,600–1,680 s. A quick control instead
targets the sampled provider-return interval of 120–180 s.
[Estimator](../../../scripts/ot756_campaign/storage_cost.py) ·
[stock receipts and early readback](java-obex-export.md#phase-6a-stock-runs-and-campaign)

#### Full L3 archive costs

The full receipts reached idle before the host verification error.
Observed transfer counts subtract the recorded collector intervals from
the completed NOR operation count. The forecast remains the pre-run
comparison.

| Case | Forecast transfer programs | Observed outside collection | Collector operations | Total NOR operations |
| --- | ---: | ---: | ---: | ---: |
| C2, C3a–c, 305 B HTML, each | 8,891–10,745 | 3,543 | 0 | 3,543 |
| C3d, 305 B Camera | 11,441–12,241 | 10,154 | 27,040 | 37,194 |
| C4a–c and C6, 305 B rejected, each | 2,504–3,686 | 1,385 | 0 | 1,385 |
| C7, 108,981 B HTML | 119,197–121,051 | 64,573 | 55,552 | 120,125 |

**Confirmed.** Each 305-byte case reached provider return at 1,382
operations. HTML queued four jobs and used 2,161 further operations.
Rejections queued three jobs and used three further operations. Camera
queued eight jobs and started collection after the queue drained at
10,001 operations. C7 ran two collection passes during End-of-Body,
spending 27,040 and 28,512 operations in their recorded intervals. It
returned at 117,964 operations and used the same 2,161 post-move
operations as small HTML.

**Confirmed.** From provider return to idle, `1DFC` admitted 160 mode-1
and 2,001 mode-2 polls for each HTML receive, including C7. Each
rejection added three mode-1 polls and zero mode-2 polls. Camera added
3,278 mode-1 and 5,494 mode-2 polls. Its collector interval accounted for
27,040 completed operations on `1FFC`. Both C7 collections were on
`1FFC`. Their 55,552 operations bring the total close to the forecast
transfer range by coincidence. The observed transfer cost is 64,573.

**Inferred.** Differences in destination metadata best explain the
small-file costs on this starting volume. The Melody-derived budget
overstated the tested HTML move and rejection cleanup. The identical
post-move worker counts place the large-file forecast gap before
provider return. Fewer old-fragment copies, smaller copies or less
record and link-table work than assumed could account for that gap.
**Unknown.** The poll counters do not identify individual records or
copy extents. A request-aligned trace at `0x03B6F108` through the append
and later move would distinguish those explanations.
[Full L3 receipt review](java-obex-export.md#task-d-ledger-interpretation).

### Reproduction

Set `OT756_FIRMWARE` to the external TH42V-3EALRU1 image and point
`PYTHONPATH` to the checkout's `src`. Pass the appropriate checkpoint
and a new disposable output directory to the
[harness](../../../scripts/audit_ot756_provider_receive.py).

```text
python scripts/audit_ot756_provider_receive.py copy ADDRESS_ENTRY.ppst COPY_OUT --seconds 3600
python scripts/audit_ot756_provider_receive.py provider IR_REENABLE.ppst MIDI_OUT --directory Melody --seconds 1200
```

For a timing-modified trial add `--fast-nor` and use a different output
directory. Repeat a capped provider invocation with `--resume`, the original
input and the same output directory and options. The harness restores the
checkpoint's committed NOR into a separate scratch backing and resumes the
in-flight native primitive from its journal. It runs the original file
reader to EOF and compares the relevant full directory records and committed
file payloads independently from the write path.

The targeted OT-756 NOR, flash, ROM-library and IrDA tests passed
(295 tests with the external firmware). The full emulator suite was
outside this pass. The paired receive receipts and their last snapshots
are under `provider-reenable-stock/` and `provider-reenable-fast/` in the
disposable Phase 5 output. The completed timing-modified receipt and
verified NOR backing are under `provider-reenable-fast-completion/`.
The paired short copy receipts are under `copy-stock-observe/` and
`copy-fast-observe/`.

### Settling campaign

[The campaign script](../../../scripts/ot756_campaign/settle_and_compare.py)
separates host persistence from guest NOR timing. Set `OT756_FIRMWARE` to
the supplied image and pass the original re-enable snapshot with its
sibling profile JSON. Choose an output directory outside the checkout.

```text
python scripts/ot756_campaign/settle_and_compare.py --plan --checkpoint IR_REENABLE.ppst --out CAMPAIGN_OUT
python scripts/ot756_campaign/settle_and_compare.py --smoke --checkpoint IR_REENABLE.ppst --out SMOKE_OUT
python scripts/ot756_campaign/settle_and_compare.py --run --checkpoint IR_REENABLE.ppst --out CAMPAIGN_OUT
```

The full campaign runs the profile, the paired persistence proof, the
two idle lineages, the comparison, and four MIDI receives from the warm
checkpoints. Use `settle` to run the idle pair and their comparison, or
`provider` to test already-produced warm checkpoints in the same
campaign directory. Add `--resume` to continue that output. Each warm
checkpoint requires five consecutive native zero-busy queries with a
zero queue count and reclaim state other than 3. Repeated queries use
native sleep, leaving the original scheduler to advance. The script
records `settle-summary.md`, `PASTE_ME.md`, and receipts and resumable
snapshots in independent case directories.

The warm pair always includes stock and modified NOR timing.
`--lazy-persist` uses deferred persistence for both warm-up cases as
well as the labelled lazy receive cases. `--fast-nor` extends modified
timing to the paired short persistence proof. Isolate any case with
`--case NAME`.

#### Retained smoke and settle receipts

All three receipts use repo revision `539e44d153d0dbe7bb45939df996e694d43b960b`,
Python 3.15.2, Unicorn 2.1.4, the TH42V-3EALRU1 image, and re-enable
checkpoint SHA-256 `058944142ea141507583183fd6aeb9ad307b43837ceb982af9c6b425ccb865cf`.
The runtime outputs are retained externally. These hashes identify the
reports used here.

| Retained report | SHA-256 |
| --- | --- |
| `settle-smoke-01/PASTE_ME.md` | `3d33f8cf4ab7a884481645d271bed05de35a40ac54e559afe6a9da55dc9d2c2f` |
| `settle-short-01/settle-summary.md` | `126ad6e9eeab03c4285ac659bf27038ca907cb8115b9ee7cc8bc1725ec32f851` |
| `settle-idle-01/settle-summary.md` | `3996ff09c906d7e2698776a093f09fb4a8f30e1c78d7e378ef519da79c376fb5` |

The five-worker smoke reached all eleven cases. Nine runtime cases hit
their wall caps before the first NOR commit. Both offline comparisons
reported incomplete prerequisites. The four receive cases used the cold
re-enable checkpoint because a warm checkpoint was unavailable. Each
runtime case that reported a committed bank retained the starting hash
`1883b61f7b5ccd48cf236b8278c94c02263cbefc732b0a39e461d5521042a4ec`.
The smoke checks dispatch and checkpoint wiring. The warm-equivalence
and receive acceptance gates remained open.

| Smoke case | Timing and persistence | Outcome | Wall seconds |
| --- | --- | --- | ---: |
| `profile-host` | L1, per operation | Incomplete at cap | 181.81 |
| `proof-eager` | L1, per operation | Incomplete at cap | 181.52 |
| `proof-lazy` | L1, lazy | Incomplete at cap | 181.47 |
| `compare-persistence` | Offline | Both prerequisite proofs incomplete | 0.00 |
| `warm-stock` | L1, per operation | Incomplete at cap | 182.61 |
| `warm-fast` | L2 timing-modified, per operation | Incomplete at cap | 182.67 |
| `compare-warm` | Offline | Both idle prerequisites incomplete | 0.00 |
| `receive-stock` | L1, per operation | Incomplete at cap | 181.53 |
| `receive-stock-lazy` | L1, lazy | Incomplete at cap | 181.34 |
| `receive-fast` | L2 timing-modified, per operation | Incomplete at cap | 181.41 |
| `receive-fast-lazy` | L2 timing-modified, lazy | Incomplete at cap | 181.34 |

#### Host cost and persistence

The stock ten-minute CTL.MID slice times the original delta encoder,
buffered flush, fsync and atomic replacement separately. Total
per-operation persistence also includes file creation, writing and
cleanup. Emulation time is measured run-call time minus the timed
persistence calls. `--lazy-persist` uses the flash model's existing
pathless backing during execution and uses the normal durable writer at
checkpoints and exit. The original `NorFlash.advance` still applies
the operation, status and array projection. Abrupt termination can
discard work after the last checkpoint. The short proof compares the
two modes at the same native-operation boundary, separately from
`--fast-nor` and the warm-stock versus warm-fast verdict.

The short proof used original NOR timing in both cases. Eager and lazy
each reached 128 committed operations at quantum 6,934. All four
completed native call records matched, including named open and the
three Body chunks. Archived CPU state, memory hashes and NOR status
also matched. The full committed banks reopened from disk had the
same SHA-256
`cb9c7083bfef847e0c8d4b80a55612110cb742076c6d7601deae128c35385019`.
Eager took 534.41 wall seconds and lazy took 504.28, a 1.06× ratio for
this prefix under concurrent test load. Time inside run calls was
490.83 and 465.60 seconds, a 1.05× ratio. Both cases were still in
End-of-Body at the shared operation boundary.

In the 600-second stock CTL.MID profile, 834 operations completed. The
profiler first exposed a missing host replacement method in its
instrumentation wrapper. The wrapper was corrected, checked against a
standalone durable program, and the receive resumed from its last
saved boundary. The cumulative receipt excludes the stopped interval
and recorded 601.14 wall seconds and 554.92 seconds inside run calls.

| Measured component | Seconds |
| --- | ---: |
| Delta encoding | 4.04 |
| Buffered flush | 0.04 |
| fsync | 2.98 |
| Atomic replacement | 0.98 |
| Other per-operation host persistence | 2.36 |
| All per-operation host persistence | 10.40 |
| Emulation outside persistence | 544.53 |

Persistence accounted for about 1.9% of run-call time in this slice.
The ratio depends on how much of the slice is spent committing NOR. The
paired proof includes the inherited queue wait, and its wall ratio
does not isolate the cost of host persistence.

#### Paired idle comparison

The warm comparison inventories native directory tables, 76-byte
file records, file IDs, and declared payloads from both complete
committed NOR banks. It can attribute the four-byte clock word at
file-row `+4` to the packed-clock code at
`0x03B2D9CE–0x03B2DA40`. It requires the same other live logical bytes
before calling a changed layout timing-derived. Unreadable or unexplained
differences leave the verdict open.

The paired nine-minute settle slices used original status queries and
sleeps, with no kick. Both queues initially grew from 23 to 51. The
storage worker then made progress in both cases.

| Idle case | Outcome | Wall seconds | Quanta | NOR operations | Queue at cap | Reclaim at cap |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| L1 stock | Incomplete | 540.75 | 16,276 | 148 | 30 | 0 |
| L2 timing-modified | Incomplete | 541.40 | 16,364 | 1,438 | 29 | 0 |

Neither snapshot reached the five-query idle gate. The bounded-run
verdict remains **STOP** for the warm receive experiments. Native queue
processing was the remaining bottleneck. Bank equivalence and warm MIDI
receipts require completed warm states.

## Phase 6A static predictions

For an object stored as `/UD/HTML/FX.XHTML`, Openwave's helper
`0x03F1F2B4` selects its HTML root on first use by opening
`/UD/HTML/TEST.XHTML` at `0x03F1F2CE`. Success caches `/UD/HTML` and
closes the probe. Failure caches `/SDM/HTML`. In the re-enable archive
the cached pointer at `0x032F9724` is zero and the committed HTML
directory has zero files. With that state and no `TEST.XHTML`, a new
`FX.XHTML` leaves `file://FX.XHTML` pointed at the ROM HTML root.
`file:/UD/HTML/FX.XHTML` instead takes the absolute-stem branch at
`0x03F1F356`, stripping the final suffix before the `.dsc` probe
`0x03F1F4C8` and native directory fallback `0x03F1F8AC`. The local
loader needs a resolvable typed entry and a readable file. A successful
lookup can still lead to a document parse failure for a ZIP body.
The [later foreground link run](openwave-file-access.md#foreground-local-link-results)
showed how C2's exact archive bytes appear on the LCD.
[Named PUT predictions and checks](java-obex-export.md#phase-6a-static-predictions).

### Task E Openwave lookup

The completed L3 run used a fresh copy of the durable C2 state for each
URL. The state had 25 browser MIME rows and an unset HTML-root cache.
The [Task E script](../../../scripts/audit_ot756_openwave_lookup.py)
called the original synchronous resource wrapper at `0x03EF0614`.

| URL | Native lookup and response |
| --- | --- |
| `file://a_default.XHTML` | Opened `/SDM/HTML/a_default.XHTML`. Status 200, class 26, `text/html`, and 3,048 bytes matching the ROM page. |
| `file://FX.XHTML` | Probed `/SDM/HTML/fx.xhtml.dsc` and `/SDM/HTML`. Returned a null response handle with no body or response status. |
| `file:/UD/HTML/FX.XHTML` | Opened `/UD/HTML/FX.XHTML`. Status 200, class 26, `text/html`, and all 305 C2 bytes. |
| `file:/UD/HTML/FX` | Resolved the same `/UD/HTML/FX.XHTML` file and returned the same status, MIME class and bytes. |

**Confirmed.** In all four copies, the root selection probed
`/UD/HTML/TEST.XHTML`, which was absent on the committed C2 volume,
and cached `/SDM/HTML`. The double-slash C2 request searched that ROM
directory and never opened the archived file. Both single-slash absolute
requests probed `/UD/HTML/FX.dsc` and entered the directory fallback.
The trace then recorded `/UD/HTML/FX.XHTML` and the content reader.
Their body SHA-256 was
`89ad9a1af450e0595787b4921e9a62de39e075566246b3954aa7b6325aa97d34`,
matching the C2 source, native EOF and cold NOR.

All four calls completed with zero NOR operations and reached none
of the monitored navigation, Java or write boundaries. The response's
`text/html` label is the firmware's resource type for this file.
Document parsing, display and physical IrDA remain unverified.
The retained `TASK_E_OPENWAVE_L3/task-e-results.json` identifies
C2 checkpoint SHA-256
`71aacd868b2574d8e13d7390b5c5594a6d5524429e78f8e1e3c8281c0f38b376`.
The offline review verified that checkpoint and its cold NOR backing
and recomputed the factory control hash from ROM.

To repeat the probe, pass the finished C2 checkpoint, a new output
directory and `--firmware` with the external image. Add `--plan` for
offline handoff verification.

### C2 Openwave navigation

The navigation run at `08e9477` used fresh copies of the same durable
C2 state for the ROM control and `file:/UD/HTML/FX.XHTML`. The probe
matched each input at the original markup compiler. Both returned
compiler result 0 and parser class 16. The dispatcher received each
compiled handle with status 200, and the compiled-document handler
returned. Neither receipt recorded a rejection or a monitored Java
entry. These results establish compiler acceptance and document dispatch.

All four before-and-after LCD captures are identical. The screen
remains on the Tools menu with Infrared selected, and the LCD write
count stays at 319,488. Both cases stopped at PC `0x03B2DCC8`,
LR `0x03C4397B`, SP `0x0315BED4`, with no pending guest memory trap.
The receipt `C2_OPENWAVE_NAVIGATION_L3/navigation-results.json` and
the PNGs are retained separately.

**Inferred cause.** The stop is at the filesystem-open entry whose
first instruction only pushes registers to the mapped stack. The
previous trace tried to read 100 bytes from R0 as a path at that point.
The original open resolver branches on bit 31 of R0 and supports a
numeric file ID. The receipt did not save R0. The corrected trace records tagged IDs
without dereferencing them and bounds pathname inspection to readable
memory. The native file-open behavior and guest fault checks remain
in effect. [Native file-open argument evidence](native-filesystem-path-audit.md#file-open-by-id).

**Confirmed on the retry.** With the `0cd0afe` correction, both the
ROM control and C2 passed the former stop site. The trace recorded
file IDs `0x80000503`, `0x8000053A`, `0x80000653` and `0x80000662`
at LR `0x03C4397B` on task `0x1CBC` in each run. Both completed the
1,000-epoch observation window without an unmapped-read diagnostic.
The compiler again returned 0, the parser returned class 16, and
the matched compiled document reached the handler with status 200.
Neither receipt logged rejection, a local error or a Java boundary.

The compiled-document handler recorded no LCD writes during either
call. The total pixel-write count later rose from 319,488 to 360,448.
The two final PNGs are byte-identical and show the native infrared
activation warning (`Инфракрасный порт активирован!`). The before
PNGs also match and show the Tools menu. The LCD change therefore
shows the alert. No browser page was visible for either input in the
observed window. Each retry recorded four NOR operations. Their
disposable backings matched byte for byte, and the C2 backing still
contains the original 305-byte archive.

Keep `C2_OPENWAVE_NAVIGATION_L3_RETRY/navigation-results.json` and both
pairs of LCD captures alongside the earlier stopped run. The receipt's
`render-path-reached` result describes the observed document handler.
Visible rendering was later established through
[stock link selection](openwave-file-access.md#foreground-local-link-results).

The follow-up script
[audit_ot756_openwave_wap.py](../../../scripts/audit_ot756_openwave_wap.py)
restores the durable C2 checkpoint separately for each URL. It waits for the
native infrared notice and dismisses it with C. It opens Homepage, waits
for a foreground browser document, then uses Browser menu on the GPRS
error screen or the browser Options route to reach Go To URL. The WAP
menu's Homepage row is read at `0x03D8BCD4`. Openwave's menu handler
`0x03F37A90` and address handler
`0x03F36C1C` correspond to `internal:main-menu` and `internal:goto-url`.
The receipt records the Options screen, native URL submission, document
dispatch, Java boundary stops and staged LCD captures.
[OT-756 manual, section 11.5](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf#page=34).
A rendering verdict requires the foreground browser to paint the document
view that the matched compiled-document handler installed.

#### Active WAP Options run

**Confirmed.** The user-run L3 receipt identifies the Homepage and browser
Options route from `68a6e005`. It is retained as
`C2_ACTIVE_WAP_L3/navigation-results.json`, SHA-256
`78fca6e4a520450e55c0a544811971dea64c34a22510e25bb39ab34a5fd4faa4`.
Both cases acknowledged C press and release on the infrared notice
(view 556), returned to Tools (view 266), then selected WAP from the main
menu (view 264). The alert-stage and Tools captures still show the same
Tools frame. The last frames show the Openwave startup splash, with the
hourglass and RSA BSAFE logo. Both have 405,376 pixel writes and their
`after.png` files are byte-identical, SHA-256
`4054056e11f1821a10c11224c3c8c7ad16db98936e37b1ac587a2d418bd7cd21`.

| Case | Last native state | L3 epochs | NOR operations | Wall seconds | Result |
| --- | --- | ---: | ---: | ---: | --- |
| ROM control, `file://a_default.XHTML` | View 1, browser app state 5 | 24,958 | 14,438 | 900.04 | Inconclusive at `open WAP` |
| C2, `file:/UD/HTML/FX.XHTML` | View 1, browser app state 5 | 30,373 | 19,354 | 900.04 | Inconclusive at `open WAP` |

**Confirmed.** The harness timed out waiting for either the WAP menu
(view 331) or a browser document that passed its foreground and active
document checks. No Homepage, Options or address capture was recorded.
The target-URL observers arm at submission, so the empty open, dispatch,
rejection and Java fields provide no evidence about handling either URL.
Keep the receipt and both case LCD directories with the earlier navigation
captures.

#### Openwave initialization in the C2 checkpoint

**Confirmed offline.** In C2's finished state, browser task `0x1CBC`
is blocked in its ordinary receive loop at the call ending at
`0x03E82C92`. The toolkit initialization flag is 1, wrapper state
`0x032FC0FA` is 2, and the storage queue is empty with reclaim state 5.
The application manager still has browser app 1 in state 6 and its
GUI-ready byte `0x032D2D40` is zero. The saved GUI mailbox slot
`0x0314A4B4` links through `0x03004990` and `0x03003AF0` to the
`0x0300FCAC` packet carrying the native `0xEA` initialization reply,
app 1 and status 0.

On the supported image, `0x03E81864` puts the wrapper in state 2 before
`0x03E818B4` calls the reply producer `0x03E815A8`. The GUI dispatcher
`0x03E3FF08` forwards the reply to `0x03E3F794`, whose acceptance branch
requires app state 6. A successful reply changes it to state 3, and the
native lifecycle callback at `0x03DFDA18` publishes GUI-ready. The older
native browser initialization run independently observed that transition.
Its pre-transition archive contains the same reply payload.

**Inferred.** The keypad probe selected WAP before the GUI completed that
handshake. In the failing runs the app finished in foreground state 5,
outside the reply's acceptance state. The old receipt has no lifecycle
trace to establish when its reply reached the GUI. The observed NOR counts
also lack worker attribution.

The probe now lets the original GUI process the queued reply after
infrared dismissal. It verifies the background app state and GUI-ready
byte before it selects WAP. It captures that boundary and records native
reply and GUI notifications with storage progress during long waits. It
then starts the handset's Homepage and browser Options route.

#### Active WAP readiness retry

**Confirmed.** The readiness retry receipt is retained as
`C2_ACTIVE_WAP_L3_v2/navigation-results.json`, SHA-256
`e6ceab062edcf155ed97318221b613071ce6268384de0692f5fa754db9d6fcb9`.
Both cases received the successful native initialization reply at L3 epoch
108 with app state 6. The GUI callback at epoch 115 observed state 3,
and the receipt verifies GUI-ready 1 before WAP selection. The handset
took the direct-access branch. Both `homepage.png` captures show the
Alcatel globe with an hourglass during Homepage loading.

The right softkey press and release were acknowledged in native browser
view 1. Both final LCD captures show `GPRS недоступен` (GPRS unavailable).
The error screen had `Выход` (Exit) selected above `Меню браузера`
(Browser menu). The final PNGs are byte-identical, SHA-256
`77af2d24aa8dd633495294aab51b0cd473f9db3c292eae2dee51c6d4e1f83dc3`.

| Case | L3 epochs | NOR operations | Wall seconds | Result |
| --- | ---: | ---: | ---: | --- |
| ROM control, `file://a_default.XHTML` | 119,465 | 47,808 | 2,483.95 | Inconclusive at the Options / Go To URL wait |
| C2, `file:/UD/HTML/FX.XHTML` | 119,465 | 47,808 | 3,403.58 | Inconclusive at the Options / Go To URL wait |

The probe waited for a Go To URL row after the right softkey and sent
no further contacts. The receipt has no Options handler visit, address
editor, or local-URL submission. The GPRS error concerns the Homepage
attempt. The [foreground link run](openwave-file-access.md#foreground-local-link-results)
subsequently exercised the two local targets. Keep the receipt and the
two sets of LCD captures.

The follow-up probe recognizes the localized GPRS error by its title and
two LCD rows from the retained retry. It moves Down when Exit is highlighted,
verifies that Browser menu is highlighted, then presses the left softkey
labeled Select. The captures are `gprs-unavailable.png` and
`gprs-browser-menu-selected.png`.

#### Active WAP Browser menu retry

**Confirmed.** `C2_ACTIVE_WAP_L3_v3/navigation-results.json` has SHA-256
`2fe2228e08cb577cf473b19d04323fb1d4b6626f52f83efb9e61079aae04d22d`.
Both cases highlighted Browser menu, acknowledged the left softkey and
visited `0x03F37A90`. The final LCD captures show the numbered Browser
menu with Home highlighted and rows 1–6 visible. Both final PNGs have
SHA-256 `28e8b30adf9a959fa9c59c370c26a5cd5afdfcc95fb0bfea24493b169e56d0f9`.
Both stopped at epoch 132,029 with 47,808 NOR operations and reclaim idle
after the 40,000-epoch row lookup. Neither reached the Go To URL handler
or submitted a local URL. Their display, rejection and Java outcomes
remain unknown.

The stock menu response at `0x03F37B10` loads resource `0x500A`. Its
`browmenu` card stores the row actions in WML `option onpick` attributes.
The first six match the visible menu, ending with Send. The next option
at `0x03FAF50F` names `internal:goto-url`. The previous probe's tag scan
looked for an anchor or Go target backed by a URL string allocation.
The v3 receipt establishes that the scan missed the menu. It carries
no live tag records to isolate the precise failed check.

The revised probe verifies the known menu and follows its highlighted
number badges through row 6 before moving down to the next row. It
captures the selected row and requires the native Go To URL handler
`0x03F36C1C` before it will type the URL. Each case still independently
restores `C2/finished.ppst`.

**Confirmed.** `C2_ACTIVE_WAP_L3_v4/navigation-results.json` has SHA-256
`6b53db87dd4cce7df5d8a520b408c1462e16c5ede1aa19997163b116728ee98d`.
Both cases acknowledged the left softkey on Browser menu and stopped
at epoch 100,221, with 47,808 NOR operations and reclaim idle. Neither
recorded the menu handler. Both final PNGs still show the GPRS error with
the lower row highlighted and its text blank. Their SHA-256 is
`cbe50d4c415e68188370848ad9f77e9ceaf1a7a3a69fe3f6e1ab40ca5760c32a`.
Both waits started at epoch 92,029, calculated from the caps and final
epochs. V4 waited 8,192 epochs after the contact. V3 waited 40,000 and
recorded the menu handler and the numbered menu. The 31,808-epoch
difference accounts for the earlier termination. The precise handler
epoch was unrecorded in v3.

The probe restores the 40,000-epoch budget for Browser menu and uses
it for Go To URL. Receipts now record the menu wait start, the first
visit to each command handler, and the epoch of each LCD capture.
Offline inspection of `native-wap-enter-address-211/progress-0005.ppst`
also checked that the editor detector recognizes the earlier Enter
Address screen, with view 346, field 109 and the `http://` prefill.

#### Active WAP Go To URL form retry

**Confirmed.** In `C2_ACTIVE_WAP_L3_v5/rom-control`, the Browser menu
handler ran at epoch 106,902 and Go To URL at 127,858. The selected row
capture shows badge 7. `after.png` has SHA-256
`c6624ec60bbb17d45ebfff7ca4719752007d006c5b38a43f871b9df065b605ad`
and shows the Go To URL form, the `http://` draft, and the left softkey
`Измен.` (Edit). The probe waited for an editable field without activating
Edit. It stopped at epoch 167,871 before typing or submission.

The Openwave input toggle at `0x03F2A98A` writes the mode bit the
text target detector requires. The revised probe verifies the form and
the Edit label, presses the left softkey, then waits for writable focus.
It checks the full draft after typing and follows the form's OK button
if accepting the edit returns to the form. The resource `0x506F` binds
the accept action and the OK button to `internal:goto-url?ok?` with the
`url` variable. The probe records the edit toggle and exact query.

**Predicted from firmware.** At `0x03F36CB8` through `0x03F36CE8` the
Go To URL handler compares the submitted address with `http://`,
`https://`, `file://` and `device:`. The `file://` comparison at
`0x03F36CD8` includes the literal's NUL as its eighth byte. Both the
factory two-slash URL with a filename and the absolute single-slash C2
URL fail that comparison. With those exact submitted bytes, the handler
should reach the rejection branch at `0x03F36CF0` before resource lookup.
The new receipt distinguishes this branch from a loader or renderer
failure. The v5 ROM receipt predates text submission, so it does not
establish a rejection, render or Java outcome.

**Confirmed.** `C2_ACTIVE_WAP_L3_v6/navigation-results.json` has SHA-256
`5f92d00e77d8245904aa9bb19fc3e9dc8234bcbe99924d916af42ff3c5bf53e8`.
The ROM control captured the form at epoch 128,783. The keypad router
acknowledged the Edit contact. The one-hour wall limit expired at epoch
128,986, 203 epochs after the form capture. The final frame has the same
RGB hash as the form capture, with 13,184 additional pixel writes.
The receipt records neither an input mode toggle nor a URL submission.
The retained C2 files end with an early Tools capture and have no case
receipt. The reason that case ended is unknown.

The wall cap is now opt-in with `--seconds`. Each stage still has a finite
epoch budget. The receipt records the start of the editable-field wait,
and Ctrl+C preserves a partial case receipt. PNG names use capture order
within each case, for example `01-of-20-restored.png`. The denominator is
the maximum number of captures on the route. Shorter runs end at their
last captured step.

**Confirmed.** `C2_ACTIVE_WAP_L3_v7/navigation-results.json` has SHA-256
`94507e03778b34ed4e606cfc02a8259388a1af0dbbc9c5e4d3309f00168db9c0`.
The ROM control activated the Openwave input toggle at epoch 140,259 and
opened native view 481. Its `12-of-20-after.png` shows the editable
`http://` draft with the left softkey `Подтв.` (Confirm). The PNG file
has SHA-256 `627f94864cf5d7643b8991578c7361ae9e4640359f382caa0717c87ed835a8a9`.
The first C2 case was interrupted during startup. Both cases in
`C2_ACTIVE_WAP_L3_v7-attempt3` repeated the same editor transition and
stopped at epoch 168,919 before submitting a URL.

The v7 probe accepted native view 346, which belongs to **WAP → Enter
address**. The firmware descriptor for view 481 at `0x03E45B28` selects
the same editor group 5 and style 54, with visible text widget 109. The
updated probe accepts the focused widget in view 481 after observing the
Go To URL form and its active edit event. It uses the shared direct
typing adapter and sends the left softkey to confirm that modal.

The probe saves `checkpoint.ppst` and `checkpoint.json` in the first
case directory when view 481 is ready, before clearing the URL. C2 uses
an independent copy of that editor state, so the two cases share the
startup work and each begins with the same draft. A later invocation
can pass that directory as `--resume-editor`. Keep the original
`C2/finished.ppst` argument and its durable receipt. The probe checks
the editor checkpoint's recorded C2 source, file ID, length and SHA-256
before bypassing WAP startup. The older dashboard browser saves had no
`/UD/HTML/FX.XHTML` in committed NOR.

The C2-derived editor checkpoint had SHA-256
`1665c8ec39a0d97c4a119d99ee3057aa0fc4ce71fc0cd904b64467291c83c0c6`.
It was captured at epoch 140,631 with the `http://` draft and cursor at
zero. A headless restart from the verified checkpoint began directly at
view 481. Its first LCD capture was `01-of-20-address-editor.png`.

In the default automatic capitals mode, all 22 direct typing calls
completed, but the native buffer began `File:`. The native editor state
at offset `0x11` went from 1 to 2 to 3 on two `#` contacts. At 3, a
focused run preserved both a leading lowercase `f` and an explicitly
entered uppercase `X`. The probe selects this mode before queuing the
exact URL. [OT-756 user manual](https://manualzz.com/doc/9548801/alcatel-one-touch-756-owner-manual).

After the mode change, all 22 characters of each URL reached the exact
native buffer. The last redraw can momentarily unbind the editor. The
probe waits for it to become readable before comparing the finished
draft. Confirm copies the URL into Openwave's inline field, which still
shows `Конец` (End). The left softkey ends that edit and selects the form
button. On the wrapped address, the two-line field shifts the button down
and adds a scrollbar. The probe now verifies the heading outside the
scrollbar and the `Выбор` (Select) softkey before activating the button.

**Confirmed under L3.** Both exact URLs reached `internal:goto-url?ok?`
and took the scheme rejection at `0x03F36CF0`.

| Case | Submitted URL | Rejection epoch | Receipt directory |
| --- | --- | ---: | --- |
| ROM control | `file://a_default.XHTML` | 176,698 | `C2_ACTIVE_WAP_L3_ROM_INLINE_SUBMISSION` |
| C2 | `file:/UD/HTML/FX.XHTML` | 176,443 | `C2_ACTIVE_WAP_L3_C2_SUBMISSION` |

Both `navigation-result.json` receipts record the exact query, an empty
path-open list and zero Java boundary visits. Each also records six
open calls by native file ID. The final `04-of-20-after.png`
captures show `Неверный ввод. Попробуйте еще раз.` (Invalid input. Try
again.) and share RGB SHA-256
`bf4bc3c1d8b6e5f73a01a3d9a88c11b582cb2c9fa0ef51904bd6c26bd744604f`.
The two observed scheme rejections complete the audit. The earlier
direct native loader results establish lookup and compilation separately.

#### Full editor-checkpoint retry

**Confirmed under L3.** The single two-case invocation in
`C2_ACTIVE_WAP_L3_EDITOR_FINAL` restored independent copies of the same
editor checkpoint at epoch 140,631. It completed all 22 queued
characters in each case and recorded each exact submitted URL at
`internal:goto-url?ok?`. The final receipt is `navigation-results.json`
with SHA-256
`db79092102264d9d2bf31716c49c899dbab45b4010607a598c8e389bdda8c24c`.

| Case | Submitted URL | Scheme rejection epoch | Final epoch | Wall seconds |
| --- | --- | ---: | ---: | ---: |
| ROM control | `file://a_default.XHTML` | 176,698 | 180,800 | 488.29 |
| C2 | `file:/UD/HTML/FX.XHTML` | 176,443 | 180,544 | 444.08 |

Both took the rejection at `0x03F36CF0` and recorded zero path opens,
document dispatches, presentation events and Java boundary visits.
Each recorded five open calls for ID `0x90A4A420` and one for
`0x90A4A41A`. The calls carry the same IDs in both cases and supply no
target path. The two `05-of-20-after.png` captures are byte-identical
and show the same invalid-input message as the earlier probes. The
47,808 NOR operations reported in each case are cumulative from the
original C2 handoff. The editor checkpoint already includes all 47,808.

## Phase 7 typed direct create

### Native creator and provider checks

The [Send file to phone bridge](file-transfer.md) borrows a verified GUI
task and calls `0x03C43648` with `(stem, category, 0, media)` in
r0–r3 and `(0, handle_out, file_id_out)` on the stack. For HTML the category
is 30. Its path-builder switch at `0x03C417FA` selects `/UD/HTML` through
`0x03C418BE` and `0x03C419F8`. The suffix dispatch at `0x03C41A72` uses
media 37 for XHTML, 38 for WML, 39 for WMLC and 40 for WMLSC. For example,
`("FX", 30, 0, 37)` produces `/UD/HTML/FX.XHTML`.

The creator checks the category-30 counter at `0x033BA57C+0x0A` against
400 at `0x03C436B4`, obtains two path buffers, sanitizes the stem through
`0x03C41792`, and applies the category/media gate `0x03C41D90`. The path
builder limits the stem to 41 bytes at `0x03C417E6`. The filesystem
checks the whole component length, parent and capacity and uses an
exclusive create through `0x03B2DCC8`. File growth can still fail during
writes. The prototype uses the S0c substitutions, a nonempty sender stem,
the 45-byte filename budget including the suffix, and the 262,144-byte
document ceiling. UTF-8 names are counted as bytes. Firmware behavior
for non-ASCII names was outside the live comparison.
[Native length and name rules](java-obex-export.md#s0c-declared-lengths-storage-checks-and-filenames).

The prototype is a host bridge to original native APIs.
It uses the existing writer at `0x03B2E80C`, close at `0x03B2DD5C`,
native idle queries at `0x03B35174`, an exact read through EOF, and a
second drain. The host chooses the suffix from the selected filename or
from the explicit document name. The bridge skips the provider session,
IrDA, the provider's suffix/Type table and declared-Length check, its
close selector, and the Inbox create/move. The host enforces the document
ceiling separately. It supplies category 30 without a Java completion
request. Failed or interrupted writes can leave a partial file under the
bridge's existing storage contract.

### Cost and committed comparison

The [offline estimator](../../../scripts/ot756_campaign/storage_cost.py)
uses the same settled CTL.MID layout for both paths. The direct scenario
uses two parent rewrites, three target-table rewrites and four in-place
halfword updates from the native JPEG create/close shape. It carries the
existing repeated-fragment payload assumption. The provider forecast
includes Inbox staging and destination metadata. Both forecasts exclude
reclamation.

| XHTML body | Direct scenario | Provider forecast | Direct observed outside collection | Provider observed outside collection | Collection operations on each route |
| --- | ---: | ---: | ---: | ---: | ---: |
| 305 bytes | 2,477 | 8,891–10,745 | 1,329 | 3,543 (C2) | 0 |
| 108,981 bytes | 112,783 | 119,197–121,051 | 62,359 (H3) | 64,573 (C7) | 55,552 |

**Confirmed in L3.** The bridge completed the 305-byte comparison
on a disposable copy of the same settled CTL.MID checkpoint. It accepted
and verified all 305 bytes through EOF. Both drains returned idle. A
separate reopen of its NOR backing found `/UD/HTML/FX.XHTML`, ID
`0x80000677`, with the same size, path, ID class and SHA-256 as the durable
C2 file. The six monitored provider and Java call counts were zero.
The run used 1,329 NOR operations in 167.568 s, 2,214 fewer operations
than C2.

**Confirmed in L3.** The two 76-byte file rows differ at offsets 27 and
39–44, counted from zero. Both terminate the filename at byte 38.

| File-row bytes | Direct | Named PUT | Classification and native writer |
| --- | --- | --- | --- |
| 4–7 | `22 98 BA 0C` | `22 98 BA 0C` | Packed clock. `0x03B2D9CE–0x03B2DA40` packs the native clock into row +4. The clock contributes zero differences. |
| 8–11 | `77 06 00 80` | `77 06 00 80` | File ID `0x80000677`. `0x03B735B8` allocates it, `0x03B2DA58` sets row +8. The ID contributes zero differences. |
| 27 | `00` | `E0` | High byte of the little-endian flags at +26. Named open supplies `0xE000` at `0x02EF51BE–0x02EF51E0`. The direct bridge supplies no flag argument. The creator merges the mask/value at `0x03C43886` and sends four bytes through `0x03C438A6 → 0x03B31E04 → 0x03B72B18`. The writer addresses row +26 at `0x03B72C82`. The move updates category bits while retaining the high Inbox flags. |
| 39, 40, 41, 42, 43, 44 | `00 4A 50 47 00 52` | `37 2E 77 70 6F 00` | Filename-field tail past NUL. Create copies the name at `0x03B2D9C8` and move at `0x03B309AA` via `0x03B73668`. Both use the NUL-terminated copy at `0x03B6188C`, which leaves later destination bytes as they were. The directory inserter copies all 76 bytes at `0x03B7514E`. |

**Inferred.** Scratch reuse explains the differing tail. The starting
snapshot already contains a `JPG`-like tail and a separate move buffer
with a `.wpo`-like tail. Neither tail is part of the visible filename,
the body, the clock or the ID. **Unknown.** A passive watch of the row
scratch before and after create, move and queue insertion would attribute
each incidental byte to its earlier writer. The two comparison records
are in the retained direct and C2 receipts.

**Inferred.** Avoiding Inbox staging and the subsequent move is the
simplest explanation for the lower direct cost. The older fragment model
overestimated the measured work outside collection on both routes.
A per-request trace would be needed to assign all 2,214 operations to
individual storage jobs.

### Hello.jar cold NOR comparison

**Confirmed in L3.** The headless bridge wrote the 644-byte Hello World
JAR as `/UD/HTML/Hello.XHTML`. Native EOF verification and byte-for-byte
readback from reopened NOR both matched the source. Both native drains
reached idle. The monitor recorded zero provider and Java calls and zero
collection starts. H1 used the same 644-byte archive and an independent
copy of the settled CTL.MID checkpoint. Both allocated file ID
`0x80000677`.

| L3 route and source | Cold file | Bytes | NOR operations | In collection | Outside collection |
| --- | --- | ---: | ---: | ---: | ---: |
| Direct, Hello.jar | `/UD/HTML/Hello.XHTML` | 644 | 1,498 | 0 | 1,498 |
| Named PUT H1, Hello.jar | `/UD/HTML/Hello.XHTML` | 644 | 3,712 | 0 | 3,712 |

The direct Hello.jar run took 265.911 s. Both cold files match the source
SHA-256 `4b5377b46e1cfd0638dbf758cc972bf8108efb4f8fa7695aa51a38cf6f299678`.
[Same-payload named PUT](java-obex-export.md#l3-hello-controls).

The Hello run receipt is `PHASE7_HELLO_HTML_L3/results.json`, SHA-256
`3e07868fe40511b6f0b6ec09ba7849865989eb5548f2680f6240fbda6687a819`.

### GulosTale cold NOR comparison

**Confirmed in L3.** The user ran H3 at `d2d30c0b` from the same
finished CTL.MID checkpoint used by C7. Both routes stored all 108,981
bytes at `/UD/HTML/FX.XHTML`, with file ID `0x80000677` and SHA-256
`b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`.
H3 verified through native EOF, finished both drains, and ended with
queue 0 and reclaim state 5. The six monitored provider and Java
visits were zero. Independent offline reopening matched both cold
files to the original firmware archive. The committed 76-byte records
differ only at offset 27 and offsets 39–44, the same fields as the
305-byte comparison.

| L3 route | Total NOR operations | In collection | Outside collection | Recorded wall s |
| --- | ---: | ---: | ---: | ---: |
| C7 named PUT | 120,125 | 55,552 | 64,573 | 5,551.558 |
| H3 direct bridge | 117,911 | 55,552 | 62,359 | 4,854.795 |

Each route completed collection passes of 27,040 and 28,512 operations.
H3's passes began at 28,014 and 89,246 completed operations, 53 operations
earlier than C7 in each case. H3 used 2,214 fewer operations outside
collection, the same difference measured in the 305-byte and 644-byte
pairs. It finished 359 operations above the 62,000 estimate, with two
passes within the forecast of one or two. Wall times describe separate
runs. Use the NOR counts for the comparison.

**Unknown.** The measured difference applies to this starting volume.
Additional starting layouts would establish how the saving and collection
vary with storage history. Direct-row Openwave lookup and cold output for
WML, WMLC and WMLSC require separate observations.
[H3 receipts and commands](task-h-ledger.md#run-the-full-gulostale-comparison) and
[C7 receipt scope](java-obex-export.md#why-the-ledger-reports-mismatch).

### Settings and reproduction

The experimental bridge is enabled by default. Select **All files** in
**Interfacing → Send file to phone…** to choose one of the four document
suffixes. The current session can disable it in **Emulation → Experimental →
HTML document import**. Ogygia Dashboard stores the launch override under
**Launch settings → HTML import (experimental)**. The standalone CLI
override is `--no-experimental-document-import`.
[File transfer instructions](file-transfer.md#experimental-html-documents).

The [headless comparison](../../../scripts/audit_ot756_document_import.py)
uses the external firmware path in `OT756_FIRMWARE`. Set `PYTHONPATH=src`
from the repository root. Use `--plan` to check inputs offline or `--run`
with a new output directory to write to a disposable copy.

```text
python scripts/audit_ot756_document_import.py MIDI_L3/finished.ppst C2/finished.ppst DIRECT_OUT --plan
python scripts/audit_ot756_document_import.py MIDI_L3/finished.ppst C2/finished.ppst DIRECT_OUT --run
python scripts/audit_ot756_document_import.py MIDI_L3/finished.ppst C2/finished.ppst HELLO_OUT --source Hello.jar --c7-receipt C7/results.json --c7-backing C7/resume-1.nv --run
```

Use the experimental host bridge for host-selected XHTML archive
preservation. It provides exclusive native creation and byte-exact cold
readback with fewer measured NOR operations in all three same-input
pairs. Use named PUT to exercise the stock provider's typing, staging,
move and duplicate preflight. The explicit native copy route handles
guest-resident source bytes.
[Preservation findings](jar-guest-save-findings.md).

## Validation scope

For the static pass, set `OT756_FIRMWARE` to the external image and
put this checkout's `src` on `PYTHONPATH`. The read-only
`inspect_ot756_receive_tables.py` decodes the 74 OBEX rows, the stock
provider directory templates, both native suffix selectors, the 31
Save Items rows, and the internal URI targets. Its optional
`--backing` arguments compare retained directory records offline.
`inspect_ot756_openwave_routes.py` enumerates ROM reference candidates.

The earlier browser probes took the `native-wap-enter-address-211/progress-0005.ppst`
checkpoint, its sibling `.json` profile, and a disposable output directory.
`trace_ot756_typed_response.py` also takes a case, `--seconds` and `--interval`.
Repeat a capped invocation with the same case and output directory and add
`--resume` to use its saved call position.

The tests used TH42V-3EALRU1 with Openwave 6.2.2.6.i.1.110. The firmware
and the initialized browser snapshot match the hashes in the
[Openwave file-access validation](openwave-file-access.md#validation).
Stock save traces are in `stock-jar-save-check/` and
`stock-jar-save-setup/`. The first direct guest save trace is in
`openwave-jar-guest-save/`. The same-instance control trace is in
`openwave-jar-guest-save-small-control/`. The complete factory receipt
is in `openwave-jar-guest-save-settled-home/factory-rom/results.json`.
That run used the settled Home snapshot with SHA-256
`aa3da444f0086af01dcae55d4e95fbe8075a0850cabf73f8d5294122a3440f83`.
The suffix, navigation and real BIN lookup results are under
`openwave-jar-alternate-suffix/`, `wmlscript-jar-go-bin-alias/` and
`openwave-guest-bin-lookup/`.
The custom-name and collision receipt is
`openwave-jar-custom-name/small-control/results.json`, SHA-256
`3919bac27d1ed7e51cd073691faa219ac2690a3960fc74ab4edc2c808555ab71`.
These paths are under the ignored audit directory.
Guest menu visibility and physical handset operation remain untested.
