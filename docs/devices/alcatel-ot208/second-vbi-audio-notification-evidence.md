# Second native838 notification output

## Actual request and predecessors

The [opaque operation echo](opaque-afe-audio-operation-reassert-evidence.md)
and known configuration900 tail completed their native return at `08184B36`.
The next complete checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/second-operation-echo-to-vbi838-checkpoint`,
diagnostic SHA256
`0c968bfc440c8aaafaa09b3c9a6853c306c21ac1da0d6e0ea113998f62e600a53`.
At CPU195380308 the pending instruction is H16 `0838@80320004`,
`PC=08184B86`, `SP=40005C14`, `LR=08184B83`.

**CONFIRMED runtime:** this is the third consumed AM packet, a second
`(08184AF9,00020040)` after the first-on and off entries. Producer/consumer
are3/3, and AM state remains0 until the following native state update.
The distinct Wood_mid MED request and native playing handle are present.
The second16 FIR copy, MED900→100→900 cycle and operation partial echo have
completed while retaining the original histories. Original AFE operation1
remains pending, with upper15 read bits unknown; configuration remains900.

The original VBI838 and later native839 outputs remain recorded separately.
The WT owner retains exactly seven spent notifications, observed native
software state2 and its later native-open invalidation. That invalidation is
preserved, not cleared to revive a reply token. The authoritative MCU playback
control word remains3; no ending-input0 or earlier reply2 becomes backing.

The separate analog register queue remains2/1 with `(80500208,0)` pending.
This notification does not dequeue it or establish physical power-down.

## Raw output prefix and source evidence

**CONFIRMED raw/runtime:** after the operation helper returns, unchanged
`08184AF8` publishes nine SHERIF halfwords before the838 store. The sequence
and selected type2 ROM row are the same as the
[original notification's documented prefix](vbi-pending-audio-notification-evidence.md):

| Store PC | Address | Native halfword |
| --- | --- | --- |
| `08184B68` | `580003F8` | `0002` |
| `08184B6A` | `580003FA` | `0040` |
| `08184B6E` | `580003FC` | `0020` |
| `08184B74` | `58000400` | `0360` |
| `08184B7A` | `58000246` | `8000` |
| `080DA2E6` | `5800020C` | `000A` |
| `080DA2EC` | `5800020E` | `000A` |
| `080DA2F0` | `58000210` | `424F` |
| `080DA2F4` | `58000218` | `0000` |

The current authoritative ledger ends with those exact nine native writes,
immediately after its frame-control-word read at50000230. The matching
immutable pre-operation and current captures show absolute SHERIF write
counts35735→35744. The current fully known map contains213 words and its
digest matches `sherif-authored-words.json`; it differs from the preserved
first notification's202-word proof. These are actual observations, not
reconstructed historical counters or a new virtual timing convention.

The reference C `sub_184E18`, around lines416869–416921, corroborates the
parameters, notification and following ordinary state update. Matching family
`VBI_Reset()` names the software purpose. Primary MT6223 Rev2.10 printed40
identifies SHARE2 at80320000 as an MCU-DSP interface, but supplies no complete
physical port/readback/self-clear/response contract. Physical IRQ delivery and
DSP processing remain **UNKNOWN**. Neither reference nor family C is compiled.

The following native code ORs10 into AM state and returns; only the CPU may
perform that update. MED's AM-queue wait tests3/3 independently of the still-
pending analog-zero queue. Later playback-control preconditions can therefore
be reached before an analog-zero dequeue; no contrary ordering is assumed.

## Separate one-output owner

`VBISecondAudioNotification` is intrinsically disabled. It captures this one
second838 output before the earlier retired WT/VBI owners see it. It does
not change those owners, the shared SHERIF map or any guest ordinary memory.
Earlier first-notification phases delegate without guest inspection.

Guards require the actual completed operation echo, local partial operation
mask0001/FFFE, complete second FIR and MED cycle, original pending AFE and838,
spent WT/control3/839 records, native-open invalidation, distinct request,
fresh AM3/3 callback, exact operands, saved frame, live code and copied caller.
Original AFE and first838 snapshots must still hash to the genuine parent
digests stored when the first native stop was continuously observed. Their
old proofs are preserved rather than regenerated from today's map.

The current authoritative fully known map must reproduce its snapshot digest
and every source-derived parameter. The current nine-store ledger suffix,
preceding read, typed absolute write cursor and retained MCU control3 are
checked before capture. There is no invented per-store ordinal, fabricated
old baseline or input-age credit. Freshness is bound to the current guarded
native callback and its actual accepted output suffix; only the executing
output instruction is admitted.

The new request records the current parameter prefix, absolute output cursor,
map digest and predecessor-history digest. All existing pending requests and
counts remain unchanged. The first owner retains its first838, and the WT
owner retains its839 and seven spent events; the new owner holds only this
second838. A third notification, retry or readback remains diagnostic even
after the new owner is disabled.

**UNKNOWN and unsupported:** delivered DSP/MCU IRQs, register self-clear or
status, physical audio/reset completion, a new control0/response2, another
playback request, analog-zero dequeue and key/UI acceptance. The output does
not clear authored control3 or grant a new hardware-input token.

## Validation

The new component/native suite passes79 checks with zero skips. Its union
with the original VBI and opaque-operation suites passes241 checks with zero
skips in12.44 seconds. Compilation and whitespace checks pass.

The actual-capture regression executes the single original H16 store and
stops at `08184B88`. It observes no device read, ordinary-memory write, guest
patch, callback substitution or IRQ/input effect. Original notifications,
AFE/FIR/configuration/WT histories, SHERIF map/ledger and RAM/SRAM remain
unchanged; authored playback control stays3.

Negatives cover width/value/PC/frame/register changes, code/caller/request
provenance, altered partial masks, missing parent histories, old-proof digest
changes, each parameter payload, ledger reorder/staleness, inconsistent map
digests/counts, bad output cursors, retries and future readback retirement.
External inputs use `OT208_UNLOCKED_FIRMWARE` and
`OT208_SECOND_VBI_CHECKPOINT`; absent evidence skips rather than passes.
Preparation uses no desktop action, live runtime input, staging or commit.
