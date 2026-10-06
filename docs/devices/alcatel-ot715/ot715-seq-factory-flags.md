# Native SEQ factory option fallback170C

Selecting **OK → My setup → Sounds → Ding** trapped at the original resource
getter because the SEQ header asks for factory option170C. The supported image
has erased board data, and the guarded factory directory did not supply that
field. Ding is an admitted original SEQ resource; this failure occurs after the
native descriptor copy and file-header parsing, before its existing DSP stream.

## Original control and data

Evidence uses external KK188451 SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Addresses and identifiers are hexadecimal. Original instructions are executed
from the external image; the reference C is not compiled.

* `03C04224/26` copies the original12-byte descriptor to `0307EBDC`;
  `03C04228` admits its unchanged original SEQ resource.
* Parser `03C03F70` reads the24-byte SEQ header. At `03C040BA..C8`,
  `(header[21] & F4) == 80` selects inline flags. Otherwise `03C040CA..CC`
  calls the native `21880` wrapper with literal170C.
* `03C040D0..D4` loads the factory byte and extracts its low nibble.
  `03C040DA` stores it at `0307EBA5`. This is an option byte, not an audio
  payload, codec, completion, duration or host volume value.
* At level7, the original `03C05272..76` tests bit3; clear selects the
  existing maximum-volume row column10, set selects column8. The separate
  native volume-refresh path retains its existing guarded behavior.
* The VOX path `03C04194..A2` instead extracts bits4/5. The SEQ guard cannot
  authorize it; supported VOX now has a separate [native170C/mode12 guard](ot715-vox-resources.md)
  and independently established [GSM-HR decoder](ot715-vox-codec.md).

The supplied catalogue contains two SEQ headers requesting this factory
fallback: `Ding.SEQ` (A304, index2,48 bytes, header byte21=00) and `Fanfar.SEQ`
(A309, index7,80 bytes, byte21=00). Other admitted SEQ files use inline flags;
for example Claps/Drum have byte21=8A and Latinos=83. Ding's descriptor with
two repetitions yields28 transport bytes and2,604,000µs of decoded score time.

## Compatibility policy and guards

The factory extension now supplies a **PROVISIONAL zero SEQ option nibble**.
Its calibration/electrical meaning is unknown. Clear bit3 retains the original
column10 branch. Existing approximate instruments remain explicitly approximate;
neither this byte nor the header supplies missing initial instrument state.

The getter only exposes its one-byte pointer when the original wrapper return
is `03C040D1`, the admitted descriptor equals the native copied descriptor,
the live resource equals its original admitted bytes, and the exact24-byte
parser stack header requests the factory fallback. Guards bind the native
source/format, cache pointer, saved parser/parent returns and register context.
Original parser, wrapper, extraction code, literal and synthetic record bytes
are checked. Observers then verify the original unsigned byte load, nibble
extraction and cache store. Firmware owns file I/O, queueing, DSP transport,
render scheduling, completion/cancellation and cleanup.

Adding170C changes synthetic tag17 offsets for later board fields. OT save-state
backend version3 rejects older layouts before constructing a replacement phone
or changing the active machine. Persistent NOR/settings remain compatible.

## Validation

Private captures are under
`artifacts/devices/alcatel-ot715/ding-170c-20261006/`; they are ignored and are
not firmware/test fixtures. Fresh deterministic physical-keypad evidence first
reproduces the exact getter trap for Ding. With the fix, the same route consumes
170C=0, sends its28-byte stream through2 native DATA frames, renders57,418 PCM
frames at22050Hz, and roundtrips complete states during streaming and playback.
Switching to Claps retains its inline flags and native cancellation/STOP/RELEASE
of Ding; the final physical C path also executes native cleanup. Headless PCM
does not independently prove a physical speaker.

A matching version3 Sounds checkpoint was then resumed with the final source
for Ding followed by Fanfar,12,000 dwell phases each. Both consume170C=0 and
render nonzero PCM: Ding57,418 frames (peak1905), Fanfar135,048 (peak1834),
with host gain0.25. Ding finishes through native ACK/STOP/RELEASE; Fanfar
streams its98 bytes through7 DATA frames and physical C cancels through its
native STOP/RELEASE. The final stream is idle with2 starts,2 stops,2 releases,
2 cleanup completions and no output error. Streaming/playback complete-state
roundtrips pass, and all source fingerprints match the files after the run.

Focused external checks cover the original getter/extraction/cache, negative
descriptor/header/source/return/register/resource/code/literal changes, the
rejected VOX caller, neighboring unknown fields, and the existing native sound
parameter/volume paths.101 checks pass.32 separate archive/identity checks
pass, including version1 and2 rejection before construction without changing
guest RAM/NOR or replacing/changing the active host mixer.

To reproduce from a fresh reset with isolated storage:

```powershell
.\.venv\Scripts\python.exe -X utf8 -O scripts/trace_ot715_ringtone_preview.py C:\firmware\ot715.dat --selection-steps=-23,5 --dwell-phases 16000 --roundtrip-states --close-menu --output artifacts/devices/alcatel-ot715/my-ding-fanfar
```

Initial Sounds selection is index25; Up23 selects Ding, then Down5 selects
Fanfar. `--checkpoint` with `--checkpoint-stage sounds` allows a matching
version3 state for subsequent iteration. A resumed trial proves continuation,
not cold initialization.
