# Native runtime audio coefficient output

The unlocked native MED path reached `081854FC`, writing a halfword from
ordinary RAM `6248E` to `68107E94`, after70,549,420 instruction admissions.
This reuses the bootstrap copy helper with a different source and caller.
It does not establish DSP execution or a DSP result.

## Confirmed raw code and live provenance

The external composed ALNL1 image has SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Its unchanged helper at `081854DC`, length68 hex bytes, contains two loops
of45 aligned halfword stores. The first actual store had
`R0=62490`, `R1=626AA`, `R2=0`, `R3=68107E94`, `SP=27FF4` and
`LR=0819CD1F`. The source load advances before each store.

| Stage | Current ordinary RAM source | Destination bytes | Store PC |
| --- | --- | --- | --- |
| Input coefficients | `6248E..624E7` | `68107E94..68107EED` | `081854FC` |
| Output coefficients | `626AA..62703` | `68107EEE..68107F47` | `08185512` |

At first-stage index0..44, R0 is the advanced input source, R1 remains
`626AA`, R2 is the index, and R3 is the destination. At second-stage index0..44,
R0 is the index, R1 is the advanced output source, R2 is the destination,
and R3 is the actual loaded halfword.

The raw call chain is:

`0810B918 →081B6E44 →0810BCD8 →0819CD18 →081854DC`.

At the store, saved returns at SP+C/14/24/2C/4C are respectively
`0819CD1F`, `0810BD09`, `081B6E7B`, `0810B965`, `0813CE6D`.
The saved first three words are zero for this observed input/output index0
case, and SP+10 contains `8330`. The pointer at `8330` is `62374`.
The native index caller computes input/output sources as that base plus
`11A+5A*input_index` and `336+5A*output_index`; both observed indices are0.
The implementation supports only this observed case.

The live90-byte input source exactly matches the external STUDYPARA block
at composed-image address `083F8334`, SHA-256
`48d169052869db2269a493734eb000f294996ab83f196eac6cfdbcf9c72efba8`.
The output source exactly matches `083F8550`, SHA-256
`94d4dda99ba3d1da8559eae9b698a951b25f28c806290e22563af075e8b69003`.
These comparisons establish source provenance; the emulator captures current
guest RAM and never substitutes either source block or embeds its bytes.

The original supplied C supports this behavior at `sub_10B36C`, lines289252–
289257; `sub_19D374`, lines441748–441752; and `sub_185934`, lines417482ff.
Raw code and the actual MCU stores are stronger evidence. The substantially
different code addresses are not treated as a uniform relocation.

The related-family
[audio caller](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/media/audio/src/aud_speech.c#L466)
selects input/output FIR arrays and calls `L1SP_Write_Audio_Coefficients`.
Its
[NVRAM type](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/custom/common/PLUTO_MMI/common_nvram_editor_data_item.h#L790)
declares six45-word arrays for each direction. The coefficient interpretation
is STRONG INFERENCE from that family evidence and the matching native layout.
Physical processing and audio output remain UNKNOWN. The manufacturer's
MCU/DSP map and the related IDMA2_PM0 interpretation are recorded separately
in [bridge evidence](dsp-bridge-evidence.md#mapping-confidence-and-compatibility-boundary).

## Bounded output policy

`DSPRuntimeAudioCopy` is default-off. The selected unlocked compatibility
profile constructs it separately from `DSPBridgeWrites`. Exact bootstrap
EDAE/EFCA source stores delegate to their existing owner, which retains its
original300-store proof and digests. Runtime admission additionally requires
that proof and the separate completed12-word runtime output from `45C14`.

Every runtime pair requires unchanged external helper/caller/literal windows,
the saved native caller chain, stable bounded ordinary RAM frame, source-base
pointer, and native admission flags `45BA8=1`, `45C00=0`. The first store
captures both90-byte RAM sources. Every actual store must match its captured
word, current RAM, exact pointer/count registers, address, width and order.
The second block requires all45 first-block stores. A later complete native
call captures fresh RAM again; incomplete pairs cannot restart or change frame.
Snapshots separate current/cumulative store counts from completed pairs and
source digests. No guest RAM is written by the model.

The actual helper also writes the MCU-authored count45 to `58000220` and
`58000224`. These remain owned by SHERIF. After the90 stores, it reads
`5800021E`, requests OR3 there, then reads `80400018` and requests OR8.
Those operations have separate guards and are outside this component.

All reads of the two bridge ranges stay diagnostic, including reads after a
captured store. There are no DSP read results, completion/status replies,
acknowledgements, IRQs, coefficient evaluation, reset-zero assumptions or
physical audio output. Other callers, indices and addresses remain unsupported.

## Validation

`tests/test_ot208_dsp_runtime_audio_copy.py` checks default-off/delegation,
ordered stages, fresh repeated sources, exact code/frame/prior-output guards,
mid-copy changes, read rejection and metadata isolation. Its configured real
external-image test executes the native helper through both loops, observes
exactly90 bridge stores and two native count requests, and stops before the
separate SHERIF/AFE read-modify-write tail. It supplies no DSP read response.
The focused configured run passed47 checks; firmware-dependent checks skip
when `OT208_UNLOCKED_FIRMWARE` is absent.

## Observed index1 profile output after earphone detection

After the [native earphone popup](headset-route-analog-ff.md#native-earphone-popup-acceptance),
ordinary no-input execution reaches the same helper with saved selection1/1/1.
Input source is`624E8`, output source`62704`: one90-byte row after each old
index0 source. Native code still copies45 halfwords per direction to the same
two destinations. Matching-family `med_struct.h` and the NVRAM editor type
declare six45-word arrays for each direction; no source bytes are substituted.
The present extension is only the observed index1 request, not all six rows.

The original MED frame at`28014` retains four inner return sites from the
index0 path and a new outer return`081B5437`. First three words are1/1/1.
The actual first store at`081854FC` would write H167FFF to`68107E94`, with
R0=`624EA`, R1=`62704`, R2=0 and R3=`68107E94`. All words come from current
ordinary guest RAM. This is MCU output, not a physical calibration result or
DSP computation.

The initial pre-store save exposed a retired first-tone lifetime check: the
old completed MED receipt still records900→100→900, while the current shared
CON1 word is93C after a native tone-control request. The original diagnostic
and failed save are retained; no state is imported from them. The root-owned
retained-tone fix then produces a normal clean pre-store archive at
CPU209605597/device365623791:
`research/retired-first-tone57-check-20261104/pre-profile-copy.ppst`, SHA256
`ca0423340d5c9c5e20ba932dc3415b0626d9d688f11beeb287313d9f2c108512`.
Its complete109779-node graph restores exactly. That fix preserves old MED
data and validates the completed reply's sealed source instead of normalizing
the current register.

The runtime-copy owner adds only nullable `_profile_copy`, initiallyNone.
Old state migration must retainNone, never infer an index1 request from RAM.
The new closed record retains both current source blocks, its complete MED
frame/task/entry, bridge proof, code hashes and every accepted store. The
original90 words, frame, source bytes, bridge proof, history and counters stay
owned separately. Before replacing the first current-map value, the new record
detaches all90 original map entries. Each actual new store then overlays only
that address in the current authored map; unwritten addresses retain the
previously observed value. `authored_word`/`authored_words` report this current
map, while functional DSP reads remain diagnostic. No stale index0 value is
returned as a new physical result.

Existing snapshots remain exact when the new field isNone. Once admitted,
conditional profile metadata distinguishes the retained initial copy from
the current index1 output. Native source/count/destination, current source
word, saved frame, MED task bounds/entry, code and prior bridge-output checks
apply to every store. Historical validation uses captured data and does not
reread a reused MED stack or current parameter table. Later unvisited profile
copies remain diagnostic; no ADC input, DSP result, acknowledgment, IRQ or
audio sample is added.

`tests/test_ot208_dsp_audio_profile_copy.py` checks the separate ledger,
partial current-map overlays, full original provenance, source/frame/order
changes, closed saved-state data and detached views. An isolated original
native helper executes90 index1 stores and the two count45 requests, stopping
before its unknown-read tail; its coefficients are explicit synthetic ordinary
RAM test data. The original index0 tests are run unchanged alongside it. The
first draft's negative cases exposed a missing exception import; that failed
log is preserved, followed by the clean full99-case gate and the final typed
history/bridge checks. Actual live90-store/state acceptance is the next gate.
The final configured component gate passes102cases with0skips in6.60s,
including the unchanged index0 suite and the isolated original index1 helper.

## Live index1 acceptance and complete history

The original native loops complete all90 additional stores at
CPU209606229/device365624423, PC`0818551C`, before the separate control-read
tail. The initial90 source bytes, frame, bridge proof, history and counters
remain intact. The current map contains the actual new stores, and the new
record still owns all90 initial map values. ADC1, the completed controlled
plug, Bias3, FF2, SIM139 and released keypad histories are unchanged.

Archive`runs/native-headset-profile-copy58-20261104/after-profile90.ppst`,
SHA256`6e14e265e4c413c48c02e8d9d4bd6b41f6f2f23093a54ebb86dbae57c346db00`,
restores all109878 graph nodes exactly. Both actual new source blocks have
SHA256`c39e879136cc05c8430900082d8aa6282b88835563e831323c87fc85d87a732d`;
the two different initial source digests remain stored separately. This pilot
uses immutable `research/checked-headset-profile-copy58-20261104/source`,
the isolated checked V58 core and frozen component files. Source/import hashes
stay unchanged and no new input is supplied.

A subsequent integrity check closes theNone case: a completed legacy copy's
current map must match its retained index0 source bytes when no profile record
exists. Dropping a real new ledger cannot relabel its changed map as initial
output. Fresh and partial legacy states retain their behavior, and completed
repeated index0 copies still validate. The final component gate passes105cases
with0skips in8.37s, separately from the earlier102-case checkpoint.

The final installed gate on that exact tightened helper passes3cases with0skips
in92.74s. It reruns the actual90 stores, compares the complete restored graph,
and rejects a normal save that drops the new ledger. Its unmodified emitted
archive is retained as
`runs/native-headset-profile-copy58-20261104/after-profile90-final105.ppst`,
SHA256`ee10b4222689811c41572264d865936b6df92d96ce9d9e1e8c9520773ada2f06`.
The source is `research/checked-headset-profile-copy58-final-20261104/source`.
Use `OT208_DSP_PROFILE_COPY_RUN` for the clean ca042 pre-copy directory and
`OT208_HEADSET_NATIVE_POPUP_RUN` for its recorded profile; the test is
`tests/test_ot208_dsp_audio_profile_copy_machine.py`. No diagnostic RAM is
imported and no request or clock is reconstructed.

The next separate boundary is the VLB H16 read at`0818552A`, address`80400018`.
Its physical bit3 remainsUNKNOWN after the older MCU request. A clean normal
archive stops before that read at CPU209606236/device365624430:
`runs/native-headset-pre-vlb58-20261104/pre-vlb-read.ppst`, SHA256
`0cc3746c3a4bb29171cf3f2393bf9bc61d0d695b15a52894433ffbde4341ff77`.
Its109878-node graph also restores exactly. The popup remains visible;
normal timeout back to a stable connected editor/Idle seed remains pending
this separately proven control path. No additional VLB representation is
admitted by the coefficient-copy extension.

## Native speakerphone profile2

The real NoSIM SOS Hands-Free action reaches the same helper with input and
output index2. The unchanged native selector at `081B6E44` maps mode2 to
R0/R1=2/2; `0810BCD8` computes each source as its original base plus
`5A*index`. At first store `081854FC`, R0 is advanced to`62544`, R1 is
`6275E`, and the captured MED frame begins2/2/2. All saved returns match the
profile1 path, including the outer`081B5437`. This identifies current ordinary
RAM sources`62542`/`6275E`; it does not substitute coefficients or establish
physical speaker output.

The existing nullable record now accepts either independently observed
profile1 or2 when it is pristine. It derives the typed selection from all
three equal frame words and binds source addresses, every native store and
the complete frame to that same selection. Its closed fields and profile1
snapshot values remain unchanged. The single record cannot be replaced,
reset or reused for a later copy: a run that already owns profile1 retains
that receipt. No future index is admitted by this extension.

The clean speaker pre-store is
`runs/native-nosim-sos-speaker-profile2-pre-20261104-170800/pre-speaker-profile2-store.ppst`,
SHA256`d4c6a5e11facc3abbf2b5fe822f394da902eee2986030cf27d5ad809cd4217bc`,
CPU209831040/device475951121. The pilot initially rejected its newer native13
receipt before CPU execution; a new immutable source adds the exact already
checked native13 repeated-read leaf used to emit this archive. A second
pre-CPU harness failure involved an absent optional SIM owner; its log is
retained and the corrected harness preserves thatNone state.

Actual native execution then completes90 stores at
CPU209831672/device475951753, PC`0818551C`. The original90 words, source,
frame and history remain intact; current authored values overlay only actual
new writes. No contacts, ADC sample, DSP reply or IRQ are supplied.
`runs/native-nosim-speaker-profile2-copy59-v3-20261104/after-speaker-profile90.ppst`,
SHA256`f3df62c81d7787686cb396f3538bbe105f84e50393e7f837a7321dc428a3cb81`,
restores all21776 graph nodes exactly. Its source/import hashes stay unchanged.
Seven more native instructions produce a clean pre-OR8 archive,
`pre-speaker-vlb-read.ppst`, SHA256
`9784be3908ca6e9196354b96210e5cfa1a6045693f73c355fea57bc00d51b95e`,
CPU209831679/device475951760, PC`0818552A`. That separately guarded request
remains outside the coefficient-output capture itself.

The component gate passes240cases with0skips in16.75s: observed profile2,
retained profile1/index0 behavior, and the prior VLB proof. The isolated
original helper executes profile2's90 stores and both count45 requests using
explicit synthetic ordinary RAM coefficients; no DSP reads occur. Use
`tests/test_ot208_dsp_audio_speaker_profile_copy.py` for those contracts and
`OT208_SPEAKER_PROFILE_COPY_RUN` for the genuine pre-store directory in its
separate installed native/state regression.

The installed gate passes6cases with0skips in72.90s: three rerun the actual
speaker profile2 and three retain the earlier genuine profile1 path. Both
preserve complete original/current data, restore the whole graph and reject
a missing profile ledger. This gate uses immutable
`research/checked-speaker-profile2-accept59-20261104/source`; its production
copy files are identical to the successful native pilot. The separate
251-case component gate also includes the now captured profile2 OR8 source
contract; that additional proof grants no physical hardware knowledge.
