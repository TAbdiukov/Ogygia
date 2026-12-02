# OT-756 Openwave JAR saving in guest storage

On the tested firmware, normal Openwave navigation sends a local JAR to
the Java download handler, even with a `.BIN` suffix in the URL. The
stock Save As path rejects JAR content. A separate test used the original
resource loader and filesystem functions to save a factory JAR under a
custom `.BIN` filename in `/UD/INBOX`. Tests used disposable guest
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

The full GulosTale run used normal guest scheduling **after** the probe
started the operation. The probe called the native resource wrapper
and supplied the guest destination and loaded body to its transfer
adapter. The RTOS then ran the original filesystem work and storage
drains. This demonstrates an explicitly requested copy running under
the RTOS.

A stock guest trigger for that copy remains unverified. The two direct
callers of the resource wrapper found in the supplied decompilation,
`0x03EB0A64` and `0x03EF71BC`, use the returned body for browser
resource handling. Neither supplies a destination to the filesystem.
The direct GUI caller of the native media-copy routine uses the Album
paths described above. The normal JAR navigation and Save As routes
retain their separate results.

## Implication for an emulator save action

A separate save action can pair the existing resource read with an
explicit guest filename and the original filesystem calls. It can
keep the JAR's actual MIME and leave normal browser navigation
available for installation. Suppressing the Java navigation handler
alone would leave the Save As content check and destination handling
in place. Sending a copy through the Java media category would also
expose it to the completed-file notification. The independent
filesystem route gives the caller a separate filename and a native
readback for verification.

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
