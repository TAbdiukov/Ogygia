# Native headset microphone-bias request

The observed headset callback can retain its original microphone-bias control
write. This records the MCU's request only. Physical bias state, microphone
voltage, ADC classification, sound and headset UI completion remain unknown.

## Genuine source boundary

The external unlocked ALNL1 image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The fresh, single-action native headset replay is documented in
[virtual-headset.md](virtual-headset.md). It observed the original first EINT
LISR and ACK, actual50-tick GPT callback, native debounce unmask, second EINT
LISR/ACK, EINT HISR and registered AUX callback. No direct callback, guest patch
or additional host action replaced that path.

Its coherent pre-store archive is
`runs/native-headset-stable-level-v3-20261104/pre-micbias-store.ppst`, SHA256
`9a067bd23762469d4fd957d6ce413b69130e7e36b3b81ab1afee6e47d8cacd9f`,
CPU208532977/device362746018. Normal restoration retained the complete109293-node
graph exactly. The139-transaction SIM history and released keypad state were
unchanged. The control write was still unexecuted in this archive.

Raw helper `08184620` stores the accessory flag at `45B2D`, calls the native
IRQ-mask routine, then executes:

```text
0818462E  LDRH R1,[R3]       ; 8050010C, existing authored zero
08184630  MOVS R2,#20
08184632  ORRS R1,R2
08184634  STRH R1,[R3]       ; observed request20
```

At the boundary R1/R2=`20`, R3=`8050010C`, R4=1, R5=`45B24`, SP=`40006968`.
The saved AUX helper frame contains `1068C,10684,0823BF9E,08185641`; native
`10684/10685=0/1`, deferred flag`1013C=1` and accessory flag`45B2D=1` agree
with the original callback still running. These ordinary-memory/code checks
bind this MCU output to the observed headset operation. They do not authorize
an HLE service by a caller whitelist; the current return identity is retained
without comparison to a historical LR constant.

Matching-family `l1audio/afe2.c:2273–2295` labels `AFE_TurnOnMicBias` for
`AUX_EINT_HISR` and performs `*AFE_VAPDN_CON |= 0x20` within native IRQ masking.
Manufacturer MT6223 Rev2.10 printed page308 (`MT6223C-primary-layout.txt`,
lines16159 onward, external research input) identifies `8050010C` as
`AFE_VAPDN_CON`, with R/W VPDN_BIAS bit5, reset0;1requests power-up. That
documentation establishes a control request, not an observed physical result.

## Ownership and limits

`VoiceAnalogBiasRequest` is intrinsically disabled. An enabled, pristine owner
delegates original startup zero writes and the existing known-zero read to the
passive AFE owner. It captures only this first H16 request20 at `08184634` after
checking the original read/OR/store code, known previous control, current store
operands/frame and complete retained two-ACK/debounce/headset prefix. It cannot
create an earlier read receipt or reconstruct a missing headset action.

The model stores only `enabled`, shared `backing` and `_requests`. Host image,
memory/register/headset/clock callbacks are rebound separately. Each request
retains a detached headset view and digest. Save validation checks that the
live headset history still retains that immutable action/event/qualification/
ACK/IRQ-level prefix. Later legitimate AUX/polarity changes, final ACK and
callback completion may append evidence; they do not rewrite the old request.
Validation never rereads the old saved stack or requires the complete current
headset snapshot to equal the captured one.

After capture the backing word20 is explicitly the authored MCU request.
Essential reads of that port remain diagnostic. Only the separately observed
next native AFE event-handler reassertion below is additionally captured;
a third output or another clear remains diagnostic. No physical bias readback, ADC value, completion, periodic IRQ or
audio samples are supplied. A later ADC channel2 request and its classifier
must be observed separately before any virtual input is considered.

## Validation

With `OT208_UNLOCKED_FIRMWARE` pointing to the external unlocked package:

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -p no:faulthandler tests/test_ot208_voice_analog_bias_request.py
```

All64 focused component cases pass with no skips. They include atomic source/
type/code/frame/headset failures, detached snapshots, strict future read/write
behavior, retained-state corruption, current-prefix validation and survival
after later callback completion. One isolated CPU fixture executes the actual
native STRH and checks exactly one output write, the resulting PC and absence
of a swallowed hook exception. Its surrounding operands and transport metadata
are explicit synthetic fixtures; it is not full-machine acceptance. The first
fixture attempt used an older placeholder ACK PC and failed14 cases; correcting
the fixture to the actually observed `080DD1BA` left the production guards
unchanged. Both original store instructions are also executed in isolated CPU
fixtures. The initial39-case source and ready manifest remain preserved
externally, distinct from the later64-case extension.

## Actual request and native AFE refresh

The coherent54 pilot executes the first original STRH from the normal pre-store
state. It reaches `08184636`, CPU208532978/device362746019, retaining one request
and preserving ordinary RAM/SRAM, IRQ state, SIM139 and keypad history. Normal
archive `runs/native-headset-bias54-20261104/bias-request.ppst`, SHA256
`94c8a4fe7c908724074dba52cff0d924358077152127c6b0bfbc626bcf42ce11`, restores
with an identical complete109325-node graph. Source hashes remain unchanged.

With no further host action or ADC input, the native helper returns, AUX sets
its state and polarity, the original third ACK executes, and EINT HISR clears
its deferred flag and performs the final unmask at `080DD09E`. The original
bias record is unchanged. The next control request is another20, at
`0818425E` (`STRH R5,[R3,#C]`, R5=`20`, R3=`80500100`), within original
`AFE_Event_Handler` (`08183E08`). Matching-family `afe2.c:2106/2116` derives
the request from the accessory flag. Raw `0818418E..0818419A` selects20 from
that same flag before the final store. R0=0 at this boundary is not the store
operand and does not establish a bias-clear request.

The clean pre-refresh archive is
`runs/native-headset-bias-pre-refresh-20261104/pre-bias-refresh.ppst`, SHA256
`b35438ceb4f30938a8dd0840208deaf1199e3a33629542e496204a2efc05eb14`,
CPU208539459/device362831470. It normally restores with an identical
complete109332-node graph. This is a continuation from the accepted first
request, not a diagnostic RAM import. No ADC2 request has executed yet.

The additional output owns a distinct closed record bound to the first request's
hash, completed headset event, actual accessory flag and native AFE callback
frame. The live L1Audio task is verified through the native current-TCB pointer,
task header/name and its actual stack bounds. The original dispatcher work bit,
callback table entry `08183E09` and saved return `080E9673` prove the selected
native event. No task allocation or current LR is accepted through a caller
allowlist. Historical validation checks retained frame/source records rather
than rereading a later reused stack. The first record's shape and contents stay
unchanged; no persistent actor fields or additional hardware inputs are added.

The separate installed regression uses `OT208_HEADSET_BIAS_RUN` and
`OT208_HEADSET_BIAS_REFRESH_RUN` for these two genuine pre-states. It checks
normal native stores, complete graph restoration, original-prefix lifetime and
rejection of a current archive that drops its authored request. All4 installed
cases pass with no skips in155.77s, separately from the64 component checks.
The source was immutable `research/checked-bias-refresh-20261104/source`:
coherent54 pilot plus exactly this leaf, its two test files and this evidence
document. The native task tag is word`5441534B`, stored little endian as
`4B 53 41 54`; the implementation and fixtures use those actual bytes.

The actual second write reaches `08184260`, CPU208539460/device362831471.
It preserves ordinary RAM/SRAM, IRQ state, SIM139, keypad history and the first
bias record. Normal archive
`runs/native-headset-bias-refresh-20261104/bias-refresh-request.ppst`, SHA256
`b6b132273b01509ff9e1f759dcca72f6627430e74a88286adcb94c9766febc13`, restores
with an identical complete109371-node graph. Source/import guards pass and
source hashes remain unchanged. The test and independent actual replay both
execute the original store; neither creates an ADC value or direct callback.

The subsequent original queued analog FF output has its own
[route receipt](headset-route-analog-ff.md), followed by a separate
[ADC2 request](headset-adc-input.md). Neither extends the Bias20 actor's input
authority or establishes a physical analog state.

## Shared control ownership

The no-SIM native voice-DAC route writes24 to the same VAPDN port. Its
unissued Bias20 observer still has no microphone-bias receipt. Save/load may
retain that word only with the separate, validated
[VoiceDAC route owner](voice-dac-route-requests.md), its captured24 output and
the identical backing dictionary. No backing word is temporarily normalized,
and no Bias20 history is constructed. Standalone validation still requires
zero for an unissued Bias owner; fake owners, missing/invalid receipts, split
aliases, disabled owners and other active words reject.

The shared-owner gate passes9 new cases plus34 route cases,0 skip,4.90s.
All64 existing Bias cases pass,0 skip,7.45s. Native route execution and its
complete-state acceptance are recorded separately from these component checks.

## Post-sample native bias teardown

The separately selected single virtual ADC2 conversion reached the unchanged
native classifier and returned accessory ID2. Matching-family
`interface/hwdrv/drvsignals.h:231` enumerates PLUGOUT0, TVOUT1 and EARPHONE2;
hook press/release are3/4. The live classifier's in-range first result follows
that EARPHONE branch. This identifies the native message meaning, not a
physical headset measurement or accepted MMI display.

The matching AUX path (`auxmain.c:1008..1013`) removes the completed logical
ADC schedule and calls `AFE_TurnOffMicBias` when not in its talking/polling
mode, before classifying the sample. Raw `0810C54A` removes logical4 and
`0810C558` calls the native turn-off veneer. Matching-family `afe2.c:2298`
clears `accessory_flag` and schedules an AFE refresh; its audio-DAC branch at
2106/2116 selects20 or0 from that flag. This teardown does not mean unplug or
create another conversion budget.

On checked V56 source, normal no-input continuation reached H16
`8050010C=0` at`0818425E`, CPU208733274/device364751468. The old provider
stopped before accepting its third output. No repeated channel2 selector or
getter appeared, and the first input, SIM139 and keypad histories were
unchanged. A fresh normal replay stopped before the store at CPU208733273/
device364751467. The raw opcode`9D81` is `STRH R5,[R3,#C]`, with R5=0,
R3=`80500100` and live accessory flag0. It needs no unknown readback.

The coherent pre-store is
`runs/native-headset-pre-bias-clear56-20261104/pre-bias-clear.ppst`, SHA256
`5ed6e31a35a6856caa913b20a805339c814e072ceca1818ae0b3185699263ef1`.
All109714 graph nodes restore exactly. Its source is the checked immutable
V56 tree`0eb17e3d4653f9e48688a8cd51c8e2d0c4e7905a`; source/import hashes
remain unchanged, with no host action or diagnostic-memory import.

The additional receipt accepts only this third owned20→0 output under the
original native AFE callback, registered L1Audio task/frame, completed plug
and cleared accessory flag. Its record binds the second request's hash, which
already binds the first, and retains the actual flag0. The original first two
record and snapshot shapes remain exact. Only the new three-record snapshot
reports authored word0. Retained validation uses the sealed records, not a
later reused task stack. No fields, callbacks, sample values or physical
readbacks are added; a fourth output remains diagnostic.

The component gate passes97cases with0skips (2 genuine-state cases separately
deselected) in17.01s, comprising the64 original cases and33 new clear cases.
The new `tests/test_ot208_voice_analog_bias_clear.py` also contains installed
native/store/full-state cases selected with external
`OT208_HEADSET_BIAS_CLEAR_RUN` pointing to the clean pre-store above.

The unchanged native store then writes0 at CPU208733274/device364751468,
PC`08184260`. Its first two Bias records, single ADC input, SIM139, released
keypad, ordinary RAM/SRAM and IRQ state remain intact. Archive
`runs/native-headset-bias-clear56-20261104/after-bias-clear.ppst`, SHA256
`7f62ebc588ddc105947896fa32bcc5d284adf9e03b5688462e1333129ac5f74c`,
restores its complete109753-node graph exactly. This execution used immutable
`research/checked-headset-bias-clear-20261104/source`, checked V56 plus only
the Bias leaf, its new test file and this evidence document; source/import
hashes remained unchanged.

Both installed native/full-state cases pass in61.94s. Their initial grouped
invocation skipped9 unrelated shared24 fixtures because that separate context
variable was unset. Those9 cases were then rerun with the recorded native
VoiceDAC context and all pass; the skips are not counted as passes. The
original shared24 behavior and foreign-owner validation are unchanged.

Further native continuation reaches a distinct queuedFF output before another
ADC2 selector or getter. The one-output route observer stops there as intended;
that later request is separate evidence and creates no additional input credit.
No new frame had rendered at this boundary, so wired-headset UI acceptance is
still unclaimed.
