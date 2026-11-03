# Feeling_Off native start and wait

Current V36 progress, 2026-11-04: the actual queued FF, native Sleep2 return and
single Feeling_Off start2 are confirmed. A new resource99 stop reaches its
native wait limit with old budgets spent; final off remains open. See the
[subsequent runtime evidence](shutdown-audio-queued-ff.md).

Initial V34 scope: the unlocked firmware has selected its own resource99,
`Feeling_Off_mid` (external image0828AC8E,853bytes, seven SMF tracks), during
native long-End shutdown. Its original FIR/MED/AM/operation/prefix/838 path is
recorded in [shutdown-audio-programming.md](shutdown-audio-programming.md).
This is a distinct request from the earlier Wood_mid keytones.

The intrinsic `shutdown_audio_start_policy` is `strict`. The explicit
`virtual-feeling-off-start` option additionally requires the selected
`virtual-commanded-off` shutdown/audio profile. Under the user's virtual-shutdown
and delegated Recommended-decision authorization, a prospective development
archive selects this separate two-input convention before its actual idle read:
one virtual idle0, followed by one virtual start2 only after a continuously
observed native MCU1 pre-instruction/store/commit, its initial authored1 poll,
and the first actual Sleep2 call/return. Both values are labelled test inputs;
they do not execute a DSP, deliver samples, imply physical readiness, or change
the authoritative MCU control word. No held-state request bootstrap exists.
All twelve earlier seven-event stop budgets and eleven completed two-input
start budgets remain independently retained. The unused Wood controller remains
unissued.

CONFIRMED runtime evidence is external:

- `native-shutdown-feeling-off-idle-20261104-012000/pre-boundary.ppst` stops
  before081880E6, CPU210599845/device518831025, authored control3. Its actual
  shutdown flags are0000010100010000 and register queue23/23 is drained.
- `native-shutdown-feeling-off-prospective-20261104-014500` changes only the
  selected profile and constructs an unissued controller. CPU, memory, clocks,
  old histories and interrupts remain equal; normal archive roundtrip matches.
- `native-shutdown-feeling-off-request-20261104-014700/pre-boundary.ppst`
  records the single idle0, real MCU1 at08188108/writeordinal77357, independent
  pre/store/commit observations, retained poll1 and first Sleep2 call08188136.
  CPU210599860/device518831040; no start2 has been supplied. The immutable
  runtime source manifest reports no source changes.
- Executing that call reaches a new CPU-authored80500208/FF output before its
  return. `native-shutdown-feeling-off-power-boundary-20261104-015000/` preserves
  the coherent pre-store archive at080D8EAA,
  CPU210625048/device519149061. Existing power-cycle owners stop diagnostically.
  At that V34 boundary the Sleep2 return and start2 had not executed. The later
  V36 evidence above confirms them; final storage calls and RTC off remain open.

V34 states retain every new native request stage and the independent passive
[shutdown lifecycle receipts](native-shutdown-lifecycle-receipts.md). Exact
older configurations may add only pristine observers while the new input option
is strict; selecting new inputs does not silently accept an old configuration.
The archive cannot recreate a missing store, wait, source descriptor or budget.

Validation:24 component checks with the genuine idle archive;3 installed
Machine/profile/archive cases, including unchanged native idle/store/commit/
poll/Sleep2 code and complete before/after archive comparisons;44 passive
lifecycle checks. Future wait fixtures in the component tests are explicitly
synthetic protocol tests and are not runtime acceptance. External image/state
fixtures are required; omitted fixture checks skip rather than pass.
