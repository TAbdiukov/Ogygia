# Native post-logo animation

## Confirmed result and scope

The external ALNL1 unlocked image produces a second native 128×128 transfer
after its startup logo. All **16,384 pixels** equal frame 0 of its selected
five-frame GIF. This confirms firmware image decoding and a full native display
refresh. It does not establish Home, a completed startup animation, physical
display timing, or a host-key UI transition.

The first animation frame contains enlarged-looking gray glyph fragments on
black. That appearance comes from the supplied animation itself. The hypothesis
that this capture was caused by host scaling, cropping, stride or RGB565
interpretation is **DISPROVED for this transfer**. A separate font-test renderer
is also unnecessary to explain the pixels: the entire frame matches the GIF.
The animation's intended title or eventual screen remains **UNKNOWN**.

## External evidence

The captured boundary is
`cold-unlocked-runtime-debug-20261103/first-post-logo-transfer-checkpoint` under
the external runtime directory. Its `diagnostic.json` SHA-256 is
`501e24476744e71d48a1eeea0e4f96c5c0b9e8e02e9f22a312e196d02dfa6706`.
The composed external firmware SHA-256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.

At CPU instruction 179,683,229, PC `081A2AD4` is immediately after the native LCD
transfer store at `081A2AD2`. Two transfers have completed and no native key event
has been recorded. The second descriptor selects layer 0, control 0, RGB565 source
`00059CE0`, dimensions 128×128, stride 256, full source/destination ROI 0..127,
and a matching panel window. The configured coordinate bias remains 128.

The saved native idle image ID is `3449` at MMI stack halfword `00029428`.
Ordinary RAM `0004A588` points to the external resource at `082A53B4`. Its eight-byte
native header describes type 3, an encoded payload of 15,623 bytes and dimensions
128×128. The payload begins `GIF89a`. An independent Pillow decode finds five
frames with encoded delays 200, 200, 200, 200, 1000 ms. These are asset metadata,
not proof of emulated or physical playback timing.

Two separate checks confirm the projection:

1. Independent GIF frame 0 decoding and RGB888-to-RGB565 quantization produce
   exactly the captured framebuffer and `last-frame.rgb565`, byte for byte.
2. Feeding the actual captured LCD descriptors, panel-command history and RAM
   into the existing `LCDFrameCapture` reproduces those same pixels and the
   exported `frame-000002.png`; no scaling or cropping is applied.

The independent asset decode, native source and projected canvas share SHA-256
`f4fd860846ed9a2a665cd61e13477c834ba1c11d5fb45f6e423cb9a369413a06`.

## Native producer provenance

Actual saved MMI returns confirm this executed chain:

`08031F7F` dispatcher return → `080685FC` first idle-image visit →
`08068694` call to `0803B4CC` → `0803B520` full-rectangle refresh callback →
current callback `080561B1` → native display path → LCD store `081A2AD2`.

The first-visit flag at `000733A4` is 1 in the capture. The idle routine reads
NVRAM image ID 37, resolves and centers it through `080C0528`, then draws it through
`0803B4CC`. Both ordinary dimension globals `000066EC/000066F0` contain 128.
The image renderer is `081251C4 → 081CFC5C`; the refresh callback receives
rectangle (0,0,127,127). The outer native structure is supported by the original
reference C `sub_681D8` lines 124302–124351 and `sub_3B238` lines 79680–79693.
Several C callback targets and folded values are corrupt; the executed raw code,
captured stack and current RAM pointers are authoritative.

## Later native animation advancement

The fresh input-disabled request-observer run reaches the initial playback
poll with a genuine continuously observed token. Following the separately
approved [single virtual reply](virtual-initial-playback-ack-candidate.md),
controlled execution advances to native frame4 at CPU187,456,729. Every pixel
equals encoded GIF frame1, rather than the earlier frame0. Its raw SHA256 is
`6924f232084d4f83c6939d921680abcf514b381316f1dbf4d93cc51879d8341c`.
The complete external `approved-reply-to-frame4-checkpoint` under
`cold-unlocked-playback-observer-20261103` has diagnostic SHA256
`ca916a8b46a97d0839cf3bc08fee6c417e8557f0a3e26b2780dd81b612d0e84a`.
The renderer and LCD projection remain unchanged. This extends the earlier
single-image evidence to actual animation advancement. Full completion,
physical display timing, Home and a host-key transition remain separate claims.

Native frames5/6/7 subsequently match encoded GIF frames2/3/4. All five
distinct encoded frames have therefore been rendered by the unchanged native
decoder and LCD path; the final frame arrives at CPU192,626,937. The external
run retains each PNG and a complete `native-animation-last-encoded-frame-checkpoint`.
Rendering the last encoded frame does not establish the later animation
completion callback or Home. A separate regression compares every pixel of
native captures2..7 with the independently decoded asset frames.

Later controlled execution visits the native completion callback and cached
startup-indication replay, then renders [no-SIM standby](no-sim-standby.md).
An independent normal-profile cold run reproduces that application screen.
This later evidence extends the animation checkpoint; physical timing,
SIM-present idle and a physical-key visible transition remain unverified.

## Regression and reproduction

Keep both firmware and captures external. Set `OT208_UNLOCKED_FIRMWARE` to the
supported ALNL1 scatter package and `OT208_POST_LOGO_CHECKPOINT` to the captured
directory above, then run:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_ot208_post_logo_animation.py tests/test_ot208_display.py
```

The regression checks the exact external image/capture identities, resource
dimensions/frame count/delays, every framebuffer pixel, actual LCD projection,
PNG export and captured idle call chain. It neither executes guest code nor
supplies new hardware inputs. Unset external inputs are explicit skips; missing
or mismatched configured inputs fail. No image bytes or runtime captures are
bundled in the repository.

Validation on 2026-11-03 with both external inputs configured: **43 passed**
(3 animation/capture checks and 40 existing display checks), no skips or failures.
