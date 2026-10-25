# OT-756 logical sound-file inspection

**CONFIRMED — source-byte comparison and controlled native file reads:** the
noisy raw WAV exports were contiguous signature carves across unrelated NOR
records. They were not complete logical files. The runtime PCM decoder is
unchanged. The read-only [inspection module](../../../src/ot756/sound_inspection.py)
and [command](../../../scripts/inspect_ot756_sound.py) reconstruct the original
file chains and apply the size stored in each native file entry.

## Use

Supply the exact supported external image. The default command prints metadata
and hashes and writes nothing:

```powershell
python scripts/inspect_ot756_sound.py C:\firmware\OT756\phone.bin
python scripts/inspect_ot756_sound.py C:\firmware\OT756\phone.bin --extract C:\captures\new-logical-sounds
```

Extraction requires a new directory. Filenames are fixed hexadecimal file IDs
with a header-identified `.mid` or `.wav` suffix; native UTF-8 labels are metadata
only. Existing files/directories are rejected, including input aliases. The tool
does not overwrite the earlier bad exports. Firmware and extracted contents stay
outside commits.

The original `/UD/SOUND/MELO` table contains 36 entries: 31 SMF/MIDI, three WAVE
and two MP3 files. All 36 allocation chains reconstruct. Explicit extraction
writes the 34 MIDI/WAVE containers; MP3 entries remain metadata-only. A recognized
container header does not imply that the bounded sound decoder supports its
format or duration. The current decoder accepts 24 of these MIDI files and all
three WAVs; seven MIDI files and both MP3 files are declined under its existing
rules. This inspection does not establish handset UI selection or playback.

## Original storage contract

**CONFIRMED — binary instructions and saved native index:** the exact image
has 54 regions of 128 KiB in the inspected NOR volume. Its
53 non-erased sector footers select unique logical groups 0 through 52. The
original initializer at `03B707A4` reads the group byte and `F0F0` footer marker;
the tool admits only the observed normal `F0` state. Relocation/spare states and
duplicate or disconnected group maps reject.

Each record header is eight bytes: little-endian logical ID, length in 32-byte
units, payload end in those units, then one-byte class and kind. Payloads grow
backward from the sector footer. The copied original scanner at `000133EC`
selects class `1E`, kind zero fragments by logical ID and one-based ordinal.
Other record classes are excluded; their precise historical lifecycle is not
inferred. The current parser requires a unique class `1E` logical header.

The copied reader at `00014D2C` handles kind `08` directly and kind `0C` through
six-byte extent entries: group byte, ordinal byte, 16-bit unit count and an
uninterpreted 16-bit value. Its `00014E84` loop also terminates when fewer than
six table bytes remain, so a full table need not carry a separate `FFFF` unit
sentinel. The inspection rejects unknown kinds, missing/repeated fragments,
length mismatches, invalid references and overlapping metadata/payload extents.
It does not apply a global stride filter or remove arbitrary audio samples.

Directory records are 92 bytes and file entries are 76 bytes. The latter hold
the native file size at `+0`, file ID at `+8`, directory key at `+12` and data
logical ID at `+20`. The original open path at `03B2D6B0` consumes that size and
logical ID. Only the final allocation padding, fewer than 32 bytes, is omitted
using this native size. No duration-based trimming is involved.

## Recovered WAVs

| Native file ID | Bytes | Fragments | SHA-256 |
| --- | ---: | ---: | --- |
| `800005EF` | 150064 | 74 | `acd65e5e5a7c2dbe166bf0182e57babfc1d5649888649047ab5189d390141a45` |
| `80000612` | 17366 | 9 | `1c5aa84d5a875d86ee6a921169f4bd408763d3b633a330ab49ed588a987e4b89` |
| `80000616` | 27582 | 14 | `301314798817b4ba91f4c1be22906a4bfbeb35c1aeac8994856f5a4ee3b83f4b` |

Their RIFF extents exactly equal the native file sizes. Each earlier bad carve
shares the first 2048-byte window with one of these files, then crosses into
extent tables, duplicate windows or unrelated records. The 2080-byte duplicate
spacing is 2048 bytes of payload plus a 32-byte allocation/metadata gap; it does not establish
flash spare/OOB interleaving. With the 44-byte WAV header excluded, that first
window contains only 250.5 ms of 8 kHz, unsigned 8-bit mono PCM. The user's
roughly one-second audible boundary is not a storage-format constant.

## Validation and limits

The dedicated [tests](../../../tests/test_ot756_sound_inspection.py) compare all
three complete file hashes and RIFF sizes, exercise malformed record and chain
references, and check immutable-image authorization and safe explicit exports.
Focused128 passed all 26 cases with the actual external image in the isolated
inspection worktree, with source pins unchanged. Separate input checks retained
one expected skip for an unset image and one setup error each for explicitly
configured missing and wrong-model images. Those are not passing firmware
checks. No full regression result is claimed here.

Corrected controlled287R2 uploads used all three reconstructed WAVs. Every
sample in each full captured clip matches an independent unsigned-PCM8
conversion, linear 22.05 kHz resampling and the declared host gain. The data
durations are 18.7525, 2.15875 and 3.43625 seconds, respectively. This validates
the captured output from the corrected inputs without claiming a handset file
selection or human hearing test. Focused129 separately passed all nine retained
transport/interruption cases using logical file IDs and complete payload hashes.

The separate native294R2 attempt reached the genuine GUI receive boundary and
called the original file-open API, but stopped at the existing common IRQ-tail
guard before that call returned. It produced no file bytes and supplies no
native-reader equality oracle. This does not turn that incomplete attempt into
a filesystem read failure; the static reconstruction and saved active-index
comparison above remain independent evidence.

Native294R4 subsequently completed the original open, size, read and close APIs
for all three files in the actual GUI task. All 106 calls returned zero; 97
native reads supplied the complete file lengths. Each entire output is
byte-for-byte equal to the independently reconstructed payload and hash above.
The run retained real RTOS/device work, including 155 architectural IRQ entries
during the borrowed calls, and checked full CPU/bank/CP15 restoration plus the
retained frame/output after the final native return. Its stack guard allowed
only the separately proved original common ARM IRQ-tail transition; that
diagnostic allowance is not a general runtime guard change. The earlier failed
attempts remain preserved. This supplies the native file-reader equality oracle
without claiming handset sound selection, playback or a new boot acceptance.

Ignored evidence is under
`artifacts/devices/alcatel-ot756/hle-investigation/sound-asset-inventory-2026-10-26/`:
`raw-wave-boundary-audit.json` retains the initial bad-carve diagnosis, and
`logical-inventory-v1.json` records the reconstructed file inventory.
`logical-chain-proof-v1.json` seals the original instruction spans, full chains
and active-index comparison. All 36 selected logical metadata headers agree
with the saved native284 index/group map. The focused report is
`artifacts/shared/ot756-port/focused-128-sound-inspection-20261026.json`.
The corrected-output proof is
`artifacts/devices/alcatel-ot756/native-sound-corrected-287-r2/independent-resource-audit.json`.
The independent native file-reader proof is
`artifacts/devices/alcatel-ot756/native-wave-recovery-294-r4/independent-resource-audit.json`.
The older
[sound audition](sound.md) results must retain their controlled-upload scope:
playing a raw carve correctly did not validate that carve as a logical asset.

This is an exact-image inspection tool, not a general filesystem driver. It
does not modify phone storage, restore guest state, call guest APIs or produce
audio. Native reader/output equality and native audio audition remain distinct
evidence from static reconstruction.
