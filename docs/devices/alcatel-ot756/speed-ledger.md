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
| Q1 window | **Inferred.** About 50 s for 2,000 epochs at 40/s, plus observer overhead. Last replay plus nominal window is about 679 s before the additional restore and capture overhead. Applying the deferred-key rate to the whole replay instead yields about 955 s before the window. **Unknown.** Observed reads and actual elapsed time. | 120 s window or 2,000 epochs |
| Q2 | **Unknown (harness-driven run pending).** 76 planned requests of 1,450 bytes. The expected short final piece has 296 bytes. The copy site will report source offsets and counts. | 600 s |
| Q3 | **Unknown.** Stopped at missing live session, transaction and refill inputs. | — |

**Confirmed.** Ran the host-only plan and checked ROM anchors against
TH42V-3EALRU1. No Task Q guest execution, bearer or gateway observation.
[Run commands](openwave-forms-l3.md#task-q-handoff-and-body-copy)
