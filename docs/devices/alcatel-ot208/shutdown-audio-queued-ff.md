# Feeling_Off queued power output and native start

Current evidence, 2026-11-04. The separate
[Feeling_Off start](shutdown-audio-start.md) now passes its real intervening
power request and genuine first Sleep2 return. This does not establish a final
off state, physical DSP execution or storage-drain completion.

**CONFIRMED runtime:** the exact external unlocked image issues H16
`FF@80500208` at080D8EAA, CPU210625048/device519149061 before the store.
The complete external source is
`native-shutdown-feeling-off-power-boundary-20261104-015000/pre-boundary.ppst`.
Its native register queue has advanced23/23→24/24 with one new consumed FF.
AM remains25/25, copied local pair and helper return are intact, flags45B74..7B
are all zero, and the actual MED Sleep2 timer remains active/remaining2.
Kernel2851 is the recorded Sleep-call2850+1. This is software chronology,
not an analog stabilization time.

**CONFIRMED raw/C/primary:** the existing AFE producer0818419C..081841E6 queues
the FF;080D8E20 consumes the ordinary item and performs the H16 bus output.
Supplied original C `sub_1840C0`, lines416101–416114, corroborates that sequence.
MT6223 Rev2.10 printed311 defines R/W low5 controls for AFE_AAPDN_CON and
recommends the FF bus request. Upper11 physical read bits remain **UNKNOWN**.
See [the original output evidence](analog-audio-power-request-evidence.md).

`AnalogShutdownAudioFF` admits this one request only after the continuously
observed resource99 MCU1/pre/store/commit, initial authored1 poll and first
native Sleep2 call. Its proof binds those exact records, the original delayed
zero, immutable programming source, actual queue transition and saved native
helper/timer context. The authority API appends a separate FF receipt and
retains every earlier record. Current authored bus word becomesFF; partial
read knowledge becomes representative1F / known001F / unknownFFE0.
No read value, IRQ, sample or completion is supplied by this output owner.

Earlier zero/off/program/AFE-clear controllers compare their own immutable
zero-era sources through a checked successor receipt. It exists only after the
independent FF owner validates its exact actual source and accepted publication.
The view never reaches a guest read, rewrites a parent hash or creates request
age. Missing/foreign receipts, changed masks or unrelated history remain
errors. The start owner permits queue24/24 only in the forward first-return/
reply phases with this same request/Sleep-call proof; earlier phases and queue
rollback remain diagnostic.

**CONFIRMED actual continuation:**

- `native-shutdown-feeling-off-ff-20261104-024500/pre-boundary.ppst` reached
  the genuine Sleep2 return0818813A atCPU210626820/device519150833.
- `native-shutdown-feeling-off-started-20261104-024700/pre-boundary.ppst`
  consumed the one separately selected start2 at the real first poll and
  reached08188142 atCPU210626829/device519150842. Authoritative MCU control
  remains1. All earlier budgets and upper-bit uncertainty remain retained.
- `native-shutdown-started-next-boundary-20261104-025000/pre-boundary.ppst`
  reaches a new native stop table branch080E90C4 atCPU216853369/device541043050.
  It is still Feeling_Off, with SP27FF4, saved return0810BDBB and MED header38.
  It is a different caller from the earlier Wood/shutdown stop. Its player has
  sixteen NULL channels and an empty ring; no further WT inputs are granted.
- The strict continuation `native-shutdown-resource99-stop-strict-20261104-025600`
  reaches the unchanged native stop-wait assertion2019 after200 Sleep2 calls,
  atCPU217974228/device604910834. Old seven-event budgets remain spent.
  This is diagnostic negative evidence, not a successful shutdown.

These immutable runtime copies report no source changes and no contacts or
history reconstruction. Native final-shutdown entry/storage returns/RTC
commands remain unvisited. A new stop service requires its own fresh native
request and resource99 caller evidence; old Wood budgets cannot be reused.

The actual post-start MED return also disproved a persistence assumption:
temporary local parameter10E68 is reused (now01010A000000D3000100B800).
Fresh/in-progress programming still inspects its actual resource99 packet.
After all original native output stages complete, archive validation compares
the admitted descriptor and immutable ROM asset/catalog, rather than requiring
that temporary allocation to remain live. No source record or descriptor is
reconstructed. The real post-return archive now restores and compares fully.

V36 retains the new output owner and authority record explicitly. Exact prior
schemas may add only an unissued owner/None field; they cannot supply future FF
history. Selected V35 job2 input records are preserved, including the genuine
nine issued words. Current archives require every new record and callback join.
