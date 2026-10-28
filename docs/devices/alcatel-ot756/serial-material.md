# Task1002 serial material input

The closed003 native observation and later restored continuation002 are
separate from controlled verification; no GUI/Home/No-SIM milestone is inferred.

Status: the v2 contract permits exactly two initializer B4/B2 passes, with74
focused checks PASS. Restored continuation002 completes the second pass,
retaining four completed transactions across the checkpoint lineage. Historical
v1 has46 affected checks PASS after a fixture-only repair plus56 earlier
byte-identical remaining checks; those are not102 new executions. Fresh
original-reset003 under v1 completed its first B4/B2 pair before a protected
upper-ROM query failure. Those runs did not establish Home or native No-SIM
output; later [Home acceptance](home-acceptance.md) and
[compatibility status](OT756_STATUS.md) have their own evidence.

Confidence: **TENTATIVE — MODEL_POLICY** for reply values, physical meaning and
completion timing; **CONFIRMED — BINARY / CONTROLLED_NATIVE_FIXTURE** for the
protocol and **CONFIRMED — RESTORED_NATIVE_CONTINUATION** for its second pass.
Synthetic fixture prerequisites remain distinct from the original-reset lineage.

## Original request and data consumer

The second native material input is CD7EE0→CDA738→B4A62E. B4A62E calls B4A5FC first with selector14h (decimal20) and output+2, then selector12h (decimal18) and the original output. B4A5FC computes selector|A0h, producing commandB4 thenB2. It calls B6B1BC→copied162D8 with one outgoing command and two requested incoming data bytes.

The diagnostic profile's optional `virtual_property_pair` defaults to `null`/disabled.
[Ordinary launch defaults](launch-defaults.md) enable the declared virtual pair.
An enabled input must be an exact integer0..FFFFFFFFh; booleans, floats and values outside that range are rejected. B4 receives its high16 bits and B2 its low16 bits, each serialized high byte then low byte on this virtual wire. The original LDRB/STRB drain and B4A61E..628 byte merge/STRH produce the native little-endian four-byte material. CDA738's later correction/allocation/free and all hash/verification instructions remain original. No physical identity, revision, OTP/fuse value or reset default is recovered by this option.

Configure the input through an external model `--config`; chosen values, runtime profiles, archives and captures remain outside commits. Matching factory check bits alone does not establish a unique input or the complete native integrity target. This endpoint does not compute a digest, correct a value or override a comparison.

## Bounded transport contract

`ot756.serial_material_reply.SerialMaterialReply`, policy `ot756-task1002-two-initializer-b4-b2-material-replies-v2`, is an independent owner composed inside the existing `Board.serial` FIFO. Its disjoint caller route precedes the older E0/F0/EA receive-error owner. It does not catch a failed older-owner check and fall back to a reply. Only B4→B2 in each of the two original CD7000 initializer calls may begin. These four transactions share the first pass’s scalar stack/task/channel lineage. A fifth query, reordered selectors or any maintenance caller remains strict.

The guard proves the supported immutable image/current copied code and literal closures, Thumb/SVC, no active native IRQ, initialized current1002 TCB/profile/entry/r10, declared stack[0314E948,0314F5C8), original count-wrapper returnB4A617 and sparse property/material/startup ancestry. The live bus SP is relative rather than hardcoded. If L is that SP, the B4 output isL+5E while its parent's saved output base isL+5C; B2 writesL+5C. Opaque saved registers, reply bytesL+39/+3A before native stores and unused padding are not input conditions.

The sparse v2 owner additionally proves initialized context word u32[L+0x64]=32EDC and direct initializer return u32[L+0xB4], bounded by L+0xB8. Original material instructions establish the context; CDA738 saves/restores it through its PUSH/POP. The original CD7000 PUSH saves the initializer BL return. Current code identity includes CD7000..7194, including both call sites and context resets. No intervening opaque ancestor words become input conditions.

| Transaction index before start | pass_index | Request | Original initializer BL | Initialized L+0xB4 return | Evidence |
| --- | --- | --- | --- | --- | --- |
|0|0|B4|CD7166→CD7000|CD716B|First pass observed under v1 in003|
|1|0|B2|CD7166→CD7000|CD716B|First pass observed under v1 in003|
|2|1|B4|CD7180→CD7000|CD7185|Restored continuation002 completes the native transaction|
|3|1|B2|CD7180→CD7000|CD7185|Restored continuation002 completes the native transaction|

Both calls use fixed OBJECT32E40/context32EDC. The initializer calls CD7096
between them and conditionally creates a separate mutex; neither action skips
or duplicates a transaction. Each CD7000 invocation resets the context before
native material updates. Original003 snapshots corroborate the first return;
the restored continuation below confirms the second. Historical004 stopped
earlier and remains unchanged.

One of two native initialized channel descriptors at03168314 must own the live request, current handle at03168244, callbacksBBA965/BBA983, control/flags and active selection. Existing native GPIO/configuration/clock/select/release/gate operations remain guarded by their existing endpoints. The physical FIFO and older receive-error owner must be idle. Only a `None` direct controlled lease or the exact typed live Board halfword write tuple is admitted for a write; reads/archive/epoch paths reject foreign leases without clearing them.

The relevant data/control/status offsets are6009800/6009808/6009814/6009804. Original instruction sites and widths remain exact:

| Native point | Preserved operation |
| --- | --- |
|1632A|Halfword0 owns the empty transaction|
|16330/16332|Native pre-transfer byte discard and halfword RX-count status|
|16344/1634C|Original command byte clocked and native status branch|
|1635E/16366|Two original zero dummy clocks and native status branches|
|16378|Halfword1 starts only after all three actual native writes|
|16394/1639A|Original finite wait/timeout logic reads RX count|
|163BE|Original discard of the command-response token|
|163D0/163DA|Two real byte reads, original STRBs and native remaining-count loop|
|163EE|Halfword0200 cleanup after native descriptor/pin release and full drain|
|16400/B4A618|Original return count and native BE merge/STRH|

The model supplies a minimal RX-count view rather than a generic ready/TX-full/abort aperture. Existing positive transport time advances completion: after start, the first later observed epoch with at least one elapsed transport tick installs three RX tokens—one discarded unspecified token, then the two configured data bytes. Reads never manufacture clock progress. There is no host guest-RAM write, register/result repair, callback invocation, queue consumer, IRQ assertion or forced successful return. The firmware's own status branches, byte stores, merge, descriptor cleanup and actual return2 must execute.

## State lifetime

Active queue/busy/complete phases retain only the owned transaction's consumed frame/descriptor/configuration proof. Epoch advancement may occur during legitimate nested work without pretending that the nested CPU SP is the serial frame; current native CPU context is required at each real MMIO access. Transport ticks/epochs and typed phase/byte queues must remain coherent.

Mutation receipts distinguish accepted host callbacks from actually retired STRH/LDRB instructions. Repeated original dummy-clock and drain PCs are validated by their real remaining counts. Actual pending archives at the native post-instruction boundaries resume using the returned replacement machine without CPU repair. The cleanup receipt's current-CPU constraint lasts only for its adjacent instruction-entry window; later copied163EE/163F0 reuse by the older serial owner does not reopen or bind the expired material frame.

Completed history is bounded typed scalar evidence, at most four authorized transactions. It records pass_index, initializer_call and initializer_return as exact integers, validates B4/B2 ordering within each pass and the first pass’s scalar lineage across both passes, and checks each start against the immediately preceding cleanup. Data and positive-epoch chronology are validated without rereading expired TCB/stack/descriptor memory. Reset produces a fresh empty owner. State configuration includes `serial_material_policy` and the optional profile input; incompatible policy/value archives reject before replacement construction/adoption. Runtime history records the chosen virtual reply halves as evidence; these runtime files remain external to commits.

## V2 focused validation

The new controlled test file has24 cases, plus coherent existing-fixture additions for the two initialized sparse words, 0xB8 bound and modulo2 selector choice. It checks the actual original initializer BL/PUSH saved-return construction, the second original B4A62E word function with explicitly controlled outer ancestry, native FIFO/cleanup save/load replacements, finite order/cap, typed pass/return provenance, immediate-previous chronology, TOCTOU and expired-frame independence. The selected batch executes those24 cases, the46 existing material cases and four old FIFO/E0/F0/EA route checks. Historical first-pair assertions and old E0/F0/EA routing/lease/receipt behavior are retained rather than replaced by second-pass success assumptions.

The v2 policy differs from v1. Existing state configuration includes that policy and the optional input, so v1 archives must reject before replacement construction. Do not translate old owners or journals into a second pass. Use a new original reset or a newly captured compatible v2 continuation. No new profile field, Board route, clock hook, digest or comparison result is introduced.

`m4-serial-material-two-pass-focused-002` records **74PASS/0failure/0error/0skip**,135.46 pytest seconds/136.602053 host seconds, on unchanged fingerprint `ce611d27defa76447e306072797ba34161c4d4db1819191f454d00ba44a92762`. The exact command, roster and hashes are retained under artifacts/shared/ot756-port. The first attempted selection used two nonexistent test names, failed collection with zero tests and is preserved as focused-001; focused-002 uses their actual names. No assertions or guards were weakened. The v2 archive policy rejection is exercised before replacement construction. This remains selected verification, not a full regression or second-pass original-reset proof. The following46/56 checks and original003 observations are historical v1 evidence; neither batch establishes readiness, No-SIM or Home.

## Historical v1 focused verification and boundary

The initial selected batch, `m4-serial-material-v1-focused-001`, is preserved as **97PASS/5FAIL/0error/0skip** across102 cases,117.000 JUnit seconds/117.8937373 host seconds, fingerprint47d137eb0647199e21be707c312f0d34d47f24eb080f11ab2067c42717553351. Five controlled native fragments had an unsupported synthetic interrupt initialization_control14h. Changing only that prerequisite to the observed0 leaves production guards/assertions and other test files byte-identical.

The affected46 cases then PASS with0fail/error/skip in22.779 JUnit seconds/23.6095951 host seconds on unchanged fingerprint11e02792de375752a44bfd9503262fdf4f87b09e4ded762ed13d0590fa2ff06b. The selected-provenance manifest joins those46 current affected passes with56 prior passes in byte-identical other serial tests; it does **not** claim102 fresh current-tree executions or a full regression.

Controlled checks execute original B4A62E/B4A5FC/copied162D8 PUSHs, clocks, positive-epoch waits, data loads/stores, merge, release, cleanup and returns through CDA748 with explicit synthetic outer task/descriptor prerequisites. They cover input types/defaults, strict foreign contexts/leases, phase/byte count and frame TOCTOU, actual post-LDRB save/load replacements, malformed state/policy rejection, expired-frame independence and reused older-route cleanup PCs. They do not execute native correction, the material digest comparison or a full reset path.

Ignored result/provenance reports are under artifacts/shared/ot756-port. The selected manifest SHA-256 is fcc7d93667034b1dc5338d26aefe3a6f5903053c1b163b08f9fff13f5cc182c3; its initial report is81fa535f79323807f53ef0cc6bca21fdac9a03d1c31eb12c9fcaeb611611c8d6 and affected rerun0e25923f7160f6352bb55b60ab583c89dc5cdfeafcca15b8a450918c56dcb105.

Historical fresh original-reset002 remains wholeFAILexit1 at the **pre-reply** halfword6009800=0 queue write PC1632A/LR16327/SP314F468/CPSR40000033/currentTCB1FFC. Its existing receive-error owner rejected this previously unsupported count-wrapper return; no material reply was supplied. That capture establishes the B4 request/frame entry, not either completed serial word. Its first F804 consumer, unchanged logo and closed-run PASS_INTEGRITY are documented separately in property-word.md.

## Historical v1 fresh original-reset continuation003

003 starts from original CPU reset and fresh writable NOR, no seed/archive, at the same11e02792…ff06b executable/test fingerprint. Its explicit external profile uses the first candidate F804 input and the B4/B2 first-candidate pair, with P1024/ticks32/Q1000/max40000. Those chosen data are not physical identity recovery and are not reproduced here. The observer is59a8d8e52e7c298d710a312a42f007a38a740fa511faf4d7ad849ce9c15a7710; its final write05:56:23UTC precedes the Python launcher/worker start05:56:41UTC. The closed observer is preserved unchanged.

The final serial owner has calls2/idle, empty TX/RX, no pending transfer and two typed B4/B2 records from the same task1FFC/SP0314F468/handle1/descriptor03168314. B4's three actual command/dummy clocks start1029696/epoch32178; positive-epoch completion/cleanup occurs1029728/32179. B2 starts1029728/32179 and completes/cleans1029760/32180. For each request, retained original163D0 loads followed by original163D2 STRBs are confirmed in the subsequent native stack snapshot at163DA or cleanup163EE; both configured reply bytes match their native destinations. Both B4A618 boundaries have actual return2 after the original service cleanup/release/POP. The original BE merge/STRH and remaining material consumer then return the configured four-byte result at CD6FD6, entry11,509,271. No host return register or guest-RAM data-store replacement supplied these serial results.

The observer retains51 property/serial,4 NOR and1 GUI records, all56 instruction identities true and no observer errors. Its per-point bound omits100 repeated16394 status-poll samples; it does not claim a complete poll journal. Native positive-epoch data/history and actual drain/store/cleanup/return records support the completed serial scope despite that honest omission. GUI evidence is only the actual E3D584 entry/currentTCB1BBC with dynamically declared stack; no GUI notice dispatch/text lookup or LCD handoff was reached. Text/LCD observer groups are empty. The captured startup logo remains SHA-256 a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d, with20480 known native-written pixels and no projection invalidation. Native No-SIM and Home stay unobserved/unproved.

Whole003 **FAILS exit1** at original B4D674's halfword98 write to protected upper-ROM03800AAA, LR03B4D671/SP0314F480/CPSR33. The next property route's original D47E18 wrapper→B4D664 service entry was observed at P0314F4A8/gate0, with r0=P/r4=P+40h and exact sparse caller/code identities. The service then performs its own native gate acquire before the unimplemented query store. No NOR query response or nine-byte property result was supplied, and no hash/digest/comparison success is inferred.

Work is32183 returnedQ/32,192,000 requested instructions/11,509,332 pre-instruction entries; board1029856/epoch32183, NOR144completed/noPending remains boot metadata. The manifest's272.0963967 host seconds are **not a matched performance comparison**: GPU load was paused during this run, and the new63-hook observer differs from the prior run. No FPS or speedup claim follows.

Closed artifacts are under artifacts/devices/alcatel-ot756/m4-property-continuation-003/: summary SHA58cc1f4089207af299d7acb8916e5d0db0169791c201d2d7cebd30e3de0f0c7f; manifest22c04abdcfa0c354f1e7ed7e0fc40099e6535c6bd12897a88d721569da1b982c; observer report5e5ed8e82f863d1e9f6ca904257227bc4b1739626d867ee95104cfa1d3a924b9. Offline derived evidence14051ffdbc5e49a1b259c34dabf05c2231c1fc564a5f466f2dd90e5944af97d5 rechecks native data stores/returns without a new run. The separate root read-only audit is PASS_INTEGRITY while preserving native FAIL/exit1 and No-SIM NOT_OBSERVED; its SHA-256 is 24e243641bf7b4f1731071eacc87c26082d721e3a5370bc85d9620f18acdd003.

The completed serial scope is native evidence under explicit virtual data, not
complete hardware identity/integrity or GUI/Home/No-SIM/settings acceptance.
M3 remains the completed milestone commit. Full G1 was deferred at that
checkpoint; these runs supply no completed full-suite result. Historical002 remains
a distinct pre-reply FAIL.

## Restored continuation002: second material pass

`first-boot-source1-resume-002` resumes the standard original-reset checkpoint
after the [source1 current-flags guard correction](source1-sample.md). The
checkpoint already contains pass0's two completed serial transactions. The
restored native execution performs pass1 B4 thenB2 under CD7185 provenance,
completing at existing board ticks1032064 and1032096. Final material state is
calls4/idle with no TX/RX/pending owner, and history preserves pass indices
0/0/1/1. Thus four calls are proved across this lineage, not four newly executed
in the restored segment or a new cold boot.

The NOR-entry history similarly advances from one checkpointed call to two.
Both native material initializer invocations return and the passive observer
reaches CD683A's original member-ready call. This does not prove integrity
match, completion of that wait, group13/13 or GUI release. Whole execution
remains FAIL1 at a separate task3003 fill import; the later [fixed-global
continuations](fixed-global-fill.md) preserve that failure as historical evidence.

Summary SHA-256 is
`29f89bad501ab3c558b9db52791eae1a1e303d27f4726d7bb84d200ea282f554`;
passive property/NOR journal is
`26369bba957d214bd006d6e8a7394462bf6a02ff57b22cd538140d7ef4e89f9c`.
The closed integrity audit preserves ordinary FAIL1. There is no new text/LCD
surface, No-SIM, Home or SIM-insertion claim. The full-suite deferral statements
describe their recorded checkpoints; see [validation status](OT756_STATUS.md)
for the broader validation scope.


Source: [serial endpoint](../../../src/ot756/serial_material_reply.py), [transport](../../../src/ot756/serial_fifo.py), [profile](../../../src/ot756/profile.py), [state adapter](../../../src/ot756/state.py) and [focused checks](../../../tests/test_ot756_serial_material_reply.py). External firmware/reference C, values, NVRAM and runtime artifacts are excluded from commits; reference C is not compiled.
