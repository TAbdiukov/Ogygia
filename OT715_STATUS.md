# OT-715 status

Updated 2026-09-24. Original reset, OS initialization, 38 RTOS task contexts,
scheduling and timer/keypad IRQs execute. **No recognizable UI, interactive
menu or game has been demonstrated.** Compatibility HLE is enabled by default
only for OT-715; LG and generic CPU production code are unchanged by this work.

## Boot progress and current boundary

The current release completes a clean 12,000-quantum reset run without a trap:
367 context switches and 307 native idle/wake/restore cycles. Its automatic
power contact releases at tick 7299, after the original UI startup check accepts
it. The original NOR identification routine then completes using the explicit
virtual flash identity. Both earlier blockers are resolved in this run.

The UI is now waiting inside a synchronous native startup request
(outgoing 5010, expected 5011, class 4/service 1/operation 90). Its renderer is
waiting for a draw request. The owned 100x150 GUI allocation is recognized,
but this corrected startup path has not written GUI pixels or sent an LCD frame.
The exact missing reply/dependency is under investigation; no reply is invented.
A separate source run reached tick 12099/377 switches with a physical Select
press and release. Both keypad IRQs occurred, but no native UI key consumption
was observed.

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
  timers and idle/wake. Pending interrupts follow the original outer gate load.
- Real keypad matrix and IRQ2, automatic startup contact, and passive observation
  of native Select/Down consumption. `--no-auto-power-on` disables the contact.
- LCD command/GRAM backend and observer of the owned native 3800-byte 100x150
  GUI allocation; the separate 160x104 candidate surface is retained.
- NOR command/status lifecycle, delayed completion and atomic sparse saves.
  Writes are confined to fifteen 64-KiB data sectors 03A00000..03AF0000;
  firmware code and resources remain protected.
- Default HLE supplies guarded missing factory resources, virtual battery/ID
  ADC inputs, a sixfold virtual CPU clock selector, silent audio/output setup,
  bounded serial/power handshakes and three delayed offline DSP transactions.
  Original clock/DSP self-tests and native callbacks execute.
- The explicit virtual flash query personality 20:A0 exposes opaque identity
  `OT715EMU00000001`. Physical chip/OTP and geometry are unknown; this identity
  grants no write permission and replaces no downstream firmware comparison.
- Narrow compatibility rules preserve already-zero resources 5102/5103 during
  native writability checks and handle evidenced packed resource byte loads.
  Unknown fields, commands and hardware accesses remain diagnostic boundaries.

No GUI, application, scheduler, exception, IRQ or flash-status HLE is used.
Physical clock frequencies, calibration, modem/DSP execution and warm-reset
retention remain unresolved. Timing is instruction-slice based, not cycle exact.

## Validation and next work

Debug and release executables built from c5cbd3a pass runtime self-tests, strict
OT reset/original-blocker checks, and LG400 boot/display/input checks. All 15 LG
milestones pass with unchanged frame SHA256
`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`.
The release also passes the default-HLE 12,000-quantum continuation above.
Both clean 815-file packages pass audits; all five protected installed user
files remain unchanged. External firmware/reference inputs are not bundled.

Focused validation includes 134 late-startup/CLI passes (two Windows symlink
skips), 42 startup branch/guard checks across both backends, six original flash
identity probe/caller cases and 73 existing flash/bus/resource checks. These
overlap and are not a combined full-suite count. Earlier display/input/LCD
validation passed 120 checks. Skipped checks are not counted as passes.

Next: trace the exact native 5010 operation 90 handler and its 5011 reply dependency,
then continue original view initialization and key handling. See the
[work handoff](docs/ot715-resume.md), [startup evidence](docs/ot715-startup-power.md),
[flash evidence](docs/ot715-flash.md), [DSP boundary](docs/ot715-dsp-mailbox.md),
[display evidence](docs/ot715-display-input.md) and
[native key observation](docs/ot715-ui-keys.md).
