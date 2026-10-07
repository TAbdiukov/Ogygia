# OT715 ROM-selected kit synthesis

Channel 9 now resolves its original note operand through the external ROM kit
map, separately from melodic program state. The seven supplied SEQ resources
using that dispatch are Ding, Tada, Claps, Latinos, Zouk, Reggae and Bass.
Their original commands, transport, timing, volume, velocity and note gates
are preserved. This replaces the preceding program 8 substitute on this path.
The separate melodic program 8 renderer used by Drum and the C cue is unchanged.

## Evidence and implementation boundary

| Source | Classification and observation | Consequence and confidence |
| --- | --- | --- |
| `ot715-kk188451-original-image`, SHA256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462` | `firmware_observation`; original kit map/descriptors, parameter blocks 17/18/19 and 470-byte noise basis | High confidence in these bytes and lookup identities. Loaded from the guarded external image, never copied from field audio. |
| `alcatel-ot715-pc-suite-exportseq-2002`, SHA256 `73eb9c16b914cbed85e2cbe62adc5c9bb7670ca5529ac3915c50b3929e27d7a4` | `manufacturer_converter_observation`; original kit lookup, modal initialization, all-pole history, stage counters and noise generator | High confidence in the executed converter operations. Its relationship to byte-identical ROM data supports the shared interpretation; it does not establish the handset's full DSP ISA or identical output. |
| `ot715-ringtones-field-001`, SHA256 `cc28b7c9470ebf16422cfdf0b8a27b3be5fcf89440b60887841559e11a4fab83` | `hardware_field_recording`, acoustic-output scope; one session, mono derivative and child excerpts | Independent constraints on partial relationships, relative decay, event intervals and broadband output. Capture response, compression and masking remain uncertain. |
| `ot715-c-drum-field-001` | Separate `hardware_field_recording` supporting the established C model | Preserved separate provenance and protected renderer; this newer session's Drum excerpt is regression-only. |

The source image and original manufacturer converter have separate scopes.
`InstrumentResources` stores only proven ROM fields on `SequenceInstrument`.
The five small converter parameter blocks for presets 10/11/13/15/16 are
declared in `percussion_parameters.py`, with exact original block hashes and
addresses. No nontrivial twelve-byte anchor for these blocks was found in the
phone image. Applying them to the handset remains **model_fit**, and metadata
explicitly reports `firmware_parameter_match=false` and no ROM parameter
address. They are original synthesis coefficients, not decoded audio, a fitted
spectrogram or a generic soundfont. Presets 12/14 are not requested by these
seven resources and retain explicit engine-family substitutes.

The old patent-based startup model is retained for melodic program 8. Its
approximate values are not treated as measured hardware truth or propagated
into the new kit patch lookup.

The causal implementation sites are the
[paired ROM lookup](../../../src/ot715/instrument_resources.py#L54),
[shared packed-modal conversion](../../../src/ot715/percussion_parameters.py#L102),
[all-pole output history](../../../src/ot715/percussion_synthesis.py#L117),
[independent kit generation/reconstruction](../../../src/ot715/percussion_synthesis.py#L167)
and [wide final mixing](../../../src/phoneemu/audio/additive.py#L77).
The generic [Python reconstruction](../../../src/phoneemu/audio/reconstruction.py#L90)
and [optional native arithmetic](../../../src/w5200/native/hooks.c#L539)
carry no instrument or reference-media identity.

## Shared parameter conversion

`percussion_parameters.modal_parameters` interprets engine 2's common variable
layout once: integer harmonic count and Q10-ratio count in word 4, packed
integer nibbles, Q10 ratios, Q15 pole radii and alternating signed amplitudes.
The amplitude shift from word 2 uses original signed16 wrapping; preset 16's
positive packed byte 131 therefore wraps negative after its shift. The original
converter's bounded initializer independently verifies every initialized
amplitude for presets 13/15/16/17/18. There are 11/12/6/4/22 modes respectively;
an acoustic spectral line is not used to infer this count.

Preset 17's ROM words establish four ratios `1,1125/1024,1296/1024,1337/1024`,
radii `32749,32759,32754,32750` divided by 32768, and packed amplitudes
`11,-207,79,-226` before the original shift. These explain Ding's weak base
mode and its stronger nearby modes without a per-ringtone gain or pitch table.
The same resolved preset is requested by Latinos. ROM preset 18's full
54-word layout is decoded by the same helper.

Preset 17's second word is retained as the actual ROM `09F1`, rather than the
converter's `0001`. Its role is not established and the compact modal renderer
does not interpret that word. Together with unresolved original phase/transition
arithmetic, this remains a specific limit on claiming exact handset timbre;
matching modal ratios does not recover every header field or physical DAC stage.

`percussion_synthesis._modes` implements compact damped sinusoids from those
parameters. One common gain normalization preserves relative patch shifts.
Phase, attack/release, continuous oscillator arithmetic and overall level remain
approximations. Frequencies use the existing original twelve-note tuning table;
the original requested selector is retained for tracing and the separately
resolved ROM pitch controls synthesis.

Engine 3 uses the external ROM's five planes of 47 signed samples. They are
byte-identical to all 470 bytes generated by the converter's bounded original
initializer; basis SHA256 is
`92050b8f98f023a39cc843c844430f034d5c0181f36a3677fb720162ec0f54da`.
The model uses the converter's signed phase recurrence, intermediate saturating
plane sums and observed 32-sample render callbacks. This is authentic ROM noise
data, not noise extracted from the recording. Independent voices/retriggers
initialize their state reproducibly. Hardware global PRNG state and exact
sample identity are not established.

The stochastic parameter blocks contain two banks of **all-pole feedback**
coefficients. History holds previous filtered output, not previous excitation.
An isolated original-code diagnostic with preset 19's first coefficient -7868
and output history 1000 produces +60, confirming the feedback subtraction and
signed quarter scale. Original amplitude updates independently confirm the
`1 - stage_coefficient/524288` float interpretation. Applying the words as FIR
or normalizing them by their absolute sum gives the wrong spectral shape.

The compact generator changes coefficient banks with a history reset, applies
original sample-count stage extents and keeps the requested gate. It approximates
fixed arithmetic, exact transition-sample bookkeeping and terminal tails;
bounded original traces expose one/two-sample transition differences. It does
not claim bit-identical original rendering. Model rate 8000 is a manufacturer
converter observation, not a DSP clock derived from the recording's 48000-Hz
rate. Host-rate reconstruction acts on newly generated noise, never the reference.

The initial linear rate conversion demonstrably removed generated high-band
energy: a 3-kHz sinusoid lost 4.22 dB at 8000→22050 Hz, and 3.5 kHz lost
5.86 dB. Original converter rendering and the compact generator agree on raw
2–4-kHz power to about 0.002 percentage points for the two diagnostic stochastic
presets, before conversion. This isolates an emulator presentation defect from
remaining handset/capture uncertainty; changing patch coefficients to offset
it would conflate the two causes.

`phoneemu.audio.reconstruction` now provides bounded source-Nyquist sinc
reconstruction, with a Kaiser8.6 window, 64-sample radius and 4096 fractional
phases generated analytically. This preserves amplitude to within 0.05 dB
through 3.5 kHz, with a finite transition near 4 kHz. It adds no reference-derived
EQ, per-note gains, phase correction or timing warp. Its kernel cache is a
generic analytic interpolation function, not recorded samples or a captured
spectrogram. The model's 8-kHz band limit and reconstruction filter are still
approximations; the handset's DAC clock and physical analogue response remain
unproven.

Only this OT715 stochastic path uses the new helper. Optional native arithmetic
in `src/w5200/native/hooks.c` and the complete Python fallback use identical
kernels and absolute positions, keep wide doubles, and preserve integer
source samples exactly. They own no sequencer, voice allocation or completion
state. Existing native entrypoints and ABI are unchanged. Captures fingerprint
the C source and selected arithmetic DLL as well as Python source, so a stale
or rebuilt arithmetic image cannot silently share a source identity.

## Mixing and lifecycle

Every resolved kit event remains an independent voice. `mix_percussion`
produces a wide pre-mix contribution with absolute event onsets, per-note
volume/velocity and gates. Melodic voices and kit voices enter the shared
additive renderer before its one final saturation/quantization. The optional
`initial_mix` leaves other devices' preceding default path unchanged; tests
exercise cancellation of wide values before clipping. The Python fallback
uses the same kit contribution. No polyphony limit is reduced and no channel
is raised merely because its field mixture is quiet.

Generation retains the 50-million-operation bound. The accounting counts
active feedback taps rather than both coefficient banks/header words, and
does not charge noise work to modal voices. The full two-pass Zouk request
exposed and verifies this distinction; increasing the limit or dropping its
events is unnecessary. Reconstruction has a separate tap budget derived from
that existing admission: at most 128 taps per admitted output position. Each
reconstructor admits one complete supported 60-second output extent at up to
96000 Hz; aggregate conversion remains bounded by the existing generation
limit times 128. A 20-second, 22050-Hz renderer regression verifies that changing
the interpolation algorithm does not reject or shorten an admitted long gate.
Native completion and cancellation still belong to
the existing firmware/DSP stream path, independently of offline rendering.
Archive policy `ot715-rom-kit-compact-generators-v1` rejects older cached sound
plans before changing the mixer.

## Reproduce and evaluate

Mapping and parameter conversions can be reproduced from the external image
and original converter without compiling reference C or loading the DLL into
the host. Each original call runs in a bounded memory-only x86 interpreter.

```powershell
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
.venv/Scripts/python.exe scripts/inspect_ot715_instrument_mapping.py --firmware $env:OT715_FIRMWARE --original-converter C:\reference\ExportSEQ.dll --report artifacts/devices/alcatel-ot715/kit-proof.json
.venv/Scripts/python.exe scripts/build_native_hooks.py --zig C:\tools\zig.exe
.venv/Scripts/python.exe scripts/render_ot715_ringtone_probe.py assets $env:OT715_FIRMWARE --sample-rate 22050 --gain 0.25 --repeats 2 --stems --output artifacts/devices/alcatel-ot715/kit-assets
.venv/Scripts/python.exe -m pytest -p no:faulthandler tests/test_ot715_percussion_synthesis.py tests/test_ot715_percussion_parameters.py tests/test_ot715_instrument_resources.py tests/test_ot715_approximate_synthesis.py tests/test_ot715_sequence.py tests/test_audio_additive.py -q
```

Actual final captures are ignored under
`artifacts/devices/alcatel-ot715/ringtone-followup-20261008/assets-final-v5/`.
All 24 SEQ and 12 VOX resources rendered at 22050 Hz, mono, gain 0.25, two
requested passes. The other ten catalogue entries use native IAL register
captures, documented in [IAL waveform evidence](ot715-ial-waveform.md).
The asset run has stable source hashes and no blocked resources. Earlier
candidate captures remain separate; v2's Zouk failed the overcounted work
estimate and is not a successful current Zouk render. V3 retains the preceding
linear conversion; v4's all-source identity changed during the unrelated,
requested About-license correction and is not the final stable capture.

Independent hashing of 179 actual WAV/PCM rows across the preserved capture
epochs verifies the report values. Compared with v3, reconstruction changes
only Tada, Claps, Zouk, Reggae and Bass. The other nineteen SEQ files (including
modal Ding/Latinos and protected Drum) and all twelve VOX files retain identical
WAV bytes and frame counts. Drum's WAV SHA256 remains
`d2c37e03ac43781634a8c54b37b3e3b48a3a28d101c7ecdf73281b64d139fef7`.
Original descriptors, controls, decoded note fields, timebases and transport
extents are invariant wherever compared. The source-stable eight-selection
native trial also produces PCM identical to the corresponding final asset
renders, with three natural completions, five original cancellations, eight
completed cleanups and unchanged streaming/playback state roundtrips.

The final asset run simulated absence of both acoustic packs, the original
video and the original PC Suite input directory by rejecting file opens and
filesystem lookups. It completed with **zero reference-access attempts**.
No reference media, images, NPZ data, converter DLL or ISO are runtime inputs.
Ordinary tests do not depend on the large development evidence fixtures.

Numerical field comparisons, per-voice pre-mix energy and independent held-out
checks are in [channel 9 acoustic observations](ot715-channel9-acoustic-observations.md).
The [46-entry status table](ot715-ringtone-field-status.csv) separates functional,
native and acoustic coverage. Generating nonzero PCM proves the emulator path
renders a voice; it does not prove a separate hardware part was acoustically
isolated. Remaining physical phase/tail/capture-response uncertainty is retained.

The [final full-regression record](ot715-ringtone-field-evidence.md#final-continuation-regression-8-october-2026)
documents 8,348 unique passing cases and 29 explicit skips after exact-case
reruns, including the protected C/Drum paths and other emulated devices. It
retains the five initial failures and their resolutions separately from acoustic
comparisons.
