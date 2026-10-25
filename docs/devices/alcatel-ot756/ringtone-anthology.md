# Offline ringtone anthology

`scripts/render_ot756_anthology.py` exports the exact supported external image's
complete **78-entry `/UD/SOUND/LINK` library**. This includes factory sounds,
stored ringtones, notifications and composer files. The separate game's sound
bank is outside this library. Firmware and generated audio remain external to
the repository.

Run from the source checkout with the emulator's native audio helper built:

```powershell
.\.venv\Scripts\python.exe scripts/render_ot756_anthology.py C:\firmware\ot756.bin --output artifacts\ot756-anthology --ffmpeg C:\tools\ffmpeg.exe
```

Supply ffmpeg explicitly; the script uses its sibling ffprobe, or an explicit
`--ffprobe`. It downloads nothing. Output must be a **new directory**. A copied
script can use `--repo-root C:\Projects\w5200emu` to find the source package;
an installed package also works. Neither filenames nor an extension select
the firmware: the complete original-image size and hash must match.

The result is `anthology.mka`: **FLAC audio in Matroska**, with 78 named
chapters and exactly one second of zero-valued PCM between clips. It uses mono
signed 16-bit audio at 22,050 Hz by default (`--rate` is explicit). Lossless
describes the final PCM/container round trip; it cannot undo losses already in
AMR or MP3 sources. There is no loudness normalization. Chapter ends include
the following gap; the next chapter starts at its first audio sample.

`manifest.json` records every file ID, complete source hash, backend, repair,
rendered sample count/hash and sample positions. `chapters.json` and
`chapters.ffmetadata` expose the timeline. `clips/` retains each rendered PCM
clip, using fixed file-ID names. Native filenames are metadata, never output
paths. Any unresolved, undecodable or unrenderable member fails the export;
an incomplete directory is retained with `status: INCOMPLETE`. It is not
presented as a complete anthology and no silent placeholders replace sounds.

## Original file boundaries

**CONFIRMED — binary instructions / original resource inspection:** all 78
LINK IDs resolve uniquely to 34 factory ROM files and 44 NOR logical files
(MELO 36, CRAZ five, composer three). Actual headers identify **55 MIDI,
16 AMR, three WAVE and four MP3** files. One stored filename ending in `.AMR`
contains MIDI; its bytes determine the decoder.

The factory group at raw `0x92D334` has 35 resources: its directory metadata
plus 34 payloads. A 36-element offset vector bounds those resources. The
metadata contains 34 records of 64 bytes; file size is the word at record+4,
ID is the halfword at +8 and name starts at +16. Original `B7775C` obtains
the resource span from adjacent offsets, and the original handle constructor
uses the declared metadata size. The final file has 5,030 bytes in a 5,032-byte
span; two allocation bytes are excluded. These are complete filesystem files,
not contiguous audio-header carves. NOR files use the existing
[validated live extent-chain reader](sound-resource-boundaries.md).

## Offline codec and score policies

MIDI uses the emulator's approximate voice mapping and native segmented
additive arithmetic. This does not emulate the handset's original synthesizer
or establish a physical timbre match. PCM WAVE uses the existing OT756 decoder.
ffmpeg performs rate conversion and **offline AMR/MP3 decoding**; that does
not add either compressed codec to live phone playback.

The live MIDI defaults remain 16 tracks, 32,768 events, 4,096 notes and 60
seconds. An explicit offline parser allows at most 64 tracks, 262,144 events,
32,768 notes and ten minutes. A long score is rendered in bounded output
windows. Sustained notes retain their original absolute oscillator phase and
attack/release age; windows do not restart them. The same 50-million-work
limit applies to every window. Dense windows split before computation, with
a finite one-sample refusal if that still cannot fit. Sample rate and runtime
guards are not changed to get past a refusal.

Three exact file-ID/hash/span repairs are recorded individually:

| File ID | Export interpretation |
| --- | --- |
| `80000143` | Remove the duplicate four-byte End Of Track at offset `0x475` and reduce the track length. The original parser stops on the first EOT; the duplicate changes no interpreted notes. |
| `90A1A11D` | Remove the four-byte SMPTE-offset header at `0x2F` that declares five absent payload bytes; reduce the track length. |
| `90A1A122` | Apply the same exact, independently hash-bound malformed-header interpretation. |

The last two are **offline structural repairs**, not proof that the native
player interprets the malformed files identically. Their usable tempo and
note events are preserved. Other malformed scores reject; this is not a
general permissive MIDI parser.

## Validation

Focused checks use an isolated checkout of `7f88047` with only the anthology
files overlaid and the matching clean native helper. They cover all 78
resource joins, corrupt bounds, exact repair identities, unchanged live MIDI
limits, full-render PCM equality at nonaligned window boundaries, a
114-second sustained-note phase/envelope reference, stricter-work adaptive
splitting, and real ffmpeg chapter/title/PCM round trips. Tests use the explicit
external image and ffmpeg; absent optional inputs skip with a reason, while
configured missing or wrong inputs fail.

Focused 134 originally recorded 110 passes and one fixture failure. The
synthetic ffmetadata writer used Windows line endings; 134r2 passed the
corrected case with explicit LF, matching the production writer. A retained
native-stream case printed a continued Windows first-chance diagnostic when
the command omitted the repository's documented `-p no:faulthandler`.
134r3 preserved that reproduction; the same case passed cleanly with the
documented option in 134r4. Nine adaptive/equality cases passed in 134r5.
Six backend-specific cases passed without skips in 134r6 after adding portable
unavailable-helper skip handling. **All 112 distinct selected checks have
passing latest outcomes** (31 anthology, 26 inspection, 41 formats, 14 rate
fallback). The full regression remains deferred.

The first generated directory remains incomplete after ten tracks because a
dense score exceeded the work cap in a two-second window. The second export
completed **78/78 with no errors** at the same 22,050 Hz. Only that dense score
needed adaptive splitting: 61 splits, with maximum window work 49,712,100 below
the unchanged 50,000,000 cap.

The final file contains **45,514,756 samples (34:24.161270)** and 77 one-second
gaps. It is 28,305,580 bytes. SHA-256 of `anthology.mka`:
`c0c5a2bc67e8dc0a2c87399bd140cacbdc6842d395944e66ef621e41a8357aad`.
The original/decoded PCM SHA-256 is
`60cdf9845588735fe9c3aac96f82bc4938c560fc00db5fda9453023c5210c8b2`;
the complete manifest hashes to
`1d6529b84641604aadb4f674caedb4edb0c48d49406a3975e9b832b5dfa4f2c6`.
Artifacts are in
`artifacts/devices/alcatel-ot756/hle-investigation/ringtone-anthology-2026-10-26/`,
with the accepted output under `library78-v2/` and the runnable script copy
alongside it. The recorded ffmpeg/ffprobe build is
`N-127650-geceaa54a38-20261018`.

The generated manifest verifies the actual encoded FLAC stream and all
chapter titles/positions with ffprobe, then decodes the container and requires
byte-for-byte equality with the assembled PCM. Inventory, scripts, generated
audio and validation reports are under ignored artifacts; audio and firmware
are not committed.
