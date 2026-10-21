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

`virtual_external_port` is an exact boolean, default **False**. False retains
the unavailable input and has no ExternalLink object, source10 owner or indexed
bus mapping. True constructs the device-owned
[ExternalLink](../../../src/ot756/external_link.py), maps its three additional
bus pages and declares policy `ot756-external-link-available-service-v1`.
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

The command catalog is **02** with two arguments and no reply payload,
**62** with one argument and one status word, **66** with no arguments and one
status word, and **67** with two arguments and one status word. Supported
status words are virtual0. Native reset-pin writes3 then8003 can schedule
event63 with payload `[0,1]`, declaring virtual success/mode1. Delivery waits
for a positive later epoch and trigger retirement. These shapes are derived
from the native consumers; their physical provenance remains unknown.

Finite indices3F04..11 have declared virtual reset0. The original gain/mute
helpers may update the proved writable subset; other fields retain0. This
stored configuration is separate from command readiness and receive packets.
Unknown opcodes, indices, payloads and contexts trap rather than imply success.
In particular, the conditional commands40/44 in the lookahead table below are
not part of this implemented catalog.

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
error. The repaired no-op is limited to this exact original parent and three
binary-verified status callbacks: B251E8/62, B2502A/66 and B25F5E/67. All require
the original code/state/operands, complete ordinary stack receipt, matching
last command, empty channels and consumed length/status. It does not clear an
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

The latest ordinary available checkpoint is
`native-external-link-reply-resume-055/progress-0001.ppst`, SHA256
`8c724939a882c28e90c297f42b2539b45aebf9dd903c5a2a1bb3e8252c553442`;
sidecar SHA256
`52c1d01af8f8de703ea9337d4ff8d79c0efe01d5a76e09d47b8e3bd37ab97427`.
It is22992Q/8733419 entries and has no completed NOR operations. Preserved
052/054-R2 instead retain048's committed sectors and stop before initialization
at the distinct bootstrap B7F17C synchronous NOR writer. No archived data was
patched or silently discarded to make that route pass.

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
persistence-validation procedure. Native durable settings remain M7 NOT_RUN.

## Operations after reset completion

The native indexed bus uses halfword selectors at `02100000`, indexed values at
`02180000`, and a stream at `02080000`. A successful event63 consumer permits
B254C0 to return into B27E28; it does not itself complete the GUI request.

| Native operation | Consumed contract and boundary |
| --- | --- |
| BBA0D2/B250D4 | Mode1 reads indices3F00..03. Every mode also reads3F0C,3F10 and3F11 into the native configuration shadow. Modes2/3 read further fields3F04..0F. These are distinct from completion packets. |
| B260BE | Native mute RMW for indices3F08,3F0A,3F0B,3F09 and3F0C. The value comes from the native shadow, bit15 and the original mask argument. No response packet is consumed. |
| B25FD6/B27B92 | Native gain RMW of those same five indices. B27B92 selects parameters from original resource6144 and the B85468/B854F6 tables; the host must not replace those native selections. |
| B25F90 | Command67, metadata0, exactly two arguments. B27E28 chooses either `[5,1]` or a native table selector with2. This is the definite command following the current reset wait. |
| B29344/B25C8E, conditional | PCM stream setup selects a mode with command02, then command40 with five arguments: stream selector, high/low native address words,1,2. Stream/DMA completion is a separate causal obligation. |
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
