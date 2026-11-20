# Local test SIM

The pure card model now lives in `phoneemu.sim_card` for use by separate phone
interfaces. Its definitions and synthetic local card data were extracted;
`w5200.sim` re-exports the existing names and retains its unchanged native LG
transport. The extraction passed all 13 existing pure-card tests without skips.
The controls and runtime results below describe the LG integration.

Launch with `--sim` to use the built-in local test provider. Use `--operator-name "Test"` or another configured name to override it. F9 or the **SIM** menu requests insertion/ejection while the emulator runs. The menu reports host card presence; `sim.firmware_ready` in the snapshot reports the original firmware's current acknowledgement. The historical `sim_ready` milestone stays recorded after removal.

The card has a minimal T=0 ATR and a stateful GSM SIM filesystem. The original serial driver sends APDU bytes and receives procedure bytes/status/data through the emulated UART. Supported operations include file selection, GET RESPONSE/STATUS, transparent and record reads/updates, CHV1/PIN verification and retries, PIN enable/disable, and file invalidation/rehabilitation. Unknown files or commands return explicit errors. Authentication and live network service are unsupported. The separate [local registration policy](local-network.md) supplies an offline virtual cell after native SIM readiness.

Configurable profile fields are `sim.imsi`, `sim.iccid`, `sim.operator_name`, `sim.pin`, `sim.pin_required` and `sim.inserted`. Defaults are synthetic IMSI `001010123456789`, ICCID `89010000000000000001`, and disabled PIN `1234`. The provider is stored in 17-byte EF-SPN `6F46`. Card-file updates last for the process lifetime. Phone NOR NVRAM remains persistent.

The original physical-presence routine is a compiled constant. For an explicit host insertion/removal callback only, a guarded predicate supplies the selected card state. Its opcode, caller, Thumb state, task and stack must match. The original detector allocates/sends its own notifications and resets/deactivates the UART. `sim.presence_detection=false` disables this scoped policy. Full historical interrupt/card-detect wiring is not claimed.

## Runtime validation

`artifacts/devices/lg-w5200/sim-ui-probe` booted the external image with a Test Mobile card. The original GUI received task61 event3403; its driver completed 59 APDUs and read EF-SPN. Original AT replies were `+CPIN: READY`, IMSI `001010123456789` and `+COPS: 0`. The final original Messages menu appeared after F1 down/up, both native callbacks returned, and SIM/AT workers were inactive. No registered operator network was fabricated.

The probe keeps default timing through SIM initialization, then explicitly sets a 1000-instruction quantum and one virtual tick per quantum to advance the original startup timer. It never clears a guest timer or startup-dialog handle. The pre-key saved frame still contained the final loading arc while the original dialog was closing; the next menu frame was firmware-generated. Reproduce with `scripts/probe_sim_ui.py FIRMWARE`.

`artifacts/devices/lg-w5200/sim-hotkeys-complete` separately simulates physical SDL F9 with the live window path. Insertion produced ATR/APDU traffic. Ejection during initialization caused original1208→1402→3405 notifications, completed the borrowed native callback, and restored the original Insert SIM screen by quantum 4280. F9 generated zero phone-key callbacks. This early probe did not exercise fully-ready ejection. Later [local-network validation](local-network.md) verified removal after registration and recorded a stall in its hot reinsertion trial. Reproduce with `scripts/probe_sim_hotkeys.py FIRMWARE`.

Startup AT scripts can execute before SIM initialization finishes. Use the console after readiness for SIM-dependent commands. Headless startup requires a larger budget than absent-card bootstrap; use `--stop-at sim_ready --max-quanta 6000` for a bounded readiness check. Windowed runs continue until closed.

## Real-time validation after performance improvements

The recorded performance checkpoint, before the timer-rate correction, reached SIM READY in 2.51 seconds, read the configured EF-SPN and answered original CPIN/CIMI queries by 3.35 seconds. With 100000-instruction quanta and the then-default 100 Hz host rate, the original startup dialog cleared at 14.51 seconds. A simulated physical F1 then produced the original Messages menu frame in 205 ms. The 16.98-second run completed 1663 original ticks and 31 main LCD flushes without a trap. No explicit timer acceleration was used. `scripts/benchmark_sim_realtime.py` remeasures this route with current defaults; `artifacts/devices/lg-w5200/perf-sim-realtime` retains the evidence. This demonstrated menu readiness without accelerating time. The current inferred default is `650/3` Hz; these historical durations are not current timing promises. See [game timing](game-timing.md).


The later user-requested local network mode supersedes the earlier Searching/COPS limitation: after original SIM/PIN readiness, native registration displays the configured operator. This is local registration without network service; see [local-network.md](local-network.md).
