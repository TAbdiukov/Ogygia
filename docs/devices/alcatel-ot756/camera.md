# Photo camera

The virtual camera supplies deterministic black input to the original Photo
application. The accepted v2 route initializes the native viewfinder, captures
and reviews a black JPEG, discards that temporary shot, returns to Photo/Video
and reopens Camera. The reopened preview was checked after 2,000 settled device
epochs, and its complete saved state survived an exact load/resave comparison.
There is no host-camera input or host image overlay.

Acceptance is scoped to the recorded Menu-based continuation and its runtime
settings. It does not establish a new uninterrupted cold boot, permanent album
storage, general JPEG decoding or physical sensor behavior. See the
[Photo evidence](camera-evidence.md#v2-clean-source-photo-initialization-and-capture038)
and [completed review/exit/reopen](camera-evidence.md#v2-native-review-discard-exit-and-reopen039)
for source identities, commands observed and archive checks.

## Operation

Run the external supported image using the [device launch instructions](README.md).
Camera support uses the model-owned virtual processor policy; no host camera or
separate camera configuration is needed.

1. Open **Photo/Video → Camera** with Select. The accepted route uses the actual
   Camera menu entry, rather than assuming the configurable Personal key opens it.
2. Wait for the native black viewfinder and **Capture/Options** controls.
3. Press Select for the shutter, then wait for the captured-image review.
4. To discard the temporary shot, press C and wait for the actual loss question.
   Press Select to confirm discarding it.
5. Wait for the viewfinder. C returns to Photo/Video; Select opens Camera again.

Native UI transitions can take many host seconds. Wait for the displayed state
before sending another contact: an early C can cancel a question still opening.
The recorded trial's extra C/cancel cycle is evidence of pacing, not a required
fixed key count. Permanent album saving is outside the accepted route.

[Video camera](video-camera.md) has separate recording and review evidence.
The [shared image-widget rule](shared-image-widget-layout.md) protects the
reproduced absent-descriptor Home layout path; it does not restore wallpaper
or repair the native image-worker stop/release timeout.

## Virtual input and output

The processor policy is
`ot756-virtual-camera-static-rgb565-yuv420-black-jpeg-v2`, implemented in
[camera.py](../../../src/ot756/camera.py). Original firmware owns initialization,
image consumers, file calls, composition, LCD writes and exit controls. The
processor supplies bytes through the original indexed bus. Physical sensor
identity, electrical behavior, timing and image quality are unknown.

| Output | Supported data |
| --- | --- |
| Still preview, output kind 0 | Black RGB565 at 128×96, 128×72, 128×160, 128×128, 64×64 or 32×32 |
| Video input, output kind 2 | 128×96 planar 4:2:0: 12,288 Y=0 bytes followed by two 3,072-byte neutral chroma planes, each byte 128 |
| Still capture | One immutable baseline 4:2:0 black JPEG for each supported geometry |

Preview reads return scalar constants; no preview raster or conversion loop is
allocated by the virtual processor. The largest RGB565 frame is 40,960 bytes.
The native descriptor advertises two 256-word windows; this policy reuses the
first and leaves the second unavailable.

Six JPEGs are generated once when the module loads and reused across captures.
They total 1,278 bytes, with individual frames of 156–270 bytes, including any
halfword-transport padding. Independent decoding of the catalog verified every
RGB component is zero. The accepted 128×128 capture is 246 bytes. The original
consumer writes its temporary JPEG through `/TMP/CAM/IMAGE…`; the virtual
processor does not create the file. The accepted application route observes
an actual original file-save return of zero.

## Native transport contract

Addresses refer to the raw 16 MiB external image with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Supplied decompiler text is navigation evidence, not compiled emulator input.

| Native site | Role |
| --- | --- |
| `03B267B8` | Open mode 1 through cached-mode check or command `62` |
| `03B26978` | Setup command `20` with four arguments |
| `03B26B38` and related wrappers | Variable-length command `21` sensor configuration |
| `03B26E42` | Start preview, command `22` |
| `03B2721E` | Configure and capture, commands `21` then `25` |
| `03B26F2E` | Stop preview, command `27` |
| `03B268B8` | Close, command `29`, then command `62`/mode 2 |
| `03B27484` | Preview event `23`, four payload words and one response word |
| `03B27524` | Capture event `26`, three payload words and no response words |
| `03B2728E` | Sequence poll, stream reads, `FFFF` acknowledgment and `0505` notification |
| `03BBAB68` | Original ARM eight-word stream load |

Command and event identifiers in this table are hexadecimal. Command `20`
retains the guest's resolution, flags and output selection. An active RGB/YUV
format switch creates a new frame after its real command reply, without a new
command `22`. Command `24` retains bounded settings without changing blank
output. Sensor-register query `28` returns status/value zero in the native
30-word reply extent; this is virtual data, not a physical sensor identity.

Replies and metadata events have separate ownership. An event requires request
retirement, consumed reply and a positive later device epoch. Existing IRQ 10
ownership and acknowledgment stay with `ExternalLink`; the original dispatcher
and callback consume the event. Preview response zero releases the frame;
response one takes the native rejection/inhibit path. Capture's zero-word
response releases its JPEG. Preview event words are
`[size_high16, size_low16, format, extra]`; RGB565 uses
`[0, byte_count/2, 0, 0]` and YUV uses `[0, 9216, 2, 0]`.

Every word in a bounded window must be read before `FFFF` acknowledges it.
The original `0505` notification then makes the next sequence available.
Partial reads, overreads, skipped bytes, early acknowledgments and orphan
notifications reject. Polls and reads create no time; no host callback, guest
RAM write, CPU return or forced LCD update supplies completion.

After a fully consumed preview and its final native acknowledgment, v2 arms a
3,280-tick deadline on the declared 32,768-tick counter, approximately 100 ms of
virtual time. A due frame queues only when command, reply, event, transfer and
link IRQ state are idle; publication still requires a later positive epoch and
real guest work. This applies backpressure. Capture, stop, close and mode changes
clear the old deadline. The cadence is policy, not measured sensor timing.

## Save states and validation

Camera state includes configuration, generation, frame size/progress, sequence,
read extent, acknowledgments, response ownership and the optional next-preview
deadline. Immutable JPEG bytes are reconstructed from policy rather than stored
as memory blobs. Archives require one camera attachment with exact bounded
fields and a valid metadata owner or completed native response.

An intact v1 fully consumed preview whose final acknowledgment completed may
adopt a future deadline at saved ticks plus 3,280. Other old phases gain no
deadline. CPU, clocks, old camera fields and memory remain unchanged. A v1
identity cannot conceal v2 YUV data or cadence work. Complete historical
configuration identities and their captured clock settings remain required.
See [save-state rules](../../shared/save-states.md).

Relevant checks cover processor policy, original-driver wire transactions,
preview recurrence, JPEG review and state ownership. For a focused source check,
configure the external image and run:

```powershell
$env:OT756_FIRMWARE='C:\firmware\ot756.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_camera.py tests/test_ot756_camera_reset_mode.py tests/test_ot756_camera_shadow_zero.py tests/test_ot756_camera_state.py tests/test_ot756_camera_video_state.py
```

An unset image causes firmware-dependent checks to skip. Focused tests do not
prove the full application route or complete regression coverage. Recorded
application acceptance uses native contacts and retained archives; its source,
settings, exact hashes, failed attempts and test results are preserved in
[Photo camera evidence](camera-evidence.md). Historical v1 one-shot previews
left a stale Photo/Video composition after reopening; that result does not
describe the checked v2 fresh and reopened viewfinders.
