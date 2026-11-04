# Headset-route queued analog FF request

The observed headset route produces a new MCU analog-control write while the
sameFF is already retained. This is a distinct CPU output receipt. It changes
no physical-power knowledge, supplies no ADC measurement or DSP reply, and
does not repeat an old tone-start input budget.

## Actual source and boundary

The external ALNL1 image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The preceding native headset interrupt/debounce/AUX path is documented in
[virtual-headset.md](virtual-headset.md), and its two original microphone-bias
outputs in [voice-analog-bias-request.md](voice-analog-bias-request.md).

Normal continuation from the second accepted bias request reaches original
queued writer `080D8EAA` with R0=`FF`, R1=`80500208`, SP=`40005C14`, and
return `080D9785`. Its clean pre-store archive is
`runs/native-headset-next-analog-ff-20261104/pre-analog-ff.ppst`, SHA256
`3035cb702525beb88f925ab21ef5d18eaa4450ccfceeda315b52f0f09cef3a66`,
CPU208541267/device362989061. Normal restoration preserves the complete
109372-node graph exactly. The earlier diagnostic attempt was one admission
later; its attempted output remains unaccepted by the spent old third-FF owner.

Native register queue`45B7C` has producer/consumer4/4, with retained slots
`80500208/FF, 80500208/0, 80500208/FF, 80500208/FF`. Flags`45B74/45B78` are
zero. The separate AM queue remains3/3 with native START/OFF/START packets.
The current native task is registered IDLE, and the copied manager frame
contains the newPORT/FF item and original caller return. The previous bias
record's captured AFE event frame already contains the queuedPORT/FF local
item. Thus the new store joins the actual completed headset event and AFE
producer path; no enqueue clock, missing DSP request or request age is inferred.

The native writer/consumer windows `080D8E20`, `080D9650`, `08184AF8`, and
AFE event-handler/dispatcher windows are checked against the external image.
Matching-family `l1audio/afe2.c:2120–2123` corroborates the queued power-control
mechanism through `RB_PUT(afe.regq,dc)`. Current raw source, queue payload,
copied frame and actual store operands determine this particular output;
reference C is not executed and its chip layout is not assumed blindly.

## Ownership and knowledge

`HeadsetRouteAnalogFFRequest` is intrinsically disabled. Enabled capture
delegates earlier operations until the separate actual bias owner has retained
both observed requests. Only one exact nextH16FF at `080D8EAA` is captured,
requiring the completed plug, Bias2, queue4/4, AM3/3, cleared flags, native
copied frame, registered IDLE source and original code. Unused inherited high
registers are recorded without treating historical values as caller permission.
HLE availability remains governed by the global default-allow policy.

The previous analog authority already retains authoredFF and partial
`representative1F/known1F/unknownFFE0`. The new owner has no backing dictionary,
publication callback or guest-memory writer. It appends only its own receipt
and verifies that the old analog authority is unchanged at admission. All
older firstFF/partial1C/zero/thirdFF records and unknown upper11 bits remain
with their existing authority. A same-value MCU reassertion is not analog
completion, physical readback or evidence that a DSP engine ran.

Persistent fields are only `enabled` and `_request`; the external image and
memory/register/bias/headset/analog/clock callbacks are host resources. The
captured record seals the native context and immutable predecessor histories.
Later validation requires retained prefixes, rather than the old stack or full
mutable current headset/analog snapshots. It permits appended metadata and
subsequently authored control representatives while preserving the original
receipts and knowledge masks. A second output owned by this component or an
essential full-word read remains diagnostic.

## Validation

With `OT208_UNLOCKED_FIRMWARE` set to the external unlocked package:

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -p no:faulthandler tests/test_ot208_headset_route_analog_ff.py
```

The initial35 focused cases pass with no skips in13.46s. They cover strict intrinsic
delegation, atomic width/value/code/queue/frame/task/source failures, retained
history corruption, unchanged analog authority, detached snapshots, future
metadata/control changes, and strict future reads/outputs. One isolated CPU
fixture executes the original STRH and verifies oneFF output with no swallowed
hook exception or authority mutation. These surrounding fixture histories are
explicitly synthetic, not a reconstructed phone state. An initial invocation
failed fixture discovery because an imported prerequisite was omitted; the
corrected test import required no production change.

Full-machine admission, complete saved-state roundtrip and the next essential
operation require separate normal continuation from the genuine archive.
ADC2 request/classification and headset UI/call acceptance remain open.

The first55 native attempt exposed a task-name guard error before accepting
the output: actual IDLE header bytes are `4B534154 49444C45 0049444C`, with
`IDLE\0` followed by three ordinary name-slot bytes. Requiring those bytes to
be zero was unsupported. The corrected check requires the exact native task
tag and NUL-terminated semantic name, retaining all12 raw bytes in its sealed
context. Existing task evidence likewise decodes the8-byte name at its first
NUL. No physical input or queue/context guard is broadened. The failed pilot
log remains preserved; its output was not admitted.

Additional regressions cover the actual padding, changed tag and missing name
terminator. A separate genuine3035 test uses `OT208_HEADSET_ROUTE_FF_RUN` to
execute the original one-store path and compare the normal complete-state
roundtrip, with all previous authorities and histories unchanged.

The corrected source passes38 component cases (one genuine case deselected),
with no skips in13.28s. The separate genuine test passes (38 component cases
deselected), with no skips in77.39s. These are two invocations, not one39-case
run. Both use `-p no:cacheprovider -p no:faulthandler`; the genuine invocation
sets `OT208_HEADSET_ROUTE_FF_RUN` to the3035 pre-store run directory.

Independent normal continuation on frozen55 plus only the corrected three
files executes the FF store at CPU208541268/device362989062 and reaches
`080D8EAC`. Archive
`runs/native-headset-route-ff55-final-20261104/headset-route-ff.ppst`, SHA256
`9ae3e7e0e97fcb4b52ed290cda083bf59740edd0f66c09edaa3fa2035abe8317`,
normally restores with an identical complete109487-node graph. Existing
analog authority, Bias2, headset event, SIM139, keypad, IRQ state and ordinary
RAM/SRAM remain unchanged; only the new receipt and native admission advance.
Source/import guards pass and source hashes remain unchanged. The failed
earlier zero-padding pilot is retained separately, with no admitted output.

Further no-action execution reaches an actual new ADC selector request:
`08108B70` would store H16mask4 to `80270000`, with native object R4=`1040C`.
The existing virtual battery policy rejects channel2 before supplying a value,
at CPU208568261/device364431772. This establishes the next request boundary,
not conversion completion, a sample, native classification or headset UI
acceptance. No new ADC input is enabled by this output capture.

## Separate second output after native bias teardown

The separately selected first ADC2 input reached the unchanged native EARPHONE
ID2 classifier and dispatcher. Its subsequent native Bias20→0 teardown has a
[separate receipt](voice-analog-bias-request.md). With no new host action or ADC
value, the AFE producer then queues another FF. The register ring is now5/5:
its fifth item wraps over the original FF slot, so equal slot bytes alone cannot
establish this distinct request. AM remains3/3. The original route receipt,
Bias3 and the first conversion remain intact.

Normal continuation stops before this H16 store at`080D8EAA`, CPU208890859/
device364909053. Archive
`runs/native-headset-pre-second-route-ff56-20261104/pre-second-route-ff.ppst`,
SHA256`b4415c605c444b09484aa4e16adbbe1142168ab7c6e5e0276daa435bc1a3dea6`,
restores its complete109754-node graph exactly. This copied queue writer runs
in the native interrupted MMI context (TCB`29490`), unlike the first output's
IDLE context. Its raw12-byte header is`KSATMMI\0MMI `; the semantic name ends
at NUL and all padding is retained. The copied item and outer return remain
the original native frame at`40003F14`. Unused high registers are retained,
without a historical caller allowlist.

The owner adds only nullable `_followup_request`, initiallyNone. V57 migration
from V56 retainsNone and cannot reconstruct a second request from queue bytes.
The original `_request`, its snapshot fields and source hashes remain exact.
Only an actual second accepted store adds `mcu_followup_ff_requests=1` and
`captured_followup_request`. The original first-output counter remains1.

Admission requires the actual wrapped5/5 queue, AM3/3, native copied frame,
MMI task tag/name and source code, plus the retained first FF, completed stable
plug and valid Bias3 clear. The record joins the first receipt, Bias3 prefix
and completed-plug hashes, without copying mutable ADC state. It retains the
small analog authority source and known1F/unknownFFE0 masks. Recording the
same FF changes no backing word, old analog authority, ADC budget or IRQ.
Full physical readback and a third route output remain diagnostic.

Historical validation checks the sealed native context and owned source
prefixes. It permits later genuine control values and host actions while
retaining the original prefix; it does not reread an expired copied frame or
rebase a request clock. The existing first-output snapshot remains unchanged
when no followup exists.

The detached component gate passes83cases,0skips in68.77s, with3 genuine
archive cases deselected. These comprise the38 original cases and45 new
followup cases. The separate native tests use
`tests/test_ot208_headset_route_followup_ff.py` and external
`OT208_HEADSET_ROUTE_FOLLOWUP_RUN` pointing to the b441 pre-store run above.
Wired-headset UI acceptance remains separate from these CPU request receipts.

The native second store executes at CPU208890860/device364909054,
PC`080D8EAC`. Archive
`runs/native-headset-followup-ff57-20261104/after-followup-ff.ppst`, SHA256
`fc33476aa380c3e4465b40441376a395c285c9d95f6cd6eed6d79e5902b901ba`,
restores its complete109766-node graph exactly. The first route receipt,
Bias3, ADC1, analog authority, controlled plug, SIM139, keypad, IRQ state and
ordinary RAM/SRAM remain unchanged. Only the new CPU-output receipt advances.

The native/state gate passes3cases with0skips (83 component cases deselected)
in151.01s: the new second-store and full-state cases plus the original3035
first-store regression. This uses external `OT208_HEADSET_ROUTE_FOLLOWUP_RUN`
and `OT208_HEADSET_ROUTE_FF_RUN`. Its immutable source is
`research/checked-headset-followup-ff57-20261104/source`: checked V56 tree
`0eb17e3d4653f9e48688a8cd51c8e2d0c4e7905a`, the isolated V57 state overlay,
frozen Bias3 and only this FF leaf/test/document. Source/import hashes stay
unchanged; no other pending workspace integration is included.

## Native earphone popup acceptance

With no additional contact, host action, ADC selector, getter or virtual value,
normal execution renders the native frame58 popup **“Earphone plugged in!”**
at CPU209597838/device365616032. The raw native frame was visually inspected;
the host only exports its pixels. Archive
`runs/native-headset-followup-ff57-20261104/next-boundary.ppst`, SHA256
`f53e8e6103de1365a4c448aab5955d5cebe71882ba11cd71991d349295a44265`,
restores all109778 graph nodes exactly.

This full128×128 RGB565 frame comes from native RAM`59CE0`. Its raw/canvas
SHA256 is`01ac097b1109943877b738518261c9594e70ac05eed748f10361ba043434f59c`;
decoded RGB SHA256 is
`1470920ed33741114815e0f648b570a7f8a634d1a5b83ea7e7826feb16a0ccb0`.
The exported PNG decodes to those same RGB bytes, and the raw bytes exactly
match the current native RAM buffer. Native prior accessory ID is2, the
controlled plug has one completed event, Bias records remain20/20/0, and the
ADC provider still owns exactly one raw400 publication and one sample read.
SIM139 and the released keypad remain intact.

The new captured-popup acceptance case passes separately,1case with0skips
(47 other cases deselected) in14.28s. It uses
`OT208_HEADSET_NATIVE_POPUP_RUN` for this run and explicitly binds the checked
source/configuration. A superseded first test invocation used an ambiguous
repository-root path; its result is retained but is not the source-bound gate.
This popup proves the native virtual wired-accessory UI path. It does not prove
physical electrical levels, headset audio, a speakerphone route or a call.
Popup timeout and a stable post-popup seed are subsequent milestones.
