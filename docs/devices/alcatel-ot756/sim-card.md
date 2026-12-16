# OT-756 local test SIM

The local test SIM supports native card initialization and the recorded
[reset-to-Home route](home-acceptance.md). It starts inserted on ordinary
launches. Use `--no-sim` for an empty slot. The SIM menu/F9 changes presence by rebooting the phone while
retaining committed NOR. The card is a bounded virtual policy and supplies no
cellular service. Use [launch defaults](launch-defaults.md) for ordinary runs.

## Historical startup evidence

The runs below record the intermediate bring-up stops that preceded native144's
Home acceptance. Their unresolved Home status applies to those runs only.

Native114 reaches the original Russian "SIM card is absent or cannot be read"
notice. Native116 continues3000Q with that same LCD image and no trap; its
whole outcome is BUDGET_EXHAUSTED2. See the [native No-SIM evidence](boot-progress-2026-10-23.md#native-no-sim-partial-milestone).
Native117 then starts original reset with an inserted test card, receives both
ATR bytes through native IRQ8 and reaches the original ATR-complete routine.
Its next timer-bank read stops that run. The [bank0 timer implementation](card-timer-bank.md)
then lets118 execute94 native SIM commands and read13 files before a separate
nested source1 context guard stops startup. Full handset readiness and Home
were unverified at that checkpoint. The implementation below is a bounded **virtual
policy**, not recovered electrical hardware or a radio service.
The later [Source1 frame extension](source1-nesting.md) passes that guard;
native120 runs20000Q without a trap and reaches113 commands,14 read file IDs,
five SMS and five phonebook record reads. It ends BUDGET_EXHAUSTED2 at125992Q
with the same camera animation frame. Card communication is proven; complete
inserted startup and Home were unverified in native120. Native144 subsequently
completed inserted-card startup and reached Home under its recorded policies.

## Bus and native ownership

The exact supported external image is SHA256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
**CONFIRMED — binary and controlled original-instruction fragments:** the
original Aux29 initializer, card configuration/reset, byte helpers, ATR
collector/parser and T=0 SELECT/GET RESPONSE routines execute against this bus.
Declared fragment entries and parent stacks do not establish an inserted boot
or architectural IRQ8 return.

All register addresses and bus values below are hexadecimal.

| Halfword address | Implemented contract |
| --- | --- |
| `0600C300/C30C/C310/C31C`, `06000008` | One authoritative five-word configuration dictionary. Aux29's completed snapshot seeds it once. |
| `06000800`, values`100/200` | Virtual card power off/on, after selecting the existing shared power/Aux owner. Power alone supplies no ATR. |
| `0600C308` | TX byte; bounded16-byte staging, original control-bit100 then400 sequence starts transfer. |
| `0600C314` | RX1, TX2, drained8000. A consumed event retires through its final status read. |
| `0600C318` | Consume the one currently visible RX byte; an empty window rejects. |
| `0600C320` | Virtual count0100 for one available RX byte, otherwise0. |
| `0600081C` | Stored pin mode, seeded from Aux; no card-presence GPIO is invented. |

The unfinished real Aux initializer retains exclusive dispatch and its full
transaction checks. Its selected failures cannot fall through to general
storage. Subsequent understood bus accesses use their actual address, width
and data without a task/caller catalog. Unknown apertures and unsafe ownership,
width, overflow, ordering or replay still fail diagnostically.

Native C300 reset assertion, bit80 pulse and low-two-bits=3 release start a delayed
backend reset. A later real instruction entry and positive board epoch/ticks
are required before completion. RX visibility is limited to one byte; a later
byte waits for final status retirement and another positive epoch. These
limits and latency are virtual transport choices, not measured physical time.
Private backend planning precedes commit; rejected work produces no card event.
Original Board writes and committed controller/backend events retain diagnostic
journals. No guest RAM, callback, message or UI status is supplied by this bus.

Source8 is registered only after observing the actual installed B46071 vector,
configuration and original handler identity. C31C's RX/TX bits gate the
controller's own contribution; global masks retain the latent event. Exceptions
use the existing native vector/dispatcher path. Installation and controlled
handler fragments alone do not prove a naturally dispatched IRQ. Native117
provides that separate reset-path evidence below.

## Host and lifecycle

The synthetic local test card is named `OT756 Lab`. The launcher accepts
`--sim` to explicitly insert it and `--no-sim` to leave the slot empty. The host
SIM menu/F9 requests insertion/ejection through `machine.reset(sim_inserted=...)`.
Only a successfully constructed replacement is adopted. Hot-insertion retry
and a presence GPIO are UNKNOWN. The host sets no ATR, IRQ or guest flag.

Ordinary reset retains committed phone NOR plus card presence, files,
invalidation, PIN-required policy and retries. Wire buffers/events, backend
transaction counters and controller clocks restart fresh. Save/load instead
retains complete in-flight controller and T=0 state without replaying work.
Card files are retained across phone reset and save states; this change adds
no separate cross-process SIM-file store. Phone storage remains `ot756.nv`.

Current states name the independent transport, bank, pulse and pin policies
explicitly. The23/12 historical configuration prefixes remain exact; one
complete immediately preceding core is appended, yielding24/13. Historical
omission creates only a dormant absent provider, with no source8 cause/owner
and a proven closed bank or unchanged active Aux lease. Replacement-only
clock-origin binding derives from the archived actual clock/entry values;
loading creates no reset, byte, observation epoch or interrupt. Current states
receive no missing-field defaults. Foreign, aliased and incompatible states
reject before live-session adoption.

Host [audio](sound.md), [AT/UART](uart.md) and [direct typing](direct-typing.md)
have independent implementations and acceptance scopes. Radio service is
unavailable. The shared
synthetic SIM backend returns explicit errors for unsupported commands; its
authentication behavior is not a cellular-network implementation.

<a id="reproduction-and-remaining-acceptance"></a>

## Launch and historical reproduction

Ordinary inserted-card launch requires no JSON profile:

```powershell
$env:OT756_FIRMWARE='C:\external-firmware\ot756.bin'
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim
```

To preserve the earlier investigation's virtual inputs and legacy clock, use
the explicit profile below with `--legacy-clock`. This is a historical
investigation recipe, rather than the ordinary runtime defaults or a promise
to reproduce the old run's source/backend identity.

For the inserted-card investigation, save the following explicit profile outside
the repository, for example as `C:\external-config\ot756-sim.json`:

```json
{"machine":"alcatel-ot756","quantum":1000,"virtual_reset_remap":true,"rom_library_hle":true,"virtual_revision_id":8387,"hold_startup_contact":true,"startup_latch":16,"reset_cause":1,"counter_ticks_per_opportunity":32,"virtual_startup_sample":true,"virtual_periodic_clock":true,"virtual_property_word":2564,"virtual_property_pair":270472716,"virtual_nor_property":"0900170810131b0f","virtual_task_query_status":0,"virtual_dsp_mailbox":true,"virtual_external_port":true,"virtual_full_battery":true}
```

```powershell
$env:OT756_FIRMWARE='C:\external-firmware\ot756.bin'
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --config C:\external-config\ot756-sim.json --legacy-clock --sim --output artifacts/devices/alcatel-ot756/sim-investigation --max-quanta 100000 --lcd-capture
```

Use `--no-sim` for absent-card startup. Omit `--fresh-nvram` when reusing completed
phone NOR deltas. These are investigation commands, not a passed inserted-card
or fresh-storage boot procedure. Exit2 means the work budget ended.

Native language durability has [separate NOR-only cold-restart
acceptance](settings-evidence.md). To validate another setting, change it through
native menus, observe its storage queue retire and all NOR work complete, then
launch a separate process with a new output directory and only the earlier
`ot756.nv` supplied through `--nvram`. Do not restore a state or carry
RAM/CPU/card wire state into that process. Verify the setting through native UI
there. Primitive NOR and card save-state checks do not establish that result.

## Focused validation — 2026-10-23

The four selected batches close **224 distinct test identities**, with zero
failures, errors or skips in their final results. Full regression remains
**DEFERRED**. The XML case-identity union is checked in ignored
`sim-state-planning-2026-10-23/sim-focused-distinct-224.json`
(SHA256 `0aeac289e4a6ce14f374c0252b136981edd07299ef99f9d193275a71ecc9db4e`).

| Report under `artifacts/shared/ot756-port/` | Final passes | Report SHA256 |
| --- | ---: | --- |
| `sim-transport-focused-20261023-026.json` | 90 | `50d6d6ad78593ddedc3c57af8f3e10b58ec81355afa73ee4cd0333c5c62d1c5d` |
| `sim-host-focused-20261023-027.json` | 15 | `ac46fe06231c4c3b5cbe1679cb80aa6c888a70f0f4ed740686783fa7347da64f` |
| `sim-historical-state-focused-20261023-029.json` | 47 | `cfecb99ae6c8eab5783c194f0e5a2ce7a64a77cf6a3ddb255a120010f7dc1fb6` |
| `sim-transport-state-focused-20261023-030.json` | 72 | `1629416126c708049b12fea8ca99821377b4c6eb09cfc1f2080ef24642b4906b` |

Transport026, host027 and historical-state029 use executable/test fingerprint
`4ac41a78f694bb3b92173441dbb0725f4206d298a079852d9d515f05c185997a`.
The final state030 rerun uses
`bd1389666d66175690c306d21151d53d5c9168a894b1a41d9f35b728ce06816f`.
Each run preserves its original global `tree_unchanged=true`; its captured
OT756 source/test pins are unchanged within that run. These four batches form
the stated union across the two fingerprints.

Original state028 is retained as **71 passes / 1 failure**: the preexisting
unfinished `_restore_c30c` marker check expected save-time `ValueError`, but the
new transport live proof reached the bank's bus `Trap` first. The repair moves
the existing typed-bank validation ahead of transport live validation. No test
assertion, state field, default, policy or device protocol changes. State030
reruns all 72 affected cases, including all 49 new state cases, successfully.
Original028 report SHA256 is
`8c9aa4a6dd185641c0ee6470b7848d53499fd9e4b92fac0ea591748e9be655ad`;
final adapter SHA256 is
`bc3d1460030d37c439d61ef7c82401791291839fc96c7f79d8b9806cd5e81825`.
The final 88-file state scope audit is `state-validation-030.json`, SHA256
`dd61baabe60e019ea5d7704e3ed3ae8f10610e7ab688b4c1d771e8ab23116c9c`.

The executed pytest argument lists follow; firmware was supplied through
`OT756_FIRMWARE` from outside the repository. The report filenames retain each
run's original output identity.

`sim-transport-focused-20261023-026`:

```powershell
.\.venv\Scripts\python.exe `
  -m `
  pytest `
  -p `
  no:faulthandler `
  tests/test_ot756_card_channel_transport.py `
  tests/test_ot756_card_channel_pulse.py `
  tests/test_ot756_card_channel_config.py `
  tests/test_ot756_card_pin_mode.py `
  tests/test_ot756_card_channel_activation.py `
  tests/test_ot756_card_channel_cleanup.py `
  tests/test_ot756_card_clock_clear.py `
  tests/test_ot756_card_terminal_pulse.py `
  --maxfail=1 `
  --junitxml=artifacts/shared/ot756-port/sim-transport-focused-20261023-026.xml `
  -q
```

`sim-host-focused-20261023-027`:

```powershell
.\.venv\Scripts\python.exe `
  -m `
  pytest `
  -p `
  no:faulthandler `
  tests/test_ot756_sim_host.py `
  tests/test_ot756_machine.py::test_invalid_host_or_missing_firmware_does_not_create_output `
  --maxfail=1 `
  --junitxml=artifacts/shared/ot756-port/sim-host-focused-20261023-027.xml `
  -q
```

`sim-historical-state-focused-20261023-029`:

```powershell
.\.venv\Scripts\python.exe `
  -m `
  pytest `
  -p `
  no:faulthandler `
  tests/test_ot756_battery_state.py::test_exact_old17_or6_catalog_prefix_and_single_prebattery_append `
  tests/test_ot756_nor_property_state.py::test_all_previous_complete16_or5_configurations_are_byte_exact_and_ordered `
  tests/test_ot756_source0_v8_state.py::test_previous15_or4_complete_compositions_and_order_are_unchanged `
  tests/test_ot756_gif_state.py::test_complete_previous_catalog_is_byte_exact_and_only_one_core_is_appended `
  tests/test_ot756_f804_state.py::test_all_18_or7_previous_identities_and_order_are_byte_exact `
  tests/test_ot756_window_state.py::test_all_previous19_or8_complete_identities_are_exact_and_one_is_appended `
  tests/test_ot756_nested_irq_state.py::test_all_previous20_or9_complete_policies_and_order_are_exact `
  tests/test_ot756_deadline_latch_state.py::test_all_previous21_or10_complete_identities_keep_exact_order `
  tests/test_ot756_nor_tail_general_state.py::test_exact22_or11_complete_prefix_and_single_v6_append `
  tests/test_ot756_mailbox_rx_state.py::test_legacy_variant_catalog_preserves_compositions_and_omitted_false `
  tests/test_ot756_mailbox_transport_state.py::test_only_joint_old_pair_is_appended_without_new_policy_cross_products `
  tests/test_ot756_mailbox_legacy_state.py::test_only_the_joint_old_policy_pair_is_an_identity_variant `
  tests/test_ot756_queued_ack_state.py::test_prior_catalog_values_order_and_single_append_are_exact `
  tests/test_ot756_battery_state.py::test_old_precalibration_adopts_only_new_host_component_and_immutable_factory_view[retired-stored-writes] `
  tests/test_ot756_nor_property_state.py::test_complete_previous_policy_loads_without_migration_or_lifetime_repair[completed-GIF] `
  tests/test_ot756_source0_v8_state.py::test_complete_v7_selected_owner_restores_exactly_and_continues_native_ack[tail] `
  tests/test_ot756_gif_state.py::test_exact_pre_gif_archive_keeps_all_guest_state_and_empty_constructor[mixed] `
  tests/test_ot756_f804_state.py::test_preceding_full_policy_restores_all_guest_and_device_state[True] `
  tests/test_ot756_window_state.py::test_typed_old_stage_preserves_every_stored_word_and_all_guest_state[pending4] `
  tests/test_ot756_nested_irq_state.py::test_exact_old_v8_flat_owner_replacement_resaves_and_continues_without_defaults[ack-ready] `
  tests/test_ot756_deadline_latch_state.py::test_old_v3_native_owner_and_latch_restore_resave_without_reobservation[nested-selected] `
  tests/test_ot756_nor_tail_general_state.py::test_old_v6_journal_and_selected_irq_restore_and_resave_without_mutation[legacy-aged] `
  tests/test_ot756_mailbox_rx_state.py::test_pre_rx_pair_loads_as_replacement_with_zero_rx_and_all_state_preserved[real-queued-and-deadline-retirements] `
  tests/test_ot756_mailbox_transport_state.py::test_closed_old_pair_replacement_and_current_resave_preserve_all_guest_state[True] `
  tests/test_ot756_mailbox_legacy_state.py::test_old_idle_schema_load_preserves_real_mixed_timer_history_and_all_guest_state `
  tests/test_ot756_queued_ack_state.py::test_old_v6_closed_owners_restore_exact_scalar_and_resave_current[future] `
  --junitxml=artifacts/shared/ot756-port/sim-historical-state-focused-20261023-029.xml `
  -q
```

`sim-transport-state-focused-20261023-030`:

```powershell
.\.venv\Scripts\python.exe `
  -m `
  pytest `
  -p `
  no:faulthandler `
  tests/test_ot756_sim_state.py `
  tests/test_ot756_card_channel_state.py `
  tests/test_ot756_card_channel_five_register_state.py `
  --maxfail=1 `
  --junitxml=artifacts/shared/ot756-port/sim-transport-state-focused-20261023-030.xml `
  -q
```

These controlled native fragments and archive checks establish the stated
transport, host and persistence contracts. Native117 separately demonstrates
natural IRQ8 dispatch and its first architectural return. Full inserted-card
initialization, Home and independent-process settings durability were unverified
by these early batches; their later acceptance is linked above.

Six additional selected cases cover the changed manual epoch helpers.031 has
5PASS/1ERROR: the standalone signal fixture omitted its required profile.
032 then has1FAIL because that bare CoreMachine has no instruction counter.
The final fixture supplies an explicit battery-disabled profile and retains
its original timer helper, rather than attaching a phone-only observer to it.
No assertion or production behavior changes.033 passes that one case, yielding
**230 distinct selected passing identities** across the preserved batches.
The final fixture-only tree is
`786829706a77c7e0c961b6de697083954c1ae136ee53820ee3d3817e8b5bf8a5`.
031/032/033 reports are `sim-epoch-helpers-focused-20261023-031.json`,
`sim-signal-epoch-fixture-repair-20261023-032.json` and
`sim-signal-epoch-fixture-repair-20261023-033.json`; the manifests contain exact
selectors, original outcomes and source pins. These are six representative
cases, not full module coverage.

The capability metadata update additionally passes7 selected registry checks
across all three registered devices in`sim-definition-focused-20261023-034`:
`test_bundled_models_and_entrypoints_are_discoverable_and_immutable`,
`test_state_adapter_is_selected_by_the_bundled_contract` and
`test_host_defaults_use_phone_numpad_and_device_rotation_preference` from
`tests/test_device_definitions.py`. This brings the selected final union to237;
it is not firmware-dependent regression coverage for the other devices.
The metadata-only registry tree is
`d257274335510d6ec06a15d1f67e6308639d826847491259b5380848b5a5c290`;
034 report SHA256 is`d018865cdfa5ffc8386dee9a6949b26d2536a3fb9d5bb8f15a385b6689e99607`.

## Native117: inserted reset reaches ATR completion

**CONFIRMED — original reset with HLE and passive CPU-only observation.**
The public `reset(sim_inserted=True)` starts at PC0/CPSRD3 with zero work,
retaining only completed NOR and durable card data from116p12. Source CPU,
work, NOR and card/controller fields remain unchanged. No guest state, callback,
ATR or cause is injected at reset.

At32090Q the delayed controller reset supplies backend ATR`3B00`. The firmware
dispatches actual source8 twice through B46071 and consumes both bytes. The
first handler performs its final status read, returns through low214/218/2B8
and resumes at1B33E with all16 registers/CPSR matching its saved IRQ context.
The second reaches original ATR-complete B4519E, then stops before its final
status read on halfword counter access`0600900C` at PC`03B41F04`, LR`03B41F01`,
SP`0003C2A0`, Thumb/SVC CPSR33. Second exception return and a SIM-ready UI
are not claimed.

Whole result **FAIL1**,32094Q/10706075 instruction entries/404 IRQ entries,
with no finalization/observer errors or remaining observer hooks. The frozen
executable/test fingerprint is`bd1389666d66175690c306d21151d53d5c9168a894b1a41d9f35b728ce06816f`.
Ignored `native-sim-reset-117/run-manifest.json` SHA256 is
`165764816a65409182483f0524e266b764c69418aed272f594b19daa2a033a2b`.
The ordinary pre-card checkpoint117p32 is32000 opportunities from reset
(31992 completed board quanta), archive SHA256
`05fa66ed12f9610f4eea51a706187555d77a0bce18eb5793dbc5ccb15c806ba4`,
sidecar`6f807b22f0fab52ef1392703325e0b927e59f767a64d47b72587481cdf4e095c`.
Its timer-bank configuration and stopped clock require a real bounded counter
model; a fixed successful status would bypass the native timeout protocol.
