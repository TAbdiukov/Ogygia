# Native headset ADC request and explicit test-input boundary

The first stage records the native AUX channel2 selector request and stops at
its real AUXEV1 timing event. It supplies no ADC result, selector clear,
completion or IRQ. Raw400 is a separately selected test condition; it is not a
physical measurement or recovered calibration result.

## Actual request

The coherent pre-request archive is
`runs/native-headset-adc2-pre-request-20261104/pre-adc2-request.ppst`, SHA256
`e4f5ff932ef3fe76940262eadd2e30371b410f0b94bec6c2b8071dfe74b73eb1`,
CPU208568260/device364431771. It restores with an identical complete109490-node
graph. The completed native plug, both bias requests and separate routeFF
receipt are documented in [headset-route-analog-ff.md](headset-route-analog-ff.md).

Original `08108B70` stores H16mask4 to CON0=`80270000`. R4=`1040C` points to
the native descriptor at `103AC+24*4`: owner2E, physical channel2, logical4,
period40, evaluate1, send primitive1, continuous1, callback`08108E65`. The
descriptor's transient scheduler pointer is retained as data, not a fixed
fingerprint. Only semantic fields are checked; all24 bytes are captured.

`VirtualHeadsetADCInput` records this known CPU request even when its input
policy is strict. `VirtualAuxiliaryADC` then opens a fresh epoch using its
existing native control/timing path. It does not adopt the previous completed
channel6 epoch or reuse that sample for channel2. The original0/6 raw-code
mapping, configuration hash, absolute counters and behavior remain intact.
The optional provider pointer is a host resource, excluded even whenNone.

The request-only native56 pilot accepted the original selector store at
CPU208568261/device364431772 into epoch15 after epoch14. Normal archive
`runs/native-headset-adc2-request56-v2-20261104/after_selector.ppst`, SHA256
`d4436e816e4c62b52ccb52c24b1a3cbc00918dcba5c1d19cd06c8765bf6cb46c`,
restored with complete graph equality. Its actual baseline was counter3492,
total_qbits11388492, divisor32 and event1_count2274. The next actual AUXEV1
notification occurred at CPU208569687/device364469600, PC`40000F18`, with
index1/counter4675/total_qbits11389675. The strict provider trapped before
publication, AUTOCLR, sample reads or IRQ. No request age was reconstructed.

The first root pilot failed on a missing local variant import before native
execution; it was corrected separately and the failed log remains preserved.
The v2 helper differs from the final request-only component gate only by two
later validator tightenings (clock bounds and host conversion-owner binding),
not request/timing code or schema.

## Selected test condition and limits

The intrinsic input flag isFalse. The separate profile selection is
`headset_adc_policy=strict` or `virtual-headset-raw400`. The latter requires
the unlocked interactive setup and its existing virtual-battery policy; no
other ADC channel is enabled. The first slice admits one actual channel2
request only. Repeated or mixed unvisited selector requests remain diagnostic.

An isolated ordinary-memory CPU experiment runs the unchanged native affine
converter `081089F0`, divide helper `080C7730` and classifier `081B720C`.
With the actual current defaults, raw400/channel2 produces2232886, then
22328*factor50=`1116400` microvolts and first accessory ID2. It stops before
MMI dispatch. This supplies no live ADC input. The real request's defaults at
`105F0 -> EB70` exactly match external ROM, SHA256
`e435e10375c78e7199bdcf7a0903bb6d4ce830dcd26507b8df2d850f1fd0fc03`.

Persistent provider fields are exactly `enabled`, `_request`, `_publication`
and `_sample_reads`. The external image and native callbacks are host resources.
Original request, descriptor, code, completed-headset/Bias2/routeFF sources and
fresh native timing are retained together. Missing request history cannot be
created from diagnostic RAM or an old completed epoch. A state that has reached
the deliberate strict event guard is diagnostic, not a resumable conversion.

## Request-only validation

With `OT208_UNLOCKED_FIRMWARE` set to the external unlocked package:

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -p no:faulthandler tests/test_ot208_virtual_headset_adc_input.py tests/test_ot208_virtual_auxadc.py
```

All77 combined new-request and existing0/6 cases pass with no skips in15.79s.
The request tests use explicit synthetic ordinary-memory parent/object data
and the real TDMA model. They prove fresh epoch creation, preserved0/6 data,
pre-trigger selector retention/deadline, actual-event strict failure before any
publication, source/descriptor negatives and cross-owner validation. Even an
accidentally selected input flag cannot publish in this request-only stage.
The installed request/full-state tests are owned separately by the root agent.
Getter width/PC, finite sample admission and full native headset classification
must be captured before the prepared input is reported as functional.

## Explicit publication stage, getter still guarded

After the actual strict timing frontier above was captured, the selected
`virtual-headset-raw400` branch was implemented. It publishes exactly one raw400
for the continuously recorded channel2 request at its matching native AUXEV1.
The existing labelled virtual completion convention clears that request's
selector and makes the sample available, without raising an ADC IRQ. The old
channel0/6 mapping/hash and epochs remain unchanged. The provider cannot reuse
the previous completed channel6 value, replay a timing event, or be enabled
after an already failed strict event to obtain credit.

This stage still rejects the first getter before returning a sample. It records
the attempted native address, width, PC and registers in the publication's
diagnostic metadata, leaving `_sample_reads` empty and the core sample-read
counter unchanged. A normal capture must stop before that instruction; a
getter-diagnostic state is not accepted as a resumable sample-consumption state.
A later native conversion also cannot discard this unread result. The intended
consumption budget is one H16 read after the actual getter is verified; it has
not been enabled in this stage.

The publication helper keeps the same four persistent fields and request
shape. Current source validation compares immutable completed-headset/Bias2/
routeFF prefixes, while publication additionally requires the original controlled
plug still selected. Publication data is clearly labelled virtual; neither the
native voltage struct, MMI message nor classifier result is written by the host.

All86 combined request/publication and existing0/6 component cases pass with no
skips in18.24s. This includes fresh-event-only publication, one-publication
ownership, changed-plug rejection, strict/default behavior, input/epoch/event
corruption, guarded getter metadata and unread-result retention. The raw400
branch is exercised only in synthetic component fixtures at this checkpoint.
The active interactive profile remains strict until the separate native getter
and sample-consumption checks are completed. The preceding request-only77
source is retained externally as an independent earlier milestone.

## Captured native getter and one-read admission

The prospective virtual400 pilot replayed the genuine preselector archive with
the policy selected before construction/loading. It reached the original getter
without another host action or a sample read. Archive
`runs/native-headset-adc-getter56-v2-20261104/pre-getter.ppst`, SHA256
`e29382643bb8e8e9b55c909afa75381754ed508880e23c2160bd461f7bb458c3`,
stops at CPU208573425/device364591619, PC`08108C44`. Its109718-node complete
graph restored exactly and its immutable source hashes remained unchanged.

The opcode `07 8A` is `LDRH R7,[R0,#0x10]`: R0=`80270008` selects sample
address`80270018`, width2. R4=`1040C` remains the owned descriptor. R1=0,
R2=4 and R3=`80270000` retain the native selector/poll context. The first probe
incorrectly asserted R4 as the sample base; that driver failure is preserved
separately. The corrected capture does not alter guest state. A disposable
clone then confirmed the earlier publication-only provider stopped before
returning data, with no sample consumed.

The current provider admits exactly this one native H16 getter. It records the
actual register/source/publication binding and returns the already published,
explicitly virtual raw400. The unchanged CPU instruction writes R7. A second
read, wrong width, changed opcode/source or altered publication is diagnostic.
The host writes no native voltage struct, classifier result or MMI message.

The retained record survives a later independent channel0/6 conversion only
after the single read. Retirement requires a typed nonempty actual selector
request, supported channel list, matching epoch/request counters, coherent
current selector/completion state and a timing baseline after the sample read.
Advancing an epoch with no request cannot discard ownership. The original0/6
configuration/hash and accumulated budgets remain intact. No persistent fields
were added beyond the original four declared for this helper.

The final component gate reports99passed,0skips in23.32s with the external
unlocked package and the command above. It includes the one-read budget,
publication detachment, width/operand/source failures, retained spent history
and negative later-epoch ownership cases. Live conversion/classification is
recorded separately after executing this verified getter.

## Native conversion and accessory classification

The final input source executed the captured LDRH unchanged. At
CPU208573426/device364591620, PC`08108C46`, R7 contains400 and exactly one
sample read is recorded. SIM139, keypad, controlled-headset, Bias2, routeFF
and analog ownership were unchanged by that instruction. Archive
`runs/native-headset-adc-input56-20261104/after-getter.ppst`, SHA256
`cbafa4d6c092acd5375540841239c08648ccecbc045abc884f4c256952d582d7`,
restored its complete109719-node graph exactly.

Normal native execution then entered converter`081089F0`, divide`080C7730`
and callback`08108E65`. AUX received its native logical4 message; its local
parameter at`11664+8` contains1116400 microvolts. The genuine classifier-entry
archive at CPU208578401/device364596595, PC`081B720C`, is
`runs/native-headset-adc-input56-20261104/pre-classifier.ppst`, SHA256
`bfd64d983531662c4b83b4d606f7e3d248583018e74bada24bbccbb633e7b4c4`.
The complete109719-node graph again restored exactly.

The original classifier selected ID2 in R4 before the dispatch-argument move
at`081B728A`, CPU208578432/device364596626. R0 still holds1116400 there.
Archive`runs/native-headset-adc-classifier56-20261104/pre-native-dispatch.ppst`
has SHA256
`0e5474f5df70c54602e40d28e225f87f44788e6816869c4c819f3fca171d0ff2`.
Its complete graph also restored exactly. The first installed regression
incorrectly asserted R0 for this pre-move checkpoint; its2pass/1failure log is
retained, and the test uses the actual R4/R0 operands.

Native dispatch returned to AUX at`0810C566`, CPU208581878/device364600072,
and the original prior-accessory-ID word at`2A424` changed0 to2. Archive
`runs/native-headset-dispatch56-20261104/after-native-classification.ppst`,
SHA256`6be53080e8a0c6b4b017b42268cd7252bd103d100e4e16fa42bc968eed6c7792`,
restored all109722 graph nodes exactly. All these continuations used the same
immutable final99 source with unchanged source/import hashes, no new host
action, no native-memory patch and no additional ADC value. The native voltage
struct, message, classifier result and prior-ID update are firmware effects.
Physical bias, headset wiring, SAR accuracy and audio output remain unproved.

The installed getter/classifier regression is
`tests/test_ot208_headset_adc_input_machine.py`, with external
`OT208_HEADSET_ADC_GETTER_RUN` pointing to the genuine pre-getter run and
`OT208_HEADSET_ADC_INPUT_RUN` to the native input run above. It checks the
actual single instruction, complete state restore and unchanged native
conversion/classification path. The root owns the separate strict-request
installed gate and profile integration.

The final installed gate passes3cases with0skips in60.10s using the two run
variables above, the external unlocked package, and `-p no:cacheprovider -p
no:faulthandler`. This is separate from the99-case component gate. A further
bounded ordinary no-input continuation admitted129944 CPU instructions through
CPU208711822/device364730016 with no error or source change. That bounded
observation supplies no additional headset sample and is not a claim that later
accessory events or repeated channel2 requests are supported.
