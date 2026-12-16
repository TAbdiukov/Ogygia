# OT-756 best-effort sound

Sound support is best effort and bounded to the formats below. There
is no live MP3/AMR decoder and no confirmed MP4 playback. The separate
[ringtone anthology exporter](ringtone-anthology.md) decodes AMR/MP3 with
ffmpeg offline; those lossless exports do not add codecs to the running phone.
OT-756 execution can take multiple seconds per frame and is primarily a
development/investigation environment.

**CONFIRMED — original instructions, controlled native transport and host
audio:** the model has a bounded sound processor on the original indexed external bus.
It accepts bytes uploaded by the OT-756 firmware, identifies their format and
submits decoded PCM to the shared host audio output. Instrument synthesis is
approximate. A generic sound processor allocation and consume/completion timing
are virtual policies; this does not emulate the physical DSP or its timbres.

Controlled direct native MIDI/WAVE auditions and all four real SDL interruption
directions pass through the original upload/receipt paths. Original named WAVE
files are recovered through their filesystem chains and match the native file
reader. Phone Sound-menu/player routing and the Java player-start-to-device join
remain unverified. Resource discovery never plays a score automatically.
See [native player status](native-player-status.md) for the recorded phone-route
and controlled MIDI-check boundaries.

## Native transport

The supported original image builds command40 with five halfwords: channel1..3,
high/low halves of the byte extent, and two retained caller arguments. Command44
closes one channel. Original descriptor readers obtain a declared processor-local
allocation: channels1/2/3 use indices2C00/2800/2A00 and capacity128 halfwords.
These values are virtual device policy, not ARM addresses or recovered hardware.

The original uploader checks index-1 for FFFF, loads the actual source bytes,
writes ordered halfwords through the stream, publishes its sequence and writes
STATUS0505. Only a later actual device epoch with later native instruction work
consumes a notified buffer. It releases that buffer and asserts the existing
owned IRQ10; the original deferred worker can poll the buffer status itself.
The byte extent excludes a possible final transport padding byte.

After the complete recognized payload's metadata duration, the processor queues
native event46 with channel and reason0. An unsupported payload instead has an
explicit diagnostic and reason2, with no guessed PCM. Publication still requires
the normal later-epoch/later-instruction external-link rule. The original event
consumer reads both words, responds to46 and maps the reason before its original
application callback. No host code invokes a callback, changes a guest ready
word or derives guest success from whether the audio device opens.

Native close cancels playback and undelivered completion for that channel.
The already-guarded native processor reset pin cancels active streams before the
existing reset63 policy; a delivered receipt remains owned by its original
consumer. A machine reset constructs empty sound state. POWER_OFF stops host
presentation while preserving host settings; the native power sequence has its
own evidence.

## Supported data and reuse

| Payload | Authoritative inputs | Remaining approximation or limit |
| --- | --- | --- |
| Standard MIDI format0/1 | TPQ, tempo changes, pitch, program, velocity, volume/expression sampled at note-on, sustain and note gates | Generic voices; no chip instruments, pitch bend, tuning SysEx or physical gain calibration |
| RIFF/WAVE PCM | Actual mono/stereo8/16-bit header, rate and samples | Stereo folded to mono for host output |
| Header-identified OT IAL | Pure header tempo/volume and note/rest timing/pitch | Generic voice and gate presentation; no native OT-756 IAL arrival claimed |
| Header-identified OT SEQ type1 | Pure program/volume/pitch/relative-time commands | The pure decoder accepts an explicit tick duration; the controller currently uses the provisional10ms default. Its two opaque native arguments remain uninterpreted; no native OT-756 SEQ arrival claimed |

Unknown, compressed, incomplete or unbounded formats are rejected explicitly.
Payloads are limited to1MiB, clips to60 seconds and score/parser/rendering work
is bounded. Seven of the31 logical MIDI files retain explicit unsupported
results under current duration/track-count/track-ending limits; MP3 and AMR are
not decoded. The renderer reuses generic shared additive arithmetic and the pure
IAL/SEQ decoders. No OT-715 image address, startup asset, oscillator calibration,
VOX packing, sample rate, mailbox ABI or completion flag is transferred.
OT-715 uses the same generic melodic voice for SEQ programs that lack a
dedicated OT-715 instrument. [OT-715 instrument evidence](../alcatel-ot715/ot715-ringtone-assets.md#instrumentdsp-boundary)

## Host controls, errors and state

`--mute` and `--volume 0..1` affect presentation only. Headless runs retain PCM
capture without opening playback. Volume/mute setters stop the old host channel
and reconstruct its remaining suffix on the next ordinary execution boundary;
these controls do not change native time, bytes, callbacks or completion.
Audio decode/render/backend errors appear in the persistent window notice and
bounded diagnostic summary. A native firmware error notice takes priority.

Saved state owns immutable uploaded bytes, per-channel phase, ordered pending
bytes, sequence and causal clock. Archive boundaries decode completed payloads
again and require exact stored format/duration/reason. Transfer and completion
receipts retain their original bus owner. Load never plays, renders, advances
time or replays a request; ordinary execution may resume host presentation.
Mixer handles and host settings remain outside the saved graph.

A preceding complete state identity may omit sound only when its sound/link
layout, requests, history and pending work are proven inactive. The replacement
adopts only the archived clock origin; neither frame grid is retimed. An active
current session may load an old idle checkpoint without mutating the old source.
Explicit sound-disabled profiles do not acquire invented historical identities.

## Validation

The following batches and auditions are historical evidence with their own
source/profile identities. Their test counts and intermediate failures describe
those runs; they do not validate later revisions automatically. The supported
formats and phone-route limits are stated above.

The initial107 new focused sound checks pass:28 original transport/controller/host-output
cases,41 codec/metadata/rendering cases, and38 archive/state cases. Eleven added
host control/notice/cleanup cases also pass. A subsequent host-only change stops
an existing clip when an execution/presentation error pauses the phone, while
preserving the original visible error if cleanup also fails. Focused121 passes
all18 stopped-window/registration checks, including that new case. Its report
SHA-256 is `9ae3559856b014e1dcfec1a2b4157f5e70d4863c3baf983a543f91e0e85a001d`.
Focused122 then passes63/63 Sound/stopped-window/native-error checks, including
non-raising backend error notices, budget/stop presentation cleanup, accepted
versus rejected load ownership, and lazy settings rollback after failed NVRAM
persistence. Its report SHA-256 is
`b5d1da1f549b69f0575585f31cf8574ee2791941302f30c33eb433ec703c8b22`.
These are controlled fragment and host tests, not a complete phone audition or
a full regression result.

The isolated final combined123 selection passes320/320, including all107 new
sound checks. Final124 passes71/71 after adding five direct-controller and five
launcher audio-path cases: all33 sound controller/host checks, all33 CLI-default
checks and five launcher path cases pass with no failures, errors or skips.
Resolved and hardlink aliases cannot overwrite protected firmware/storage or
configuration through `audio.wav`; the backend is not constructed on rejection.
The direct controller API permits an unused colliding path when WAV dumping is
disabled; the launcher always reserves its generated capture filename. Native
status and bytes remain unchanged. See [26 October validation](validation-2026-10-26.md) for exact
commands, code/library fingerprints and preserved report hashes.

The first joint118 run preserved322 passes and28 fixture failures. The affected
119 run preserved139 passes and15 fixture failures. The failures exposed missing
fixture prerequisites, a stale historical catalog slice and an omitted policy
on a synthetic clock-only machine. Repairs keep full CPU/RAM/graph equality and
all refusal assertions. Old omitted Sound adoption changes only the new inactive
controller's origin, as documented above. Two additional impossible saved states
are now refused: open with the complete extent already consumed, and a notified
buffer with an odd number of halfword bytes. Pending-byte summaries are JSON-safe
length/hash metadata; saved payload bytes stay exact.

Final120 passes173/173 with no errors or skips and unchanged source/build hashes.
Across the three staged focused batches, all454 distinct selected cases have a
passing latest result; they were not all rerun under the final fingerprint.
The closure report is
`hle-investigation/sound-chip-2026-10-25/focused-validation-closure.json`, SHA-256
`032633f727169f8275a8de98a543466a91a6297d0a561db960a0c4c0c0a0511c`.
The original binary contracts and earlier
read-only limits remain in [sound evidence](sound-evidence.md).
The ignored new raw contract report is
`hle-investigation/sound-chip-2026-10-25/original-sound-contract.json`, SHA-256
`57d56ebd17dc082a54e923881d3182c1e9a5efc9222f2ef42446eecb36056d96`.

## Bounded native audition268

From the accepted182 My Settings checkpoint, one public centre-OK contact was
pressed at101, observed as original1680, released at109 and observed as1684.
The unchanged canonical1000-instruction/32-tick policy ran5000 opportunities.
It closed at its budget with no finalization errors. All six checkpoints pass
CRC, all270 actual blobs and saved CPU/CP15/work checks.

The original selection began the Sound view transition: its actual final
foreground owner is generic0FFF/subtype29 hex (41 decimal), not the old266
list whose pixels remain behind it. The GUI task is current and interrupted in its filesystem path; its live
caller return slots indicate ongoing media-list construction. None of the observed command40, upload, close44 or completion46
sites executed. All three sound channels remain pristine; no payload and no WAV
were produced. This is a **no native sound request observed** result, not an
audible-sound failure/success or an unsupported-data result. Another contact is
not admitted against that pending generic owner.

The closed proof is
`hle-investigation/native268-semantic-audit/closed-native-sound-no-request-proof.json`,
SHA-256 `d6691bf7315c5b2e6806dfaafcb227e92f59d2f93cd2cc73f02f02fd124bdf02`.
A later committed view/preview needs its own observed owner and contact proof.

## Native list continuation276 and278

Both no-input legs retain the same immutable268 runtime and canonical1000/32
policy. Each closes at its separate10000-opportunity budget without finalization
errors. Each has six CRC-checked checkpoints with270 validated blobs and exact
saved CPU/CP15/work. No contact, asset, native API call or clock override is added.
That pinned runtime predates the final nested-programmer stack-collision and
host-output cleanup fixes. These native legs preserve their own source identity;
they are not final-tree audition runs. If that older runtime's caller guard
stops, its failed CPU must not be treated as a healthy current checkpoint.

Native276 observes49 original directory-next returns; the first belongs to the
already-started call in its source. Accepted count advances0 to39, with changing
record IDs and status1. Native278 observes30 further returns, count40 to68;
the last status becomes0 at opportunity8503, ending the original count pass.
The original initializer then allocates and populates the list in a second
pass. Its owner remains pending0FFF29FF at the278 budget, so no preview key is
admitted. No sound request or WAV occurs in either leg.

Closed progress proofs are
`hle-investigation/native276-semantic-audit/closed-sound-directory-progress-proof.json`
(SHA-256 `4e4b29133329afa2d7fe2bbf6b5578370f5d3763492e3da3dcb10cb9af629383`)
and `hle-investigation/native278-semantic-audit/closed-sound-directory-count-proof.json`
(SHA-256 `8a07ceeced6803142750eae45a6cb8c965b32f4a62932a4f161717c22eb71567`).
These prove progress through the original directory path, not an audible-sound
result or a fully committed sound list.

## Native list population280,282 and284

These historical immutable268 no-input legs continue the same original directory
path and canonical1000/32 policy. All finalizations are error-free. The six,
six and two archives respectively pass CRC and all270,270 and90 blob hashes,
CPU/CP15 and unchanged save-work checks.

| Run | Opportunities/cap | Original progress | Closure | Cumulative instruction entries | Proof SHA-256 prefix |
| --- | --- | --- | --- | --- | --- |
| 280 | 10000/10000 | population0 to32; all status1 | BUDGET_EXHAUSTED | 50850123 | `edb292015297` |
| 282 | 10000/10000 | population33 to65; all status1 | BUDGET_EXHAUSTED | 53396318 | `1bd4c3dc28d8` |
| 284 | 1750/10000 | population66/67, then68/status0; owner146 installed | STOPPED | 54026718 | `4998b90b3f9e` |

The closed reports remain under `hle-investigation/native280-semantic-audit/`
and the corresponding282/284 folders. Native284 installs specified146, header
`92002901`, and finishes directory population. Its `D5E8B6` observation is the
ADD-SP epilogue **before** POP, not proof that the initializer has returned.
The final GUI task is still in the new146 initializer's6094 getter. Its LCD
still shows the previous menu, with no sound request or WAV. The prepared286
return/render continuation was **not run** after the user requested direct
sound auditions instead of further UI navigation.

## Historical direct audition287:50 candidates and four interruptions

The user-authorized direct audition passes the transport checks for50
header-identified containers:45 Standard MIDI and five PCM WAVE. The later noise
report below invalidates those five raw WAVE carves as musical-file evidence. Twenty-two MIDI scores are exact
logical members of the original GulosTale ZIP resource; the remainder are
header-complete raw image extents. Some raw WAVE extents overlap and may include
filesystem fragments or stale records. They prove the exact image bytes and
container decoding, **not** reconstruction of50 named filesystem files. Other
unrecognized/compressed formats are not interpreted as guessed PCM.

This is an explicit controlled transport fixture. It declares the already-loaded
processor/driver prerequisites, copies each actual payload to application RAM,
executes the original per-open sequence initializer `B25C68`, command40/44 packet
builders, indexed upload/sequence/0505 instructions, later device consumption,
IRQ-ACK fragments and completion46 consumer. The queue/wait dispatch is supplied
as a declared fixture boundary. The application callback is not executed and
automatic architectural IRQ entry is masked. It does not claim the phone UI,
Java player-start join, complete task scheduling or physical sound-chip behavior.

Every payload reaches native completion0 and close44. All four same-channel
interruption directions pass using distinct actual payloads per format:
MIDI to WAVE, WAVE to MIDI, WAVE to WAVE and MIDI to MIDI. An original44 cancels
the old generation before the replacement opens; waiting beyond the old due time
produces only the replacement's46 receipt. There are54 completed46 consumers,
four midstream cancellations and58 host PCM submissions in total.

Actual host output is enabled at volume0.18 through `pygame.mixer`/WASAPI.
All58 playback submissions succeed, with no Sound/backend/finalization errors;
each of the50 captured payload clips contains nonzero PCM. Playback is a bounded
prefix of up to0.8 seconds per clip, not a claim that a person heard every full
track. The full concatenated capture contains6682512 mono16-bit frames at22050Hz
(13365068-byte WAV); it is not a wall-clock recording of the interruption mix.
Source/shared Python and native-library seals remain unchanged during the run.

The actual closed manifest SHA-256 is
`2dfc2adb31ddad8d55224fc71cd8e22d811bc3609c15cffd0f1ebdb3e63ae636`;
`native-sound-direct-287/closed-proof.json` hashes to
`baa4508b9d38b1b79e23e8b3f287353c16463c0a874a7c034e2dd2efa993cff0`.
The independent payload/lifecycle/output audit hashes to
`7e0d73db8330363d50d669ddf7d5d890c8ee8af8e47b774f4363b36038bc4ffe`.
The full WAV SHA-256 is
`5b016caf7db85c8fc50a67196a6924a239d46f4eb1d1519909f19f3b78b0c418`.
These artifacts and all extracted firmware bytes remain ignored, outside commits.

Preserved preliminary diagnostics exposed two fixture mistakes: omitting the
original per-open sequence reset, and checking an old completion journal without
restricting it to the current pair's generations. Executing the original reset
and correcting that observation fixed the harness. No production guard or sound
behavior was changed for these auditions.


## Noise correction and logical-file auditions

The reported noisy raw WAVE exports contain storage records inside what their
headers call PCM data. All three headers specify unsigned8-bit mono PCM at8000Hz;
no AMR decoder is involved. Every captured sample matches an independent
PCM8 conversion, linear resampling and gain calculation. The first2048 bytes
match the intended file, then the contiguous carve crosses unrelated records.
The decoder faithfully renders polluted input; it does not cause this noise.

The [native resource-boundary inspection](sound-resource-boundaries.md) now
reconstructs active record chains and uses the native file size only to remove
allocation padding. It recovers all36 sound-directory entries, including31 MIDI
and three WAVE files. These are file IDs, not guessed RIFF locations. Original
file APIs in controlled294R4 independently return **identical full bytes** for
all three affected WAVE files:

| File ID | File | Bytes | SHA-256 prefix |
| --- | --- | --- | --- |
| 800005EF | DMX | 150064 | `acd65e5e5a7c` |
| 80000612 | Shutdown | 17366 | `1c5aa84d5a87` |
| 80000616 | Startup | 27582 | `301314798817` |

The probe uses an actual completed GUI receive after one ordinary Select tap,
106 original open/size/read/close API calls and97 actual reads. It supplies no
file bytes or successful return. The executing runner checks full CPU/CP15 and
receive-frame/output restoration after the real returns. The independent
whole-file audit hashes to
`b8b9cfd8ff5358120a948bfa75a41e26de2587b4c1ef0146911faa8777590e6b`.
The bounded preceding diagnostics remain preserved:294 had no GUI receive;
294R2/R3 stopped at a diagnostic stack guard during the native ARM IRQ tail,
where depth is cleared before task SP is restored. Only the pinned diagnostic
was corrected for that proved tail. Production NativeAT guards were unchanged.

The corrected native-stream auditions retain the original40/upload/44/46
controller and their explicit controlled dispatch/epoch scope:

| Run | Actual logical inputs and outcome | Host presentation |
| --- | --- | --- |
| 287R2 | 22 original game scores +3 recovered WAVE files; all25 complete0 | 33 playback submissions at22050Hz; corrected WAVE full captures match independent PCM conversion |
| 287R3 | First20 logical MIDI attempts:14 complete0 +6 complete2; next native0 stream hits the host oscillator-work cap | Default22050Hz failure retained; no false PCM success |
| 287R4 | Remaining11 MIDI attempts:10 complete0 +1 complete2, then four interruption pairs | Explicit11025Hz host rate;18 playback submissions, no backend errors |

All31 logical MIDI files are attempted across R3/R4:24 produce PCM; seven retain
explicit native reason2 (five exceed60 seconds, one exceeds the16-track parser bound,
one invalid track ending). The two MP3 files remain outside the decoder.
R4 proves all four MIDI/WAVE interruption directions with an actual SDL channel
still busy and owning its old Sound immediately before command44. Old clips
are7.5-second MIDI or18.75-second WAVE; their native phase/deadline is also live.
After the replacement, the old SDL owner is retired, its native generation has
no delayed completion, and only the new46 receipt appears. No sound is looped or
lengthened for this proof. The independent R3/R4 audit is
`c957c30586a60731704bdfcee0afd80b8147ddcc0d508d69214d81f62c0733f2`.

## Bounded synthesis-rate fallback

A valid45.28-second,2320-note logical MIDI file needs63363902 oscillator steps
at22050Hz, above the unchanged50000000 work cap. It fits31679861 steps at11025Hz.
The host renderer now retries only that exact pre-synthesis work refusal at
half the requested host rate, with an8000Hz floor. Nyquist-limited partials are
rebuilt each time; the existing96000Hz upper bound permits at most five attempts.
The host mixer resamples returned PCM as usual. Lower host bandwidth is an
explicit rendering tradeoff. Native note pitch/timing,
raw bytes, duration, completion deadline and saved state do not change.
WAVE PCM retains its original source rate and bytes. Other errors and the
separate Python4000000-work bound remain visible, without a broad retry.

Focused126 retained117 passes and four missing-WAV-capture fixture failures;
126r2 passes the exact four after declaring headless capture, leaving121 distinct
selected cases with a passing latest outcome. After replacing raw-carve fixtures
with the logical-file API,129 passes all9 native interruption/receipt cases in
an isolated clean checkout. The separate inspection128 passes26. Full regression
remains deferred. Final synthesis-fallback checks are recorded separately below.


Focused131 initially stopped before collection after a byte-normalization copy
assertion left the new test file absent (zero tests ran). The repaired isolated
131r2 run passes **135/135**, with zero failures, errors or skips:14 new fallback
checks,41 formats,33 controller,38 state and9 logical-file interruption checks.
Both dense-score positives use the real native additive helper; the controlled
stream keeps the original bytes/duration/deadline and completes0 while host PCM
is synthesized at11025Hz and mixed at22050Hz. The50000000 and Python4000000 work
limits remain unchanged. Report SHA-256:
`841e75cbc0354106b2a53c12109a55ba2ce51d594e0815c5fe6472bf939bcaa5`.

The reviewed source was normalized from CRLF to LF after this run; compiled code
objects and the full AST including positions are identical. That explicit
byte-only certificate hashes to
`58d9bbea46772c81faf8ef009221806f017278b9c9903a4fab67d8eeb198f513`.
No repository-wide regression is implied.

The separate [offline ringtone anthology](ringtone-anthology.md) resolves all
78 library entries to complete files and exports chaptered, lossless PCM.
It reuses emulator MIDI/WAVE rendering and labels external AMR/MP3 decoding;
its larger offline score limits do not change live phone codec policies.

For a custom file, [headless host MIDI playback](host-midi.md) uses
`--headless --play-midi FILE` to play through OT756 voices and capture
`audio.wav`; `--mute` retains capture without audible output. This explicit
host-engine mode constructs no guest CPU and supplies no native player receipt.
