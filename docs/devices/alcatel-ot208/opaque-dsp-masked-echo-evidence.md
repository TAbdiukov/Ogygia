# Native A4 masked same-word echo

**CONFIRMED runtime:** the explicit unlocked continuation first reaches H16
`500000A4` at copied PC `40002D00`, after63,310,507 admitted instructions.
The current SP is `40005C44`, LR is `4000323B`, native mode `BB42A` and field
byte `BB444` are both0, and calibration state `459EC` is12. The following
slave word `58000042` is an actual fully known MCU-authored0 in active SHERIF.
The composed external image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
No physical DSP value or new virtual input is established by this observation.

## Native dataflow

**CONFIRMED raw:** copied bytes `40002CE0..40002D3F` equal external ROM
`0827F270..0827F2CF`; the reported `40002C44`/`0827F1D4`100hex-byte span has
SHA256 `4730ea242471f820b43bdcd9625dcc832ad122379056ff67dc02d6c237ff53f1`.
The guard also includes the actual helper prologue: `40002C20` copied from
`0827F1B0`,124hex bytes, SHA256
`4f031c4dd16ebf8a5aafcb25dc600c61e08fd3b6f13e11cfe7bd3c1b784f49ca`.
That extent includes every instruction and literal used by this bounded tail.
The supporting original-image C is `sub_27F2C4`, lines600615–600664; the raw
copied instructions take precedence over its inferred types.

| PC | Native effect |
| --- | --- |
| `40002D00` | H16 `500000A4` into R0. |
| `40002D02..06` | Construct `F800` and clear only R0's high five bits. |
| `40002D08` | Load native byte `BB444` into R1; current value0. |
| `40002D0A..0C` | Shift the authored field left11 into R2, OR it into R0. |
| `40002D0E` | Echo H16 R0 to the same `500000A4` word. |
| `40002D10..12` | Set known source base R6=`58000040`. |
| `40002D14` | Replace R0 with actual MCU-authored H16 `58000042`=0. |
| `40002D16` | Shift that known0 right5, discarding opaque NZC flags. |
| `40002D18` | Guard boundary: R0=R1=R2=0, R6=`58000040`, NZCV=`40000000`. |

For every initial halfword `x`, this field0 path writes only `x & 07FF` to
the same word. No unknown bit enters an address, branch, ordinary RAM store,
other port, or surviving register. The existing low11 bits remain unknown.
All input words follow the same branch-free12-instruction path through the
known-load/flags clobber. This does not identify the field's physical purpose,
the initial word, its DSP producer, or an acknowledgement/measurement meaning.

The live frame caller `400031F8` must equal `0827F788` forF4hex bytes (SHA256
`f7c5d1a1d6357206b53040f5c94119ea73c7559a1a6049b94076c21927a04745`).
Its outer caller `400017A4` must equal `0827DD34` forC4hex bytes (SHA256
`e20370db649e3f3ff59f4f51956aebd966720d5b87bfffecb317b4868bafce20`).
Saved returns at SP+14/+2C/+44hex are `4000323B`, `400017FB`, `0819A267`.
Source ROM must also remain unchanged. All guard reads are bounded ordinary
memory reads; none inspect an unknown device port for provenance.

## Compatibility boundary

**EMULATOR POLICY:** `OpaqueDSPMaskedFieldEcho` is disabled by default. At only
the exact native read above it may use low11 representative0 while the global
instruction gate enforces all12 following PCs, preserved registers, current
frame, live code and literals. Entry register context, mode0, field0, native
state12, captured command7 invalidation, and actual SHERIF42 full-known0 are
required. The known source is checked again at the final clobber boundary.
An interrupt, changed code/frame/source, extra write, omitted callback or
missing clobber remains diagnostic.

The single expected H16 echo requires both Board validation and global CPU
store observation, in either callback order. Only that global observation
records internal partial metadata: representative0, known mask`F800`, unknown
mask`07FF`. The word is in the reserved command-buffer range, so it is not
inserted into generic known-MCU SHERIF storage and is never marked fully known.
All other reads remain subject to the calibration command-buffer invalidator;
the partial representative cannot be consumed as a result. No ordinary RAM
taint is needed because the only escaping unknown bits remain in the same
reserved word.

The exact same operation can be admitted again only after its prior known
clobber completed, with every guard repeated and a freshly captured frame and
entry context. Separate admission/discard counts preserve that evidence.
Repetition supplies no additional knowledge about the low11 bits. Source
machine/profile wiring and a fresh complete firmware run are separate from
the component tests; there is no whole-frame or GUI acceptance claim here.

## Validation

`tests/test_ot208_opaque_dsp_masked_echo.py`:66 configured checks passed with
the external unlocked input. The native differential executes all2,048 low11
values with high field0 and again with high field`F800` (4,096 actual native
executions). Every run makes exactly one H16 store, to the same A4 word with
the low11 input preserved, and converges to one identical register/flags state.
Two additional native executions pass the real component gate with both
Board/global callback orders. Unit checks cover exact repeated requests,
unchanged unknown masks, missing/duplicate callbacks, wrong stores, IRQ escape,
changed live/source code, current frame and metadata failures, known-source
loss, native field/state changes, rejecting unrelated Board writes before
another owner can mutate its state, and the disabled default. Firmware bytes and
reference C are external and are not compiled into these tests.
