# Audio output and firmware bridge

Audio is enabled by default at volume `0.25`. The host produces signed 16-bit mono PCM, captures it in `audio.wav`, and plays it through pygame/SDL when the graphical host is running. Playback returns immediately; output-device failure is recorded under the `audio` trace category and does not interrupt the guest. A Windows smoke test opened WASAPI and played a 45 ms click successfully.

## Controls

| Configuration | Default | Effect |
|---|---:|---|
| `audio.enabled` | `true` | Master output/capture enable |
| `audio.volume` | `0.25` | Master linear amplitude, from 0.0 to 1.0 |
| `audio.playback` | `true` | Open a host playback device; CLI headless mode disables this |
| `audio.keyclick_fallback` | `true` | Explicit host feedback while firmware key-tone formats/settings remain incompletely modeled |
| `audio.sample_rate` | `22050` | PCM capture/output rate |
| `audio.click_frequency` | `1000` | Fallback frequency in Hz |
| `audio.click_duration_ms` | `45` | Fallback duration, including short fades |
| `audio.smaf_scores` | `true` | Bounded native composer score device and approximate note synthesis |
| `audio.wav_dump` | `true` | Write emitted PCM chunks to the output directory |

For example, `--set audio.keyclick_fallback=false` selects firmware-originated sound only. `--set audio.enabled=false` mutes both paths. `--headless` retains WAV capture without opening a device. Key-up and OS repeat transitions produce no click; flip/hook accessory transitions also produce none. The generic click is explicitly tagged `host_keyclick` and is not presented as an authentic LG key tone.

`audio.wav` concatenates emitted PCM chunks in their observed order. Trace entries include source, channel, frame offset, rate, and length. It is a diagnostic asset capture, not a recording of emulator wall time: silence between events, overlap, and stop timing are not reconstructed into this file. Keep generated audio with runtime artifacts, outside redistributable packages.

## Confirmed firmware observations

The supplied reference C identifies `sub_5515C(channel, mask)` as a command barrier. A mask of 2 requests stop; it is not a request to synthesize a tone. `sub_4A688` is the original channel worker, and `sub_48B84`/`sub_48BD0` post start work. The separate native worker executes guest code and restores the complete interrupted CPU context.

The original firmware probe `artifacts/devices/lg-w5200/audio-request-probe/firmware-audio-requests.json` observed channel 4/resource 78 at quantum 261, a stop barrier, native worker execution at 262, then start at 263. The asset at runtime pointer `0x012C7730` was named `enter_sound`. Its 28-byte resource header and data length fields match `sub_209E98`; its data is a 1116-byte `MMMD` SMAF container. This pointer is evidence, not an embedded asset or a pointer used by the decoder. Runtime hooks receive the firmware-selected buffer and length.

`sub_209D70` receives the format, buffer, length, repeat count, and firmware channel volume. Read-only hooks at this boundary render a supported selected wave. These observation hooks do not change guest state. The separately configured unsupported-score startup policy below supplies an explicit failure through the original caller contract.

The observed asset contains one mono ATR track, one Awa wave with 997 Yamaha ADPCM bytes, and one simple play/NOP/end sequence. It decodes to 1994 samples at 8000 Hz. The complete 400-quanta firmware/key run captured 5496 resampled original-wave frames plus 992 host-click frames: 6488 frames total, with all GUI/key milestones passing and no audio errors. Evidence is in `artifacts/devices/lg-w5200/firmware-audio-startup/summary.json` and `audio.wav`.

## Sampled-wave scope

The decoder accepts a bounded single mono SMAF audio wave at 8000, 11025, 22050, or 44100 Hz. It validates chunk bounds and the single-wave sequence shape, then decodes the selected Yamaha ADPCM wave. The sampled-wave decoder rejects score tracks, stereo, multiple waves/tracks, unfamiliar sequences and formats, and samples longer than five seconds. The trailing SMAF CRC is retained but is not verified.

This sampled-wave path renders the selected original wave. Its SMAF event delays, gate durations, repeat scheduling, instrument synthesis, DSP timing and analogue output characteristics remain unsupported. The `repeat` argument and sequence timing are recorded rather than guessed. Linear resampling supplies the host output rate; it is not an analogue reconstruction model. Firmware channel volume scales the original wave before the configured master volume.

`HostAudio.firmware_pcm` and `firmware_tone` are explicit sinks for future evidence-backed decoders. Unknown assets stay diagnostic; the host click remains a separately configurable fallback. The tested digit press/release reached the original GUI key route `sub_1BFCA4`, but generated no additional calls to the instrumented start/barrier boundaries in that run. This does not establish that every handset key-tone path is decoded.

The container layout and predictor arithmetic were checked against primary FFmpeg sources: [SMAF demuxer](https://github.com/FFmpeg/FFmpeg/blob/master/libavformat/mmf.c), [ADPCM decoder](https://github.com/FFmpeg/FFmpeg/blob/master/libavcodec/adpcm.c), and [ADPCM tables](https://github.com/FFmpeg/FFmpeg/blob/master/libavcodec/adpcm_data.c). Playback behavior follows the [pygame-ce mixer documentation](https://pyga.me/docs/ref/mixer.html).

## Melody composer scores

Composer Listen and note preview additionally use a bounded HPS score device.
Original firmware parsing, conversion, sequence state, repeats and completion
cleanup remain active. The host renders the decoded pitch/gate/rest/volume
sequence with approximate harmonic voices; Yamaha FM instrument timbres remain
unimplemented. See [composer audio](composer-audio.md) for track-pointer evidence,
transaction guards, limits and reproduction. This path does not use the host
key-click fallback or the unsupported confirmation-score failure policy.

## Integration and validation

`phoneemu.audio.HostAudio(config, trace, output)` owns host PCM output, capture,
resampling and fallback clicks. It has no CPU, MMIO or handset dependency and
never attaches firmware hooks. Other models can submit decoded PCM or tones
through the `PCMOutput` protocol, use the bounded codecs in
`phoneemu.audio.codecs` / `phoneemu.audio.smaf_score`, and supply their own sound
device. Output success or failure describes the host sink only; it must not be
used as a guest chip-ready bit or firmware return value.

The W5200 model explicitly selects `w5200.sound.W5200Audio`. It attaches a
`W5200SoundAdapter(machine, sink)` after memory mapping and `code_base` exist.
That adapter owns the native command observers, `AudioStartPolicy` and
`NativeScoreDevice`; the original native audio worker remains part of the
W5200 runtime. W5200 accessory-key filtering also remains in this model layer.
`w5200.audio.HostAudio` and `w5200.smaf_score` remain compatibility imports.

Forward accepted input transitions to `key(code, action)`, include `snapshot()`
in diagnostics, and call `close()` before closing the trace. The W5200 facade
closes its adapter before its host sink. The mixer is opened lazily; an existing
UI mixer is reused and only a mixer opened by the sink is closed by it.

This split does not claim a complete Yamaha sound-chip implementation or a
confirmed exact chip model. The indexed sound ports at `0x20000000/1` retain
their prior register-shadow behavior; Composer's bounded firmware-facing
synthesizer contract remains in the W5200 adapter. The unrelated indexed
peripheral at `0x8028000x` is not treated as a sound chip.

`tests/test_audio_architecture.py` verifies standalone PCM/score output while
actively rejecting imports of both `w5200` and `unicorn`, explicit adapter
injection and cleanup, model-specific accessory filtering and compatibility
imports. Existing signal, native policy and real firmware tests still apply.

At the sampled-wave implementation checkpoint, `tests/test_audio.py` had 30 local checks plus an external-firmware regression. The latter passed against the supplied image with `audio.keyclick_fallback=false`, proving that original asset selection alone produces PCM. Local checks cover signal frequency/duration/volume, dual-tone clipping, WAV contents, repeat suppression, master mute, PCM resampling, Yamaha predictor vectors, malformed/unsupported SMAF, actual SDL dummy-device playback, stereo UI mixer reuse, and graceful device failure. `artifacts/devices/lg-w5200/audio-device-smoke/report.json` records successful playback through the actual Windows WASAPI device.


## Repeated startup sound during SIM removal

A later original-firmware probe disproved the initial active-channel diagnosis. The captured channel-four descriptor had active mask zero and request `0x0003`: a start remained pending when the next stop was posted. Its state was 1, format 2, and native callback was `sub_4FEB0`. The original worker processes the start bit before its stop bit.

`NativeAudioWorker` now admits that exact descriptor for combined start/stop, and the corresponding active stop, while retaining the narrower existing inactive-stop path. All other new descriptor combinations remain rejected. It executes the original worker, verifies the requested stop bit and stopped-channel state, and restores the complete interrupted CPU context. It never clears those bits itself.

The exact insertion/removal reproduction now completes: insertion returns at quantum 403, removal at 409, and a further 120 quanta run to 529 without a trap. Native removal messages `0x1208 -> 0x1402 -> 0x3405` reach GUI task 64. Evidence: `artifacts/devices/lg-w5200/sim-audio-stop/runtime/presence-probe.json` and `snapshot.json`. No additional DSP/MMIO completion behavior was required.

## Unsupported confirmation-score startup

Changing language exposed a native score initialization path that reads absent track pointers. The emulator now has a separate `mmio.unsupported_smaf_failure` policy, enabled by default: only a validated original task8/channel4 start of recognized checksum-valid MTR score data returns failure (-1). Its original caller performs reset, mute, amplifier-off and cleanup. The source, callsite, descriptor and bounded-container gates are documented in [language-settings.md](language-settings.md). This leaves the original ATR wave path and key-click fallback intact. Synthesized confirmation tones remain unavailable; no arbitrary low-memory read or successful audio acknowledgement is supplied. Host mute/output errors never determine this guest response. Policy decisions appear in `audio.start_policy` and the audio trace.
