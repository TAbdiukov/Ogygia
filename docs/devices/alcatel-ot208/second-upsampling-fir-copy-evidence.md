# Second native upsampling FIR output copy

## Actual invocation

After the first analog read and
[same-word low2 clear](opaque-analog-audio-power-low2-clear-evidence.md)
completed, the real image entered the coefficient loop again. The complete
external checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/analog-low2-clear-to-second-fir-copy-checkpoint`,
diagnostic SHA256
`179ede66968610e5f6b14b9fc7fccf3709a64a8c378993e9d99f250796a6b8af`.
At CPU195378041 its pending instruction is H16 `0088@681073B4`,
`PC=080D97C4`, `SP=27F94`, `LR=08188097`.

**CONFIRMED runtime:** the original copy owner already retains all16 source-
derived halfwords. The native software stop has reached state2 after exactly
seven approved notifications; those inputs remain spent. A later native open
has reset the stop byte at12749 to0 at `080E8F50`, and the reused handle12748
is now native playing-state3. This new native store invalidates the old input
token rather than granting another notification or reply.

The actual MED request at127D8 contains asset `082929AC`, length84 and
format11. Its parser object is1C54C, callback081B58D9, task-data1C9EC.
The containing MED stack carries that distinct asset/length/format and the
same current handle. Startup used another asset. The hardware setup arguments
remain raw `(2,0040)`; they do not identify the asset or mean volume64.
The separate [key-tone caller evidence](second-keytone-audio-start-evidence.md)
records its native mapping and outstanding MMI request.

The register-output queue is exactly producer2/consumer1. Its first retained
entry is `(80500208,FF)` and its next entry is `(80500208,0)`. The second
entry has **not** been dequeued. AM state and consumed audio queue remain
`(0,0,2,2)`. Flag45B75 is1 and45B78 is1. Shared analog knowledge remains
representative1C / known001F / unknownFFE0; physical power remains UNKNOWN.

## Raw and supporting source

**CONFIRMED raw:** `080D97B4` saves its caller and arguments, selects the
external ROM source `0823707E` and destination `681073B4`, then loops16 times.
`080D97C0` reads one source halfword, `97C2` advances the source and `97C4`
writes that same halfword. The destination advances by2 and the signed
counter decrements until `080D97CC`. No DSP read or result is needed by the
copy. The unchanged native caller `0818808E..8096` supplies `(2,0040)`.

The original reference C `sub_184DCC`, lines416827–416846, corroborates this
bounded16-halfword copy; `sub_1883F0` around420287–420289 corroborates the caller.
The matching family source identifies the configuration as upsampling FIR.
The differing source address in the original image is resolved from actual
unlocked bytes, which remain stronger evidence. Neither C is compiled into
the emulator. The exact coefficient bytes come only from the external image;
they are not embedded as an emulator resource or test fixture.

**CONFIRMED raw:** the fresh-open helper `080E8F38..8F66` writes state1 and
clears stop byte+1 before later native processing reaches state3. Its
`STRB@080E8F50` is the exact continuously observed invalidation in the old
stop owner. The current handle's parser at+14 is distinct from callback+18;
the actual captured values and caller frame establish their roles. An early
guard draft used+18 for the parser, failed the native test and was corrected
against RAM/raw before any live output was accepted.

## Separate bounded owner

`DSPSecondUpsampleFIRCopy` is intrinsically disabled. It captures one further
ordered16-halfword MCU output only. It uses an independent instance of the
existing source/index/caller loop guard, while retaining the original first
owner and its snapshot unchanged. No first-copy count or history is reset.

Admission requires the actual full first16 prefix, completed first-stop state2
and all seven historical inputs, the exact later native-open invalidation,
the completed low2 echo, pending analog and AFE outputs, the current native
MED handle/request/frame and the still-pending register queue2/1. Native
open, caller, copy and source bytes must match the external unlocked image.
All parent snapshots are frozen after the first accepted second-copy word
and rechecked before every following word.

The original loop guard also checks each exact destination/index, unsigned
H16 payload, PC, source increment, remaining count, setup arguments and saved
caller chain. It appends a new record only after all second-context guards
pass. A missing, repeated, reordered or changed store stays diagnostic;
unrelated interrupted registers do not define these operands.

Earlier first-copy phases delegate without inspecting guest memory. A third
invocation is unsupported, as are all DSP-bank reads. No general6810 map,
readback, filter execution, hardware restart, audio samples, interrupt,
acknowledgement or physical completion is supplied.

**UNKNOWN and unsupported:** the subsequent AFE helper read/reassert, new AM
queue/start sequence, the pending analog-zero dequeue and later DSP control
precondition/poll. In particular, the earlier virtual ending control0 and
initial reply2 are spent inputs, not retained control-word authority or credit
for another start. The actual MCU-authored control3 remains a separate fact.

## Validation

The new component/native file passes65 checks with zero skips. Its union with
the original FIR-copy suite passes107 checks with zero skips in3.92 seconds.
Compilation and whitespace checks pass.

The native regression restores the complete actual checkpoint and executes
the pending store plus the remaining original loop through `080D97CC`.
It observes exactly16 source-derived output halfwords and no device read,
ordinary-memory patch or substituted callback. RAM/SRAM, the first16 records,
pending zero queue and every predecessor snapshot remain unchanged. Native
source/destination counters finish at their proper endpoints.

Negatives cover exact values/types/widths/PC/frame/index, distinct request and
asset provenance, altered live code, missing or changed first-copy history,
spent-input/native-open records, stale queue/control metadata, replay and
third-copy retirement. External evidence uses `OT208_UNLOCKED_FIRMWARE` and
`OT208_SECOND_UPSAMPLE_FIR_CHECKPOINT`; absent evidence skips rather than passes.
Preparation uses no desktop action, live runtime input or Git mutation.

## Board integration and actual continuation

Three further Board checks bind a separate second owner, replay the complete
native loop with captured parent metadata, preserve the original16 records and
all ordinary memory, and reject readback/third copies/wrong widths. The root's
initial combined run reports109 passes/one optional original-copy skip; after
configuring `OT208_UPSAMPLE_FIR_CHECKPOINT`, that skipped native case passes
separately. The new component and three Board checks pass without skips.

Actual controlled continuation captures all16 second-copy outputs through the
unchanged loop. The original16 and all pending parent histories remain intact.
CPU195,378,139 then stops at the subsequent configuration read80400024 at
080D8FDE, with backing900. Complete external
`second-native-fir-to-afe-config-checkpoint` has diagnostic SHA256
`e45e7d7f0bd0ea82cc3efd42effeb7a5bea6926ba3080c7f0553aff4677824399`.
The new configuration transaction remains a separate unsupported boundary;
no DSP response, engine restart, extra notification or UI acceptance is inferred.
