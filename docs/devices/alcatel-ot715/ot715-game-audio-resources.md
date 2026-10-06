# Native Games sound resources

**Update, 7 October 2026:** this static audit preserves the inventory and native
references before playback implementation. Its unknown-codec fields and remaining
experiments describe that audit's scope. Subsequent [codec proof](ot715-vox-codec.md)
and [guarded native playback](ot715-vox-playback.md) establish the supported
GSM-HR decoding and transport boundary without changing these original resources.

This audit uses revision `c777d5893ca9f3b6760eea411bba70f754b69c0e`
and the external KK188451 image with SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Physical addresses map to raw offsets by subtracting `03A00000`. The offline
tool reads bytes without constructing a phone, executing DSP code, changing
firmware or producing PCM. The related fresh runtime investigation uses the
same image and original keypad; its event attribution remains a separate
source of evidence from the static call references below.

## What Games actually references

**VERIFIED OBSERVATION:** the original game framework exposes engine0 / Killer
Expo and engine1 / Run Run Run. Native dispatcher `03EEC6EC` selects input
`03EE519A` or `03EEE620` using byte `030DA064`; renderer dispatcher `03EEC706`
also selects by this byte. These are the two games already demonstrated by the
[native Games investigation](ot715-games-ui-progress.md), rechecked against the
current raw instructions rather than inferred from sound labels.

**VERIFIED OBSERVATION:** game initialization `03EEFA44/48` calls `03EE873C`
then `03EEDDF8`. The first routine resets loader index `030DA280`; the second
contains eighteen consecutive original `ADR r0, filename; BL 03EE8708` pairs.
All filenames have the prefix `/SDM/GAMES/` and suffix `.vox`. `03EE8708` calls
the native filename-to-source lookup `03C17A72`, storing each returned source
in the next word of `030DA2A0`; a failed lookup stores `FFFFFFFF`. The loader's
slot order differs from the catalogue's alphabetical order. This is a direct
reference chain from game code, not a filename/signature search.

The fresh current runtime independently resolved all eighteen words before
entering Games. Killer's fire handler `03EE529A..03EE52A2` then requested
slot7, whose resolved source is `90A6A60E`. The existence of the separately
catalogued `Gameover.SEQ` does not establish a Games reference to that melody.

## Catalogue, payloads and framing

**VERIFIED OBSERVATION:** the original linked resource directory reaches node
`03B3AE08`, tag `A6`, kind `1000`, next `03B3DE2C`. Its bank starts at
`03B3AE0C`: a little-endian u16 count18 and nineteen relative u16 offsets
follow the tag/kind. The first offset is `002C`; the final sentinel points
exactly to the next linked node. Unlike the ringtone A3 bank, A6 uses u16
directory offsets.

The A0 bank's groups8/9 locate the game count at `03B3F9B4` and eighteen
56-byte filename records at `03B3F9B8`. Each record has payload length at+0,
opaque word at+4, ID at+8 and filename at+10. IDs `A600..A611` follow A6
directory order; every length matches its exact bank extent. Every named entry
matches one original game loader reference. Native encoded file sources use
`90A6A600..90A6A611`, also observed in the fresh runtime slot table.

All eighteen payloads begin with `.VOX` and contain complete eighteen-byte
records: halfword `0990`, fourteen opaque bytes, and `0200`. Every twelfth
record ends with `4200` instead. This independently rechecks the existing
[VOX framing boundary](ot715-vox-boundary.md) on the distinct game bank. There
are **678 frames**, 9,492 opaque encoded bytes and 12,276 total resource bytes.
No resource is truncated or requires inferred padding. The frame command/count
is transport framing, not an independently identified codec or note instruction.

| ID | Loader slot | Native filename | Physical address | Raw offset | Bytes | Frames | Direct call evidence |
| --- | ---: | --- | --- | --- | ---: | ---: | --- |
| A600 | 0 | bonus_1.vox | 03B3AE38 | 13AE38 | 76 | 4 | Killer and Runner |
| A601 | 12 | botexplov0_1.vox | 03B3AE84 | 13AE84 | 1696 | 94 | Loaded; no direct immediate-slot call in inspected range |
| A602 | 13 | botshot1v0_1.vox | 03B3B524 | 13B524 | 562 | 31 | Loaded; no direct immediate-slot call in inspected range |
| A603 | 10 | checkpoint_1.vox | 03B3B756 | 13B756 | 868 | 48 | Killer and Runner |
| A604 | 4 | died_1.vox | 03B3BABA | 13BABA | 958 | 53 | Killer and Runner |
| A605 | 11 | effort_1.vox | 03B3BE78 | 13BE78 | 256 | 14 | Runner |
| A606 | 17 | electro_minev0_1.vox | 03B3BF78 | 13BF78 | 634 | 35 | Loaded; no direct immediate-slot call in inspected range |
| A607 | 2 | explode_1.vox | 03B3C1F2 | 13C1F2 | 472 | 26 | Killer and Runner |
| A608 | 3 | explode_2.vox | 03B3C3CA | 13C3CA | 868 | 48 | Killer |
| A609 | 14 | lift1v0_1.vox | 03B3C72E | 13C72E | 1426 | 79 | Shared actor/framework code |
| A60A | 15 | lift2v0_1.vox | 03B3CCC0 | 13CCC0 | 940 | 52 | Loaded; no direct immediate-slot call in inspected range |
| A60B | 5 | pawn_1.vox | 03B3D06C | 13D06C | 166 | 9 | Shared actors and Runner |
| A60C | 6 | pawn_2.vox | 03B3D112 | 13D112 | 166 | 9 | Shared actor/framework code |
| A60D | 16 | scanner_1.vox | 03B3D1B8 | 13D1B8 | 706 | 39 | Loaded; no direct immediate-slot call in inspected range |
| A60E | 7 | shoot_1.vox | 03B3D47A | 13D47A | 1030 | 57 | Killer fire at03EE52A2; two other Killer references |
| A60F | 8 | shoot_2.vox | 03B3D880 | 13D880 | 940 | 52 | Killer and Runner |
| A610 | 9 | shoot_3.vox | 03B3DC2C | 13DC2C | 238 | 13 | Killer |
| A611 | 1 | turn_1.vox | 03B3DD1A | 13DD1A | 274 | 15 | Runner at03EEEC3C |

The tool records all **68** direct `BL 03EE875C` references found in the bounded
game code range `03EE3000..03EF14FF`, their immediate slot operands and resource
links. No computed slot call was found in that range. “No direct call” does not
prove a loaded entry can never be used: indirect references, downloaded content
or other code paths have not been exhaustively excluded. Filename meanings do
not independently establish gameplay triggers.

## Game-side selection and admission

**VERIFIED OBSERVATION:** common wrapper `03EE875C` requires a non-`FFFFFFFF`
slot source, byte `030DA10B==1`, and nonzero byte `030DA110`. If admitted, it
allocates `10C` bytes, places game event `90` at packet+13, literal1 at+14,
caller R1 at+15, literal1 at+16 and the selected encoded source at+18. It
clears `030DA110` at `03EE87B8` before publishing through `03EF034C`.
The fresh Killer event supplied R0=7, R1=5 and both gate bytes=1.

**VERIFIED OBSERVATION:** isolated external-firmware tests execute the original
wrapper and reply handlers with ordinary caller-owned RAM. An invalid slot
source, enabled byte other than1, or a zero admission byte returns before
allocation or publication, leaving those globals unchanged. Nonzero admission
values1,2,FF reach the original allocator with R0=`10C`; these tests stop there
without allocating a packet or substituting successful transport.

Native reply handler `03EF0CA4` sets the admission byte to1 only for packet+13
values`00`, `81`, `85`. Tests execute all256 status bytes from both initial
flag values. Status`84` returns immediately and **does not rearm**. Parent
`03EF0CE2` reads packet+11 bits0..5 through original getter `03D0D5E4`:
subtype0/packet+13==0 sets1, subtype0/nonzero status clears0, subtype1 clears0,
and subtype4 invokes `03EF0CA4`. Tested subtypes2,3,7,8,63 leave the byte
unchanged. Parent `03EF0D34` admits this classification only when original
getters find packet+10 bits6..7 equal0 and packet+12 bits2..7 equal1; other
categories follow separate original handlers or return. All protected image
bytes remain identical after the tests. These isolated branch checks prove
the callback contract, not delivery of a callback in a running game.

**STRONG DEDUCTION:** `030DA110` tracks admission/rearm ownership for outstanding
game sound work. The wrapper separately retains caller R1 in packet+15, so the
admission byte is not that retained caller argument. Its exact transaction meaning still
requires observed native callback ownership. Forcing it to1 would bypass the
original state machine.

Several Runner input actions have no unconditional sound call:

- Normal facing/movement in `03EEE620` does not itself request audio.
- Transition helper `03EEE576(new_state)` must first obtain nonzero results
  from `03EEE4E4` and `03C3A710`. New state4 requests slot8 at `03EEE5DE`.
  New state2 or3 differing from the prior player state requests slot11 at
  `03EEE60E`. These are branch conditions, not proved audible event labels.
- The configured action7-equivalent branch at `03EEE71C` sets player byte+0A
  to1 only in states2,6,7. Update `03EEEA20` calls transition search `03EEE9F2`
  only when player+11==0, player+0E==0 and player+0A==1. That search tries
  states3,4,5; an input without these conditions can legitimately be silent.
- Other bounded Runner references include slot4 at `03EEEC12`, slot1 at
  `03EEEC3C` after `03EEEB7C` returns nonzero, slot2 at `03EEE9A4` when an
  actor's byte+6 counter becomes4, slot0 at `03EEF276/2A4`, slot5 at
  `03EEF320`, and slot10 at `03EEF2D2/34E`.

These conditions are read from original instructions. A screenshot, a pressed
key, or a label such as “effort” alone is insufficient to claim that a native
sound request executed.

## Format and implementation boundary

**VERIFIED OBSERVATION:** these game resources contain VOX frames, not SEQ
sections. There is no decoded channel, family, variant, pitch, gate, velocity,
wait or musical EOF to assign. Treating opaque halfwords as SEQ commands would
invent musical data. The static audit therefore reports sequence/instruments,
sample rate and duration as unknown or inapplicable, rather than supplying the
startup instrument or an approximate ringtone patch.

The existing native VOX parser/control investigation remains relevant:
`03C03F70` selects format2 and the four-byte header, `03C04180..03C041A8`
uses file metadata for the remaining extent and extracts bits4/5 from missing
factory170C; the sound-mode selector chooses mode12. The native framed stream
path changes `0990` to `093C` while preserving count, opaque payload and flags.
This describes the downstream native format contract, not proof that every
game transaction reaches it. Unlike startup SEQ, VOX selects stream1 and has
no established tick scalar or musical deadline. Mode12 calibration, factory
option semantics, the DSP stream1 codec dispatch and PCM clock remain separate
unresolved requirements.

Current `src/ot715/sound_diagnostics.py` admits the proved startup/SEQ/IAL
paths and declines unsupported format2 before event1905 allocation. Its
read-only source helper resolves A3 only; an A6 source is logged as unresolved
metadata even though the game file exists. This diagnostic limitation is not
a missing firmware resource. The fresh Killer request reached that original
error branch before game parser/DSP transport. Startup PCM present in the same
run is a control, not game PCM.

**VERIFIED OBSERVATION:** the final fresh Runner trace records slot8/source
`90A6A60F` at tick14300 and a later slot2/source`90A6A607` at tick14852. The
first request publishes and is declined at the stream API. The second original
wrapper observes admission byte0 and returns without publication. A further
4,000-tick dwell observes no `03EF0D34/0CE2` reply or rearm, although these
observers do record the PCs during earlier carousel activity. This is a blocked
later native request, not evidence that the explosion file is absent or that
normal movement should continuously produce sound. The original guard tests
independently establish the consequence of the observed zero byte.

**VERIFIED STATIC OBSERVATION:** the selected stream-error branch
`03C05952..5E` returns `10003C00`. Original caller `03D199DC` tests that return
at `03D19AA4/AA6`; a nonzero result skips descriptor commitment and the
`03D199CA` call, then returns the error. The indirect-method continuation in
`03D1A55A`, at `03D1A5EE/5F0`, likewise takes its nonzero cleanup route through
`03D1A0D6` instead of its successful ownership path. That routine resets the
0x30-byte work record, with nested reset/free operations through `03D1A0AC`.
There is no direct reply publication in these error continuations. This fits
the fresh trace's missing rearm; downstream cleanup callbacks and the complete
transaction ownership contract remain unresolved. It does not authorize an
invented error reply or an automatic admission reset.

**UNRESOLVED / INSUFFICIENT EVIDENCE:** the fourteen-byte encoded bodies suggest
the existing falsifiable GSM-HR hypothesis, but matching width and frame cadence
do not identify codec, packing, decoder state, rate or timbre. Original synthesis
cannot be claimed from these bytes alone. The supplied material is sufficient
to locate, read and structurally frame all eighteen game effects; it is not yet
sufficient to reconstruct their PCM faithfully. SEQ instrument support alone
would not decode this bank. Whether another game path uses SEQ, generated tones
or a separate resource family remains unproven beyond the references audited.

## Reproduction and checks

Run from the repository with the external image and source imports:

```powershell
$env:PYTHONPATH='src'
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
.\.venv\Scripts\python.exe scripts/inspect_ot715_game_audio.py $env:OT715_FIRMWARE --output artifacts/devices/alcatel-ot715/game-audio-static-20261007/inventory.json
.\.venv\Scripts\python.exe -m pytest -q tests/test_ot715_game_audio_inventory.py tests/test_ot715_game_audio_gate.py tests/test_ot715_ringtone_inventory.py -p no:faulthandler
```

An optional `--extract-dir` writes the eighteen original files privately using
exclusive creation; existing files are never overwritten. Metadata contains
resource/opaque-body hashes and full call lists, not audio or firmware bytes.
The generated inventory and fresh runtime captures remain ignored artifacts.
No raw resource or DSP/reference input is committed.

The combined selection passed **91 tests, zero skips** in3.64 seconds, including
41 new native admission/reply checks. The resource checks cover signed ARMv4T
BL targets, all original loader/catalogue/
bank links, actual two-game call references, all frame extents/cadences, explicit
unknown codec/instrument fields, image identity and private extraction safety.
Changed offsets, sentinel, count, ID, size, native loader, filename, slot,
frame marker and flags are rejected. The resource checks do not claim runtime
codec execution or audible sound. The branch checks execute unmodified ARM
firmware and do not supply allocation, publication, transport, decoded PCM or
completion success.

The smallest remaining game-side experiment is to follow the original nonzero
return from `03D199DC` through `03D1A55A` cleanup, recording retained request
ownership and any native reply metadata. The final fresh traces already show
the missing `03EF0D34/0CE2/0D04/0D10/0CA4/0CC0` rearm after decline. A read-only
A6 metadata helper can independently make diagnostic reports resolve these
existing files; it would not admit or decode them. The downstream codec
experiment remains the original stream1 command3C dispatch or an independent
known-input Alcatel VOX conversion/handset capture. Neither a guessed timeout
nor an invented waveform resolves either boundary.
