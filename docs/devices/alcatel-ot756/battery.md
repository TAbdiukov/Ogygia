# Virtual full battery

The supported image uses native calibration, ADC filtering, voltage status and
percentage calculations. `virtual_full_battery: true` supplies a full battery
through the board-control SPI protocol and a consistent immutable factory
ARRAY view. It is the default. `false` retains physical factory bytes and,
unless an explicit raw voltage input is configured, the historical finite serial
endpoints. These are virtual board policies;
electrical calibration and physical conversion latency remain UNKNOWN.

## Independent raw ADC input

`virtual_voltage_adc` optionally supplies an exact integer from 0 through 1023
for channel 0 through the same native CE/EA/A8 SPI protocol. Channel 2 remains
128. This input enables the protocol-owned ADC independently of the immutable
factory overlay. For an entirely original firmware ARRAY, select both:

```json
{"virtual_full_battery":false,"virtual_voltage_adc":500}
```

No native calibration, filtering, voltage status, percentage, power state, UI
field or firmware byte is supplied by the host. Firmware executes those
calculations using its original calibration. The raw sample's physical voltage
meaning remains an explicit virtual input rather than a recovered electrical
specification. The UART acquisition client neither reads the original image to
choose returned bytes nor substitutes original bytes for a failed read.

The supported original calibration makes sample 500 a coherent steady input.
Original `B3F87C` clamps the truncated quotient
`(350 * (V - 1364) + 189382) / 358` to 0..1023. Original battery type 1 uses
1351 high 1418, converting to 581, and 1353 low 1136, converting to 306.
Original 1349 hysteresis is 64 raw ADC counts. Sample 500 lies between
`306+64=370` and `581-64=517`, the normal-voltage interval in original
`B4003C`. Original 135F gauge anchors convert to
`140,306,337,369,410,433,771`, with percentages `0,10,20,40,70,90,100` from 1354;
original `B3FF38` therefore calculates 91% at sample 500. These are static
algorithm and metadata results, not a native cold-run acceptance. Sample 771
with original high threshold 581 retains its original high-voltage behavior.

The null default is omitted from profile snapshots, retaining the exact earlier
True/null full policy and False/null historical policy identities. An explicit
sample is part of state identity; retained conversion data and A8 wire records
must match configured channel samples. Explicit-sample states require their
exact current configuration and cannot adopt any historical state-policy
variant. The factory overlay remains controlled only by `virtual_full_battery`.

The 2026-10-29 raw-input selection passes **120 checks with zero
failures/errors/skips** against the external supported image: new input/bus/state
contracts, retained ADC protocol/native fragments, battery archive compatibility
and runtime profile defaults. New hardware tests use an untouched cold constructor
and declared bus inputs; they do not inject native frames, copy code into RAM or
invoke guest functions. Their reset CPU context remains unchanged. An initial
52-case run had one assertion-regex mismatch in a test expecting the existing
configuration rejection message; the corrected 120-case selection passes.
Native cold boot and UART acquisition remain separate acceptance evidence.

## Evidence and values

The current [OT-715 battery findings](../alcatel-ot715/ot715-virtual-battery.md)
establish the useful approach: provide a coherent ADC sample and calibration,
then observe the native result. OT-756's sample, resources and addresses were
recovered independently from its supported binary
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`
(16,777,216 bytes). OT-715's ADC800 is not used here.

| Finding | Confidence / evidence | Interpretation and limit |
| --- | --- | --- |
| `03B4766C` validates the factory block at `02FFC000` | CONFIRMED — binary and controlled native fixture | AA55 marker, payload `[02FFC034,02FFE8A4)`, complemented byte-sum checksum; native code publishes validity. |
| Tag13 index `03FCC474` and data `02FFCDD8` provide calibration | CONFIRMED — binary | 112 fields; 1300/1301 anchors529/179 and native scale358. Resource ownership and lookups remain native. |
| Native `03B47CEC` selects battery type1 | CONFIRMED — binary | A different ID sample cannot select the original row0 calibration. Physical battery chemistry is UNKNOWN. |
| 135F's full endpoint1612 converts to ADC771 | CONFIRMED — binary and controlled native conversion/gauge fixture | Native inverse conversion and gauge produce100. This alone does not establish a boot. |
| Original 1351 row1 high1418 converts to581, below the full sample771 | CONFIRMED — binary and controlled native fixture | Supplying771 alone produces native high-voltage status1; its GUI consequence is unverified. |
| SPI CE starts conversion; EA reads ready; A8 reads two big-endian bytes | CONFIRMED — binary and controlled native helper execution | `03B4ABE6`, `03B4AB92`, `03B4AC22`; channel0 is voltage, native selector5 maps to channel2 for battery ID. |

The full-battery policy supplies channel0=771 and channel2=128. Their physical
voltage/temperature meaning is not a recovered specification. It exposes a
one-tick transfer and two-tick conversion delay on ordinary positive board
epochs. Repeated reads do not advance time. ADC conversion completion and
result consumption are distinct, and result reads clear only the ADC's own
internal cause. No new CPU IRQ line is inferred.
An active SPI transfer requires its requested controller clock. After the CE
write completes, ADC conversion uses independent board time as virtual policy.

## Bounded factory view

`ot756-full-battery-factory-row1-v1` projects exactly two halfwords:

| Runtime address | Raw offset | Original | Virtual ARRAY value |
| --- | --- | --- | --- |
| `02FFCF42` | `7FCF42` | 1351 row1 high1418 | 1785, native ADC high940 |
| `02FFC00E` | `7FC00E` | Native checksum214A | Derived checksum20DA |

The high value is the existing original row0 value, used as an explicit
virtual margin. The remaining rows, gauge anchors and percent table remain
original. The external image and physical NOR baseline stay unchanged. These
four projected bytes are excluded from NOR deltas and are reconstructed from
the exact image/profile on reset or state load. Query/status/command responses
remain bus-owned. Protected writes retain their native error behavior, and
committed-store repair restores the projected ARRAY bytes before another
instruction can consume an unintended write. Instruction identity remains
checked against the physical original code.

## SPI service and lifecycle

`ot756-board-control-spi-calibrated-battery-v1` accepts the understood SPI wire
protocol for ordinary callers without task, stack or PC catalogs. It retains
register values, FIFO ownership, pending transfer/conversion deadlines,
completed samples and a bounded transaction journal. Existing configured
E0/B4/B2 inputs and the explicit F0 unavailable response share this transport.
Unknown commands, unsupported channels, malformed widths and conflicting
transaction owners fail diagnostically before the requested exchange starts.
The [second native descriptor](serial-evidence.md#full-battery-routing-and-native147-blocker)
uses the shared controller's opaque transmit service; its bytes are not ADC
commands. Slot1 command widths and battery samples remain unchanged.

The state identity includes both battery policies and the profile flag. A
current full-battery state cannot silently become the historical policy or
vice versa. An older state may adopt the full policy only while saved RAM and
serial/NOR ownership prove calibration and sampling have not begun. Saved
blob inspection precedes memory restoration. Only retired known SPI register
writes are replayed into the host peripheral model; CPU, RAM, clocks, native
flags and events are unchanged. Old states with converted calibration or ADC
activity must retain the historical profile or restart from an earlier state.

## Native reporting acceptance

**CONFIRMED — native saved-reset continuation097:** the original `03B4010E`
routine executes its sampling, filtering and gauge work, then stores status0
at `[R6]` (`03B4017A`) and percentage100 at `[R7]` (`03B4017E`). A passive
observer stops at `03B40180`, after both stores and before the native POP.
The caller's output bytes are0 and100. Factory validity is1, both native
battery-type bytes are1, raw/filter samples are771, native high threshold is940
and the two actual ADC conversions have completed. No report/cache, PC, flags,
message or screen is substituted by the host.

The last conversion starts at tick840960/epoch26280, becomes ready at
840992/26281, and is consumed at841056/26283. The stop is26284 quanta,
6,808,936 instruction entries and one IRQ entry. It is a battery-report
acceptance, not a completed boot or a rendered full-battery icon. No-SIM,
Home and insertion remain unobserved. Guest execution stops here at the user's
requested finish line.

The original run manifest is
`artifacts/devices/alcatel-ot756/native-full-battery-resume-097/run-manifest.json`,
SHA256 `ab3fde32288dce057f871407a0dfbab795e35e3801d31431a37394f1a1981a66`.
Its raw result is `BATTERY_FULL_REPORT`, exit0. Its outer result remains
**FAIL1** because concurrent test-tree edits changed the broad fingerprint;
that result has not been rewritten. The nine battery/shared-loader source
files remain byte-identical to the frozen source snapshot. The separate
scoped acceptance is
`hle-investigation/full-battery-2026-10-21/native-097-battery-acceptance.json`
under the model's ignored artifact directory, SHA256
`b23f0aecf646cf082efce677523d1e0e7339a5dd31d35609cb6ac26b57a86027`.

Continuation095 had already produced the native100 cache but exhausted its
budget (raw2, outer1 for concurrent edits). Public-getter-only probe096 later
fails at37488Q on an existing missing `RomLibrary._table_allocation` helper
used by a NOR-tail path (`PC0003C57A`, `LR03B70347`, `SP0314DCD8`, Thumb SVC).
It remains a separate future boot blocker;097
captures the earlier native routine's real output without entering that path.

## Reproduction and focused validation

`virtual_full_battery` defaults toTrue in an ordinary OT-756 profile; no C or
investigation script is a packaged runtime dependency. Use the existing
[diagnostic launch/profile procedure](README.md#run-and-configuration). Old
post-calibration states must use their original policy or an earlier state;
changing the flag in a late sidecar is not supported.

The reviewed local acceptance command is:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/full-battery-2026-10-21/run_full_battery_outputs.py resume $env:OT756_FIRMWARE --archive artifacts/devices/alcatel-ot756/native-external-link-reset-051/progress-0020.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-external-link-reset-051/progress-0020.json --output artifacts/devices/alcatel-ot756/native-full-battery-resume-097 --max-quanta 10000 --progress-every 1000 --lcd-capture
```

Use a new output directory for a repeat. The ignored observer script SHA256 is
`ff17eef7a93493aaa59323efb2c3f0ddbe63d62f682c962923a27a0be35c86fe`.
It uses the normal state loader and verifies CPU/work against the untouched
051p20 sidecar. The archived reset lineage remains recorded; this is not a
new cold-reset run. For later investigation,096p2 is an ordinary full-policy
state at34992Q, archive SHA256
`f4c7f59483cca279cfd4d457f0d081248cede36c174615fdab4e02eba2483519`.

The external image was configured through `OT756_FIRMWARE` for focused checks.
ADC046-r4 passes33 cases; factory/ARRAY/native-fragment and affected storage
selections pass48 distinct cases across the retained repair runs. Initial
fixture failures and broad concurrent changed-tree flags remain preserved.
State049-r2 passes121 selected cases before one stale catalog-count failure.
The58-case failed/not-run remainder passes in049-r4 after that fixture repair.
Between these checks a helper block was lost from the working file;049-r3's
NameError remains recorded. Restoring the exact native-tested source
(`state.py` SHA256 `8f7eeaee094a0ca7d8697e5f2c89c31d1685600af615e9290a62d4975820099e`)
resolves it. The loss's cause is unestablished. No new state semantics were
introduced by the restoration. All179 selected state/lifecycle/archive identities
now have passing results:35 new battery-state,134 affected old-state, one
OT-756 lifecycle and nine shared archive cases. This is a union of repair runs,
not a fresh179-case run.

The three disjoint groups total **260 distinct latest-passing checks**
(33 ADC +48 factory/storage +179 state). The external old-device firmware
routes were not exercised in this batch. These checks are separate from
native097 and from full repository coverage. Full regression remains
**DEFERRED** by the user.

Recorded focused selections below use `.\.venv\Scripts\python.exe -m pytest
-p no:faulthandler`; the report-specific `--junitxml` paths and `-q` are retained
in each ignored JSON manifest under `artifacts/shared/ot756-port/`.

| Run | Test arguments | Recorded outcome |
| --- | --- | --- |
| `battery-adc-focused-20261021-046-r4` | `tests/test_ot756_serial_adc.py` | 33PASS/0FAIL/0ERROR/0SKIP |
| `battery-factory-focused-20261021-048` | `tests/test_ot756_battery_factory.py` `tests/test_ot756_flash_execute.py::test_exact_pages_retain_the_eight_original_constructor_bodies` `tests/test_ot756_flash.py` | 30PASS/10FAIL/0ERROR/0SKIP |
| `battery-factory-focused-20261021-048-r2` | `tests/test_ot756_battery_factory.py` | 18PASS/2FAIL/0ERROR/0SKIP |
| `battery-factory-focused-20261021-048-r3` | `tests/test_ot756_battery_factory.py::test_original_conversion_stores_then_native_gauge_reports_full_without_overvoltage` | 1PASS/0FAIL/0ERROR/0SKIP |
| `battery-factory-focused-20261021-048-r4` | `tests/test_ot756_battery_factory.py::test_archive_replacement_keeps_overlay_derived_and_all_physical_storage_unmodified` `tests/test_ot756_flash_execute.py::test_state_rebuilds_host_execute_hooks_and_reset_cancels_only_unfinished_nor` `tests/test_ot756_flash_execute.py::test_incompatible_or_modified_execute_view_archive_cannot_change_live_machine` `tests/test_ot756_nor_compression_cache.py::test_standard_state_excludes_poisoned_host_cache_and_restores_guest_bytes_only` | 8PASS/0FAIL/0ERROR/0SKIP |
| `full-battery-state-focused-20261021-049-r2` | `tests/test_ot756_battery_state.py` `tests/test_ot756_nor_property_state.py` `tests/test_ot756_source0_v8_state.py` `tests/test_ot756_gif_state.py` `tests/test_ot756_queued_ack_state.py` `tests/test_ot756_mailbox_rx_state.py` `tests/test_ot756_mailbox_legacy_state.py` `tests/test_ot756_mailbox_transport_state.py` `tests/test_ot756_card_channel_state.py` `tests/test_ot756_card_channel_five_register_state.py` `tests/test_ot756_general_services.py::test_only_complete_previous_core_policy_is_admitted` `tests/test_ot756_general_services.py::test_previous_core_archive_loads_without_changing_guest_state` `tests/test_ot756_machine.py::test_external_state_roundtrip_and_foreign_identity_rejection` `tests/test_savestates.py::test_archive_resumes_ram_aliases_queues_nor_and_fresh_cpu` `tests/test_savestates.py::test_invalid_state_cannot_mutate_active_guest` | 121PASS/1FAIL/0ERROR/0SKIP |
| `full-battery-state-remainder-20261021-049-r4` | `tests/test_ot756_mailbox_legacy_state.py::test_only_the_joint_old_policy_pair_is_an_identity_variant` `tests/test_ot756_mailbox_legacy_state.py::test_old_idle_schema_load_preserves_real_mixed_timer_history_and_all_guest_state` `tests/test_ot756_mailbox_transport_state.py` `tests/test_ot756_card_channel_state.py` `tests/test_ot756_card_channel_five_register_state.py` `tests/test_ot756_general_services.py::test_only_complete_previous_core_policy_is_admitted` `tests/test_ot756_general_services.py::test_previous_core_archive_loads_without_changing_guest_state` `tests/test_ot756_machine.py::test_external_state_roundtrip_and_foreign_identity_rejection` `tests/test_savestates.py::test_archive_resumes_ram_aliases_queues_nor_and_fresh_cpu` `tests/test_savestates.py::test_invalid_state_cannot_mutate_active_guest` | 58PASS/0FAIL/0ERROR/0SKIP |
