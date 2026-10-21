# OT-715 original VOX codec and independent decoder

The original Games effects are GSM-HR recordings. The emulator decodes their
original encoded data with an independent codec implementation; it does not
replace them with SEQ instruments, generic effects or recordings from the PC
Suite. This decoder establishes a PCM boundary, not an emulator for the original
unidentified DSP ISA.

## VERIFIED OBSERVATION: codec, source integrity and packing

The original OT-715 PC Suite CD contains ONDIM's `ExportVox.dll` and
`ExportVox/VoxParameters.xml`. The XML identifies version 1.02, 18 January 2002,
`VocoderTypeName=gsm_hr` and `EncodeNoDTX=true`. The converter's original preview
normalizes input to mono 16-bit 8000 Hz and operates on 160-sample frames. Its DLL
SHA256 is `3b063016c22523b79f28749f6d4d242773f4e8979802c2fadfee76e0fa26299a`.
The original CD remains an external investigation input, available from the
[preserved original PC Suite](https://archive.org/details/alcatel-ot-715-pc-suite).
The whole ISO was verified as 383,752,192 bytes, with archive SHA1
`8b04027769c4f9d05b515421b1b4845c2e11e5d4` and SHA256
`d3c08ef1176bccd9d352928a1e6a5070b8ea26d651c1853d5a0127102012e305`.
The previously retrieved installer ranges are byte-identical to that whole ISO:
`data1.cab` at 104224768 / 1476103 bytes, `data1.hdr` at 105701376 / 288153 bytes,
`data2.cab` at 105990144 / 25615739 bytes and `Setup.ini` at 132433920 / 298 bytes.
The metadata fixture retains these identities; the ISO, extracted converter and
sound files remain external inputs.

Original frame reader `100265D0` reconstructs metadata from the last halfword.
Trailer bits 8..11 identify codec 2 as GSM-HR; bit 14 supplies TAF, the time
alignment flag. Thus `0200` and `4200` are good-speech HR frames with TAF respectively
clear and set. The observed every-twelfth-frame TAF cadence is consistent with
GSM-HR's twelve 20 ms frames per 240 ms interval, but that cadence alone was never
treated as codec proof. See the primary
[GSM 08.61 specification](https://www.etsi.org/deliver/etsi_i_ets/300900_300999/300979/01_60/ets_300979e01p.pdf).

The original HR preview `10023A10` calls unpacker `10023B10`. Bit extractor `10026340`
reads each little-endian halfword least-significant-bit first. The 112 speech bits
then select the voiced or unvoiced significance ordering with bits 93/94.
Tables `10053158`/`10053318` and `10053238`/`100533F8` identify the codec parameter and
bit position. The voiced mapping agrees with GSM 05.03. The original unvoiced
mapping retains its reversed LPC2 positions 78/80; treating the data as ordinary
network-packed fourteen-byte HR frames produces incorrect PCM. The new Python
adapter records this precise device packing separately from the codec engine.

The existing original-resource planner validates the exact firmware hash, A6/A3
linked directories, source handles and complete `0990` records. The native ARM
stream 1 producer rewrites `0990` to `093C` while preserving encoded data and flags.
It does not decode PCM. See [original Games resources](ot715-game-audio-resources.md)
and [native codec/DSP investigation](ot715-game-audio-instruments.md).

## VERIFIED OBSERVATION: independent decoder and comparison

The selected independent library is Themyscira libgsmhr1 from its official
[GSM codec libraries r5 release](https://www.freecalypso.org/pub/GSM/codecs/gsm-codec-lib-r5.tar.bz2).
The source archive SHA256 is
`e69282c361ba2a1398adf268d801e8b12cbf71667eb093d55e49a856324a2ee6`.
Its stateful HR decoder is derived from ETSI GSM 06.06, as its retained upstream
documentation states. The selected decoder source files, original hashes,
unchanged license text and our changes accompany the repository. No firmware,
handoff or decompiler reference C is compiled.

The unmodified standard 13-bit precision path reproduces the distributed
GSM 06.06 v4.2.1 `SHORT.DEC`/`SHORT.OUT` 100-frame control exactly:
PCM SHA256 `ddb324d769384d81e2bed5f3297104e53855fe37b593412b0aa6720e12677eb9`.
The original PC Suite preview retains the final three PCM bits. A separately
named full 16-bit precision entrypoint preserves those bits while retaining the
standard entrypoint. This changes output precision, not codec state or filters.

The original preview was executed inside a bounded, memory-only x86 Unicorn VM.
The production independent decoder matched it **bit for bit for all 30 original
VOX resources: 18 Games effects / 678 frames and 12 A3 sounds / 2,329 frames**. All 3,007
frames / 481,120 samples match. The committed fixture contains only filenames,
counts and the original preview's PCM hashes, with no encoded or PCM assets.
Original CD COW1, YEAH and BIRD I waveform comparisons independently corroborate
the packing and 8 kHz rate, with correlations 0.786, 0.824 and 0.864 and the common
35-sample codec delay. Lossy source-WAV correlation is supplementary evidence;
the original preview comparison is exact.

## STRONG DEDUCTION: supported playback boundary

The original converter's explicit codec identity, packing and exact preview
comparison establish a usable decoder for the observed good-speech Games/A3
catalogue. They do not establish the handset's physical output calibration.

`decode(frames, flags)` returns immutable PCM16LE mono 8000 Hz with 160 samples per
accepted frame. Each bulk call replays from reset. Live requests now use ABI2's
incremental `Decoder`, advancing the same predictor once per accepted frame;
an accepted guest-owned prefix reconstructs its excluded cache after load.
The [distortion investigation](ot715-vox-distortion.md) records byte-identical
output and the real-time cost of the former per-frame prefix replay.
No opaque native pointer or host playback handle belongs in a guest save state.
Saved transfers are checked against their exact original frame prefix, pinned
native request and legal mailbox phase before installation. Expected code-byte
caches are rebuilt from the immutable runtime range definitions and external
firmware; saved caches cannot authorize patched original instructions.
The policy identities are `ot715-gsmhr-r5-preview16-v1` and
`ot715-gsmhr-lsb16-importance-v1`. Playback begins only from validated native
DATA; decoding a full resource does not authorize playing it early.

## UNRESOLVED: physical DSP output and other policies

The physical handset's DSP PCM precision, output gain and amplifier calibration
remain unresolved. The original PC Suite's full 16-bit preview is the verified
emulator boundary; no claim of physical handset sample identity follows from it.
The DSP ISA and complete DSP execution also remain unresolved.

**WORKING HYPOTHESIS:** the handset's GSM-HR path uses the same speech parameters
and rate as its original content converter. The observed native ARM framing
supports this hypothesis, but no physical DSP PCM capture currently tests it.

**INSUFFICIENT EVIDENCE:** other VOX codecs, DTX/SID policies and factory EBA5
flag meanings. The implementation rejects unverified frame flags and SID policy
instead of inventing a substitute sound.

## Build and reproduce

Build from source with an existing compiler:

```powershell
.venv/Scripts/python.exe scripts/build_ot715_vox_codec.py --zig PATH_TO_ZIG
# On a host with a suitable system C compiler, --cc PATH_TO_CC is also supported.
```

The builder downloads nothing. It records every selected source hash, compiler
command, output hash and ABI in `build/ot715-vox/build.json`; cached builds require
an exact source and output match. Source execution validates this identity before
loading the helper. An absent or mismatched helper is an actionable failure and
has no guessed audio fallback. Packaged builds include the independent library
and its identity, requiring neither the CD nor an external interpreter/compiler.

For the original preview comparison, supply both external inputs and place the
metadata-only report in ignored artifacts:

```powershell
.venv/Scripts/python.exe scripts/validate_ot715_vox_codec.py `
  --firmware EXTERNAL_OT715_IMAGE `
  --original-converter EXTERNAL_CD_ExportVox.dll `
  --report artifacts/devices/alcatel-ot715/vox-codec/comparison.json
```

Focused validation: 56 codec/build/provenance/prefix-replay tests passed with the
external original firmware and rebuilt independent helper, with no skips.
The original converter audit reports 30 clips, 3,007 frames, all bit-identical.
