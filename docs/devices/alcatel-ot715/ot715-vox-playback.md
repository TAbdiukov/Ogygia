# Native VOX and Games playback

This implementation follows the [Games audio investigation](ot715-game-audio-investigation.md).
That investigation records the earlier unsupported boundary. The supported
external KK188451 image remains SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Firmware and its sound payloads are supplied at runtime and never bundled.

## Codec and resource admission

**VERIFIED OBSERVATION:** the original Alcatel PC Suite converter identifies
these VOX records as GSM-HR. The independent decoder reproduces its full16
preview PCM, using the original importance order, little-endian least-significant
bit packing, 8,000Hz output and 160 samples per frame. All thirty original
resources, 3,007 frames, match the original preview sample for sample. This
includes eighteen Games resources and twelve A3 recorded sounds. See the
[codec evidence](ot715-vox-codec.md) and [resource guards](ot715-vox-resources.md).

**UNRESOLVED:** this comparison does not identify the original DSP ISA,
amplifier response, physical gain/filter calibration or its exact sample clock.
The decoder implements the established media boundary. It does not execute
the original PC Suite binary or supplied firmware/reference C.

The immutable resource plan validates the complete image and original bank,
directory, descriptor, header, frame count and good-speech flags. Other codecs,
DTX/SID policy, modified sources and unknown caller contexts remain strict
boundaries. There is no generic beep, SEQ reinterpretation or instrument fallback.

## Native ownership and output

**VERIFIED OBSERVATION:** the original ARM stream1 producer allocates and
fills its 504-byte encoded ring from the original file reader. Its eighteen-byte
records retain fourteen encoded bytes and the original trailer; only the native
transport command changes from0990 to093C. The endpoint checks original
instructions, ring ownership, publication addresses, source prefix, request ID
and ordering before accepting a delivered frame.

PCM is appended only after native DATA delivery. A live decoder advances once
per accepted frame and submits its 160 samples. Its derived predictor is excluded
from save states and reconstructed from the accepted prefix after load. No
future frame is rendered before its original producer sends it. The
[distortion investigation](ot715-vox-distortion.md) records the correction of
repeated prefix-decoding work and a separate host queued-Sound ownership race,
with exact PCM and final SDL output comparisons.

**VERIFIED OBSERVATION:** native stream1 uses controls0225,1 and0225,0.
Its START is four words, `0437,1,1CBA,0`. The original selector1 branch at
`03CD8D2C..03CD8D3C` skips the04F5 producer used by the SEQ path. Thus the
VOX request ID comes from the original driver cache, and the retained shared
scalar is not a VOX codec rate. An eight-word SEQ START cannot authorize VOX.
Its empty-ring/EOF branch schedules STOP itself; this path needs no fabricated
B5 readiness or B7 completion. Original RELEASE and bounded1919 cleanup remain
separate native transactions. Guest time, EOF, stop, cancellation and Games
admission do not depend on SDL queue state, host elapsed time or audio availability.

**EXPLICIT VIRTUAL-BOARD POLICY:** the scoped factory170C, mode12 row/mask
and inactive100E continuations use the existing provisional board parameters.
Native VOX activationindex4 maps to client5. Its missing1902 entry uses the
existing active-stream virtual class1, guarded by the original request/release
caller and stream1 ownership. This adds no clock row or synthetic resource
address, and derives no deadline from media duration or host playback.
The [resource evidence](ot715-vox-resources.md) records their exact callers,
original branch equivalence and strict rejection cases. Physical calibration
remains unknown.

The shared host sink has a bounded PCM FIFO behind SDL's one queued Sound.
Later chunks are merged when that queue becomes free. Normal EOF drains accepted
PCM; explicit cancellation, replacement and close discard it. Ownership checks
recognize an unpolled queued chunk and leave recycled foreign mixer slots alone.
Mute, headless mode and output failure affect presentation and capture only.

## Save states and source builds

The saved OT configuration includes both transport and codec policies:
`native-vox-stream1-framed-v1:ot715-gsmhr-r5-preview16-v1:ot715-gsmhr-lsb16-importance-v1`.
Earlier OT archives without that policy require a reset and a new save. Persistent
phone storage remains usable. Saved active streams retain accepted encoded bytes,
native request/ring/cleanup ownership and a board-time epoch. Host SDL objects and
FIFO contents are excluded. Resume reconstructs the decoder history and the
accepted PCM suffix at saved board time; cancelled requests cannot restart.
Configuration also includes
`factory_vox_clock_policy=ot715-vox-stream1-activation4-client5-class1-v1`
because the existing1902 entry for client5 changes from an unsupported hole to
a typed virtual-board mapping. Older RAM/table archives cannot authorize it.
The subsequent Hands-free calibration fix changes1705's typed pointer/extent;
`factory_sound_layout=native-voice-mode0-handsfree2-v3` rejects preceding archives.
The final Games and resume captures use new reset-derived v3 states. See
[Hands-free calibration and validation](ot715-emergency-audio.md).

Source users build the independent decoder with an existing C compiler:

```powershell
.\.venv\Scripts\python.exe scripts/build_ot715_vox_codec.py --zig C:\tools\zig.exe
```

An existing GCC/Clang style compiler is also supported through `--cc`. The builder
downloads nothing. Source and output hashes reject stale binaries. Missing or
invalid output produces an explicit diagnostic instead of substituted sound.
Windows Debug and Release builders include the decoder, its identity metadata,
upstream notices and exact rebuildable source. `--runtime-self-test` exercises
the native decoder without firmware as well as the existing CPU smoke test.

## Validation

**VERIFIED OBSERVATION:** Windows 11 build26200 x64, CPython3.14.7,
Unicorn2.1.4, pygame-ce2.5.8/SDL2.32.10 and pytest9.1.1. Validation ran from
source based on commit `0baa817`; each private origin records the complete
source hashes, original firmware identity, profile and helper identities.
The native CPU helper SHA256 is
`483cc629ea5d2da074bf4a2502d0a8944a79069d3c3157f4dda95609be6114f0`;
the independently built VOX DLL SHA256 is
`0229f95843e52088ec9d854e045c78d9d111ac86a1cfcb2a24ccd46751506510`.

The reset-derived runs use the default diagnostic/factory policy, local SIM,
deterministic board time, quantum1000, `cpu_work_scale="1/2"`, divisor1,
frame interval32, board-clock timer0 and the guarded native polling cache.
Host capture is enabled, headless, mono PCM16LE at22050Hz, volume0.25, with
key fallback disabled. No game checkpoint, guest RAM setup or sound-gate write
is used for these fresh runs. Their native Home route is OK, Down five times,
OK into Games; OK selects Killer Expo, while Down then OK selects Run Run Run.
Original left softkey selects New, then OK advances the intro and round screens.

| Fresh native case | Original request and delivered frames | Native result | Host game PCM |
| --- | --- | --- | --- |
| Killer Expo: physical `6,5,2,5` | shoot1 `90A6A60E`, descriptor `0ea6a69001020001ffff0100`; 57 DATA frames | API tick13664, first DATA13836, EOF15800, RELEASE15856; one STOP/RELEASE/1919 cleanup, idle at18434 | 25137 frames; SHA256 `ef261a3cbe8702ebb84b856dca50b7a27c2080843be37e6d87cc35b45cf9f72c` |
| Run Run Run: physical `8,8,5,8,5` | shoot2 `90A6A60F` delivers12 frames; original explosion `90A6A607` replaces it and delivers26 | APIs14302/14873; releases14930/16066; two STOP/RELEASE/cleanup, one native cancellation, idle at18922 | 16758 frames; SHA256 `5bd0a8210398623c0758acd8dd0333e0dbf2b02dabc581367d5c1ac0c3cb8184` |
| Sounds: Cow, catalogue index36 | `90A3A326`, descriptor `26a3a39001020002ffff0100`; two63-frame passes under one request | 126 DATA, native EOF, one STOP/RELEASE/1919 cleanup, idle | 55566 frames; SHA256 `fab54aa47eb7ca4667df6465d72c6f0c84f39e7f12f882a6cbc9e50239f94bdd` |

The tables count delivered codec frames separately from host resampled frames.
Each codec frame contains160 samples at8000Hz, converted to441 samples at22050Hz.
Both Games captures retain the same67294-frame startup PCM control, SHA256
`6d0958d07c486775675001a8d13ce7e5da2bc3c5842451e70c5389714c1e2299`.
Game entry/movement and early repeated fire do not justify host-generated effects;
the original game API enable/admission branches decide whether to request sound.
The [earlier event investigation](ot715-game-audio-investigation.md) records their
native callers and silent candidates. The new request, producer, ring and cleanup
probes preserve those decisions. Guest RAM/NOR and external firmware comparisons
show no patching of protected resources or game logic.

**VERIFIED OBSERVATION:** the same reset-derived Runner gameplay checkpoint,
taken before its first VOX START, was continued with probes enabled, probes
disabled, muted output and an actual SDL initialization failure. All four finish
at18922 with identical complete CPU banks, low/main RAM, NOR, timers, IRQ, keypad
and board time. Muting captures zero samples. The failed output device reports
`Audio target 'ot715-validation-unavailable' not available` while capture retains
the same16758-frame PCM. No guest completion or readiness changes follow from
host availability. This comparison tests instrumentation and presentation
independence; it is a continuation comparison, not four fresh-reset benchmarks.

**VERIFIED OBSERVATION:** a separate actual SDL/WASAPI queue check submitted all
57 captured Killer chunks in a burst, then serviced the host sink through EOF.
Its initial pending backlog was48510 bytes behind the current/queued sounds.
The three actual SDL Sound buffers total25137 samples, in the original order
and byte-identical after the chosen0.1 presentation gain; all buffers drain,
with no retained channel or output error. This verifies the real Windows FIFO
path using native captured PCM, not an acoustic or guest-clock comparison.

Active Killer replay retains exactly the accepted PCM suffix and later native
frames. Cancelled Runner replay emits no old PCM before its native replacement.
Active Cow Back cancellation completes the original1918 path; restoring its
pending cancellation gives identical guest state and zero future PCM. See
[retained-state validation](ot715-vox-validation.md) and
[recorded-preview/cancellation evidence](ot715-vox-resources.md).
The final public no-SIM validator also passes SOS, physical112 and the six-contact
Hands-free on/off route, followed by native C cancellation. It retains the
original offline result and protected firmware. Its report is
`hands-free-20261007/public-final/emergency-summary.json`.

| Check scope | Result |
| --- | --- |
| Broad OT sound, VOX, DSP, SEQ/melody, factory and retained-state selection | 2030 passed, zero skipped, 863.82s |
| Final shared host-audio and save-state regression group | 273 passed, zero skipped |
| Final trace/presentation/runtime/package helper group | 50 passed, zero skipped |
| Final-v3 VOX transport, cleanup, saved ownership and runtime self-test group | 82 passed, zero skipped, 60.12s |
| Final VOX clock and activation group, including current Back-cancel ownership | 65 passed, zero skipped |
| Independent LG audio/save-state isolation group | 124 passed, zero skipped; five OT cases deliberately deselected |
| Independent codec/build/packaging group | 91 passed, zero skipped |
| Final-v3 voice/audio/factory/save-state integration group after Hands-free fix | 292 passed, zero skipped, 168.51s |
| Final Hands-free/voice/shared sound/VOX factory resource group | 153 passed, zero skipped |

These scoped invocations overlap and must not be added as a distinct full-suite
count. The broad invocation began before the final narrowly owned task16E0
Back-cancellation release admission; the final65-case clock group and fresh
Cow cancellation/save-resume capture validate that later addition. It also
preceded the Hands-free calibration fix; the final-v3 groups and fresh Games/
resume/presentation comparisons validate that later layout and guard change. Earlier failed
or skipped development invocations remain private and are
not counted as final passes. Relevant external-firmware checks set
`OT715_FIRMWARE` to the image above and `W5200_FIRMWARE` to the external LG BIF
SHA256 `a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`.
Without those inputs the corresponding tests skip, which is not a passing result.

**VERIFIED OBSERVATION:** staged Debug and Release builds pass their frozen
CPU/VOX runtime self-tests. An independent archive audit matches all158 frozen
project modules and `run.py` to the final source at their respective optimization
levels, including the current cancellation and saved-ownership guards. Both
packages contain the exact helper DLL/metadata, rebuildable source and notices.
No supplied firmware, original converter, extracted encoded sound or captured
PCM is a package/build input.

All four packaged phone checks pass: Debug/Release LG at400 quanta retain all15
boot milestones, two completed key callbacks and the native CPU helpers; both OT
runs at a12000-quanta budget reach the checked Home image and retain the same
67294-frame startup PCM, eight native SEQ DATA packets, STOP, RELEASE and cleanup.
These are frozen runtime/decoder/phone boot checks. The Games and recorded-preview
execution captures above use source, and are not claimed as packaged Games runs.
The final rebuilt Debug executable SHA256 is
`1443a7f8a5bb4ff83f2458054e52ccfb63f7e4cd811e6b346ea69498eecc5287`;
Release is
`951f0cbb2e9e404939a26a42c013b751f44809c0d0c5784f72f4f552161dfd08`.

## Evidence sufficiency and remaining limits

Later repeated firing and right-gate reports exposed a source-zero callback
ownership check and a queued1918 after natural EOF. Their narrow corrections,
native collision evidence and focused validation are recorded in
[Killer shooting and clock callbacks](ot715-vox-clock-callbacks.md).

| Question | Current evidence and limit |
| --- | --- |
| Original Games content present? | **VERIFIED OBSERVATION:** all18 recovered A6 effects are complete; all12 A3 recorded sounds also decode exactly. Per-event coverage is bounded by the native cases above. |
| Melody and instrument reconstruction needed for these effects? | **VERIFIED OBSERVATION:** these effects carry GSM-HR speech parameters rather than SEQ notes or an instrument family. The existing startup family1/variant0 renderer is unchanged. |
| PCM/media reconstruction reproducible? | **VERIFIED OBSERVATION:** independent decoding matches all3007 frames/481120 samples from the original PC Suite preview bit for bit; resource and transport hashes are checked separately. |
| Native sequencing, ownership and replacement understood? | **VERIFIED OBSERVATION:** original START/DATA/EOF/STOP/RELEASE, source rewind, queue cleanup and observed replacement/cancellation complete. Unknown packets/callers and unproved codecs remain strict. |
| Physical clock, amplifier and original DSP execution recovered? | **UNRESOLVED / INSUFFICIENT EVIDENCE:** mode12/client5 use declared virtual-board policy; the original DSP ISA, physical output precision, gain/filter response and sample-clock calibration are not established. |
| Audible hardware output verified? | **VERIFIED OBSERVATION:** actual SDL/WASAPI buffers drain the captured game PCM correctly. **INSUFFICIENT EVIDENCE:** no calibrated handset recording or acoustic fidelity comparison is available. Host CPU throughput can still limit live pace. |

## Reproduce the native Games captures

Use fresh output directories and external firmware:

```powershell
$firmware='C:\firmware\ot715.dat'
$evidence='artifacts/devices/alcatel-ot715/vox-implementation-20261007'
.\.venv\Scripts\python.exe scripts/trace_ot715_game_audio.py `
  --firmware $firmware --game killer --keys 6,5,2,5 --dwell-ticks 4000 `
  --timeout 900 --output "$evidence/shared-killer-final-v3"
.\.venv\Scripts\python.exe scripts/trace_ot715_game_audio.py `
  --firmware $firmware --game runner --keys 8,8,5,8,5 --dwell-ticks 4000 `
  --timeout 900 --output "$evidence/shared-runner-final-v3"

$env:OT715_FIRMWARE=$firmware
$env:W5200_FIRMWARE='C:\firmware\w5200.bif'
$audioTests=@(rg --files tests | Where-Object {
  $_ -match 'test_ot715_.*(sound|vox|dsp|melody|sequence|seq_factory|activation_clock|factory_resources|state_code_guards)' `
    -and $_ -notmatch 'dsp_boot'
})
.\.venv\Scripts\python.exe -m pytest -q @audioTests `
  --junitxml="$evidence/ot-audio-final.xml"
.\.venv\Scripts\python.exe -m pytest -q tests/test_ot715_vox_clock.py `
  tests/test_ot715_activation_clock.py --junitxml="$evidence/independent-review/clock-final.xml"
```

Private `shared-final-v3-summary.json`, `runner-final-v3-host-invariance.json`, `sdl-live-fifo.json`, original
traces/screenshots, PCM, recorded-preview and saved-state comparisons are kept
under that ignored evidence directory. Codec comparison is reproduced with the
external original converter as documented in [codec evidence](ot715-vox-codec.md).
Current recorded-preview evidence is `cow-preview-v3-fresh/` and
`cow-preview-v3-cancel-fresh/`, summarized by `cow-v3-final-summary.json`.
Private ROM payloads, original converter binaries, captured PCM, NVRAM, save
archives and build outputs remain outside commits.
