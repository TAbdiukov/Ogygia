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
