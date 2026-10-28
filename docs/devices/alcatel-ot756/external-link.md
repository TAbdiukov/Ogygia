# Indexed external link and the native GUI continuation

## Evidence and limits

This guide separates **static original-binary evidence, controlled native
fragments and original-reset/native continuations**. The supported external image
has SHA-256 `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The supplied decompilation is navigation only; the instruction and literal
identities are primary. The processor identity, physical timing and actual wire
replies remain unknown. A zero-status reply is a declared virtual success shape,
not a recovered physical response.

The earlier unavailable route and native050 timeout remain historical failures;
see [startup lookahead](startup-lookahead.md) and
[saved progress](saved-boot-progress.md#task1007-timeout-and-public-logger).
An available route must execute the original initialization and source10
installation. It cannot be introduced by setting an event, vector or readiness
byte in the already unavailable saved execution.

## Implemented opt-in service

`virtual_external_port` is an exact boolean, **False** in the minimal diagnostic
profile and enabled by the ordinary [launch defaults](launch-defaults.md). False retains
the unavailable input and has no ExternalLink object, source10 owner or indexed
bus mapping. True constructs the device-owned
[ExternalLink](../../../src/ot756/external_link.py), maps its three additional
bus pages and declares policy `ot756-external-link-available-service-v3`.
The ordinary native probe returns8, enabling the original handler installation,
source10 unmask, descriptor upload and command dispatcher. The host does not
install the native vector or signal an RTOS event group.

The service accepts the nine original bootstrap segments, exactly2946
halfwords, then the original007F=0300 launch. A later positive board epoch and
retired triggering instruction permit virtual event1 with payload `[0]`.
Native code still drains the event, publishes its response and sets its ready
byte. Original second-image uploads are checked against the exact source bytes
and extent. The two processor-local buffers at1000/2000, each100h words, are
explicit virtual allocations, not ARM pointers or recovered hardware values.

The base command catalog is **02** with two arguments and no reply payload,
**62** with one argument and one status word, **66** with no arguments and one
status word, and **67** with two arguments and one status word. Supported
status words are virtual0. Command62 accepts modes1..3 and schedules a separate
event63 `[0,requested_mode]` after its reply is consumed, as detailed below.
Native reset-pin writes3 then8003 can separately schedule
event63 with payload `[0,1]`, declaring virtual success/mode1. Delivery waits
for a positive later epoch and trigger retirement. These shapes are derived
from the native consumers; their physical provenance remains unknown. The
declared reset mode becomes ready only when the original complete63 response
retires. This matters because firmware may cache mode1 and skip command62;
notification, polling and archive load alone do not establish camera readiness.

Finite indices3F04..11 have declared virtual reset0. The original gain/mute
helpers may update the proved writable subset; other fields retain0. This
stored configuration is separate from command readiness and receive packets.
The original mode1 camera helper may also write the fixed zero shadow input
at3F03 when the wire is idle and any existing frame is fully consumed. This
accepts the actualB26FD2 halfword store without new storage or readback;
reads at3F03 still return the declared upload-buffer extent. Nonzero values,
other sites and unfinished transfers remain unsupported. See the
[Camera policy](camera.md) for its separate command/frame catalog and native
application evidence. Commands40/44 belong to the optional [sound service](sound.md).
Other unsupported opcodes, indices, payloads and contexts trap rather than imply success.

Every bus access checks its original driver span, native instruction direction,
width, effective address and store source, ordinary stack backing and typed
owner. The only ARM upload is the proved eight-word store. Cause10 is an
independent contribution to the existing interrupt controller. Native0909
acknowledges that cause; stream consumption, indexed channel clear and native
event response remain separate operations. Neither polling nor an unrelated
IRQ acknowledgement clears the owned payload. No host RAM, CPU, callback,
clock or GUI writes implement completion.

## State identity and validation

Available saves declare the policy and complete ExternalLink/Board graph,
including pending packets, stream cursor, configuration and bounded history.
Normal save/load validation retains chronology and independent-container
ownership. An available seed cannot load an unavailable identity. False may
load the bounded older profile identities that omitted this exact False
option, retaining their original guest state; it cannot acquire an available
service during that restore.

The reviewed reset runner first normally loads unchanged048p4 under False,
then uses the public reset API with True. The replacement begins at original
reset PC0/CPSRD3 with fresh device/work state and retains only committed NOR
sector bytes. The retired machine, archived CPU/RAM, identities and profile
are not patched. Ordinary available progress resumes with matching metadata
and the normal returned replacement, without replaying reset.

**Controlled PASS, separate overlapping selections:**

| Report | Result | Executable/test/config fingerprint |
| --- | --- | --- |
| `external-link-focused-20261021-001` |135 passed, no failures/errors/skips; host67.3842900s |`7c8b3abd6d2116e67e8955a9bc4379abdd1a19eb70f628277918eac62440c654` |
| `external-link-atomic-focused-20261021-002` |15 affected checks passed, no failures/errors/skips; host10.8807579s |`809268a32b76dea2f08a21a9eabb55fa88f6c2f15a30397d40498d3ed2c502fc` |

Each report has unchanged before/after fingerprints. The second selection
rechecks the affected command-atomicity scope after its repair; it is not an
additional15 independent cases or a rerun of the entire135. Ignored JSON/log/XML
reports are under `artifacts/shared/ot756-port/`. The model tests are
[transport](../../../tests/test_ot756_external_link.py) and
[state](../../../tests/test_ot756_external_link_state.py).

Native051 is **BUDGET_EXHAUSTED exit2**, not an available-link pass. Native052
continues its retained-NOR reset and **FAILS** on a bootstrap NOR-writer owner
guard before the available probe.
Full regression is user-deferred for the next three to four milestones. No
reset-to-No-SIM, Home or physical timing result is established here.

## Native available initialization and the reply-clear repair

**CONFIRMED — native reset with HLE:** fresh-storage053 normally restores a
constructor reset checkpoint (PC0/CPSRD3, zero work and no committed sectors).
It executes reset/scatter/kernel, startup admission and the logo; original
B24D56 executes once, uploads all2946 words, installs/unmasks source10 and
enters B24CE6. Original event1 invokes B24EBA and sets its own readiness byte.
The service supplies bounded bus data/IRQ causes; it does not write that byte,
the native vector, task state or guest PC. Physical processor identity and
response timing remain **UNKNOWN**, with selected replies **virtual policy**.

Whole053 is **FAIL1**, not a boot pass: at23751Q/9102742 instruction entries/
134 IRQ entries it stops at B2534C/LRB2659D/SP0314C0E0. Original B26580 calls
BBA3D8, whose BBA414 clears the consumed command02 reply. The parent B25340..4C
then clears3FA0 again. Rejecting that second store was an emulator protocol
error. That initial no-op repair was limited to this exact original parent and
three binary-verified status callbacks: B251E8/62, B2502A/66 and B25F5E/67. Its
guards required the original code/state/operands, complete ordinary stack
receipt, matching last command, empty channels and consumed length/status.
The causal extension below replaces the unrelated-channel restrictions with
an explicit consumed-reply receipt. The no-op does not clear an
unread packet or change a cause, counter, history or timer.

New focused report003 preserves **30PASS/6FAIL/0ERROR/0SKIP**: the implementation
used an unavailable halfword helper. After replacing it with bounded byte reads,
affected report004 passes **23/0/0/0**,18.29 console/19.1862996 host seconds,
unchanged fingerprint
`717a4905358daf87edd840a35c89164549fb69b1365a1482c2e29f6d86041aef`.
The new four positive fragments execute original command publication, reply
consumption and both clears. Their later-command setup explicitly declares a
post-upload device boundary; they do not prove the omitted91729-word upload.
Four negative receipts reject before protected state changes. Earlier135/15
selections and report003 overlap; they are not summed as a final suite.

Native055 resumes unchanged053p11 and consumes02 plus both clears. Whole result
is **FAIL1** at23751Q/9103009 entries/134 IRQs,17.9055658 host seconds, with no
observer/finalization errors. The next guard is task-header H38 at1565C,
LR1BF83/SP0314C070/R10=0314BC28. This is a deeper native1007 packet-header
caller, before the second upload; its frame is being investigated. LCD output
still contains only the native logo. No-SIM/Home/SIM insertion remain unobserved.

The ordinary055 checkpoint before this failure is
`native-external-link-reply-resume-055/progress-0001.ppst`, SHA256
`8c724939a882c28e90c297f42b2539b45aebf9dd903c5a2a1bb3e8252c553442`;
sidecar SHA256
`52c1d01af8f8de703ea9337d4ff8d79c0efe01d5a76e09d47b8e3bd37ab97427`.
It is22992Q/8733419 entries and has no completed NOR operations. Preserved
052/054-R2 instead retain048's committed sectors and stop before initialization
at the distinct bootstrap B7F17C synchronous NOR writer. No archived data was
patched or silently discarded to make that route pass.

The [verified loader header](startup-task-config.md#task1007-available-path-header17-abi-2026-10-21)
now covers its actual C017/B250BD caller, preserving the older fixed16 ABI.
The shared127-case header/NOR selection passes on fingerprint
`e290a2216d3b6592fb7a0c2017ddf7a60d3f1e0160ee7417d4b7962dc68eb9e4`;
see the linked guide for the command, breakdown and fixture limits.

**CONFIRMED — historical native continuation057, reply-only62 policy:** normal restore of055p1 executes the
full91729-halfword second upload and command62 with argument2/status0 through
the original reply/IRQ path. Its final state has2 commands,3 notifications,
no pending transfer/reply/event,144 completed NOR operations and pendingNone.
Whole result is **BUDGET_EXHAUSTED2**,42992Q/21878631 entries/735 IRQs,
266.5391340 host seconds. The executable/test fingerprint remains unchanged;
base and notice observers report no errors. The eight notice points have no
hits, and LCD remains10240 word writes/20480 samples from the native logo.
This is successful scoped upload/command execution, not a completed boot.

Latest057p20 archive SHA256 is
`dd390fae66efd6654d83dc351368308f58d0af0f64fcd2b91fbab5f5ca21d8fc`,
sidecar SHA256
`5837f5c4d88fb3429278d5ade3b25568d0eebfeadd1056d6f0fc3dd181b1938f`.
This is a post62 state under the incomplete reply-only policy. It is preserved
as evidence and cannot resume under the corrected causal contract below.
No-SIM/Home and insertion remain unobserved.

## Command62 reply and asynchronous mode completion (2026-10-21)

**BINARY:** B2521E publishes command62 with one requested-mode halfword when
the native mode at0315F6B0+36 differs. After transport returns, B25252 calls
B24F46 to wait on group0315F6BC/mask1. The reply callback B251BE consumes its
one-word status. Status0 reaches B25200, stores result0 and returns **without
signalling that group**. Its error branches signal the group instead.
The separate event63 callback B253C0 consumes two halfwords. Status0 with
mode1..3 stores the native mode at+36, acknowledges/responds to the event and
reaches the original group signal at B25444. A command reply alone therefore
does not complete a successful mode change. The later pin-reset63/mode1 route
is a separate trigger.

The opt-in service now reserves both queue slots before committing command62:
reply `[0]`, then event63 `[0,requested_mode]`. Delivery of the latter remains
blocked by the owned reply. Its trigger is rebased when native BBA414 actually
consumes that reply, requiring a later positive board epoch and instruction
retirement. One mode change may be outstanding; a second62 fails before any
queue effect, while unrelated supported command queues remain usable. These
success payloads and timing are **declared virtual policy**, not physical
processor identity or measured wire timing. No guest mode, wait, callback,
readiness flag or GUI result is written by the service.

Native BBA414 records a scalar consumed-reply receipt. The exact parent zero
stores remain idempotent after that receipt, even when an independent63 packet
is pending or asserted on IRQ10. They do not alter the independent queue,
packet or cause. Matching code, operands, complete native frame and consumed
length/status remain required. The original initial02 frame alone retains a
bounded legacy receipt-absent case: one committed command, firmware_words0 and its exact saved
opcode/count/length guards. A present receipt must match.

Class fields, profile identity and default False policy remain unchanged.
Normal validation rejects known post62 histories lacking the new causal
request and a corresponding pending/delivered63 receipt; it never creates an
event during restore. In particular, old057/060 post62 states are not replay
inputs for this fix. Resume from the unchanged **pre62**055p1 archive identified
above, using the normal returned replacement. An earlier archive between the
initial02 helper and its parent clear can still complete that original clear.

[Twenty-one focused cases](../../../tests/test_ot756_external_link_mode_completion.py)
cover requested modes1..3, original reply/63 consumers, pending and active IRQ
ownership through both clears, four replacement archives, atomic queue
capacity/second62 rejection, queued66 preservation, old post62 graph rejection
and pre62/mid02 compatibility. Their post-upload boundary is explicit; the mode
callback stops before calling an uninitialized fixture kernel group. Native
boot, a completed wait and No-SIM are not fixture claims. Source/test SHA-256:
`2ba273daaa7705026ada6e6a2e6f7ec4533f94543b103cc7cdd211a8b5220eeb` /
`b8adae6f12114e3dd46427d03f2247f3406883e3a28f92636c6e09829d63a1d2`
(after the fixture-clock repair below).

The [shared focused006 report](../../../artifacts/shared/ot756-port/external-link-mode-and-bootstrap-20261021-006.json)
preserves **152PASS/5FAIL/0ERROR/0SKIP** in133.9041441host seconds, unchanged
fingerprint `42def042d8a30c30a8c9022d2c6d61d955262dc64e94636e9c5c690415c98c5b`.
Its roster is21 mode +23 transport +13 state, plus19 bootstrap-child +19 marker
and62 retained NOR cases. All five failures are new archive fixtures whose
explicit clock step omitted other epoch consumers, exposing the unchanged
FreeCounterAlarm coherence check. The fixture helper now follows the full
Machine.run device-clock order without executing CPU or changing work counters;
production validation is unchanged.

The [affected007 recheck](../../../artifacts/shared/ot756-port/external-link-mode-fixture-repair-20261021-007.json)
passes **44/0FAIL/0ERROR/0SKIP** (21 mode and23 transport) in51.0882196host
seconds, unchanged fingerprint
`6f5e828fa329a03abc666a6acf1df60fe686aa892146e60f7af29934c2edd0c8`.
The13 state and100 NOR passes in006 retain their separate earlier fingerprint;
they are not a fresh157-case run on007. Full regression remains deferred.

### Native causal-mode replay and later boundary

**CONFIRMED — NATIVE_SAVED_CONTINUATION_WITH_HLE:**062 normally restores the
pre62 state055p1 and runs6000 ordinary opportunities. All91729 words of the
second upload execute. Original IRQ10 enters four times; B253C0 consumes the
separate63 mode event once, the native wait returns twice across the startup
sequence, and66 follows. There is no timeout callback or pending link packet
at the end. The result is **BUDGET_EXHAUSTED2**,28992Q/10027310 entries/299 IRQs,
80.9526818host seconds under concurrent workload, with the original logo
unchanged. This proves this causal wait completion, not Home or No-SIM.
Its latest safe archive is062p12, SHA256
`c52ae0d035951e573ac28a1f835ea14d5bd37c781c78d928a8fc06fc26d4c2e4`;
sidecar `2a45f9c2372b7ea55d6bccdf088607fac008e2b13b32896d08099954c4a96994`.

Forward064 normally restores062p12. Whole result **FAIL1** at32264Q/
11353360 entries: stored4008 selector RMW guard at03B725EE/LR03B725E1,
SP0314C128/CPSR40000033. The final stored configuration/native caller is a
separate service boundary under investigation, not a timeout. Latest safe
064p3 is31992Q/11195078 entries, archive SHA256
`e32241dbd8d6b61814d9b36d4b3137d1362de7907119a12c62328d40638ace01`,
sidecar `4790bb9a4a791b442ca21d100f19fb35bfddc0d01efe9c92ddec01dc69bfcf66`.
Both runs have unchanged executable/test fingerprint007 and no finalization
or notice-observer errors. Their manifests, summaries, bounded CPU observations
and captures are under the model's ignored artifact directory. No guest
register/vector/flag/message or time was changed to make either run progress.

### Native reset trace and later register boundary

Native066 passes the [second mailbox producer](dsp-mailbox.md#available-startup-second-enqueue-abi)
and reaches GUI event27, card-channel initialization and original reset-pin
low/high stores. Whole066 **FAIL1** is a host logging defect: the historical
`reset_request` journal's `event` field collided with Trace's argument name.
Only the trace projection now calls that field `firmware_event`; the saved
journal and peripheral transaction are unchanged. The real-Trace controlled
test executes the native enable/low/high fragments with explicitly separated
device time, verifies the unchanged journal and delayed event63, and does not
claim a sleep, native callback or boot. Selected009 passes57 checks, including
this case and44 retained external protocol checks; the other12 checks cover
repaired historical identity assertions and card archives. See its exact
command/results in the [mailbox guide](dsp-mailbox.md#available-startup-second-enqueue-abi).

**CONFIRMED — native067:** ordinary restoration of066p4 reexecutes the native
reset sequence, consumes event63 `[0,1]` through B253C0, returns from the original
wait and completes command67 `[2,2]`/status0. No link packet is pending. Whole
result is **FAIL1**,37760Q/12636944 entries/580 IRQs, at a new halfword read of
060068CC, PC03B2BD44/LR03B27E1D/SP0314C118/CPSR33. The new peripheral is
unimplemented; no permissive zero read was added. Latest safe067p1 is36992Q,
archive SHA256
`d0f6309988bba41eca1367c99ddd8b19ecc50810c3326df59000ea2898383716`,
sidecar `844887928021d002add3e8009996baa73065d26de0be6250868176039c5e93f7`.
The bounded CPU-only popup observer sees resource2502 at37394Q, rather than
the No-SIM candidates1663/2532. It proves the original call arguments only;
there are no new LCD samples. Both066/067 preserve the logo, without notice,
Home, insertion or settings acceptance. No full regression was run.

Reproduce the fresh diagnostic launch through `run.py`, with the external image
and this explicit investigation profile saved outside committed inputs as
`C:\external-config\ot756-external-link.json`. These are selected virtual
policies, not recovered factory settings:

```json
{
  "machine": "alcatel-ot756",
  "quantum": 1000,
  "startup_latch": 16,
  "hold_startup_contact": true,
  "counter_ticks_per_opportunity": 32,
  "virtual_periodic_clock": true,
  "virtual_property_word": 2564,
  "virtual_property_pair": 270472716,
  "virtual_nor_property": "0900170810131b0f",
  "virtual_task_query_status": 0,
  "virtual_dsp_mailbox": true,
  "virtual_external_port": true
}
```

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --config C:\external-config\ot756-external-link.json --fresh-nvram --output artifacts/devices/alcatel-ot756/external-link-new-run --max-quanta 24000 --lcd-capture --trace bootstrap,assertion,cpu,external_link
```

This command is a bounded investigation route, not a No-SIM acceptance or a
persistence-validation procedure. Native durable settings were M7 NOT_RUN in
this investigation; later [language persistence](settings-evidence.md) has a
separate native retirement and NOR-only cold-restart result.

## Operations after reset completion

The native indexed bus uses halfword selectors at `02100000`, indexed values at
`02180000`, and a stream at `02080000`. A successful event63 consumer permits
B254C0 to return into B27E28; it does not itself complete the GUI request.

| Native operation | Consumed contract and boundary |
| --- | --- |
| BBA0D2/B250D4 | Mode1 reads indices3F00..03. Every mode also reads3F0C,3F10 and3F11 into the native configuration shadow. Modes2/3 read further fields3F04..0F. These are distinct from completion packets. |
| B260BE | Native mute RMW for indices3F08,3F0A,3F0B,3F09 and3F0C. The value comes from the native shadow, bit15 and the original mask argument. No response packet is consumed. |
| B25FD6/B27B92 | Native gain RMW of those same five indices. B27B92 selects parameters from original resource6144 and the B85468/B854F6 tables; the host must not replace those native selections. |
| B25F90 | Command67, metadata0, exactly two arguments. B27E28 chooses either `[5,1]` or a native table selector with2. This is a later B27E28 branch;062 instead issues66 immediately after the requested-mode completion. |
| B29344/B25C8E, conditional | Native stream setup selects a mode with command02, then command40 with five arguments: stream selector, high/low byte-extent words,1,2. B29344 decrements that extent by uploaded bytes; the source buffer is a separate native record field. [Payload decoding and stream completion remain unproved](sound-evidence.md). |
| B25DBE/B25E02, conditional | Command44 with one stream-selector argument. A command reply does not establish that all later stream notifications have occurred. |

**BINARY:** B25F90 supplies callback B25F35. B25F34 checks reply opcode67,
uses B26580/BBA55E to obtain its original fixed length of one halfword, drains
that word and acknowledges the reply. Status0 stores native result0 at0315F748;
status1 selects11001042, another nonzero status11001044, and an opcode mismatch
11001041. Native B6AFDC then signals group0315F704/mask0100. A zero-length
reply would leave the consumed status uninitialized and is not this contract.
Commands40 and44 also consume a status word. Their success status does not
justify synthetic completion callbacks or arbitrary receive data.

## What releases the current GUI wait

**ZIP048p4:** class1 object033BCAFC remains state3, previous2. Its deferred
FIFO retains two36-byte request clones,03006128 and03006180, whose channel bytes
are4 and1. The GUI's saved native ancestry contains DFE685 and DD7C17.

**BINARY:** DFE5FE is a six-iteration startup configuration loop, issuing
DF515A with packed argument01870024: class1, subcommand87, length36. Its channel
order is4,1,3,5,2,6. This packed argument is not the later class6 getter06870001.
The saved channel1 request matches the current GUI call; no common producer is
inferred for both retained clones merely from their matching command format.

The exact native completion producer is B28B18, using descriptor B85EEC for
message1003/length1C. It publishes two native words at message+10/+14 and
status/handle bytes at+18/+19 through the original message service. B28B56 is
its wrapper. B29906 can leave the operation asynchronous with status8; later
B29A94/B2A564 processing can reach the completion producer. A reset event alone
does not authorize this message.

D102EE dispatches native1003 to D1141E. That function first processes eligible
records through D121F6, then D11474 calls D10C6A to set class1 state2. Original
CE763C/CF00EE schedule deferred replay through CF0134; replay can make the
object busy again. Subcommand87 dispatches through D10288/D1028C to **D10814**,
which validates and applies the requested configuration before the native
reply path D10C3C/CEFDCC. Earlier notes naming D10904 for87 were incorrect;
D10904 handles84.

After DFE5FE returns, DD7AEC still performs native settings and SIM-status
queries. The conditional [No-SIM notice](startup-lookahead.md#gui-handoff-and-later-sim-work)
requires its own class12/event01BB dispatch, consumed status, original text
request and new visible LCD output. The native1003/replay/reply chain and that
notice have not been observed together. No fixed count of remaining fixes,
No-SIM/Home acceptance or SIM insertion is established by this static analysis.
