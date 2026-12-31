# OT-756 installed-archive upload (U4)

## Mission objectives and acceptance

U4 checks whether native Openwave can upload an installed archive from the
post-reboot guest filesystem to the local WAP receiver and display the reply.

| Objective | Acceptance evidence | Result from slot 3 |
| --- | --- | --- |
| U4-1. Prepare a native WAP session | Native Connect reaches WSP state 2, the receiver records the negotiated SDUs, a native GET completes, and the browser paints the local F2 form. | Confirmed with both heap settings. |
| U4-2. Deliver the small POST after a deliberate pause | Restore the saved guest and receiver together at the POST handoff. The received entity and attachment match the expected bytes, and Openwave paints the receiver's exact reply. | Confirmed with both heap settings. The entity was 828 bytes, including a 783-byte XHTML attachment. |
| Full. Deliver the installed JAR | Observe the native POST. Its received length and SHA-256 must match the staged entity. The attachment SHA-256 must match the archive reconstructed from committed guest NOR and the supplied host JAR. The native browser must paint the exact receiver reply. | Confirmed with the opt-in 1 MiB Openwave arena. With the stock heap, multipart allocation stopped this case before POST handoff. |
| Stock capacity | Explain the native allocation failure and establish the largest repeatable upload for the fixed U4 setup with the stock heap. | Failure explained. This serializer and envelope give an optimistic ceiling of 291,792 attachment bytes. The largest working size from slot 3 awaits a controlled size sweep. [Heap evidence and sweep criteria](openwave-stock-heap.md#evidence-and-remaining-measurement) |

Physical handset delivery, forwarding through an HTTP gateway, and resume
during a segmented full POST require separate evidence. [Delivery evidence](bearer-adapter-results.md#u4-installed-jar-delivery) ·
[Run ledger](speed-ledger.md#u4-slot-3-native-runs)

## Start and resume

New runs use the post-reboot `slot3.ppst` tracked under
`fixtures\ot756-wap-upload-jar-308970-bytes-u4\`. The save already contains
the installed JAR and committed NOR. Leave `--nvram` unset. The host
`MetalGear.jar` in the same directory is the comparison input for `audit`.

Set `OT756_FIRMWARE` to the stock TH42V-3EALRU1 image if it is named something
other than `C:\firmware\ot756.bin`. From the repository in PowerShell, run:

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat audit
.\scripts\ot756_campaign\run_u4_l3.bat preflight
.\scripts\ot756_campaign\run_u4_l3.bat all --keep-awake --extra-openwave-heap
```

The runner backs out of the 12-entry menu, imports the existing `F0.XHTML`,
`F2.XHTML`, and `FHUB.XHTML` fixtures, and loads a page with a native GET.
It checks the small POST before submitting `file:/UD/JAVA/MetalGear.JAR`.
The extra heap flag enables the existing 1 MiB virtual region for full
staging. Omit it to repeat the stock-heap comparison. The recorded stock run
failed to allocate the multipart body even from the post-reboot seed.

To run the stages individually, reuse the directory passed to `prepare`.
The full retry prints its own directory for status and summary.

```powershell
$d = 'out\u4\my-run'
.\scripts\ot756_campaign\run_u4_l3.bat prepare --directory $d
.\scripts\ot756_campaign\run_u4_l3.bat small --directory $d
.\scripts\ot756_campaign\run_u4_l3.bat full --prepared-from $d --keep-awake --extra-openwave-heap
```

Keep the run console open. The terminal receiver shares its process and binds
only to `127.0.0.1:9201`. Close any independent listener on that port before
running. Each progress line also updates `status.json`. Console selection and
copying follow your terminal's settings. `--keep-awake` requests system wakefulness
for the process. Every subcommand accepts `--dry-run`.

Press Ctrl-C once and wait for the checkpoint and resume command. Paste the
command from `RESUME.txt` into PowerShell. A pre-handoff UI stop can restart
from the last verified preparation boundary or `u4-ready.ppst`. An in-flight
POST resumes from a verified guest/receiver pair with matching guest epoch,
UDP ingress, transaction state and partial body. The runner keeps three
rotating pairs by default, plus permanent prepared, staged and finished
boundaries. The staged boundary can be used by the script if newer pairs are
unusable. Unpaired UI captures are diagnostic. After a cap, resume with a
larger value for the affected stage, for example `--full-seconds 172800`.

To use a completed preparation from either seed, start a new run
with `--prepared-from`. The runner verifies the saved guest and receiver
hashes, epoch, runtime profile, input hashes and Server SDU before it
copies the prepared pair. It then runs small and full in order. The older
run stays available for comparison.
To start fresh from the older save, pass `--state` with the path to
`slot2.ppst`. Its optional NVRAM export can be verified with `--nvram`.

```powershell
$prior = 'out\u4\20261228-212641-588162'
.\scripts\ot756_campaign\run_u4_l3.bat all --keep-awake --prepared-from $prior
```

If the source run also delivered the exact small POST and displayed its reply,
`full --prepared-from` reuses both results and starts directly at full.
For the 308,970-byte JAR, add `--extra-openwave-heap` to give the full stage
enough virtual RAM for staging.

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat full --keep-awake --extra-openwave-heap --prepared-from "out\u4\20261228-221557-980387"
```

The retry starts from the prepared F2 checkpoint and types the JAR path
again. It reuses the completed preparation and small POST. The runner adds
a 1 MiB RAM region to Openwave's native allocator before submit. The option
is off by default. Full-stage checkpoints after handoff carry the virtual
region and its profile, so the printed resume command can restore them.

## 193,260-byte stock-heap run

**Confirmed.** `slot2_193260.ppst` starts in the 12-entry menu with
`/UD/JAVA/BjT_193260.JAR` installed. Its 193,260 bytes match the host
`BjT_193260.jar`. The saved NOR supplies the installed file without an
NVRAM dump. The save lacks the three XHTML fixtures, so preparation imports
the same `F0.XHTML`, `F2.XHTML`, and `FHUB.XHTML` as the slot 3 run.
[Input manifest](../../../fixtures/ot756-states/u4/u4-slot2-193260-inputs.manifest.json)

From the repository in PowerShell, set `OT756_FIRMWARE` as above and run:

```powershell
$s = 'C:\tmp\Java300\slot2_193260.ppst'
.\scripts\ot756_campaign\run_u4_l3.bat audit --state $s
.\scripts\ot756_campaign\run_u4_l3.bat preflight --state $s
.\scripts\ot756_campaign\run_u4_l3.bat all --state $s --keep-awake
```

`audit` uses the host JAR next to the save. Supply `--archive` if it is
elsewhere. `all` prepares a new session, verifies the small POST, then
submits `file:/UD/JAVA/BjT_193260.JAR`. Keep the console open. Paste
the root `summary.txt` after the run. If interrupted, use the command
in that run's `RESUME.txt`.

The first run prepared WAP successfully, then stopped during small form
input. To retry with the corrected receive hook, reuse that run's verified
preparation pair:

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat all --keep-awake --prepared-from 'out\u4\20261231-100317-630276'
```

This starts a new campaign at the prepared F2 form. If typing stops with
an execution error, the segment `receipt.json` keeps the typing counts and
recent native input events.

**Unknown.** The stock heap available when this seed stages the form and
whether the upload completes. The 193,260-byte free block measured during
the older MetalGear failure was for a different allocation state.
**Inferred.** The existing multipart model predicts a 68-byte envelope and
a 193,328-byte entity for this filename.
[Stock heap findings](openwave-stock-heap.md) ·
[Run ledger](speed-ledger.md#u4-193260-byte-stock-heap-seed)

## Audit and capacity

**Confirmed.** The host JAR passed its ZIP CRC checks. Both saves contain
`/UD/JAVA/MetalGear.JAR` (308,970 bytes), with SHA-256
`8c1ee36f7b5b7f60b675c735ace915dae01f355740b2867a0096764fb624d974`,
matching the host. `F0.XHTML`, `F2.XHTML` and `FHUB.XHTML` were absent.
The input identities and the save's provenance are in the fixture manifest.
[Inputs and privacy scan](../../../fixtures/ot756-states/u4/README.md)

**Confirmed.** `phoneemu.savestates.load_state` constructs a fresh machine
and restores its saved graph, including NOR sectors. `storage_cost.snapshot_bank`
reconstructed those sectors and the archive from the stated firmware with
no external NVRAM. Both input identities match the desktop runtime profile
and the `counter32768` clock grid. Slot 2 saved shortened NOR, and slot 3
saved stock NOR. On user-run preparation,
the script restores a disposable copy, requires idle NOR, calls the existing
stock-timing switch and saves the L3 seed before stepping. Checkpointing embeds
NOR sectors in `.ppst` and records the SHA-256 of the reconstructed committed
NOR. It does not write the supplied `.ppnv`.

**Confirmed in L3.** The full POST used a 67-byte multipart envelope and a
309,037-byte entity. The 95-byte WSP prefix brought the request to 309,132
bytes, leaving 116 bytes below the negotiated 309,248-byte Server SDU. The
ceiling applies to the WSP PDU. The trace records 227 segments ending at PSN
226, with 76 unique group ACKs and zero POST retransmissions.
[Measured delivery](bearer-adapter-results.md#u4-installed-jar-delivery)

| Max WSP payload per segment | Receiver ceiling, group size 3 | Segments for predicted PDU | Verdict |
| --- | ---: | ---: | --- |
| 1,000 bytes | 256,000 bytes | 310 | Inferred, exceeds PSN space. |
| 1,200 bytes | 307,200 bytes | 258 | Confirmed, synthetic ceiling and restart pass. Predicted size exceeds PSN space. |
| 1,450 bytes | 309,248 bytes | 214 | Confirmed, synthetic predicted-size transfer and restart pass. |

**Confirmed.** In `parse_datagram` and `Receiver.receive_segment` the PSN
is one byte, begins at implicit PSN 0 and advances without rollover.
`Receiver.connect` selects the smaller Server SDU offer. The offline
specification section is **Unknown**. **Inferred.** At a uniform 1,401-byte
payload, expect 221 segments. With U3's separate prefix and alternating
1,401/1,401/1,313-byte payload pattern, expect approximately 227.

**Confirmed.** The stock heap held the source JAR while the serializer
requested a separate 309,052-byte block for the multipart body. The largest
free block was 193,260 bytes. Even with all its block space free, the stock
main region could not hold both buffers, and neither fits in the auxiliary
region. The negotiated Server SDU only applies once staging has succeeded.
[Allocator evidence and bounds](openwave-stock-heap.md#what-the-sizes-establish)

## Stages and timeouts

- **Prepare.** Leave the Java screen using native keypad input if necessary.
  Import missing XHTML with the existing typed file-transfer bridge, open
  WAP and load the local hub. Run the U2 native GET check and reload F2.
  The verified Connect and initialized session are saved with `u4-ready.ppst`.
  Progress shows the native view identifier, pending storage queue, reclaim
  state and NOR status separately. The runner can resume from
  `pre-import-home.ppst` after a stop during this preparation wait.
  If native Home or WAP remains unavailable, inspect the preparation frames.

  **Confirmed.** The first U4 attempt showed native Home after dismissing
  “Application downloaded!” but was still waiting on its combined Home and
  storage test at 840 s. The old test required reclaim state 5.
  The ROM's flush-status query at `0x03B35174` treats states 0, 5 and 6 as
  idle for reclaim. **Unknown.** The reclaim value at the end of that first
  attempt was unrecorded. The runner uses the ROM's three idle values and
  still requires an empty native storage queue and no pending NOR operation.

  **Confirmed.** The next attempt reported idle storage (queue 0, reclaim 5,
  no pending NOR) in view 27. The firmware has separate Home initializers
  for view 27 at `0x03D8EA06` and view 28 at `0x03D91C30`. The handset
  observation identifies 27 as static Home and 28 as GIF Home. The shared WAP
  navigation accepts both IDs. U4 uses the same two IDs for XHTML import and
  the pre-import checkpoint. The progress log retains the actual view ID.
- **Small.** Restore the prepared pair, type `file:/UD/HTML/F0.XHTML` and
  submit. U4-1 records the Connect and state 2 from preparation. U4-2 stops
  once at the POST handoff and resumes with a fresh receiver from that pair.
  It checks the staged body and native reply paint.
  If Openwave holds a posted character in its priority queue, the U4
  typing adapter can call the native browser pump after restoring the
  producer's CPU frame. It requires the exact outstanding character and
  an idle browser dispatcher. It confirms each character before submitting.
  Live progress shows confirmed and queued character counts, for example
  `text 10/22`. The runner defers periodic diagnostic saves while the
  typing adapter owns queued text, a posted event, or a native call.
- **Full.** Restore the prepared pair independently, type
  `file:/UD/JAVA/MetalGear.JAR` and submit. Compare wire bytes against the
  measured staged entity and compare the attachment against the offline
  guest SHA-256. The transfer trace records per-segment payloads, PSNs, ACKs
  and observed retransmissions. The native body-reader and Java installer
  probes are unmeasured and are left off. Staging failure keeps the frame and
  any observed loader return in the receipt. For the proved multipart
  allocation failure, the runner captures the allocation and stops before
  the firmware's fatal-error cleanup. The expected outcome for the stock
  heap and this archive is `STAGING_FAILED`. With the opt-in arena enabled,
  delivery still requires both SHA-256 matches and a displayed reply.

| Timer or interval | Default | Meaning | Flag |
| --- | --- | --- | --- |
| Prepare wall cap | 24 h | Shared by import, startup, native GET and F2 paint across attempts. | `--prepare-seconds` |
| Small wall cap | 24 h | Shared by native input, session and transfer, including the deliberate resume. | `--small-seconds` |
| Full wall cap | 24 h | Shared by staging, session, transfer and reply paint across attempts. | `--full-seconds` |
| Driver sub-observations | Stage remainder | Native key, screen, body and request waits use the enclosing wall cap. | Stage flag |
| Browser character delivery | Stage remainder | U4 waits for an already-posted character to be observed. An individual borrowed native call still has its existing safety guard. | Stage flag |
| Transfer stall | 2 h | No body growth and no datagram in either direction after handoff. Deferred Select resets the timer. Zero disables it. | `--stall-seconds` |
| Receiver idle expiry | 4 h | Separate transaction, active SAR and session inactivity checks use the same setting. ACKs follow group completion. | `--receiver-inactivity-seconds` |
| Receiver or UDP adapter idle exit | Unlimited | Nonblocking loopback; no wall wait for the next datagram. | Stage cap |
| Handset retry and abort | Native emulated time | Firmware timers remain unchanged. | Firmware controlled |
| Checkpoint interval and rotation | 1,200 s; 3 pairs | Attempt a save at a safe boundary. This is a save trigger. | `--checkpoint-seconds`, `--keep-checkpoints` |
| Progress interval | 60 s | Publish status. | `--progress-seconds` |
| Python selection probe | 8 s per probe | Host interpreter version/import probe. The batch wrapper has no sleep or timeout command. | `OGYGIA_PYTHON` selects a candidate |
| Managed WDP polling | Emulator epochs | Adapter callback/poll cadence. The interactive menu's three-second gateway probe is outside U4. | Firmware and adapter controlled |

**Confirmed.** The two slot 3 preparations took 1,605.625 s and 1,323.838 s,
respectively. The successful full stage took 5,857.325 s from the prepared
F2 checkpoint through native reply paint, including typing and staging.
[Timings and run identities](speed-ledger.md#u4-slot-3-native-runs)

## Read the result

Use the campaign's `summary.txt` to identify the run. The full stage shares
the U3 driver, so `status.json` can show `"case": "U3"` for a U4 run.
[Earlier run records](openwave-stock-heap.md#earlier-u3-runs-and-the-first-u4-crash)

| Outcome | Action |
| --- | --- |
| `DELIVERED` | Paste `summary.txt` whole. It includes all three SHA-256 comparisons and reply paint. |
| `DELIVERED_WITH_DIFFERENCES` | Paste the listed differences and summary. Preserve the receiver output and trace. |
| `STAGING_FAILED` | Paste the summary, screen text and any loader return from the receipt before trying another input. |
| `NOT_DELIVERED` | Paste the stage, received bytes and stop reason. Preserve `diagnosis.json` and the final checkpoint. |
| `INCONCLUSIVE` | Paste the cap and last status. Use the recorded resume command if continuing. |

Keep the raw JAR, input states, NOR, receiver parts and full datagram dumps
local. The plain ASCII `summary.txt` is meant for forwarding.
