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
