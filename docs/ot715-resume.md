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
- The original startup service returns 1281/status 5 after request 1280. The latest
  full-reset capture reached299 context switches and 25 idle/wake/restore cycles
  before an uncommanded NOR zero-fill at resource 5102 stopped it.

The zero-fill is a native writability check, not a NOR programming command.
Resources5102 and 5103 already contain zeroes in the supplied image. The guarded
compatibility rule preserves those bytes and lets the original comparison
decide its path. Both clears now pass in a full reset without expanding the
writable partition or fabricating a flash completion. That run reached tick 7291
and 306 context switches, then stopped on field 1304 in an active UI event handler.

The complete two-level 1303/1304 virtual output profile now passes original
range checks and produces native off/on stores. An inaccessible layout byte
also preserves downstream stream-field alignment. The new passive UI-key
observer can distinguish native select/down consumption from a mere keypad IRQ.
A fresh full reset passes the output and1118 delay boundaries, runs both native
widget callbacks and updates every LCD pixel. Its first frame is blank white.
At tick7368/333 switches, DSP packet0129 at6022 exposes a native shutdown,
reason0x46. Native UI action03D8BF40 enables the close request when the automatic
power key has been released before the later startup check. The action now
holds the real contact until that check accepts startup at03DB4C92, then
releases normally. A full-reset timing probe passes this point at tick7299;
at7319/336 switches it reaches NOR command98 identification and blocks on the
unconfigured query halfword at03A00000 from copiedPC803C. That is the current
boundary. Its normal startup continuation has not yet drawn a frame.
The main GUI buffer is still zero; recognizable UI and menu interaction remain
unproven. The new main-GUI observer follows descriptor03093078 and its owned
3800-byte100x150 allocation, distinct from the legacy160x104 candidate surface.
It passes focused native tests and a full reset:3800 native RAM stores produce
the same decoded pixels as the complete LCD update. Both captures are blank.
Windowed OT sessions now continue until closed or explicitly stopped.

## Validation

The selected broad suite reported1409 passed, one failed and two skipped. The
failure was an older timeout fixture that now needed an explicitly delayed DSP
reply; the subsequent84-test IRQ/lifecycle suite passes after the generalized
IRQ boundary change. Another109 checks cover that boundary, including original
idle IRQ/FIQ entry and full-reset wake, restore and later task scheduling.
The two skips were Windows symlink-privilege cases. No skipped firmware check
is counted as passing. External inputs use OT715_FIRMWARE and W5200_FIRMWARE;
run pytest with -p no:faulthandler on this host.

The source LG smoke reached its usual 15 milestones and two key callbacks, with
main-frame SHA256 a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e.
The resource-probe and flash-bus checks pass 33 tests. Existing flash checks
pass 51 tests, including all nine external-image cases. Both c20fc61 packages pass strict OT, default-HLE6000 and LG400 checks, with
all five protected installed user files unchanged. The subsequent output
profile passes58 output/factory and 35 stream checks; the passive key observer
passes63 checks across both backends. CLI/automatic startup checks pass 63 with
two Windows symlink skips. The e2f8041 debug/release executables are now built;
strict OT startup/original-blocker and LG400 checks pass in both, with unchanged
LG pixels and all five protected user files preserved. The release default-HLE
run reproduces the old blank-frame/shutdown boundary. Both clean815-file stages
pass package audits with external input names/hashes excluded. The late
key-release correction still needs packaging. The GUI/display/input/LCD run
passes120 tests, analog delay23 (including real Trace), and final CLI63 with two
Windows symlink skips.

The late startup/CLI run passes134 checks with two Windows symlink skips, and
42 focused checks cover the real release-hook execution in both backends,
native held/released/alternative-source branches, and rejection guards.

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
