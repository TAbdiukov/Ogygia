# Fresh native audio requests

The earlier native Home return leaves three independent tone-start and three
seven-event stop histories intact. The next short Star reaches another real
`STRB` at `080E90CE`, rather than authorizing reuse of an old stop budget.

**CONFIRMED:** the full-machine continuation observes that fourth pre-store,
byte store and `080E90D0` commit. Its AM producer/consumer are both 7. Seven
labelled virtual notifications run the unchanged IRQ/HISR/task and buffer drain.
The firmware then enqueues `080D97F5,0` in slot `45BF4/45BF8`, advances the
monotonic producer to 8, consumes that exact token and emits H16 `839` at
`080D9844`. The AM ring uses `counter & 7` for addressing; the counter does not
reset to zero at its eighth item. The separate old budgets remain spent.

The next full-machine boundary is H16 `5800037E` at `080D9856`, with only its
low two bits known. Its unknown upper fourteen bits remain diagnostic. This is
the next CPU same-word clear to prove, not evidence of a new DSP result.

`audio_cycle_policy="virtual-request-cycles"` selects the fresh-request owner.
The intrinsic default stays strict. Each epoch records its own request, seven
inputs, actual AM stores, enqueue and dequeue. The implementation currently
admits this fourth epoch; complete reusable restart cycles remain in progress.
It supplies no audio samples, physical DSP completion or mailbox timing claim.

The native secret-code table is also **CONFIRMED** in the external unlocked
image: ASCII `*#06#` at `0825FFE4`, table entry `0827B5A4` and original handler
`0804395D`. The displayed identity and a complete physical-key sequence remain
unverified. No host shortcut invokes that handler.

External evidence is under `runs/fourth-stop-20261103-222400` and
`runs/fourth-stop-integrated-20261103-224054` in the local OT-208 runtime
directory. The latter contains prospectively selected `selected-pre-stop.ppst`
and the genuine `pre-audio-off.ppst` captured before the unknown read.
