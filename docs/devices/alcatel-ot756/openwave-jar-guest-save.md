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
| H4. Other producers | Unresolved | The completed move/receive and copy routines converge at `0x03C42D06`. Traced that link from the OBEX file provider and found a Java-type exit in its ordinary named PUT path. Other requested producers remain unverified. |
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

The post-validation branch at `0x03F4795E` calls `0x03F473C8`. It joins the
Java directory and the derived suite stem, checks for an existing destination,
and calls the resource move at `0x03EBBEC0`. Stem generation at `0x03F47104`
uses the Java naming interface `0x03E729A2 → 0x03CF0A1C → 0x03B00E1A`.
The last routine calls the same CRC helper `0x03B00DAE` used for suite identity.
`0x03B00D34` formats it as eight uppercase hexadecimal digits. This predicts
a suite-derived `.JAR` name under the Java directory through the typed
resource path. The exact filename and resulting file IDs require a successful
stock run past the prompt.

| Outcome | Checked path | Guest file afterwards |
| --- | --- | --- |
| Success | After staging and validation, `0x03EC70B8` makes the `internal:midpota/jad` continuation with callback `0x03F47A38`. Validation through `0x03F46C94` reaches the Java property-check interface at `0x03E7293C`. The Java continuation includes the suite resource move above. | Static code selects a suite-derived path. The final browser-installed filename, registry entry and temporary-resource removal were unobserved. |
| User cancel | `0x03F47A38` checks context status byte `+0x1C`. If nonzero it takes the stage handle at `+8` and calls resource deletion at `0x03F47A9A`, after closing or cancelling the outstanding transfer where applicable. | Conditional cleanup is present. The cancel key, status written by its page action and resulting directory contents were unobserved. |
| Verification failure | Archive/metadata parse failure at `0x03EC7040` reports status 6 at `0x03EC7044`. `0x03F47B68` also has validation exits with statuses 5, 7 and 8. At `0x03EC705E`, a failed validator goes to the context cleanup path at `0x03EC7062`. | Staging may already have run. The immediate context cleanup at `0x03F4708C` releases handles. The subsequent deletion and file state for each error were unobserved. |
| Descriptor mismatch | Property comparisons at `0x03F47B96` and `0x03F47BA8` can branch to status 5. This is relevant to the common JAD/JAR validation path. The standalone JAR entry initializes its context separately. | A separately staged file is possible before this branch. No mismatch fixture or terminal listing established whether it remains. |
| Storage full | At `0x03F475BE` the preflight compares the body length against free space and returns 1 when the length exceeds it. `0x03EC7000` then reports status and cleans up without reaching the new stage call. A later writer error takes the status-6 branch at `0x03F477B8`. | Preflight creates no new file. Retention of a pre-existing stage or partial file after a later write failure is unverified. |
| Already installed | Java suite checking is called at `0x03F47C00`. The browser has old-version presentation strings, and native installation has an identity-based replacement branch. The browser trace did not reach the suite check. | The prior installed record and the temporary file must be checked separately. No browser reinstall outcome or surviving new filename was verified. [Native replacement evidence](jar-transfer-evidence.md#native-registration-completion-and-replacement) |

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
  The remaining non-Java mappings are listed below. Individual writes and
  later validation for those media were outside the session.
  [Typed controls](openwave-file-access.md#viewing-and-saving-loaded-content)
- **Completed media receive.** `0x03C43D84` and `0x03C44274` can notify the
  Java callback for category 28. The completed move/receive scan yielded ten
  direct call sites and a literal pointer at raw offset `0x701738`. In the
  OBEX bank that pointer belongs to the veneer at `0x02F0172C`, called from
  the provider's receive completion at `0x02EF56B4`. The provider table at
  `0x02F03BA8` binds its named request and completion entries at `+0x34`
  and `+0x50`. In the inspected named PUT path, the type lookup
  `0x02EF4B40` precedes explicit JAD/JAR checks at `0x02EF4E48` and
  `0x02EF4E4C`. Those branches leave before the common file setup at
  `0x02EF4E60`. The 71-entry configuration omits both Java types. No runtime
  OBEX PUT, Java destination, or receive payload validation was verified.
  [OBEX provider evidence](java-obex-export.md#file-type-check)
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
  proving a call context beyond the direct ROM list. The bridge from the copied
  caller to that veneer still needs reconstruction.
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

## Validation scope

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
