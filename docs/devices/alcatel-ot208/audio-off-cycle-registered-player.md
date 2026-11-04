# Fourth audio-off clear for the registered native player

The fourth playing-stop request in the SIM-present second-`1` route owns byte
`127D9`, derived from its captured pre.R4 and validated programming4 lineage.
Its seven notifications and42 reads completed through the original firmware.
The next read at `080D9856` was still rejected by a legacy `12749` ancestry
comparison. The unmodified pre-read archive is
`runs/native-sim-second-one-wt4-20261104-201100/pre-audio-off.ppst`, SHA256
`ab03d70c48251264a3191813b72400deb8212b36503d60e6995701f12b630ae7`.
It is before the H16 read of `5800037E`, at CPU212020626/device393069179.

`OpaqueDSPAudioOffCycle` now derives the nonlegacy fourth-stop byte from that
actual retained native request, using the same bounded typed helper as the stop
owner. The matching native clear must address the same byte. This branch is
limited to cycle4; the old NoSIM/B and call-origin branches retain their old
records, labels and comparisons. There are no new saved fields or policy values.
The live player, registry and expired MED packet are not reread to authorize
this later cleanup.

The original nine-PC same-word clear is unchanged: `080D9858`, `080D985A`,
`080D985C`, `080D985E`, `080D977E`, `080D9784`, `080D9786`, `080D9788`,
then clobber gate `080D978A`. Code, copied dispatcher, stack, all registers,
flags, store address/width and both Board/global observations remain guarded.
Only bits0–1 are known. Upper14 bits remain unknown with mask`FFFC`, including
after the actual H16 store. The representative0 is confined to this verified
read/modify/write path; ordinary full-word reads still reject unknown bits.
No DSP status, result, physical completion, IRQ, sound or guest RAM patch is
supplied by the address-identity change.

The clean native continuation is
`runs/native-sim-second-one-off4-20261104-201500`, with no source changes:

- `native-state2.ppst`, SHA256
  `12e79bc8b184d5a78083fddf7659b7273cec5351182b04a3fef6a46d429a2b72`,
  records the firmware's actual state2 at `0813D32A`, CPU212023057/device393071610.
- The existing held second-`1` was released once there, contact11 edge9→10,
  without a CPU or device-clock shift. `released-second-one.ppst` has SHA256
  `fcb89ef8732ea6acfff7e3a278cc683ebd4ed3e7c5f7929e8f126aaa03f45564`.
- `next-boundary.ppst`, SHA256
  `3758417bf376c068962be00eeed65cf3d6e2d112b60cdf80de1a82017ce95b89`,
  is before `080D8EE8` at CPU212028267/device393229261. The native analog
  nonzero guard is the next separate diagnostic boundary.

At that boundary the matrix is released, all10 edges are retained, the ring is
7/8 with the real UP pending, and the buffer still contains one `1`. The139
local TEST SIM transfers and earlier input budgets are unchanged. This is not
visible `11`, digit2, Send or a call acceptance. No duplicate DOWN was added.

The configured component group passed37 cases, zero skipped, in18.32s:21 new
registered-source cases plus16 historical B cases. Both actual native store
observation orders are covered. The negative mutations are isolated synthetic
fixtures, including missing/wrong request, chronology, event, mask, publication
and caller/width guards. The final log is
`research/checked-audio-off-cycle-registered-20261104/components-final.log`.

Four installed native/state cases then passed, zero skipped, in132.38s. The
actual clobber boundary leaves ordinary RAM and SRAM unchanged and survives a
complete normal-loader CPU/graph/blob comparison with the registered watch and
publisher aliases intact. Missing request identity or global publication is
rejected. The full-word unknown-bit diagnostic remains strict. The final log is
`research/checked-audio-off-cycle-registered-installed-final-20261104/installed4.log`.

The first installed run retained three passes and one test-order failure: an
intentional rejected full-word probe had recorded a diagnostic read in the
shared live fixture after its archive was saved. The corrected test runs that
probe on its private restored clone after full graph equality. The production
source and state-comparison rules were unchanged; the original failure log is
preserved separately.
