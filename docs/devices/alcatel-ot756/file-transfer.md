# Send files to the OT-756

From Home, use **Select** to open the phone’s 12-entry main menu. Press any
D-pad direction there, then use **Interfacing → Send file to phone…** and
select a file. This gives the native file service a better chance to reach a
safe task boundary. Use **Hide** if you need to see the phone menu while the
transfer panel is open. Leave the phone running until the saved-file notice
appears. Images go to
the native Media Album; sound files go to the native melody folder. Java JARs
are handed to the original JBlend installer after storage verification. Leave
and reopen an album that was already open when the file was sent.

The transfer window shows **Queue**, **Send**, **Storage**, **Verify**,
**Commit** and, for JARs, **Install**. **Queue** shows the number of pending native storage
jobs. Sending starts at a safe task boundary after the queue reaches zero.
Byte bars use actual native write/read results. **Storage** shows whether the
phone is saving queued changes or reclaiming flash space, with a percentage
estimated from completed NOR operations and a budget of two operations per
selected file byte. A tilde marks the estimate. Both the open panel and compact
view also show completed storage commits beside the percentage. The count
updates in steps of 64; a trailing `+` marks that lower bound.
Observing reclaim sets a floor of 50%,
which stays below 100% until native storage confirms completion. Record
updates can exceed the estimate's budget. **Commit** follows byte verification
and shows the final drain. **Install** covers the Java request and the check
that the accepted app was saved. The window shows that the phone is opening
the file until the native creator
returns. If the creator has to wait for earlier storage work, both the open
and compact views show completed flash commits. The count updates in steps of 64 and includes work
already queued by the phone. **Hide** leaves the transfer running and the
compact view reopens the panel. The red **Cancel** button drops a queued
request or stops an active send before the final write is issued. It dims
when cancellation is unavailable. The emulator waits for a safe
native return, closes any open file and drains storage. A partial file can
remain. Once the final write has been issued, final storage, verification and
any Java installer handoff run to completion. Native phone controls remain
available for installation questions. Rejection shows the failed operation or
original installer reason and leaves the emulator open.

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

**Confirmed in the stock L3 provider callbacks.** OBEX named PUT preserved
the archive byte-for-byte as XHTML, WML, WMLC and WMLSC under `/UD/HTML`
and as JPA under `/UD/PHO/CAM`. The firmware derives type and canonical
suffix from the incoming name and maps the selected native directory to
the destination. It keeps the sanitized sender stem. The stored bytes
matched after reopening NOR, with zero monitored installer visits.
Physical IrDA transport remains unverified.
[OBEX receive evidence](java-obex-export.md#task-d-ledger-interpretation).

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

### Experimental HTML documents

In **Interfacing → Send file to phone…**, choose **HTML documents (beta)**
to filter for XHTML, WML, WMLC and WMLSC. The default **Phone files**
filter includes them too. The host transfer bridge uses the
original typed creator to store its bytes under `/UD/HTML`. The 262,144-byte
limit, native basename sanitization, exclusive create, two storage drains,
and native EOF verification apply. Selecting a JAR with its `.jar` suffix
still uses the JBlend import described below. The normal chooser passes the
selected path to the bridge. An explicit document name is available to
the transfer API used by the headless audit. The L3 XHTML validation
preserved all 108,981 bytes of the GulosTale archive after cold NOR reopen.
[GulosTale comparison](openwave-jar-guest-save.md#gulostale-cold-nor-comparison).

Standalone launches can omit these formats by passing
`--no-experimental-document-import`.
[Phase 7 typed direct create](openwave-jar-guest-save.md#phase-7-typed-direct-create).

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
GUI runs. A natural GUI receive after a D-pad press is also eligible.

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
cached handle needs the filesystem mutex. The queued request and each native
call allow 131,072 opportunities without progress. Changes in the native
queue length renew that allowance. Flash completions also renew it during
queued writes or reclaim, and during the creator’s verified mutex wait.
The overall call and storage drain limits still bound the operation at
1,048,576 opportunities. The queue and reclaim observations use bounded RAM
reads between work slices.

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
Queued requests can be cancelled before borrowing. Cancellation while opening
or writing waits for the original return, then closes the native handle and
drains its pending storage work. A native trap or incomplete call requires
reset. A failed write can leave a partial native file and is reported as failure.

The stack guard recognizes the continuously observed original outer IRQ
epilogue `0254 → 0258 → 025C → 0260 → 0264`. Its depth store publishes zero
before its final task-SP restoration. Only that exact instruction sequence,
registers, original code and intact owned root frame permit the transient IRQ
workspace stack. Other stack escapes remain diagnostic.

Complete JPEG save states retain immutable external source bytes and decode
them again on restoration. Catalog-only JPEG identities cannot contain external
sources. Active native JPEG continuations and active file imports refuse saving.

## Validation evidence

The complete device suite covers transfer-menu delivery, native call ownership,
interruption and save refusal, and supported JPEG input and archive layouts.
Controlled return fixtures and native firmware runs establish different parts
of that contract. [Firmware regression](validation.md) · [Transfer tests](../../../tests/test_ot756_file_push_session.py)

<a id="native-menu-import-4-november-2026"></a>

### Native menu import

The shared File action and chooser handoff complete a native import on an
initialized Home guest with the test SIM. A generated 96 × 80 baseline JPEG
contains 3,282 bytes and has SHA-256
`8dee4a0ce45daa97aa3e854d50343feda48f2dcb4252c011be163d3e8ff1cddb`.
The run uses `counter32768`, `instruction-budget`, 2,000 instructions and
four raw ticks per epoch. The initial storage queue is empty.

The native creator, seven writes and first close complete, followed by native
sleep and storage drain, reopen/read/EOF/close, then a second drain. The row
for file ID `0x80000677` survives exact 3,282-byte readback. 11,358 native NOR
operations complete and the interrupted CPU is restored. The committed NVRAM
container SHA-256 is
`823d1fc3764661d03eff080b3145e41143ddbeed73e908312f2d74c1c2ff5f93`.

#### Why this JPEG takes 11,358 NOR operations

A headless replay from the same Home archive recorded every completed NOR
operation with stock program and erase timing. The first drain ran 11 native
jobs on worker `0x1DFC` after the file close. The guest queue's request at
`0x03B6F108` gives the logical record, offset, operation byte and input length.
The committed directory index identifies the logical records as follows.

| Logical record | Native jobs | Copy existing bytes | Write queued bytes | Bookkeeping | Total programs |
| --- | ---: | ---: | ---: | ---: | ---: |
| 679 — parent directory index | 2 | 1,745 | 47 | 66 | 1,858 |
| 727 — Pictures file table, `/UD/PHO/IMA` | 5 | 2,896 | 804 | 99 | 3,799 |
| 728 — photo links, `/UD/PHO/LINK` | 2 | 1,810 | 1,102 | 84 | 2,996 |
| 1042 — `TestPhoto.JPG` payload record | 2 | 1,024 | 1,641 | 40 | 2,705 |
| **Total** | **11** | **7,475** | **3,594** | **289** | **11,358** |

All counts are halfword programs. The first three records account for 8,653
programs. The payload record's two jobs supply 2,048 and 1,234 bytes, and
the second job copies the first 2,048 bytes again. Updating part of an
existing record allocates replacement fragments, copies the surviving bytes,
programs the new bytes, then writes the extent-list entries and record markers.
Of the 929 programs in the 92-byte directory-index job, 46 write its input, 850 copy
1,700 old bytes, and 33 handle bookkeeping. A four-byte Pictures-table update
takes 1,051 programs. Original `0x03B6E7B4`, `0x03B6E7FA` and
`0x03B6E866` call `0x03B6B13C` for the retained ranges. That veneer reaches
the copied helper at `0x000139D8`, which takes destination, source and byte
count in `R0–R2`. The JPEG's second job reaches the same helper from
`0x03B6C88E`. The trace checks all 14,950 copied bytes against the live
source ranges as it replays the committed writes in order.

Physical sector 0 receives 11,349 programs and sector 27 receives nine.
The garbage collector stays in its idle state 5 and the replay records zero
erases. This amplification comes from native record updates. A separate
Actraiser run illustrates the original sector collector and its different
write pattern. [Native compaction evidence](jar-transfer-evidence.md#finite-native-compaction-during-the-import-drain)

Applying the recorded program values to the archive's original committed
array reconstructs the final durable array exactly. Of the 11,358 programs,
149 write a halfword that already contains the same value. The completed
image contains the original JPEG in two fragments of 2,048 and 1,248
allocated bytes. Native readback and independent inspection of the durable
image both recover the exact 3,282-byte input. The two full runs match all
11,358 ordered writes, 66,212 raw ticks, the final guest state and all 51
archive blobs, and the durable storage file byte for byte.
The baseline took 572 s and the detailed optimized replay took 627 s.
They ran alongside other work, and the detailed replay includes extra
native copy observers.
[Host-side NOR validation cost](nor-busy-poll-yield.md#live-storage-proof-cost)

Both JPEG replays are L3 and start with an empty native queue. Named OBEX
PUT stages in Inbox and can then update another folder and Album links.
The cold re-enable checkpoint already has pending work and later enters
reclaim state 3 while End-of-Body is still running. The MIDI control
completed 50,162 operations with shortened NOR timing in L2 and the
same count with stock timing in L3. A second stock receive
from the finished state repeated collection. The JPEG trace attributes
its 11,358 programs to one import and shows amplification during
individual metadata updates.
[Named PUT folder costs and controls](speed-ledger.md#d3-pre-refit-halfword-program-estimates).

**Confirmed.** The two completed stock MIDI receives matched at native
EOF and in reopened NOR. A separate CTL3.MID replay found the exact file
through the original reader after provider return while the ten post-move
jobs were queued and the final pathname was still absent in committed
NOR. That observation establishes cached file visibility. The later
full L3 archive campaign establishes native EOF at idle and independent
cold NOR byte equality for the four HTML suffixes and JPA in Camera.
The 108,981-byte XHTML case completed after two collections. Rejected
MIDI, GIF, AMR and JAR cases had no remaining Inbox or destination
entry. The review covers native provider callbacks. Physical optical
transport and read behavior during active collection remain open.
[Named PUT controls and ledger](java-obex-export.md#task-d-ledger-interpretation).

<a id="storage-contention-before-the-first-byte-19-november-2026"></a>
<a id="idle-wake-and-storage-progress-18-november-2026"></a>

### Idle GUI and storage contention

The idle-editor JPEG replay wakes the blocked GUI with an actual native
one-shot timer. The worker returns and restores the CPU before the GUI
receives its timer packet and enters the native file creator. This replay
demonstrates wake and admission. The complete Home import above establishes
readback and durability.

While a JAR creator is blocked in the native queue, the panel can show no
accepted bytes while the flash worker progresses. The observed call chain
`0x03C43648 → 0x03C41120 → 0x03B2DD5C` waits on lock `0x0316084C`, with the
waiter linked through `0x03160850`. The two compared runs preserve identical
guest NVRAM and complete 2,761 flash operations after entering the creator.
A separate queue-empty Home run reaches the first 512-byte native write.
Those JAR runs verify the storage wait and early write, with installation
covered by [native JBlend evidence](jar-transfer-evidence.md).

The compact sector-record cache preserves readable and byte-identical
persistent output. In an alternating four-leg host-only comparison, 150
commits to the same roughly 887 kB image take 3.88 seconds before and
2.62 seconds after. The native runs provide no isolated host-speed claim.

<a id="native-viewer-and-earlier-checkpoints"></a>

### Native viewer

An independent warm guest opens the same JPEG bytes with original handset
contacts and decodes all 80 rows in viewer 296. The 96 × 80 native crop
contains 5,420 distinct colors with mean RGB error of about 1.085/255
against the decoded input, consistent with RGB565 conversion.

### Independent cold restart

The exact committed NVRAM from the native menu import starts a new guest
at ARM PC 0, CPSR `0xD3` and Q0. It uses the local test SIM and `counter32768`
with the explicit 16,000-instruction and 32-raw-tick epoch allowance.
Native Home returns through `0x03DF4350` after initializer `0x03D91C30`.
The later navigation starts from that same cold-origin Home state.

Original handset contacts select **Media Album → Images → Pictures**,
then `TestPhoto.JPG`, 3,282 bytes, ID `0x80000677`. The thumbnail and
full-resolution decode consume the original payload, and full-resolution
viewer 296 completes all 80 rows. The native LCD shows the nonblank image,
filename and size. The final native PNG SHA-256 is
`1315001b0d30006fda3f49eee50cb9ef5d54921db88d091e046a72e07a26b162`.

The result is **PASS_COLD_NATIVE_FILE_VIEW** for this baseline JPEG and
epoch allowance. [Native NOR evidence](storage-evidence.md#suspended-erase-status-clearing--4-november-2026)
records the distinct suspended-erase behavior observed under the smaller
epoch. Other media formats and camera-capture saving have separate evidence.
