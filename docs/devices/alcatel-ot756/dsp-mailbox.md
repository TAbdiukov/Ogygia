# OT756 native mailbox TX

The current contract is [general mailbox availability](mailbox-availability.md):
127 opaque bank words, caller-independent publication/demand, two bounded
known replies and native IRQ ownership. The narrow caller/packet contracts
below record earlier investigation stages and are superseded as runtime
permissions. Their native instruction observations remain historical evidence.

The final opt-in mailbox/tail selection has38 checks PASS. Earlier30/37 and
registry5 results retain separate provenance. A fresh-policy original-reset
checkpoint is saved; final resume003 publishes the native words/readback/
header/strobe and retires deadline18 ACK. Whole-run FAIL1 then occurs at a
different task2001 clock-query frame before callback drain. This does not
establish DSP execution, a reply, No-SIM, SIM insertion, Home or M4 acceptance.

## Evidence and boundary

**CONFIRMED native boundary:** query-status resume002 completes the first
task1008 E0 reply/cleanup, then its second transaction is preempted before RX
or cleanup. Native deadline18 STATUS4, index8 collection and disabled0/8000
programming execute. The original index8 callback reaches the first mailbox
halfword write, `06003804=045D` at `03B5D1FE`, LR `03CD22E5`, SP `3C270`.
That write was rejected by the earlier model. Whole-run FAIL1 and the
uncompleted final timer ACK remain preserved in [the query-status guide](task-query-status.md).

Read-only corrected probe018 captures this unexecuted instruction under the
same restored checkpoint. Its SHA-256 is
`19d98ea1a401589f4ca540a4d0ceb8906911ae5d447bceb6484a03384930402d`.
It confirms the original sparse copy ancestry, current interrupted task1008,
payload pointer/word count, descriptor index1 and code identities. Earlier
incorrect descriptor offsets were discarded before this accepted capture.

**BINARY:** the native producer builds four words: command045D, count4 and
the two halves of its original firmware resource pointer. Allocation through
`1CA32 ->125CC ->CD22B8 ->B72700` increments native mailbox-word and packet
counts. The copied callback invokes original `B5D1F8` to write four halfwords
at stride4 to `3804/3808/380C/3810`. No host code chooses the pointer, consumes
the queue, changes the callback, or substitutes a function return.

## Opt-in contract

`OT756Profile.virtual_dsp_mailbox` is an exact Boolean, default `false`.
Enabling it in a complete external diagnostic profile admits only this first
owned resource-pointer TX. It is a virtual mailbox-storage policy; physical
DSP operation and timing are UNKNOWN. OT715's offline DSP service supplies no
OT756 ABI, command result, native PC permission or reply bytes.

`ot756.dsp_mailbox.DspMailbox`, owned by `Board.dsp_mailbox`, progresses through
idle/staging/staged/readback/header/published. It retains only words written
through the original guarded STRH loop. Original `B5D20A` reads the same bank
back into the software header/payload ring; each read must match a previously
written slot. The native ring stores, header `0400` at `06003800`, native
sequence increment, and `0101` strobe at `06004000` all remain firmware
instructions. The live LR at the strobe is `B720BD`, the last nested readback
BL return; `16DB7` is its enclosing saved return.

Publication records TX only: completed DSP operations0, replies0. No epoch
hook, DSP firmware execution, ready/status result, receive packet, host audio
or IRQ cause is generated. Unknown initial reads, incoming RX, different
packets, wrong counts/strides/widths and unsupported consumers remain strict.
The 127-word hardware-bank bound is not permission to accept127 arbitrary
words; this first contract owns exactly four.

## Ownership and source0

The component checks actual image/copied bytes, typed source0 deadline event,
current IRQ/task/stack ownership, original descriptor/payload/native allocated
count and sparse initialized caller words. The active Board STRH tuple remains
live and must match the exact current halfword write. No validator clears that
lease. The Source0/Mailbox peer proof is pure and does not recurse through the
full source0 body validator.

Mailbox word count is byte `03166AEC`; packet count is `03167ACD`.
`03167ACF` is a distinct overflow flag and its existing zero guard stays intact.
The native TX/readback/header/strobe leave the counts4/1. The next native
source0 body clears word count at `16C9A`, then packet count at `16CA0`.
Header publication itself clears neither count.

Source0's quiet0/0 path retains its existing behavior. Nonquiet counts require
the exact typed mailbox proof; all other status/frame/header/overflow, native
collector/index8 callback and final timer-poll guards remain. Published history
may authorize the finite next-body input prefix before its original counter
reset without rereading expired TX or readback frames. This creates no general
nonquiet IRQ permission and performs no timer acknowledgement itself.

## State and validation scope

The new allowed state class, independent `dsp_mailbox_policy`, strict profile
field and Source0 policyv3 enter configuration identity. Use a **fresh original
reset/checkpoint**; older query-only archives are rejected before replacement
construction. No migration, archive editing, saved-CPU repair or policy-digest
bypass is supported. This new transactional state differs from the earlier
unused query-guard correction, which changed no fields or policy.

An active TX frame lease expires after the fourth native payload store;
readback ownership expires after header publication. The final scalar record
and four known bank words survive normal reuse of old guest RAM. Immediate
instruction receipts distinguish actual retired stores/loads from direct host
callbacks, and pending header archives account for the original `B720C6`
software count store before the hardware header write. State reconstruction
uses the typed RomLibrary proof and has no independent firmware cache.

**FIXTURE:** one controlled original packet/queue/allocator/copy/readback/
header/strobe fragment check passes, with explicit synthetic task/IRQ and
transport prerequisites. It verifies the native four-word bank, header0400,
strobe0101, sequence1, native counts4/1 and released owner; DSP completed0/
replies0 and the still-unacknowledged deadline event are asserted. It is not
an original-reset or architectural IRQ-return test.

Report `artifacts/shared/ot756-port/ot756-20261018-mailbox-fragment-001.json`
records **1PASS/0FAIL/0ERROR/0SKIP**, 1.17 console/2.535452 host seconds, unchanged
fingerprint `e74c6318c83ba755c72772f2a441e8d189525f3b46d87154e048cacad7cf51e4`.
Report SHA-256 is
`2aff679bc204aa3331bf3a988a09896f055a0516f235bbfb246f15eb72052061`.
The subsequent selected batch records **30PASS/0FAIL/0ERROR/0SKIP**:
26 mailbox cases plus four retained deadline18/source0/machine checks,
22.36 console/23.0914277 host seconds. It covers original fragments,
replacement archives, the actual post-read/pre-STRH boundary, the native
software count store before the hardware header, strict ownership and
unwritten/unsupported accesses. The earlier single fragment overlaps this
batch and is not added as a31st distinct case.

`ot756-20261018-mailbox-focused-001.json` preserves `tree_unchanged=false`:
fingerprint `f78b1ce28231837ded26a9866d6da5fb2551b52c9a8a854f061ab594a8cebe7c`
changed to `1f12a25ab596d7bc6909eb1955a8b8b85b38a6c8026e058f3f397e8a205a0df9`
during the authorized descriptive mailbox-row addition to the device
definition. All141 captured production/test hashes remain unchanged, checked
against the current files. The entrypoints, backend, state adapter and
profile/default metadata are unchanged. This is not described as an
unchanged-fingerprint run.

The separate registry report `ot756-20261018-mailbox-registry-001.json` has
**5PASS/0FAIL/0ERROR/0SKIP**, 0.55 console/1.2481128 host seconds, at the stable
final `1f12a25a…` fingerprint. These reports and the attribution note are under
`artifacts/shared/ot756-port/`; SHA-256 values are respectively
`984b72adc2fb3f08dfb50c4e1f81e0c89aff8a876344b55a8fb153e73e44edad`,
`de0f25e13d9f6bf5f93f91196126707ccaa488411924c531e8b5df38f3a6f122` and
`16e3659b59ddd0007a85fca2860dfdc2ef5ce21f3d72e9690a3c75b72a2b21f0`
(`ot756-20261018-mailbox-focused-001-tree-note.json`).

## Fresh checkpoint and native publication

`first-boot-mailbox-v1-checkpoint-001` is **STOPPED/exit0, SAVED**, 227.2678786
host seconds, at the stable `1f12a25a…` fingerprint. The 6,806,856-byte archive
has SHA-256 `4dd6fff5c73c9169ff2a0dedf63faee27937dd1aaac774a4d5435dc1e7948811`,
configuration identity
`a70caf47996e37a4fb0541fb1020871d8975e0e1924caace464f5810fe27ed82`
and checkpoint metadata SHA-256
`e76e09c7e23f2a644dff90a303bf05acd000331cfa6a77864aad2514136744dc`.
It saves the original cold prefix before the later mailbox transaction;
checkpoint exit0 is not whole-boot completion.

**CONFIRMED native execution with virtual storage:** ordinary returned-
replacement `first-boot-mailbox-v1-resume-001` writes all four packet words,
executes all four same-bank readback loads and the original software-ring
stores, then publishes header0400/strobe0101/sequence1. The scalar publication
record is generation2/TCB1EFC/frame407, ticks1041440/epoch32545. The owner is
released and phasepublished/read_cursor4; completed DSP operations0/replies0
remain explicit. No external DSP result or receive packet is supplied.

Whole-run **FAIL1** occurs later at the original source0 timing LDRH `16DE2`,
SP `3C2C8`, LR `03B76B43`, CPSR `33`. A native R6=1 deferred-request branch
has changed the live LR from the quiet-path assumption `16DC9`. This guard
boundary is preserved as the resume001 failure; no return is fabricated. Final
deadline18 ACK is not retired: source0 stays ack-ready/counter_serviced0,
inputs.last30false. The second task1008 query still has two RX tokens and has
not performed its native RX/cleanup.

The run keeps fingerprint `1f12a25ab596d7bc6909eb1955a8b8b85b38a6c8026e058f3f397e8a205a0df9`
before/after. Work is32547 quanta/32555000 requested instructions/11722478
instruction entries, final1041504ticks/32547epoch, 9.134864 host seconds,
with no diagnostic finalization errors. Summary SHA-256 is
`b105ba6cb9cd2fab5785602e7a58babbc5ec909d732911ada95adb179d0c081e`;
run-manifest SHA-256 is
`c5bf93ccc320c2d3ef94578cd6302f988ed47ce5dfab197757acf1e8be011f72`.
These are restored-segment observations, not a fresh completed boot or a new
display/readiness milestone. The device metadata remains the frozen pre-run
description; this section records the later scoped native publication.
Earlier query29 and whole resume002 FAIL belong to their unchanged historical
fingerprint, not validation of this new mailbox tree. Full regressions remain
deferred by the user for two milestones; prior G1 failures/stops stay closed.

## Narrow native return-path correction

The subsequent guard correction admits `B76B43` only after this same typed
mailbox publication and source0 deadline service. At the final timing read it
requires the original Thumb/SVC/R8/R10/gate context, native R4/R6 branch values,
masked source19 cause and the native queued kind0/callback1576D/argument0
record, alongside the pinned original code. The final status poll joins
the already accepted timing receipt; it does not reread a consumed queue.
Retired receipt validation joins scalar publication and service records without
reopening old IRQ/TX frames.

There are no new state fields, wire values, profile inputs or policy-version
changes in this correction. The existing idle mailbox-v1 checkpoint retains
its exact configuration identity and can be restored normally; no archive
mutation or migration is needed. The earlier query-only policy still requires
the fresh mailbox checkpoint described above. The first repair selection
passes37 cases at `9123a092…` (22.35 console/23.1052114 host seconds); its
separate resume002 reaches the later worker query. The final revision removes
the passive instruction-history suffix condition: restoring an unexecuted
instruction legitimately repeats that history entry. Exact native code,
context, publication, queue and cause proofs remain; no observer history is a
guest-state permission. An added actual pre-LDRH archive checks this boundary
without CPU or RAM repair.

Final `ot756-20261018-mailbox-tail-archives-001.json` records
**38PASS/0FAIL/0ERROR/0SKIP** (tail9, mailbox26, retained3), 33.42 console/
34.2856272 host seconds, unchanged fingerprint
`e9098a0d430867e1d90bbb9f24e315e6373b6fde56a4fb4209236644166490ce`.
It includes three actual timing/poll archive boundaries and negative
R8/R10/gate/queue/cause/code cases. Report SHA-256 is
`f2bc29d380247109ea35aebe2c30a3e7f3177a753370536136281433c7c805c4`.
Earlier `ot756-20261018-mailbox-tail-001.json` SHA-256 is
`384ba39a4706b3457730dae380b715f3db0ab91335e7f0057188c998e519994c`.
These overlapping selections are not added together.

## Final restored proof and next boundary

`first-boot-mailbox-v1-resume-003` uses that same unchanged `e9098a0d…` tree
and untouched saved checkpoint. It repeats native publication, then retires
the original source0 final8000 poll for deadline generation2 at1041472ticks/
32546epoch. Source0 is idle/counter_serviced1/counter_acknowledged_generation2;
the deadline due/counter-event witnesses are cleared through the owned ACK.
Native source19 service deasserts its cause. This is native timer/deferred-work
progress; no callback completion is claimed.

Whole-run **FAIL1** is now the separate task2001 field getter at `15538`,
LR `1D303`, SP `0314FDF8`, CPSR `20000033`. Its callback-drain caller uses a
different frame from the earlier admitted task2001 route; the original guard
stays strict. The second task1008 query remains complete/RX2/calls1. Mailbox
published1/completed0/replies0, and no DSP receive/result is invented.

Resume003 records32548 quanta/32556000 requested instructions/11723626 entries,
1041536ticks/32548epoch, host8.0266168 seconds, no finalization errors.
Summary SHA-256 is
`4b7d786e8d9ccd5524261cdcb5d5617facadcd5d62281a6ed202e2fff4bc3e55`;
manifest SHA-256 is
`1b89fac8dc2e1cc0978791622757f1df2a9a401f4b60f249b448e05f36e5f62d`.
Earlier resume002 is a distinct unchanged `9123a092…` run with the same work
and terminal boundary, host6.4517341 seconds; its summary/manifest hashes are
`1b2b6b9439f6d1a63c5f924c843ab90904e4ee918d75a463d90f3dbdc01483db`/
`11f6cf9bd974e973605f3c69628c7e2085c9285d2248f599ac2a6304f75f1d02`.
Neither restored run is a fresh completed boot, No-SIM/SIM/Home or M4/G1 pass.

## Ordinary diagnostic reproduction

Use the external supported firmware and an external material-input JSON
containing the three explicitly chosen `virtual_property_word`,
`virtual_property_pair` and `virtual_nor_property` fields described in
[property input](property-word.md), [serial material](serial-material.md)
and [NOR property](nor-property.md). Those chosen values remain outside
commits and make no physical-identity claim. The following constructs the
complete effective mailbox diagnostic profile, including current defaults;
the three material inputs must have the exact types and bounds in those
guides. Query status0 is explicit virtual data, not a recovered SIM status.

```powershell
$env:OT756_FIRMWARE = 'C:\external-firmware\ot756.bin'
$material = Get-Content -Raw 'C:\external-config\ot756-material.json' | ConvertFrom-Json
$mailboxConfig = 'C:\external-config\ot756-mailbox.json'
$mailboxProfile = [ordered]@{
    machine = 'alcatel-ot756'
    quantum = 1000
    virtual_reset_remap = $true
    rom_library_hle = $true
    virtual_revision_id = 8387
    hold_startup_contact = $true
    startup_latch = 16
    reset_cause = 1
    counter_ticks_per_opportunity = 32
    virtual_startup_sample = $true
    virtual_periodic_clock = $true
    virtual_property_word = $material.virtual_property_word
    virtual_property_pair = $material.virtual_property_pair
    virtual_nor_property = $material.virtual_nor_property
    virtual_task_query_status = 0
    virtual_dsp_mailbox = $true
}
[IO.File]::WriteAllText($mailboxConfig, ($mailboxProfile | ConvertTo-Json), [Text.UTF8Encoding]::new($false))
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --config $mailboxConfig --fresh-nvram --output artifacts/devices/alcatel-ot756/mailbox-cold-check --max-quanta 40000 --lcd-capture --trace bootstrap,assertion,cpu
```

Use a new output directory for an independent run. This ordinary original-reset
command needs no investigation observer or checkpoint launcher. It is a
bounded diagnostic command, not a command that promises whole-boot success;
the restored runs above retain their own exact origins and outcomes.
Controlled replacement archives test component state lifetime. Independent
native persistence/reopen or cold restart after publication is **NOT_RUN**;
settings persistence, DSP completion and native No-SIM/SIM output remain
unproved. Source1's P1024 and the32 raw ticks per opportunity are named virtual
policies, not recovered physical rates.

## Binary receive expectations, not an RX implementation

**CONFIRMED — BINARY:** the045D resource-publication callback can be drained
through the native completion table even with no incoming packet. It does not
require a fabricated DSP acknowledgement. The later actual selector request
`027C/FF06` belongs to a separate native A8 registration/parser path. Parser
`B4D260` consumes word1 high byte as status and low byte as selector; success
requires status0 and a match to the previously retained selector. For selector06,
`02A8/0006` is therefore only a **TENTATIVE virtual reply shape** compatible
with that consumer. It is neither implemented nor a recovered reply. Echoing
the outgoing `FF06` would select the native failure result.

Initial012B has a different A1 consumer. Original `CD6794` unconditionally
reads word10, so even its minimum bounded packet requires11 halfwords,
header `0BA1`; a one-word A1 “success ACK” cannot satisfy that consumer.
Word10 low byte1 selects native patch work at `B46A1A`. Conditional native
version checks and the72 immutable patch-packet extents remain separate work,
not an excuse to synthesize matching versions or skip the patch branch.

The static consumer evidence records55 exact instruction identities,22
original spans and72 patch extents, SHA-256
`fed820d3991810cc638940f38f552e68626f21d46f28d2c89d961cfca7826b6f`.
The receive proposal r2 is static design only, SHA-256
`9440bb3659935f31f6aff7c15dfb7d6e8fddb84d252bf856db52b4fd320f642a`.
Both ignored JSON files are in the model's `hle-investigation/timer-routes/`
as `mailbox-startup-reply-consumers-static.json` and
`mailbox-rx-minimal-contract-proposal-r2.json`. No RX delivery, A8/A1 response,
new status cause or receive ACK is currently enabled. Actual publication,
registration/filter/queue ownership and a native waiting/RX context must be
proved before choosing any named virtual delivery policy. Physical reply,
latency/parity, No-SIM/SIM and Home remain UNKNOWN or unobserved.

## One bounded selector TXready service

The opt-in mailbox v2 policy is
`ot756-native-resource-and-selector-txready-mailbox-v2`; Source0 uses
`ot756-owned-timers-mailbox-ready-source0-status-frame-v4`.
The first045D native publication retains its preceding proof and history.
Only the exact task2001 selector F6 store of already-backed4008=0 can retain
one ready trigger, after proving the native012B/027C/FF06 RAM queue. Default
`virtual_dsp_mailbox=false` retains the original stored-value behavior.

The virtual ready event becomes due only after that native store retires and
an existing time opportunity advances both tick and epoch. Its named minimum
is trigger tick+1; it does not advance time or infer physical DSP latency.
Source0 alone asserts line0. FIRST returns status1 only for this independent
generation and the current native flag mask04/queue proof. Original
`16D66 ->12020 ->B72134` drains the three words, followed by the original bank
readback, header0301, sequence2 and strobe0102. Native code clears only mask04;
the host does not clear/rearm it or consume the queue.

Final8000 requires a later epoch, the original body/tail and exact publication2.
Mailbox generation/service/ACK counters are independent from queued25 and
deadline18; mixed history selects each kind separately. Pure peer proofs avoid
validator recursion and preserve the exact live Board STRH lease. Retired
scalar joins reopen no expired TX/readback/trigger frame. Simultaneous events
before FIRST remain a diagnostic boundary; newly due other causes are retained.
This does not claim arbitrary simultaneous service. Completed DSP operations0,
RX replies0: no DSP firmware/result/version packet or native No-SIM/UI result
is invented by the ready service.

Three separate selections at unchanged `c049e428f7c9cbefb6490139a42e8f73ae95760ce10cc4c4d2fbe8ead3607888`:

| Report suffix | Result | Console / host seconds | SHA-256 |
| --- | --- | --- | --- |
| mailbox-txready-fragment-001 | 22PASS,0FAIL/ERROR/SKIP | 24.74 /26.3514492 | d4df23c9844398da45fc566d5e8e0a71bfa89c1d440d54453520fcd67fec8cb8 |
| mailbox-txready-retained-001 | 86PASS,0FAIL/ERROR/SKIP | 62.74 /63.4998077 | f0f5c556b52bb018329d6b7cc3b6877dd82eeb90003e9da089c33f5c30199657 |
| mailbox-txready-registry-001 | 5PASS,0FAIL/ERROR/SKIP | 0.81 /2.0521648 | 965b77e76a23fea1b15b925b38b9547d52cf240e9893289cf9f8c8df38eb5f2f |

The prefix is `ot756-20261018-`, under ignored `artifacts/shared/ot756-port/`.
These are113 disjoint selected checks on that tree, not a full suite. The22
controlled cases build real accepted timer programs/ACKs and execute native
045D and selector fragments with explicit outer task/IRQ prerequisites.
The86 roster includes26 old mailbox,9 tail,11 selector,37 Source0,2 mixed ACK
and one clearly synthetic retired-mailbox-journal grammar unit; the latter
claims no globally valid Source0/mailbox state, archive or native publication.
Later state-compatibility changes need their own attribution.

### Native ready transmission and flag correction

Restored `first-boot-mailbox-v2-resume-001` stopped at FIRST `16BD8`: the
original queue and all pointers still matched, but the flag was04 rather than
the fixture's24. Read-only probe028 preserves all three unchanged CPU/queue
observations. Original `B725F8..B72600` ORs mask04 before releasing the gate;
`16D5C` consumes mask04 and `16D8E` clears only that mask. Mask20's meaning
is UNKNOWN in this bounded path. This was an over-specific byte comparison,
not an early IRQ or a missing queue. The corrected guard tests the consumed
mask without writing any flag or relaxing packet/trigger ownership.

`ot756-20261018-mailbox-ready-flag-001` has **41PASS/0FAIL/0ERROR/0SKIP**:
31 ready-route cases plus10 legacy-state cases. The sixteen native archive
continuations cover both controlled00→04→00 and20→24→20 flag paths;
another case rejects FIRST with the required04 bit absent. Its unchanged
fingerprint is `1d9d76b4cf5d10d710a7346dcadc6313e53f4e6f963613c0aa5682d80e82fb51`,
46.72 console/47.9825064 host seconds; report SHA-256
`1513f83d89662f835856eef5189a03041f5f16ec5de0997fe338b7d4ea3d3c79`.
This later selection supersedes the flag assumption in the earlier22 cases,
without turning the earlier native failure into a pass.

On that tested tree, restored `first-boot-mailbox-v2-resume-002` completes the
native selector publication: packet012B/027C/FF06, header0301, strobe0102,
publication sequence2, mailbox generation1 serviced/acknowledged once.
The native flag is04 before dispatch, and the native queue drain/flag stores,
readback, header, strobe, body/tail and final8000 poll execute. No host callback
or receive packet is supplied. Whole-run **FAIL1** later remains at a distinct
CP14 debug-output guard. Completed DSP operations and RX replies remain0.
Summary/manifest SHA-256 values are
`eca073b5215a8ddf83a42e1d4aa500d0020c7d32827009778edf3998fcc6da28` /
`b977eb13774c019c7b88765221ac7062b61bc2e087b36229e34b82140f2b9536`.
No-SIM/Home/new LCD pixels, physical DSP timing and complete boot remain unproved.

[Restricted idle-state compatibility](saved-boot-progress.md) permits the old
pre-DSP checkpoint through the normal loader. New progress archives preserve
the native publication, retired timer history and the complete guest state;
they are not NOR-only persistence tests. Full regression is still deferred.

## Native NOR exclusion wait and A8 reply evidence

**CONFIRMED — binary and restored original-reset continuation:** native023
reaches81586Q but remains in copied NOR code at0003C5AE..3C5B4, polling
005038=1 before the original40/data programming sequence. This is a RAM
exclusion loop, not slow NOR command emulation. The original source is
02FFF9DA/raw7FF9DA. Its task is1DFC, declared stack0314DB38+3E8, entryB6EFBD.

Original B4D218 sets bit0 through B47C2C, takes frame-power8, saves callback
at0316979C+28 and sends027C with selector/status FF06. Original B4D2A0
registers A8 with B4D261. Parser B4D260 consumes the second halfword's
low-byte selector/high-byte status, releases frame-power8, clears bit0 through
the original setter, marks availability+33 and invokes the saved callback.
No host write to5038 or callback invocation is justified by this evidence.
The interpretation as a DSP exclusion/grant protocol is **STRONG INFERENCE**;
physical DSP implementation, success values and latency remain UNKNOWN.

The earlier prospective r2 report's unpublished-request/no-observed-wait
limitations are superseded by the accepted selector TX and this native wait.
Immutable native013→023 comparison retains publication2, ready retirement,
selector6, availability0, callbackB4D02B, A8 registration and empty TX/RX queues.
The original045D resource completion already retired at producer/consumer1/1;
there is no evidence for another resource ACK or an A1 reply here.

**Correction — binary and checkpoint:** all eight031699C4 filter words are
zero. That filter belongs to the separate selected-forwarding path, not raw
1568C→1D348→1C3BC→CC8FE4→B4D35C→native task1007 dispatch. It must not be
required or host-set for raw A8 reception. The older r2 filter prerequisite
is preserved as superseded investigation history, not a runtime requirement.
Bounded comparison reports are `native013-023-mailbox-wait-comparison.json`
(SHA-256 acdd7eb855fb55fe4783ad7c866ccbc5ab5dc4fcfa4e6f915e9660c115d8231f)
and `native023-immutable-progress-nor-exclusion-review.json`
(SHA-2568f45fe9c3cdb6a5ae67462f55e362ef309f13e2d50301cb552410a0e65e5b919),
under ignored model timer-routes/host-performance respectively.

## One bounded native A8 receive transaction

The opt-in mailbox v3 policy is
`ot756-native-resource-selector-and-a8-rx-mailbox-v3`; Source0 uses
`ot756-owned-timers-mailbox-tx-rx-source0-status-frame-v5`.
This adds one explicitly virtual response to the already observed
027C/FF06 request. It does not execute or recover the separate DSP firmware.
The reply is the two-halfword packet02A8/0006: matching selector6 with status0.
Success0 is a consuming-code-compatible **virtual policy**, not recovered
physical status, SIM presence, radio readiness or a GUI result.

Arming requires the exact image/original and copied code, retired TX2/ready1,
outstanding5038=1/status0/selector6/availability0, saved callbackB4D02B and
native A8 registrationB4D261. No expired producer frame or opcode-filter bit
is consulted. The response becomes due only in a later positive tick/epoch;
old checkpoints do not receive a packet during loading. Source0 alone owns
IRQ0 and exposes status2 for this independent receive generation.

The original155C0 header allocation,15450 sequence increment, B5D20C bank
loads/STRHs and header+C/pointer stores execute. Both header reads return
the frozen0202 while firmware advances its sequence2→3. The separate virtual
CONTROL value0201 means available low byte and pending bit9. Original16C94
acknowledges that bit with1, after all native copies/stores are verified.
Only this RX cause deasserts; retained other causes survive. Final8000 requires
that ACK and original body/deferred tail. It can follow ACK in the same epoch;
older timer/TX services retain their own positive-epoch rule. No application
callback, message, task, ring cursor or5038 write is performed by the host.

Nine independent DSP receive fields and three Source0 counters are saved,
including partially read native packets and exact access receipts. After ACK,
validation uses the accepted scalar copy receipt;15450's popped frame is no
longer leased. Current archives must contain the complete dedicated RX schema.
The four earlier historical compositions retain their exact identities/order;
an exact fifth pre-RX v2/v4 composition permits normal replacement restore
with constructor-pristine zero/None/empty RX defaults. Foreign, missing, aliased
or hidden receive data is rejected before live state adoption. No guest or
archive bytes are repaired. The saved profile and its timing are unchanged.

### Controlled checks and native continuation

The14 receive checks execute original registration/request, retained real TX
publication, RX/ACK/tail and eight save/returned-replacement boundaries.
The parser check separately executes native receive-ring copy and registered
A8 dispatch, stopping before its saved application callback. Outer task/IRQ
prerequisites remain explicitly synthetic. Initial fixture failures are
preserved:001 expected an unrelated mask bit;002 omitted native callbackslot1
initialization and entered the original fatal logger. The corrected fixture
executes original B46746(1), installing firmware's defaultB46805. No timestamp
endpoint was widened to hide that logger. Selection003 passes14/0/0/0 in
19.33 console/20.1726004 host seconds; the separate state selection passes
10/0/0/0 in20.89/22.6145643 seconds. These are overlapping with later checks,
not a full regression result.

The final affected-unit selection passes **161/0/0/0** in161.02 console /
161.8259330 host seconds, at fingerprint
`cb415657ff42ee3e69d069d62b2c527c6e01d84542b454c57c8bc23b21127a11`.
ReportSHA `fc72c9dc377543d9030010e858d9a78a43741dcbdfb2603fc8c5166ad18cbadc`.
It includes14 RX,10 new state,31 TXready,37 Source0,26 prior mailbox,9 tail,
2 mixed ACK and32 historical mailbox/card state checks. With external
`OT756_FIRMWARE` configured, the exact selected pytest arguments are:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler `
  tests/test_ot756_dsp_mailbox_rx.py tests/test_ot756_mailbox_rx_state.py `
  tests/test_ot756_dsp_mailbox_txready.py tests/test_ot756_source0_timer.py `
  tests/test_ot756_dsp_mailbox.py tests/test_ot756_dsp_mailbox_tail.py `
  tests/test_ot756_queued_timer_mixed_ack.py tests/test_ot756_mailbox_legacy_state.py `
  tests/test_ot756_card_channel_state.py tests/test_ot756_card_channel_five_register_state.py `
  --junitxml=artifacts/shared/ot756-port/mailbox-a8-rx-retained-focused-004.xml -q
```

Use a fresh report filename when repeating a check. Current production source
hashes equal the earlier state10/native024/025 tree; only the new RX fixture's
missing native callback initializer changed between those fingerprints. Full
repository regression, existing-device native regression and packaging are
NOT_RUN in this batch, explicitly user-deferred where applicable.

**CONFIRMED — restored original-reset run:** native024 normally loads
023/progress0010 and services RX through the original IRQ, raw transport,
deferred work and task1007 registered parser. The passive observer records
B4D260 with5038=1, B47C46 immediately after its original STRB with5038=0,
then B4D296 with availability1. Source0 retains one RX service, first2/final8000;
TX2 is unchanged. This establishes the native clearing path, beyond a fixture.
It does not establish a completed NOR program, No-SIM or Home.

Whole024 remains **FAIL1** at the next native task1007 selector RMW,
B725EE/LRB725E1/SP0314C180/R100314BC28/CPSR40000033. The native A8 callback
requeues a second027C/FF06 request; its fresh two-word queue has different
ownership from the earlier012B/027C batch. Supporting that transaction is
separate work, not permission to reuse the first trigger or mark boot passed.
Independent closure reviewSHA
`87d21371cede5cd96afc0cb760064a493f940bd9b2e2b82607079cbbaf538f83`
records34 passed integrity checks, +11Q/+6205 entries/+352 ticks/+1IRQ,
unchanged logo20480 cells, no observer error and no host guest/time writes.

Ordinary025 saves ten closer budget states, ending81596Q/35055044 entries/
2611072 ticks. Latest `first-boot-mailbox-a8-progress-025/progress-0010.ppst`
SHA-256 is `ea353b83ee57148425eac43740e4d01fa3f28f584d1679e080bc928e4c65a03b`;
sidecarSHA `f3d8f8af9d2d76e829ebb7985971ab91d8ed7d57d2fc03dd3555879756d62328`.
Its whole result is **BUDGET_EXHAUSTED2**, not a boot pass. Read-only026 normally
restores that state and preserves the next guard failure while capturing its
fresh frame/queue. No-SIM/Home/new LCD pixels and SIM insertion remain unobserved.

## Second queued selector transaction

**CONFIRMED — binary and passive native026:** the first A8 parser's completion
callback invokes B4D02A→B4D08A→B4D218→B7255C to enqueue another027C/FF06.
This is native task1007, TCB1F7C, declared stack0314BC28+640, entryB3D6A1,
SP0314C180=end−E8, gate1. Its initialized saved returns are S1C=B4D259,
S34=B4D0B5, S4C=B4D089, S64=B4D29F, S74=B4D4ED, with S4=S20 and S8=2.
S5C is opaque, not the earlier task2001 return. The native source is RING+6,
four bytes027C/FF06; read cursor is RING+6, write/end RING+A, packet count1.
The existing4008 RMW still reads stored0 and clears only bit0 with its original
mask/store. It supplies no status or reply.

The v3/v5 contract now contains exactly two finite selector transactions.
The first catalogue retains012B+027C, its original task2001 frame and packet
count2. The second admits only the captured1007 completion frame, after native
RX1 retirement. It has its own trigger, positive later ready event, native
two-word drain/readback/publication, positive later RX2 and original ACK/parser.
No selected PC or old publication alone authorizes a new response. All previous
scalar journals are preserved; no expired enqueue/receive stack is reopened.

Publication count and wire sequence are distinct: the three outgoing records
have wire1,2,4, because native RX1 already advanced the wire2→3. TX2 writes
header0203 then native sequence4, with strobe0101 from one packet—not0104
from wire sequence. RX2 returns frozen hardware0204 while native sequence
advances4→5. Native software header+C remains0202, the two-word count pair,
independent of wire sequence. Each generation's last completed ACK stays1
while generation2 is active, then becomes2 on its own final retirement.

These are compatible extensions of the existing field shapes and virtual
settings; no new state field, adapter/policy key, profile setting or archive
normalization is introduced. Older valid single-transaction states remain
valid. Both success replies and delays retain their explicit virtual policy;
physical DSP execution, clock, status and latency remain UNKNOWN.

The12 new controlled checks execute original mutex initialization, raw receive
extraction, application-ring copy, registered A8 parser and its actual no-op
client to build all five second-caller returns. They continue through TX2/RX2,
eight returned-replacement boundaries and three pre-effect rejection cases.
Outer task, two-client request queue and source1 mask are declared synthetic
fixture inputs; no native task dispatch or boot is claimed by them. Initial
selection002 passes12/0/0/0 in20.65 console/21.7299264 host seconds.

**CONFIRMED — native027:** normal restoration of025/progress0010 continues
through TX2 header0203/strobe0101, ready2 and RX2/status2→8000. The registered
parser natively clears5038 again and sets availability1. Prior records are
unchanged. Independent closureSHA
`0069ea32ea62bf6152a448e8b0c41635e0599f5aa6a459c0f75130ed2842a849`
has33 passed integrity checks and +19Q/+12210 entries/+608 ticks/+2IRQ.
Whole027 remains **FAIL1**, now at external CONTROL0600E800 halfword read,
B27D2E/LRB27E25/SP0314C178/R100314BC28/CPSR60000033. This is later native
completion work; the whole callback and a completed NOR program are unproved.

Ordinary028 saves nine closer budget states, ending81614Q/35067145 entries/
2611648 ticks. Latest `first-boot-mailbox-second-progress-028/progress-0009.ppst`
SHA-256 `8d4cb9d73709376180f709339dd36d0e97afa773bd05924a1d5c1f8f0d2295ac`,
sidecarSHA `570ef521b2985eee3cdf18baea6df3fcec39e632be40a11e225351179508536a`.
Whole028 is **BUDGET_EXHAUSTED2**, not boot completion. Read-only029 normally
loads it and captures the next port context without guest/time changes.
LCD remains the20480-cell logo; No-SIM/Home, insertion and settings durability
are unobserved. Full regression remains explicitly deferred.

Selected retained validation `mailbox-selector-second-retained-003.json` passes
**143PASS/0FAIL/0ERROR/0SKIP** in170.79 console/171.6120422 host seconds on
unchanged fingerprint `d2a784a191038721ee84cc8ba843a7ce3cef841a91c0e335e80c65a28735c074`.
The roster is12 second-transaction,14 RX,10 state,31 TXready,37 Source0,
11 selector-gate,2 mixed-ACK and26 mailbox cases. This repeats the earlier12;
these reports are not additive. See the [second-transaction fixtures](../../../tests/test_ot756_dsp_mailbox_second_transaction.py),
[RX fixtures](../../../tests/test_ot756_dsp_mailbox_rx.py) and [evidence ledger](evidence-ledger.json).
This is selected validation, not full regression or No-SIM/Home/insertion acceptance.

## Third native transmission

**CONFIRMED — binary/native032:** the original1928 timer handler calls
B27D1E in mode192A. Its table/shadow stores and B2BEF6 builder enqueue
035E/0300/0000 atRING+A. Native TXready3, bank copy/readback, header0305,
wire6, strobe0101 and final ACK execute. At the TX copy liveR6 is2; its saved
parent register remains0. Original code retains countdown2/flag08 and schedules
192A; no third reply or extra status1 event is supplied. Physical DSP behavior
remains UNKNOWN. Fields/profile/policy identity are unchanged.

The third scope pins task1007/TCB1F7C/SP0314C168, three initialized saved
returns, six original payload bytes and exact allocated queue/cursors/count.
Native032 restores031p5 normally, retains both earlier RX journals and completes
24 more NOR operations before a separate writer-parent stop. Whole032 is FAIL1,
not boot completion. See the [single startup look-ahead](startup-lookahead.md).

Selected `mailbox-third-tx-focused-002` passes **63/0/0/0** in54.88 console /
55.6092320 host seconds:14 new native fragment/archive/negative cases,12 second
transaction and37 Source0 cases. The unchanged tested fingerprint is
`b959780067d32aee3428bedb255846e876ac87cb4d778e9f632ee85963a5eced`.
This overlaps previous selections. The initial one-case fixture used mode1929;
the corrected original AFD2 entry selects192A and passes the complete14.
Native032 predates the new fixture; its production sources are unchanged.
Full regression remains deferred. No-SIM/Home and SIM insertion remain unproved.

## Available-startup second enqueue ABI

**CONFIRMED — native064/passive065:** the available external-link startup
path reaches the same second027C/FF06 request after RX1 retirement. Its native
caller is `B2B292 -> B284A6 -> B4D140 -> B4D08A -> B4D218 -> B7255C`.
The queue still owns exactly RING+6..A, one command, with native selector6,
busy5038=1 and availability0. The difference from the earlier callback route
is its initialized caller ancestry and stack depth: task1007/TCB1F7C,
SP0314C128, with saved returns D259/D0B5/D1B5/B284C1/B2B299 at offsets
1C/34/4C/64/74. The original caller/table and packet-constructor instructions
produce these values; no new DSP request or response format is inferred.

Probe065 normally restores064/progress0003 and delegates the unchanged guard.
Its reportSHA-256 is
`4edc7bb57528619a540102f0a5008b8794c6aedc5c6fac7e3d649b1d38f5981c`.
It records errors[], unchanged CPU/work/sampled RAM and unchanged source
archive/sidecar. Whole065 preserves the original FAIL1 at B725EE; a passive
capture is not a completed startup or screen result.

The extension preserves the three existing fixed scopes and additionally
admits this exact native caller chain at aligned, bounded task1007 depths.
It requires the exact profile/entry/current TCB, five initialized returns,
absolute stack-end trampoline, original code, packet, allocated queue and
cursor/count proof. The scalar gen2 trigger retains the actual accepted SP
after its frame expires. There are no new component fields, profile keys,
packets, generations, replies or IRQ semantics; older valid fixed-origin
archives remain supported. Unknown callers and transaction chronology remain
strict. The new15 controlled checks cover original parser/client retirement,
the original producer at two depths, four returned-replacement boundaries,
eight atomic rejections and opaque-frame nonreads. All15 pass in selected008,
whose whole result is92PASS/1FAIL/0ERROR/0SKIP in173.2139089host seconds on
unchanged fingerprint `f1a388b733b09f6d45fd928d66b986c020fc3c225f0441dabbf3ab758e6fb744`.
The failure is an older state-catalog fixture expecting five identities before
the explicit False profile option added six omitted-option identities. Its
exact historical compositions remain checked; fixture-only repairs cover all
three affected count assumptions. Selected009 passes57/0FAIL/0ERROR/0SKIP in
65.6638327host seconds at fingerprint
`ff3103ab3995598df24227c52befe2c0647942f96d5be933b5b417db7fc4ad31`:
two catalog checks,10 old-four-register archive checks,44 external protocol
checks and the new real-Trace reset check. These are separate overlapping
selections, not a93-case rerun or full regression. Exact commands and XML/log
hashes are in `artifacts/shared/ot756-port/mailbox-native-enqueue-focused-20261021-008.json`
and `mailbox-and-reset-trace-repair-20261021-009.json`.

**CONFIRMED — native066:** normal064p3 restoration now executes this D140
enqueue, TXready2/RX2 and the later third TXready transaction. At closure,
ready3/serviced3 and RX2/serviced2 are retired, and the stored card-channel bank
has initialized. Whole066 FAILS on a host Trace keyword collision during the
original external reset pin write; it is not a guest mailbox failure. The
[trace-only repair and native067](external-link.md#native-reset-trace-and-later-register-boundary)
continue through the reset callback and command67 reply. The hardware LCD
remains the original logo. Full regression remains deferred; No-SIM/Home and
insertion remain unobserved.

## Parameterized native035E transmission

**CONFIRMED — native069/passive070:** after all four native CC/C8 accesses,
the original active-mode4 path again enqueues035E/0300/0000. This is a fourth
transmission, following the already-retired two A8 replies. The producer is
`B27DBE -> B27D1E -> B2BEF6 -> B7255C`, with the original BF0A enqueue BL.
At SP0314C0E0 the initialized input is S+20/count3. The new queue owns exactly
RING+10hex..16hex; copied-end/writer/reader/count and original packet bytes agree.
The saved returns are BF0F/D59/E25, with F39 in the active-mode4 parent frame.

Passive070 reportSHA-256
`b2c34480b60907c8c6c5d49211a22a4c5cd0c8fd4f568f9c1ff54e12ffcf1c72`
has errors[], unchanged CPU/work/sampled RAM and unchanged source archive and
sidecar. It normally restores069/progress0000 and delegates the original
rejection. Whole070 remains FAIL1 at B725EE; no fourth publication or screen
result is claimed by that capture.

**BINARY:** B27D1E selects one of six original four-byte ROM rows at B851EA.
They contain three distinct pairs:0000/0000,0300/0000 and0304/0000. B2BEF6
constructs035E followed by the two selected halfwords, sets word-count3 and
calls the unchanged enqueue helper. The native drain recognizes command low
byte5E and returns2; its caller retains countdown2/flag08. This does not establish
a DSP response or completed countdown. The separate B000 helpers and other
packet formats are outside this contract.

The opt-in transport now admits this producer as a bounded family for TXready
generations4..31, preserving the exact earlier1..3 records. Each new enqueue
proves the image/code, original BL target into B27D1E, the BF0A producer frame,
current task1007/TCB/profile/stack bounds, ROM-row/shadow pair, copied local
packet, actual contiguous queue/cursors, one command, gate, lease and wire
chronology. The active-mode4 path additionally retains its initialized mode
and outer return. Unknown opcodes, rows, callers, wrapping queues, extra
commands or reordered work remain strict.

Each new trigger captures its immutable three-word packet before the producer
frame expires. Its retired ready record keeps a separate packet tuple, joined
to the actual native publication; validation uses these scalar records rather
than reopening old stacks or queues. These packet fields occur only in the
new-generation trigger/ready-history shapes. No top-level component field,
profile option, policy key or constructor graph changes. Older valid1..3
archives remain valid.

After RX2, generationg uses native wireg+2 before publication andg+3 afterward;
publication count isg+1. The explicit31-generation limit keeps all32 outgoing
records retained and avoids ring/sequence wrapping. It is a bring-up bound,
not a physical hardware limit. RX remains capped at the two previously owned
A8 replies; no later transmission creates a third reply or new completion.

The15 new controlled cases execute the original fourth producer, a fifth
different ROM row/depth, native dispatcher/bank/readback/header/strobe/tail,
six returned-replacement boundaries, six atomic failures, retired no-RAM
validation and native repeated transactions up to the retained bound. Outer
mode/task and fragment entries are declared inputs. Selected011 closed
**122PASS/1FAIL/0ERROR/0SKIP** in215.94 console /219.9416104 host seconds.
The failed long-loop fixture stopped before draining its native deferred work,
so the original32-entry queue legitimately overflowed. The production guard
remains unchanged. That one fixture now runs the original incoming-ring
constructor before any publications and the full original13924 consumer
between iterations; queue swap, count clear, source19 deassertion and all1576D
callbacks execute natively. Source0's separate mixed-kind journal is checked
against its exact retained suffix after aging; DSP journals retain every record.
Selected012 reruns only that failed node and passes **1/0/0/0** in5.57 console /
7.1675454 host seconds on an unchanged tree. These are separate selections,
not a clean123-case rerun or full regression.

011's global source/test fingerprint changed because unrelated LG work was
active; its before/after fingerprints are recorded in the report. A separate
post-run hash audit confirms all204 OT756 source/test files were unchanged,
with changed[]. Commands and report/XML/log hashes are recorded in
`artifacts/shared/ot756-port/mailbox-parameter-family-focused-20261021-011.json`,
`mailbox-parameter-family-011-model-hashes.json` and
`mailbox-parameter-fixture-repair-20261021-012.json`.

**CONFIRMED — native071:** ordinary069p0 continuation publishes generation4
as publication5/wire7, hardware header0306/strobe0101 and readyACK4; RX remains
retired at2. The queue/native producer contract therefore progresses on the
actual available startup path. Whole071 remains FAIL1 at a later channel C0
read in B2BC78, with no finalization errors and an unchanged global fingerprint.
The LCD still shows the original logo. Full regression remains deferred and
No-SIM/Home/SIM insertion remain unproved.

## Native035E shadow-copy ABI

**BINARY — original B2BEF6:** the packet constructor writes035E and copies two
halfwords from its input into its own six-byte stack packet, then calls B7255C
with count3. B27D1E's ROM-row route is one caller. The original gain route
B27BC8..B27BE6 updates the second shadow halfword from a canonical factory
byte and invokes the same constructor directly; byte1A yields0300/00D0.
This is a native outgoing configuration packet, not a DSP result or reply.

The generation4..31 TX contract therefore treats the two tails as exact
uint16 words, requiring live shadow03163B34 equality with the local packet
and the native allocated queue copy. The initialized S+2C return must prove
an immutable original BL into B2BEF6; BF0A, the current1007 owner, bounded
stack, count3, gate, lease, queue cursors and wire chronology remain required.
The D59 nested route additionally retains its original BL into B27D1E and
its deeper parent proof. Direct callers do not borrow unrelated S+44 words.
Earlier1..3 shapes and the RX2 cap are unchanged. No new fields, response,
IRQ or countdown completion are added.

The13 new controlled checks execute the original gain-shadow/packet/TX path,
four returned-replacement archive boundaries, four atomic failures, direct
caller opaque-frame nonreads and three retired uint16 corruption failures.
Selected014 passes **42/0/0/0** in79.24 console /80.1272518 host seconds:
13 new shadow-producer,15 parameter-family and14 third-transaction checks.
The global tree is unchanged at fingerprint
`36c878f9e85416dc35dc345b0c9502baf05216347847e8703057eb1eacf61662`.
Its exact command, source/test hashes and XML/log hashes are recorded in
`artifacts/shared/ot756-port/mailbox-shadow-producer-focused-20261021-014.json`.
This overlaps earlier selections; full regression remains deferred.

**CONFIRMED — native073:** ordinary071p1 continuation passes the later channel
C0 route and accepts native generation5's035E/0300/00D0 trigger. At its stop,
ready5 is pending, serviced4/publication5/wire7 and RX2 remain unchanged.
The firmware has started a second producer before that TXready service; the
model's epoch observer rejects the changing software queue at a native fill
veneer, before another publication. Whole073 is FAIL1 at Q37959, with no
finalization errors and an unchanged global fingerprint. This is an in-flight
queue ownership boundary, not a received DSP reply or completed transmission.
A separate passive capture will establish the combined native queue lifetime
before changing that contract. No-SIM/Home/SIM insertion remain unproved.

## Committed TX prefix and native0243

**CONFIRMED — passive074:** at the native copy-import boundary, generation5's
committed packet035E/0300/00D0 owns RING+16hex..1Chex. Metadata is copied-end
RING+1C, consumer RING+16, allocated writer RING+20, wrap-end META, with command
bytes01/00. The second native constructor has built0243/E100 at SP0314C168;
its copy has reserved four more bytes, whose contents are still zero. It has
not incremented the unpublished count or executed its second F6. The original
ready observer rejects that reservation before emitting its ready event.
Probe074 preserves the original FAIL1, errors[], unchanged CPU/work/sampled
RAM and input archive/sidecar; reportSHA-256 is
`12a24e9a373bf0e840feb87b34df98dfdaf22f3db33e6fe4cea190f2a9941344`.

**BINARY:** B725BC advances allocated writer before the native copy; only
B725D0..EA subsequently publishes its count and copied-end. The real exclusive
ring limit is RING+2F8=META: the allocator uses MOV5F/LSL3/ADDRING and strict
BLO for the new end. R6=RING+2C0 is a metadata-addressing base, not that limit.
A reserved tail is therefore not committed data or another ready transaction.

Ready-event timing now depends on the accepted F6, its actual retirement and
a later positive epoch, without rereading mutable queue RAM. At actual FIRST,
TX-bank writes and staging archive validation, the committed source/end,
consumer, command count, wrap-end and packet bytes remain exact. Generation4
and later may additionally have an even allocated writer between committed
end and META exclusively. Pending count stays zero; extra committed commands,
second F6 before the earlier ACK and wrapping remain outside this contract.
Earlier1..3 origins, record shapes and exact cursor rules are unchanged. The
consumer does not inspect or publish reserved tail bytes.

The original B27B74/B2BE5A bool route additionally owns two-word0243 packets:
its original constructor BL return is BE79, saved constructor caller S+24 is
an original BL into B2BE5A, and saved wrapper caller S+34 is an original BL into
B27B74. The initialized saved bool mode at S+C is0 or1; the payload high byte
is E0|mode and the low byte is the original truncated input. No opaque S+2C
return, expired resource or future packet bytes are used. Native opcode5E
sets the drain result2;0243 leaves the original result0. Neither result is a
host completion or received response. Source offsets for later transactions
sum the exact packet lengths in retained generation4..g-1 ready records,
independently joined to their native publications. All32 publications remain
retained under the generation31 bound. No component/profile/state fields are
added, and RX remains capped at the same two A8 replies.

The14 new controlled cases cover an original second-producer reservation,
a separate declared IRQ consuming only the committed prefix, a tail-read spy,
three returned-replacement prefix archives and five FIRST failures. Separate
original mode1 and mode0 callers natively set then clear their cached bool;
a following035E checks variable packet-length source arithmetic. Two more
archives and two mode/caller failures preserve the same ownership fences.
These fixtures do not claim natural IRQ preemption or resumption of the
reserved copy. Selected015 passes **59/0/0/0** in83.38 console /84.6557481
host seconds:14 new prefix/bool checks,13 retained gain checks,31 earlier
TXready checks and the native generation-bound node. Its global tree is
unchanged at fingerprint
`2862443e4879e6c4467158c4c7f3cd14e8207eeef4ebb3aa1f10ddcc618b5891`.
Exact command/source hashes and XML/log hashes are recorded in
`artifacts/shared/ot756-port/mailbox-committed-prefix-focused-20261021-015.json`.
This overlaps earlier selections; full regression remains deferred.

**CONFIRMED — native075:** normal073p4 continuation supplies that missing
runtime evidence. Native IRQ handling publishes and ACKs035E/0300/00D0 as
header0307, then resumes the original copy and separately publishes and ACKs
0243/E100 as header0208. Final publication7/wire9/ready6/serviced6 and RX2 are
retired. There is no manufactured coalescing, callback or third reply. Whole075
remains FAIL1 at Q38156/12682830 native entries/597 IRQ entries, at a different
task's original1565C header reader; there are no finalization errors and the
global source/test fingerprint is unchanged. The display remains the logo;
No-SIM/Home/SIM insertion remain unproved.
