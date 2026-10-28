# Video camera

The virtual Video camera supplies deterministic black frames to the original
firmware encoder and UI. The accepted v2 route initializes the viewfinder,
records six original encoded frames over a positive native duration, stops
into retained-clip review, discards the test recording through the real loss
question, returns to Photo/Video and reopens Video. The reopened black
viewfinder was checked after 2,000 settled device epochs and an exact complete
state load/resave comparison. There is no host-camera input.

This is a recorded Menu-based continuation with captured runtime settings and
explicit 2,000-instruction/four-tick future invocation allowances. It does not
establish a new uninterrupted cold boot, permanent album 3GP storage or playback.
The immediate Stop-review capture still shows the earlier Stop/timer image;
the native review's C handler draws the loss warning, and the reopened
viewfinder shows the correct Video/MMS and Record/Options controls.

## Operation

Use the [device launch instructions](README.md) and open **Photo/Video → Video**
with the physical menu controls. Wait for the native viewfinder before Record.
After recording, use the native left-soft **Stop** control. To follow the tested
route, press C from retained review, wait for the loss question, then Select to
discard the temporary recording. After the viewfinder returns, C exits to
Photo/Video and Select reopens Video.

Wait for each actual UI state before sending another contact; transitions can
take many host seconds. The recorded route discards its test clip. Permanent
album saving and general playback remain outside its acceptance scope.
[Photo camera](camera.md) separately documents still capture and JPEG review.

## Virtual stream and native encoding

The shared processor policy is
`ot756-virtual-camera-static-rgb565-yuv420-black-jpeg-v2` in
[camera.py](../../../src/ot756/camera.py). It supplies scalar blank-frame reads
through the native indexed bus, retaining the original consumer, converter,
encoder, file handling, controls and display operations. It does not write
guest pixels or LCD memory.

The [Photo transport reference](camera.md#native-transport-contract) defines
reply/event ownership, bounded windows and acknowledgments. Video preview uses
RGB565 output 0; recording switches to output 2, 128×96 planar 4:2:0:
12,288 Y=0 bytes and two 3,072-byte neutral chroma planes of value 128.
No preview/YUV raster is allocated by the virtual processor.

Original Record sets a pending-start byte. The next genuine preview callback
consumes it and switches command `20` to output 2 without a new command `22`.
The original restore path similarly switches back to RGB. V2 therefore arms
another preview only after full consumption and the final `FFFF`/`0505`
acknowledgment. Its 3,280-tick interval is approximately 100 ms of the declared
32,768-tick virtual counter. Unfinished metadata, reads, acknowledgments or a
link IRQ prevent the next frame. The cadence is virtual policy rather than
physical sensor calibration.

The first original encoded frame is a structurally complete 325-byte baseline
H.263 intra picture. A bounded parser reconstructs uniform near-black output,
Y=1 and Cb=Cr=128, from the black input. It is not evidence of a general codec
or of MPEG-4 coding inferred from a historical `.m4v` filename. See the
[first-frame and timing audit](video-encoder-frame.md).

The native frame-index row keeps encoded byte length separately from its
timestamp delta. Descriptor `03160B78+72` accumulates timestamp deltas, not bytes;
the first frame has delta zero by construction. The positive-duration trial
retains six frame rows. Stop follows the original retained-output branch and
publishes native review 136; its saved timestamp total is 1,211. These native
transitions establish a retained recording, while permanent container saving
and playback require separate evidence.

## Save states and validation

V2 archives carry a nullable `next_frame_ticks` deadline and exact camera/link
ownership grammar. A v1 archive cannot contain YUV configuration, YUV event or
command history, or a new deadline. An intact, fully consumed v1 preview may
adopt a future deadline without changing saved CPU, clocks, old fields or RAM.
Other old camera phases adopt none. Captured configuration and clock identities
remain required; see [Photo state rules](camera.md#save-states-and-validation).

The original Stop path can write zero to processor shadow selector `3F03` while
one owned preview metadata packet is queued. The bounded compatibility rule
admits that native zero store while preserving the packet, frame, clocks and
ownership; it does not allow nonzero values, active stream reads or arbitrary
queued work. Its implementation and archive checks are recorded with the
[Stop shadow evidence](video-camera-evidence.md#original-encoder-and-stop-shadow-boundary011013).

Focused policy and original-driver tests cover cadence, RGB→YUV→RGB switches,
neutral chroma, backpressure, reply/event ordering, stop and archive grammar.
The [Photo validation command](camera.md#save-states-and-validation) includes
the shared camera and Video state checks. An unset external image skips
firmware-dependent tests; focused checks do not establish a full regression.

The accepted saved route and its exact archive comparison are preserved in
[positive-duration recording and review](video-camera-evidence.md#positive-duration-recording-and-retained-review014017)
and [discard, exit and reopen](video-camera-evidence.md#retained-recording-discard-exit-and-reopen018019).
An independent [viewfinder exit/reopen route](video-camera-evidence.md#independent-final-policy-viewfinder-lifecycle015016)
checks the final policy without claiming retained recording. The historical v1
preview-only route, failures, observer mistakes, hashes and recorded test totals
remain in [Video camera evidence](video-camera-evidence.md); their frozen source
and profile scopes do not automatically validate later revisions.
