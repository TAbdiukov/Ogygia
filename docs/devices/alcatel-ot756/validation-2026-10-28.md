# OT-756 checkpoint closure, 28 October 2026

The earlier end-of-day stop preserved corrected clocks, startup/shutdown repairs
and native Camera initialization/JPEG save. The subsequent follow-up adds
immediate console trap reporting, passive deadline-counter reads and native
black-JPEG review/cleanup. The 28–29 October follow-up proves normal Back exit
to Photo/Video and physical reopen with 2,000 settled epochs. Reopened-viewfinder
LCD composition and the separate Deny-to-Home null-widget redraw remain limited.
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

Both packages build successfully into the standard `dist/w5200emu-debug` and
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
