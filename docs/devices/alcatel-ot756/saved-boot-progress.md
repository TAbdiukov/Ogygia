# Saved boot progress

Boot investigation continues from save states. Another fresh-reset acceptance
run is deferred until the native startup path works. A restored run retains its
original-reset lineage; it does not establish a new cold boot, durable settings,
Home or SIM behavior.

The model's version-2 state adapter accepts one historical configuration pair:
mailbox `ot756-source0-native-resource-mailbox-tx-v1` and Source0
`ot756-owned-dual-timer-source0-status-frame-packet-v3`. Every other policy,
profile option, firmware hash, CPU and backend identity must still match.
Before remapping or copying saved memory, it validates the actual graph
attachments and exact component schemas. The old mailbox must be idle,
unpublished and empty; Source0 must have no active event, handler or program.
Its retired timer history and receipt are retained.

The constructor supplies only the new inactive mailbox fields and a separate
empty history deque. The loader restores the original CPU, RAM, NOR, clocks,
interrupts and existing device state, then runs all current state validators.
There is no archive rewrite, CPU adjustment or guest-memory patch. Current
archives must contain the new component fields. Active historical mailbox
transactions and mixed policy pairs are rejected.

`ot756-20261018-mailbox-legacy-state-001` passed **13 checks, zero failures or
skips**: ten compatibility cases and three existing state/reset/stop-boundary
cases. The controlled positive fixture retires real queued/deadline operations,
encodes their idle state with the old schema, and checks full CPU, all mapped
memory hashes, NOR and device histories before/after normal loading and
re-saving. The original live machine remains unchanged. This is a controlled
state-format test, not firmware boot acceptance.

Its unchanged code/test fingerprint is
`0c4d87b49fdd7c09e27aad2c04666227bb6f5f07a3213427c1770ebfae9beea6`;
console/host times are23.06/25.1654538 seconds. The ignored report is
`artifacts/shared/ot756-port/ot756-20261018-mailbox-legacy-state-001.json`,
SHA-256 `4da88443766a7ef019bad8d2ed2a26f468ce835f07d313695751953148f7d6b6`.

The actual earlier original-reset checkpoint, SHA-256
`4dd6fff5c73c9169ff2a0dedf63faee27937dd1aaac774a4d5435dc1e7948811`,
loads through the ordinary loader in `first-boot-mailbox-v2-resume-001`.
Its full saved CPU matches its original checkpoint metadata. Native execution
then reaches the new ready interrupt before a separate flag guard stops it;
that whole run is **FAIL**, not boot success. The source checkpoint is unchanged.
The [flag correction and subsequent native transmission](dsp-mailbox.md#native-ready-transmission-and-flag-correction)
retain their own later fingerprint and result.

The ignored progress launcher saves numbered immutable archive/metadata pairs
only after ordinary `Machine.run` budget returns. It preserves the original
checkpoint metadata and parent hashes, verifies CPU/work/time before and after
capture, and records unsafe boundaries as skips. Its v2 integrity check aborts
if a failed capture changed CPU/work or that equality cannot be established.
It never clears a halt, pending operation or bus lease to force a save.

Resume002 saves four progress checkpoints. `native-debug-receive-probe-029`
then loads the fourth through the normal current loader, with full CPU/work/time
matching the sidecar. It reaches the same next debug guard and saves four closer
checkpoints. Resume003 loads the latest of those, passes both observed16/20-byte
receive streams and saves another checkpoint at quanta32721, ticks1047072.
That archive has SHA-256
`b8b8f950a18708894b4867a680c4a013e822e52fa17d99bf0b339da08bc0b24f`.
The separate `boot-progress-restore-check-001` loads it with matching CPU/work/time
and runs its deliberately bounded single opportunity: **BUDGET_EXHAUSTED**,
semantic exit2, not boot acceptance. The PowerShell tool invocation reports
process exit1; Python and the run manifest retain result/status2 explicitly.

The original progress launcher hash is `ea1fb8a53f1aee769fd3689f8e63396aacd66c900c02a323af44077ba2dc2698`;
its separate v2 hash is `1b9e7393c8de49c3528f3c552b011442d52b848e5ebf3883e9076b98643dbb43`.
They remain ignored investigation tools, not packaged runtime dependencies.
These are restored continuations; no fresh guest reset was executed.

The later resume004 saves quanta32921; probe030 loads that and saves a closer
checkpoint at quanta33071. Resume005 loads that third probe030 archive normally,
passes the new card prefix, and reaches the next strict C300 write. Its source
archive/metadata hashes are
`d45a5f5c45dca1c9c9bbb71a8507553213f079f8f6f611b41a895d8fa9e9ddaa` /
`e8a59e527362bf64c9c27d3a1e74aecd615269df2a06ec905115d288499ed5b0`.
This is the closest verified saved progress for the [next card-channel contract](card-channel.md).

Use `phoneemu.savestates.load_state(machine, path)` and retain its returned
replacement. Save only at a stopped, safe boundary using `save_state`; never
clear a halt or unfinished transaction to make a checkpoint saveable. Each
progress checkpoint belongs under ignored model artifacts, with its image,
profile, code fingerprint, saved CPU/work/time, parent archive identity and
outcome recorded separately. The diagnostic launcher currently has no public
save/load flags or five-slot window controls. Full regression remains deferred.
