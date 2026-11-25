# Explicit virtual RTC-commanded board power cut

2026-11-04. `VirtualRTCPowerOff` is a separate, default-disabled virtual-board
actuator. It may close one board-power receipt at the original post-store
instruction `080DC688`, after the actual native final BBPU command. It does
not fabricate a PMIC reply, infer physical completion, execute a callback,
write CPU/RAM/MMIO, generate an interrupt or flush storage inside a CPU hook.

The [continuous lifecycle evidence](native-shutdown-lifecycle-receipts.md)
now confirms all seven actual native checkpoints, including NVRAM, disk and
filesystem returns, and both accepted RTC halfword stores. Raw return values
are retained without assigning success semantics. The standalone actuator
requires that complete source history and the unchanged final boundary; it
cannot replace a missing call/return or reconstruct one from current RAM.

Admission checks the original code and literals, current native TASK and
shutdown flag, actual two PUSH/saved-return frames, all registers and
CPSR`20000033`. Registers0..14 must equal those of the accepted final store;
PC alone advances to688. The device clock must still equal that store's
tick. No unproved later phase or device-time variation is admitted.

The accepted command sequence is specifically PDN2`0→0080` at `080DC672`,
then BBPU`430E→4308` at `080DC686`, both H16, with native power keysA357/67D2.
The two RTC digest receipts must chain, bind all seven calls and the actual
task, and finish at the exact current RTC snapshot. KEY43/AUTO1/BBPU0/
WRITE_EN0/PWREN0 is the documented native power-down request. It is not a
hardware acknowledgment. Physical PMIC behavior remains UNKNOWN.

Current storage must be ARRAY and quiescent, with the same native program/
erase counts, volume hash and codec-registry hash as the pre-driver receipt
and both command receipts. The only normalized field is the explicitly typed
device transaction: true while the native MMIO store is being accepted,
false at this following instruction. No busy flag, hash or counter is reset.

Selecting this actuator creates one closed host receipt containing the actual
registers, CPU/device clocks and source hashes. Repeating an observation cannot
create another event. Completed-state validation requires the same stationary
off boundary and unchanged sources. The firmware's later fallback is not
executed by this actor. With the virtual cut absent, the strict continuation
still diagnoses the native reset output `80000108=0` at `080DC812`; the
permanent loop at `080DC81A` has not been reached.

The user authorized virtual shutdown and delegated Recommended decisions.
Machine selection uses the already explicit
`shutdown_final_policy="virtual-resource99-final-off"` with the genuine
lifecycle owner. Intrinsic and shipped profiles retain strict defaults.
The actor supplies no further DSP, SIM or analog inputs and resets none of
their existing histories, partial known masks or spent budgets.

## Standalone validation

43 configured checks pass with zero skips. Tests normally load the genuine
external post-BBPU archive
`native-shutdown-rtc-next-boundary-20261104-051900/pre-boundary.ppst`,
CPU227402971/device551763803. Its SHA256 is
`956595576f8727fe1cf70b702a1d9103eaaee75d4c8b42b0a8e5f730c2fc20ce`.
The actuator's isolated callback fixtures copy that actual metadata and
ordinary memory; they do not create native return or RTC history. Positive
tests show unchanged CPU, RAM, source views, RTC and storage. Negatives cover
wrong code/task/frame/width/registers/flags/clocks, missing/reordered calls,
changed raw returns, RTC words/keys/digests, busy or changed storage, replay,
and malformed closed state. Default-off callbacks are never consulted.

## Installed virtual-off and durable-data acceptance

Nine configured installed Machine/archive/storage checks pass with zero skips.
They execute the one original BBPU H16 store from the genuine pre-store
archive, enter the installed688 hook and return `POWER_OFF` at
CPU227402971/device551763803. Ordinary RAM/SRAM, earlier sources, partial
authorities, IRQ state and spent input budgets are unchanged. Only the real
RTC store, its second native receipt and the separate virtual cut are added.
No contacts or further hardware inputs are injected. Contacts are refused
while off; repeated runs validate the closed state and advance no CPU/device
time or events. Current-schema missing root/receipt/milestone/RTC authority
cases reject.

The immutable runtime is
`native-virtual-power-off-20261104-061500`. It uses source tree
`dd789dc1a1de22d16d10e016e98c2ba1edb152be` plus the checked V45 Machine,
state adapter and standalone actor, recorded as explicit overlays. Its
production source hashes remain unchanged throughout. Normal V45 archives are:

| File | SHA256 |
| --- | --- |
| `before-native-bbpu.ppst` | `095348b406f3314bdb9c93b2c067098ed48bddb14c5aeaf1d8919f86371f7481` |
| `powered-off.ppst` | `d5aafd11e68b0d9a77ae1f3fbfe9f2cad9282af77c6ab8488a6d7f68a31f4e78` |

The complete powered-off archive restores with22,566 identical graph nodes;
three further run calls leave that whole graph identical again. The host then
commits the actual post-native storage once through the atomic external
container. Its nine NOR sectors, four virtual protected records and two paths
restore identically into a genuine fresh machine at CPU/device clocks0,
including mapped volume bytes. Cipher operation counters remain fresh0 and
the original firmware bytes stay immutable. The loaded ARRAY SHA256 is
`d7edf6d51c1904758881493fd3313b3c004edea64b30d7497b4b0de42f390d04`.
This is durable bytes/registry acceptance at reset; a complete second boot or
settings UI was not executed in this check.

The separate normal shared-window/CLI stop and flush handling is tested by
its host-facing suite. These headless native checks establish the explicit
virtual power cut and durable-data boundary, not physical PMIC acknowledgment,
physical keyboard input, DSP algorithms or hardware timing accuracy.

## TEST SIM shutdown

**CONFIRMED.** Held End from `native-sim-sos-clear-idle54-20261104-182200/bounded_normal.ppst`
starts native shutdown from Idle/Searching with 139 completed TEST SIM
transactions. MED `157C` stops the current player, and the native allocator
stores a width-four zero over player `127D8` at `080D4D94`. The queued
halfword zero then executes at `080D8EAA` with the registry empty. The
firmware later reopens the same allocation for the seven-track `Feeling_Off`
resource `99`. Its independent epoch 5 stop consumes seven bounded virtual
notifications, finishes native state 2, and drains AM cursor 9 to 10. The two
existing virtual analog-off inputs remain tied to their own actual queued
halfword stores and retain the low-five-bit authority mask.

The native SIM task writes halfword 0 to `80140000` at `080F6A4A` after
arming SIMOFF, then halfword 1 to `80140034` at `080F6A52`. The guarded
second deactivation accepts that empty FIFO flush while the existing virtual
SIMOFF timer is pending. The timer expires after 8,000 device ticks in this
run. The native driver reads SIMOFF and masks its IRQ. The card goes off at
139 transactions with no active exchange. Physical SIM timing remains
**UNKNOWN**.

All seven native shutdown checkpoints and both RTC halfword stores follow.
The final `BBPU=4308` store at `080DC686` leaves the emulator at `080DC688`
with native storage quiescent. The saved result is
`sim-power-off-full-20261126/boundary.ppst` with SHA-256
`dda4fdf517a7d8f7f430d73fae8d74e64ff372e39d7f7f8dbf3a0f94cab708eb`.
The uninterrupted run and the resumed cleanup replay both stop at
233,888,152 CPU admissions and device tick 472,243,801.
The standby replay and durable-storage regression use the external standby
archive via `OT208_SIM_SHUTDOWN_STANDBY_STATE`.

Select `profiles/ot208-unlocked-shutdown.toml` for no-SIM shutdown. For the
local TEST SIM, add `--set sim_policy=virtual-card --set sim_shutdown_policy=strict --set sim_retry_policy=strict`.
Hold End from standby. Use `--storage` with a separate external file to
retain the phone's data across launches.
