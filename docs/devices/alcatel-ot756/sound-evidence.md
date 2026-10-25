# OT-756 sound boundary

## Current implementation

A [best-effort sound processor](sound.md) now accepts the original indexed
command40/upload/44/46 transport and recognizes bounded MIDI/WAVE plus pure
IAL/SEQ bridge formats. Metadata owns pitch and timing; voices and processor
allocation/latency remain explicit virtual policy. Controlled native fragments,
real host PCM and state guards pass focused checks. Direct native MIDI/WAVE
auditions and all four real SDL interruption directions now pass. The
[resource-boundary inspection](sound-resource-boundaries.md) repairs the noisy
raw WAVE exports and matches all three complete files to original native reads.
Phone Sound-menu/player routing and the Java player-start join remain unverified.

## Historical read-only boundary (24 October)

**At this audit, sound output was unavailable.** A read-only inspection identifies original
game MIDI resources and a native external-processor stream transport. It does
not yet join a playing MIDI request to that transport, identify its decoded
samples or establish its consume/completion lifecycle. No audio endpoint,
success response, callback or IRQ was added.

The evidence uses the supported 16 MiB image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The supplied C is a navigation aid; the request layout and access widths below
were checked against original Thumb instructions.

## Concrete native stream route

| Original function | Verified contract |
| --- | --- |
| `03B25C18` | Builds command40, metadata0 and five halfword arguments: selector, high/low halves of caller R1, caller R2 and caller R3. |
| `03B29344`, channels 0..2 | Passes record+2C as the split 32-bit value and literals 1/2 as the final arguments. The same value is decremented by uploaded byte counts; it is a byte extent in this caller. The actual source buffer comes from record+10. |
| `03B25702 → 03B2560A → 03BBA1F4` | Converts byte count to halfwords, copies at most 128 halfwords per chunk through the indexed bus, publishes the retained sequence, then writes halfword 0505 to 02000000. |
| `03B25BB2` / `03B25DBE` | Original command40 reply consumption and command44 close request. A successful command reply alone does not establish playback or EOF. |

The upload uses selectors 1..3 and processor-local indices from the native
descriptor at 0315F6B8. `03B2560A` polls index-1 for FFFF before copying, then
writes index-1 at 02100000 and the sequence at 02180000. These are indexed bus
operations, not ARM sample-buffer mappings. At the time of this audit, the
[external-link model](external-link.md#operations-after-reset-completion)
did not implement command40 or these stream-consumption obligations. The newer
[bounded sound implementation](sound.md) records its separate virtual policies.

For reproducibility, original `[03B25C18,03B25C68)` hashes to
`72becb82fc4d169aea2a8e5d4938bf195b8e3bc7bd2d509894e84ffb563b2eff`;
`[03B29344,03B29428)` hashes to
`63bf441113eb041be282d5004b54e8441ba42abf86b5abed10314c77b0945376`.
The opcode alone does not identify PCM format, rate, channel order or gain.

## Original game scores

GulosTale's original `res/sound.bin` contains 22 complete Standard MIDI File
containers. Eight-byte decimal length prefixes delimit every container and
cover the entire 6992-byte resource. Twenty-one are format0/one track; one is
format1/two tracks. All declare 480 ticks per quarter note. This is a score
timebase, not a sample rate or guest clock. The resource SHA-256 is
`99ecfe7da21359ba6b650beaa7e9ccc03517a61bc9ce4cfa7b0e5dd16ea1ece9`.

The original `a.F()V` reads `/res/sound.bin`, parses those length prefixes and
passes each selected byte array to `Manager.createPlayer` with `audio/midi`
at method+0x18F, then `Player.realize` at+0x19A. Its 476-byte Code body starts at
`a.class +0x10D64` and hashes to
`02577c3394fcd16f639011e12e5f4e87a540065110d0f1a2a2662cd3b2908235`.
This proves a game score/loader route, not an audible player or a native
start-to-device binding. The [game lifecycle](games-evidence.md) retains its
separate media stop, deallocate and close obligations.

## Reuse and remaining proof

The shared `phoneemu.audio.HostAudio` / `PCMOutput` can accept device-decoded
signed 16-bit little-endian PCM with an established rate. Its output result is
host presentation only and must not become a native ready/completion value.
OT-715's image-specific SEQ resources, pitch/timebase, VOX GSM-HR packing/rate,
request IDs, mailbox packets and completion deadlines cannot be inherited.
The game MIDI containers are neither of those OT-715 formats.

This historical audit identified the missing original MIDI player start/stop-to-device join,
an actual payload decoder/output format and rate, per-buffer consumption and
refill, EOF/cancel/completion behavior, and live-state ownership. A generic
sound-chip guess or automatic playback upon resource discovery would bypass
those missing contracts.

The bounded static audit executed no emulator or audio playback. Its eight
original instruction-span hashes, 22 container bounds and loader references are
retained under the model artifact directory at
`hle-investigation/sound-native-lookahead-2026-10-24/sound-contract.json`,
SHA-256 `d46934bb58462830b60656b8b38dd8d9437187e5a9481a776963ac61b956d404`.
No runtime sound validation or full regression was run.
