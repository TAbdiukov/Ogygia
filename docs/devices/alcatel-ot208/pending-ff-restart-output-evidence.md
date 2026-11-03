# Second FF in the pending-before-cleanup ordering

## Actual output and evidence

The [pending-FF keytone case](pending-ff-keytone-start-evidence.md) spent its
already approved idle0, observed the actual new MCU request1 at absolute write
ordinal35755, returned that authored1 at the first poll, and recorded the real
native Sleep2 call at kernel995. Before that sleep returned, the firmware
produced another queued halfword FF at `80500208`, `PC=080D8EAA`.

The complete checkpoint is
`runs/source-cold-native-star-cached-20261103/pending-ff-keytone-next-boundary-checkpoint`,
diagnostic SHA256
`526bf8d35bb199637505446dcaf5d57e46991959480217e99ae04d7fad7223ecc`.
CPU195382591/device222349062, `SP=40005C14`; the actual local queue pair at
SP+10/+14 is `(80500208,FF)`. Queue producer/consumer are2/2; the two retained
records are **FF,FF**, with an empty third slot. All eight flags at45B74 are0.
AM remains native `10/0/3/3` with the original start/off/new-start packets.

**CONFIRMED runtime:** the original analog owner still has exactly its first
FF record and shared authored bus wordFF. Both earlier analog opaque owners
remain unissued. There has been no partial1C clear, queued zero or thirdFF.
The separately retained gain request at80500200 is44. The MED task is sleeping
with its active two-tick timer, node2F8A4 and remaining count2; kernel996 is
exactly one epoch after the observed Sleep2 call. The captured current task29798
is a conservative context guard, not a universal audio-task identity. No sleep
return or second keytone test input is claimed here.

**CONFIRMED raw:** the active native AFE-update branch puts FF in its local
queue item, checks four-slot capacity and appends the address/value at
`081841DE/41E0`, incrementing the producer at41E6. The ordinary consumer copies
one queued pair at `080D8E96/8E98`, increments its consumer at8EA2 and performs
the original halfword store at8EAA. Supplied C `sub_1840C0`, lines416095–416130,
supports the FF item and queue-capacity/append shape; `sub_D8E10` supports its
consumer. They are evidence only and are not compiled into the emulator.

**CONFIRMED primary:** supplied MT6223 Rev2.10 printed page311 defines low5
bits as R/W power controls. The actual FF bus output establishes these control
requests as1F. Upper11 physical readback bits remain **UNKNOWN**; neither busFF
nor representative1F is a full-word physical result or power-ready value.

## Separate passive owner and publication

`AnalogPendingFFRestartRequest` is intrinsically disabled. It captures one
output from this ordering and accepts no device input. Admission requires the
exact image/code, native registers/frame,2/2 FF/FF queue, empty third slot,
zero flags, consumed AM packets, retained gain44 and actual pending request/
Sleep2 history. The pending-FF phase proof must match the operation and second
VBI records and bind the unchanged original analog snapshot. The current native
MED timer/task/kernel context must also match the actual capture.

The original owner's dedicated `record_pending_ff_restart` appends a distinct
record/counter, preserves its firstFF record and leaves all unexecuted
partial1C/zero/thirdFF records absent. The shared **bus word** remainsFF; its
separate current read knowledge is representative1F, known mask001F and unknown
maskFFE0. Original snapshots retain their format before this new publication.
The alternative ordering cannot subsequently invoke the old low2 publication
API and create a mixed history. Repetition, later overwrites and full-word
reads remain diagnostic, including after the new owner is disabled or removed.

The keytone policy gains an optional, one-time passive snapshot callback. It
does not reset or rebase any input, write cursor, request, wait or parent digest.
Only after the actual new output has been captured may Sleep-return/reply guards
accept2/2 FF/FF with zero flags. Its proof must match this same request, actual
Sleep2 call, historical phase and known gain. Earlier phases remain1/1 only;
after capture, replaying1/1 is rejected. The prior cleanup ordering cannot borrow
this proof or replace its separate zero/thirdFF evidence.

The existing two-input budget and native wait/chronology/runnable-timer guards
are unchanged. This slice adds no virtual value, DSP algorithm, sample, physical
completion, interrupt or acknowledgement. All original AFE/VBI outputs remain
pending hardware requests. Future queue evolution remains diagnostic.

## Validation

The new component/callback suite passes58 checks with zero skips. It covers
exact widths/values/PC/frame and native operands, gain and source-code guards,
unchanged first history, rejection of invented/mixed cleanup, pending real timer,
strict read/replay retirement, one-way queue progression and callback binding.

The actual-capture native regression executes the pending original STRH and
unchanged leaf tail to080D9784. With the actual zero flags, the following
physical-read/AFE-off branches are skipped: there is one output and no MMIO
read. Ordinary RAM/SRAM and all request/wait/AFE/VBI records remain unchanged.
No guest patch, out-of-band firmware callback or live input is used. Callback
tests validate the future return/reply queue predicate without claiming that a
live native sleep has returned or that test2 has been supplied.

Four additional Board tests plus12 cache checks pass16 checks without skips.
They bind real constructor callbacks, preserve actual host histories and execute
the captured store before the retired earlier owners. The full original
read-retirement fallback remains diagnostic. Compilation and whitespace checks
pass. Tests use `OT208_UNLOCKED_FIRMWARE` and
`OT208_PENDING_FF_RESTART_CHECKPOINT`; missing external evidence skips.
