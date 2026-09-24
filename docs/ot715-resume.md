# OT-715 work handoff

Work resumed on 2026-09-24. See [OT715_STATUS.md](../OT715_STATUS.md) for the
current milestone and limitation. No recognizable frame or interactive menu is
established yet. LG and generic CPU production code remain unchanged.

## Changes since the paused checkpoint

- Default OT compatibility supplies a virtual power-key action through the
  original matrix and source latch. Original code accepts startup flag one;
  the missing-source shutdown is resolved. Strict mode supplies no action.
- Original clock-table writes select the provisional sixfold virtual CPU rate.
  The native clock comparison passes; peripheral time still advances per slice.
- The bounded offline DSP mailbox completes its identity and timed diagnostic
  exchanges through real IRQs, native receive/callback code and task queues.
  Both original startup self-tests pass without a deferred fatal flag.
- Independent auxiliary power, frame command-service IRQs and main-loop idle
  are modeled. The outermost gate-release load now completes before pending
  IRQ/FIQ arbitration, fixing starvation across short critical sections.
- The original startup service returns1281/status5 after request1280. The latest
  full-reset capture reached299 context switches and25 idle/wake/restore cycles
  before an uncommanded NOR zero-fill at resource5102 stopped it.

The zero-fill is a native writability check, not a NOR programming command.
Resources5102 and5103 already contain zeroes in the supplied image. The guarded
compatibility rule now preserves those bytes and lets the original comparison
decide its path. It does not expand the writable partition or fabricate a flash
completion. Native regression passes; a fresh full reset is in progress.

## Validation

The selected broad suite reported1409 passed, one failed and two skipped. The
failure was an older timeout fixture that now needed an explicitly delayed DSP
reply; the subsequent84-test IRQ/lifecycle suite passes after the generalized
IRQ boundary change. Another109 checks cover that boundary, including original
idle IRQ/FIQ entry and full-reset wake, restore and later task scheduling.
The two skips were Windows symlink-privilege cases. No skipped firmware check
is counted as passing. External inputs use OT715_FIRMWARE and W5200_FIRMWARE;
run pytest with -p no:faulthandler on this host.

The source LG smoke reached its usual15 milestones and two key callbacks, with
main-frame SHA256 a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e.
The resource-probe and flash-bus checks pass33 tests. Existing flash checks
pass51 tests, including all nine external-image cases. Final packages and the
longer boot continuation are still being validated.

## Local evidence and packaging

Ignored artifacts include ot715-irq-boundary-probe/{summary.json,trace.jsonl,
low-ram.bin,initialized-ram.bin}, ot715-ui-startup-1280-chain.md,
ot715-resumed-final-regression.log and ot715-generalized-irq-followup.log.
They contain external-image runtime evidence and must not enter commits.

Build with scripts/build.ps1 debug, then release. This stages clean packages
and merges generated files into the installed folders without deleting user
firmware, saves or captures. Audit the clean staging paths recorded in
build/package-staging/latest-*.json. The canonical installed release directory
contains user inputs and is deliberately not a clean package audit target.
