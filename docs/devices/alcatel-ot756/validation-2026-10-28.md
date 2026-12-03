# Deadline recovery, Camera and portable package validation

<a name="ot-756-checkpoint-closure-28-october-2026"></a>
<a name="trap-reporting-and-the-reported-deadline-read"></a>
<a name="implemented-and-checked"></a>
<a name="camera-follow-up-and-historical-stopping-point"></a>
<a name="deferred-validation-and-packaging"></a>
<a name="staged-release-follow-up-29-october"></a>
<a name="shared-image-layout-follow-up-29-october"></a>
<a name="shared-layout-and-photovideo-stream-package-29-october"></a>
<a name="current-photo-and-video-lifecycle-closure-29-october"></a>

## Passive deadline and trap reporting

The preserved user slot reproduces the disabled-18 timer failure at
the original LOW getter, PC `0x03B787FA`. Passive reads accept supported
width, backing and completed-program state, use the selected frame grid
and leave time and expiry ownership unchanged. The repaired replay
completes 2,000 epochs and 229 native reads, and its replacement archive
validates. Retained runtime traps flush to stderr and preserve native
pixels and recoverable controls. Duplicate error presentation is
suppressed until successful recovery.
[Deadline evidence](deadline-timer.md) · [Error behavior](runtime-errors-and-power.md)

## Timing comparisons

The corrected-clock lifecycle keeps cold-to-Home, saved Home-to-Menu
and physical Menu-to-off as distinct scopes. The retained legacy and
corrected Home-to-menu measurements apply the same physical controls to
different saved native histories. The comparison exposes workload costs,
without a matched whole-route speedup result. The accepted bounded
startup optimization and the rejected ready/array shortcut have their
own evidence.
[Lifecycle stages and measured comparison](clock-lifecycle-2026-10-27.md#isolated-timing-exposes-additional-host-cost) · [Host performance](performance.md)

## Photo, Video and shared layout

The shared missing-image path follows the original no-image branch
while preserving RAM, IRQs, clocks and vectors. The preserved
pre-failure source reaches settled Home, Menu and Back. A native
magenta placeholder remains visible where the image is missing.
[Shared image-layout evidence](shared-image-widget-layout.md)

| Route | Verified native result |
| --- | --- |
| Photo | Initializes, captures its 246-byte black JPEG through the native file API, displays and cleans up the native JPEG session, discards to Photo/Video and physically reopens to a settled preview. Exact replacement retains all 52 saved blobs. |
| Video | Records six native H.263 frames with positive duration, physically stops into retained-clip review, discards to the parent, and physically reopens to a settled preview. Exact replacement retains all 52 saved blobs. |

Both routes use deterministic virtual camera input. Physical sensor
behavior, durable album storage and general playback require separate
evidence.
[Photo evidence](camera.md) · [Video evidence](video-camera.md)

## Portable package scope

The staged Windows release from source `8e3e3ce` includes the shared
image-layout guard, camera v2, saved preview deadlines and the
shadow-zero store repair. The runtime self-test passes, and a
one-epoch smoke run with the external image reaches its expected
budget boundary and selects both Camera and image-layout policies.
The portable executable SHA-256 is
`bb6daf0a18bf4c8725f50f21058abe0203b652895d12cff3a82a8fdd4a593353`.
Compiled modules remain identical when the package documentation is
synchronized. These checks establish package startup for that build.
The saved native Photo and Video routes have their independent scope.
[Build and packaging procedure](../../shared/build-packages.md)
