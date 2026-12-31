# OT-756 named PUT speed ledger

TH42V-3EALRU1. L1 uses legacy yields and stock NOR, L2 uses legacy yields and shortened NOR, and L3 uses instruction-budget and stock NOR. The re-enable archive supplies the original `legacy1024` clock grid in all three provider cases. Wall rates include restore, initial waits and persistence. [Methods and per-run policy audit](openwave-jar-guest-save.md#stage-5d-stock-scheduler-and-storage-cost).

## Observed rates

| Lineage and run | Instructions / ticks | Wall s | NOR operations | Admitted yields | Wall s/op |
| --- | ---: | ---: | ---: | ---: | ---: |
| L1 re-enable cap | 10,000 / 32 | 1,201.02 | 2,113 | 0 | 0.5684 |
| L2 re-enable cap | 10,000 / 32 | 1,201.03 | 9,862 | 0 | 0.1218 |
| L2 re-enable completed | 10,000 / 32 | 1,845.39 | 50,162 | 0 | 0.0368 |
| L3 smoke, first D2 segment | 2,000 / 4 | 295.49 | 6,766 | 6,766 | 0.0437 |
| L3 D2 cap, cumulative | 2,000 / 4 | 878.09 | 23,315 | 23,315 | 0.0377 |
| L3 CTL.MID completed | 2,000 / 4 | 2,927.05 | 50,162 | 50,165 | 0.0584 |
| L3 CTL2.MID completed from CTL.MID | 2,000 / 4 | 1,671.03 | 39,629 | 39,632 | 0.0422 |
| L3 earlier busy-window benchmark | 2,000 / 4 | 1.50 | 64 | unlogged | 0.0234 |
| L3 JPEG, baseline Home import | 2,000 / 4 | 572 | 11,358 | unlogged | 0.0504 |

## D2. CTL.MID to Melody

Both branches accepted three 64-byte Body calls for factory SHA-256 `b0be6943c5f517784959eb2eb0fe8ffa42e97e4e070451c9c20a44fc2acf0a9c`. L2 completed at 59,127 quanta, with validator 5, move category 5 and file ID `0x80000674`. Native readback and a reopened NOR bank agreed on `/UD/SOUND/MELO/CTL.MID`. [L2 continuation](java-obex-export.md#timing-modified-continuation).

The earlier L3 checkpoint capped in End-of-Body at 29,097 epochs and
116,388 ticks, with queue 0, reclaim 3, and no validator or move visits.
Its active relocation footer prevented a settled directory decode.
The continuation reached idle with the same 50,162 operations and file ID
as L2, one validator and move visit, zero Java visits, and matching native
and cold NOR readback. [Stock completion](java-obex-export.md#phase-6a-stock-runs-and-campaign).

## D3. Pre-refit halfword program estimates

| Destination | Folder bytes / link bytes | 305 B scenario | 108,981 B scenario |
| --- | ---: | ---: | ---: |
| Inbox staging only | 0 / 0 | 2,477 | 112,783 |
| HTML | 0 / 0 | 4,721 | 115,027 |
| Melody | 2,912 / 6,400 | 5,579–9,795 | 115,885–120,101 |
| Camera | 1,216 / 8,160 | 5,163–9,379 | 115,469–119,685 |

The two scenarios use zero link updates and a representative set of link updates. Direct body floors are 153 and 54,491 programs. The model assumes new names, no inherited jobs or reclamation, and a repeated 2 KiB copy on every body-fragment append. Large-file append cost is unverified. The parent index is 7,104 allocated bytes.

| Control | Model | Observed |
| --- | ---: | ---: |
| L3 JPEG parent / picture table / link table / payload | 1,852 / 3,166 / 4,216 / 2,705 | 1,858 / 3,799 / 2,996 / 2,705 |
| L3 JPEG total | 11,939 | 11,358 |
| L2 192 B Melody | 5,522–9,738 transfer-only programs | 50,162 operations including inherited work and reclamation |

HTML is the lowest modeled final destination for XHTML, WML, WMLC and WMLSC. The L3 campaign verified these four in HTML and JPA in Camera. A JPA move to HTML remains a static possibility. Inbox is the internal staging destination. [Model assumptions and stock paths](openwave-jar-guest-save.md#directory-and-program-cost-model).

## D4 and D5

CTL2.MID completed from the finished L3 CTL.MID checkpoint with 39,629 NOR
operations in 1,671.03 s. A second collection pass again accounted for about
26,000 operations even though CTL2.MID started at idle.
The queue drained to one at about 11,800 operations and reached zero
around 14,000. Whole-run poll attribution was 12,588 on worker `1DFC`
and 27,044 on `1FFC`. These are admitted yields. The combined count
is three above the number of completed operations. The [refit](openwave-jar-guest-save.md#phase-6a-cost-refit)
budgets the metadata shortfall and repeated collection separately.

## Full L3 archive campaign

| Cases | Provider return, operations | Queue zero, operations | Final idle, operations / wall s | Collection |
| --- | ---: | ---: | ---: | --- |
| C2 and C3a–c, small HTML | 1,382 | 3,543 | 3,543 / 292–319 | None |
| C4a–c and C6, rejected | 1,382 | 1,385 | 1,385 / 259–413 | None |
| C3d, Camera | 1,382 | 10,001 | 37,194 / 1,890 | 27,040 operations after queue zero |
| C7, large HTML | 117,964 | 120,125 | 120,125 / 5,542 | 27,040 and 28,512 operations before provider return |

Queue zero here is the first observed drain after provider return. Final
idle is the original status query returning clear. Stock NOR timing
and the L3 epoch policy held throughout, including C7's resume. C7's
two collector windows begin at operations 28,067 and 89,299.
A host lookup-status error followed the idle observations. The separate
cold backing review verifies the accepted bytes and absence of rejected paths.
The pre-run transfer-only model overestimated every started archive
case on this volume. C7's 120,125 total operations include 55,552 in
collection, leaving 64,573 outside it.
The C2/C5 handoff retry preserved the 3,543-operation C2 total and
finished C5 in 3.97 s with zero NOR operations. C5's cold bank matched
C2's. The optional deferred-persistence comparison remains open.
[Cost comparison](openwave-jar-guest-save.md#full-l3-archive-costs) and
[case results](java-obex-export.md#task-d-ledger-interpretation).

## L3 Task H

| Case | NOR operations | Collection | Wall s | Endpoint |
| --- | ---: | ---: | ---: | --- |
| Typed direct, Hello | 1,498 | 0 | 265.911 | Cold exact, ID `0x80000677` |
| H1, same Hello via named PUT | 3,712 | 0 | 390.393 | Cold exact, same ID |
| H2, same Hello as JAR via named PUT | 1,551 at cutoff | 0 to cutoff | 244.478 | JBlend success and return, 13 storage jobs queued |
| H3, typed direct GulosTale | 117,911 | 27,040 and 28,512 | 4,854.795 | Cold exact, ID `0x80000677`. 62,359 operations outside collection |

H1 cost 2,214 more operations than the bridge. H2 ended at observed
installer completion within the 120 s notification window. Its cost
covers work completed before the cutoff and leaves the final drain
unmeasured. H3 saved 2,214 operations outside collection against C7's
64,573. Both runs used 55,552 operations in collection. H3's 62,359
outside collection was 359 operations above the forecast.
[Task H ledger and reproduction](task-h-ledger.md).

## Resume the stock control

Set `OT756_FIRMWARE` to the external firmware image and run from the repo root with `src` on `PYTHONPATH`. Use the original re-enable archive and the saved L3 output directory.

```text
python scripts/audit_ot756_provider_receive.py provider REENABLE.ppst MIDI_L3 --directory Melody --epoch-policy runtime-default --resume --seconds 900
python scripts/audit_ot756_provider_receive.py provider MIDI_L3/finished.ppst MIDI2_L3 --directory Melody --epoch-policy runtime-default --filename CTL2.MID --seconds 900
```

**PROCEED-L3.** The stock scheduler makes durable progress. CTL.MID
and C7 spent time in reclamation before End-of-Body returned. In Camera,
collection began after provider return and the queue drain.

## L3 Task Q ledger

| Stage | Evidence or plan | Cap after restore |
| --- | --- | ---: |
| Q0 | **Confirmed.** Read Task P (`e47acc00`) and predictions (`ea5a15ee`). The large request can require refill paths absent from the small control. | — |
| Preparation and Q1 | **Confirmed (earlier L3).** Epoch 428,671 to 466,869. About 629 s directory creation to receipt, including restore. The frame before editor confirmation splits that at roughly 370 s and 259 s. | 600 s for confirmed-URI preparation and 600 s for restored handoff/window |
| Q1 window | **Confirmed (L3).** 2,000 epochs in 32.3 s. Handle and allocation header read. No payload read or monitored sender/refill hit. | 120 s window or 2,000 epochs |
| Q2 | **Confirmed (L3, harness-driven).** The first attempt stopped at the RAM-only callback guard. The retry from the same checkpoint matched all 109,046 staged bytes across 76 reads, with the same SHA-256 and a zero-byte read at EOF. | 600 s |
| Q3 | **Confirmed (L3, passive).** 6,869 epochs in 120.006 s. Three events, zero dropped. POST handoff, bearer lookup index 0 and class 1. Zero sender, negotiation, transaction, refill or body-reader hits. | 120 s used, 600 s maximum |

**Unknown (L3).** A live bearer is needed to observe active bearer overhead,
the send latch, negotiated SDU/SAR, transaction offsets and refill arguments.
Direct refill calls remain blocked. No network connection or gateway was observed.
[Run commands](openwave-forms-l3.md#task-q-handoff-and-body-copy)

## L3 Task T bearer boundary

**Confirmed (passive L3).** One stock replay tested whether the retained
F2 POST reaches the platform GPRS-open wrapper `0x03E7BC58` within 512
epochs after `0x03F11044`. It restored the matching Task Q staged
`handoff.ppst` at epoch 466,839, reached handoff at 466,869 and stopped
at 467,381. The **512 post-handoff epoch cap** stopped the replay in
8.497 seconds. The 120-second wall cap did not stop it. Saving the end
checkpoint brought total wall time to 8.831 seconds. NOR operations
remained zero.

Task `0x1CBC` polled GPRS `(0, 0)` and CSD `(1, 1)` at `0x03E7BA88`, at
epoch 467,020. The end checkpoint retained status 2 for GPRS and 1 for
CSD at `0x033294CE` and `0x033294D1`. The open, Connect, send and receive
sites had zero hits. The named hypothesis was not met in this window.
[Bearer design and Task U gate](bearer-adapter-design.md#t2-bearer-classes-and-the-connecting-wait)

The external run directory `C:/tmp/ot756-task-t-512` retains the trace
receipt, the diagnostic driver, and `end.ppst` with `end-profile.json`.
The end archive SHA-256 is
`ab284714c8b2cac7a40c1f16ef3ecc5020c5491895134588b04f8fbcf4360c45`.
The diagnostic driver is source-pinned by SHA-256
`9282b8bcb51c2f77cd2f38d06bca0698c9f1928ac232a7070cebe8f1267431c6`.
Use the following replay command with the external artifacts and a fresh
output directory. The driver uses the checked L3 restore, watches the
matching POST and bearer PCs without changing guest state, and saves the
endpoint before disposing the machine.

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
py -V:Astral/CPython3.14.7 C:/tmp/ot756-task-t-512/observe-bearer.py --firmware $env:OT756_FIRMWARE --checkpoint C:/tmp/ot756-task-q/handoff.ppst --profile C:/tmp/ot756-task-q/handoff-profile.json --out C:/tmp/ot756-task-t-replay --epochs 512 --seconds 120
```

The passive continuation command starts another bounded observation from
the saved end state. It is recorded for reproduction and was not run.
Task U should start its adapter from the staged checkpoint so the virtual
endpoint can participate in the initial setup.

```powershell
py -V:Astral/CPython3.14.7 C:/tmp/ot756-task-t-512/observe-bearer.py --firmware $env:OT756_FIRMWARE --checkpoint C:/tmp/ot756-task-t-512/end.ppst --profile C:/tmp/ot756-task-t-512/end-profile.json --out C:/tmp/ot756-task-t-resume --epochs 512 --seconds 120 --resume-after-handoff
```

## L3 Task U flag-off control

**Confirmed.** The post-change control used the Task T inputs and no WAP
UDP options. It restored epoch 466,839, reached the POST handoff at
466,869 and stopped at 467,381. The **512 post-handoff epoch cap** stopped
it in 13.852 seconds. The 120-second wall cap was unused. Saving the end
checkpoint brought total wall time to 14.474 seconds. NOR operations
remained zero.

The retained Task T archive and the flag-off end archive have identical
members except for `created_utc` in `manifest.json`. The shared state
SHA-256 is `c81ee8afc542eb651e266e52ee2e8f8d51911b71506adf53269c30959e49d104`.
Compute it over members sorted by path, hashing the UTF-8 path, a NUL,
the payload length as an eight-byte big-endian integer, and the payload.
For the manifest, remove `created_utc` and encode sorted compact JSON.
The shared NOR-sector SHA-256 is
`2e46b84e6cb76b8af42d7d96ef4131ead111e47048ea2a52bac514bea5fa544f`
over all 15 changed sectors, each hashed as its four-byte big-endian
index and length followed by its bytes, in index order. The archive ZIP
SHA-256 is `a6bb5c449004faf37812213df10d0160ef7defa9706e42c27923a77f8c16df7b`.
An earlier baseline taken before editing the adapter used the same epoch
cap and stopped in 12.778 seconds. Its checkpoint is
`C:/tmp/ot756-task-u-off/end.ppst`, SHA-256
`ff8ec9b6ba6abb5856718294921a7f11409814ff09546db767391bdada46d43c`.
Substitute that path and its `end-profile.json` in the resume command
below to continue that baseline.

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
py -V:Astral/CPython3.14.7 C:/tmp/ot756-task-t-512/observe-bearer.py --firmware $env:OT756_FIRMWARE --checkpoint C:/tmp/ot756-task-q/handoff.ppst --profile C:/tmp/ot756-task-q/handoff-profile.json --out C:/tmp/ot756-task-u-off-final --epochs 512 --seconds 120
```

The retained end state can be resumed with a fresh output directory.

```powershell
py -V:Astral/CPython3.14.7 C:/tmp/ot756-task-t-512/observe-bearer.py --firmware $env:OT756_FIRMWARE --checkpoint C:/tmp/ot756-task-u-off-final/end.ppst --profile C:/tmp/ot756-task-u-off-final/end-profile.json --out C:/tmp/ot756-task-u-off-resume --epochs 512 --seconds 120 --resume-after-handoff
```

## L3 Task U1 F0 handshake

**Confirmed.** U1 used the campaign's F2 `path-confirmed.ppst` with
`file:/UD/HTML/F0.XHTML` already in the native field and pressed Submit
through the existing headless driver. The start archive SHA-256 was
`dc0ed935334cb9e4bee65a0d4fbf8bc6f61c325b373336b1f6ad218d2756460e`.
The run restored epoch 449,039, reached the native POST handoff at 465,424
and passed the first-datagram gate at 465,674. The **3,600-second wall cap**
stopped U1 at epoch 681,071 in 3,600.028 seconds with zero NOR operations.
The 512-epoch gate had already been satisfied by the outbound datagram.

The external archive is `C:/tmp/ot756-task-u1-final/end.ppst`, SHA-256
`abce512e1410f9edde024d21783777b731f03dedecc8047f4ed969b52371d51b`.
The same directory holds `end-profile.json`, `receipt.json`, the
epoch-stamped `wap-udp.jsonl`, `staged-entity.bin` and LCD captures.
The Task S UDP 9201 receipt is `C:/tmp/ot756-task-u1-receiver/receiver.log`.
[Handshake result and receive finding](bearer-adapter-results.md#staged-delivery)

The first U1 launch stopped at epoch 450,477 after 39.838 seconds because
the new test driver lacked the `started` field required by the deferred
Select helper. No cap fired, the POST handoff had not happened, and the
adapter counts were zero. Its end checkpoint is
`C:/tmp/ot756-task-u1/end.ppst`, SHA-256
`647a60d61c25c7bbc988a98739b6ddb66cfb23fee33d73f5c075ac64e598a70a`.
The recovery reran U1 from the same F2 checkpoint after fixing the driver.

To reproduce the live setup, first start the receiver in a separate
terminal on loopback and wait for its listening line. Use new output
directories. The current source includes the receive argument correction
identified in U1.

```powershell
python -u scripts/wap_reference_receiver.py --bind 127.0.0.1 --port 9201 --output C:/tmp/ot756-task-u1-live-receiver --hex-dumps
```

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
$campaign = 'C:/tmp/ot756-forms-clean-20261225-143919-113'
py -V:Astral/CPython3.14.7 scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$campaign/F2/path-confirmed.ppst" --profile "$campaign/fixtures-ready.json" --out C:/tmp/ot756-task-u1-live --seconds 3600 --staged-sha256 1449b2a623f5958a0fad34756e5130b7f8e980c231ddc07e26b743ac0bb74a1a --wap-udp-adapter 127.0.0.1:9201
```

The offline round-trip command starts at the same pre-Submit checkpoint,
so it can feed the captured reply at epoch 465,675. This command was
recorded and left unrun after the U1 stage gate.

```powershell
py -V:Astral/CPython3.14.7 scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$campaign/F2/path-confirmed.ppst" --profile "$campaign/fixtures-ready.json" --out C:/tmp/ot756-task-u1-replay --seconds 3600 --staged-sha256 1449b2a623f5958a0fad34756e5130b7f8e980c231ddc07e26b743ac0bb74a1a --wap-udp-replay C:/tmp/ot756-task-u1-final/wap-udp.jsonl
```

The end checkpoint can resume a bounded guest observation. The captured
reply's epoch precedes this checkpoint, so use the fresh replay above to
reproduce the actual handshake exchange. The continuation was left unrun.

```powershell
py -V:Astral/CPython3.14.7 scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint C:/tmp/ot756-task-u1-final/end.ppst --profile C:/tmp/ot756-task-u1-final/end-profile.json --out C:/tmp/ot756-task-u1-resume --seconds 120 --resume-after-handoff --wap-udp-replay C:/tmp/ot756-task-u1-final/wap-udp.jsonl
```

## L3 GPRS browsing follow-up

**Confirmed.** All runs used `runtime-default` and stock NOR timing. The
directories in the table are under `C:/tmp/ot756-gprs-<run>`. Each retains
`end.ppst`, `end-profile.json`, and a receipt with the full archive hash.
Runs using the adapter also retain the epoch trace. Live receiver logs are
under the corresponding receiver directories.

| Run | Checkpoint input | End epoch | Actual stop | NOR operations |
| --- | --- | ---: | --- | ---: |
| `live-1` | Task Q staged JAR | 467,588 | Established WSP in 17.672 s of the 120 s cap | 0 |
| `replay-1` | F2 `path-confirmed.ppst` and Task U1 trace | 466,146 | Established WSP in 308.185 s of the 750 s cap | 0 |
| `jar-1` | Task Q staged JAR | 492,591 | 600 s wall cap, WSP established and zero POST datagrams | 5,342 |
| `jar-probe` | Task Q staged JAR and `live-1` trace | 469,764 | 90 s wall cap, no session POST sender entry | 2,062 |
| `f0-live` | F2 `path-confirmed.ppst` | 482,865 | 780 s wall cap, WSP established and zero POST datagrams | 5,342 |
| `staged-f0` | `f0-live/staged.ppst` | 469,049 | 150 s wall cap, browser closed the bearer after ConnectReply | 2,761 |
| `get-1` | F2 `loaded.ppst` | 437,112 | 180 s wall cap, reply queued for the wrong guest task | 0 |
| `get-fixed` | F2 `loaded.ppst` | 437,402 | 300 s wall cap, native WAP task processed ConnectReply | 5,342 |
| `get-followup` | F2 `loaded.ppst` | 432,337 | Native GET reply and 512 observation epochs in 136.583 s of the 180 s cap | 1,057 |
| `update` | `f0-live/staged.ppst` | 472,323 | 120 s wall cap, experimental bearer change indication did not complete the round trip | 0 |
| `flag-off` | Task Q staged JAR | 467,381 | 512 post-handoff epoch cap in 36.034 s of the 120 s cap | 0 |
| `final` | F2 `loaded.ppst` | 432,337 | Native GET reply and 512 observation epochs in 63.413 s of the 300 s cap | 1,057 |

`f0-live/staged.ppst` begins at epoch 465,394 and has SHA-256
`9c60cf5aef23113be7440b218032a7229af18defc96a4c6fbb11d64c743363d9`.
The exploratory drivers `C:/tmp/ot756-gprs-get-followup.py` and
`C:/tmp/ot756-gprs-bearer-update.py` remain with the external evidence.
Only the observed follow-up GET behavior is part of the checked driver.

The final run used UDP 9201. The first native GET was queued at epoch
428,823. The WSP state was established by 429,643, and the follow-up GET
was queued at 430,852. The receiver got the 31-byte Invoke at 431,812.
The guest processed the 291-byte Result at `0x03F1549E` at 431,825 and
acknowledged it at 431,827. The saved LCD frame still shows the starting
F2 form “Input probe”. The final archive SHA-256 is
`692380c386a76dcdc5605852ed451cc7c3ca1f64b6ec35041597f2d20f5e210f`.
See `C:/tmp/ot756-gprs-final-receiver/receiver.log` and
`C:/tmp/ot756-gprs-final/frame-01-wdp-stop.png`.

The repeated flag-off control has the same saved-state SHA-256
`c81ee8afc542eb651e266e52ee2e8f8d51911b71506adf53269c30959e49d104`
after excluding `created_utc`. Its NOR-sector bytes also match the Task T
baseline. [Hash method](#l3-task-u-flag-off-control)

### Live browsing command

Start the fixed-page receiver in one terminal on loopback and run the
checkpoint driver in another. Use new output directories on each run.

```powershell
python -u scripts/wap_reference_receiver.py --bind 127.0.0.1 --port 9201 --output C:/tmp/ot756-gprs-rerun-receiver --hex-dumps
```

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
$campaign = 'C:/tmp/ot756-forms-clean-20261225-143919-113'
py -V:Astral/CPython3.14.7 scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$campaign/F2/loaded.ppst" --profile "$campaign/fixtures-ready.json" --out C:/tmp/ot756-gprs-rerun --seconds 300 --wap-udp-adapter 127.0.0.1:9201 --get-fixture
```

### End-checkpoint continuation

Set `$run` to a retained adapter run in the table. This command observes
the resumed guest for up to 120 seconds, with the first-datagram gate
at 512 epochs. Past datagram epochs remain past, and the live receiver
session is external to the guest checkpoint. For the complete exchange,
repeat the live browsing command from `F2/loaded.ppst`.

```powershell
$run = 'C:/tmp/ot756-gprs-final'
py -V:Astral/CPython3.14.7 scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$run/end.ppst" --profile "$run/end-profile.json" --out "$run-resume" --seconds 120 --resume-after-handoff --wap-udp-replay "$run/wap-udp.jsonl"
```

The flag-off continuation uses the same passive driver as Task T.

```powershell
py -V:Astral/CPython3.14.7 C:/tmp/ot756-task-t-512/observe-bearer.py --firmware $env:OT756_FIRMWARE --checkpoint C:/tmp/ot756-gprs-flag-off/end.ppst --profile C:/tmp/ot756-gprs-flag-off/end-profile.json --out C:/tmp/ot756-gprs-flag-off-resume --epochs 512 --seconds 120 --resume-after-handoff
```

## L3 live WML origin

**Confirmed.** The HTTP origin served a real WML deck of 1,823 bytes with
SHA-256 `6805c858d01f04a2b6425a6828f7c68bcc21c0c232604b9dd2c5ab5461f12cf5`.
The gateway and origin both listened on loopback. Each run used L3 with
stock NOR timing. The latest run matched the origin bytes at the native
parser and stopped at the corresponding LCD paint. The decoded WSP payload
contained the original WML and the forwarded UTF-8 charset parameter. The
browser acknowledged the 1,833-byte WTP Result at epoch 431,847 and
painted “WAP origin” and “Live WML from the HTTP server”.

| External artifact directory | Start epoch | End epoch | Active stop | NOR operations |
| --- | ---: | ---: | --- | ---: |
| `C:/tmp/ot756-wap-browsing-first/handset` | 428,671 | 432,355 | Native method Reply plus 512 epochs in 61.254 s of a 300 s wall cap | 1,057 |
| `C:/tmp/ot756-wap-browsing-paint` | 432,355 | 441,355 | 9,000-epoch continuation cap in 186.038 s of a 240 s wall cap | 4,285 |
| `C:/tmp/ot756-wap-browsing-verified/handset` | 428,671 | 432,650 | Matched browser paint in 88.538 s of a 330 s wall cap | 1,057 |

Each directory holds `end.ppst`, `end-profile.json` and `receipt.json`.
The final archive SHA-256 is
`31f799f1d1c9a67ffbf135aa401c0472d5dfea258a80adeb476db2b8e8d2c955`.
Its `frame-01-browser-paint.png` is the exact-byte match. Across both
WML renders, the resulting LCD RGB SHA-256 is
`6268cb13d4259fecf98100797608560add941cbc7a949604735120b8e4443ad2`.

The retained local origin harness starts the gateway and chooses two
unused loopback ports. Its GET driver starts from the existing F2 loaded
checkpoint and requires a matching native document paint.

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:PYTHONPATH = '.;src;scripts;.venv\Lib\site-packages'
py -V:Astral/CPython3.14.7 -u C:/tmp/ot756-wap-origin-render.py C:/tmp/ot756-wap-browsing-rerun
```

For a passive continuation, point the diagnostic driver at any retained
adapter end checkpoint and its trace. The live gateway session is external
to the archive. An end-state continuation does not replay earlier epochs.

```powershell
$run = 'C:/tmp/ot756-wap-browsing-verified/handset'
py -V:Astral/CPython3.14.7 scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$run/end.ppst" --profile "$run/end-profile.json" --out "${run}-resume" --seconds 120 --resume-after-handoff --wap-udp-replay "$run/wap-udp.jsonl"
```

To reproduce the first run's post-reply display settle from its end
checkpoint, run `C:/tmp/ot756-wap-origin-paint.py` with the same firmware
and Python environment. The retained helper uses its documented input and
writes `C:/tmp/ot756-wap-browsing-paint`; choose a fresh output path in the
helper when retaining another run.

## OT-715

### V4 readiness gate

**Confirmed.** The earlier V4 attempt was skipped under the
**V4 readiness: NOT READY** verdict at `629fea1d`.
V1 supplied neither a browser-idle checkpoint nor measured stage costs, and
the guest notification context remains unverified. W1 through W4 and both
flag-off controls were skipped. No wall or epoch cap fired. Measurements,
end checkpoints and resume commands are unavailable for this entry.
[V4 stage results](../alcatel-ot715/wap-transport-results.md#stages) ·
[Current verdict](../alcatel-ot715/wap-bearer-boundary.md#verdict)

### V1b cold reset and browser attempt

**Confirmed.** The original V4 skip above predates V1b. V1b used one
PC-zero reset against the 6 MiB KK188451 image
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The source revision was `4872b683b053e2c5b0c39b12ce639a758837d904`.
The host was an Intel Core i7-8665U with CPython 3.14.7, Unicorn 2.1.4,
and the native observer DLL
`3d20f38fbc8c9ae44ba746c40cdcc46d9388f0ac0131c26d1e89dc764aad73ff`.
The guest used a virtual SIM, deterministic timing, stock NOR timing,
fresh NVRAM and native keypad contacts. No receiver or datagram adapter
was running.

**Inferred planning.** The run used a 300 s planning allowance before
OT-715 measurements were available. Its announced cap was three times
that allowance, 900 s wall, with a 250,000-quantum secondary cap.

| Boundary | Native quanta | Cumulative host wall | Time inside guest stepping | Completed NOR programs | Label |
| --- | ---: | ---: | ---: | ---: | --- |
| Visible Home | 11,008 | 48.816 s | 47.403 s | 6,933 | Confirmed |
| Last sample before Openwave initialization | 11,244 | 50.601 s | 49.079 s | 6,933 | Confirmed |
| First initialized sample | 12,268 | 88.399 s | 57.341 s | 8,556 | Confirmed |
| Wall cap and end checkpoint | 127,152 | 900.113 s | 280.164 s | 8,586 | Confirmed |

**Confirmed.** Boot to visible Home took 47.497 s on the reset observer.
One reported epoch is one completed OT-715 emulator quantum. Dividing by
the measured stepping time gives 232.2 quanta/s to Home and 453.8 quanta/s
across the full run, excluding review pauses. All operations observed were
two-byte programs. The 6,933 programs paired during boot had 1.426 ms
median and 1.621 ms mean elapsed host time from begin to completion
(range 1.231–16.105 ms). This is a host measurement for the observed
stock NOR policy. An erase cost remains **Unknown** because no erase was
observed.

**Confirmed.** Guest stepping stopped at the wall cap and the archive
finished writing at 900.441 s. The last frame returned to the Home date
and clock screen, with two matching final captures 64 quanta apart.
`0x030D28F8` was 1. The run left a Home endpoint with the browser module
initialized. No `browser-idle.ppst` was established. The last frame
(`052-browser-settled.png`) has packed LCD SHA-256
`dc28429fda3e099c4fffffb91f2c7cc2d64ed7e44abee5c8fb234b581efc3ddd`.
The artifact directory `C:/tmp/ot715-v1b` contains `receipt.json`,
`native-events.json`, `flash-events.json`, `contacts.json`, and `end.ppst`.
The archive SHA-256 is
`e1d65722e983bd8c3f2a3f00243ea6d2f69c0e199c7cbe32134456d53cba7133`.
Offline validation checked its device and firmware identity and all 774
manifest-listed blobs. A second emulator run and a live restore were
deferred under the one-run limit.

#### V1b endpoint continuation

**Inferred continuation plan.** The command uses the retained headless
driver, the same firmware and the diagnostic end state. It gives the
continued attempt 120 s wall and 50,000 quanta. The output path must be
new. The driver first captures two frames and then accepts physical
`key` or bounded `advance` commands through its output-directory
`control.txt`. Use a visible foreground browser and settled LCD as the
criterion for the browser-idle checkpoint. This continuation was not run
in V1b.

```powershell
$env:OT715_FIRMWARE = 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-v1b-tools/run.py --firmware $env:OT715_FIRMWARE --checkpoint C:/tmp/ot715-v1b/end.ppst --out C:/tmp/ot715-v1b-resume --seconds 120 --epochs 50000
```

**Confirmed.** The retained driver's SHA-256 is
`fff1b548b0d3535a152db3612630345087915afbd85a605bbc23ddb844cc602e`.
All 13 boot-observer tests passed. The browser-idle cost, reserved-URL
wait cost and guest notification context were **Unknown** at the
V1b endpoint. [V1b findings](../alcatel-ot715/wap-transport-recon.md#speed-baseline) ·
[Later preflight](#v4-readiness-preflight)

### V4 readiness preflight

**Confirmed.** All runs restored an existing checkpoint with the V1b
firmware and deterministic policy. The native `loopback` profile
selected GPRS and used `127.0.0.1` with homepage
`http://origin.test/`. The idle LCD read `GPRS暂时无效` (GPRS
temporarily unavailable). After restore, Right opened the browser
menu and the native address editor accepted the reserved URL.

| Artifact directory under `C:/tmp` | Start → end quantum | Wall | Wall and quantum caps | Stop and end checkpoint | Label |
| --- | ---: | ---: | --- | --- | --- |
| `ot715-ready-probe01` | 127,152 → 134,907 | 166.362 s | 240 s, 40,000 | Operator stop after declining stock GSM fallback, `end.ppst` | Confirmed |
| `ot715-ready-profile` | 134,907 → 155,330 | 275.066 s | 420 s, 40,000 | Operator stop in browser EnterAddress, `end.ppst`. Earlier idle archive retained. | Confirmed |
| `ot715-ready-natural` | 130,276 → 131,088 | 4.774 s | 120 s, 4,096 | Stock reserved-URL attempt reached fallback, `end.ppst` | Confirmed |
| `ot715-ready-context` | 130,276 → 131,088 | 4.802 s | 120 s, 4,096 | Original-profile probe stopped at an unbound peer, `diagnostic-end.ppst` | Confirmed |
| `ot715-ready-loopback-natural` | 153,120 → 156,912 | 8.136 s | 120 s, 8,000 | First OK opened the address action menu, `end.ppst` | Confirmed |
| `ot715-ready-loopback-submit` | 153,120 → 157,184 | 9.037 s | 120 s, 8,000 | Second OK submitted the URL and reached the offline page, `end.ppst` | Confirmed |
| `ot715-ready-loopback-context` | 153,120 → 157,184 | 10.120 s | 120 s, 8,000 | Original pull returned the fixture peer and three bytes, `diagnostic-end.ppst` | Confirmed |
| `ot715-ready-loopback-status` | 153,120 → 156,679 | 8.318 s | 120 s, 8,000 | Synthetic ready reached the Connect entry, `diagnostic-end.ppst` | Confirmed |
| `ot715-ready-connecting` | 153,120 → 156,512 | 10.793 s | 120 s, 8,000 | Matching `0%` wait frame, `connecting.ppst` | Confirmed |

**Confirmed.** No cap fired. In `ot715-ready-loopback-submit/receipt.json`
the restore took 1.026 s. The restored frame was captured at 1.039 s,
the final OK contact began at 7.014 s, the wait branch ran at 7.249 s,
and the `0%` frame was captured at 7.514 s. There were zero NOR
programs. Submit to the wait branch took 0.235 s. Submit to the
corresponding frame took 0.501 s.

| Clean archive under `C:/tmp` | Quantum | SHA-256 | Label |
| --- | ---: | --- | --- |
| `ot715-ready-profile/browser-idle.ppst` | 153,120 | `190758f3f8fca2d82735cfd6312191eeb72deac871206dbba5e70b78962d33bf` | Confirmed |
| `ot715-ready-loopback-submit/address-entry.ppst` | 156,098 | `02bd8844ebe92e416017f1542f88c0dd19defb90e8aa4e5a3271e15abff6c3c7` | Confirmed |
| `ot715-ready-connecting/connecting.ppst` | 156,512 | `abfe111b2759c35187761e9d72a62251ba9595d33189981579ba876be8919d98` | Confirmed |

**Confirmed.** The restored idle LCD is
`ot715-ready-loopback-submit/001-restored-browser-idle.png`
(packed LCD SHA-256
`3aca45fcb2a0ba093d9b207abc3c26de13a737b1fea48048895367a06e757b4e`).
The wait LCD is `ot715-ready-loopback-submit/018-native-frame.png`
(packed LCD SHA-256
`c117244aba7ad102b4266dbede737f6e47387cad99125df2c85fc331f2c59106`).
The isolated context probes used no host sockets.
[Context and readiness](../alcatel-ot715/wap-bearer-boundary.md#readiness-preflight)

#### Preflight resume commands

**Confirmed.** This command repeats the wait capture. Use
`--context-probe` or `--ready-probe` in place of `--stop-at-wait`
to repeat the corresponding diagnostic from the same clean archive.
Choose a new output directory for each invocation.

```powershell
$env:OT715_FIRMWARE = 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-readiness-tools/verify-preflight.py --firmware $env:OT715_FIRMWARE --checkpoint C:/tmp/ot715-ready-profile/browser-idle.ppst --out C:/tmp/ot715-ready-connecting-repeat --seconds 120 --epochs 8000 --from-idle --stop-at-wait
```

**Inferred.** For a bounded continuation from a clean endpoint in the
stage table, set `$endpoint` to that archive. The driver captures
the restored screen and accepts physical key or bounded advance
commands. Use the clean idle archive when repeating a synthetic test.

```powershell
$endpoint = 'C:/tmp/ot715-ready-connecting/connecting.ppst'
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-v1b-tools/run.py --firmware $env:OT715_FIRMWARE --checkpoint $endpoint --out C:/tmp/ot715-ready-continue --seconds 120 --epochs 8000
```

**Confirmed.** The retained preflight driver SHA-256 is
`3b2e1c0795f636d46af7c96389778e4cd364ee67ffda3c70d76da0732b521997`.
This preflight preceded the adapter and delivery runs below.

### V4 delivery and flag-off controls

**Confirmed.** The delivery runs started at quantum 153,120 from the
verified OT-715 browser-idle archive with deterministic timing and the
GPRS-only loopback profile. The controls and all delivery attempts
retained end archives. No run needed more than ten minutes.

| Directory under `C:/tmp` | Start → end quantum | Caps | Actual stop and wall | NOR programs | End checkpoint | Label |
| --- | ---: | --- | --- | ---: | --- | --- |
| `ot756-v4-flag-off` | 466,839 → 467,381 | 120 s, 512 post-handoff epochs | Epoch cap, 12.220 s including archive | 0 | `end.ppst` | Confirmed |
| `ot715-v4-flag-off` | 153,120 → 156,512 | 24 s, 8,000 quanta | Matching `0%` frame, 13.211 s | 0 | `connecting.ppst` | Confirmed |
| `ot715-v4-w1` | 153,120 → 157,624 | 24 s, 12,000 quanta | Native state 2, 13.726 s | 0 | `end.ppst` | Confirmed |
| `ot715-v4-w1-replay` | 153,120 → 157,624 | 24 s, 12,000 quanta | Native state 2, 12.847 s | 0 | `end.ppst` | Confirmed |
| `ot715-v4-w2` | 153,120 → 158,778 | 36 s, 14,000 quanta | Text reject LCD after Reply, 15.866 s | 0 | `end.ppst` | Confirmed |
| `ot715-v4-w2-compiled` | 153,120 → 158,778 | 36 s, 14,000 quanta | Compiled deck LCD, 17.249 s | 89 | `end.ppst` | Confirmed |
| `ot715-v4-w3` | 153,120 → 160,435 | 90 s, 24,000 quanta | Wall cap after POST and before acknowledgement LCD, 90.011 s | 89 | `end.ppst` | Confirmed |
| `ot715-v4-w3-repeat` | 153,120 → 161,520 | 90 s, 24,000 quanta | Acknowledgement LCD, 22.191 s | 89 | `end.ppst` | Confirmed |

**Inferred planning.** The W1 wall cap combines the V1 preflight's
4-second restore, 18-second navigation and 2-second wait allowances.
W2 adds 12 seconds to observe the method Reply and LCD settling. W3
adds time for form interaction with the same starting archive. Only
the initial W3 attempt reached its wall cap.

**Confirmed.** In the OT-756 flag-off control the POST handoff occurred
at epoch 466,869. Normalized archive SHA-256
`c81ee8afc542eb651e266e52ee2e8f8d51911b71506adf53269c30959e49d104`
and NOR-sector SHA-256
`2e46b84e6cb76b8af42d7d96ef4131ead111e47048ea2a52bac514bea5fa544f`
match the Task U ledger. In the OT-715 control the normalized SHA-256
of both the V1 preflight and the V4 flag-off archive is
`cbb7eb40981f464664932e036859ef7801bb62e44d11d3a3a339bafd1c427222`.
The browser wait frame had LCD SHA-256
`c117244aba7ad102b4266dbede737f6e47387cad99125df2c85fc331f2c59106`
in both runs. [State hash procedure](#l3-task-u-flag-off-control)

**Confirmed.** W1 live and replay produced byte-identical
`wap-udp.jsonl` files and reached native session state 2 at
quantum 157,364. Delivery receipts, datagram dumps and LCD captures
are retained in the table directories. The V4 driver SHA-256 is
`4a13cc6b781975207b3abdbc53514063c09824d1ee312db1630f631c0ac3fcfc`.
[Delivery and replay commands](../alcatel-ot715/wap-transport-results.md#run-commands)

#### Flag-off control resume commands

**Confirmed.** To reproduce the control, use the same saved inputs and
a new output directory. For a passive OT-756 continuation from q467,381,
use the new `end.ppst` and sibling `end-profile.json` and add
`--resume-after-handoff`. The OT-715 clean end archive is suitable for
the headless endpoint continuation above.

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
py -V:Astral/CPython3.14.7 -u C:/tmp/ot756-task-t-512/observe-bearer.py --firmware $env:OT756_FIRMWARE --checkpoint C:/tmp/ot756-task-q/handoff.ppst --profile C:/tmp/ot756-task-q/handoff-profile.json --out C:/tmp/ot756-v4-flag-off-repeat --epochs 512 --seconds 120
$env:OT715_FIRMWARE = 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-readiness-tools/verify-preflight.py --firmware $env:OT715_FIRMWARE --checkpoint C:/tmp/ot715-ready-profile/browser-idle.ppst --out C:/tmp/ot715-v4-flag-off-repeat --seconds 24 --epochs 8000 --from-idle --stop-at-wait
```

### W2 media decoder follow-up

**Confirmed.** All four runs restored `ot715-ready-profile/browser-idle.ppst`
at quantum 153,120 and stopped after the method reply and LCD settle at
quantum 158,778. The wall and quantum caps matched V4 W2. The receiver
used only `127.0.0.1:9201` with `http://origin.test/`.

| Directory under `C:/tmp` | Caps | Actual stop and wall | NOR programs | End checkpoint | Label |
| --- | --- | --- | ---: | --- | --- |
| `ot715-wml-rom-text` | 36 s, 14,000 quanta | Unsupported media LCD, 17.398 s | 0 | `end.ppst` | Confirmed |
| `ot715-wml-rom-compiled` | 36 s, 14,000 quanta | First card LCD, 16.270 s | 89 | `end.ppst` | Confirmed |
| `ot715-wml-window-compiled` | 36 s, 14,000 quanta | First card LCD, 16.530 s | 89 | `end.ppst` | Confirmed |
| `ot715-wml-default-profile` | 36 s, 14,000 quanta | First card LCD, 17.106 s | 89 | `end.ppst` | Confirmed |

**Confirmed.** The first two runs added ROM probes to the V4 headless
driver. The third exercised the Internet menu's session controller from
headless mode. Enabling Internet attached the adapter and reproduced the
compiled reply and LCD. The fourth loaded the bundled profile directly. Its
WAP UDP trace matched the earlier ROM-probe compiled trace byte for byte.
Each run retains `receipt.json`, `receiver.log`, and `016-endpoint.png`.
The text and compiled packed LCD hashes match V4.
[W2 ROM comparison](../alcatel-ot715/wap-transport-results.md#text-wml-rejection)

For a repeat with the bundled profile or the text comparison, use
`Invoke-Ot715WapStage deck 36 14000` with the options in the
[stage table](../alcatel-ot715/wap-transport-results.md#stages). It restores
the clean browser-idle archive and starts a new receiver session. The window
controller repeat uses the command below. For passive continuation from an
end archive, use the command under
[V1b endpoint continuation](#v1b-endpoint-continuation) with `$endpoint`
set to the corresponding `end.ppst`.

```powershell
$env:OT715_FIRMWARE = 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
$output = 'C:/tmp/ot715-wml-window-compiled-' + (Get-Date -Format yyyyMMdd-HHmmss-fff)
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-v4-tools/trace-wml-window.py --firmware $env:OT715_FIRMWARE --checkpoint C:/tmp/ot715-ready-profile/browser-idle.ppst --out $output --stage deck --seconds 36 --epochs 14000 --wap-udp-adapter 127.0.0.1:9201 --compiled
```

## L3 Task U rerun

**Confirmed.** The runs used `runtime-default`, stock NOR timing and
the retained Task Q or F2 checkpoints. The live receiver bound to
`127.0.0.1:9201` with SAR group size 3 and Server SDU Size 309,248.
The adapter receipts report elapsed time before writing the end archive.
Every run retained `end.ppst` and `end-profile.json`.

| Directory under `C:/tmp` | Start → stop epoch | Caps | Actual stop and wall | NOR operations |
| --- | ---: | --- | --- | ---: |
| `ot756-u-rerun-control` | 466,839 → 467,381 | 120 s and 512 post-handoff epochs | Epoch cap, 18.362 s run, 18.859 s with checkpoint | 0 |
| `ot756-u-rerun-u1` | 465,394 → 466,146 | 3,600 s, with a first-datagram gate at 512 epochs | Native state 2 and accepted Server SDU, 21.573 s | 0 |
| `ot756-u-rerun-u1-replay` | 465,394 → 466,146 | 120 s, with a first-datagram gate at 512 epochs | Same state and native SDU store, 26.246 s | 0 |
| `ot756-u-rerun-u2` | 449,039 → 454,017 | 5,400 s, with a 4,096-epoch limit for each preparation phase and 8,192 epochs after POST handoff | The form-return phase reached 4,096 epochs before Submit, 159.114 s | 3,611 |

**Confirmed.** The flag-off control reached the handoff at 466,869.
Its normalized state SHA-256 was
`c81ee8afc542eb651e266e52ee2e8f8d51911b71506adf53269c30959e49d104`.
The SHA-256 across the 15 changed NOR sectors was
`2e46b84e6cb76b8af42d7d96ef4131ead111e47048ea2a52bac514bea5fa544f`.
Both hashes matched the retained Task T archive and the earlier flag-off
control. [Hash procedure](#l3-task-u-flag-off-control)

**Confirmed.** The U1 live and replay `wap-udp.jsonl` files both have
SHA-256 `af3a5d122207dfe57169c2aa24ba06c8c154a941a2b755c5afdadec79b42e4c1`.
The U1 end archive SHA-256 is
`bf1db44e171081003ae8682144e3ffe56e9c1d49fcc114824e7e09050f4ddd01`.
The U2 end archive SHA-256 is
`e21a2504ac118df55bdf6d0a3f9519680a8ec6263541d09ca53e53fcd31dec79`.
The two live runs have receiver logs and datagram dumps in their
sibling `-receiver` directories. U2 reached state 2 at epoch 449,921,
then reached the form-return gate at 454,017 with no POST. U3 was left
unrun. [Stage results](bearer-adapter-results.md#task-u-rerun)

### Task U rerun commands

These commands record the driver at commit `ccf5f0af`. For the revised
`--warm-post-session` flow, use the [current U2 rerun command](#rerun-u2-from-the-loaded-form).

Set the external firmware and use fresh output directories. The F0
staged checkpoint and retained form checkpoints have their own profiles.

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
$f0 = 'C:/tmp/ot756-gprs-f0-live'
$campaign = 'C:/tmp/ot756-forms-clean-20261225-143919-113'
py -V:Astral/CPython3.14.7 -u C:/tmp/ot756-task-t-512/observe-bearer.py --firmware $env:OT756_FIRMWARE --checkpoint C:/tmp/ot756-task-q/handoff.ppst --profile C:/tmp/ot756-task-q/handoff-profile.json --out C:/tmp/ot756-u-rerun-control-repeat --epochs 512 --seconds 120
```

For U1 and U2, start the following receiver in a separate terminal.
Restart the receiver between stages with a fresh output directory.
Use that same directory for U2's `--receiver-output`.

```powershell
py -V:Astral/CPython3.14.7 -u scripts/wap_reference_receiver.py --bind 127.0.0.1 --port 9201 --group-size 3 --server-sdu-size 309248 --output C:/tmp/ot756-u-rerun-u2-receiver-repeat --hex-dumps
```

```powershell
py -V:Astral/CPython3.14.7 -u scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$f0/staged.ppst" --profile "$f0/end-profile.json" --out C:/tmp/ot756-u-rerun-u1-repeat --seconds 3600 --resume-after-handoff --wap-udp-adapter 127.0.0.1:9201
py -V:Astral/CPython3.14.7 -u scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$f0/staged.ppst" --profile "$f0/end-profile.json" --out C:/tmp/ot756-u-rerun-u1-replay-repeat --seconds 120 --resume-after-handoff --wap-udp-replay C:/tmp/ot756-u-rerun-u1/wap-udp.jsonl
```

For U2, the expected reply is the Task S receiver's fixed XHTML page for
the retained staged entity. The synthetic receipt below is only an input
to the paint comparison. Its output directory is separate from the live
receiver.

```powershell
$fixture = 'C:/tmp/ot756-u-rerun-fixtures-repeat'
$env:OT756_U_F0_STAGED_ENTITY = "$f0/staged-entity.bin"
$env:OT756_U_REPLY_FIXTURE = $fixture
@'
from os import environ
from pathlib import Path
from wap_reference_receiver import Receiver, Session, WAP_FORM

root = Path(environ['OT756_U_REPLY_FIXTURE'])
body = Path(environ['OT756_U_F0_STAGED_ENTITY']).read_bytes()
page = Receiver(root / 'expected-f0').save_post(
    ('127.0.0.1', 0), 1, Session(1, 309248, 1200, 0),
    'http://origin.test/upload', WAP_FORM, b'', body)
(root / 'f0-reply.xhtml').write_bytes(page)
'@ | py -V:Astral/CPython3.14.7 -
$f0Digest = (Get-FileHash -LiteralPath fixtures/openwave-forms/F0.XHTML -Algorithm SHA256).Hash.ToLowerInvariant()
py -V:Astral/CPython3.14.7 -u scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$campaign/F2/path-confirmed.ppst" --profile "$campaign/fixtures-ready.json" --out C:/tmp/ot756-u-rerun-u2-repeat --seconds 5400 --observation-epochs 8192 --warm-post-session --staged-sha256 1449b2a623f5958a0fad34756e5130b7f8e980c231ddc07e26b743ac0bb74a1a --part-sha256 $f0Digest --expect-document "$fixture/f0-reply.xhtml" --receiver-output C:/tmp/ot756-u-rerun-u2-receiver-repeat --wap-udp-adapter 127.0.0.1:9201
```

Use the following commands for passive observations from the saved end
checkpoints. To repeat a live session, start from the earlier archive
used in the stage command. The receiver's session is outside the guest
archive and past ingress epochs are skipped on replay.

```powershell
$run = 'C:/tmp/ot756-u-rerun-control'
py -V:Astral/CPython3.14.7 -u C:/tmp/ot756-task-t-512/observe-bearer.py --firmware $env:OT756_FIRMWARE --checkpoint "$run/end.ppst" --profile "$run/end-profile.json" --out "$run-resume" --epochs 512 --seconds 120 --resume-after-handoff

# Select ot756-u-rerun-u1, ot756-u-rerun-u1-replay, or ot756-u-rerun-u2.
$run = 'C:/tmp/ot756-u-rerun-u2'
py -V:Astral/CPython3.14.7 -u scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$run/end.ppst" --profile "$run/end-profile.json" --out "$run-resume" --seconds 120 --observation-epochs 512 --resume-after-handoff --wap-udp-replay "$run/wap-udp.jsonl"
```

## L3 U2 post-Connect follow-up

**Confirmed.** These runs used `runtime-default` and stock NOR timing.
The first four restored `C:/tmp/ot756-gprs-f0-live/staged.ppst` at epoch
465,394 with `end-profile.json` from the same directory. The successful
live run restored `C:/tmp/ot756-forms-clean-20261225-143919-113/F2/loaded.ppst`
at epoch 428,671 with the campaign's `fixtures-ready.json`. The loaded
archive SHA-256 is
`e275dcdd03a082bcb23229917e2599884e91745624db757c48bfd1e0be1cbe1a`.
Each output directory below is under `C:/tmp` and retains `end.ppst`,
`end-profile.json`, `receipt.json` and `wap-udp.jsonl`.

| Output directory | Configuration | Stop | End epoch | Wall | NOR operations |
| --- | --- | --- | ---: | ---: | ---: |
| `ot756-u2-header-page` | Live with code-page acknowledgment | 8,192-epoch cap within 5,400 s | 473,586 | 170.505 s | 2,577 |
| `ot756-u2-receive-wait` | Live with code-page acknowledgment and mailbox receive | 8,192-epoch cap within 5,400 s | 473,586 | 236.566 s | 6,786 |
| `ot756-u2-queue-replay` | Replay of `ot756-u2-receive-wait` with browser queue probes | 1,500-epoch cap within 120 s | 466,894 | 38.820 s | 515 |
| `ot756-u2-routing-replay` | Same replay with proxy-selection and activation probes | 512-epoch cap within 90 s | 465,906 | 12.503 s | 0 |
| `ot756-u2-fresh-submit` | Live GET initialization, F2 reload and native F0 Submit | Exact POST and native reply paint before the 8,192-epoch or 5,400 s cap | 475,272 | 1,205.590 s | 8,950 |

**Confirmed.** The successful run's `staged.ppst` and `end.ppst` SHA-256
values are `77741dd9b3413017dcb32a46670720c4a30659547619ed72d1ab9014b1adbf05`
and `c1d10833c0667bd4a39cfe006b2556447307c8ebf456a41815521eda992cf106`.
The terminal receiver wrote `entity.bin`, `part-001.bin`, and its receipt
in `C:/tmp/ot756-u2-fresh-submit-receiver/post-u65u7xds`.
[Result and hashes](bearer-adapter-results.md#u2-post-connect-follow-up)

### Rerun U2 from the loaded form

Use the `F2/loaded.ppst` checkpoint from the campaign above or the same
form checkpoint and its matching profile on your host. Use a fresh
receiver process and new output directories. The later `staged.ppst`
retains an established guest session whose live UDP peer and receiver
session are external to the checkpoint. The loaded-form route establishes
both sides afresh. The recorded rerun took about 20 minutes with stock
timing.

Start the terminal fixture in one PowerShell window from the repository
root. Choose a new output path and use the same path in the emulator
command.

```powershell
py -V:Astral/CPython3.14.7 -u scripts/wap_reference_receiver.py --bind 127.0.0.1 --port 9201 --group-size 3 --server-sdu-size 309248 --output C:/tmp/ot756-u2-repeat-receiver --hex-dumps
```

In a second PowerShell window, generate the expected page in a separate
directory from the retained 828-byte staged entity. Then run the live
check from the loaded form.

```powershell
$env:OT756_FIRMWARE = 'C:/firmware/ot756.bin'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
$env:OT756_U_F0_STAGED_ENTITY = 'C:/tmp/ot756-gprs-f0-live/staged-entity.bin'
$env:OT756_U_REPLY_FIXTURE = 'C:/tmp/ot756-u2-repeat-expected'
$campaign = 'C:/tmp/ot756-forms-clean-20261225-143919-113'
@'
from os import environ
from pathlib import Path
from wap_reference_receiver import Receiver, Session, WAP_FORM

root = Path(environ['OT756_U_REPLY_FIXTURE'])
body = Path(environ['OT756_U_F0_STAGED_ENTITY']).read_bytes()
page = Receiver(root / 'fixture').save_post(
    ('127.0.0.1', 0), 1, Session(1, 309248, 1200, 0),
    'http://example.invalid/upload/', WAP_FORM, b'', body)
(root / 'f0-reply.xhtml').write_bytes(page)
'@ | py -V:Astral/CPython3.14.7 -
py -V:Astral/CPython3.14.7 -u scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$campaign/F2/loaded.ppst" --profile "$campaign/fixtures-ready.json" --out C:/tmp/ot756-u2-repeat --seconds 5400 --observation-epochs 8192 --warm-post-session --staged-sha256 1449b2a623f5958a0fad34756e5130b7f8e980c231ddc07e26b743ac0bb74a1a --part-sha256 f954441891946b906926b02ba107b3e9c90070f706fc27d4c171b15744b145bd --expect-document "$env:OT756_U_REPLY_FIXTURE/f0-reply.xhtml" --receiver-output C:/tmp/ot756-u2-repeat-receiver --wap-udp-adapter 127.0.0.1:9201
```

Check `receipt.json` for the stop `matching POST received and native
browser painted the exact receiver reply`, the matching `received_post`
and the native paint PNG. Stop the receiver after the driver exits.

### Trace and resume commands

In the environment above, this command repeats the original proxy-selection
and queue-clear observation without network. The output directory must be new.

```powershell
$f0 = 'C:/tmp/ot756-gprs-f0-live'
$trace = 'C:/tmp/ot756-u2-receive-wait/wap-udp.jsonl'
py -V:Astral/CPython3.14.7 -u scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$f0/staged.ppst" --profile "$f0/end-profile.json" --out C:/tmp/ot756-u2-routing-replay-repeat --seconds 90 --observation-epochs 512 --resume-after-handoff --staged-sha256 1449b2a623f5958a0fad34756e5130b7f8e980c231ddc07e26b743ac0bb74a1a --receiver-output C:/tmp/ot756-u2-receive-wait-receiver --wap-udp-replay $trace
```

Set `$run` to any output directory in the follow-up table to resume a
passive bounded observation from its end checkpoint. This uses the
existing trace and will not generate a new receiver receipt.

```powershell
$run = 'C:/tmp/ot756-u2-fresh-submit'
py -V:Astral/CPython3.14.7 -u scripts/check_ot756_wap_udp.py --firmware $env:OT756_FIRMWARE --checkpoint "$run/end.ppst" --profile "$run/end-profile.json" --out "$run-resume" --seconds 120 --observation-epochs 512 --resume-after-handoff --wap-udp-replay "$run/wap-udp.jsonl"
```

## Task W U3 runner

**Confirmed on the host.** The runner can publish a guest and receiver
checkpoint pair and verify both file hashes before recovery. A host test
reopened the receiver during a 109,046-byte synthetic body with SAR group
size 3, recovered the outstanding group and reproduced the entity and
part bytes. **Unknown.** The emulator's U3 delivery, per-group timing and
live restore behavior. Task W ran no emulator.
[Setup, caps and summary](u3-runbook.md)

Run these commands from the checkout using the directory printed by the
runner. `RESUME.txt` contains the exact command for the current directory.

```powershell
$run = Get-ChildItem .\out\u3 -Directory | Sort-Object Name | Select-Object -Last 1
.\scripts\ot756_campaign\run_u3_l3.bat status --directory $run.FullName
.\scripts\ot756_campaign\run_u3_l3.bat resume --directory $run.FullName
.\scripts\ot756_campaign\run_u3_l3.bat summarize --directory $run.FullName
```

**Confirmed in code.** The runner uses the newest hash-checked pair at
a post-handoff observation boundary and uses the F2 seed when no such
pair exists. Archive writes finish before a cooperative stop returns.
Guest-only end and periodic diagnostic archives remain available for
inspection. Each attempt retains its epoch trace, and its stop and wall
time are included in the campaign status.

### Native U2 smoke and checkpoint restore

**Confirmed.** The Windows runner at commit
`7b0487d71359e1e901e801467dd1aaa894ce0566` completed `smoke` under L3.
The run directory was `out/u3/20261228-095031-594322`. No cap was hit.

| Attempt | Start → end epoch | Active wall time | Stop |
| --- | ---: | ---: | --- |
| 1 | 428,671 → 474,647 | 1,017.576 s | Deliberate pause after the native handoff |
| 2 | 474,647 → 475,272 | 17.567 s | Matching POST and native reply paint |

**Confirmed.** The runner restored `checkpoints/pair-0001-000000474647`
with a fresh receiver. Both saved files matched the hashes in the pair
manifest, and the second driver receipt named the same guest archive
hash. The resumed trace carried the POST with TID `0x03BD` at epoch
474,678. The total was 1,035.143 seconds, with nine outbound and four
inbound UDP datagrams across both attempts.

**Confirmed.** The final summary reports `DELIVERED`. The WTP Invoke
carried one 923-byte WSP payload containing the 828-byte multipart
entity. Decoding the resumed trace reproduced the staged entity and the
783-byte `F0.XHTML` fixture byte for byte. Both SHA-256 values match the
receiver receipt. The native frame reads `Upload received` and
`783 bytes. SHA-256 f9544418.`. No group ACKs or retransmissions were
observed in this single-datagram POST.

**Confirmed.** The smoke validated native U2 resume at handoff.
Repeat it with `.\scripts\ot756_campaign\run_u3_l3.bat smoke`. For the
full fresh transfer, see [U3 delivery](#native-u3-full-jar-delivery).
[U3 runbook](u3-runbook.md#start-the-campaign)

### Native U3 stall at the third group ACK

**Confirmed.** Both attempts used the retained F2 form at epoch 428,671
and stock L3 timing.

| Run directory under `out/u3` | End epoch | Wall time | Stop | Entity received |
| --- | ---: | ---: | --- | ---: |
| `20261228-101252-668599` | 518,147 | 1,948.419 s | Ctrl-C | 8,230 bytes |
| `20261228-105149-258935` | 586,340 | 3,471.763 s | 30-minute inactivity cap | 8,230 bytes |

**Confirmed.** In the second run the receiver sent ACK 6 and the host
queued it at epoch 476,498. The firmware pulled it at epoch 504,789 and
sent PSNs 7–9 at epochs 504,833–504,843. The receiver's 120-second
transaction lifetime had expired in the roughly 554-second interval.
The cap waited 30 minutes after those last datagrams. Neither run hit
its total wall budget.

**Confirmed on the host.** Under the revised idle policy, replay of the
captured request and delay retained all the earlier segments, ACKed PSN
9, and accepted 12,345 bytes. A separate fake-clock test covered a full
109,046-byte synthetic body over successive delayed groups. The later
stall archives lack the expired transaction. The paired archive
`pair-0001-000000476345` from the second run predates the POST packets.
[Receiver timeout diagnosis](bearer-adapter-results.md#u3-sar-transaction-expiry)

### Native U3 receiver timeout validation

**Confirmed.** The validation tested whether the revised receiver would
retain the incomplete POST across the delayed ACK and accept PSNs 7–9.
Commit `f813d0dfce3ede7675a863b90edb6ba7d56e448e` restored a copy of
`pair-0001-000000476345` in
`C:/tmp/ot756-u3-sar-idle-check-f813d0df` using L3 stock timing. It
paused on the configured 850-second wall cap at epoch 521,633.
The runner measured 850.498 seconds and zero NOR operations.

**Confirmed.** The receiver ACKed PSNs 0, 3, 6, 9 and 12 with zero POST
retries. The resumed trace carried 16,460 entity bytes that matched
the original staged entity prefix byte for byte. In the final saved pair
`pair-0002-000000521633`, both archive hashes matched the manifest.
The receiver snapshot retained the partial POST with next PSN 13, and
the adapter snapshot retained the pending ACK 12 (`98 83 bd 19 0c`).
The validation stopped on its wall cap. A later
[fresh run delivered the full entity](#native-u3-full-jar-delivery).

The isolated validation directory contains the exact 12-hour continuation
launcher. It selects the checkout at the recorded commit and reuses the
verified pair.

```cmd
C:\tmp\ot756-u3-sar-idle-check-f813d0df\resume-12h.bat
```

### Native U3 full JAR delivery

**Confirmed.** The fresh run `out/u3/20261228-121323-055569` used commit
`e4a17abb2b8d25294aa9e99d32e8b67cc60d3cc9` and the retained
`F2/loaded.ppst` at epoch 428,671, with `runtime-default` and stock NOR
timing. It stopped at epoch 872,481 after the receiver matched the POST
and Openwave painted its reply. The runner measured 9,139.523 seconds
(2 h 32 min 20 s rounded), with 8,950 NOR operations. The 43,200-second
total cap and 1,800-second inactivity cap did not fire.

| Event | Epoch |
| --- | ---: |
| Native POST handoff | 476,344 |
| First POST Invoke, PSN 0 | 476,381 |
| Final Segmented Invoke, PSN 80 | 843,511 |
| Result available to adapter | 843,513 |
| Native method Reply | 843,514 |
| Handset ACK for Result | 843,516 |
| End checkpoint after XHTML paint | 872,481 |

**Confirmed.** From the receiver's first POST Invoke to the Result took
7,532.022 seconds. The receiver trace shows 13 waits longer than 120
seconds between a group ACK and the next segment, from 457.531 to
886.179 seconds. The full session produced 89 outbound and 31 inbound
datagrams, 27 group ACKs and zero POST retries. WTP payload lengths for
the POST were 95 bytes once, 1,401 bytes 53 times, 1,313 bytes 26 times
and 655 bytes once. These payload lengths include the WSP prefix in
PSN 0. Their sum is the 109,141-byte WSP PDU.

**Confirmed.** The end checkpoint is `segments/0001/end.ppst` alongside
`end-profile.json`. Its SHA-256 is
`077828549a14efe04ff81b5b3086e6d4738a28cd13529944d2c3003ad454b910`.
`summary.txt` records `DELIVERED`. The final driver receipt, epoch trace
and `frame-07-browser-paint.png` are in `segments/0001`.
[Exact bytes and native reply](bearer-adapter-results.md#u3-full-jar-delivery)

Run the command below from the checkout to repeat from the loaded form.
The runner creates a new output directory and retains the command and
profile for any checkpoint recovery.

```cmd
.\scripts\ot756_campaign\run_u3_l3.bat run
```

## L3 U4 host audit and resume

**Confirmed.** Offline reconstruction from slot 2 and stock firmware
identified a 308,970-byte `/UD/JAVA/MetalGear.JAR` matching the host hash.
The save contains the committed NOR, so its external NVRAM export is
optional for the run. Normalized state and NOR-sector SHA-256 values in
all three retained Task T/U/V4 flag-off archives matched the ledger
[hash procedure](#l3-task-u-flag-off-control). No emulator epochs were
run for this check and no emulator cap fired.

**Inferred.** With a WSP length quote for the longer attachment name,
U4 was expected to need 309,037 multipart bytes and 309,132 WSP bytes, with
116 bytes of headroom below the 309,248-byte WSP Server SDU. The later slot 3
capture confirmed these values. [Native slot 3 results](#u4-slot-3-native-runs)

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat audit
.\scripts\ot756_campaign\run_u4_l3.bat preflight
.\scripts\ot756_campaign\run_u4_l3.bat all --keep-awake
$d = 'out\u4\<timestamp>'
.\scripts\ot756_campaign\run_u4_l3.bat resume --directory $d
.\scripts\ot756_campaign\run_u4_l3.bat resume --directory $d --full-seconds 172800
```

For native pauses, use the exact resume command in the campaign's
`RESUME.txt`. A transport checkpoint includes the guest, receiver and
epoch, with a hash of committed NOR. Preparation and transfer outputs
remain under the per-run directory. [What to paste](u4-runbook.md#read-the-result)

### U4 preparation stopped at Home

**Confirmed.** The user-run attempt `out/u4/20261228-194509-231956` last
reported epoch 199,964 at 840 s. Its capture after Ctrl-C showed Home, its
journal recorded zero completed XHTML imports, and there were zero WDP
datagrams. Ctrl-C stopped the attempt before a cap fired. The stopped run
had no preparation checkpoint beyond the stock-timing seed.

**Confirmed.** The native flush query at `0x03B35174` accepts reclaim
states 0, 5 and 6 as idle for reclaim. The runner used only 5 in its
first attempt. **Unknown.** The live reclaim state when the user stopped
the run. The updated runner reports the native view, queue, reclaim and
pending NOR state independently. Start a fresh campaign with the same
`all` command to use the updated preparation path.
[Runbook](u4-runbook.md#start-and-resume)

**Confirmed.** The next user run, `out/u4/20261228-202017-632904`, reached
epoch 202,608 at 960 s while waiting for native Home. It held view 27,
queue 0 and reclaim 5, with no pending NOR or datagrams. The runner's
Home check accepted only view 28 even though the ROM initializes Home
27 at `0x03D8EA06` and Home 28 at `0x03D91C30`. The handset observation
identifies 27 as static Home and 28 as GIF Home. The shared WAP navigation
accepts both views, including U4 preparation and WAP launch.
**Unknown.** Native U4 import and delivery after this fix.

### U4 preparation passed and inline typing stopped

**Confirmed.** The user run `out/u4/20261228-204000-217439` imported all
three XHTML fixtures, verified the native GET, and painted F2 at epoch
195,638. Its paired preparation took 1,246.901 s, with WSP state 2 and
negotiated client and server SDUs of 1,200 and 309,248 bytes. The small
stage stopped before submit at epoch 207,124 after 261.387 s.

**Confirmed.** Native producer `0x03EC2710` accepted the first character
`f`. The failed-stage archive still held event type 2 with value
`0x66` at `0x03397400`. The host's delivery limit expired after 4,096
opportunities, cancelling the remaining 21 host characters. The original
pump at `0x03E6E424` calls the priority-queue consumer at `0x03EC27EC`.
The U4 driver now dispatches the already-posted event, only with an idle
browser dispatcher and a verified GUI receive frame. The event remains
guest-owned and the host observes its delivery before posting the next
character. **Unknown.** Native small POST delivery after the fix.

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat all --keep-awake --prepared-from 'out\u4\20261228-204000-217439'
```

**Confirmed.** In `out/u4/20261228-212641-588162` the native pump
dispatched and confirmed ten characters, leaving `file:/UD/H` in the
field. At the 1,200-second diagnostic save, the OT-756 save preflight
cancelled the remaining 12 queued host characters. Small stopped before
submit at epoch 235,771 after 1,201 s. The runner now defers routine
diagnostic saves during pending or active typing and reports the character
counts in its progress lines. **Unknown.** Native completion of small
after this fix.

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat all --keep-awake --prepared-from 'out\u4\20261228-212641-588162'
```

### U4 small delivery and full allocation failure

**Confirmed.** Run `out/u4/20261228-221557-980387` used
`b233cb8c`. Preparation completed at epoch 195,638 in 1,221.398 s.
Small reached the deliberate POST checkpoint at epoch 284,843,
restored it, and painted the receiver's reply at epoch 285,495 after
1,855.584 s. The receiver matched the 828-byte entity and the 783-byte
F0 attachment.

**Confirmed.** Full entered the exact JAR path and loaded its 308,970
bytes at `0x03331C80`. Hashing that extent in the stopped guest archive
matches the supplied JAR. The original serializer called resize from
`0x03F3C4EE` through `0x03EEA2C4`. At `0x03ECBF2C` the allocator had
returned zero for the 309,037-byte request. The request needed a 309,052-byte
heap block. The stopped archive's original allocator list showed a
193,260-byte largest free block across its 614,400-byte and 262,144-byte
regions. No POST reached the receiver. Full stopped after 1,900.092 s at
epoch 295,774. No wall or stall cap fired.

**Confirmed.** Event `0x91` with tag `0x8141` was emitted after the
allocation failure. The queued25 trap was the subsequent error-cleanup
store at `0x0001BD1E`, called from `0x03B7E170`, in the browser task
with Source1 armed and no active Source1 handler. The updated runner
records the proved resize failure before that cleanup and reports
`STAGING_FAILED`. The full-only retry reuses the verified prepared pair
and the recorded small comparison. Host verification used the retained
archives without stepping the emulator. **Unknown.** The exact maximum
attachment size between the delivered factory JAR and this failed case.

The retained crash status has an internal `U3` case label from the shared
transfer driver. The top-level summary identifies U4, slot 2, and a
309,037-byte expected entity. The later slot 3 allocation-stop archive
has the same stock free-list layout as this crash archive.
[Earlier-run and heap comparison](openwave-stock-heap.md#earlier-u3-runs-and-the-first-u4-crash)

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat full --keep-awake --prepared-from "out\u4\20261228-221557-980387"
```

### U4 full retry with additional browser memory

**Confirmed (host-only).** The prepared guest at epoch 195,638 has the
original auxiliary-to-main allocator chain and a verified receiver pair.
The opt-in retry appends a 1 MiB virtual region at `0x04000000`. It uses
the ROM's free-block and region-link format from `0x03ECBA90` and
`0x03ECB5C8`. The free block is 1,048,572 bytes after its end marker.
The stock region headers and handle table stay at their native addresses.
The runner preserves the native file read, multipart serializer, and WSP
sender. It records the extra mapping in subsequent full-stage checkpoints.
The host check restored the actual prepared pair's guest, applied the arena
to a disposable copy, saved and restored the expanded profile. Epoch 195,638
and the original checkpoint hash held throughout, with guest execution
disabled. The native slot 3 run below subsequently measured delivery with
the same size of virtual region. [Native slot 3 results](#u4-slot-3-native-runs)

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat full --keep-awake --extra-openwave-heap --prepared-from "out\u4\20261228-221557-980387"
```

### U4 post-reboot slot 3 seed

**Confirmed (host-only).** The supplied `slot3.ppst` describes the 12-entry
native menu (view 264) at epoch 101,846. It contains the byte-identical
308,970-byte JAR and uses stock NOR timing. A restore and re-save using
`runtime-default` preserved the epoch and RAM SHA-256
`bf11a0f6a5443ae58a00b9eb137040b5a6f0e3d56e382f3de6867ce682a5e5c8`.
The reconstructed NOR SHA-256 before and after was
`ae7a7e717007a1d83d9ced11924708ef29860b92525ec5b68356f20b8963f104`.
The restore used no external NVRAM and advanced zero epochs.
[Slot 3 manifest](../../../fixtures/ot756-states/u4/u4-slot3-inputs.manifest.json)

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat all --keep-awake --extra-openwave-heap
.\scripts\ot756_campaign\run_u4_l3.bat resume --directory "out\u4\<run-id>" --keep-awake
```

### U4 slot 3 native runs

The user-run logs dated 2026-12-30 identify `27f557ad` and `4a057a54` as the
base revisions and report a dirty tree for both. Both used the same slot 3
archive, supported external firmware, stock NOR timing, and a loopback
receiver offering a 309,248-byte Server SDU. This comparison records the two
observed configurations. Their wall times are specific to each run.

| Local run ID and browser heap | Prepare through F2 paint | Small POST with paired resume | Full stage |
| --- | --- | --- | --- |
| `20261230-114442-700428`, stock | 1,605.625 s, epoch 146,014 | 2,526.392 s, epoch 231,686 | `STAGING_FAILED` at epoch 241,963 after 2,187.896 s. The receiver saw zero POST body bytes. |
| `20261230-175757-397558`, extra 1 MiB | 1,323.838 s, epoch 146,014 | 2,118.085 s, epoch 231,686 | `DELIVERED` at epoch 400,067 after 5,857.325 s. The receiver got all 309,037 bytes and the browser painted the reply. |

Both small stages paused at epoch 231,033 with no POST body received, then
restored the guest and transport into a fresh receiver. The final small
entity and attachment matched in both runs. The full stages started
independently from their respective prepared F2 boundaries.

The stock multipart request needed 309,052 bytes after allocator rounding
and headers. The diagnostic at `0x03ECBF2C` reported a largest free block
of 193,260 bytes. The full delivery with the extra arena reached native
POST handoff at epoch 241,027 and native reply at epoch 399,441. Neither
full stage reached a configured cap.

The local run directories are under `out/u4/`. Each campaign summary records
the outcome. The successful full segment retains the receipt, staged entity,
captured datagrams, segment ledger, and browser paint frame. An offline
check reassembled the complete WSP request from the captured POST segments,
compared the entity byte for byte with native staging, and verified the
attachment digest and the small guest/transport pair hashes. The campaign
tests passed all 49 cases without executing guest firmware during this
documentation review. [Delivery evidence](bearer-adapter-results.md#u4-installed-jar-delivery)

The follow-up heap audit identified the adjacent live source block, measured
free space by region, and derived the optimistic 291,792-byte attachment
bound for this multipart layout. A slot 3 stock size sweep remains open.
[Stock heap research record](openwave-stock-heap.md)

### U4 193260-byte stock-heap seed

**Confirmed (host-only).** `slot2_193260.ppst` restored the 12-entry menu
at epoch 385,522 with stock NOR and `runtime-default`. A restore and
re-save preserved RAM and NOR hashes without advancing the epoch or using
an external NVRAM dump. The installed 193,260-byte JAR matched the host
archive. **Unknown.** Native preparation time, multipart allocation, and
delivery for this seed. No native run cap has fired for this case.
[Runbook](u4-runbook.md#193260-byte-stock-heap-run)

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat all --state 'C:\tmp\Java300\slot2_193260.ppst' --keep-awake
.\scripts\ot756_campaign\run_u4_l3.bat resume --directory 'out\u4\<run-id>' --keep-awake
```

#### Small-stage typing stop and prepared retry

**Confirmed.** Run `out/u4/20261231-194210-286228` prepared WSP state 2
and painted F2 at epoch 439,198. Small last advanced to 14 of 22
characters. The stop checkpoint retains `file:/UD/HTML/` in RAM and
an empty priority queue at `0x03397400` whose last payload is the slash.
No POST was sent. At epoch 871,792 the native countdown at `0x5020` was
zero and Thumb PC `0x03B39D6E` read the unsupported halfword
`0x06000814`. No campaign cap fired.
[Original reset-path evidence](queued-error-disable.md#validation-and-remaining-clock-boundary)

**Confirmed.** Runs `out/u4/20261231-222143-295434` and
`out/u4/20261231-100317-630276` reached the same stop at the same epoch with
the native NOR wake available. The latter checkpoint retains GUI TCB
`0x1BBC` interrupted at `0x0001B930`, the original receive's `MOVS R0,#0`
and the typing hook's stop address. Browser controller 1 was on top of the
active list while the current GUI binding was controller 2. That mismatch
correctly deferred typing. The hook had already stopped the CPU, so the
receive could be stopped again before it returned to native dispatch.

**Inferred.** The repeated stop starved the guest watchdog refresh. The
final halfword access belongs to native error recovery. The run gives no
evidence about stock-heap allocation for the JAR.

**Host compatibility.** The adapter now checks the live editor before
stopping at the receive. An unavailable editor leaves native code running.
The adapter rechecks ownership after a stop before calling any native text
or timer code. The watchdog runs in firmware, and its unsupported reset
access remains diagnostic.

```powershell
.\scripts\ot756_campaign\run_u4_l3.bat all --keep-awake --prepared-from 'out\u4\20261231-100317-630276'
```
