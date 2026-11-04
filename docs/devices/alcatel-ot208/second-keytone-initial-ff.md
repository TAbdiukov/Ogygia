# Native FF after the original-order second-tone zero

The existing second-tone FF owner now supports the captured original cleanup
order. This is one real MCU H16 output at80500208/080D8EAA, after its separately
observed zero. It supplies no card data, IRQ, power readback or hardware result.
The original B receipts, snapshot shapes and predecessor tuple order remain
unchanged; no persistent field or constructor API is added.

The A native queue is5/5, containing FF,0,FF,0 after the new FF wraps into slot0.
Flags are all zero and AM remains5/5. The actual first-wait timer is2F5DC, still
state2/active1/remaining2 with self280AC, and the current other task is29798.
Kernel1779 is the first actual epoch after the captured Sleep2 call1778. The
authored gain must freshly equal44. The B queue remains its original4/4 shape.

Every output remains bound to request53059 and its captured native wait. The
preceding zero proof must match the current immutable request/Sleep hashes,
original source analog hash and whole predecessor tuple. A detached hash-only
view changes only the observed write cursor to the zero's recorded request
ordinal; the live cursor53086 and all accepted writes remain untouched. Removing
only the exact zero publication from a detached analog snapshot recovers the
already captured source1C hash. The same closed owned descriptor is validated
across FIR/MED/operation/838/wait; no freed packet is read or source rebased.

The authority appends its existing second-keytone-FF record and preserves every
old FF/1C/zero/FF/second1C/zero receipt. Current authoredFF has representative1F,
mask1F and upper11 unknownFFE0. Full-word readFF, sound, physical completion and
additional inputs remain unsupported.

## Actual complete native wait

The source is
`native-sim-sos-second-zero54-20261104-181000/pre_queued_ff.ppst`, SHA256
`557cd0db6f88e6becf1284c73a3bc36c2d0b854b8e9bc8e260e6076a6bb7406b`.
The immutable checked V54+ToneA+zero source adds only this FF consumer and the
dedicated authority method. No concurrent draft core/VoiceDAC code is included.

The normal replay under `native-sim-sos-second-ff54-20261104-181500` reports
errorNone and no source changes:

| Actual boundary | Archive SHA256 | CPU / device |
| --- | --- | --- |
| FF accepted,080D8EAC | `f1145be2dfd6e9c517b1106c2d76c141854ebcb8f24bd027e48b9152b447fcc1` | 208254942 / 347629062 |
| Native Sleep2 return,0818813A | `1d9e1ce8115d55f770df758e18b85249f9ca3d5ea93afbaf8aac2f1624fdcb03` | 208256713 / 347630833 |
| After the single permitted start2,08188114 | `c23a56e71fcad2fef16a18f3426c550170f86d5c5c43219cff0d089ab3f6fa2e` | 208256720 / 347630840 |

The native return occurs at kernel1780, after the actual call1778. The existing
finite policy then supplies exactly its one approved start2; earlier idle0 and
all old1/7/2/7 budgets remain recorded. The MCU's authored1 is retained rather
than overwritten by the virtual reply. All139 SIM/DMA histories remain intact.
There are no new contacts: the released Clear remains edge6/ring3/4 at this
postreply boundary. This proves the native audio wait path, not Clear rendering,
112/SOS, physical-key input or physical sound.

## Checks

The immutable component group passes94 configured cases with zero skips
in12.07s:30 new A cases and64 old B cases. The original native single STRH,
source/descriptor/zero-parent/request/gain/counter/queue/timer negatives,
publication atomicity, packet lifetime, old-record immutability and retired full
reads remain covered. Three installed tests pass with zero skips in67.02s,
covering the normal native store, unchanged ordinary memory and input history,
complete CPU/device/clock/graph save/load with rebuilt callbacks, and refusal
to drop the request's real pre-stage.
