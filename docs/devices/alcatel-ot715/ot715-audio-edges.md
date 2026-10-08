# Ringtone start/end transients

Evidence uses the external KK188451 image, SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`,
starting from source `3849d17`. A reproducible representative for the reported
Firm problem is the catalogue's `Film.IAL`, source `90A3A316`, address
`03AFBC5A`, 171 bytes; no file named Firm was found.
This is the native ARM tone interpreter, not the polyphonic DSP/SEQ path.

The subsequent [sample-level transition correction](ot715-sample-transitions.md)
replaces the coarse live SDL fades described below. The later
[IAL tuning and pulse model](ot715-ial-tone.md) also corrects the octave and
replaces this triangle baseline. Frequencies and PCM measurements below apply
to the recorded earlier renderer, not the current sound model.

## Confirmed cause

The approximate register-driven triangle had no edge envelope. Each note
started at phase zero but stopped at its full instantaneous amplitude; the next
rest or note started at zero. Those steps add broadband transients that are
absent from the intended oscillator's steady partials. No sample-rate mismatch,
integer wrap, clipping or anomalously high terminal native note was found for
Film. There are two independent host presentation faults: discontinuous
generated clip endpoints and premature cancellation of live mixer clips.

Original `03C25F9E` executed the conversion of all 100 stored events: 63 notes
and 37 rests. The resulting fundamentals span 207.059–493.022 Hz. The final
encoded B3 becomes 246.212 Hz, with the substitute's last retained harmonic
below 4 kHz. One rendered pass contains 315,466 frames at 22,050 Hz. Before the
fix, every note had a nonzero final sample: median absolute step 16,504 and
maximum 26,192 before host gain; the terminal sample was 18,256. Peak 26,214
fits signed16 without clipping.

A separate original-keypad trial loaded the current-layout Sounds checkpoint,
then **Up ×5** from index25/Escape to index20/Film. Both original passes produced
126 notes, 81 rest writes, one disable and one natural completion. At host gain
0.25, all 126 note endpoints were nonzero, median 4,126 and maximum 6,548.
The final B3 starts at phase65592 and disables at66072, exactly its 480-phase
native interval. No spurious high note or enabled oscillator remained.
That instrumented headless trial's 264.103 host seconds are not a speed
benchmark or proof of SDL playback timing. It loaded the old renderer before
the source files changed; the report retains those loaded source hashes.

A separate **realtime WASAPI** trial, from the same checkpoint and physical
selection route, found five native note-to-rest transitions stopping busy
276.916 ms clips after 196.158–214.781 ms. Physical C stopped another after
235.545 ms. Those cuts precede the corrected clip's last 3 ms, so a PCM endpoint
fade alone cannot reach them. The submission WAV contains complete clips and
cannot prove what SDL actually played. Channel busy/stop observations and
independent SDL postmix captures establish this second fault.

## Correction and evidence boundary

The opt-in shared `fade_pcm_edges` codec applies a 3 ms raised-cosine window
inside the existing sample extent. This is host de-clicking, using the existing
host tone helper's short-fade convention, **not a recovered electrical envelope
or a new hardware delay**. The native note intervals, pitches, register writes,
countdowns, resource bytes and completion/cancellation remain unchanged.
Only the short edges change; there is no gain normalization or appended tail.

`IALTone` applies the window to its approximate oscillator output. Restored
notes use their original absolute sample offset and endpoint, rounding those
endpoints once instead of independently rounding the remaining duration.
The result is the exact suffix of the complete note, including its existing
attack/release window; loading does not restart the oscillator or its attack.
No new saved hardware fields or archive-layout change is necessary.

The same `IALTone._emit` and `MelodyStream._render` boundaries apply to **every
supported IAL and SEQ preview**, including rest transitions and resumed notes;
there is no title/resource allowlist for this correction. Existing native
eligibility and unsupported format/instrument guards remain intact.

Independent measurements of the actual corrected renderer remove all 63
single-pass hard endpoint jumps, retain the frame count and byte-identical
note interiors, and reduce the final boundary's power above 4 kHz by 56.36 dB
in the recorded analysis window. All 198 tested suffix cases across 22 original
register/extent combinations are byte-identical to the corresponding full-note
suffix. These are generated-signal measurements, not a real-handset timbre
comparison or a subjective headphones test.

The separate SEQ audit rendered all 24 assets at one and two repetitions.
Gameover, Alert, Space and Vivaldi also had nonzero clip endpoints because the
native score extent cut their substitute release. `MelodyStream` now applies
the same host window before selecting any restored suffix. It preserves score
length, interior PCM, DSP transport and B7/STOP/RELEASE eligibility. The startup
`SoundEndpoint` and its empirical renderer remain unchanged. Five selected
native-arithmetic/scalar SEQ renders were byte-identical, excluding oscillator
recurrence drift as the explanation for these edges.

Bass has 39/79 saturated samples under the existing one/two-pass substitute
policy. That separate approximate-instrument/gain issue does not justify
normalizing all ringtones. Original instrument algorithms, analogue filtering,
speaker response and physical gain remain unknown. A recreated host channel
can also start partway through a saved waveform; exact suffix preservation
alone is not a fade for that new playback boundary.

## Live mixer transitions

The generic sink now has opt-in `firmware_pcm_clip(transition_ms=...)`. It
retains the outgoing channel's chosen policy through replacement, cancellation
and retirement of a completed draining sound, and fades newly opened playback.
Other callers default to zero and keep their existing stop/play behaviour.
IAL and SEQ select a **24 ms host transition** and OT requests a **256-frame
mixer buffer**. These are host presentation settings, not hardware envelope
parameters, new guest delays or an ARM/DSP clock inference. Captured PCM still
contains the exact restored suffix and original sample extent.

This choice follows measured mixer behaviour. Installed pygame-ce 2.5.8 uses
SDL_mixer 2.8.2; its fades change gain once per callback. At 22,050 Hz, a
512-frame callback spans 23.22 ms. Eight 3 ms fadeout trials all stopped with no
intermediate gain level. pygame clamps requested buffers below 256 to 256;
requesting 64 would not produce the claimed shorter callback. With 256 frames
and 24 ms fadeout, all eight trials contained two or three attenuated blocks;
actual completion took 25.6–42.5 ms. Fade-in trials also contained rising gain
steps. Callback scheduling is coarse: this is not a sample-perfect 24 ms ramp.
The original startup renderer and its PCM remain unchanged. The corresponding
primary implementation references are [SDL_mixer's callback/fade handling](https://github.com/libsdl-org/SDL_mixer/blob/release-2.8.2/src/mixer.c)
and [pygame-ce's buffer-size clamp](https://github.com/pygame-community/pygame-ce/blob/2.5.8/src_c/mixer.c).

Retiring handles remain owned until their fade ends; save states omit host
handles/policies and reconstruct them from the device adapter. Recycling an
SDL channel index must not let an old handle stop a newer Sound. An already
zero-volume owner stops immediately because SDL cannot schedule its fadeout.
Rapid requests that fill the finite mixer slots retire the oldest owned tail
and log `transition_capacity_cut`; they do not silently lose the newest sound.
Close/reset stops all still-owned sounds immediately. A mixer already opened
elsewhere is reused without reinitialisation, so its unknown callback size may
make ramps coarser. Explicit host sample-rate or buffer-size overrides can also
change this granularity; the measured result uses 22,050 Hz and 256 frames.
No host output event supplies a guest completion.

## Follow-up: cumulative volume loss

The fade implementation in `1a647ce` exposed a separate mixer-slot gain bug.
The earlier short live trial checked cuts and submitted PCM, not steady output
gain across repeated slot reuse. Unchanged submission WAVs cannot rule out this
host-output fault.

Film's original header is volume 7/style 0; all 100 decoded events have zero
volume changes. The preserved native two-pass traces show a single original
mode 25/volume 7 gain-table application (value 63), constant host submission
level 1, and no progressive PCM attenuation. Both 63-note passes are byte-
identical in their interiors: peak 6,554 and interior RMS 3,881.35 at host gain
0.25, including the final note.

Installed SDL/pygame reproduces the actual leak independently: a free slot
seeded with gain 0.25 reports gain 1 immediately after `Sound.play(fade_ms=24)`,
but returns to 0.25 after the attack. SDL captures the slot's old gain as the
fade target before pygame resets the slot. EOF during a partial fade can leave
an attenuated gain behind; later fades repeatedly inherit it. Real WASAPI
trials with identical PCM reached permanent silence, although no firmware
volume command or PCM sample changed.

`HostAudio._start_sound` now initializes the selected free slot to gain 1
**before** `Channel.play(..., fade_ms=...)` captures its target. Caller/host
master gain remains in the submitted PCM. This applies to every opt-in faded
clip, including both supported OT ringtone formats and restored suffixes;
default non-faded callers keep their original API and behaviour.

An externally initialized mixer needs automatic allocation because pygame's
`find_channel` can select idle reserved slots. The sink silently primes only
its newly created, unshared Sound through `Sound.play()` (which respects those
reservations), initializes the returned slot and restarts it with the fade,
then restores that Sound's gain. A failed restart stops the still-owned muted
primer before unmuting it. Reservations and other owners' gains are never
reset. No new emulated state, hardware response, guest deadline, saved field or
file-format interpretation changes.

The final-source live WASAPI trial used the post-initialization Sounds
checkpoint, physical **Up ×5 → Film**, 56,000 realtime phases, then physical
**C**. It submitted 207 clips (126 notes/81 rests) across roughly 30 seconds of
playback, without traps or audio errors. All 126 notes reached full SDL gain;
all 1,682 observations after the attack were 128/128. First and last ten notes
both peaked at 786 in actual mixed output, with mean steady RMS 465.85/467.29
(different musical notes). The host run took 33.784 seconds; guest ticks were
11,760→68,879. This demonstrates sustained native preview, not fresh boot.
The matching final-source foreign-mixer synthetic trial also retained steady
output through repeated partial attacks and retirements; the old implementation
reached zero with the identical input PCM.

Private gain reproduction, postmix callbacks, measurements and native input
timeline are under
`artifacts/devices/alcatel-ot715/ringtone-volume-decay-20261006/host/`.
Regression tests observe real SDL gain after the attack, reserved-slot ownership,
PCM master gain, partial natural completion and cancellation. Replacing just
the helper with the obsolete playback order fails all eight selected regression
cases, including real owned/foreign mixer checks.

Final-source validation for this follow-up passed **217 tests, zero skips** in
one run, with both external firmware variables set. The selection covers
shared/default PCM and audio policy, real SDL transitions, LG native audio,
OT output/reset and native host cancellation. This is not a full repository
run; game and language/NOR persistence workflows were not rerun because guest
code and state are unchanged. Debug and Release staged/installed runtime
self-tests passed after rebuilding through `scripts/build.ps1`.
Both installed packages passed fresh-reset OT startup checks: unchanged
67,294-frame PCM, eight original transfers and native STOP/RELEASE/cleanup.
Both devices passed bounded installed GUI smokes. Compiled source/support
identity and seven named firmware/storage/save files are checked separately
under `artifacts/shared/ringtone-volume-decay-20261006/`. Protected user files
are hashed and remain unchanged.

## Earlier endpoint/transition validation and private evidence

Focused regression tests cover silence at clip joins, unchanged duration and
steady waveform/pitch, short/empty intervals, signed sample bounds, restored
phase and fractional endpoint accounting. Actual-resource endpoint tests cover
Gameover/Alert/Space/Circus/Bass/Zouk and a restored Space suffix while retaining native guest
state, transport and deadlines.

The full headless native after-trial reproduced all 207 register values,
durations and guest timestamps exactly, including both passes and natural
disable/completion. All 664,108 submitted frames retained their extent and
interior samples; all corrected clip endpoints were zero. Active-note
save/load retained the exact 6,093-frame suffix of a 6,106-frame note. All ten
protected-NOR checks passed. This full comparison precedes the additional
host-transition change; live mixer validation is recorded separately.

On final host code, the bounded realtime **Up ×5 → Film → C** trial completed
without traps or host errors. All eleven submitted clips retained exactly the
same PCM digests, frame counts, control values and native note/rest intervals
as the prior live trial. Six busy hard cuts before became zero direct stops
after; four busy outgoing sounds received `fadeout(24)`. Other clips had
already finished. C completed cleanly, although its outgoing clip happened to
have finished already in this after-trial. Fake/actual SDL component checks
exercise cancellation while a clip remains busy. The respective 5.809/6.934
host seconds are single instrumented trials, not a performance comparison.

Final validation used both external firmware environment variables. One
selected run passed **629 tests, zero skips**, covering shared PCM/codecs,
transitions, LG native audio, IAL, SEQ, startup endpoint/mailbox, cancellation,
OT host output and the complete save-state test file. This is an affected
selection, not a full repository run. Separate earlier 61-test transition and
86-test MelodyStream runs also passed; their counts are not added to the final
run. Native game and language/NOR persistence workflows were not rerun for this
host-audio correction.

Debug and Release were built and installed through `scripts/build.ps1`, with
staged and installed runtime self-tests passing. Fresh-reset installed OT runs
in both modes reproduced the eight original startup transfers, one sound
acknowledgement and native STOP/RELEASE/cleanup. The 67,294-frame WAV retained
SHA256 `a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`.
Both devices' installed UIs passed bounded dummy-display smokes. Static
package/source verification and seven named firmware/storage/state checks
are recorded under `artifacts/shared/ringtone-transients-20261006/`.

Private scripts, original-code conversion records, before/after WAVs, spectral
measurements and native timelines are ignored under
`artifacts/devices/alcatel-ot715/ringtone-transients-20261006/` (`analysis/`,
`seq-review/` and `native/`). Firmware and audio captures are not committed.
