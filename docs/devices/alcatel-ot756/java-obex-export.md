# OT-756 Java archives and OBEX export

Starting a JBlend app does not make its archive downloadable through the
original firmware's IrDA OBEX File Transfer service. Its named-object GET
handler rejects JARs and JADs before it resolves the requested path or opens
storage. A wired File Transfer session has not been verified. If a wired route
reaches the same native GET handler, it encounters the same check.

This finding applies to the original TH42V-3EALRU1 image with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`
and to ordinary OBEX GET of the files named below. The transport trace comes
from the original image. The emulator check executes the image's native GET
provider directly, without a physical connection or a complete OBEX session.

The named PUT provider admits `.JAR` and `.JAD` to path preparation when
the 74-row type table is active. Those suffixes are absent from the 71-row
variant. The [receive-side checks](#named-put-admission) stop before
storage creation.

## IrDA and wired routing

- The native IrDA activation path reaches `0x02EF8562`. It installs the FTP
  callback at `0x02EF5C50` and registers the standard OBEX File Transfer
  Target (`F9EC7BC4-953C-11D2-984E-525400DC9E09`) from `0x02F047E8`
  through `0x02EF5E00` using transport selector 1. The transport setup
  registers the `OBEX` and `OBEX:IrXfer` IrDA IAS names through
  `0x02EFA404`. Both have the `IrDA:TinyTP:LsapSel` attribute. The saved
  native activation and re-enable runs contain the active target
  record with the callback and adapter pointers at `0x033AA178`
  (`native-infrared-activation-214/progress-0004.ppst` and
  `native-infrared-reenable-236-continuation/progress-0009.ppst`).
- The registered adapter at `0x02EF5E8C` dispatches to that callback
  after target selection. The FTP callback sends GET event 5 through
  `0x02EF3B4A` to `0x02EF3A4E`. The latter treats the standard and Alcatel folder-listing
  MIME types separately from named file GET. Named GET reaches
  `0x02EF5B1E` through `0x02EF39D2`. The provider table selected by
  `0x02EF592C` supplies its named-GET routine at table offset `+0x3C`.
  The stored Thumb pointer is `0x02EF5063`.
- Wired `AT+CPROT=?` advertises modes 0 and 16. The two values take
  separate native protocol-dispatch paths. Mode 0 selects dispatcher
  18, whose callback slots and ready byte at `0x033BDFF0` were zero in
  the saved Home state used for the wired probe. Mode 16 selects the
  separate Alcabus dispatcher. The recorded probe timed out on its
  attempted mode-16 switch without observing a File Transfer session.
  See the [UART activation evidence](uart-activation-evidence.md) and
  [IrDA status](infrared.md) for the emulator's transport limits. The manufacturer's manual lists standard IrDA media
  exchange and PC Suite media and synchronization features, and gives
  Java launch and management instructions in a separate section. See
  §§9.7, 14.2 and 15.2 of the [OT-756 user manual](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf).

## File type check

The file provider initializer at `0x02EF433A` selects the type table at
`0x02F01EF4` with either 74 or 71 entries. The last three entries map
`JAD` to `0x23` and both Java archive MIME types for the `JAR` suffix to
`0x24`. `0x02EF5062` calls the suffix and optional MIME lookup at
`0x02EF3DEC`. The check at `0x02EF509A` sets result `0x43` for the Java
types before path preparation at `0x02EF3ECC`. The shorter table excludes
the three Java entries, so a Java request instead returns `0x4F`.
The firmware's result mapper at `0x02EF43DA` labels these results
`Forbidden` and `Unsupported Media Type`, respectively.

Read-only Unicorn checks executed the unchanged provider, with its original
ROM table pointer and each of the two initializer counts. With 74 entries,
the original GulosTale JAR/JAD names, stock SpeedDevils JAR, installed
Actraiser JAR, and full `/UD/JAVA/A5173381.JAR` and
`/SDM/UD/JAVA/gulostale.JAR` names returned `0x43` before path preparation.
The results also held for the registered Java MIME types and for a request
without a Type header. With 71 entries these requests returned `0x4F`.
The extensionless `/SDM/UD/JAVA/gulostale` stem returned `0x4F` in both cases.
A JPEG name reached the path-preparation breakpoint with both table counts.
The check stopped there for the control and made no file reads.

## Receive type table

The 80-byte entries at `0x02F01EF4` contain a native media byte at `+0`, an
ASCII MIME field at `+4`, an ASCII suffix at `+0x3C`, and a size field at
`+0x4C`. The named PUT provider compares the last field with the declared
object length at `0x02EF518A–0x02EF5198`. The table supplies the media byte.
Folder policy comes from the active provider directory and the native
category rules below. Category 0 in the minimal direct fixture is unbound.

`0x02EF4362–0x02EF4372` starts with 74 and selects 71 when `0x02EF585E`
returns zero. The helper calls the copied resource pointer getter
`0x00017258` through `0x02ED1C74`, with resource ID `0x8400`. It returns
the first byte when the lookup succeeds and zero on error. This is a
resource-backed gate. The audited branch reads a resource pointer and a
byte. The source of that resource and any link to a persisted preference
remain unresolved. The three absent rows are 71–73, numbered from zero.
The same helper controls the optional Java directory record in
`0x02EF3F86`. The enabled branch at `0x02EF427A–0x02EF42B0` places
category 28 at record offset `+0x3C`.

| Row | Suffix | MIME | Native media | In 71-row table |
| ---: | --- | --- | ---: | --- |
| 0 | `MID` | `audio/midi` | 4 | Yes |
| 1 | `MID` | `audio/x-midi` | 4 | Yes |
| 2 | `MID` | `x-music/x-midi` | 4 | Yes |
| 3 | `MID` | `application/x-midi` | 4 | Yes |
| 4 | `MID` | `audio/x-mid` | 4 | Yes |
| 5 | `MIDI` | `audio/midi` | 4 | Yes |
| 6 | `MIDI` | `audio/x-midi` | 4 | Yes |
| 7 | `MIDI` | `x-music/x-midi` | 4 | Yes |
| 8 | `MIDI` | `application/x-midi` | 4 | Yes |
| 9 | `MIDI` | `audio/x-mid` | 4 | Yes |
| 10 | `MID` | `audio/sp-midi` | 5 | Yes |
| 11 | `MIDI` | `audio/sp-midi` | 5 | Yes |
| 12 | `MP3` | `audio/mpeg` | 6 | Yes |
| 13 | `MP3` | `audio/mp3` | 6 | Yes |
| 14 | `MP3` | `audio/x-mp3` | 6 | Yes |
| 15 | `MP3` | `audio/x-mpeg-3` | 6 | Yes |
| 16 | `MP3` | `audio/x-mpeg` | 6 | Yes |
| 17 | `MP3` | `audio/m3u` | 6 | Yes |
| 18 | `MP3` | `audio/x-m3u` | 6 | Yes |
| 19 | `M3A` | `audio/mpeg` | 6 | Yes |
| 20 | `M3A` | `audio/mp3` | 6 | Yes |
| 21 | `M3A` | `audio/x-mp3` | 6 | Yes |
| 22 | `M3A` | `audio/x-mpeg-3` | 6 | Yes |
| 23 | `M3A` | `audio/x-mpeg` | 6 | Yes |
| 24 | `M3A` | `audio/m3u` | 6 | Yes |
| 25 | `M3A` | `audio/x-m3u` | 6 | Yes |
| 26 | `IMY` | `audio/imelody` | 0 | Yes |
| 27 | `AMR` | `audio/amr` | 3 | Yes |
| 28 | `AMR` | `audio/x-amr` | 3 | Yes |
| 29 | `WAV` | `audio/x-wav` | 7 | Yes |
| 30 | `WAV` | `audio/wav` | 7 | Yes |
| 31 | `PIC` | `application/vnd.alcatel.picture` | 8 | Yes |
| 32 | `BMP` | `image/x-bmp` | 13 | Yes |
| 33 | `GIF` | `image/gif` | 14 | Yes |
| 34 | `JPG` | `image/jpeg` | 15 | Yes |
| 35 | `JPEG` | `image/jpeg` | 15 | Yes |
| 36 | `JPE` | `image/jpeg` | 15 | Yes |
| 37 | `PNG` | `image/png` | 16 | Yes |
| 38 | `3GP` | `video/3gpp` | 19 | Yes |
| 39 | `MP4` | `audio/mp4` | 20 | Yes |
| 40 | `MP4` | `video/mp4` | 20 | Yes |
| 41 | `MP4` | `application/mpeg4-generic` | 20 | Yes |
| 42 | `MP4` | `audio/mpa` | 20 | Yes |
| 43 | `MP4` | `video/mpeg` | 20 | Yes |
| 44 | `MP4` | `video/mpeg4-generic` | 20 | Yes |
| 45 | `MPE` | `audio/mp4` | 20 | Yes |
| 46 | `MPE` | `video/mp4` | 20 | Yes |
| 47 | `MPE` | `application/mpeg4-generic` | 20 | Yes |
| 48 | `MPE` | `audio/mpa` | 20 | Yes |
| 49 | `MPE` | `video/mpeg` | 20 | Yes |
| 50 | `MPE` | `video/mpeg4-generic` | 20 | Yes |
| 51 | `MPEG` | `audio/mp4` | 20 | Yes |
| 52 | `MPEG` | `video/mp4` | 20 | Yes |
| 53 | `MPEG` | `application/mpeg4-generic` | 20 | Yes |
| 54 | `MPEG` | `audio/mpa` | 20 | Yes |
| 55 | `MPEG` | `video/mpeg` | 20 | Yes |
| 56 | `MPEG` | `video/mpeg4-generic` | 20 | Yes |
| 57 | `MPG` | `audio/mp4` | 20 | Yes |
| 58 | `MPG` | `video/mp4` | 20 | Yes |
| 59 | `MPG` | `application/mpeg4-generic` | 20 | Yes |
| 60 | `MPG` | `audio/mpa` | 20 | Yes |
| 61 | `MPG` | `video/mpeg` | 20 | Yes |
| 62 | `MPG` | `video/mpeg4-generic` | 20 | Yes |
| 63 | `ANI` | `application/vnd.alcatel.animation` | 21 | Yes |
| 64 | `JPA` | `application/vnd.alcatel.animation.camera` | 24 | Yes |
| 65 | `XHTML` | `application/xhtml+xml` | 37 | Yes |
| 66 | `XHTML` | `application/vnd.wap.xhtml+xml` | 37 | Yes |
| 67 | `WML` | `text/vnd.wap.wml` | 38 | Yes |
| 68 | `WMLC` | `application/vnd.wap.wmlc` | 39 | Yes |
| 69 | `WMLSC` | `application/vnd.wap.wmlscript` | 40 | Yes |
| 70 | `WMLSC` | `application/vnd.wap.wmlscriptc` | 40 | Yes |
| 71 | `JAD` | `text/vnd.sun.j2me.app-descriptor` | 35 | No |
| 72 | `JAR` | `application/java-archive` | 36 | No |
| 73 | `JAR` | `application/x-java-archive` | 36 | No |

### Destination categories

The provider directory records at `0x02F03614` have stride `0x54`.
They carry separate post-close validation and destination fields at
`+0x38` and `+0x3C`. The latter is the category passed at
`0x02EF3F38` and `0x02EF56B4`. The stock tree includes Melody (5),
Recorded Melody (4), Crazy Sound (3), Image (9), Frame (11), Icon (10),
Camera (12), Fun (15), Recorded Video (16), Trailer (17), HTML (30),
and the gated Java entry (28). The three media collection roots use
2, 8 and 14, which take the invalid-file-category branch in
`0x03C417DA`. The provider enumerates existing sound, picture and video
subfolders and adds records with category 7, 13 or 18 at
`0x02EF411E`, `0x02EF4192` and `0x02EF41FA`. Those categories pass
the directory name as an additional operand. The named creator uses
category 1 initially.

This grouping covers every media byte in the 74-row table. It shows
the canonical output suffix and the specialized stock folders that
admit the type at the native move gate `0x03C41D90`. The common
Inbox create applies to admitted named PUTs. HTML (30) and gated Java
(28) take the unconditional-type cases in that gate, so the gate alone
does not prove successful placement or Java installation. Further receive
validation and directory availability govern those outcomes.

| OBEX media | Canonical suffix | Specialized category and folder |
| --- | --- | --- |
| 0, 3, 4, 5, 6, 7 | `.IMY`, `.AMR`, `.MID`, `.MID`, `.MP3`, `.WAV` | 3 `/UD/SOUND/CRAZ`, 4 `/UD/SOUND/REC`, 5 `/UD/SOUND/MELO`, 7 `/UD/SOUND/D/<folder>`. Type 4 also passes 6 `/UD/SOUND/PRG_MELO` in the native gate. |
| 8, 13, 14, 15, 16, 21, 24 | `.PIC`, `.BMP`, `.GIF`, `.JPG`, `.PNG`, `.ANI`, `.JPA` | 9 `/UD/PHO/IMA`, 10 `/UD/PHO/ICO`, 13 `/UD/PHO/D/<folder>`. Type 16 also passes 11 `/UD/PHO/FRA`. Types 15 and 24 also pass 12 `/UD/PHO/CAM`. |
| 19, 20 | `.3GP`, `.MP4` | 15 `/UD/VID/FUN`, 16 `/UD/VID/REC`, 17 `/UD/VID/TRA`, 18 `/UD/VID/D/<folder>`. The named-open branch rejects 20 before creation. |
| 35, 36 | `.JAD`, `.JAR` | 28 `/UD/JAVA` when exposed. The category 28 callback makes this an installer-linked destination. |
| 37, 38, 39, 40 | `.XHTML`, `.WML`, `.WMLC`, `.WMLSC` | 30 `/UD/HTML` is the corresponding stock document folder. |

The folder switch at `0x03C43E4C` uses the supplied category. The move
builds a destination from the existing basename at `0x03C4402E–0x03C44048`
and calls the filesystem rename at `0x03C44114`. Sound, photo and video
branches can also maintain Album links. The table and branch results do
not imply that the provider automatically chooses a folder from the suffix.

## Named PUT admission

The provider table at `0x02F03BA8` places named GET at offset `+0x3C`
and named PUT at `+0x40`, Thumb entry `0x02EF511A`. PUT checks the session
access string at `+0x4C` against `RW` and `RWD`. It calls `0x02EF3DEC` at
`0x02EF5168`, with the peer filename, optional Type string and their lengths.
The lookup takes the suffix after the last dot, finds an eligible table row
with a case-insensitive suffix comparison, then uses `0x02EF5756` to match a
supplied Type against rows for that same suffix. The first suffix row wins
when the header is absent. A header can select a different media byte
among rows for that suffix. A mismatched pair fails even if both labels
occur independently in the table. Named open has no body pointer.

`0x02EF51A4` calls path preparation at `0x02EF3ECC`. It splits the mutable
peer name into stem and suffix. It passes the stem, selected type and
session category to `0x03C45BF8` through veneer `0x02F0163C`. The native
builder `0x03C417DA` uses that category and appends the selected type's
canonical suffix. This call looks up the destination. The create at
`0x02EF51E0` passes literal category 1 to the native creator
`0x03C43648` through `0x02EF31E4`. It opens
`/UD/INBOX/<peer stem>.<canonical suffix>`. Examples include
`MIDI` becoming `MID` and `JPEG` becoming `JPG`. The create-result-5
branch looks up the Inbox name, calls native deletion at `0x03C439F8`
through `0x02EF3214`, and retries the create. These are static branches.
The isolated prior trace ended before either create or collision handling.

The body-write entry `0x02EF54AE` uses the open object, calls
`0x03C444FE` through `0x02EF3204`, and checks the accepted byte count.
Completion at `0x02EF5528` first closes the handle. At `0x02EF55B0`
it can call the validator at `0x03C365D8` using the directory's
`+0x38` selector. Selectors 4, 5, 7 and 8 can reopen the body and
submit it to `0x03B4DA72`. Selector 24 has a separate check at
`0x02EF55F2` via `0x03C36834`. The subsequent move at
`0x02EF56B4` calls `0x03C43D84` with the directory's `+0x3C`
category, and can issue a category callback. Error branches at
`0x02EF55C2` and `0x02EF56BE` delete the received ID. Completion
re-derives media at `0x03C43D30` from the stored name and associated
file metadata. In particular `0x03C42676` maps a MIDI-derived type 4
to type 5 when metadata bit `0x80` is set. These steps occur after
the initial suffix and Type decision.

The separate provider entry at table offset `+0x34` (`0x02EF4C2E`) handles
header production. Its case 7 at `0x02EF4DAA` can look up an existing
object's media through `0x02EF4B40`. At `0x02EF4E48/0x02EF4E4C` it treats
Java media specially. The branch at `0x02EF4E60` calls `0x02EF58C8`, which
serializes response header identifiers `0x52`, `0x57`, and `0x44` under
its flag checks. Reaching that code is not a named PUT open milestone.

### Direct-call results

The [probe](../../../scripts/audit_ot756_obex_put.py) mapped the original
image banks in Unicorn and initialized an `RW` provider fixture. It supplied
the existing 305-byte archive's length and held its bytes in a watched buffer.
It supplied no replacement native returns. The native caller does not pass
that buffer to named PUT. No reads of it were recorded. The rows below give
the status byte and terminal observation for both table lengths. `0x20` on
the path-preparation rows is the provider's working status, before a return.

| Name or declared Type | 74 entries | 71 entries |
| --- | --- | --- |
| `.JAR`, with no Type or `application/java-archive` | `0x20`, path preparation with media 36 | `0x4F`, provider returns |
| `.JAD` | `0x20`, path preparation with media 35 | `0x4F`, provider returns |
| `.MID` | `0x20`, path preparation with media 4 | Same |
| `.GIF` | `0x20`, path preparation with media 14 | Same |
| `.3GP` | `0x20`, path preparation with media 19 | Same |
| `.MP4` | `0x43`, provider returns through the explicit media-20 branch | Same |
| `.XYZ` or extensionless | `0x4F`, provider returns | Same |
| `.MID` with `image/gif` | `0x4F`, provider returns after header comparison | Same |
| `.MID` with `audio/sp-midi` | `0x20`, path preparation with media 5 | Same |

The first path breakpoint was `0x02EF3ECC`. The probe continued through
`0x03C45BF8` to the copied allocator import at `0x0001B64C`, where its
isolated machine lacks the initialized RAM code and state. All rejecting
rows reached the harness return. The named path did not enter `0x02EF4E60`.
No native create, file write or file ID was observed. All 22 cases took
0.03–0.11 s each including mappings. The call limit was one second and
120,000 instructions per case. There were no scheduler quanta.

An end-to-end receive fixture needs a registered provider with a current
directory, write access and type-table selection. It must deliver the peer
Name, optional Type and Length, then the Body/End-of-Body chunks and the
native completion callback on the same session. A stock transport run would
also provide the IrDA framing and session negotiation. A provider-only fixture
can check filesystem behavior from that boundary once the original filesystem
tasks run, including category selection, collisions, payload readback and
completion notifications. No live receive or persistence result is established.

## JBlend launch and preservation sources

The factory `/UD/JAVA/A5173381.JAR` entry (file ID `0x8000015E`) holds the
26-byte link text `/SDM/UD/JAVA/gulostale.JAR`. The companion
`A5173381.JAD` entry (file ID `0x8000015D`) holds the matching JAD link.
JBlend app 1's registration separately identifies ROM resources
`0x90A6A602` (JAR) and `0x90A6A601` (JAD). The ROM provider's group
`0xA6` catalog gives `/SDM/UD/JAVA` as the directory and file records for
`gulostale.JAR` and `gulostale.JAD`. The spelling without an extension
is the filename stem.

The committed NOR sectors in four existing native save archives were
hash-checked and overlaid on the same external firmware image. The
`/UD/JAVA` directory entries, both link payloads, and app 1's 264-byte
registration were byte-identical to the baseline. In the launch branch,
the ROM JAR handle was already open at Q209423 and advanced from 0 to 239
bytes at Q209923. The equal-work control stayed in the catalogue without
opening the handles. A later archive in `GulosTale.startApp` showed the
JAR handle at byte 28998. Together these checks show the launched app
reading its ROM JAR without creating a new JAR file in the
observed Java directory. See [native game launch evidence](games-evidence.md).
The compared saves under `artifacts/devices/alcatel-ot756/` were
`native-gulos-physical-input-138/progress-0009.ppst` and `progress-0010.ppst`,
`native-gulos-physical-control-138/progress-0010.ppst`, and
`native-gulos-initializer-resume-143/progress-0005.ppst`.

| Archive | Verified local preservation source |
| --- | --- |
| Factory GulosTale | External image, raw byte interval `[0x9EDFBE, 0xA08973)`. The 108,981-byte JAR passed all 18 ZIP member CRC checks. SHA-256 `b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`. |
| Factory SpeedDevils | The original NOR owner `/UD/JAVA/56183B5F.JAR` stores the 112,211-byte ZIP directly. |
| Installed Actraiser | Reconstruct committed NOR from the exact image and its `phone.nv` deltas. The recorded `drain-installed-001/phone.nv` job recovered 97,609 bytes from 48 file extents, with passing ZIP CRCs and the same SHA-256 as the imported JAR, `04a68d18500729516ed4d885714cec7c487cf21d96037addf721c192de952349`. See [installation evidence](jar-transfer-evidence.md) and [NOR storage evidence](storage-evidence.md). |
