# OT-756 checkpoint closure, 28 October 2026

The earlier end-of-day stop preserved corrected clocks, startup/shutdown repairs
and native Camera initialization/JPEG save. The subsequent follow-up adds
immediate console trap reporting, passive deadline-counter reads and native
black-JPEG review/cleanup. The 28–29 October follow-up proves normal Back exit
to Photo/Video and physical reopen with 2,000 settled epochs. Reopened-viewfinder
LCD composition remains limited. The subsequent [shared image-widget repair](shared-image-widget-layout.md) prevents the separate NULL-descriptor vector corruption and passes settled Home/Menu/Back. Its native absent-image placeholder and stop/release timeout remain documented.
The final fresh-Home
check and configured full regression remain deferred. Focused passes are not a
full-suite pass.

## Trap reporting and the reported deadline read

Retained window errors now flush their full text to console stderr independently
of trace settings. The UI notice, paused guest, recoverable Reset/load controls
and original LCD image remain. Consecutive duplicate presentation errors are
suppressed, while the same trap after successful recovery prints again. The
final integrated stopped-window/native-error selection passes41 checks with
external firmware and no skips; see [runtime errors](runtime-errors-and-power.md).

The exact reported `disabled18` failure occurs at native getter03B787FA reading
the low deadline word, rather than configuration604C. Counter reads now accept
any caller and blacklist malformed widths, unfinished programming and foreign
or uninitialized backing. The remaining count uses the existing selected frame
grid; reads do not advance time or acknowledge expiry. All103 distinct selected
deadline checks pass after overlapping focused selections, with external
firmware and no skips. The same preserved user slot reproduces the old failure
after423 epochs, then completes2,000 repaired epochs and229 native getter reads
without a trap. Its replacement archive validates. Original user slots and
saved timing remain unchanged; [the full evidence](deadline-timer.md) pins both
replays and the archive hashes.

## Implemented and checked

- Runtime defaults use `counter32768`, `instruction-budget`, quantum2000 and
  four raw ticks per epoch. `--legacy-clock` restores all four legacy settings;
  explicit quantum overrides still win. The adoption selection passes146 checks
  without skips. Old profiles and archive clocks are never silently retimed.
- The startup NOR-tail regression, IRQ logger/timer boundaries and three
  separately audited lifecycle stages retain their
  [recorded evidence](clock-lifecycle-2026-10-27.md). Menu-to-shutdown completes
  native POWER_OFF with stopped-state, durable-NOR and archive checks. The
  historical fresh Home has4473 safe samples, below its8001-sample stability
  criterion; no uninterrupted final-tree cold cycle is claimed.
- The early unsupported-stack R10 guard and bounded Main-task busy cycles remain
  implemented. The additional ready/array shortcut was rejected and reverted
  after its slower full-menu measurement. Corrected Home-to-menu host latency
  remains high; [the measured comparison](clock-lifecycle-2026-10-27.md#isolated-timing-exposes-additional-host-cost)
  uses identical physical inputs but different saved native histories and does
  not establish a whole-route speedup.
- Auto-scale chooses the largest fitting integer size using the work area and
  decorations. Its host probe selects3× rather than2×, with162 focused passes
  and no skips.

The external OT-756 image SHA-256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Firmware, reference inputs, checkpoints, NVRAM and generated output remain
outside commits. Native MIDI investigation remains cancelled.

## Camera follow-up and historical stopping point

The [virtual policy](camera.md) uses RGB565 zero preview bytes, a reused bounded
window and six immutable black JPEGs. No host camera, repeated raster allocation
or recurring accepted-preview redraw is introduced. Original requests, later
epoch completion, IRQ10, native reads, sequence ACKs and responses still execute.

The catalog-only JPEG service retains original file/RAM-source callbacks,
native memory pools, black scanline output and real cleanup callbacks. Its v2
reset/abort contract accepts the original header-only generic image close;
it frees the native image pool without falsely completing a decode. Exact v1
identities, raw sessions and legacy finished-history records remain loadable.
The final v2 selections pass55 import/source/output checks and54 state/provenance
checks with no skips. Earlier focused failures, repairs and overlapping counts
remain in [camera.md](camera.md).

Native stages015/017/019 execute initialization, successful JPEG save, original
file-header reads, all 128 rendered black rows and native abort/destructor
cleanup. The settled native LCD has a black image region, replacing the stale
Photo/Video list. Short Deny/End delivers the native root exit, original camera
exit return0 and application teardown, reaching Home28/root11. C in review
instead opens the native image-loss confirmation; its cancellation is not an
application exit. The normal exit route instead confirms loss of the temporary
test shot with Select, resumes viewfinder121, then uses C to return to the actual
Photo/Video parent266/root82. Physical Select reinitializes Camera and consumes
a complete new blank preview. Native025/026 prove that route; album-save
durability is not claimed. Native026 reaches the closed parent at Q101903/T407612,
reopens at Q104304/T417216 and retains preview through Q106304/T425216 after
2,000 further epochs. It completes 4,661,889 instructions with no guest fault.
Native027 then replaces/resaves the settled state with exact CPU/banks/CP15,
adapter, graph, memory and all 51 blobs, without guest work or contacts.

The final camera buffer contains 16,384 black RGB565 pixels and the foreground
has 16,256 transparent F81F pixels, but the reopened LCD retains the Photo/Video
menu. The captured photo's native black rendering is proven; visible reopened
viewfinder composition remains unaccepted. No recurring preview or host overlay
is introduced to hide that limit.

Clean post-render, Photo/Video-parent, reopened and immediate Home archives are
retained. Separately, short Deny's later Home redraw changes low-vector bytes
before stable Home is established. The exact first-writer proof and a no-input control reproduce
the same null widget-parent stores; Select is not causal. The native multimedia
singleton cleanup and ownership remain under investigation.
No failed guest CPU is adopted. These are saved-route stages, not an
uninterrupted final-tree cold boot/lifecycle or a full regression result.

The no-input023 control begins from the exact healthy immediate-Home archive
at Q99498/T397992, SHA-256
`5437df5532c076be685c537310796fe3d4c49a2cb9a8caf24d135bce4ae902c0`.
At Q99975 original E58900/E58914 store71276FC2/72C6F04A to addresses18/1C
through a null widget parent. Q99976/T399904 stops at PC03B63A70, LR03B6307F,
SP00036B50, after478 ordinary epochs and616,213 completed instructions. Its
report, full CPU, RAM and passive writer evidence remain under ignored
`camera-draft-20261026/camera-jpeg-review-exit-reopen-native-023/`. The singleton
already exists in the pre-camera012 checkpoints. A separate024 cleanup trace
sees no release attempt and confirms the native service busy byte is0; no busy
return, JPEG allocation leak or memory-import return defect is established.

The earlier trial014 result below retains its original pre-JPEG-service scope.

ExternalLinkv2 fixes reset-mode readiness at the actual native63 response;
v3 accepts the original idle mode1 zero-shadow store without new storage or
readback. The v3 state selection passes66 checks without failures/skips. Its
22 new protocol cases pass, and45 retained Camera/reset/mode cases pass in the
preceding selection. Initial fixture failures and a misconfigured state run
with34 skips remain documented; the configured reruns supersede them.

Native trial014 uses frozen025 from source commit8123d0d and the same healthy
Photo/Video checkpoint, repeating only its final opening Select. Original
initialization, CONTROL121 publication and complete32768-byte black preview
consumption pass. Physical capture reaches the native file API with bytes equal
to the virtual JPEG, returns0, and executes its original busy-clear store and
caller return. Healthy open and post-capture checkpoints are preserved.

Its next transition failed at Q96573/T386292 on ARM fetch040076E4, through the
then-unsupported JPEG ROM-library path. That trial did not accept exit or reopen. The failed
CPU is not saved or resumed. Preview data reaches the native128×128 framebuffer
at03199024, and LCD writes increase, but the captured display retains the
Photo/Video list. Visible viewfinder output was unresolved at that checkpoint;
an absent external overlay was not established. Later native JPEG/render stages
above supersede that display limit without a host overlay.

The exact failure evidence SHA-256 is
`9304c18d326c8cdc84787cca97ca38dd867275e0fc95b7b73b286d62eb3c1876`.
See camera.md for full chronology, work counters and ignored evidence paths.

## Deferred validation and packaging

All three available external firmware images, native hooks, VOX/LCD/clock
helpers and FFmpeg/ffprobe are present. The input/import audit executes no guest
and collects no tests. The prepared final full-suite command has no test filters;
its actual failures and skips remain unknown because it was not launched.
The final fresh-Home check and full suite are deferred by the end-of-day stop.

The earlier end-of-day packages built successfully into `dist/w5200emu-debug` and
`dist/w5200emu-release` folders. Each staged and installed runtime self-test
passes, checking native execution, copying and the bundled VOX decoder. These
checks do not boot the external handset firmware or replace the full suite.
The builder merges generated files while preserving unrelated user files.

The debug executable SHA-256 is
`0b1b85ebb99d9c280ba623540868145a66f98b472d037b99ab65cde6f214c590`;
release is
`85541f9a71428b2720266701f5f093a1a96a33bfe0c4d23caf8ebefa8fa254f3`.
Build manifests are `build/package-staging/latest-debug.json` and
`latest-release.json`; logs are
`artifacts/shared/ot756-port/{debug,release}-package-build-20261028-001.log`.
Final evidence documentation and capability prose are synchronized into both
packages, with the runtime self-tests repeated after that synchronization.

## Staged release follow-up, 29 October

The updated release builds with `scripts/build.ps1 release -NoInstall`, keeping
the installed executable, open run and original phone data untouched. Its
compiled source is93b46dd, including the concurrent LG storage-default change;
the Python sources are unchanged through457f108. Final README/device/status
and Camera evidence match457f108 byte for byte in the package. This packaging
record is copied afterward without changing executable code.

The staged runtime self-test passes after metadata synchronization. A separate
one-epoch run with the external OT-756 image loads JPEG policyv2 and ends at the
expected `budget_exhausted`/exit2 boundary. That smoke check does not establish
complete boot, Camera acceptance or a full regression result; the native stages
above provide their own acceptance evidence.

The complete portable package remains under ignored
`build/package-staging/release-602704dbc4e64ebe8fc020a051d49019/dist/w5200emu-release/`.
Its executable SHA-256 is
`51c536ac9ca49c1fb72060f19523122b9587ff85b1a261bbf53bf72056fc368a`.
The build, final self-test and smoke logs are under
`artifacts/shared/ot756-port/`, named
`virtual-camera-release-build-20261029-003.log`,
`virtual-camera-release-final-selftest-20261029.log` and
`virtual-camera-package-smoke-final-20261029.log`.
`virtual-camera-release-closure-final-20261029.json` pins those logs, compiled
module hashes and synchronized metadata; its SHA-256 is
`73fd525c390f8405523551bbaf96bf50b438120402116e4c456aa42d07fda5be`.
Full regression remains deferred and native MIDI investigation remains cancelled.

## Shared image-layout follow-up, 29 October

The original failure records023–024 above remain unchanged. The shared
[image-layout policy](shared-image-widget-layout.md) now directs a NULL local
image descriptor to the original helper's no-image branch, independently of
the calling application. It preserves the captured context, remaining native
widget logic, guest memory, IRQ state and clocks. A valid descriptor continues
through original image layout.

Native033 starts from the exact pre-failure Home source and completes Home,
physical Menu and physical C/Back to Home, each followed by2,000 ordinary
settled epochs. Both guard uses preserve all architectural state except PC,
all writable-RAM hashes, ownership, IRQ and clock state. ARM vectors remain
intact; native controls operate. Native035 replaces and resaves its final
archive with exact CPU, adapter, identity, graph and all51 blobs. The native
absent-image region is a magenta placeholder; wallpaper recovery and the
underlying stop/release timeout are separate unresolved scopes. The focused
helper cases and archive checks are recorded in the linked evidence. Full
regression remains deferred and native MIDI remains cancelled.

## Shared-layout and Photo/Video stream package, 29 October

A new portable release builds from8e3e3ce with
`scripts/build.ps1 release -NoInstall`. It includes the shared NULL-image
layout guard, camera policyv2, saved preview deadlines and the pure shadow-zero
store repair. The runtime self-test passes. A separate one-epoch external-image
smoke run reports the expected `budget_exhausted`/exit2 and confirms both the
new camera policy and shared-layout policy. This establishes package loading,
not full boot or Photo/Video application acceptance.

The package is
`build/package-staging/release-47fc317f251f40d5bec3f818c80b99a1/dist/w5200emu-release/`.
Executable SHA-256 is
`bb6daf0a18bf4c8725f50f21058abe0203b652895d12cff3a82a8fdd4a593353`.
Logs and the source/module fingerprint record are under
`artifacts/shared/ot756-port/`, named
`photo-video-home-release-build-20261029-001.log`,
`photo-video-home-package-smoke-20261029-001.log` and
`photo-video-home-release-closure-20261029-001.json`. This build does not install
over the open run or original phone data. Native continuation and final
metadata evidence retain their separate source scopes. Full regression stays
deferred and native MIDI investigation stays cancelled.

## Current Photo and Video lifecycle closure, 29 October

The current virtual camera policy supplies deterministic blank input to both
native applications. [Photo038/039](camera.md) initializes from the clean saved
Menu, captures its246-byte black JPEG through the native file API, renders and
cleans up its native JPEG sessions, confirms discard, exits to the real
Photo/Video parent and physically reopens Camera121. AtQ57518/T622968 its new
preview has settled for2,000 epochs, with visible native black Camera UI and
no Trap. The zero-work replacement compares full CPU, adapter, identity, graph,
memory descriptors, clocks and all52 blob byte strings exactly.

[Video014/017/019](video-camera.md) records six native H.263 frames with positive
native duration, physically stops into retained-clip review136, displays the
original loss question, confirms discard, exits to Photo/Video and physically
reopens Video131. It settles for2,000 further epochs atQ65633/T655428. Its
zero-work replacement preserves CPU, adapter, identity, graph, memory, clocks
and all52 blobs. The earlier015/015b/016 normal Video exit/reopen also has its
own final-policy proof and exact51-blob replacement. Album-save durability and
general playback remain separate from these temporary-capture/discard routes.

The final native reports remain under ignored
`camera-draft-20261026/photo-v2-native-039-20261029/report.json`, SHA-256
`9af996fe8af716e6a8fb3a7a83fa4bb69e8a83559d70faf3a15f2db16a3ccfb7`, and
`camera-draft-20261026/video-native-019-20261029/report.json`, SHA-256
`9d98e671207012072e3c3c478d3ae07292349414d8558bf573b2dc4e04aa60c6`.
The linked device evidence preserves source/profile identities, native controls,
intermediate checkpoints and earlier host-observer failures without resuming
failed terminals. These are native saved continuations, not an uninterrupted
cold run or full regression. Native MIDI investigation remains cancelled.

The portable package above now carries the completed current Photo/Video and
shared-layout documentation. Its325 tracked README/device/document files were
copied and compared byte for byte, with compiled modules unchanged since8e3e3ce.
The runtime self-test passes again after that metadata synchronization. The
final log is `photo-video-home-release-final-selftest-20261029-001.log` under
`artifacts/shared/ot756-port/`; the accompanying
`photo-video-home-release-closure-20261029-001.json` pins the executable,
source-module hashes, final metadata revision/hashes and all validation logs.
This packaging-record paragraph is copied afterward without changing runtime
code. The installed executable and open phone remain untouched.
