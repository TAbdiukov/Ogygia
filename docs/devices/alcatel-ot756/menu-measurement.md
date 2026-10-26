# Home-to-menu measurement

`scripts/measure_ot756_menu.py` resumes a matching, normally saved idle Home
checkpoint. It applies the same physical Select press/release sequence, waits
for the original menu initializer/publication and native menu header, then
requires new LCD writes and 500 stable further opportunities. The first-menu
latency and the later stable endpoint are reported separately.

Version 2 reports four independent quantities:

- Guest time is an exact rational number of virtual counter seconds, using
  32768 raw ticks per counter second. Physical oscillator frequency is unknown.
- Board ticks and epochs retain their original integer values.
- Completed instructions use the optional native `WorkMeter`, independently
  of requested work and the model's pre-instruction entry counter. This counts
  architectural instructions completed during `CPU.run`; model assists applied
  afterward and whole-function HLE replacements are excluded. Completed
  post-run NOR byte-lane instructions are reported separately as
  `nor_lane_completed`, without estimating HLE function work.
- Host wall and process CPU seconds are measured independently of guest time.

Metering is a host observation, with no new saved field or clock setting.
The sparse dispatcher is installed before the model's instruction observer;
the benchmark's passive native-route observers retain their ordinary position
after model admission. This avoids observing the same router instruction both
before a pending interrupt and after its return. Replacement loads preserve
the host dispatcher selection, while creating no active retirement meter.

The default measurement requires the current optional native sparse dispatcher.
`--no-work-meter` explicitly reports completed CPU work as unknown and can
measure historical runtime snapshots without the newer host observation.
Compare timing runs with the same meter selection and input sequence.

Focused validation on 2026-10-26 passes 11 checks with the external OT-756
firmware configured, with no failures or skips. Authentic original reset work
has identical full CPU state, canonical save manifest and every physical blob
with and without the meter; replacement load preserves the dispatcher and
normal execution. Stop/self-branch checks reconcile an aborted final attempt
without subtracting earlier completed branches. The retained shared tests also
cover MMIO replay, software-completed alignment/BX instructions and failed
loads. This is measurement and state-invariance coverage, not a Home, full
regression or physical-clock acceptance result.

The focused report is
`artifacts/shared/ot756-port/focused-menu-measurement-20261026-002.xml`.

