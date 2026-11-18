# Send files to the OT-756

Use **Interfacing → Send file to phone…** after the phone reaches Home. Select a file
and leave the phone running until the saved-file notice appears. Images go to
the native Media Album; sound files go to the native melody folder. Java JARs
are handed to the original JBlend installer after storage verification. Leave
and reopen an album that was already open when the file was sent.

The transfer window shows accepted bytes, storage processing, byte verification
and Java installation. Byte bars use actual native write/read results. The
window shows that the phone is opening the file until the native creator
returns. If the creator has to wait for earlier storage work, both the open
and compact views show completed flash commits, just as they do during the
final storage drains. The count updates in steps of 64 and includes work
already queued by the phone. **Hide** leaves the transfer running and the
compact view reopens the panel. Native phone controls remain available for installation
questions. Rejection shows the failed operation or original installer reason
and leaves the emulator open. A rejected or interrupted write may leave a
partial file; it is never reported as saved.

The importer uses the original firmware's media creator, filesystem writer,
close, open and reader. It creates the real file and any required media library
link. The saved notice requires successful native close, a drained native storage
queue and byte-for-byte native readback through EOF, followed by a second queue
drain. It does not overwrite an existing name. Normal **Phone →
Reset** and later launches retain the file in the same phone storage. Use an
explicit `--nvram` path if changing capture/output directories.

This is a host bridge to native APIs. It does not emulate optical IrDA, MMS or
a physical cable protocol. The existing native filesystem, RTOS worker,
interrupts and NOR programming still execute. File data is not inserted by
editing a directory table, a save state or a rendered screen.

## Accepted files

- JPG/JPEG, GIF, BMP and PNG are assigned native image media types.
- MID/MIDI, WAV, AMR and MP3 are assigned native sound media types. Import does
  not expand the [sound engine's playback support](sound.md).
- JAR files are staged in `/UD/JAVA` with native category28/media36, then sent
  once to the original Java completed-file callback. The original installer
  reads the JAR's own manifest; a separate JAD is unnecessary for this route.
- File contents must be nonempty and smaller than 1 MiB. The name before the
  extension must have 1–36 ASCII letters, digits, spaces, `_` or `-`. Native
  extensions are uppercase; `.jpeg` becomes `.JPG` and `.midi` becomes `.MID`.
  The payload remains unchanged.
- Writable persistent storage is required. An existing filename is rejected by
  the firmware's exclusive creator. Use a different source filename to keep
  both versions.

JPEG selection is checked before modifying phone storage. The missing JPEG ROM
imports support bounded sequential baseline 8-bit grayscale/RGB images with one
scan, at most 1,048,576 pixels and dimensions at most 4,096. Progressive, CMYK,
multiscan and malformed JPEGs are rejected. Pillow supplies decoded RGB rows;
the original firmware supplies file bytes, native memory-manager callbacks,
row buffers, scaling requests, image composition and LCD writes. The established
blank-camera JPEG path retains its original receipts and padding.

Other file extensions and arbitrary directories are unavailable. Each format's
native viewing/playback behavior has its own limits; selecting a recognized
extension is not evidence that every file of that type can be interpreted.

## Java applications and JBlend

Choose a compatible MIDlet JAR through **Interfacing → Send file to phone…**.
Keep the phone running through storage verification. The host then reports
that installation was requested. Follow any original phone installation
questions. A passive observer follows that one original request through the
native installer and reports its acceptance, rejection or an unverified result.
On acceptance, a fresh native lookup/read/EOF/close and two storage drains
confirm the same file ID and original selected bytes after installation.
Only then does the window say **Installed on the phone**. Open the phone's
JBlend catalogue's **All** view to select the title. Native Games and
Applications views apply separate category filters; a newly imported JAR can
be present in All while absent from both filtered views. Actraiser's native
default is category1; the two built-in games have category3. The host preserves
that native classification. Installation does not establish that every game's
runtime behavior is supported.

Before storage changes, bounded ZIP/CRC and manifest checks require application
name, vendor, version, CLDC/MIDP metadata and an included MIDlet entry class.
No archive member is extracted on the host. The selected JAR bytes remain
unchanged. Manifest text and URLs are package data, not host instructions or
requests to fetch anything. Standalone JAD selection is unavailable.

The native installer owns parsing, permission checks, application IDs, registry
records, catalogue order and VM execution. It can recognize an existing suite
by its name/vendor identity and perform its original update/replacement route;
changing the host filename does not make it a different application. Native
confirmation and error handling remain in charge of that route. JAR transfer
does not provide cellular service or high-score network access, and it does
not expand the existing sound engine's format support.

See [native Java protocol and executable evidence](jar-transfer-evidence.md)
for the completed-file message, readiness/code guards and recorded installation,
launch and persistence scope. Original JBlend executes the game; no host JVM
or replacement game renderer is used.

## Native ownership and interruption

The service waits for a verified GUI-task receive at Thumb `0001B930`, with the
original task, stack, frame, receive output and zero native interrupt nesting.
It requires the original main GUI poll return `03DF5CBB`, wrapper return
`03E3D6A3`, selected GUI channel and intact outer return frame. When the GUI is
asleep in its original indefinite receive, the importer can request one native
one-shot timer from another task's verified completed receive. It uses the
same original timer producer and blocked-task proof as [direct typing](direct-typing.md#idle-gui-availability-and-native-timer-assisted-wake).
The producer must return and its CPU and workspace must be restored before the
GUI runs. A natural GUI receive is also eligible. A key press is unnecessary.

For the file calls on the GUI task, it reserves 1,024 bytes for bounded
argument/input/output buffers and up to 4,096 bytes for
native calls below that workspace. It calls original `03C43648`, streams at most
512 bytes per `03B2E80C` call, closes with `03B2DD5C`, then reopens through
`03B2DCC8` and checks `03B2E53E` reads including EOF. The firmware owns file IDs,
handles, allocation, timestamps, album links and NOR commits.

Close accepts asynchronous storage jobs. Before reopening, and again after
closing the verifier, the service calls original `03B35174` until its native
GC/queue status is zero. Between busy replies it executes original
`03B7C0E8(100)`, following the firmware's own storage/shutdown wait convention.
The guest schedules its worker, timer and flash operations. An empty native
queue must also have no unfinished flash command. A finite aggregate work limit
covers both waits; a new poll cannot reset that limit. A cached read alone never
establishes durable completion.

The creator can wait before opening the destination if closing the previous
cached handle needs the filesystem mutex. A witnessed wait in that original
creator frame, with fresh durable NOR completions, gives the creator up to
32,768 more opportunities from its last observed storage progress. The same
call retains an absolute limit of 262,144 opportunities from entry. The
normal limit applies to all other native call phases.

The queued jobs own their inputs: original `03B71CD8` allocates a bounded native
record and copies its complete header and payload before publication. Its
receive at `00014C6C` peeks the head without removing it. Worker `03B6EFBC`
returns from the original writer before acknowledging through `03B71F14`;
only that acknowledgement decrements the outstanding count, under the same
mutex used by the status query. Thus the last in-flight write remains counted
until complete. These original receive/worker/acknowledgement paths are pinned
alongside the public APIs. The native initialization event40 is not replayed.

Typing and native AT calls cannot borrow the task while the transfer owns it.
After real native return, the service verifies the retained receive frame and
output and restores its argument workspace and complete CPU banks/CP15 state.
No save state may capture a partially borrowed CPU or open transfer handle.
Queued requests may be cancelled before borrowing. A native trap or incomplete
call requires reset; no guessed return completes it. A failed write can leave
a partial native file and is reported as failure, never as saved.

The stack guard recognizes the continuously observed original outer IRQ
epilogue `0254 → 0258 → 025C → 0260 → 0264`. Its depth store publishes zero
before its final task-SP restoration. Only that exact instruction sequence,
registers, original code and intact owned root frame permit the transient IRQ
workspace stack. Other stack escapes remain diagnostic.

Complete JPEG save states retain immutable external source bytes and decode
them again on restoration. Catalog-only JPEG identities cannot contain external
sources. Active native JPEG continuations and active file imports refuse saving.

## Validation evidence

External image SHA-256:
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

Focused tests cover menu dispatch, input/name/size rejection, exact creator
arguments, streaming and short writes, native readback/EOF, full CPU/workspace
restoration, retained-frame/code guards, interrupt-return provenance, mutually
exclusive borrowers, save refusal and reset ownership. Separate JPEG tests
exercise actual native source-refill callbacks, nonzero rows, cleanup and
external-source archive compatibility. Their declared host-return fixtures are
separate from executable file-import and cold-reboot evidence.

### Storage contention before the first byte, 19 November 2026

A headless replay of the reported local slot uses the original 2,000
instructions/four ticks profile and the selected external 64,985-byte
`SCell.jar`. It starts at Q56254 with 43 native storage jobs. On both
versions, the timer wake reaches the GUI at Q56784 and enters the original
file creator, with 50 jobs and storage reclamation state 3.

The captured creator frame joins `03C43648 → 03C41120 → 03B2DD5C`. The
cache close calls the original lock wait for `0316084C`. The blocked task is
linked through `03160850` to the waiter node on the owned stack. The NOR
worker runs while this task is suspended. The old panel says it is accepting
file data while the accepted count stays at zero. The new panel shows the
storage wait and its completed flash operations with the same accepted count.

At Q59654 both runs have completed 26,997 NOR operations, including 2,761
since entering the creator. Both have identical persistent NVRAM bytes,
SHA-256 `2afec15f4dd39ab0e20260d94163ecf4ec5a003d2539eee92e6ee081b4c75884`.
The candidate remains live beyond a reduced 256-opportunity test watchdog.
This bounded replay ends during creation and does not establish installation.
The default watchdog was not exhausted in the control.

A separate replay of the same JAR from the queue-empty Home archive at
Q124062 observes the native creator return and the first native write accept
512 bytes at Q124131. The check stops there. Byte verification and Java
installation require their own native completion evidence.

NOR writes reuse the exact compact JSON record for each unchanged immutable
sector. Each native completion still waits for its fsync and atomic replace
before the emulator publishes the new sector. In an alternating four-leg
host comparison, 150 commits to the same approximately 887 kB image take on
average 3.88 s before and 2.62 s after, with byte-identical readable output.
This is a persistence measurement. The native replay runs also finish their
identical 3,400-opportunity sample in 177.0 s and 132.4 s, respectively, with
other workloads running. Reports are under `transfer-stall-20261119/` in
the device artefacts.

### Idle wake and storage progress, 18 November 2026

Both idle runs restore the same original-firmware idle number editor archive
`native-editor-api-171-input/progress-0001.ppst` at Q152178. Its SHA-256 is
`1462059a94611891cf67e9bc80185f311f7dad5b1feaaf005d1e41a93dc96b23`.
Each run uses separate writable NOR and selects the same generated 633-byte
JPEG through the headless transfer adapter, with no handset input. The old
adapter is still waiting after 600 opportunities. The updated adapter calls
the native timer producer at +52, observes its return and complete CPU
restoration at +53, then sees the actual GUI packet for timer ID
`071E` and starts file creation at +181. It is still in creation at its
9,000-opportunity stop while the existing storage queue drops from 63 to 57,
so this archive establishes the wake and admission, with transfer completion
covered by the separate Home run.

The Home run uses the same archive, profile and 3,282-byte JPEG as the
4 November native menu import, with its own backing file and headless adapter.
The candidate completes 11,358 NOR operations, observes both native drains,
and verifies all 3,282 bytes and EOF at Q124099. It restores the full CPU and
produces the same NVRAM SHA-256 as the unmodified control at Q124062. The
two runs overlap other workloads, so they provide no host-speed comparison.
Reports are under `transfer-followup-20261118/` in the device artefacts.

The host panel uses only the NOR model's completed-operation counter. Tests
check both views, coarse updates, and the distinction between commits and
successful native readback. The drain allowance, native sleeps and durable
success checks retain their previous values.

### Native menu import, 4 November 2026

The actual shared File action, chooser-path handoff, window pump and session
executed the complete native import. SDL dummy video/audio supplied the host
test surface; no desktop, cursor, focus or operating-system key automation ran.
The selected input was a generated 96×80 baseline JPEG with a white border and
nonuniform colored gradient/checker pattern, 3,282 bytes, SHA-256:

`8dee4a0ce45daa97aa3e854d50343feda48f2dcb4252c011be163d3e8ff1cddb`.

The full source is the normally saved, fully initialized Home archive
`camera-draft-20261026/shared-home-widget-roundtrip-native-035/native033-final-Home-resaved.ppst`
(SHA-256 `bed0b2bb7b99e7bf5ea86928e6152c4b04266f315b1445f8f0a5bba63d4cd7f9`),
with `virtual-camera-menu-restored023-native-012-source-profile.json`,
`counter32768`, `instruction-budget`, quantum2,000 and four raw ticks per epoch.
The local test SIM is inserted. Source queue count is0, GC state5 and completed
NOR operations58,875. CPU, native queues and previous camera histories come
from this complete state; nothing is reconstructed from a RAM dump.

The creator, seven writes and first close finish in131 opportunities after
admission. The first drain observes13 busy replies and13 real Sleep100 returns,
then idle at Q124040. Native reopen/read/EOF/close and the second idle query finish
at Q124062. Result: file ID`80000677`, exact3,282-byte readback, restored full CPU,
12,424 native-call opportunities,328 IRQs and11,358 additional native NOR operations.
The complete menu run takes745.1 host seconds; this model remains slow.
Native filename and JPEG prefix are present in committed flash, at physical
image offsets32,190 and33,816 respectively.

The final NVRAM container SHA-256 is
`823d1fc3764661d03eff080b3145e41143ddbeed73e908312f2d74c1c2ff5f93`.
The post-import complete-state SHA-256 is
`ac830606e3d14c8f467b52721790156a68f3e272fe151e7490caaf0cf97b9d6a`.
Ignored receipts, report, state and backing storage are under
`artifacts/devices/alcatel-ot756/file-push-20261104/shared-menu-success-001/`.

### Native viewer and earlier checkpoints

A separate genuine saved continuation opens the same file bytes in native
Pictures/viewer296, using original handset contacts. Its file ID is`80000674`;
it is an earlier independent phone instance. All80 native JPEG rows consume the
exact payload SHA above. Native screen crop16,38,96,80 matches decoded input
with mean RGB error1.0848/255, consistent with the native RGB565 conversion.
The visible file has5,420 distinct screen colors. Captures and the complete
state are in `imported-native-view-002/04-target-viewer.{png,ppst}` and its
`progress.json`.

The initial early-Home archive still had70 queued startup storage jobs. Its
first import took12,718 creator opportunities and reached cached-only readback;
that receipt is explicitly not durable acceptance. A subsequent native wait
was cancelled in favor of the independent queue-empty Home above, preserving
all evidence. Its worker was alive and progressing, not deadlocked. Separate
binary inspection confirms queued jobs own their bytes; no missing event40
kick, task restart, cached-return shortcut or host NOR insertion was added.
The original first attempt's IRQ epilogue guard failure is retained alongside
the narrowly checked correction described above.

The focused combined run passes478 checks, with no skips, using external
`OT756_FIRMWARE`. Three additional original durability-path mutation guards
bring the file-transfer selection to78 passes; the five session tests pass after
adding receipts to host diagnostics. A final128-check JPEG selection passes
after correcting grayscale input-color metadata: actual native source-refill
callbacks supply both grayscale and RGB payloads, while output remains RGB and
every returned row matches the decoder. All these selections use the external
firmware and have no skips; overlapping counts are not added.
A release package built from a clean
committed base plus only this batch passes its runtime self-test. The freezer's
445 project module paths all resolve inside that isolated source tree, including
both new modules. The first build attempt lacked an explicitly selected compiler;
the successful build uses installed Zig0.14.1. An optional guard optimization was
reverted because its paired run never entered a native call and could not
establish a measured speedup. No performance improvement is claimed.

### Independent cold restart

The durable menu import's exact NVRAM container above starts a new machine at
ARM PC0, CPSR`D3`, Q0. No complete-state archive supplies CPU, RAM, tasks,
filesystem caches or request history to that constructor. The local test SIM
is selected. The explicit existing work allowance is16,000 instructions and
32 raw ticks per epoch, retaining `counter32768` and `instruction-budget`.
Its500 instructions/raw tick match the default ratio, but its epoch granularity
differs; this is not a measured speedup or physical timing claim.

Native Home initializer `03D91C30` executes at Q12741, and the Home/header28
checkpoint is saved at Q12842. The original matching caller return `03DF4350`
is subsequently observed at Q12845. The complete Home archive SHA-256 is
`a2c5540d26172bbf817e96eeb293cc2feb228e5aafabc12ad6c35b33a73b0f98`.
That archive accelerates only the later native navigation; its origin is the
independent NOR-only reboot. The source reboot and child navigation have
separate owned storage paths. The optional host verifier in the parent is
cancelled after this checkpoint in favor of the original phone viewer.

A separate default2,000/four-tick cold run stops at Q42225 on an unsupported
`50` during the original suspended-erase cleanup. The bounded endpoint repair
and original-instruction regression are documented in
[NOR evidence](storage-evidence.md#suspended-erase-status-clearing--4-november-2026).
The141-check flash/factory/execution selection passes with external firmware;
it does not establish a completed default-profile cold rerun. A further1,001-
opportunity saved continuation never reaches that command and is explicitly
inconclusive. No missing native event or queue completion is supplied.

The cold-origin phone follows original handset contacts through Home, Media
Album and Images. Its Pictures tab returns after native storage work at
Q30884. At Q30915 its original metadata lists `TestPhoto.JPG`,3,282 bytes,
file ID`80000677`, row28 of49. Actual Down press/release pairs select that row.
The original Select opens native viewer296. A thumbnail consumes the exact
payload at denominator4; a new full-resolution decode consumes the same
SHA-256 and advances all80 rows at Q33539–33547, denominator1.

At Q33818 the original LCD shows the nonblank image, filename and3K size.
Its96×80 crop at16,38 matches the original decoded JPEG with mean absolute
RGB error1.084809/255 and5,420 distinct screen colors. This is the same native
RGB565 rounding seen in the independent warm viewer, without a host screen
substitution. The final complete-state archive SHA-256 is
`c627d26a32f69c541400a76c1827b3e02206a2aa70411c50ff690f1a7ecdf1ef`.
The PNG SHA-256 is
`1315001b0d30006fda3f49eee50cb9ef5d54921db88d091e046a72e07a26b162`.
The final owned NVRAM SHA-256 is
`cea039c30a2acdcec78aba6446759e186f9c1634cd0eb3deed7ecbd391ee9dbc`.

Result: **PASS_COLD_NATIVE_FILE_VIEW**. The report, native LCD and complete
viewer state are under `file-push-20261104/cold-native-view-001/` as
`cold-native-view-report.json` and `07-cold-native-testphoto-viewer.{png,ppst}`.
Report SHA-256:
`baeab3346360d2346ecf9017e2dd764c37ea447b2dac1039d4b035cf30d88b31`.
Its2,669.5 host seconds include waiting for the source cold Home checkpoint;
this is not a standalone browsing-time or speedup measurement. No desktop,
cursor, focus or OS key automation runs. No guest CPU/RAM patch, reconstructed
history, direct file insertion, clock retiming or synthetic completion supplies
the result. The accepted durability/view case is this one baseline JPEG;
other media playback and camera-capture Save remain separate scopes.
