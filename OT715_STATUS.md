# OT-715 status

Updated 2026-09-24. Original reset, OS initialization, 38 RTOS task contexts,
scheduling and timer/keypad IRQs execute. **No recognizable UI, interactive
menu or game has been demonstrated.** Compatibility HLE is enabled by default
only for OT-715; LG and generic CPU production code are unchanged by this work.

## Boot progress and current boundary

The latest real-reset run reaches tick7427 and 409 native context switches.
The previously stalled action countdown now fires through source-zero bit2;
the original action collector, dispatcher and completion callback execute.
The DSP resource setup completes without an invented reply, and two bounded
selector responses pass through original RX parsing and callbacks. Native
event1916 restores event set1005 and releases queued sound-service work.
Original sound routing and mode10/11 parameter reads now execute using guarded
provisional factory data. The native five-word035E/0243 batch completes as a
silent delayed transfer, with the correct two-command0102 publish strobe.
Thirteen DSP transactions complete through the original queues and timers.

Missing field **1401** now has an explicitly invalid 64-byte virtual block.
Original code checks its checksum, follows its own failure branch and builds
eight default zero words. A real-reset run verifies all 17 getters, 63 checksum
reads, 16 indexed pointers and eight stores without changing guest results.
The following completed reset also passes clock client **8** at `03C02482`
through its guarded mapping to provisional class1. Original activation then
stages thirteen DSP halfwords: `013A`, the eleven-word `0B37` factory packet,
and `0115`. Its header at `00006022` is the latest verified boundary.
The implementation now accepts that exact batch with a three-command0103
strobe and delayed silent completion. This is provisional offline behavior;
298 focused checks pass, while a fresh reset is testing the continuation.
The block's physical meaning remains unknown. Field100E has a
guarded, isolated-test-verified optional-feature adapter, but the latest full
reset has not yet consumed it; its provisional bit11 must not be described as
a recovered factory setting.
This run has no GUI pixel writes or LCD frame. The owned 100x150 allocation is
recognized, but a recognizable UI and native key consumption remain unproven.
The earlier 12,000-quantum run without a trap was stalled behind the missing
action timer; it did not establish equivalent progress.

Furthest historical milestone: **MILESTONE_FIRST_FRAMEBUFFER_WRITE**. An earlier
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

Both5ca7cb4 executables pass runtime self-tests, default-HLE original reset
through action expiry/selector RX, strict OT startup/original-resource-blocker
checks and LG400 boot/display/input checks. All 15 LG milestones pass with two
key callbacks and unchanged frame SHA256
`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`.
Both clean packages pass audits; all five protected installed user files remain
unchanged. External firmware/reference inputs are not bundled. The longer
run to field1401 is source validation, not a packaged full-boot claim.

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
298 passes with no skips. The initial-activation transport addition is newer
than those packaged5ca7cb4 checks and is being validated separately.

Next: verify the activation transfer in a fresh reset, then continue native service replies
and view initialization, and verify100E if execution reaches that consumer.
See the [work handoff](docs/ot715-resume.md),
[action timer](docs/ot715-action-timer.md),
[DSP configuration evidence](docs/ot715-dsp-resource-setup.md),
[sound resource evidence](docs/ot715-sound-resources.md),
[factory checksum fallback](docs/ot715-dsp-factory-block.md),
[activation clock](docs/ot715-activation-clock.md),
[DSP activation](docs/ot715-dsp-activation.md),
[startup](docs/ot715-startup-power.md), [flash](docs/ot715-flash.md),
[display](docs/ot715-display-input.md) and [keys](docs/ot715-ui-keys.md).
