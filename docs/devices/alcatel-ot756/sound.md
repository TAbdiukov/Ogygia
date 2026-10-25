# OT-756 best-effort sound

The model has a bounded sound processor on the original indexed external bus.
It accepts bytes uploaded by the OT-756 firmware, identifies their format and
submits decoded PCM to the shared host audio output. Instrument synthesis is
approximate. A generic sound processor allocation and consume/completion timing
are virtual policies; this does not emulate the physical DSP or its timbres.

The original game contains 22 MIDI scores. Discovering or decoding those assets
does not start their Java players. The native player-start-to-device join and a
real handset sound audition remain separate acceptance requirements. No score
is injected or played automatically from a resource scan.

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
is bounded. The renderer reuses generic shared additive arithmetic and the pure
IAL/SEQ decoders. No OT-715 image address, startup asset, oscillator calibration,
VOX packing, sample rate, mailbox ABI or completion flag is transferred.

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

All107 new focused sound checks pass:28 original transport/controller/host-output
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
status and bytes remain unchanged. See [current validation](validation-2026-10-26.md) for exact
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
Full regression remains deferred. The original binary contracts and earlier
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
