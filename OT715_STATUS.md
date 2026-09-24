# OT-715 status

Updated 2026-09-24. Original reset, OS initialization, 38 RTOS task contexts,
scheduling and timer/keypad IRQs execute. **A recognizable original Alcatel
startup screen is demonstrated in a retained-guest diagnostic continuation.
An interactive menu or game has not yet been demonstrated.** Compatibility HLE is enabled by default
only for OT-715; LG and generic CPU production code are unchanged by this work.

## Boot progress and current boundary

The latest real-reset run reaches tick7480 and 422 native context switches.
Both bounded radio omissions execute and the former20/B801 failure is passed.
The previously stalled action countdown now fires through source-zero bit2;
the original action collector, dispatcher and completion callback execute.
The DSP resource setup completes without an invented reply, and two bounded
selector responses pass through original RX parsing and callbacks. Native
event1916 restores event set1005 and releases queued sound-service work.
Original sound routing and mode10/11 parameter reads now execute using guarded
provisional factory data. The native five-word035E/0243 batch completes as a
silent delayed transfer, with the correct two-command0102 publish strobe.
Fourteen DSP transactions complete through the original queues and timers.

Missing field **1401** now has an explicitly invalid 64-byte virtual block.
Original code checks its checksum, follows its own failure branch and builds
eight default zero words. A real-reset run verifies all 17 getters, 63 checksum
reads, 16 indexed pointers and eight stores without changing guest results.
The following completed reset also passes clock client **8** at `03C02482`
through its guarded mapping to provisional class1. Original activation then
stages thirteen DSP halfwords: `013A`, the eleven-word `0B37` factory packet,
and `0115`. The fresh reset publishes that exact batch at tick7427 with a
three-command0103 strobe and completes it silently at7429. This remains
provisional offline behavior, with no invented RX packet; the block's physical
meaning remains unknown. Native code also consumes field100E at7428 and follows
the guarded already-inactive optional-feature branch. Its provisional bit11
is not a recovered factory setting.

The previous blocker was a malformed outgoing queue at0309813C: a
two-word packet and a null-pointer descriptor with length240, totaling242 words.
Fresh tracing identifies both uninitialized radio-resource consumers:137EE
reads2117 through null global03098630, while1610E reads2009 through030959D8.
The original127-word window allocator rejects this request and reports fatal
error20/B801 at7448. A bounded offline policy now omits only those two
uninitialized radio operations, preserving original dirty flags, stack handling,
callback bookkeeping and cleanup. A fresh reset confirms both omissions once.
Neither queue contents nor the native allocation error are patched. This evidence
does not establish a missing DSP reply as the cause.

That first reset next reached clock client6 at03C02482. Its raw activation-index5
mapping is now supplied with guarded provisional class1, alongside client8.
A subsequent clean reset confirms client6 and both prior omissions, with no
native CPU/RAM edits and unchanged protected NOR. It next stops
at7480/00006022 on the DSP batch
`0437,0001,1CBA,0000,04F5,1458,0000,00FF`. This is now a guarded, one-use
silent stream transport: raw upstream callers identify original .SEQ sound
playback, not a network operation. Diagnostic publication at7480 completes
at7482, then original action6 reaches the next packet `0225,0003` at7512.
That control transfer now completes at7514 using its original state3/action7
context and one-use authorization. At7536/431 context switches, original serial initialization reaches the
A800 port. Its scoped offline idle/configuration model now passes the bit3
poll and retains original control79, divisor0029 and line-control70. No
TX/RX, IRQ or received input is invented. The next native getter stops on
missing baud-selector field131E; a typed setting is being implemented.
No B5/B7 playback lifecycle response has been synthesized. A clean reset
with both stream transfers is now running.

The diagnostic continuation reaches5700 GUI stores and transfers all15,000
LCD pixels. Its 100x150 frame shows an Alcatel phone and www.alcatel.com.
Packed LCD SHA256 is
`d55ef02e12b6974cf736e859e01150a875c6805a446e9672b696cb2eb07df558`.
The earlier3378-store partial frame was blank. Native menu/key consumption
remains unproven; a startup image is not an interactive-boot claim.
The earlier 12,000-quantum run without a trap was stalled behind the missing
action timer; it did not establish equivalent progress.

Furthest visually verified diagnostic milestone: **MILESTONE_RECOGNIZABLE_FRAME**.
The current automatic observer records **MILESTONE_FIRST_FRAMEBUFFER_WRITE**;
recognition is based on the captured original startup image, not a nonblank
pixel heuristic. An earlier
startup path reached 3800 native GUI stores and all 15,000 LCD pixels; both
decoded captures matched and were blank white. That was a shutdown path caused
by releasing the automatic power contact too early, not a successful UI boot.
The native check and shutdown remain intact; only host contact timing changed.

Strict diagnostics (`--no-factory-resource-fallback`) still stop at the erased
resource record 03FFE014 for tag 10.

## Implemented hardware and documented deviations

- Separate raw loader, vectors, executable aliases and provisional low-RAM
  remap; original instructions perform scatter loading and RTOS initialization.
- IRQ controller, compare timers, free-running/frame timebases, native software
  timers, the independent 18-bit action countdown and idle/wake. Pending interrupts follow the original outer gate load.
- Real keypad matrix and IRQ2, automatic startup contact, and passive observation
  of native Select/Down consumption. `--no-auto-power-on` disables the contact.
- LCD command/GRAM backend and observer of the owned native 3800-byte 100x150
  GUI allocation; the separate 160x104 candidate surface is retained.
- NOR command/status lifecycle, delayed completion and atomic sparse saves.
  Writes are confined to fifteen 64-KiB data sectors 03A00000..03AF0000;
  firmware code and resources remain protected.
- Default HLE supplies guarded missing factory resources, virtual battery/ID
  ADC inputs, a sixfold virtual CPU clock selector, silent audio/output setup,
  bounded serial/power handshakes and delayed offline DSP identity, diagnostic,
  resource, selector and silent audio-configuration transactions. Missing
  sound fields1706/1702/1700 are limited to the observed channel/modes; signed
  parameter authorization belongs to one successful native queue copy and
  remains correct across wrap and delayed completion. Original
  self-tests, queues, timer completion and callbacks execute.
  The exact initial activation batch also has a provisional delayed transport
  model, with one-use native factory-generation authorization and no invented RX.
  The subsequent eight-word sound-stream setup also completes silently, using
  exact native sources and one-use authorization; later audio lifecycle remains
  an explicit boundary.
- A one-use offline-radio exception omits the two uninitialized2117/2009 packet
  tails in the observed first sleep callback. It invents no resource, command,
  reply or success result; nonnull resource pointers keep their original path.
- The explicit virtual flash query personality 20:A0 exposes opaque identity
  `OT715EMU00000001`. Physical chip/OTP and geometry are unknown; this identity
  grants no write permission and replaces no downstream firmware comparison.
- Narrow compatibility rules preserve already-zero resources 5102/5103 during
  native writability checks and handle evidenced packed resource byte loads.
  Missing1401 is represented as invalid so original checksum-failure defaults
  run; no valid calibration or corresponding DSP reply is fabricated.
  Unknown fields, commands and hardware accesses remain diagnostic boundaries.

No GUI, application, scheduler, exception, IRQ or flash-status HLE is used.
Physical clock frequencies, calibration, modem/DSP execution and warm-reset
retention remain unresolved. Timing is instruction-slice based, not cycle exact.

## Validation and next work

Both91f27aa executables pass runtime self-tests, default-HLE original reset
through1300 quanta, strict OT startup/original-resource-blocker checks and LG400
boot/display/input checks. The bounded default runs each complete five DSP
transactions and three replies. All 15 LG milestones pass with two
key callbacks and unchanged frame SHA256
`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`.
Both clean staged packages pass audits; all five protected installed user files
remain unchanged. External firmware/reference inputs are not bundled. Canonical
installed distributions contain user inputs and are not treated as clean staging
directories. The longer run through both radio omissions to clock client6 is
source validation, not a packaged full-boot claim. The current binaries precede
the client6 extension.

The factory/sound/resource/mailbox suite has 229 passes, including original
queue success/full cases and packet producers on both backends. Earlier
validation includes eight original selector-parser cases, timer/action tests,
original-reset integration, and 219 generic CPU checks. These suites overlap and
are not a combined full-suite count. External native routines were exercised
on both hook backends; no skipped check is counted as a pass.
The subsequent activation-clock/factory/clock/boot selection has 140 passes,
including 17 new native activation-clock checks. Fresh source LG400 validation
also retains all 15 milestones, two keys and the same frame hash.
The latest combined factory, sound, activation transport and guard suite has
298 passes with no skips. The initial-activation transport is included in the
current binaries. Their package/runtime checks remain bounded as described above.
Eight further original-instruction checks pass on both hook backends for the TX
allocator's remaining capacity and unchanged counters on failure. They reproduce
the 242-word error without any MMIO read or fabricated acknowledgement.
The subsequent offline-radio, allocator, activation/guard, reset, machine and
factory selection passes238 tests with no skips, including38 new radio-omission
checks. Its full reset passes the formerB801 boundary. The client6 extension
passes65 clock checks with no skips, including native mixed-client reference
counts on both backends. Independent LG400 source validation retains all15
milestones, two keys and the same frame hash; generic/LG production code is
unchanged against c1dec06.

The integrated DSP, stream/control, guard, sleep, allocator, clock, audio,
factory-block and selector selection passes **436 tests with no skips** using
the external image. This includes the new original packet-producer checks and
rejection of altered sources/context, premature completion and replay.

The A800 serial/machine selection passes25 tests with no skips, including
the original poll, strict-mode rejection and separation from A000/C300.

Next: provide the guarded131E baud selector, validate the stream path from
reset, then continue toward an interactive menu.
See the [work handoff](docs/ot715-resume.md),
[action timer](docs/ot715-action-timer.md),
[DSP configuration evidence](docs/ot715-dsp-resource-setup.md),
[sound resource evidence](docs/ot715-sound-resources.md),
[factory checksum fallback](docs/ot715-dsp-factory-block.md),
[activation clock](docs/ot715-activation-clock.md),
[DSP activation](docs/ot715-dsp-activation.md),
[sound stream](docs/ot715-dsp-stream.md),
[A800 serial](docs/ot715-async-serial.md),
[offline radio sleep](docs/ot715-offline-radio-sleep.md),
[startup](docs/ot715-startup-power.md), [flash](docs/ot715-flash.md),
[display](docs/ot715-display-input.md) and [keys](docs/ot715-ui-keys.md).
