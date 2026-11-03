# Cold reboot with native persistent storage

Cold execution of the genuine Home storage container confirms native
protected-file readback and same-byte updates. The newly observed initial
request and receive-context boundaries now have guarded support. Component
restoration and native file consumption are confirmed separately from full
reboot acceptance, which remains open at the native cancellation/replacement
boundary recorded below.
No settings-change persistence or physical cipher is claimed.

## Input and source consistency

The external input is
`research/persistent-home-native-20261103/phone-storage.json`,50,152 bytes,
SHA-256 `eeeb4fceeab81f191cf809c2bf3e4ff47d2da48000a170468e5c4c41f4618409`.
It contains nine actual native NOR sector deltas and four protected blocks
for two native paths. [Persistent storage](persistent-storage.md) describes
the coupled container and the prior genuine Home export.

The cold run uses a new `OT208Machine`, actual clocks0/remap0 and
`OT208PersistentStorage.restore` before the first instruction. Its mapped
filesystem volume equals the restored ARRAY; the initial codec has four
registered blocks/two paths but zero encrypt/decrypt counters. Only semantic
storage ownership is restored. No CPU, RTOS, request age or spent peripheral
input history is imported from a warm archive.

The run selects the existing explicitly approved unlocked no-SIM startup
policies and `audio_cycle_policy=strict`. It adds no key contact, RF sample,
DSP result or hardware completion. The ordinary boot power contact remains
firmware-driven and is released after the native first frame.

To isolate this long run from concurrent repository development, source,
profile and the native observer helper were copied into an external source
directory. Before/after copy hashes agree. The process imports that immutable
copy, including the complete actor/state registry, before execution. Final
hashes show no frozen-source changes. This is not a claim that the live
repository stayed unchanged while other bring-up lanes continued.

## Actual native record consumption

`runs/persistent-cold-home-20261103-233148` contains the cold trace,
`fresh-restore.json`, `proof.json`, native RAM exports, frame and source
manifests. The exact external image SHA-256 remains
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.

The original native reader invokes the security transport for
`Z:\NVRAM\NVD_DATA\ST33A000` and `ST33B000`, both at caller081F5FBF.
Each read has record size1898/packed stride1900, seed3138633216,475 output
words and two source-only trailer writes. Each consumes the registered
update ciphertext hash
`405352ce8df4f393166b2a69795b9a342875fc78f51c5ea9192574b7fae85d6b`
and produces plaintext hash
`c07d6f7bc3ddac94a8ecc681b478b02a62bec82a4e8e7e4adc7ba60c9c24baa3`.

Both existing virtual codec read/transform/checksum operations complete.
Native code subsequently invokes two update/encrypt operations at081F6387,
with the same plaintext/ciphertext hashes. Final counters are decrypt2 and
encrypt2; no pending codec operation remains. The four original registry
rows/two path geometries are retained, the complete native ARRAY is unchanged,
and the original durable container hash is unchanged.

These are actual native file paths, transport calls and completed word
streams. The existing reader code fingerprint and ordinary caller/frame/
path/extent guards remain active; filesystem calls and checksum branches
are original firmware. The public reversible encoding remains a labelled
compatibility policy. Hardware cipher execution, cryptographic security and
subscriber authenticity remain unknown.

## New initial BPI prefix boundary

The first cold run stops at080EE04E, CPU47349347/device94189321, before its
first command3 can be accepted. `DSPRuntimeRequestCapture` still has zero
requests. Its previous formula expected ten aggregate BPI data writes; this
native startup has nine. A second fresh replay creates the coherent pre-store
archive
`runs/persistent-cold-bpi-boundary-20261103-233530/pre-command.ppst`, at
CPU47349346/device94189320, SHA-256
`df58af11fef2107931302e215338074eb76a356e3dbe726c0257e1eeb88d64f1`.
Its full trace includes every BPI store with the native PC.

The nine writes consist of four actual immediate-output stores of zero at
802300AC, followed by the new five-slot receive prefix. They are not nine
receive stores. The complete startup ledger has39 entries:9 control,
21 enable and9 data writes, with7 reserved-enable payload captures under
the existing opaque guard. No counter is reset or reduced.

**CONFIRMED raw:**0819278A writes CON F;081927B6 writes the immediate
zero.080E580C/12/14/18 authors CON E and enable FFFF/FFFF/3FFF.
081985FA/602/60A/612/620 authors the five current slots0/1/2/3/35 with
values0/48/48/0/0. All accesses are H16. The existing digital BPI model
supplies no RF result or automatic event.

**Supporting original decompiler C:** `sub_1929D0`, lines431559–431579,
selects CON F; `sub_192A1C`,431583–431592, authors the enable configuration;
`sub_192A50`,431596–431599, authors the separate immediate latch;
`sub_198B9C`,437222–437235, authors the five parameter slots. The supplied
C is read as evidence and is not compiled. Native Thumb instructions provide
the exact selected-image widths and addresses.

The new CPU-output proof checks the complete bounded startup ledger, current
five-row suffix, independent counters, fresh job/request0 context and native
code. It seals the actual absolute baseline in the first accepted request's
flat metadata. Each later request requires five fresh stores from its retained
cursor. An evidenced credit gap still requires its separate one immediate
write plus five fresh receive stores, with the original code/job/history
checks. Its independent control/enable totals derive from this sealed first
ledger. The previously supported first-total10 path retains its original
records and proof shapes.

This is request/output provenance, not a new hardware input. Existing pending
commands, finite underflow conventions, unknown RF meanings and result/IRQ/
completion diagnostics remain unchanged. Missing rows, altered masks/counts,
replaced anchors, other jobs and unproved gaps remain diagnostic.

## Save-state omission discovered by the replay

The original V25 pre-store archive loses `BPIRegisters.output`, because the
shared graph classified every attribute named `output` as a host resource.
The raw pre-store proof has actual immediate0 and its real store history;
normal restoration of that old archive has unknown `None` instead. The new
initial-prefix guard rejects this incomplete authoritative value.

V27 now explicitly preserves this guest scalar. Older exact formats retain
unknown `None`; they cannot import a reconstructed zero. A fresh V27 reset in
`runs/persistent-cold-home-v27-20261103-234730` saves a genuine pre-command
archive at the same CPU/device boundary, SHA-256
`6a49ac84a09b230b8e9fc2a0c47bfa967cece89fc9162d3a644fba3e9d0afced`.
Normal loading preserves its actual zero, then the original H16 command store
passes with nine BPI writes. The focused group passes35 checks with no skips,
including full Machine routing and complete-state roundtrip. The original
request/second-batch/job/credit-gap group passes243 configured cases without
skips. No live scalar or request history is inferred from diagnostic exports.

## Native callback FIFO and current timing context

The same live V27 run accepts four fresh commands, then encounters the first
deliberate receive-input boundary at081835CE. Its coherent replay archive is
`runs/persistent-cold-underflow-boundary-20261103-235019/pre-underflow.ppst`,
CPU47479476/device94348714, SHA-256
`4939738af5c3b0ed245a9a3302b712496a2261c23101125be534c7e8e4b61e11`.
All four commands remain pending and no receive word has been supplied.

This path disproves another absolute startup assumption. B9E3C/B9E40 are
native callback FIFO producer/consumer, not timing counters. They are414/411,
with three queued records, whereas the original empty-volume boot had291/288.
Original C `sub_EBB94`,254368–254379, enqueues at
`B9E44+8*(producer&15)`. The copied ARM dispatcher `sub_27DF0C`,
599603–599633, increments consumer before invoking the callback. Therefore
the actually consumed arg6 entry is slot10/B9E94, and the queued first-batch
deferred arg3 entry is slot13/B9EAC. Native caller/code and queue evidence,
not a new literal counter allowlist, establish these roles.

The unchanged receive/conversion helpers do not consume inherited high
registers R8/R9/R11 as arguments. The first new input instead verifies the
real interrupted IDLE control block29798 and its retained frame pointer,
then seals the actually observed inherited values across the finite pass.
All meaningful operands, slot/mode, saved returns, code, original four
request records, channel/gain, queue/filter progress and null result history
retain their original guards.

The real first-input frame is589/validation590, with the second native DTIRQ
request/withdrawal pair at positions2/3 in that frame. V28 seals this actual
frame and FIFO source only when the first approved zero is supplied. The
remaining eight words require that same sealed source/frame. The original
empty-volume branch retains its known fixed677/676 context. No clock or
request age is rebased. Exact older archives can add only an unissued `None`
descriptor; already issued new-context words without their receipt reject.

The new initial group passes27 cases with no skips, including all nine
original native reads, conversion/filter/queue code and complete state
roundtrip. Original initial-underflow79 and BPI-state7 cases also pass without
skips. The live integrated continuation reaches
`runs/persistent-cold-first-nine-20261104-000404/pre-deferred.ppst`,
CPU47487920/device94508586, SHA-256
`c06583590ae6b223955f9bb14bb1d400af194e39b463d817158ea668ba64f904`.
Its first nine test words, native three filter/result updates, second guarded
frame marker and eight real pending commands are complete. The first four
request dictionaries remain unchanged; the deferred input budget is unspent.

The deferred extension derives current FIFO417/414 and frame590/validation591
from that initial receipt. It verifies the actual DRVHISR control block1FB48,
HISR magic/name and retained stack/frame, with first R2 tied to the consumed
FIFO cursor. The original native reader, saved first-batch channel3/gain168,
fresh third timing pair and second marker must all agree. No new state field
or budget is needed. Its24 new checks and125 original deferred checks pass
without skips, including original native three reads and their own fourth
queue/filter result and complete-state restoration.

## Full fresh reboot: bounded native cancellation stop

The full fresh run in `runs/persistent-cold-to-home-20261104-001146` starts
again at clocks0 with the original container and one immutable source copy
containing these tested guards. It executes initial9, deferred3 and151 further
native triplets, with453 continuation test words. It then stops at0818365E,
CPU51485578/device100588587, before logical result156 receives any word.
All160 captured DSP commands remain pending. The latest complete checkpoint
is `checkpoint-050171854.ppst`, SHA-256
`c9cd835186d24d67e89455a299f258bd916a00bd72b2b8548bb220e40fb5d881`.

This is a material native job transition, not another absolute-counter
substitution. The original job444CC retains its callbacks/wrap548 but native
code changes its target2740 to its already issued count164. The active slot
and credit pointer subsequently identify a separate job44590, whose callbacks,
wrap548 and target2740 are initialized with zero own counters. Neither
post-cancellation inputs nor inputs for that new job are admitted.

A read-only replay captures the cancellation entry at0819A91C,
CPU51370068/device100473077, with R0=4/R1=0 and original target2740:
`runs/persistent-receive-cancel-20261104-001639/pre-cancel-entry.ppst`, SHA-256
`95014aebb289d57cb21c4028f48da4fa220691af6d7f26453d174d84b2e9676c`.
A separate replay observes the actual STR at0819A936 author164 to444DC and
stops at its next instruction. Its `post-cancel.ppst` SHA-256 is
`822c2388dc55a6b4e4aefb1fb3f72b62d6329d307b78158381b73f878ea7f24c`.
Both preserve complete original histories; neither imports diagnostic RAM.

Raw0819A91C..942 clears the registry slot, optionally marks discard only when
argument1 is1, copies `issued` to `target`, and invokes the end callback only
if consumed already equals issued. Original C `sub_19AB14`,439286–439305,
corroborates this cancellation/drain behavior; `sub_F46E4`,264592–264603,
corroborates the observed caller's cancel4/0 operation. The observed R1=0
does not skip the remaining in-flight software drain or complete a DSP
request. No cancellation, counter, callback or target is patched by the host.

The native no-SIM Home checkpoint has not been reached by this cold reboot.
Confirmed scope remains durable native bytes/ownership, actual protected-file
reads/checksums and same-byte updates, and the tested original-job prefix and
receive contexts. Changed-setting persistence, the new job, full cold Home and
native power-off remain separate acceptance work. Desktop automation remains
disabled; the user lifted the commit hold on2026-11-04.
