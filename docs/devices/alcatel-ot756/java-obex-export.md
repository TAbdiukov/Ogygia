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
variant. The [named admission checks](#named-put-admission) stop before
storage creation. The [scheduled MIDI control](#phase-5-scheduled-receive-control)
uses the initialized file provider and tracks the later storage calls.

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
ASCII MIME field at `+4`, a close selector at `+0x38`, an ASCII suffix at
`+0x3C`, and a size field at `+0x4C`. The named PUT provider compares the last field with the declared
object length at `0x02EF518A–0x02EF5198`. The table supplies the media byte.
Folder policy comes from the active provider directory and the native
category rules below. Category 0 in the minimal direct fixture is unbound.

`0x02EF4362–0x02EF4372` starts with 74 and selects 71 when `0x02EF585E`
returns zero. The helper calls the copied resource pointer getter
`0x00017258` through `0x02ED1C74`, with resource ID `0x8400`. It returns
the first byte when the lookup succeeds and zero on error. This is a
resource-backed gate. The inline ROM resource and its default value are
identified in [Phase 4](#t1-rom-resource-and-retained-backings). The three absent rows are 71–73, numbered from zero.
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
They carry separate directory selectors and destination categories at
`+0x38` and `+0x3C`. The category is passed at `0x02EF3F38` and
`0x02EF56B4`. The file type row supplies its own close selector. The stock tree includes Melody (5),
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
it can call the validator at `0x03C365D8` using the retained file type
row's `+0x38` selector. Selectors 4, 5, 7 and 8 can reopen the body and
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

## Phase 4 static receive follow-up

T1 is **Confirmed** for the supplied TH42V-3EALRU1 ROM. T2 is
**Confirmed** at the directory and move gates, with end-to-end placement
still unobserved. T3 is **Confirmed** for selector dispatch, inspection
depth and the common rejection path. Decoder completeness and the meaning
of individual media parser errors remain **Unresolved**. The
[browser report](openwave-jar-guest-save.md#phase-4-decision-gate) compares
the remaining run candidates. This pass read the image and retained
artifacts. It added no guest execution or timing change.

### T1. ROM resource and retained backings

The provider opens **group** `0x84` with `0x000170A4` through
`0x02ED1C64` at `0x02EF4356`. It stores the returned handle at
`0x033A9F08`. The resource getter takes that handle and uses only the low
byte of `0x8400` as the item index. The linked ROM resource chain starts
at `0x03800034`. Record `0x0380067C` has group `0x84`, inline layout
`0x1000`, count 3 and first offset `0x0010`. Resource open builds its
descriptor with base `0x03800680` and the 16-bit offset table at
`0x03800686`. Item zero therefore starts at `0x03800690` (raw
`0x800690`). Its first byte is `01`. The supplied image selects **74
rows** and enables the Java directory under a successful provider
initialization. A zero item or failed getter selects 71. A failed initial
group open exits the initializer at `0x02EF435E` before either table is
installed.

The address-entry snapshot and five retained response checkpoints contain
an initialized resource controller at `0x03163590`. Their provider handle
slot at `0x033A9F08` is zero, and descriptor zero belongs to group
`0x12`. That is evidence about those browser checkpoints, where no live
`0x84` provider descriptor was captured. The backing check covered 82
compatible NOR deltas under `browser-file-audit-20261127` (2),
`openwave-file-audit` (17), `receive-typing-audit` (2),
`native-wap-enter-address-211` (1), `file-push-20261104` (20), and
`jar-push-20261104` (40), excluding embedded worktrees. Four other deltas
under `openwave-file-audit` failed identity or format validation. None of
the compatible deltas overlaid the resource sector. The browser snapshot
selection and the backing inventory are independent checks.

**No settings, provisioning or service-command writer was found** in the
resource open/get/close chain (`0x000170A4–0x000172BC`,
`0x03B77520`), the provider init/release code
(`0x02EF433A–0x02EF43DE`), the retained OT-756 profile sources, or
an image-wide scan for aligned literal references to the exact payload
address `0x03800690` and RAM handle `0x033A9F08`. The code in this
chain writes descriptor state and reads the inline byte from firmware.
A firmware update or lower-level NOR programmer could replace the ROM
sector. The presence of such a path does not make the item an editable
setting. Other operator images and physical handset flash contents remain
outside this evidence.

### T2. Directory policy and the retained type pointer

Named PUT at `0x02EF5258` passes the **type-row pointer** returned by
`0x02EF3DEC` in `r1`. `0x02EF5050` stores it in the open object's
`+0x10`. Thus `0x02EF5594` and `0x02EF55D0` read **type-row**
`+0x38` for validation. The identically placed **directory-row**
`+0x38` is a separate selector. For example, `0x02EF52E4` consumes it
on the directory-management path. Completion derives the actual move
category from the session directory index at `0x02EF5692–0x02EF56B4`.

These records give all stock directory selectors and runtime additions.
Resolve a type's destination by intersecting the media sets in the
[move-gate table above](#destination-categories) with the active directory
record below. The gate tests the media recomputed from the stored file.
This matters for MIDI metadata, which can change 4 to 5. Categories 28
and 30 have an unconditional media gate. Their corresponding content
types are the usual choices. An unconditional gate by itself establishes
neither the earlier content check nor final path availability.

| Provider directory | Directory selector | Category | Destination and gate |
| --- | ---: | ---: | --- |
| Alcatel / User Data | `-1` / `-1` | `-1` / 0 | Read-only roots |
| Sound / Photo / Video | 3 / 9 / 16 | 2 / 8 / 14 | Collection roots. The category gate at `0x03C41D90` rejects them for moves. |
| HTML | 32 | 30 | `/UD/HTML`, unconditional media gate |
| Melody / Recorded Melody / Crazy Sound | 4 / 6 / 5 | 5 / 4 / 3 | `/UD/SOUND/MELO`, `REC`, `CRAZ`, sound media set |
| Fun / Recorded Video / Trailer | 19 / 17 / 18 | 15 / 16 / 17 | `/UD/VID/FUN`, `REC`, `TRA`, media 19 or 20 |
| Image / Icon | 12 / 11 | 9 / 10 | `/UD/PHO/IMA`, `ICO`, photo media set |
| Frame / Camera | 13 / 10 | 11 / 12 | `/UD/PHO/FRA` for 16, `CAM` for 15 or 24 |
| Sound subfolder, `0x02EF411E` | 7 | 7 | `/UD/SOUND/D/<name>`, sound media set |
| Photo subfolder, `0x02EF4192` | 14 | 13 | `/UD/PHO/D/<name>`, photo media set |
| Video subfolder, `0x02EF41FA` | 20 | 18 | `/UD/VID/D/<name>`, media 19 or 20 |
| Java, `0x02EF427A` | 31 | 28 | `/UD/JAVA`, unconditional media gate, ROM resource controls exposure |

The 74 rows share the Inbox create and final basename policy by media
group. The table below is indexed by row, with every MIME alias covered
by the inclusive ranges. The earlier [74-row inventory](#receive-type-table)
gives the exact suffix and MIME strings.

| Type rows | Media | Canonical suffix | Close selector | Specialized move family |
| --- | ---: | --- | ---: | --- |
| 0–9 | 4 | MID | 5 | Sound |
| 10–11 | 5 | MID | 4 | Sound |
| 12–25 | 6 | MP3 | 7 | Sound |
| 26 | 0 | IMY | 3 | Sound |
| 27–28 | 3 | AMR | 2 | Sound |
| 29–30 | 7 | WAV | 8 | Sound |
| 31 | 8 | PIC | 16 | Photo |
| 32 | 13 | BMP | 21 | Photo |
| 33 | 14 | GIF | 24 | Photo |
| 34–36 | 15 | JPG | 22 | Photo, including Camera |
| 37 | 16 | PNG | 23 | Photo, including Frame |
| 38 | 19 | 3GP | 41 | Video |
| 39–62 | 20 | MP4 | 42 | Video gate admits 20, named open rejects it |
| 63 | 21 | ANI | 27 | Photo |
| 64 | 24 | JPA | 30 | Photo, including Camera |
| 65–66 | 37 | XHTML | 43 | HTML |
| 67 | 38 | WML | 44 | HTML |
| 68 | 39 | WMLC | 45 | HTML |
| 69–70 | 40 | WMLSC | 46 | HTML |
| 71 | 35 | JAD | 39 | Java |
| 72–73 | 36 | JAR | 40 | Java |

An occupied initial Inbox name can be deleted and recreated by named
open. The preflight lookup rejects an already occupied final destination
with `0x43` before creating an Inbox object. If the target becomes occupied
after preflight, `0x03C44114` calls `0x03B306F2` with the replacement
argument zero. The branch at `0x03B30796–0x03B307BA` refuses the rename.
The provider cleans up its new Inbox file at `0x02EF56BE`.
A same-path no-op or Album link handling has separate branches. There is
no generated alternate basename in the final move examined here.

On successful move, `0x03C44234` announces the filesystem change and
`0x03C4424C` calls `0x03C42D06` with the new file ID, category and
stored media. The latter dispatches only enabled matching registrations.
For category 28 the boot registration at `0x03B025F2` uses callback
`0x03B025BC` and media wildcard 34. That callback **posts message
`0x5318` to Java service `0x5002`**. This branch leaves installation
to the service. Models of the other enabled callbacks depend on the
initialized table. [Java callback and message evidence](jar-transfer-evidence.md#original-completed-file-producer)

### T3. Close checks that named PUT can reach

The first check must return zero **and** set the acceptance byte to 1
at `0x02EF55B4–0x02EF55BE`. Failed checks cause deletion and provider
status `0x4F`. These are checks of staged bodies. They are independent of
the earlier filename and Type admission.

| Selectors from named PUT | Routine and checked representation |
| --- | --- |
| 2 AMR | `0x03C35DC6` bounds the length to 6–51,200 and compares the six-byte narrowband header `#!AMR\n`. No frame traversal in this case. |
| 3 iMelody | `0x03C35C7C` searches for `MELODY:` and `FORMAT:CLASS1.0`. It checks textual markers without interpreting the note sequence. |
| 4, 5 MIDI/SP-MIDI | `0x03C36666` selects parser kind 2. `0x03B4DA72` can load the file and calls `0x03B4E930` for length, header and track parsing. It allocates track descriptors and invokes track parsing at `0x03B4E9AA`. This is deeper than the header, with no audio playback in the validator. |
| 7 MP3 | Parser kind 6 at `0x03B36A08` bounds the data and performs format/stream inspection through `0x03B374E2`, `0x03B371D2` and `0x03B37440`. Frame-level completeness is unverified. |
| 8 WAV | Parser kind 5 at `0x03B36FF0` walks container chunks and applies format and data extent checks. The validation branch does not render the samples. |
| 16 PIC | `0x03C34C50` checks the first two dimension bytes against exact packed length. |
| 21 BMP, 22 JPEG, 23 PNG | `0x03C34F3E`, `0x03C35042`, `0x03C350A8`. The wrappers inspect format-specific headers and pass the body to the shared image reader `0x03C34E54` for properties and dimension limits. The acceptance path does not demonstrate full pixel decoding. |
| 24 GIF | `0x03C351B6` checks GIF87a/GIF89a and invokes `0x03C34E54`, enforcing bounds of 640 on both checked dimensions. The second dispatch in `0x03C36834` at `0x03C3691C` invokes that shared reader again. Failure deletes the Inbox file. A zero result byte combined with size above 122,880 takes separate deletion/status `0x4D` at `0x02EF560E`. |
| 27 ANI | `0x03C35258` checks proprietary image header fields and derives bounds for its entries. The full semantic meaning of the fields is unresolved. |
| 30 JPA, 43–46 browser documents | After the shared file-ID reader opens, gets file information, allocates a buffer and reads successfully, these cases set acceptance 1 at `0x03C3681C` without inspecting the format. [Reader conditions](#s0a-closed-file-and-shared-reader) |
| 39 JAD, 40 JAR | `0x03CF0B00` passes kind 0 or 1 and the closed file ID to `0x03B0264E`. It opens the selected file through the Java service, runs the staged parser/metadata checks through `0x03B0102A` and `0x03B00F80`, and returns the Java acceptance byte. The L3 standalone JAR control accepted and reached JBlend. A JAD/JAR pair remains untested. [Hello controls](#l3-hello-controls). |
| 41 3GP, 42 MP4 | `0x03B345D6` gets the file and a 153,600-byte bound, with variant operand 0 or 1. The outer check requires both a successful parser result and a set property byte. Named open rejects MP4 before this branch. |

For the shared routines beyond named PUT, `0x03C365D8` first handles its
special sound, Java and ISO-media cases before the 47-entry image and
metadata dispatch. `0x03C36834` is a property extractor with a separate
41-entry dispatch. `0x03B4DA72` uses its own seven-entry parser table
with disk-body preparation for kinds 0–2. These indices occupy different
namespaces. The static script emits the dispatch targets and the actual
close selector in each row. Other selectors are outside the named PUT path. For example, directory
selector 31 for Java never selects the unrelated structured-binary check
at `0x03C353E6`. The Java file type rows select 39 or 40.

[Static receive table decoder](../../../scripts/inspect_ot756_receive_tables.py)

## Phase 5 scheduled receive control

Both retained IrDA states already have an initialized file provider. The
address-entry checkpoint has none. These values come from the native RAM
members of the retained snapshots.

| Snapshot | Group handle at `0x033A9F08` | Type pointer and count at `0x033A9F0C` | Directory pointer and count at `0x033A9F14` |
| --- | --- | --- | --- |
| `native-infrared-activation-214/progress-0004.ppst` | `0x20` | `0x02F01EF4`, 74 | `0x0303AD6C`, 28 |
| `native-infrared-reenable-236-continuation/progress-0009.ppst` | `0x20` | `0x02F01EF4`, 74 | `0x03036320`, 28 |
| `native-wap-enter-address-211/progress-0005.ppst` | 0 | 0, 0 | 0, 0 |

The first six 32-bit words at `0x033AA178` are `02EF5C51`,
`02EF5E8D`, `00000001`, `033AA188`, `02F047E8`, `00000010` in
both IrDA snapshots. The address-entry checkpoint has six zero words.
The directory entries are 84 bytes each. The category at `+0x3C` and
access string at `+0x4C` identify the available selections.

| Starting directory | Current index | Category | Access |
| --- | ---: | ---: | --- |
| HTML | 4 | 30 | `RW` |
| Melody | 6 | 5 | `RW` |
| Camera | 15 | 12 | `RW` |
| Inbox | — | 1 | No entry among indices 0–27 in either table |

The named provider control reuses the initialized registration. It sets the
current index at `0x033A9EAC` to an existing row with `RW` or `RWD`
access. The stock test at `0x02EF5130–0x02EF5150` checks that row. The
address `0x02EF51E0` calls the creator using category 1 for the temporary
Inbox object even when the provider directory menu has no Inbox row.

The [diagnostic harness](../../../scripts/audit_ot756_provider_receive.py)
starts on the suspended GUI task's Thumb stack with the saved IRQ mask
and runs the original dispatcher through ordinary emulator quanta. It supplies
the NUL-terminated `CTL.MID`, optional `audio/midi`, and length 192 at
`0x02EF511A`, then uses three 64-byte Body calls at `0x02EF54AE` and
End-of-Body at `0x02EF5528`. The last checks query the native storage queue,
look up and open the destination in the original file reader, read through
EOF, and compare directory entries and data from the committed NOR image.
The input is the unmodified factory `tada.MID` from ROM resource group
`0xA1`, SHA-256
`b0be6943c5f517784959eb2eb0fe8ffa42e97e4e070451c9c20a44fc2acf0a9c`.

On the activation snapshot, the **timing-modified** trial resumed its
in-flight named open and received status `0x20` with object
`0x03005204`. The three Body calls returned 0 and accepted 64 bytes
each. In the End-of-Body checkpoint the saved GUI stack returns to
`0x02EF5591`. It is waiting inside `0x03B30D42`, reached by the veneer
at `0x02F016EC` before the close validator. The wait calls
`0x03B36672 → 0x03B35174` and sleeps for 100 native units while the
storage busy byte is nonzero. A completed Body therefore establishes
staging acceptance. The close validator and Album move are later
milestones.

The re-enable snapshot has already completed 17,596 NOR operations, compared
with 238 in the activation snapshot. In both timing modes its named open
and three Body calls completed before the first 45-second checkpoint.
The End-of-Body wait still appeared. An independent stock control called
`0x03B35174` from the same re-enable snapshot before creating an object.
All three queries returned busy mask 2 during the 120-second control
(1,849 quanta, zero NOR operations). The code at
`0x03B35198–0x03B351AA` sets that bit when the native queue is nonempty.
The queue halfword at
`[0x03161594] + 0x1C` starts at 23 and was 38 in both receive checkpoints
around 219 seconds of run-call time. Neither receive had committed a NOR
operation by those checkpoints. This links the later wait to native
queue progress that the NOR timing flag cannot directly advance.

### Acceptance gate

The paired trials used the same re-enable checkpoint and a 1,200-second
wall budget per mode. Both capped in `0x02EF5528` while it was waiting
on storage. The quanta rate uses time inside run calls. Wall time includes
restore and checkpoint writes.

| Mode | Wall seconds | Quanta | Quanta/s | NOR operations | Native queue count at cap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stock | 1,201.02 | 9,450 | 8.16 | 2,113 | 27 |
| Timing-modified | 1,201.03 | 30,452 | 26.33 | 9,862, including 9,832 shortened programs | 1 |

The stock mode spent 554.5 seconds in quanta ending within the bit-7
poll range. In timing-modified mode the largest group was 462.9 seconds
in quanta ending at the storage worker's copy-import continuation
`0x00013AAE`. These are whole-quantum samples. The host's durable writes
and scheduler service remain in the measured cost.

Both runs reached End-of-Body with identical named-open and Body
journals. Both recorded zero visits to the MIDI validator at
`0x03C365D8`, the Album move at `0x03C43D84`, and the Java archive
handler at `0x03EC6FC0`. The factory digest above identifies the
input. At the initial caps the final Melody path and its readback
SHA-256 were still unverified. Both saved states could resume inside
End-of-Body. The earlier activation trial also resumed successfully.
It capped in End-of-Body after 2,183.9 seconds across two timing-modified
segments, 49,815 quanta at 23.64 quanta/s, and 27,941 NOR operations.

### Timing-modified continuation

The continuation restored the re-enable checkpoint with one queued
storage job and kept the timing flag enabled. The write queue reached
zero while reclamation was still active (state 3 at `0x031615B8`).
End-of-Body subsequently returned 0 with provider status `0x20`.
The MIDI validator at `0x03C365D8` ran with selector 5, then the
Album move at `0x03C43D84` ran with destination category 5 (Melody).
Both calls used file ID `0x80000674`. The first storage query after
the move returned busy mask 2, indicating further queued writes.

The sixteenth query at `0x03B35174` returned a zero busy byte. The
original file lookup, open and read calls then found
`/UD/SOUND/MELO/CTL.MID` with ID `0x80000674`, returned all 192 bytes,
and returned zero bytes on the next read. The post-read storage query
also returned a zero busy byte. The readback was byte-identical to
factory `tada.MID`, with SHA-256
`b0be6943c5f517784959eb2eb0fe8ffa42e97e4e070451c9c20a44fc2acf0a9c`.

Reopening the committed NOR backing independently found one matching
76-byte entry in Melody (directory table `0x02DD`, file logical block
`0x0412`). Its ID, size and payload matched the native readback. The
committed Inbox directory had zero rows named `CTL.MID`. The lower
8 MiB NOR bank reconstructed from disk had SHA-256
`8912eaa348ddd98965d5f192774523326ee5b23440e5c5f78eb86c28411a09ae`.

The L2 continuation took 644.46 wall seconds and 28,675 quanta
(45.18 quanta/s measured inside run calls). Across the two segments the
timing-modified run took 1,845.39 wall seconds and 59,127 quanta
(33.01 quanta/s), with 50,162 NOR operations. The validator and move
each ran once. The Java archive handler at `0x03EC6FC0` and the Java
notification at `0x03B025BC` each had zero visits.

### Stock scheduler replay

Stage 5D replayed the same factory control, including its Name and Type
and the three accepted Body writes, under L3. It kept stock NOR timing
and enabled the 2,000-instruction, four-tick instruction budget after
restoring the re-enable archive. The first five minutes reached 6,766
operations and yielded on every operation. In the continuation the
queue reached zero while reclamation was still active (state 3). A zero
queue is insufficient for the native close to finish. The first such
sample had 11,970 operations. The cumulative cap arrived at 878.09 s,
29,097 epochs and 23,315 operations with the same queue and reclaim
state. Both Java visit counters and both validator/move counters were
zero. The first four call journal entries equal the completed L2
journal. The final file readback was pending at this cap. See the
[completed L3 controls](#phase-6a-stock-runs-and-campaign).
[Stage 5D comparison](speed-ledger.md#d2-ctlmid-to-melody).

The partial L3 bank reopened from disk with SHA-256
`e495dd9fb4b19ae943d20e64f6bb3d87df2659bf5d64e19b7d6468ac97f7fbce`.
Physical sector 0's footer changed from `ffffffffffffffff` in the
re-enable checkpoint to `fefffffffffff0f0`. The bounded committed
directory parser rejects this active relocation footer. The file ID,
final directory records, final path, and cold file hash remain open.
The completed L3 controls are recorded under [Phase 6A](#phase-6a-stock-runs-and-campaign).
The matching initial L3 checkpoint archive has SHA-256
`cd6b976a00760a864eea64098fa7f9ad7e8ba1af3ba50e2433cfba2e85877883`.

The eligible archive candidates still are XHTML, WML, WMLC, WMLSC and
JPA after successful common reader preparation. The committed input
has no live HTML table, which makes HTML the lowest modeled final
destination. For JPA, Camera passes the specialized category gate, and
HTML's unconditional category gate leaves the reader preparation and
final archive readback open. Named PUT to Inbox is the common temporary
step. [Record sizes and forecast](openwave-jar-guest-save.md#directory-and-program-cost-model).

### What lets the storage queue advance

Native task `0x1DFC` enters the worker at `0x03B6EFBC`. It initially
waits for event `0x40` at `0x03B6EFCE`. Its ordinary loop calls the
queue receiver at `0x03B6EFDC`. The code at `0x00014C6C` waits on the
queue's own flag and peeks the front without removing it. Publication
increments the count at `0x03B71D78` and signals that queue at
`0x03B71E00`. The worker acknowledges through `0x03B71F14`
after the writer returns.

The re-enable input has 23 queued jobs and reclaim state 0 at
`0x031615B8`. Its saved `0x1DFC` stack and the stack after the 120-second
idle control are identical through the native return at `0x03B6F147`.
Both are in the mutex-release path of the free-space summation
`0x03B6DA30`. This is later than the initialization-event wait. At the
idle cap the current task was `0x1CBC` (Openwave) and the queue had
grown to 30. In the longer receive run, the scheduler eventually gave
the storage worker more execution while the provider slept inside
End-of-Body. The early idle cap alone cannot establish that PUT or a
file operation is required to resume progress.

The nine-minute settle slices ran the same query and native sleep
without a file operation. Around the 10,000th quantum the worker's saved
frame was still at the same free-space release. Both queues grew to 51
before the first committed NOR operation. The worker then resumed and
both queues shrank. Stock ended with 30 jobs after
148 NOR operations. Timing-modified settle ended with 29 jobs after
1,438 NOR operations. The short idle control had stopped before the
worker resumed. No file creation or event injection was required for
the later progress. Neither slice reached the five-query idle gate.

The campaign also offers a separately labelled `--kick-native-wait`
control. After three busy checks it calls the provider's original
synchronous storage wait at `0x03B30D42` once, without creating a file
or writing an event flag. In the six-minute stock control, it recorded
22 acknowledgements and 1,172 NOR operations before capping inside
that wait at quantum 17,593, with 29 jobs left. It confirmed another
way to let the worker progress. The ordinary idle slices also advanced,
and the control did not establish an advantage at comparable guest
work. See the [settling campaign and host timing](openwave-jar-guest-save.md#settling-campaign).

The harness exercises the file-provider API. IrDA IAS discovery, TinyTP,
OBEX CONNECT/Target negotiation, SETPATH and wire-level responses still
need a separate transport run. See the [run cost and equivalence
evidence](openwave-jar-guest-save.md#phase-5-scheduled-storage).


## Phase 6A static predictions

Named PUT can store archive bytes under the XHTML, WML, WMLC, WMLSC and
JPA types if the original filesystem operations succeed. The peer supplies
the stem and selects a directory from the firmware's provider tree. The
provider's suffix and optional Type match selects the media, and firmware
builds the canonical name. The candidate storage destinations are HTML
for the four document types and Camera for JPA. These are static
predictions for TH42V-3EALRU1. Complete byte preservation, cold readback
and the final provider status for these cases still need a run.

### S0a. Closed file and shared reader

End-of-Body closes the PUT handle at `0x02EF5568`, then gets the stored
object information at `0x02EF5584`. The provider packages the file ID
and input kind 2 at `0x02EF559A–0x02EF55A0` for the validator at
`0x03C365D8`. For selectors 30 and 43–46, `0x03C36706` calls
`0x03C34AEE` before the byte switch at `0x03C3671C`. Kind 2 uses
the Album-managed file-ID reader at `0x03C34A26`. It must:

1. Obtain a read handle for the staged ID through `0x03C4395C` at
   `0x03C34A3E`. That wrapper can reuse a matching reader through
   `0x03C4648E` or open read-only through `0x03B2DCC8` at
   `0x03C43976`.
2. Get file information through `0x03C45096 → 0x03B1B068` and save its
   size at `0x03C450B0`.
3. Allocate a 2,048-byte reader buffer at `0x03C34A56`.
4. Get a zero return from the initial read at
   `0x03C34A70 → 0x03C44512 → 0x03B2E53E`. The lower reader clamps
   the request to the remaining bytes at `0x03B2E58C–0x03B2E596`.
   Preparation records the returned count at `0x03C34AD4–0x03C34AD6`.

Neither the common reader nor these five dispatch entries tests that
the size or returned count is positive. The five entries go straight to
`0x03C3681C`, set acceptance 1 and return zero after reader cleanup
at `0x03C36828`. The actual result for an empty object can still
depend on the earlier create, close and filesystem calls. For a readable
305-byte `FX.XHTML`, the initial request is capped at 305 bytes. The branch
has no requirement for a recognized header, an XHTML signature or a
full 2,048-byte read. The later named PUT property call to `0x03C36834`
is guarded by selector 24 (GIF) at `0x02EF55D6–0x02EF55F2`.
Selector 30 has its own property-table entry returning 4 at `0x03C36922`,
and 43–46 are outside that table. None of those property cases runs
in the five named PUT candidates.

If reader preparation returns zero, the validator returns 1 via
`0x03C3670C → 0x03C36624`. The provider requires both a zero validator
return and acceptance byte 1. Failure deletes the staged ID at
`0x02EF55C2` and sets status `0x4F`. A fresh `FX.XHTML` also needs
an admissible name and Length, a writable HTML row, a usable Inbox
object containing all 305 accepted bytes, and a successful category-30
move to an available final name.

### S0b. Native category gate

The byte switch at `0x03C41DA0` dispatches the category from
`0x03C41D90`. The result is 1 at `0x03C41E3E` for the following cases.

| Category | Media accepted by this gate | Branch |
| ---: | --- | --- |
| 5 (Melody) | 0, 2, 3, 4, 5, 6, 7 | `0x03C41E0E` |
| 12 (Camera) | 15 and 24. JPA is 24 and passes. | `0x03C41DCC` |
| 28 (Java) | Unconditional over the media operand | `0x03C41E3E` |
| 30 (HTML) | Unconditional over the media operand. XHTML is 37 and passes. | `0x03C41E3E` |

This gate only admits a category and media combination. The selected
row, earlier validator and actual filesystem move impose their own
requirements. The re-enable archive has one enabled callback in the
five slots at `0x033BA7F4`. It is `0x03B025BD` (Thumb), category 28,
media wildcard 34. The checks at `0x03C42D16–0x03C42D2A` keep it
out of the HTML and Camera moves. The inspected receive and close paths
for those moves contain no call to the Openwave installer at
`0x03EC6FC0`. The predictions still use both visit counters as a
run-time check.

### S0c. Declared lengths, storage checks and filenames

The 32-bit little-endian value at row +`0x4C` is an inclusive ceiling
in bytes on the declared object Length. The unsigned comparison at
`0x02EF518A–0x02EF5198` skips a zero ceiling. A Length above a nonzero
ceiling returns `0x4D` before path preparation or Inbox creation. The
exact image uses a nonzero ceiling in all 74 rows.

| Zero-based rows at `0x02F01EF4` | Ceiling bytes | 305 B | 108,981 B | 112,211 B |
| --- | ---: | --- | --- | --- |
| 26 | 256 | Over | Over | Over |
| 31 | 2,048 | Fits | Over | Over |
| 63 | 10,240 | Fits | Over | Over |
| 27–28, 64, 71 | 51,200 | Fits | Over | Over |
| 0–11 | 98,304 | Fits | Over | Over |
| 32–37 | 122,880 | Fits | Fits | Fits |
| 12–25 | 153,600 | Fits | Fits | Fits |
| 29–30 | 245,760 | Fits | Fits | Fits |
| 65–70, 72–73 | 262,144 | Fits | Fits | Fits |
| 38–62 | 307,200 | Fits | Fits | Fits |

These results cover the Length field only. For example, row 38 has its
own close-stage bound and the MP4 family in rows 39–62 is denied in named
open independently of Length. The provider passes flag words `0xE000`
at `0x02EF51BE–0x02EF51E0` and does not pass the declared body length
to the Inbox creator. The new-file path's capacity check at
`0x03B2D94C–0x03B2D954` asks `0x03B72D38` to account for `0x4C` (76)
bytes of directory metadata. That helper checks projected usage against
configured capacity in the folder and its ancestors. The creator must
also find a free logical record at `0x03B2D980–0x03B2D9A6`. There is no
whole-body free-space reservation at named open. When Body grows the
object, `0x03B2E364–0x03B2E374` checks the added bytes through the same
capacity helper. A successful Length check by itself does not establish
that the write can finish.

The scan at `0x02EF3D2C` finds the last dot and a nonempty suffix.
A name without a dot and recognized suffix supplies no eligible row.
`0x02EF3ECC` temporarily NUL-terminates the stem at that dot and
restores it after the lookup. Suffix matching at `0x02EFAC18` folds
ASCII lowercase. The stem is copied in its supplied case, apart from
the substitutions in `0x03C41792`. That routine changes each of
`* / . ? " : , \ > < ; |` to `-` and leaves the other bytes alone.
An embedded stem dot is therefore sanitized. Letters, digits, spaces,
hyphens and underscores pass unchanged. The provider and Album
routine supply no general ASCII allowlist or normalization of other
encodings for this path.

`0x03C417E6–0x03C417EC` accepts a stem up to 41 bytes. The filesystem
component check at `0x03B7369E` caps the final basename including
the canonical suffix at 45 bytes. The effective maxima are 39 bytes
for XHTML and WMLSC, 40 for WMLC, and 41 for WML and JPA. The builder's
length check admits an empty stem. No result for a bare `.XHTML`
basename is inferred from that check alone.

### S0d. Unchecked rows for a large archive

XHTML, WML, WMLC and WMLSC tie at 262,144 bytes. Each fits the
108,981-byte GulosTale archive and the 112,211-byte comparison length.
JPA is next at 51,200 bytes and cannot admit either larger Length.
All five allow 305 bytes. C7 chooses XHTML because it keeps the name
format, selector and destination the same as the small C2 control.

### S0e. Directory selection, empty folders and collisions

The provider's initializer stores index 0 at `0x02EF434C`, and the
root-reset entry does the same at `0x02EF4452`. Named directory
navigation at `0x02EF4458` calls `0x02EF3D58`, which walks the
selected row's first-child field at +`0x48` and its siblings at
+`0x44`, matching the name and length. It writes the matched index at
`0x02EF446E`. The up entry writes the parent from row +`0x40`
at `0x02EF45BA`. The global current index is the word at
`0x033A9EAC`. The row accessor at `0x02EF57D8` bounds the unsigned
index by the count and computes `base + 0x54 * index`. Named open at
`0x02EF5130–0x02EF5150` then requires access `RW` or `RWD` at
row +`0x4C`, returning `0x43` for an access mismatch. This code
assumes a valid current row. It does not add another null-row check
after the accessor.

The retained re-enable archive starts at index 0. Its 28 rows at
`0x03036320` include HTML (4, category 30), Melody (6, category 5),
Recorded Melody (7, category 4), Image (12, category 9), Camera
(15, category 12), and Java (16, category 28), all `RW`. Inbox has
no provider row. Committed parent index 679 has `/UD/HTML` at byte
offset 2,852, child table logical 710, and count zero. The folder
exists and its file table has no live allocation. The rename can
add its first entry. A missing parent would instead cause filesystem
lookup to return `0x10003479` at `0x03B72FB8`. The rename propagates
that error and the provider maps it to `0x50` and deletes the Inbox
object. The move path has no missing-parent directory creation.

The initial path preparation uses `0x03C45BF8` to look up the
final canonical destination. Its zero return means an existing
target. `0x02EF3F5E` returns zero to named open, which then takes the
`0x43` edge at `0x02EF51AA`. The final-name collision in C5 therefore
stops before creation. If a target first appears after that lookup,
`0x03B30796–0x03B307BA` returns `0x10003467` on the no-replacement
rename. The Album conversion at `0x03C412CE` returns 5 and the provider
converts 5 to `0x43` after cleanup at `0x02EF56BE`. These edges
preserve the existing final file and generate no alternate basename.

### S0f. Browser lookup after storage

The archive storage predictions use native EOF and cold NOR as the
persistence checks. The later [Task E lookup](openwave-jar-guest-save.md#task-e-openwave-lookup)
confirmed that both absolute URL forms reach the C2 file. The relative
URL missed after the browser selected the ROM HTML root.

### S0g. Campaign predictions

Use the original 74-row provider and stock NOR timing. Omit the optional
Type header for these cases so each name chooses its first matching row.
Start from the retained re-enable directory records with free metadata and
payload capacity and no pre-existing test name unless specified. Statuses
are provider bytes. A success prediction assumes a fully accepted Body,
successful close, and completed storage work. Verify an accepted file by
native readback through EOF and by SHA-256 after a cold NOR reopen. For
an ordinary-file result also require zero visits to `0x03EC6FC0` and
`0x03B025BC`.

| Case | Expected provider status and check | Expected final path or cleanup | Confidence and reason |
| --- | --- | --- | --- |
| C1 · `CTL3.MID`, 192-byte factory MIDI, Melody | `0x20`, selector 5 → `0x03B4DA72` | `/UD/SOUND/MELO/CTL3.MID` | High for the guest branch. The L3 controls completed with this check and move, and the separate CTL3.MID probe reached cached readback. |
| C2 · `FX.XHTML`, 305-byte archive, HTML | `0x20`, selector 43 → `0x03C3681C` after reader setup | `/UD/HTML/FX.XHTML` | High for the code path. The size and category gates pass, the directory exists, and the selector applies no XHTML format check. |
| C3a · `FX.WML`, 305-byte archive, HTML | `0x20`, selector 44 → `0x03C3681C` after reader setup | `/UD/HTML/FX.WML` | High for the code path. The WML selector uses the same acceptance branch. |
| C3b · `FX.WMLC`, 305-byte archive, HTML | `0x20`, selector 45 → `0x03C3681C` after reader setup | `/UD/HTML/FX.WMLC` | High for the code path. The compiled WML selector uses the same acceptance branch. |
| C3c · `FX.WMLSC`, 305-byte archive, HTML | `0x20`, selector 46 → `0x03C3681C` after reader setup | `/UD/HTML/FX.WMLSC` | High for the code path. The compiled WMLScript selector uses the same acceptance branch. |
| C3d · `FX.JPA`, 305-byte archive, Camera | `0x20`, selector 30 → `0x03C3681C` after reader setup | `/UD/PHO/CAM/FX.JPA` | High for the type gate and close branch, medium for completion. Camera admits media 24. The Album move still has ordinary metadata work to complete. |
| C4a · `FX.MID`, 305-byte archive, Melody | `0x4F`, selector 5 → `0x03B4DA72` | Delete `/UD/INBOX/FX.MID` | High. The ZIP signature fails the MIDI header check. |
| C4b · `FX.GIF`, 305-byte archive, Image | `0x4F`, selector 24 → `0x03C351B6` | Delete `/UD/INBOX/FX.GIF` | High. The ZIP signature fails GIF87a/GIF89a before the second property check. |
| C4c · `FX.AMR`, 305-byte archive, Recorded Melody | `0x4F`, selector 2 → `0x03C35DC6` | Delete `/UD/INBOX/FX.AMR` | High. The length passes and the body fails the narrowband AMR signature. |
| C5 · Repeat C2 after its file is committed | `0x43` at named open, with no close selector reached | Preserve the first `/UD/HTML/FX.XHTML`. No new Inbox object. | High. A successful final-name lookup rejects the new open. If a rival creates the target after preflight, the later no-replacement rename also returns `0x43` and deletes the new Inbox object. |
| C6 · Optional `FX.JAR`, 305-byte archive, Java | Expect `0x4F`, selector 40 → `0x03CF0B00` → `0x03B0264E`. If Java accepts, expect `0x20` and the category-28 callback. | Expected Inbox deletion. If accepted, `/UD/JAVA/FX.JAR` reaches the Java notification before any claim about final installation. | Medium for rejection. The fixture has a manifest version and README with no MIDlet entry or suite attributes. The precise Java acceptance result remains open. |
| C7 · `FX.XHTML`, 108,981-byte GulosTale archive, HTML | `0x20`, selector 43 → `0x03C3681C` after reader setup | `/UD/HTML/FX.XHTML` in a fresh case | High for the row ceiling and close branch, medium for completion. The length fits and the selector checks reader setup. Total file growth, durable readback and reclamation time remain open. |

C7 uses XHTML to hold the type and destination constant with C2. WML,
WMLC and WMLSC have the same ceiling. Run C7 against a fresh case so C5's
occupied-name result stays distinct. Image and Recorded Melody give C4
writable destinations that admit GIF and AMR. C6 stays optional and
installer-linked. C5 tests early rejection with an already committed
target. A late collision is a separate condition.

The image and input archive hashes were checked during static table
decoding. Fixture inspection used the original 305-byte ZIP members and
the factory GulosTale bytes at raw offsets `[0x9EDFBE, 0xA08973)`.
The archived RAM and NOR overlays were read without advancing the
emulator. The [campaign copy](../../../scripts/ot756_campaign/predictions.md)
records the same predictions.

## Phase 6A stock runs and campaign

The two L3 Melody controls used stock NOR timing with a 2,000-instruction,
four-tick runtime epoch. CTL.MID repeated the completed L2 operation count.
CTL2.MID began from CTL.MID's finished archive with queue 0 and reclaim state
5. Both accepted three 64-byte Body calls, returned `0x20`, and ran the
selector-5 validator and category-5 move once each. The native lookup, EOF read,
and independent cold NOR backing agreed with the 192-byte factory MIDI at both
final IDs. Neither run visited `0x03EC6FC0` or `0x03B025BC`.

| Receive | Final path ID | Completed NOR operations | Cumulative wall seconds |
| --- | --- | ---: | ---: |
| CTL.MID | `0x80000674` | 50,162 | 2,927.05 |
| CTL2.MID | `0x80000677` | 39,629 | 1,671.03 |

The receipts journal call order and busy bytes without timestamps per call.
The checkpoint journal, earlier L3 live samples, and supplied 60-second
heartbeat observations bound the timeline below. The retained campaign
directory contains the archives and JSON receipts. Standalone heartbeat
logs with the original timestamps were unavailable there. Ranges and
estimates indicate the resolution of the evidence.

| Milestone | CTL.MID NOR operations / cumulative wall seconds | CTL2.MID NOR operations / wall seconds |
| --- | --- | --- |
| Provider returned after validation and move | After the 23,315-operation, 878.09 s checkpoint. At or before the 2,922.39 s checkpoint with End-of-Body already journaled. | About 1,300 / 120–180 s. A later heartbeat saw queue 10. |
| First observed drain to queue 1 | No isolated count or timestamp survives. It precedes the first observed queue 0. | About 11,800 / between provider return and final idle. |
| First observed drain to queue 0 | 11,970 / after the first 300 s slice and by 878.09 s. Reclaim was already 3. The move later requeued work. | About 14,000 during the post-return drain. The preceding End-of-Body also drains the initial stage to run validation. |
| Reclaim state 3 starts | At or before the first queue-0 sample at 11,970 / by 878.09 s. | About 14,000 / at the queue-0 part of the heartbeat sequence. |
| Reclaim state 3 ends | About 26,000 operations after entry, before the provider returned. | Near 39,600 / by 1,671.03 s. |
| Final idle | 50,162 / by 2,927.05 s, with queue 0 and reclaim 5. | 39,629 / by 1,671.03 s, with queue 0 and reclaim 5. |

The ownership counters count admitted NOR-poll yields. Their sums exceed
each run's completed-operation count by three, so they cannot be treated as
exact per-phase program counts.

| Receive | `1DFC` R6=1 / R6=2 | `1FFC` R6=1 / R6=2 / R6=0 |
| --- | ---: | ---: |
| CTL.MID | 5,283 / 17,982 | 239 / 26,656 / 5 |
| CTL2.MID | 4,476 / 8,112 | 175 / 26,864 / 5 |

The storage worker `1DFC` services queued records. Its threshold branch at
`0x03B6F0FE–0x03B6F0B6` compares the original free-space sum from
`0x03B6DA30(0)` against descriptor `+0x10` (204,800 bytes in the recorded
geometry) and raises event 8 when below the watermark and no request is
outstanding. It can re-arm the request at `0x03B6F132–0x03B6F166` after the
collector reaches idle. The `1FFC` service checks event 8 at
`0x03B5CDB2–0x03B5CDC4` and calls `0x03B35872(1)`. The binary also has a
synchronous free-space caller at `0x03B35766` passing 0. The state stores to
`0x031615B8` are `0x03B3587A` (1), `0x03B35960` (2),
`0x03B3597E` (3, copy), `0x03B35CCC` (4, finalize), and `0x03B35DA8`
(5, idle). The no-candidate exit stores 5 at `0x03B3592C`. The warm control's
long queue-zero interval and the owner counts place the repeated collection
on `1FFC`. Exact task-by-phase operation counts are unavailable from
these receipt totals.

Original status polling at `0x03B35174` reads the two independent busy
bits. Bit 0 reports a collector state other than 0, 5 or 6 and bit 1
reports queued work. It does not raise event 8 or write the collector state.
The harness sleeps through `0x03B7C0E8(100)` between busy queries, which lets
the original scheduler run either task. These observations establish the
request gate and recurrence. They do not quantify the timing difference of
changing how often the harness polls.

### Early lookup and readback

A single short stock L3 replay took CTL.MID's finished archive and sent
factory MIDI as CTL3.MID. The provider returned at 124.17 s with
1,325 completed halfword programs, ten queued jobs, reclaim state 5 and
both selector-5 events for ID `0x80000677`. Immediately afterward the
original reader looked up the final pathname, opened it, returned 192
matching bytes and returned zero bytes on the next read. Close completed
by 125.11 s. The queue and NOR counters had not advanced, and inspection
of the committed NOR at provider return did not find the final directory
entry. This demonstrates cached visibility with queued writes. Its source
and readback SHA-256 were
`b0be6943c5f517784959eb2eb0fe8ffa42e97e4e070451c9c20a44fc2acf0a9c`.

Lookup at `0x03B31578`, open through `0x03B2D6B0` and read at
`0x03B2E53E` acquire filesystem mutex `0x0316084C`. The contended
path links the waiter at mutex +4 and sleeps at `0x03B7FA82`.
Reclaim state 3 alone says nothing about ownership of this mutex.
The short replay saw no wait and stayed in reclaim state 5 throughout
readback. Whether a read waits while reclamation is active remains
unmeasured. The campaign records that original mutex path and falls
back to an idle read if an early call waits or disagrees.

### Phase 6A campaign harness

The [campaign command](../../../scripts/audit_ot756_provider_receive.py)
accepts `campaign FINISHED.ppst OUT --plan|--smoke|--run`. Use the finished
CTL.MID checkpoint with its sibling profile. Quick mode attempts cached
readback after native provider return. Durable mode additionally waits for
queue 0 and reclaim 5, checks the exact committed directory record and
opens the persisted NOR through a fresh owner. C2 and C7 always take the
durable path. C5 starts from matching durable C2 and checks that an open
return of `0x43` preserves C2's ID and bytes. Negative cases check the
Inbox deletion and absence at the final path. Java visits are recorded
separately. [Campaign predictions](../../../scripts/ot756_campaign/predictions.md)
and [cost model](openwave-jar-guest-save.md#phase-6a-cost-refit).

On Windows, the [PowerShell launcher](../../../scripts/ot756_campaign/run_archive_receive_l3.ps1)
runs the full remaining matrix in durable mode, including C7 and the
installer-linked C6 comparator. It starts C2 first, preserves terminal
receipts and resumes capped cases in the same output directory. C5 still
depends on a matching durable C2. Pass `-Checkpoint`, `-OutputDirectory`
and `-Firmware`, or set `OT756_FIRMWARE`. Use `-Plan` to inspect the cases
without executing the guest. `-IncludeControl` adds the optional C1 rerun.
Resume with the same checkout revision, checkpoint and case options.

For the Task E handoff, pass `-RetainedCampaign` with the old completed
campaign directory and a separate `-OutputDirectory`. The launcher checks
the old C2 archive and journal hashes, then copies the pair and resumes
at the saved post-provider drain. The recovered C2 reads through EOF and
reopens cold NOR before it publishes `C2/finished.ppst` and its profile.
C5 starts from that snapshot and checks the original bytes, file ID and
committed file record after the duplicate is refused. Choose `-C2C5`
without `-RetainedCampaign` to start just those two cases from CTL.MID.
Both forms support `-Plan`.

**Confirmed.** The first recovery at `2202a88` matched the C2 native
readback and Inbox absence. It completed zero additional NOR operations
and left no disposable disk backing. The retained recovery checkpoint
contains the exact C2 archive. The firmware baseline used by cold reopen
has no C2 entry, so the cold proof failed and C5 stayed blocked. The revised
launcher materializes the snapshot's committed NOR in each durable case's
new backing before native calls. This also covers C5 when the duplicate is
rejected without a write. Cold verification still reopens the disk backing
and compares it with the live committed array. Retry into a new output
directory to preserve the failed recovery receipts.

The `C2_C5_L3_HANDOFF_RETRY` run at `fcbf77f` produced two durable
matches. C2 returned the complete 305-byte archive from native EOF and
cold NOR at `/UD/HTML/FX.XHTML`, ID `0x80000677`. Its finished checkpoint
SHA-256 is `71aacd868b2574d8e13d7390b5c5594a6d5524429e78f8e1e3c8281c0f38b376`.
C5 returned `0x43` with no open handle and no Body call. The duplicate
was prepared with a different payload hash. C5 preserved the original
bytes, ID, directory record and full committed NOR bank, with zero NOR
operations, zero installer visits and no Inbox result. This covers the
occupied name at preflight. A name appearing after preflight remains a
separate untested race.

### Task D ledger interpretation

**Confirmed.** The full L3 campaign at revision `c24789b` completed from
the finished CTL.MID checkpoint (SHA-256
`97c7d02866f2c7cac7ce327c404aa4b39b8b170237adcbda5da42cf96fa700a0`).
All ten started cases accepted all Body bytes and reached End-of-Body,
then queue 0 and reclaim state 5. Every provider status and recorded
check matched its prediction. The first ledger marked the ten started
cases `MISMATCH` after the same Inbox absence check and recorded C5 as
`BLOCKED`. The recovery ledger repeated those labels for C2 and C5
because of the missing backing. The final handoff ledger records durable
`MATCH` for both cases.
The full run supersedes the `b2c9920` smoke, which capped after 64 operations
with shortened bodies. C1 was omitted because the two factory MIDI
controls already completed. [Original case predictions](../../../scripts/ot756_campaign/predictions.md).

| Case | Predicted and observed provider result | Independent result from the final NOR backing |
| --- | --- | --- |
| C2 | `0x20`, selector 43, category 30 move | `/UD/HTML/FX.XHTML`, all 305 bytes |
| C4a | `0x4F`, selector 5 and MIDI check, Inbox deleted | No `FX.MID` in Inbox or Melody |
| C4b | `0x4F`, selector 24 and GIF check, Inbox deleted | No `FX.GIF` in Inbox or Image |
| C4c | `0x4F`, selector 2 and AMR check, Inbox deleted | No `FX.AMR` in Inbox or Recorded Melody |
| C3a | `0x20`, selector 44, category 30 move | `/UD/HTML/FX.WML`, all 305 bytes |
| C3b | `0x20`, selector 45, category 30 move | `/UD/HTML/FX.WMLC`, all 305 bytes |
| C3c | `0x20`, selector 46, category 30 move | `/UD/HTML/FX.WMLSC`, all 305 bytes |
| C3d | `0x20`, selector 30, category 12 move | `/UD/PHO/CAM/FX.JPA`, all 305 bytes |
| C5 | Predicted `0x43` at open, with C2 unchanged | Blocked in this full run. The handoff retry later verified the prediction and matched the original cold NOR bank. |
| C7 | `0x20`, selector 43, category 30 move. All 1,703 Body calls fully accepted, including the final 53 bytes. | `/UD/HTML/FX.XHTML`, all 108,981 bytes in the separate resumed run. This is the baseline for the [same-payload H3 comparison](openwave-jar-guest-save.md#gulostale-cold-nor-comparison). |
| C6 | Predicted rejection occurred. `0x4F`, selector 40, `0x03CF0B00` and `0x03B0264E`, Inbox deleted. | No `FX.JAR` in Inbox or Java |
| H1 | **Confirmed in L3.** `0x20`, selector 43, acceptance 1, category 30, zero Java visits. | All 644 bytes at `/UD/HTML/Hello.XHTML`, ID `0x80000677`. |
| H2 | **Confirmed in L3.** `0x20`, selector 40, acceptance 1, category 28, `0x5318`, JBlend success event for app 3. | Native move to `/UD/JAVA/017E1E50.JAR`. At cutoff, cold NOR still held the exact staged `/UD/INBOX/Hello.JAR`. **Unknown** after a full drain. |

**Confirmed.** For the six accepted cases, the original reader reached
lookup, open, read through EOF and close. The code verifies bytes and EOF
before calling the Inbox lookup that raised the recorded error. The
receipts retain call completion markers. The review rehashed the bytes
from the separately reopened final NOR files and compared them
byte for byte with each original fixture. The 305-byte archive SHA-256 is
`89ad9a1af450e0595787b4921e9a62de39e075566246b3954aa7b6325aa97d34`.
The GulosTale SHA-256 is
`b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`.
The accepted records use ID `0x80000677` in their separate copies of the
checkpoint. No tested name remained in Inbox, and both Java visit
counters stayed zero in every started case. C6 reached the separate
suite check and rejected before the installer notification.

### L3 Hello controls

**Confirmed.** Both cases started from independent copies of finished
CTL.MID, used the runtime-default epoch policy and stock NOR timing, and
called the original provider with no Type header. The harness placed the
session in the chosen provider directory. H2 used index 16, category 28.
Both sent the exact 644-byte Phase 7 fixture. Its manifest and SHA-256 are
in the [Task H ledger](task-h-ledger.md).

H1 settled in 390.393 s with 3,712 completed NOR operations and zero
collection. The original reader and a separate cold NOR reopen matched
all 644 bytes through EOF, and Inbox was clear. The typed host bridge
used 1,498 operations from the same checkpoint, also without collection.
Both allocated ID `0x80000677`, including the same high-bit ID class.
The named PUT used 2,214 more operations. There were zero visits to
`0x03EC6FC0` and `0x03B025BC`.

H2 named open published `/UD/INBOX/Hello.JAR`. Selector 40 reached
`0x03CF0B00 → 0x03B0264E`. The staged archive open and parse each
returned 1. The suite-property check returned 0 at `0x03B02978`.
The Java acceptance return at `0x03C366B6` was 1. At `0x02EF55B4`
the provider's validator returned 0 and the acceptance byte was 1.
End-of-Body returned 0 with status `0x20`.

The simpler explanation for the changed basename is the original suite
validator's rename. It formats the suite identity at `0x03B02A76` and
calls the filesystem rename at `0x03B02ACC` before End-of-Body enters the
category-28 move. The identity for the observed name and vendor is
`017E1E50`. The move publication at `0x03C44234` named both paths
`/UD/INBOX/017E1E50.JAR` and `/UD/JAVA/017E1E50.JAR`. The move kept
file ID `0x80000677`.

`0x03B025BC` ran once. The call at `0x03B025EC` sent `0x5318` to
native module `0x5002` on channel 90, with category 28, media 36 and that
file ID. JBlend entered `0x03B012AC` about 0.05 s after the send site,
called the registry writer for app ID 3, emitted success event `0x86`
and returned about 12.95 s after the send. The callback and End-of-Body
then returned. There were zero visits to the Openwave archive entry
`0x03EC6FC0`.

**Unknown.** The run stopped at the observed completion with 13 queued
storage jobs and 1,551 NOR operations completed. Reopening that NOR backing
showed the original Inbox name with all 644 bytes and the same ID. The
Java pathname and registration had been observed in the running firmware.
A settled cold NOR reopen and catalogue read would establish their
persistence. A paired JAD/JAR receive requires its own control.

#### Why the ledger reports MISMATCH

**Confirmed.** For all ten started cases the first negative lookup
returned `0x10003462` with ID `0xFFFFFFFF`. On the internal-volume branch
the native file resolver `0x03B72F48` returns this code at
`0x03B730A4` when the table is empty or its name scan finds no match.
The resolver takes a separate error branch when the parent is missing.
The metadata lookup at `0x03B314F6` propagates the result and sets the
invalid ID at `0x03B31502`. The original harness recognized only
`0x10003465` with that ID. The current checker accepts either absence
status with the invalid ID. The original exception prevented
publication of the readback fields and `finished.ppst`.
[Native path branches](native-filesystem-path-audit.md) and
[campaign checker](../../../scripts/ot756_campaign/receive_campaign.py).

The original harness had two more receipt checks to correct.
The End-of-Body rejection branch at `0x02EF55C0–0x02EF55CC` deletes the
object and returns 1 with provider status `0x4F`. The old harness expected a
zero return for every case. Its acceptance hook also missed the caller's
low stack. The checkpoint records SP `0x00036B90`, and the native caller
passes SP-relative storage at `0x02EF55A4–0x02EF55B0` while that hook
accepted only `0x03000000–0x033FFFFF`. The accepted paths reached the
original acceptance store at `0x03C3681E` and completed the move. The
original receipts lack the literal byte. The corrected observer reads
the caller's stack at `0x02EF55B4` for new transfers. In recovery, C2
has already passed that caller's byte-equals-one check. Its new receipt
labels the value inferred from the preserved check and move evidence.

#### Route and next gate

**Confirmed.** Under the native provider callbacks, the tested XHTML,
WML, WMLC and WMLSC rows in HTML and JPA in Camera preserved complete
archive bytes as ordinary guest files. The firmware maps the selected
session directory to the folder, derives type and canonical suffix from
the received name, and retains the sanitized peer stem. The harness
selected a native directory row directly and omitted the optional
`Type` header. The durable C2 receipt satisfies the storage gate for
Task E. The five tested provider paths answer the archive-storage
question at the native callback level.

**Confirmed.** Task E was warranted and is complete. It returned the
same 305-byte C2 archive from `file:/UD/HTML/FX.XHTML` and
`file:/UD/HTML/FX`. Both requests opened
`/UD/HTML/FX.XHTML` and returned status 200, class 26 and `text/html`.
The relative `file://FX.XHTML` searched `/SDM/HTML` and returned no body
after the absent `/UD/HTML/TEST.XHTML` selected the ROM root.
The factory XHTML control matched its ROM bytes. All four lookups
completed with zero NOR operations. A separate native navigation
compiled the C2 body and dispatched it as class 16. The corrected
retry passed the former unmapped-read site and ended on the infrared
activation warning in both cases. The first keypad run dismissed the
warning and timed out on the Openwave splash. The readiness retry confirmed
the native initialization reply and GUI readiness before WAP. It reached
the same GPRS-unavailable screen in both cases. The v7 retries opened
the Go To URL form and its native text editor, view 481, in both cases.
The probe was waiting for view 346 and stopped before typing.

**Confirmed.** The complete `C2_ACTIVE_WAP_L3_EDITOR_FINAL` retry used
independent copies of the C2-derived editor checkpoint. Both URLs were
entered and submitted exactly. The active Go To URL handler rejected
both at `0x03F36CF0` before target lookup, document dispatch or a Java
boundary visit. Both final captures show the same invalid-input
message. This closes the active Go To URL route for the two tested
addresses. **Confirmed.** In LOCAL_7, stock Select on the controlled
XHTML fixture opened the exact C2 file and the ROM control. Openwave
painted the ROM Tips page and displayed ZIP fragments from C2 as text.
Neither case recorded a rejection or Java boundary visit.
[Foreground local-link results](openwave-file-access.md#foreground-local-link-results).
**Unknown.** Optical IrDA, the post-preflight name collision and size
or capacity beyond C7 remain unmeasured. A transport-level claim would
require a stock receive over optical IrDA with directory selection and
an independent cold readback. The completed C2 check already answers the
browser-lookup question.
[Phase 4 decision gate](openwave-jar-guest-save.md#phase-4-decision-gate)
and [full editor-checkpoint retry](openwave-jar-guest-save.md#full-editor-checkpoint-retry).

Keep the original `ARCHIVE_L3_DURABLE` manifest, ledger, per-case
receipts, worker logs, rolling checkpoints and NOR backings. The final
C7 backing is `resume-1.nv`. The other started cases use `scratch.nv`.
**Confirmed.** The offline L2/L3 comparison found the same CTL.MID
path, ID, payload and monitored close and move behavior. The raw banks
differ in six sectors. **Unknown.** The comparator could not decode five
unrelated payloads, leaving the broader logical differences unclassified. Keep both
original banks for any later logical comparison. This review used
retained artifacts and the read-only comparison script.
[Campaign storage costs](openwave-jar-guest-save.md#full-l3-archive-costs).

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
