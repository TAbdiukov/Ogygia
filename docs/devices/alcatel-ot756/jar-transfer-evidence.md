# Native JAR installation evidence

This note records the original firmware's file-to-JBlend installation path and
the executed Actraiser case. Protocol and declared-return fixtures are separate
from native installation, durable storage, reboot and gameplay observations;
each acceptance claim belongs to its recorded scenario below.

The inspected supported external image is 16 MiB, SHA-256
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

The [RMS storage evidence](java-rms-boundary.md) covers the separate runtime
root and filename boundary.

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
is 11,315,936 bytes, SHA-256
`a40d4e033afcd3ff622be9471c7aeacfd9cfab48128a0bd009ae9ce749a4aa6a`;
the distribution has 1,313 files. Packaging includes the transfer/status UI and
fresh C identity validator, with no external firmware or JAR payload. Logs and
provenance reports are under `artifacts/shared/ot756-jar-build-20261104/`.
This package smoke check is separate from native installation/reboot evidence.
The final success notices explicitly direct users to JBlend's All view;
28 focused session/progress checks pass after that text change, with no skips.
The final definition update passes 56 metadata checks, with no skips. External
documentation and both packaged definition copies are refreshed; the executable,
457 project modules plus entry, and four native companions retain the same
audited identities. The delivered runtime self-test passes. These remain scoped
package checks, not complete handset or gameplay acceptance.

## Executed Actraiser installation and durable readback

The actual Interfacing action, chooser handoff, shared window pump and session
selected the unchanged external JAR above. The complete source was
`camera-draft-20261026/shared-home-widget-guard-native-033/06-native-Home-returned-settled.ppst`,
SHA-256 `aa3da444f0086af01dcae55d4e95fbe8075a0850cabf73f8d5294122a3440f83`.
It began at Q107546 with 58,875 completed NOR operations, local test SIM,
`counter32768`/`instruction-budget`, quantum2,000 and four raw ticks. The archive
was loaded with its captured profile, without retiming or reconstructed history.

The GUI receive admitted the request at Q111638. The firmware created
`/UD/JAVA/Actraiser.JAR`, file ID **`80000677`**, and accepted all 97,609 bytes.
Write backpressure and original flash compaction ran unchanged. The first drain
finished at **Q233422**, after 99 queries and 98 actual Sleep100 returns. Native
OPEN/READ/zero-byte EOF/CLOSE verified every original byte; the second drain
finished at **Q233795**. The producer ran at Q233796. It eventually returned
`r0=005A005A`, `r1=5318`, and the full CPU/workspace was restored. The import
receipt records 122,653 native-call opportunities and 3,244 native IRQ entries.
No call or aggregate-drain allowance was enlarged or reset.

The native parser ran in its real Java task at Q233797. At **Q234291**, the
original terminal call emitted **event86, app ID3**, raw event
`000000000000000000000000000000000000008603010000`. The production passive
observer, armed before the producer, followed all five original protocol
stages and independently reported `native-installer-succeeded`. Its result
remained separately gated on the validated producer return. The complete
post-installer checkpoint is
`shared-menu-install-001/after-native-installer.ppst`, SHA-256
`118190721d1c4d88970a3b718f2e1ff5bbc6f408015ce954726e8f341224cbdf`.

This run retained the host Windows save failure and exact zero-extra-tick
[recovery](storage-evidence.md#bounded-host-atomic-replace-retry--4-november-2026).
Consequently the original `shared-menu-install-001/report.json` correctly
remains **FAIL** under its empty-host-error criterion, while its native
installer field is SUCCESS. `recovered-native-validation.json` records
**PASS_WITH_RECORDED_HOST_STORAGE_RECOVERY** only after validating that exact
error, unchanged request/clock evidence, recovery report and all native import
and installer criteria. The historical failure was not removed or relabelled.

A separate process loaded the complete post-installer checkpoint using the same
captured profile and its own NV path. It issued only **verify-existing**, never
another install. Its first native drain ran Q236003→240719: six queries, five
real Sleep100 returns, queue busy only. LOOKUP returned the same file ID, and
all 97,609 bytes plus EOF matched the source SHA-256. Native close and the
second idle query completed at **Q241102**, with restored full CPU, empty queue,
GC5 and **179,207** completed NOR operations. This pass took 5,099 native-call
opportunities and 135 native IRQ entries. Its report is
`jar-push-20261104/drain-installed-001/report.json`.

The committed reboot source is `drain-installed-001/phone.nv`, SHA-256
`ec61cc5c35a77eea78a5906c722d8b8fa37f19353babb57b3e38ee87e57161a6`.
The accompanying complete checkpoint SHA-256 is
`2a36b4f7183132c383f776ef9875eb1ec08c5f7f960d597ea43826487b58fd89`.
The cold-run gate freezes this NV and the supporting reports independently;
the native reboot/play scenario is recorded separately from these warm checks.

### Cold registration and category filtering

The independent cold constructor starts at PC0/Q0 from the committed NV above,
with no saved RAM or archive load, local SIM and the explicitly selected
16,000-instruction/32-raw-tick profile. It retains `counter32768` and
`instruction-budget`. This has the default500 instructions/raw-tick ratio but
different epoch granularity; no physical timing or speedup is inferred.
Native Home entry executes at Q12746 and its checkpoint is captured at Q12846.
That immediate LCD is still the preceding startup artwork; the later native
main-menu frame supplies separate visible/input evidence.

The first catalogue predicate stopped at Q15697 because GUI63's list contained
only app IDs1/2. That is a **Games-filtered** list, not the complete registration
table. The preserved checkpoint is `cold-native-actraiser-001/failure.ppst`,
SHA-256 `ca96d08d845f13688fd2444f9411af7e43c870bab60c10644147058b39a8ac25`.
Its diagnostic remains a failed Games-only route; it does not establish lost
registration or a corrupt filesystem.

Read-only reconstruction independently compares the warm committed array and
that actual post-reboot array. App3's key **`0x5614`** maps through native
group5/subgroup6 base113 to **logical record133**. Its allocated288 bytes are
identical, SHA-256
`105a760f2dfb3c3a1169db78e3d34b20ad4a5b420728bff30a62cb50392756eb`;
the first264 record bytes have SHA-256
`b62536593ba373fd7adfa844c34483545773426f8e70b6467da3ae925e8212bb`.
Both arrays contain JAD ID0, JAR ID`80000677`, suite CRC`F377E7B5`, Actraiser,
Square Enix Mobile and category nibble1. Both complete states also have
**CFF2=3**, with CF2A entries **(3,1), (1,3), (2,3)**. The imported entry
therefore survives the real reboot byte-for-byte; the two built-in titles have
a different native category. The raw comparison and provenance are retained in
`jar-push-20261104/cold-app3-record-comparison.json`.

GUI initializer `03AFB844` reads saved selector property`611F`. Its field at
context+12 is a selector, while context+13 is the actual category filter.
`03AFF3A6` maps selector0 to **filter0/all**, selector1 to filter3, and selector2
to filter2. Original `03B006C6` includes every entry for filter0, otherwise only
the exact stored category nibble. Callback `03AFBD0C` is Left: selector1→0,
saves original properties`611F/6120`, then rebuilds GUI63 through the original
GUI service. `03AFBD78` is Right: selector1→2/filter2. No record or filter needs
host editing to expose Actraiser.

The list's data is published before its original tab registration and rendering
finish. An early Right contact at Q16703/16705 was natively routed, then retained
while the GUI was inside original initialization/property work. Its actual
`03AFBD78` callback eventually executed at Q31208 and requested filter2. The
later GUI64 LCD visibly shows Applications, an empty-file message and its
download prompt. The released checkpoint is Q31759, under
`cold-native-categories-002/`. This was deferred input, not a lost request or
proof that the earlier logo already had usable category controls.

A distinct original Left press/release at Q35843/35845 changed selector2→1.
The native query at Q35849 returned filter3, IDs1/2. After original initialization
and housekeeping, `cold-native-categories-005/01-cold-games-actual.png` at
Q37913 visibly shows **Games: GulosTale and SpeedDevils**. Another distinct Left
at Q37919 selected the all-applications view: `03AFBD0C` ran, and `03B006C6`
at Q38178 returned **filter0, count3, IDs3/1/2**. Its initializer completed at
Q38449. The fresh All frame at Q38573 visibly lists **Actraiser, 95KB**, first,
followed by the two built-in titles. App3 is selected. These are original
contacts and callbacks, without changing the record's category1.

The initial Games-only assertion is therefore resolved by category navigation:
Games has two built-ins, Applications is empty, and All includes Actraiser.
The stored category and file were never missing. Native Select launched app3
at Q38609. JBlend subsequently published the supplied `b.startApp/26` method at
Q39231, followed by the Canvas constructor, game thread and resource loader.
Quickened runtime bytes/hashes are retained separately from the original JAR
methods; mismatches are not masked or called original byte equality. The
subsequent game artwork and control evidence have their own acceptance below.

### Native title and level-loading limit

The same cold-boot lineage runs the supplied game without changing its JAR,
Java methods, resources, registry category or heap. Its original loader shows
LOADING and the Square Enix Mobile splash. The splash is timed: read-only
field inspection at Q49887 finds the game's mode2 and elapsed counter800;
the original update increments that counter by50 and changes mode at1500.
It is not evidence of a first-key wait.

Ordinary released numeric5 contacts pass through the original Canvas handlers.
`cold-native-first-key-001/02-final-native-lcd.png` at Q51061 shows the actual
Actraiser title and NEW GAME. A further settled title frame is retained at
Q53348. A fresh5 in `cold-native-new-game-002/` enters LOADING at Q53506,
with the original game mode1. All contacts are released at the subsequent
complete Q55526 checkpoint. No movement or level-completion claim follows
from these title/menu frames.

The no-input continuation `cold-native-level-load-001/` executes real resource
loading: native image arguments match the external `0.pak` PNG bytes for
tiles and monkey sprites, with distinct source hashes and dimensions retained
in `native-image-progress.json`. At Q58026 the phone returns to JBlend's All
catalogue before gameplay is established. Complete checkpoints before that
transition are retained at Q55526, Q56026, Q56526, Q57026 and Q57526.

At the recorded baseline settings, original launch `03B077E0` passes mode 1
to `03B19570`; its original shift at `03B19578` selects a `0x80000`-byte
buffer. The native launch configuration contains base `030AEEA4` and that
size. Its aligned class-name storage consumes four bytes, leaving initial
managed base `030AEEA8` and size `0x7FFFC`. Original `02F24AB8` moves the managed
boundary down in 2-KiB steps as its reservation area grows. These are measured native
software choices, not an emulator heap override or physical RAM capacity.
`java-heap-provenance-audit.json` retains the binary spans, configuration and
checkpoint hashes. The actual out-of-memory evidence and the separate native
Memory-page check follow below. The [memory-size reference](memory.md)
explicitly separates the native allocator pool, 512 KiB launch buffer,
524,284-byte initial JVM arena and 466,940-byte observed managed heap.

### Confirmed baseline out-of-memory exit

The corrected `cold-native-java-exit-006/` replay starts from Q55526 with no
new contacts. All eleven native entry observers and the original/quickened
Java observers are armed before execution; complete CPU, RAM, StateGraph,
blob, clock, NOR and profile snapshots match around attachment. A restored-PC
liveness observer records actual execution, and the native throw observer
first captures the game's caught sprite-fallback NullPointerException at
Q55997. Earlier incomplete diagnostic replays are preserved and excluded
from absence-of-event conclusions.

At Q57475, original allocation bridge `03B190B6` receives a **32,640-byte**
request from the native image loader. After native allocation/GC work,
`03B190BE` returns **zero at Q57548**. The next ordinary boundary, Q57549,
is captured in `native-event-q057549-n002-a001.ppst`, SHA-256
`ea710ecbab3c5986fd4240e41793e1ce52891b03c72e26892b7be736ef2d30ff`.
Its managed heap spans `030AEEA8..03120EA4`, 466,940 bytes. All 1,432 blocks
walk consecutively to the exact end; all 25 free blocks match the acyclic
native free chain, and GC flag 0 is clear. Free payload totals **5,196 bytes**,
with a largest free payload of **1,972 bytes**. Both are far below the request.
This is the immediate post-failure checkpoint; cleanup between the return and
that boundary may have freed memory. The read-only audit is
`managed-heap-failure-audit.json`.

The native constructor's actual 2,819 input bytes match external resource
`tokage.png` exactly, SHA-256
`416ccc5b2c0f41e0fbc13e5b88e6db74a0abca9c68c4c4e49705a99d36e2b2ad`.
It is a valid 320×48 indexed 4-bit PNG with transparency; source identity,
dimensions and decoding checks are retained in `failed-image-source-audit.json`.
Original format 0 size callback `0000DB16` selects two bytes per pixel;
`03B79CCE..03B79CE0` additionally reserves `((width+7)/8)*height` bytes for
transparency. Its conversion callback `0000DB24` confirms RGB565. The actual
request is therefore 30,720 RGB565 bytes plus a 1,920-byte packed mask,
exactly 32,640 bytes, rather than a malformed size derived from the PNG.
At **Q57550**, the original image bridge dispatches the preallocated
**`java/lang/OutOfMemoryError`** through `02F37758`. The game's `c.run`
handler catches `java/lang/Exception`, which does not catch this Error. The
original uncaught path, generic `uncaught Exception` diagnostic and VM exit
execute; the catalogue is visible again by Q58026. The harness's generic
contact-continuation PASS means successful diagnostic reproduction, not a
gameplay pass.

This evidence supports genuine native heap exhaustion for the recorded
configuration. The scoped copy/fill audit finds no concrete emulator defect;
the main GC copying routine executes original guest instructions. It does
not establish physical handset RAM capacity or identical behavior on another
model. The native fourth-page settings experiment is separate. No allocator
success substitution, guest/JAR patch or forced gameplay result is used.
The frozen `causal-native-oom-validation.json`, SHA-256
`2723d30bfee80d2d973f6227dd3f9edfbed3c9babd69158072888614a0843e7c`,
pins the original cold lineage, complete checkpoints and diagnostic scope.

### Native far-right Memory page

The settings trial starts from the released cold-lineage All-view checkpoint
at Q38573, using its captured profile and separate phone storage. Three
original Right contacts reach GUI65 at Q40505. Its original settings list
includes Sound, Backlight, Network access, **Memory**, Help and About. Down
contacts select Memory, row 3, and the original Select callback `03AFC03A`
executes at Q41016. No heap or application bytes are changed.

That callback enters the common memory service, root111. Its original
initializer `03DA384C` calls `03DA356A`, which queries filesystem totals/free
space, directory byte counts for `/UD/SOUND`, `/UD/PHO`, `/UD/MMS`, `/UD/VID`
and `/UD/JAVA`, and the Java catalogue count. The real screen is **GUI361**,
not GUI111; the intermediate GUI4095 owner is its working placeholder.
The complete fresh frame at Q42083 is
`native-java-settings-005/01-wait-targetr111.png`.

The screen shows used storage and **235Kb free**. Its native stored total is
4,483,721 bytes and used count is 4,242,840 bytes, so the displayed number is
`(total-used)>>10 = 235`. Java storage is 212,053 bytes with three installed
items. These filesystem counts are distinct from the failed VM's 5,196 free
heap bytes. An early small-font reading of253 was incorrect and is superseded
by these raw counters and the actual 235 caption.

Original navigation action `03DA3A96` requests GUI362. Its initializer
`03DA3C26` and renderer `03DA3ACA` show pairs of categories and their stored
sizes/percentages. Up/Down handlers `03DA3D22`/`03DA3D48` only move the category
pair index through 0..4 and redraw. This details mapping is static evidence;
the actual central Select contact instead returns from GUI361 to Settings.
This route supplies storage information,
with no Java runtime heap-size setter. A larger-heap retry through this native
Memory entry is therefore unavailable in the supported image. The original
heap and its genuine out-of-memory failure remain intact; Actraiser is
installed persistently and reaches its title/New Game menu, while playable
level execution is not established.

The previously hidden sixth settings row is also checked through original
contacts. Its actual label is **О** (About), captured at Q45001 in
`native-java-settings-007/02-down-targets5.png`. Select opens GUI76 at Q45146;
`03-select-targetg76.png` shows Java Powered branding and Sun Microsystems
trademark information. Original initializer `03AFD726` and page handlers
`03AFD79C`/`03AFD7CA` display fixed bitmaps 190/191; `03AFD790` returns to
Settings. They write presentation state, not a heap parameter. All six
far-right settings entries are thus accounted for. No native heap control or
changed-heap trial is claimed, and repeating the already traced failure with
unchanged heap settings adds no distinct comparison.
The independent `native-java-settings-final-review.json`, SHA-256
`7ba181600cf920fb214eeabfff167a902d4197fa1344f217791f81d88a968959`,
pins both actual pages and their original consumer code. Its separate
storage-page audit SHA-256 is
`85492898f5e8b2e5b840848c8dae8561253a618cef62003b6357e2514ee31b5d`.
The executed trial chain and original RGB565/mask formula are frozen in
`native-java-settings-validation.json`, SHA-256
`c1e5107b5490030c291d636755db9298980193a2ab43ea38b3f68bb07740dd59`.

### Installed-title handoff

The ignored local handoff is
`artifacts/devices/alcatel-ot756/ready-to-play-20261104/Launch-Installed-Title.ps1`.
Its legacy directory name does not mean gameplay is available. The instructions
explicitly describe an installed title/menu with native heap exhaustion on
level loading. Launch the checked package, then use F4 or Emulation → Load
state to restore Slot1; no automatic frozen-window key action was performed.

Slot1 is the released-contact Q53348 title/New Game archive, SHA-256
`b277aa38cd17459796282bef739f2f0c06b2724a7d9f4a97ced5e964f5ec154c`.
It has independent writable phone storage, initially SHA-256
`a38e1c06e59a522c01d33f5e8d3aa0b1ef2a111d114b56523980554bc3b09994`,
and its exact captured profile, SHA-256
`383824eab5ada940285d1b24ab5e44ce9eda1355cc4fe1f542e4584640f4c866`.
Firmware remains external. The launcher validates immutable input hashes and
required runtime paths before opening the phone; its `-Check` mode passed
without opening a window.

After every experimental VM was disposed, real `SlotStore.load` using the
audited isolated package sources restored the exact CPU/adapter, full graph
and blobs, all mapped archive bytes, profile and released contacts. It ran
zero guest opportunities and left the original handoff NV untouched. This is
a source/SlotStore restore check, not automated frozen-window/F4 acceptance.
The records `installed-title-restore-check.json`,
`final-installed-title-package-audit.log` and `final-document-refresh.json`
are under ignored `artifacts/shared/ot756-jar-build-20261104/`. Existing
gameplay-proof gates remain intact; no playable-level claim is manufactured.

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
an empty queue and no new writes, this predicted that **one current pass was
enough** to satisfy the free-space request. This was a prediction at the aligned
snapshot; the later native idle/readback result is recorded above.
