# Historical saved boot progress

This preserves the saved-state investigation before native Home acceptance.
Its "latest" and "current" checkpoint descriptions refer to their recorded
bring-up revisions, not a recommended checkpoint for later builds. Subsequent
[native Home acceptance](home-acceptance.md), [SIM initialization](sim-card.md)
and [NOR-only language persistence](settings-evidence.md) supersede the early
unverified status below. For operation use [the device guide](README.md).

A restored run retains its original-reset lineage; it does not establish a new
cold boot or independent persistence acceptance. Exact firmware, profile and
state-policy compatibility still apply when inspecting these archives.

The nearest ordinary checkpoint is
`native-nosim-resume-110/progress-0031.ppst`, SHA256
`23508984143170489fb737c760b4e4ef57d610a0432b612894585e4324e3bcb5`;
sidecar `edc0e23b6384b92d7431ecb73fe73a3ee8a72eae10cb68c60a786df2da3f7e17`.
It preserves93699Q under the general NOR writer policy.110 then reaches a
separate Source0 FIRST event-kind check at93911Q. No-SIM remains unobserved.

The preceding ordinary checkpoint is108's `progress-0013.ppst`, before its
NOR byte-lane ancestor-frame restriction. The earlier passive checkpoint
`native-deadline-latch-entry-107/pre-deadline-high.ppst`, SHA256
`45db77c25ad51f0edc13e0e4f9b51feec190b2c18b97ef9aae208dc875468354`,
preserves LOW20 staged with pending cause19 before original HIGH176C0. The
[deadline guide](deadline-timer.md) records its exact identity, normal V4
restoration and108's separate terminal stop. Neither is a completed boot.

The preceding checkpoint is
`native-power10-entry-105/pre-power10.ppst`, SHA256
`fd1bc8704b5a624e90e03dd8cf844ca726e3c835ef92df2f45394e36f1030372`;
sidecar SHA256 `91863544c5f7687362f7268e69de69465dc7e6a9ec0ac91792470223d70858ec`.
It is a passive pre-STRH stop at03B4294E,71452Q, with the real nested Source0
owner retained under v9/Deadline-v3 policy. [Nested IRQ evidence](nested-irq.md)
records entry, body/header execution and focused coverage. No-SIM remains unseen.

The [latest continuation](boot-progress-2026-10-23.md) resumes after the original
native100/status0 battery output in097. Native098 draws a camera-themed startup
animation frame. The preceding address-field checkpoint is
`native-dma-entry-100/pre-dma.ppst`, SHA256
`2d1b0405d3723be04924719b9145a0d0a984b5cb1820e9ec5bf226e84bdede7a`;
sidecar SHA256 `90e9ee6d3a21dbc674bf68ced908b3558009a6007b63eddebeabff8fa0892e24`.
It stops diagnostically before the original STRH at03BB90F6,71350Q. Native102
normally loads it under general address-field storage and executes that setup,
then reaches a later Source0 frame check at71449Q. No instruction
or register is patched. The physical engine behind those address fields remains
UNKNOWN despite the historical diagnostic name. No-SIM remains unobserved.

The full-battery policy normally
adopts051p20 only after proving saved calibration/sample RAM is untouched,
SPI/NOR owners are idle and the protected ARRAY alias is original. An old
late calibrated state cannot silently change policy. Current full-policy
096p2 at34992Q is available for later boot work; the subsequent096 stop is a
missing allocation helper in a NOR-tail path, not a battery failure. Its
archive identity, prior bounded probes and actual report stores are recorded
in the battery guide. The continuation above supersedes that historical stop.

Current [mailbox availability](mailbox-availability.md) uses explicit31-field
DSP state and a coordinated Source0 identity. Only quiescent historical
transport owners migrate. Normal075p2 loading is observed in081; later085
continues normally from083/084 progress and saves a new current-policy archive.
Historical schema descriptions below apply to their original revisions.

The [stable queued ACK](source0-mailbox-availability.md#a-queued-acknowledgment-survives-journal-aging)
adds an explicit Source0v7 completed-generation scalar. The latest safe ordinary
checkpoint is `native-stable-queued-ack-resume-087/progress-0008.ppst`, SHA-256
`ce125b1b250b8661f8773b0fdb2dd7111cf7785757f27168bf9b51e40d2f2d67`;
sidecar SHA-256
`ae98ea5a8effba01327cc0467a0b8a635d4f55d82a69a4133f05b3b8b07a6b88`.
It retains61992 quanta,15743738 instruction entries and1344 IRQs. Native088
normally loads it and reaches the missing GIF-open-shaped0400193C import;
it does not reach No-SIM or new LCD pixels. Old v6/v2 states migrate only
closed owners with matching completed-generation evidence. No save-state
snapshot is evidence of settings durability through a NOR-only cold restart.

The later [GIF-enabled continuation](gif-library.md) saves a completed decoder
checkpoint at `native-gif-library-resume-091/progress-0008.ppst`, SHA-256
`7eaa1ac511e2e8e870c2d73aba7b282c64b48d2da79e639a465dad5aae7cf6b2`;
sidecar `82e2d7139c1d60b64830a66a84d9d35b31a4a85e754409ce07ad30202e5f8ba1`.
It retains64792Q/17371111 instruction entries/1431 IRQs and no active GIF
session. It is the latest useful state for the simultaneous timer admission
stop in092. Completed GIF sessions can save/load with native backing proofs;
an active native GIF callback cannot currently be saved. Exact older states
retain their complete identities and add only an empty constructor component.

Source0v8 then saves `native-source0-arbitration-resume-093/progress-0002.ppst`,
SHA-256 `7cae1a3e2ccaf36bf0b8db6391fafff89cf1019bc47925fae2ce14cc566c473c`;
sidecar `79f2a9021a252c847ddf7b518a4213fe7f7e7497807c44f7e3ab29d60391fd10`.
It is the latest useful state for the new NOR-property caller stop.093's
terminal LCD capture contains a native battery warning; this is not yet No-SIM.

The earlier mailbox-only revision accepted the historical configuration pair:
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

## Declared pre-bank compatibility

The first live-bank revision records an independent
`card_channel_config_policy`. In addition to its exact current configuration,
three explicit historical compositions were declared:

| Card-bank schema | Mailbox / Source0 policy pair |
| --- | --- |
| Explicit current component | Old v1 / v3 pair |
| Pre-bank: component wholly absent | Current v2 / v4 pair |
| Pre-bank: component wholly absent | Old v1 / v3 pair |

Every other profile, policy, firmware, CPU and backend identity stays exact.
The prior old-mailbox idle/empty-schema restrictions still apply to its old
pair; its retired timer history is preserved.

Before remapping or restoring memory, pre-bank admission requires the exact old
Board/Aux fields and attachment references, a dedicated typed phase-specific
Aux register dictionary, and no pending host work or live bus transaction. No
Card class, orphaned bank node or Board attribute may be smuggled into that old
schema. Valid Aux reset0, active1–28 and retired29 phases remain representable;
the unchanged complete auxiliary validator proves any retained live lease after
hydration. The shared loader leaves only the new constructor's pristine bank
attached. It does not rewrite an archive or adjust CPU, RAM, NOR, timers or the
old auxiliary snapshot.

Current-configuration archives must explicitly include the unique typed Card
component, its machine back-reference and its own configuration dictionary.
The exact fields are `machine`, `initialized` and `configuration`: false means
an empty bank; true means exactly four uint16 register values. Missing current
fields, mixed schema/policy presence, aliased storage and foreign identities
reject. Full current validators run before the returned replacement is adopted.
Ordinary re-saving records the current schema. Saving or loading never seeds
the bank; a later owned native access alone may copy completed Aux29.

The controlled compatibility selection covers Aux0/2/29 replacement
loads, current re-saves, full banked CPU/prior graph/blob/backed-memory equality
and nine schema/identity/storage rejections. All twelve new cases pass within the165-check selection documented in
[card-channel](card-channel.md#live-configuration-bank). Resume006 normally
loads the original saved33071 progress and passes the native configuration/reset
helpers, then stops at a distinct later activation store. This result is separate
from earlier mailbox compatibility13 and pulse68 evidence. No fresh reset or boot acceptance
is implied.

## Four-register v1 to five-register v2

The live bank's v2 policy stores C30C in addition to its previous four registers.
A fourth historical composition is declared: old card-bank v1 with the exact
current mailbox/Source0 pair. Its unique three-field component and four typed
registers must be explicit; an initialized bank additionally requires a valid,
fully retired Aux29 snapshot. No old-card/old-mailbox extra combination is added.

Only the newly constructed replacement may receive an excluded host-only restore
receipt after pre-memory schema validation. That receipt is unsaveable and grants
no bus access. After the original auxiliary validator, restoration derives only
C30C from its unchanged A000 snapshot and preserves every saved live value.
Dormant old banks remain empty. The receipt is consumed before normal validators
and adoption. No archived bytes, CPU, guest RAM, NOR, device clocks or old snapshot
are rewritten. Current v2 states must carry all five keys; missing keys and
serialized receipts reject. Ten focused controls include full-state replacement
loads/resaves and malformed/current/foreign rejection; see the122-check result
in [card-channel](card-channel.md#native-no-byte-cleanup). Probe034 actually loads
033's unmodified v1 state through this path and advances its native cleanup.

## First native A8 receive and the pre-RX composition

Mailbox v3/Source0 v5 add explicit receive state while preserving the same
profile, CPU, backing and adapter version2. All four older identity variants
retain their exact position and contents; a fifth admits exactly the former
v2/v4 mailbox pair with the current five-register card bank. Its old schema
must omit all9 DSP/3 Source0 RX fields and all hidden RX containers. Only
constructor-pristine zero/None/empty defaults survive in the new replacement.
No event, packet, CPU/RAM/NOR write or time advance occurs during loading.
Current identities must explicitly serialize dedicated RX history and every
field; missing/aliased/foreign data rejects before adoption.

Native024 normally restores023/progress0010 through this path. Later positive
epochs arm/deliver the bounded reply, native IRQ/copy/ACK/deferred work runs,
and the registered parser clears5038. Ordinary025 saves that progressed guest;
026 normally restores025/progress0010 before preserving the next selector guard.
Those archives are complete diagnostic state, not durable-settings NOR-only
restart evidence. No-SIM/Home/new pixels and insertion remain unobserved.

The current focused161 selection covers new10 compatibility cases and all32
older mailbox/card state checks alongside transport/timer cases. Full CPU,
graph/blob/backing comparisons and rejection assertions are retained. Its
command, fingerprint, native evidence and historical failures are recorded in
[DSP mailbox evidence](dsp-mailbox.md#controlled-checks-and-native-continuation).

## Record-C and descriptor continuation

Native035 preserves its whole FAIL at the second9800 descriptor after11 more
NOR programs. Passive036 captures the original channel2 frame without guest
writes. Normal restored037/038 then complete823/2364 further NOR operations;
both are **BUDGET_EXHAUSTED2**, not boot passes. Native039 adds1150 programs
before **FAIL1** at byte read0600A818, PC03B71A18/LR03B71A0D/SP0314C804,
CPSR60000033. Final work is87555Q/40077984 instruction entries/2801760 virtual
ticks;4526 NOR operations are complete with none pending. No new LCD pixels,
No-SIM/Home or durable settings are observed. All finalization error lists are
empty. These runs precede the final unowned-3C540 dispatcher correction and
have separately recorded fingerprints; they are not relabeled final-tree runs.

Latest ordinary safe state is
`first-boot-quiet-nor-resume-039/progress-0003.ppst`,87386Q/39977068 entries,
archive SHA256 `5964ebf6a67eba9a9dc1c013059566de6e212531e074fcc685f65deb6b8f70df`,
sidecar `22009e6c385dbe9c339827e7ba5c023d2716f81c73b2aca75edda0074c9eecd6`.
Its next standard restore is NOT_RUN until continued. Original CPU/work/time
are unchanged by saves; no state or firmware input is rewritten.

## A800 continuation and host-only compression cache

Passive040 retains039's strict stop and captures its first byte-read context.
Its safe progress0003 normally loads into043. Original A800 open/configure/
close execute;043 is BUDGET_EXHAUSTED2 at89536Q/41832233 entries/2865152 ticks,
with6155 completed NOR operations, no pending NOR operation and no finalization
error. It adds no GUI/text observer hit or new LCD samples.

Latest043 safe state is `first-boot-a800-resume-043/progress-0020.ppst`, SHA256
3bea043c797f1a7a1e12948d7e2f2cce2e585f8999cf2093d0c3de7b2e063587;
sidecar4e0c9be52bd52e5c80b17a84b32a907a1774c4f561e3948f79c14df6cc88075e.
The host-only NOR compression cache is excluded from the state graph and is
reconstructed empty; guest state and state identities remain unchanged.
Its separate native044/045200-opportunity comparison and validation limits are
recorded in [performance evidence](performance.md#reusing-compressed-committed-nor-sectors).
Further continuation uses the normal loader, retaining all native CPU/RAM/NOR/
device work rather than replaying a fresh reset or editing an archive.

Native046 separately restores043p20 on final tested fingerprint
6ac711c2e80a8b5482cba7e006c6f04fdec09c5cd4aede0651dee4006fc38bd8.
It advances5000Q, completing3784 more NOR operations (total9939, pending none),
without an unsupported access or finalization error. Whole result is still
BUDGET_EXHAUSTED2; the logo remains the only LCD output. Final work is94536Q/
45998950 entries/3025152 ticks. Latest ordinary state is
`first-boot-cache-a800-resume-046/progress-0010.ppst`, SHA256
e97bba65d1631330aa482723143d45343a50706bf981672998917acade216bea,
sidecar80617b5a6993da1ec9e4309abd23a86938520c4af37ea5be878327e2931471eb.
It is normally restored by047. A completed NOR operation is not
a request retirement, native settings proof or screen milestone.

## Task1007 timeout and public logger

Native047 restores046p10 and reaches16404 completed NOR operations before
FAIL1 at task1007's first logger HIGH read. Passive048 reproduces that stop
and captures its original event11/tag9025 frame without changing guest state.
Its latest ordinary safe archive is
`native-task1007-logger-frame-probe-048/progress-0004.ppst`,102936Q/
53012385 instruction entries/3293952 virtual ticks, SHA256
`48a18b5f27ba6256692ab52f2f84a61b8039e31a826ba4a09a9de76e8c512763`;
sidecar `25ad68ceadd4a6994899a9cf49491a64db1b47daf4243171eecaba097c9dc196`.
It contains16340 completed NOR operations with none pending. ZIP-only
allocation/queue proof finds3 accepted requests including the active head.
The later fault-instant queue count was not captured.

Native049 normally restores that unmodified state through the returned
replacement, under the additive [public logger contract](error-log-timestamp.md).
It executes one native log publication with primary and ring HIGH/LOW samples,
both preserving frame2609,
then reaches error cleanup's unsupported task-origin queued-timer disable.
The passive wait/logger observer confirms the timeout callback at103009Q and
the task1007 kernel wait return0 with timeout byte1 at103010Q. All observer
errors are empty and read-only checks pass. Whole result is FAIL1 with no
finalization errors; final work103012Q/53082993 entries/3296384 ticks,
NOR16404/pendingNone. LCD remains the logo with10240 wire words; No-SIM/Home
and SIM insertion are unobserved.

049's executable/test fingerprint is
`b94b8d627f2b363f481d5be06bce12f2aef2356bacad699936476dde20013f88`;
manifest SHA256 `d3ebe1eae97258a02a82090e18a7017d92026eb2f4c7d533282826b295fa78e8`,
passive report `9215688ff8040b9373e76ab6003ae7b526395afd68f8857d27b43ff84301d1cd`.
It fails before its first100-opportunity checkpoint, so048p4 remains the
latest safe state. Neither error flags, CPU state, vectors nor archives were
edited. The [look-ahead](startup-lookahead.md) explains why a normal external
completion needs an earlier successful native initializer, rather than a late
IRQ injected into this unavailable-port lineage.

Final-tree050 repeats the same short048p4 continuation after the final
legacy-window correction. It has the same CPU, work/time, two logger receipts,
recent bus transactions and passive report as049, still wholeFAIL1. Its
fingerprint is `6a42563f7e5e9ed7dc69792b3c7ed39247d1b19028826d70ec24411d99e0a5ca`;
manifest SHA256 `efcfaef3ebd2f875b2e496b08242a61c5f61332dea7b187fdd13f1b1899b9db5`.
No full reset, regression or persistence rerun was performed.

The ignored development wrapper reproduces this boundary from the existing
local checkpoint. Use a new output directory each time; the saved profile
remains unchanged, and this command is expected to fail at the documented
error-cleanup guard. It is not a packaged boot-to-screen command.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/checkpoint_native_wait_logger_observer_candidate.py resume $env:OT756_FIRMWARE --config artifacts/devices/alcatel-ot756/hle-investigation/mailbox-profile-001.json --output artifacts/devices/alcatel-ot756/continuation-new-id --archive artifacts/devices/alcatel-ot756/native-task1007-logger-frame-probe-048/progress-0004.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-task1007-logger-frame-probe-048/progress-0004.json --max-quanta 1000 --progress-every 100 --progress-archive artifacts/devices/alcatel-ot756/continuation-new-id/progress.ppst --trace bootstrap,assertion,cpu,rom_hle,serial_fifo,serial --lcd-capture
```
