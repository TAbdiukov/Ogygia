# Sample-level ringtone transitions

This follow-up investigates the remaining start/stop noise after `4bda98c`.
The external KK188451 image remains SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The measurements below use the earlier triangle/tuning baseline. The later
[IAL octave correction and pulse model](ot715-ial-tone.md) supersedes its pitch
and steady-waveform observations; the sample-level host transition policy remains.

## Confirmed path and fault

The reported Firm is reproduced with catalogue entry `Film.IAL`, source
`90A3A316`, address `03AFBC5A`. Mozart is `Mozart.IAL`, source `90A3A318`.
Both execute the original ARM IAL interpreter and write the tone register;
neither uses the SEQ/DSP preview path. Their original volume/style are 7/0,
and neither contains a volume-change event. Full native-converted scores have
63/60 notes respectively; the recorded generated clip endpoints were already zero,
with no clipping. Mozart's fundamental reaches about 1,569 Hz, so its steady
approximate triangle can legitimately sound brighter than Film.

The remaining fault at that checkpoint was the host's SDL channel fade. The measured SDL_mixer changed
gain once per callback: a 256-frame block at 22,050 Hz spans 11.61 ms. A nominal
24 ms fade therefore creates abrupt amplitude steps inside an otherwise smooth
note. The preceding volume fix prevented cumulative attenuation but could not
make these staircases smooth. Submitted WAV files omit the live channel gain
and cannot demonstrate this fault or its correction.

Actual native WASAPI postmix before the correction contains 197 isolated gain
joins (128 attacks/69 releases) across the two selections. Film's extra gain-step
contribution peaks at 480 signed16 units; Mozart's at 624 (actual adjacent jump
642), at host level 0.03. Film's worst release adds about 40 dB of normalized
above-4-kHz power relative to the same note's steady window. Mozart already has
legitimate high partials; its total high-frequency power is not all noise.

Independent real SDL postmix tests with constant 12,000-unit input isolate the
envelope: the obsolete policy jumps by 6,000 units with 256-frame callbacks and
12,000 with 1,024 frames. The new policy limits both to 35 units per sample,
with unchanged steady peak and exact zero endpoints. Restoring only the old
policy fails both postmix regressions.

The corrected native two-entry trial retains all 131 submitted PCM clips
byte-for-byte, the original control sequence, frame counts and note durations.
Actual mixed output matches the continuous sample ramp exactly for 357,376
isolated samples, including 206 attack windows and 89 release windows. Across
1,317 eligible callback joins, the added discontinuity is zero. Ambiguous
partial-EOF/overlapping callbacks are excluded from that comparison. Both
original selections and physical C cancel without errors, fallback or capacity
cuts. Realtime timestamps vary by up to 31 guest phases (about 18 ms); identical
absolute timings are not claimed. Loaded source and native-helper hashes stay
unchanged throughout capture.

## Implementation and boundaries

`phoneemu.audio.transitions` registers an opt-in per-channel SDL effect using
the generic native helper. `phoneemu_audio_ramp_effect` applies a cubic
smoothstep at each device sample. Release begins at the last applied gain,
including cancellation during attack, and remains zero once complete. The
coefficient is shared across interleaved channels. SDL's actual device format
is checked; only signed16 LE with 1–8 channels is admitted.

The callback performs bounded arithmetic without Python, allocation, mixer
locks or guest operations. A chunk-identity guard prevents stale callbacks
affecting recycled slots. Native context memory survives until SDL's done
callback or synchronized unregister confirms detachment. The main-thread
`HostAudio.service` reclaims silent owned tails; it does not determine when
the ramp reaches silence. OT's existing execution loop polls this service.
Default unfaded callers, reservations and other owners' sounds are preserved.

This replaces the live host transition for every opt-in clip, including IAL,
SEQ and restored suffixes. Original PCM bytes/frame extents, master gain,
pitch, oscillator phase, guest countdowns, IRQs and completion remain intact.
No waveform filtering or sound-command reinterpretation is introduced.
Transition managers and their initialization cache are omitted from save states
and rebuilt with the fresh host sink; no archive version change is needed.

The 24 ms window and smoothstep are explicit host presentation policy, not
recovered electrical envelopes. Without the optional Windows helper or an
admitted mixer format, the existing coarse fades remain available and emit
`sample_transitions_unavailable`; headless PCM capture still works. The adapter
uses the emulator's single submitting thread, not a transport framework or
global postmix callback. Original analogue filtering and instrument timbres
remain approximate.

The [SDL effect contract](https://wiki.libsdl.org/SDL2_mixer/Mix_RegisterEffect)
defines device-format buffers, automatic effect removal and callback locking.
The [SDL_mixer implementation](https://github.com/libsdl-org/SDL_mixer/blob/release-2.8.2/src/mixer.c)
establishes blockwise fades and the lock-free chunk lookup.

## Reproduction and private evidence

The native comparison starts from the existing post-initialization Sounds
checkpoint: physical **Up ×5 → Film**, 20,000 guest phases, **Down ×2 → Mozart**,
20,000 phases, then **C**. It uses elapsed/realtime mode, default board/factory
policy, WASAPI at 22,050 Hz/256 frames and diagnostic host volume 0.03. This is
a preview comparison, not a fresh-boot timing measurement.

Ignored evidence is under
`artifacts/devices/alcatel-ot715/ringtone-edge-followup-20261006/`:
`native/` contains before/after postmix WAVs, original submissions and timelines;
`synthesis/` contains native asset/conversion analysis, the explicitly labelled
envelope model and real SDL/mutation checks. Focused arithmetic and actual
postmix regressions are in `tests/test_audio_sample_ramps.py`.

## Validation scope

One final-source affected run passes **552 tests, zero skips** in 172.79 seconds
with both external firmware variables set. It covers shared PCM/policy,
transitions, actual SDL postmix, IAL and SEQ, LG native audio, the complete
save-state test file and generic native observer/callback/build checks. Separate
earlier 76/27-test runs and mutation trials are not added to that count. This is
not the full repository suite; native game and language/NOR milestone workflows
were not rerun for this host-only correction.

Debug and Release staged/installed runtime self-tests pass after rebuilding
through `scripts/build.ps1`. Both devices' installed UIs pass bounded smokes.
Fresh installed OT runs retain the original 67,294-frame startup PCM, eight
transfers and native STOP/RELEASE/cleanup. Final compiled-source/support and
protected-user-file audits are recorded separately under
`artifacts/shared/ringtone-edge-followup-20261006/`.
