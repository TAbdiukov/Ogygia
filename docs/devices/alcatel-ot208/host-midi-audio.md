# Native MIDI requests and host audio

## Play a local MIDI file

```powershell
python -m ot208 C:\firmware\OT208_ALNL1_Unlocked --headless --play-midi C:\music\track.mid --output C:\captures\track
```

The standalone command uses the same approximate voices as the OT-208 host
audio bridge. It plays the file through the host audio device and writes
`audio.wav` and `run-manifest.json` into a new output directory. Use `--mute`
for capture without an audio device, or set `--volume` from 0 through 1.
The unlocked firmware is validated from its external path. This mode runs
without booting the phone or opening its storage.

The command accepts complete Standard MIDI format 0 or 1 with ticks per
quarter note. The shared offline renderer handles scores over 60 seconds
within its one MiB, 64-track and ten-minute limits. A three-second external
score drained through SDL's dummy audio backend and a 61-second external
score produced 1,345,050 samples in capture-only mode. Both runs used the
original external unlocked package for model validation.

## Incoming ringtone preview and Back

**CONFIRMED.** In the unlocked no-SIM UI, **Profielen → Normaal → Opties →
Bewerken → Beltonen → Inkomende oproep** shows firmware catalog names.
Pausing on **Feeling_On.mid** makes the original timer send MED `1572`.
It stops the preceding Wood player and starts resource `9A` through the
original FIR/AM programming, the continuously observed MCU1 commit at
`0818810A`, and the existing bounded start reply. The live MED packet and
parser identify the 934-byte score at `0828AFE4`. The retained Wood
MediaParameters still describe Wood and cannot identify the catalog score.

The host captured 90,205 samples and 47 notes for the 4.091-second
approximation. Pressing Up during the preview retired its playing SDL
channel and submitted the native 100 ms Wood keytone. A separate run
pressed Back during the same preview and rendered the ringtone categories
with both host clips retired. MED `1574` at frame `27FF4` stopped that
keytone through the original byte store and service. The following
queued H16 zero at `080D8EAA` establishes only the low five analog control
bits. Select `--set voice_audio_off_policy=virtual-preview-end-idle` with
`audio_cycle_policy=virtual-request-cycles` for one verified preview
cleanup. That explicitly virtual full-word zero permits the original AFE
clear and screen transition. Physical upper bits remain **UNKNOWN**.

**Open.** Up highlights **Feeling_Off.mid** and the next timer dispatches
its original `1572` with parser `0828AC8E/0355`. The native programming
entry at `080D97C4` sees an already cleared AFE operation and a fresh play
without an intervening old-player stop. The current programming owner
diagnoses this distinct restart. Reopening the list after Back reaches
the same programming boundary with the newly registered Wood handle
at `127D8`. A second ringtone start after this cleanup is unverified.

The bridge retires the current host clip before rendering a replacement.
It keeps only its most recent rendered score and reuses it only when the
full payload matches. In a deferred-presentation benchmark of 100 requests
for the same native score, the median of three runs was 1.984 seconds
with a cold render each time and 0.022 seconds with 99 cache hits. Every
request retained PCM SHA-256
`28f5bf7401d358fd613323b9d37941effc6a5e19b509a9f7f4d6ebe9aa281853`.
The benchmark measured rendering and metadata without an audio device.

The genuine replay regression uses `OT208_RINGTONE_PREVIEW_STATE` with the
external `native-nosim-ringtone-close-seed-20261125/1-idle.ppst` and its
sibling diagnostic, SHA-256
`18ce00aea9128e81322a978f3edab89b1a251d727924de1733cb4bf827c6d38e`.
Its Back case verifies virtual cleanup, native pixels, a fresh save-state
round trip and no playback on restore.

## Bridge architecture

The unlocked model has a read-only host MIDI bridge. The bridge copies the
actual source bytes only after a continuously observed native MCU1 commit,
then decodes and renders them outside CPU callbacks. The normal shared phone
window attaches the shared `HostAudio` sink. A native playing-stop commit
cancels presentation. Pause, close and rebind discard stale pending sound;
loading a state does not replay an old request or reconstruct its age.

Normal shared-window launches accept `--mute` and `--volume 0.0..1.0`.
These affect the host sink only. Volume/mute survive window rebinding and do
not change a guest word, native wait, device clock or input policy.

This is approximate host audio, separate from the virtual DSP service inputs.
MIDI pitch, timing, velocity, program and volume come from the actual score.
Generic additive voices produce signed16 mono host PCM. Physical OT-208 DSP
instruments, sample computation, acoustic output and timing remain unknown.
Mixer acceptance, mute or failure never supplies a guest word, IRQ, callback,
completion, clock advance or success return.

## Verified payload and source guard

The exact external unlocked image identifies Wood_mid at `082929AC`, length
`84` hexadecimal/132 bytes. Its complete Standard MIDI format1 container has
three tracks,120 ticks per quarter note and tempo600000 microseconds. Two
notes on channels0/1 have pitch81, program115 and velocities127/126. Both
start at35ms and have65ms gates; the score ends at100ms. Source SHA-256:

`0590464b46646d252718cb74b13b53ec779d7f5cd9b9212af2f5c7a1c3ee6d86`.

The first live bridge joins the actual third-keytone pre/store/commit records
at `08188108/0818810A`, continuous ordinal55699, the real MED frame and
task, playing handle and source parser. `MediaParameters` at127D8 and parser
fields at1C9EC must agree on address, byte extent and native MIDI format11.
Live flags remain240001. The read-only archive audition also accepts the
actually observed post-return flags240000; it creates no live event credit.
Native request/setup/caller code is checked against the external image.

The parser accepts complete bounded standard MIDI0/1 and RIFF/WAVE PCM
containers. The native bridge currently admits the evidenced MIDI memory
route only. WAVE's pure decoder is tested, but no native OT-208 WAVE arrival
is claimed. Incomplete, unknown or compressed payloads produce a host
diagnostic, with no guessed samples. No keyclick fallback is enabled.

`audio_renderer.py` reuses the format-only OT-756 decoder and generic voices,
not its firmware ABI, external bus allocation, status or completion policy.
The bridge does not read presumed DSP PCM buffers: the observed WT ring
contains native synthesizer service state, not verified acoustic samples.

## Deferred presentation and shared window

Native observers copy at most one MiB of source/proof data and enqueue a
presentation action. They do not render, open a mixer, write a WAV file or
wait for host playback. `service_host` runs at ordinary run/presentation
boundaries and performs those operations. A replacement or native stop
before service prevents an obsolete queued clip from starting.

Host resources live outside the serialized guest graph. Attaching a window
or rebinding a restored machine establishes a presentation baseline from its
current accepted-store counter; it supplies no new guest history. The complete
native request/input histories remain owned by the existing device components.
Volume and mute affect presentation only. Output errors become bounded host
notices; a native error notice retains priority.

Capture sessions use a unique directory below the external OT-208 runtime
`audio` directory, or an explicitly configured host output directory. No
firmware, supplied reference C, native memory, rendered clip or capture is
embedded into the repository.

## Executed vertical slice

The real source renders2205 signed16 mono frames at22050Hz:4410 bytes and
100ms. The recorded renderer PCM SHA-256 is
`e0c0660efb87b28fd827f67266f95adc2488dea54cb0e000e22d46ab3541f668`.
This hash describes the host approximation, not recovered DSP PCM.

External `runs/native-midi-audition-20261103-224154` exports the retained
native source from the genuine stable Home archive to `audio.wav` and
`audio-evidence.json`, without executing the guest. A separate
`runs/native-midi-playback-20261103-224822` sends the same clip through SDL
host playback and waits for its bounded host channel to finish. The source
request is explicitly an archival audition in both runs; neither is a new
phone key event or firmware completion.

The normal-machine regression starts at the genuine pre-idle third-tone
archive, prospectively selects its already approved finite input owner,
and executes the original native MCU1 store/commit. Only after the normal
run boundary does shared `HostAudio` receive the PCM. The start2 reply is
still unspent in that test, and authored MCU1 is retained.

Validation:16 pure renderer cases pass, including the external score and
actual WAVE sample preservation. Sixteen bridge cases pass, including
deferred rendering, native source refusals, backend-failure isolation,
explicit archive WAV export and the normal native request-to-host path.
The normal shared-window test uses SDL's headless test backend, plays a fresh
native clip, then verifies pause cancellation and complete-state rebind
without replay. The full bridge group passes16 cases with no skips.
The joint renderer/shared-window/genuine-Home-preview group passes74 cases
with no skips. These results do not establish additional native audio formats
or generic DSP hardware behavior.

An explicit archive audition can be reproduced without running the guest:

```powershell
.\.venv\Scripts\python.exe -m ot208.native_audio_bridge --firmware C:\firmware\OT208_ALNL1_Unlocked --state C:\captures\home-stable.ppst --output C:\captures\new-audio-audition --playback
```

Omit `--playback` for WAV capture without opening an audio device. The output
directory must be new. Desktop/cursor/focus/OS-key automation remains disabled.
The user lifted the commit hold on2026-11-04.

## Distinct native shutdown score — 2026-11-04

The explicit Feeling_Off start policy reaches an actual new MCU1 request and
commit for catalog resource99. Its source is the verified live caller frame,
catalog row and parser extent at0828AC8E/0355, rather than the retained Wood
MediaParameters at127D8. The bridge checks the separate request tag, native
pre/store/commit, caller/code, catalog and exact external payload hash. A
missing or changed shutdown tag cannot fall back to the old Wood source.

The genuine request archive is
`native-shutdown-feeling-off-request-20261104-014700/pre-boundary.ppst`, before
the first actual Sleep2 call. A normal continuation from the prospectively
selected pre-idle archive observes the fresh commit; the bridge copies its
853-byte SMF during that observer and renders after CPU execution returns.
The score produces39 notes,90,205 mono16-bit frames at22,050Hz, about4.09s.
These are host additive-voice approximations, not physical DSP samples.

Sixteen additional checks cover the real score, source/refusal cases, live
original-CPU commit, CPU-versus-host service boundary and shared-window
playback/rebind. The headless SDL backend accepts exactly one new39-note clip;
complete save/load/rebind presents no old audio again and preserves the guest
fingerprint. This is native request/host playback coverage, not acoustic
acceptance of the shutdown score on a physical output device. The guest's
post-wait start2 remains unused throughout these checks.

The joint new/legacy bridge/renderer run initially passes44 with three optional
fixture skips; those three existing Home/third-tone cases then pass with their
external fixtures configured. The added shutdown shared-window case passes
separately. Skips are not counted as passes. The actual wait's next essential
blocker is a separate native analog FF store; host sound supplies no readback,
timer, DSP result, native callback or power-off completion.
