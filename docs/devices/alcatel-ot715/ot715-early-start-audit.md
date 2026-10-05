# OT-715 early-start and later-validation audit

Read-only audit, October5, of the external KK188451 image (SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`),
current device code and existing captures. No firmware run or production
change was made for this audit. Absence of clock artwork on the real phone
does **not** establish when a particular peripheral starts. Earlier physical
start remains a hypothesis; the timer0 experiment establishes a useful
independent-time-domain lead, not an electrical reset sequence.

In particular, original copied initializer `8930` (raw offset `50FAB8`)
already starts timer0 before the SIM continuation arms its comparator.
Raw `8936` writes control83 to `06009000`; `893C` writes8 to `06009100`;
`894E` writes83 to `06009200`. Literals `8C64/68/70` establish those bases.
Timer0's change selects elapsed board time for an already enabled counter;
it does not start the timer earlier or fabricate its compare result.

| Device/domain | Original start; later validation | Current lifecycle and conclusion |
| --- | --- | --- |
| Timer0 `09000` | Initialization enables counting. Native `8AEA` later reads the counter, writes `counter-3*delay` to comparatorB, then IRQ handler `C25B48 -> C21EF2` sends the retained packet. | Independent board time addresses CPU-work-dependent lateness; its counter already ran before arming. Enabled by default as a compatibility policy. Source/prescaler and absolute delay units remain **UNKNOWN**. |
| Timer1 `09100` | Initially stopped. `C1C174` explicitly enables bit80, runs original low`60C8` measured loop, reads the difference and disables it. | Calibration retains CPU-work time. Existing tiny deltas/tolerance do not independently prove a hardware rate. No missing earlier start is shown. |
| Timer2 `09200` | Initialization enables counting; its independent A/B arming and handler require later native register writes. | It still follows CPU-work time. Final inserted/absent-SIM snapshots have both comparator enables clear and compare targets0; no timer2 boot wait is demonstrated. Same-shaped control83 does not establish the physical source. |
| Free counter `D000/4/8` | Native getters read stable limbs; `C38FBC` writes controlA814 to `D01C`. Separate future-value writes at `C376EC` include `D018`. | Already advances from reset independently of compare-timer work. The established fractional conversion remains; control/divider and alarm IRQ semantics are **UNKNOWN**, with no proven missing boot completion. |
| DSP frame counter/snapshot | Low`5446` requests1 at `06006048`; `544A` polls validity at `06006028`; `5452` releases0. | Underlying counter already advances from reset, independently of DSP power. Actual request arms a one-phase snapshot; subsequent reads validate it without advancing time. **PROVISIONAL** latency, no lazy read-triggered operation. |
| Frame IRQ and software/action countdowns | Low`6414` installs handlers then writes60 to `06006010` and1 to `06004008`. Original `BA6E` and `8716` commit countdowns through their high-halfword writes. | Phase time already runs; IRQ events require native configuration. Countdown N+1 frames matches native predecrement. Pending IRQs and native queue processing remain separate. No evidence authorizes preconfiguration IRQs or prearmed countdowns. |
| DSP power/auxiliary domain | `C258BC` requests80, later polls status bit0; `C0B400/42C` request10/20 for the separate bit1 domain. | Writes arm independent two-phase transitions; status reads only inspect them. Early14 and serial100/200 strobes are retained without invented effects. Physical reset/domain values remain **PROVISIONAL/UNKNOWN**. |
| DSP mailbox/self-test/audio | Exact native publish strobe starts TX. Original `C1C200` sends `0437,1,3024,1`, then queries3023 later. Native action7 and eight score frames precede audio completion/STOP/RELEASE. | Transfer/self-test/playback deadlines are already autonomous after their original triggers; all packet/lifecycle guards remain. No proof permits self-test before START or score completion before native data. HLE delays do not establish hardware rates. |
| Board ADC through `09800` FIFO | `C1B5AA` builds CE start command; `C1BAC0` starts the actual serial transfer. Later EA/A8 reads and source3 callback validate/consume the conversion. | Transfer completion applies CE and starts the conversion; its deadline can pass while IRQ/consumer is masked. It is not deferred until a result read. Current captures have4 starts/4 completions,2 board acknowledgements, none pending. |
| SIM C300 | Original reset/control sequence releases the configured card; a later control-bit10 edge starts staged T=0 TX. ATR/RX and native IRQ8/parser follow. | Reset/TX writes already arm delayed completion. TX cause precedes RX; pending causes survive masking. Byte/FIFO cadence and physical baud/reset/ack remain **PROVISIONAL**, with no justified new prescaler/FIFO or pre-reset ATR. |
| Async serial A800 | Original low`7524` configures divisors/line format; `7700` polls busy; `77EA` sets interrupt enables. | Configuration-only boundary: current boot has3 flag reads/9 writes and no data or interrupt-identification access. TX-empty IRQ and external clock-gate effects are **UNKNOWN**; no boot dependency or fabricated completion is established. |
| NOR | Native command/data writes start each program/erase; original polling validates delayed status. | Completion already follows independent board time and is retained across state/save boundaries. Bulk initialization cost is real native work; no early success/instant erase is justified. |

ADC is reached through `06009800..17`, not `0600D800`. Raw
`CEF98E..996` uses literal `CEFA3C=0600D800` to clear bit15 on a separate
driver-state branch; its physical meaning and connection are unknown.

## Capture provenance and limits

The historical writable no-SIM trace at
`artifacts/devices/alcatel-ot715/no-sim-dsp-20261004/no-sim-key-acceptance/trace.jsonl`
records snapshot request585/completion586/release586, power request592/
completion594, self-test TX3096/completion3098/operation-complete3100 and
the later result query3144. Those are compatibility phases from that run,
not hardware times. They show completion before later validation, not an
operation started by a status read. The trace did not enable general timer
MMIO logging, so initialization evidence above comes from raw instructions.

`ot715-board-irq-reset/trace.jsonl` records channel2 start629/ready631/
result632, channel0 633/635/636 and channel6 8891/8893, board status8895,
result8897. `ot715-sim-reset-probe/trace.jsonl` records reset release5650,
ATR3B ready5651 and native read5652; this older capture proves transport
ordering and predates the later SLEEP compatibility fix. These paths are
under the same ignored `artifacts/devices/alcatel-ot715/` directory.

Current endpoint checks use the reports under
`startup-readiness-20261005/final-repaired-default-window/`,
`candidate-timer0-official-window-1/` and
`candidate-timer0-official-no-sim-window/`. The last report exhausts its
budget with no trap, completed score/STOP/RELEASE/cleanup and no card bytes;
the measurement's **Home-only** criterion is inapplicable to missing SIM.
Historical `no-sim-home.ppst` and its captured PNG instead prove native
descriptor `08000604` (state8/class6), with `030989EE=02` and
`030989E4=0102`, displaying SIM absent/unreadable. Home uses `19000c1c`.
The candidate report does not retain final descriptor bytes or pixels, so
matching idle-register/LCD-write shape is supporting evidence, not an exact
candidate-view proof. A passive final-view capture is the narrow next check;
Home must not be forced.

That check is now complete on the final diagnostic configuration. The bounded
`startup-readiness-20261005/final-diagnostic-no-sim-window/measurement.json`
records16000 quanta, no trap, depth02/stack0102 and original native descriptor
`08000604`, with completed startup score/STOP/RELEASE/cleanup. The observation
reads ordinary RAM only and does not grant a Home milestone; inserted-SIM
final runs instead retain `19000c1c`. See the final stage/provenance table in
[startup readiness](ot715-startup-readiness.md#final-diagnostic-configuration-october5).

No additional omitted early-start behavior was established. Remaining leads
are precise timer0 rate/domain constraints, batching sensitivity and native
SIM/file readiness latency; preserve their uncertainty and original guards.
