# Play an external MIDI with OT756 voices

Use `--headless --play-midi FILE` to **play and capture** an external MIDI:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --headless --play-midi C:\music\example.mid --output artifacts\custom-midi-1
```

The same option is available in the packaged launcher. It validates the
supported external OT756 firmware, then renders the supplied score with the
OT756 sound engine and uses the emulator's host audio output. **It does not
construct or run a guest CPU, access phone storage, or prove a native menu/player
route.** The firmware argument establishes model ownership; it supplies no notes
to this mode.

The default is audible playback **and** `audio.wav`. The command waits for the
owned playback to finish, then closes the audio device and capture. Add `--mute`
for capture only:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --headless --play-midi C:\music\example.MIDI --mute --output artifacts\custom-midi-2
```

`--volume 0.5` selects gain from zero to one; the default is 0.25. Muting
suppresses the device, while retaining the WAV at the selected gain.
Volume zero retains a complete silent capture. Output is mono signed 16-bit
PCM at 22,050 Hz. `run-manifest.json` records the source hash, renderer,
fallback reason, sample counts, capture hash, playback/cleanup results and
explicit host-only scope. Backend or rendering failures remain visible and
return a nonzero status.

Choose a **new output directory** for each run. Existing files are never
replaced, and firmware/MIDI aliases are rejected. The MIDI must be an existing
regular file of at most one MiB, have a case-insensitive `.mid` or `.midi`
extension, and contain a complete Standard MIDI header. Input and rendering
validation finish before output or an audio device is created. Guest/SIM,
storage, configuration, run-budget and serial options cannot be combined with
this explicit host-media mode.

## Engine and limits

Short scores use the same decoder, approximate voices and renderer as live
[OT756 sound](sound.md). Longer valid scores, or exact renderer-work refusals,
can use the [bounded offline parser/window renderer](ringtone-anthology.md).
Its maximums are 64 synchronous tracks, 262,144 events, 32,768 notes and ten
minutes. Standard MIDI format 0/1 with a positive TPQ division is supported;
unsupported syntax/timing rejects rather than being guessed. Custom files
receive **none of the three factory-file repairs** used by the anthology.

Offline windows preserve note phase, pitch, timing and envelope age. The
50-million-work cap per window remains unchanged. Long playback uses paced
five-second host submissions and drains them before exit; it does not enqueue
the whole score and immediately close the device. These are host presentation
policies. Live phone codec limits, native completion events, save profiles and
clock defaults are unchanged. Approximate timbres are not a physical handset
audio equivalence claim.

## Validation

Focused135 passes **78/78**, with no failures, errors or skips. The later
capacity-classification change passes **42/42** affected host-media cases in
135r2. **All 80 distinct selected checks have passing latest outcomes**:
42 host-media tests plus retained CLI-default and audio-path contracts. Checks
cover routing with options before/after firmware, extension/header/bounds,
input/output protection, rejected guest options, visible failures, mute/zero
gain captures, actual long-score rendering, paced stream draining and audio
cleanup. The tests run in an isolated `51add82` checkout with only the owned
feature overlaid and the matching clean native helper.

A separate public-launcher run played a synthetic three-note, 0.3-second score
through actual `pygame.mixer`/WASAPI. It recorded one playback, waited for the
owned channel to finish and closed cleanly, with no backend errors. The full
capture contains **6,615 samples**; its WAV SHA-256 is
`f345bac7ef5f8207d02c80d92d06404fdb96c1cf480d6b8632b512e99762bf87`.
Reports are ignored under `artifacts/shared/ot756-host-midi-20261026/`.
This validates host playback/capture, not guest boot or native file/player
execution. Full regression remains deferred.

The updated wheel, debug and release packages build successfully from the
isolated source plus these tested feature files. Both Windows builds pass
their normal CPU/VOX self-tests, original reset-to-kernel smoke and an actual
frozen `--headless --play-midi` run. Each custom run plays the three-note test
through `pygame.mixer`, closes cleanly and writes all 6,615 WAV samples.
Build and smoke reports are under
`artifacts/shared/ot756-ordered-item5-packages-20261026-custom/`.
The executable source remains unchanged during those builds. This final
evidence paragraph postdates the packaged documentation; it changes no code.
The clock-default work was explicitly skipped at the user's request.
