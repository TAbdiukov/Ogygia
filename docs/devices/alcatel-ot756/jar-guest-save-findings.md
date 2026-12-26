# OT-756 JAR preservation as an ordinary guest file

Can original TH42V-3EALRU1 keep an entire JAR or ZIP under a sender-chosen
or explicitly requested basename as an ordinary guest file without entering
Java installation? The answer depends on who supplies the copy or receive
action. The tested firmware SHA-256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

[Outbound file attachment through an Openwave form](openwave-upload-route-findings.md)

## 1. An explicit native save works

The synchronous Openwave resource wrapper `0x03EF0614` retrieved the bytes
without navigating to the JAR. The harness supplied a destination to original
native file APIs. The settled Home run wrote all 108,981 GulosTale bytes to
`/UD/INBOX/GULOSAVE.BIN`, completed both storage drains, and matched the
source through EOF at ID `0x80000677`. The old receipt checker stopped before
publishing a backing. The verified readback was in the running instance.
[Factory archive receipt](openwave-jar-guest-save.md#factory-archive-through-eof).

The `WAPCOPY.ARC` receipt recorded a separate 305-byte copy at
`/UD/INBOX/WAPCOPY.ARC` (ID `0x80000677`, source ID `0x80000676`).
The source and copy matched by native EOF, hash and ZIP member CRC.
A duplicate exclusive create returned `0x10003467` and preserved the
existing file. Storage was still busy at readback.
[Custom-name and collision receipt](openwave-jar-guest-save.md#custom-extension-and-an-occupied-destination).

## 2. Stock guest-local initiation remains unknown

The search covered Openwave MIME and response dispatch, VM interfaces,
local resource callers, Save Items and Save As callbacks, OTA exits and
cleanup, Album copy and rename, and the Java manager's exposed actions.
Album rename keeps the original directory and extension. Its examined GUI
copy caller uses the image and sound routes. The ROM and retained traces
expose no stock action in this coverage that copies a guest-local JAR
to a new ordinary file under a chosen basename. Indirect callers,
unexamined settings, alternate producers and handset behavior remain open.
[Search coverage](openwave-jar-guest-save.md#what-starts-the-copy-in-the-rtos)
and [Album and Java management](openwave-jar-guest-save.md#media-album-and-java-management).

## 3. Stock named PUT routes

In L3, the original 74-row provider mapped the selected native directory to
a folder, derived media and canonical suffix from the sender's filename, and
preserved the sanitized stem. An emulated sender called the original provider
callbacks with its optional Type header omitted. Ordinary archive cases
recorded zero visits to the monitored Java archive and installer-notification
entries. [Named admission](java-obex-export.md#named-put-admission)
and [L3 receipts](java-obex-export.md#task-d-ledger-interpretation).

| Case | Status | Evidence and outcome |
| --- | --- | --- |
| C1 | Confirmed for MIDI controls | Optional full campaign row omitted. CTL.MID and CTL2.MID persisted in L3, and CTL3.MID showed cached EOF before the queued writes. [Controls](java-obex-export.md#phase-6a-stock-runs-and-campaign). |
| C2 | Confirmed | `0x20`. All 305 archive bytes cold at `/UD/HTML/FX.XHTML`. Durable handoff also matched native EOF. |
| C3a | Confirmed | `0x20`. All 305 bytes cold at `/UD/HTML/FX.WML`. |
| C3b | Confirmed | `0x20`. All 305 bytes cold at `/UD/HTML/FX.WMLC`. |
| C3c | Confirmed | `0x20`. All 305 bytes cold at `/UD/HTML/FX.WMLSC`. |
| C3d | Confirmed | `0x20`. All 305 bytes cold at `/UD/PHO/CAM/FX.JPA`. |
| C4a | Confirmed | `0x4F`. MIDI rejected the archive and cleaned up Inbox. |
| C4b | Confirmed | `0x4F`. GIF rejected the archive and cleaned up Inbox. |
| C4c | Confirmed | `0x4F`. AMR rejected the archive and cleaned up Inbox. |
| C5 | Confirmed | `0x43` at duplicate open. The durable retry preserved C2's bytes, ID, directory record and entire committed NOR bank. |
| C6 | Confirmed | `0x4F`. Java suite validation rejected this fixture. Inbox cleanup completed before the installer notification. |
| C7 | Confirmed | `0x20`. All 108,981 GulosTale bytes cold at `/UD/HTML/FX.XHTML` in a separate run. Two collections completed. |
| H1 | Confirmed in L3 | Same 644-byte MIDlet as H2 stored through selector 43 at `/UD/HTML/Hello.XHTML`, byte-exact after cold NOR reopen. Zero monitored Java visits. |
| H2 | Confirmed in L3 | Selector 40 accepted the same archive as `Hello.jar`. The validator chose the suite basename and the Java move and JBlend success event followed. Cold persistence after the queue drains remains unknown. |

The full ledger's ten `MISMATCH` labels came from a host absence check.
Native status and cold storage agreed with the predictions. The first C2
recovery lacked a disk backing. The corrected C2/C5 run reported
`DURABLE MATCH` for both.
[Receipt discrepancies](java-obex-export.md#why-the-ledger-reports-mismatch).

### C2 over OBEX File Transfer

This sequence is inferred from the TH42V-3EALRU1 firmware binary. No handset
or wire test has run it. The confirmed L3 C2 result starts at the provider
boundary, with the harness setting the directory index directly.

1. **Connect to File Transfer over IrDA.** Use the `OBEX` TinyTP service.
   Send OBEX CONNECT (`0x80`) with version `0x10`, flags `0x00`, the client's
   maximum packet size, and a Target header (`0x46`) containing the 16 bytes
   `F9 EC 7B C4 95 3C 11 D2 98 4E 52 54 00 DC 9E 09`
   (`F9EC7BC4-953C-11D2-984E-525400DC9E09`). Activation at `0x02EF8562`
   registers the Target from `0x02F047E8` through `0x02EF5E00`. The match at
   `0x02EF944E` selects the FTP service. Expect `0xA0` with a matching Who
   (`0x4A`) and a Connection ID (`0xCB`). Put that ID first in the headers
   of subsequent SETPATH and PUT packets.
2. **Select the existing HTML folder.** From the FTP root send SETPATH
   (`0x85`) twice, with flags `0x02` (no create, no backup) and constants
   `0x00`. Use Name `User Data` in the first request and `HTML` in the
   second, and wait for `0xA0` after each. The directory records at
   `0x02F03614` (stride `0x54`) give root `Alcatel ` (index 0, trailing
   space), child `User Data` (index 1), and its child `HTML` (index 4,
   category 30, native path `/UD/HTML`). The client starts at the root on
   fresh provider initialization (`0x02EF433A`) and sends the two child names.
   An explicit SETPATH to root uses the same flags and an empty Name
   header (`01 00 03`). The root handler at `0x02EF444C` writes index 0.
   For a named step, SETPATH handler `0x02EF38AE` reaches `0x02EF3D58`,
   which follows the first-child and next-sibling fields (`+0x48`, `+0x44`)
   and matches the decoded name. On success `0x02EF446E` stores the
   matching index in `0x033A9EAC`.
3. **PUT `FX.XHTML`.** Send a leaf Name (`0x01`) as big-endian UCS-2,
   terminated by `00 00` and with no BOM. Use this encoding for the
   SETPATH names as well. The converter at `0x02EF6030` supplies the
   provider with a NUL-terminated UTF-8 name. The complete Name header
   for C2 is `01 00 15 00 46 00 58 00 2E 00 58 00 48 00 54 00 4D 00 4C 00 00`.
   Include Length (`0xC3`), a 32-bit big-endian value, as `C3 00 00 01 31`
   for 305 bytes. The FTP front end at `0x02EF3CC0` rejects a missing or
   zero Length with `0x4B` (`0xCB` on the wire, Length Required). With valid
   headers, a PUT before SETPATH in a fresh session fails at the access
   check at `0x02EF5130–0x02EF5150`. The directory row's `+0x4C` must say
   `RW` or `RWD`. Root and `User Data` say `R`, so both return `0x43` before
   creating an Inbox object. `HTML` says `RW`.

   Omit Type to select XHTML row 65 by suffix as in C2. If supplied, Type
   (`0x42`) must include a trailing NUL and match a row for the `.XHTML`
   suffix. `0x02EF5756` checks the length including that NUL and compares
   the MIME case-insensitively. The two row strings are
   `application/xhtml+xml` (65) and `application/vnd.wap.xhtml+xml` (66).
   Both use media 37, close selector 43 and a 262,144-byte ceiling. A
   declared Length above the type row's `+0x4C` returns `0x4D` at
   `0x02EF5196`. A Type that matches neither XHTML row returns `0x4F`.

   Put Name and Length before the first Body header (`0x48`) in a
   nonfinal PUT (`0x02`). Send the archive bytes in order, keeping each
   packet, including headers, within the server's advertised limit. Wait
   for `0x90` Continue before sending each continuation. Use `0x82` with
   End-of-Body (`0x49`) for the last bytes. The body dispatcher recognizes
   both headers at `0x02EF9600` and streams their data to `0x02EF54AE`.

The registered adapter `0x02EF5E8C` forwards the event to `0x02EF5C50`.
Event `+0xA6 = 1` is a request, with `+0xA7` selecting CONNECT (1), PUT
(3) or SETPATH (6). PUT calls the named open at `0x02EF511A`. Outer event 5
completes an active PUT at `0x02EF3C3E`, reaching the provider end at
`0x02EF5528`. Event 2 advances the reply, 6 handles teardown and 7 handles
abort cleanup. For C2, selector 43 accepts the staged Inbox object for the
move to `/UD/HTML/FX.XHTML` without dispatching to the Java installer.

`0x02EF43DA` copies the provider status into the FTP reply. The terminal
reply adds bit `0x80` at `0x02EF9966`.

| Provider status | OBEX terminal reply | Meaning for this route |
| --- | --- | --- |
| `0x20` | `0xA0` | Success |
| `0x43` | `0xC3` | Forbidden, including a read-only folder or occupied destination name |
| `0x4D` | `0xCD` | Request entity too large |
| `0x4F` | `0xCF` | Unsupported Media Type, including a Type mismatch or close rejection |

The first handset test should record

- The handset firmware version, IrDA service, and full bidirectional OBEX
  trace, including Target, Who, Connection ID, packet limits, exact SETPATH
  Names, PUT headers, Body sizes and every reply.
- The retrieved file's name, folder, size and SHA-256 after a power cycle.
  Use the 305-byte C2 input with SHA-256
  `89ad9a1af450e0595787b4921e9a62de39e075566246b3954aa7b6325aa97d34`.
  Record any Java installer prompt or activity observable during receive.
- Separate controls with an unused name for PUT at the root, missing
  Length, oversized declared Length and an incompatible Type. Record
  each reply and any object left in Inbox or HTML.

## 4. Closed routes and remaining evidence

| Claim | Status | Evidence and remaining boundary |
| --- | --- | --- |
| Explicit GULOSAVE.BIN save and same-instance readback. | Confirmed | Full factory bytes through EOF and two idle drains. Fresh-boot persistence remains unknown for this receipt. [Factory save](openwave-jar-guest-save.md#factory-archive-through-eof). |
| Explicit WAPCOPY.ARC copy and duplicate refusal. | Confirmed | Separate native ID, exact readback and the original copy preserved at the collision. Cold persistence remains unknown for that busy receipt. [Custom extension](openwave-jar-guest-save.md#custom-extension-and-an-occupied-destination). |
| A stock guest-local initiator exists outside the searched coverage. | Unknown | The checked browser, VM, Album, Java manager and native message paths exposed no such action. [Initiator coverage](openwave-jar-guest-save.md#what-starts-the-copy-in-the-rtos). |
| The experimental host bridge can preserve XHTML archive bytes. | Confirmed in L3 | The 305-byte, 644-byte and 108,981-byte pairs each matched named PUT's cold bytes and exact file ID. H3 preserved the full GulosTale archive with 2,214 fewer operations outside collection and the same collector cost as C7. [GulosTale comparison](openwave-jar-guest-save.md#gulostale-cold-nor-comparison). |
| WMLScript cannot provide a byte-exact JAR save through the inspected interfaces. | Confirmed | `loadString` did not return the local JAR bytes. `go` reached Java navigation. The registered interfaces exposed no binary save primitive. [VM interfaces](openwave-wmlscript-file-access.md#registered-vm-interfaces) and [JAR routes](openwave-wmlscript-file-access.md#wmlscript-routes-to-local-jars). |
| Save As rejects a JAR response even with a custom filename. | Confirmed | The JAR content callback returned `-102` before creation. A typed MIDI control reached staging. [Stock saving](openwave-jar-guest-save.md#stock-handset-saving). |
| Java staging is unsuitable as an ordinary export route. | Inferred | The firmware chooses the temporary stem and can remove it at Openwave initialization or in installer cleanup. Persistence on every interrupted or rejected exit remains unknown. [Stage exits and sweep](openwave-jar-guest-save.md#t7-java-stage-exits-and-the-initialization-sweep). |
| Named OBEX GET blocks direct JAR/JAD export on the tested handler. | Confirmed | The native type check rejected both before storage resolution. GET for an independently stored alternate-suffix archive remains a separate question. [GET type check](java-obex-export.md#file-type-check). |
| Java OBEX PUT is installer-linked and unsuitable for ordinary preservation. | Confirmed | H2 posted `0x5318` and reached native installation success as app ID 3. C6 rejected the manifest-only control before the move. [Same-payload controls](java-obex-export.md#l3-hello-controls). |
| C2 can be looked up and painted through a stock link. | Confirmed | Both absolute lookups returned the exact bytes. Foreground stock Select painted ZIP fragments from C2 without a Java visit in the observation window. Go To URL rejected the tested addresses at the scheme check. [Lookup](openwave-jar-guest-save.md#task-e-openwave-lookup) and [LCD results](openwave-file-access.md#foreground-local-link-results). |
| Late name collisions, optical receive and physical handset behavior. | Unknown | C5 covered an occupied name at open. A concurrent name creation after preflight and an original over-the-air transaction need independent traces and cold readback. [Collision evidence](java-obex-export.md#s0e-directory-selection-empty-folders-and-collisions). |

## Reproduction and limits

Set `OT756_FIRMWARE` to the external image, add `src` to `PYTHONPATH`, and
use fresh disposable output directories with each original checkpoint and
its sibling profile. These commands describe the saved work and its
reproduction. This summary uses retained evidence only.

```text
python scripts/audit_ot756_provider_receive.py copy ADDRESS_ENTRY.ppst COPY_OUT --seconds 3600
python scripts/audit_ot756_provider_receive.py provider IR_REENABLE.ppst MIDI_L3 --directory Melody --epoch-policy runtime-default --seconds 900
python scripts/audit_ot756_provider_receive.py campaign MIDI_L3/finished.ppst RECEIVE_OUT --run --mode durable --include-large --include-java
python scripts/audit_ot756_openwave_lookup.py RECEIVE_OUT/C2/finished.ppst LOOKUP_OUT --firmware FW.bin
```

The `copy` command reproduces the scheduled WAPCOPY control. The original
GULOSAVE driver and both explicit-save receipts are identified in the
[validation notes](openwave-jar-guest-save.md#validation-scope). Resume a
capped provider run with its original inputs, options and `--resume`.
The archive campaign and Task E lookup use L3 with stock NOR and 2,000
instructions per 4 ticks. The historical paired copy trials used legacy
yields and 10,000 instructions per 32 ticks. Stock legacy runs are L1.
Adding `--fast-nor` made the paired legacy comparison L2.
[Reproduction details](openwave-jar-guest-save.md#reproduction)
and [lineage ledger](speed-ledger.md#observed-rates).

All receive results apply to one firmware image and the recorded native
directory selection and volume state. The emulated sender skipped IrDA
framing. The largest runtime XHTML witness is 108,981 bytes. The
262,144-byte HTML ceiling is a decoded Length gate, and available storage
still constrains completion. [Length and naming checks](java-obex-export.md#s0c-declared-lengths-storage-checks-and-filenames).

## Superseded readings

| Earlier reading | Correction |
| --- | --- |
| The early OBEX analysis stopped at header production or path preparation. | Named PUT has distinct open, Body, close-selector and move entries. The L3 campaign observed their final results. [Named PUT](java-obex-export.md#named-put-admission). |
| Stock MIDI was capped and Melody's extra work might be inherited backlog. | L3 finished CTL.MID at 50,162 operations. A new CTL2.MID receive from idle completed at 39,629 with another collector pass. [Stock controls](java-obex-export.md#phase-6a-stock-runs-and-campaign). |
| Timing-modified L2 completion could stand in for stock performance or full-bank equivalence. | Both runs matched the tracked MIDI results. Six raw NOR sectors differ and five unrelated payloads remain unresolved. L2's early-ready timing is separate. [Ledger review](java-obex-export.md#task-d-ledger-interpretation). |
| The large-file forecast budgeted a full fragment recopy per append and excluded collection. | The run used 64,573 operations outside collection and 55,552 in collection. The post-move HTML worker bill matched C2. [Cost comparison](openwave-jar-guest-save.md#full-l3-archive-costs). |
| Early browser traces reached the compiler without proving visible output. | LOCAL_7 matched the active document to the LCD paint and showed the C2 archive's text fragments. [Foreground link results](openwave-file-access.md#foreground-local-link-results). |

## Preservation recommendation

Use the experimental host-to-native document action for host-selected
archive preservation and keep a path, byte count, digest and cold NOR
verification with the result. Document import is enabled by default.
[Emulator and Dashboard settings](file-transfer.md#experimental-html-documents). The three same-input XHTML pairs matched the cold path,
bytes and native file ID. Each direct import used 2,214 fewer NOR
operations on the recorded starting volume. Use the native resource-to-file route for a guest-resident archive
when the tool must retain its original bytes. Use named PUT when
the preservation question covers the stock provider's directory selection,
staging, validators or duplicate policy. The two actions serve different
evidence needs. [Typed direct-create study](openwave-jar-guest-save.md#phase-7-typed-direct-create)
and [Phase 4 decision gate](openwave-jar-guest-save.md#phase-4-decision-gate).
