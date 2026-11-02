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
