# Native JAR installation evidence

This note records the original firmware's file-to-JBlend installation path.
It establishes the protocol for an implementation; it does not by itself prove
that a newly supplied JAR was installed or played. Native catalogue, execution
and cold-storage observations must be recorded separately.

The inspected supported external image is16 MiB, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Its supplied C was inspected, never compiled. Addresses below are runtime
addresses; the corresponding upper-image offsets subtract `03000000`.
Decompiler return types and missing arguments were checked against the original
instructions where they affect the protocol.

## Storage category and descriptor policy

The existing native creator at `03C43648` accepts category **28**, which
`03C417DA` resolves to `/UD/JAVA`. Media **35** selects `.JAD`; media **36**
selects `.JAR`. Category **29** selects `/UD/JAVA/RMS`. Java files do not use
the picture/sound `/LINK` sidecar mechanism. The extension classifier
`03C422CA` recognizes both Java extensions.

A JAR without an external JAD has an explicit original installer branch.
`03B012AC` accepts message media36, binds the incoming file ID as source1,
sets the JAD size to zero, and parses the ZIP and its manifest through
`03B0102A`. This is not an invented descriptor or a bypass of native parsing.
The original boot cleanup at `03B025F2` removes incomplete records with a
nonzero JAD ID and zero JAR ID; it retains JAR-only records.

Staging the bytes alone is insufficient: the JBlend catalogue uses registered
application records, not every file in `/UD/JAVA`.

## Original completed-file producer

The natural notification entry is Thumb function **`03B025BC`**:

| Argument | Value for a local JAR |
| --- | --- |
| r0 | Native file ID from the completed transfer |
| r1 | Category28 |
| r2 | Media36 |

It allocates a native 24-byte message with `03CEEF5A(24,0)`, writes the file ID
at `+16`, category byte at `+20`, and media byte at `+21`, resolves native
module `5002` twice with `03CEEE96`, then calls `03CEEFB2` with those source
and destination channels, message `5318`, the allocated message, and priority0.
The message belongs to the native heap and send mechanism; it retains no
pointer to a host transfer scratch buffer.

On return, **r0 is the packed source/destination channel pair**, and **r1 is
`5318`**. `03CEEFB2` rewrites its saved register/header area and pops that area
on return. Zero is not its success convention. A nonzero native send error is
sent through the original diagnostic routine `03D4C388` before return.
Returning normally establishes that installation was requested; it does not
establish native installer completion or registry persistence.

This entry is an existing filesystem callback. Boot initialization at
`03B025F2` registers `03B025BD` through
`03C435F8(callback,28,34)`. The value34 is the callback media wildcard:
`03C42D06` matches the registered category and then accepts either34 or the
actual media. The callback table has five 8-byte entries at `033BA7F4`, with
function pointer at `+0`, category at `+4`, media filter at `+5`, and enabled
byte at `+6`.

The original completed move/receive and copy routines, `03C43D84` and
`03C44274`, call `03C42D06` after their filesystem operation and file-ID lookup.
The creator `03C43648` only issues the separate `03F1ED50` directory-change
notification, and the underlying close `03B2DD5C` does not call the Java
callback. Explicitly invoking `03B025BC` after a fully stored, drained and
verified JAR follows this completed-file convention without a duplicate
creator/close notification.

## Construction and dispatch guards

`03AFFF2C` returns the Java module object **G=`033BE1AC`**. Its initializer
`03AFFF32` constructs the installer at **G+324=`033BE2F0`**.

| Field | Constructed value |
| --- | --- |
| G+0 | `03B1BA0C`, global virtual table |
| G+576 byte | 0 when idle; installer refuses the active-VM value1 |
| Installer+0 | `03B1B9FC`, installer virtual table |
| Installer+4 | G+12 (`033BE1B8`) |
| Installer+8 | G+400 (`033BE33C`) |
| Installer+12 | G+16 (`033BE1BC`) |
| Installer+16 | G+248 (`033BE2A4`) |
| Installer+20 | G+556 (`033BE3D8`) |

The native module lookup table has a byte count at `033BBBD4` and eight-byte
entries starting at `033BBBD8`: module u32 at `+0`, channel u16 at `+4`.
The modern settled Home snapshot has a unique module5002 entry resolving to
channel90, the constructed pointers above, and idle byte0. Visiting Games is
not required to construct the receiver.

Original receiver `03CF09DC` accepts `5316..531B` and dispatches through the
global virtual table's relative entry at `+16`. This resolves to
`03B00162`; its `5318` case selects G+324 and the installer's relative entry
at `+4`, resolving to `03B01960`. That wrapper calls
`03B012AC(installer,message,NULL,NULL)`.

The installer core has a local frame of approximately `5D0` bytes and invokes
native parsing, permissions and storage work. Its normal task/message route
should execute this work; it should not be run as a large direct call on the
temporarily borrowed GUI receive stack.

The following exclusive code/data spans were checked in the original binary:

| Span start | Length | Purpose |
| --- | --- | --- |
| `03B025BC` | `36` | Completed-file producer |
| `03B028E8` | `08` | Producer literals: module5002, message5318 |
| `03CEEF5A` | `28` | Native message allocator |
| `03CEEE96` | `66` | Module-to-channel resolver |
| `03CEEFB2` | `4E` | Original message sender |
| `03CF09DC` | `36` | Java message family receiver |
| `03B00162` | `7C` | Global message dispatcher |
| `03B01960` | `0C` | Installer message wrapper |
| `03B012AC` | `6B4` | Installer core |
| `03B1B9FC` | `08` | Installer relative virtual table |
| `03B1BA0C` | `50` | Global relative virtual table |

Lengths in this table are hexadecimal. Additional referenced literal words are
`03CEF09C=033BBBD8`, `03CEF0A0=033BC058`,
`03B002F8=00005317`, and `03CF0A14=FFFFACEA`.
The producer's 54-byte SHA-256 is
`ba4d809c484ed2c4d317c421102b2c875f9a8f493fe4ce132a2e2dc914cf379b`.

## Native registration, completion and replacement

`03B012AC` parses native name/vendor metadata, computes a suite identity with
`03B00DAE`, checks native permission/signature information, finds or allocates
an application slot, creates the suite RMS path, and writes the native record.
The optional two-byte flag argument is null on the message route, preserving
the original defaults. Supplying the special built-in-ROM flags is not part
of local unsigned JAR transfer.

Application slots are **1..100**. `03B00506(handle,appID,record)` reads a
264-byte record from property **appID+`5611`**; `03B00536` writes it through
`03CEEBFC`. Important fields are:

| Record offset | Native meaning |
| --- | --- |
| `+0` u32 | JAD file ID, zero for JAR-only |
| `+4` u32 | JAR file ID |
| `+8` u32 | Suite identity CRC |
| `+12` byte | Category/flag nibble used by the catalogue |
| `+14` byte | Stored name length in bytes |
| `+16` | Stored name bytes, decoded as big-endian UCS-2 by `03B02BC8` |
| `+79` byte | Stored vendor length in bytes |
| `+81` | Stored vendor bytes, decoded as big-endian UCS-2 |

The identity routine generates a standard reflected CRC table using polynomial
`EDB88320`, starts with all ones, processes the concatenated supplied name and
vendor byte sequences, then complements the result. Identity is not the host
basename or the JAR hash. `03B00730` searches registered records for that CRC.
An existing identity enters the native update/replacement branch; native code
can delete the old source or permission records. A host filename collision
check alone cannot establish that installation will create a new suite.

`03B005A2` rebuilds the sorted native catalogue, count byte at **`0000CFF2`**
and two-byte app-ID/category entries at **`0000CF2A`**. For a JAR success,
the original installer emits a 24-byte observer event with event code
**`86` at +19**, app ID at **+20**, and an original flag at **+21** through
`03CEFEE4`. Failure normally emits event **`87`** with reason byte **+20**,
and can delete the staged incoming file. The final r0 return from the
installer is its temporary-allocation free result, not an installation boolean.
Observer delivery depends on the native observer registry; a host must not
invent an event if no subscriber is registered.

A completed-file transfer receipt can therefore say that the JAR was durably
stored and that native installation was requested. An installed claim requires
the native application record/catalogue evidence. A durable installed claim
also requires draining native storage work after registration, then a cold
constructor using only the resulting NOR and confirmation through the native
JBlend catalogue and launch path.

## Supplied compatibility target

The external `Actraiser.jar` has 97,609 bytes and SHA-256
`04a68d18500729516ed4d885714cec7c487cf21d96037addf721c192de952349`.
Its manifest identifies `Actraiser` version `1.0.2`, vendor
`Square Enix Mobile`, CLDC1.0/MIDP1.0, and MIDlet entry
`Actraiser, /gameicon.png, b`. No external JAD accompanies it. The JAR bytes,
resources and game code remain external inputs.

Host ZIP/CRC/manifest checks are input validation only. The original native
installer, JBlend VM, bytecode, resources and guest input handling must perform
the compatibility and gameplay work. Local installation/play validation does
not require following the optional high-score network URL.

## Host progress and original installer status

The shared transfer card consumes host-owned facts already produced by native
API returns. Accepted-byte progress advances only when WRITE reports that
count. Verification advances through actual READ bytes; a separate flag marks
the observed zero-byte EOF. The existing drain query supplies queue/GC activity.
Rendering adds no guest reads, native calls, timer epochs or polling work.
Cleanup uses a stage indicator rather than an estimated percentage.

`java_install_status.JavaInstallStatus` arms before the fresh producer call.
Its passive exact-PC hooks join producer, owned packet, original Java dispatch,
parser and terminal event. They require the original code, constructed module,
message/channel/file ID, continuously observed task/stack and saved caller
chain. The parser's terminal frame is exactly `5E0` below its entry SP, with
the 24-byte event at SP+`48`, caller `03B01925`, and saved context, packet,
null flags and return at the original offsets. A matching evidence break yields
an unverified host result. It never writes guest memory, supplies a reply or
reconstructs an old request from a loaded state.

The native terminal event may arrive before the producer returns. The host
holds it until the original producer's packed-channel/message return has been
validated and the borrowed CPU has been fully restored. Event `87` reports
the raw firmware reason without inventing a meaning or claiming the incoming
file remains saved; native rejection can delete that file. Event `86` starts
a **distinct** read-only verification using the originally selected immutable
bytes, a fresh GUI boundary and fresh native call/drain histories. LOOKUP must
return the original file ID; OPEN/READ/EOF/CLOSE and both native idle fences
must succeed. It never posts another install request. Only that final success
produces the installed/saved notice. This proves the observed local install
transaction, while gameplay and reboot acceptance still require the native
evidence for the particular application.

The host refuses save-state capture while this installation workflow is still
pending. Reset/load may retire its passive presentation hooks; they do not
cancel a guest-owned packet or invent an installer result in the replacement.
A later unknown result remains unknown. While borrowed, the original file API
stack/IRQ/restoration rules continue unchanged.

### Executable firmware rejection and panel

Two independent SDL-dummy shared-menu probes selected the already saved
`TestPhoto.jpg` against the complete post-import state
`ac830606e3d14c8f467b52721790156a68f3e272fe151e7490caaf0cf97b9d6a`.
Original creator `03C43648` returned **5** in 14 native-call opportunities,
with one native IRQ. The bridge restored the complete CPU/workspace, accepted
zero bytes and reported FAIL with `rejected=true`; the emulator remained open
and no guest error was recorded. The final panel visibly shows the rejection,
failed send step, zero accepted/verified bytes and Dismiss. These are actual
native returns, separate from declared-return fixtures. Reports and screenshots
are retained under ignored `jar-push-20261104/native-rejection-ui-001/` and
`native-rejection-ui-002/`. No cursor, focus or OS-key automation was used.

### Focused checks and isolated package

With external `OT756_FIRMWARE` configured, the combined package/transfer,
installer observer, progress, session, chooser, shared-menu/window and device
metadata selection passes **405 checks, zero skips**, in 41.16 seconds.
The separate flash/atomic-replacement selection passes **32 checks, zero
skips**. Declared native-return and frame fixtures validate host control and
guard behavior; they do not establish an executed JBlend game. Reports are
`jar-push-20261104/{final-feature-ui,atomic-storage-final}.xml` under ignored
artifacts. Windows runs use `-p no:faulthandler`: the backend handles a native
exception during initialization that Python's optional first-chance handler
otherwise prints despite successful initialization and exit.

The isolated release at `dist/w5200emu-ot756-java/` passes staged and delivered
runtime self-tests. Its **457 project modules plus entry bytecode** match the
isolated source snapshot, and the four native companions have checked source
provenance using Zig0.14.1. Staged/delivered file hashes match. The executable
is 11,315,913 bytes, SHA-256
`66acfb0ab42c0ca3bde2a6c34de8a0e45f8460bc00e5772ad6f680c6ea0c6e3d`;
the distribution has 1,313 files. Packaging includes the transfer/status UI and
fresh C identity validator, with no external firmware or JAR payload. Logs and
provenance reports are under `artifacts/shared/ot756-jar-build-20261104/`.
This package smoke check is separate from native installation/reboot evidence.

## Finite native compaction during the import drain

The first Actraiser import reached an empty native file-job queue while the
original garbage collector was still in state **3**. This remains busy according
to original `03B35174`: its queue bit and GC bit are independent. The collector
at `03B35872` selects one sector with the greatest obsolete-byte count, copies
its live records into the spare sector, finalizes the native indexes, erases the
old source and reaches state **5**. State 3 covers the record-copy loop; it does
not mean that the job queue still contains the JAR.

The aligned committed-source export was recorded on **2026-11-03 at
20:59:32 UTC**, at opportunity **207692**, native NOR completion **150392** and
virtual raw tick **830768**. Its local evidence is
`artifacts/devices/alcatel-ot756/jar-push-20261104/shared-menu-install-001/gc-bound-001/`.
The export read the existing immutable committed sector backing and ordinary
RAM. Complete CPU/flash snapshots and counters were identical before and after;
no NOR status read, guest call or additional VM was used.

The active source was physical sector **50**, native offset **`00640000`**;
the spare destination was sector **39**, offset **`004E0000`**. The native
geometry at `03B84E30` specifies 54 sectors of **131072 bytes**, a 32-byte
payload grain and a **204800-byte** free-space high watermark at descriptor
offset `+16`. `03B6DA30(0)` sums the sector table's free counts in four-byte
units; `03B6EFBC` compares that total with the watermark.

The source sector's eight-byte record headers end at offset **880**:

| Source contents | Records | Payload bytes | Header bytes |
| --- | ---: | ---: | ---: |
| Live, copied by the original loop | 43 | 62624 | 344 |
| Obsolete, skipped by the original loop | 67 | 64704 | 536 |

The native sector-summary row 29 identifies source 50 and reports **2848 free
bytes** and **65240 obsolete bytes**. The obsolete accounting agrees exactly:
`64704 + 67 × 8 = 65240`. The source SHA-256 is
`6b02bd50ba626ebe532f03c37a0912ec887c18f719fc26a10bee8b16a3f72e22`;
the 53-row sector-summary SHA-256 is
`633c97314444e1f9790e8b954bf2d8429369f1e614375128db6ec4df63b4e8af`.

At the aligned snapshot, the source header cursor `031614F0` was **144**.
There were **25 live records and 49824 payload bytes** remaining, counting the
whole current partly copied 2048-byte record. Including all 25 headers gives a
conservative bound of **50024 bytes**, or **25012 halfwords**, before the finite
native footer/index/erase closure. The original loop advances the source header
cursor by eight for each record, skips kinds 2/3 and stops at kind 255. The
captured source contains that end marker at 880. It does not restart its source
scan while copying each payload.

A later preserved ordinary telemetry sample, `later-telemetry.json` in the same
folder, shows the same source and target at opportunity **211795**. The source
header cursor advanced **144 → 176**, the destination data cursor fell
**116216 → 108024**, and NOR completions rose **150392 → 154365**. The queue
remained empty and GC remained 3. These changing native cursors and committed
writes establish forward progress within the same compaction pass.

Completing this pass predicts **68088 free bytes** in the replacement row:
`131072 − 16 − 62624 − 43 × 8 = 68088`. The recorded native total free space
would therefore rise from **197216** to
`197216 − 2848 + 68088 = 262456` bytes, above the 204800-byte watermark. With
an empty queue and no new writes, this predicts that **one current pass is
enough** to satisfy the free-space request. It is not a claim that the pass,
durable JAR verification, installation or reboot validation has completed.
