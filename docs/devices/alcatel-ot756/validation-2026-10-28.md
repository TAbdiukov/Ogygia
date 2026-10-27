# OT-756 checkpoint closure, 28 October 2026

Work stopped at the user's end-of-day request. Corrected clocks, startup and
shutdown repairs are committed; the minimal Camera reaches initialization and
a successful native JPEG save. Camera application exit/reopen remain blocked.
The final fresh-Home check and configured full regression were not run before
this stop. Focused passes are not a full-suite pass.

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

## Camera result and remaining blocker

The [virtual policy](camera.md) uses RGB565 zero preview bytes, a reused bounded
window and six immutable black JPEGs. No host camera, repeated raster allocation
or recurring accepted-preview redraw is introduced. Original requests, later
epoch completion, IRQ10, native reads, sequence ACKs and responses still execute.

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

The next transition fails at Q96573/T386292 on ARM fetch040076E4, through the
unsupported JPEG ROM-library path. Exit and reopen are not accepted. The failed
CPU is not saved or resumed. Preview data reaches the native128×128 framebuffer
at03199024, and LCD writes increase, but the captured display retains the
Photo/Video list. Visible viewfinder output and the layer-composition cause
remain unresolved; an absent external overlay has not been established.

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
