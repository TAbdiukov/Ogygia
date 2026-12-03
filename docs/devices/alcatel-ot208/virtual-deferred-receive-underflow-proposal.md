# Deferred receive underflow input proposal

The separate `VirtualDeferredReceiveUnderflowInputs` component is **intrinsically
off and separately approved for explicit unlocked-profile selection**. The user
approved exactly three deliberately virtual zero halfwords for the first batch's
deferred slot3, independently of the earlier nine immediate words. Later inputs
remain strict. This selection recovers no physical radio or DSP output.

| Order | Native PC | Halfword address | Proposed raw test word |
| --- | --- | --- | --- |
| 1 | `0818365E` | `50000110` | `0000` |
| 2 | `08183676` | `50000116` | `0000` |
| 3 | `0818367A` | `50000118` | `0000` |

All three words are new test input, including the companion fields whose physical
meanings remain **UNKNOWN**. Zero is not a recovered physical sample, no-signal
value, hardware error response or successful RF result. The component supplies
no DSP completion, readiness, acknowledgement or IRQ. All eight captured MCU
command3 requests remain pending.

## Native evidence and disproved hypotheses

**CONFIRMED:** controlled firmware reaches this read after the approved first
nine inputs, a second guarded frame-marker input and four further native DSP
requests. The external frozen checkpoint is
`cold-unlocked-runtime-debug-20261103/deferred-receive-first-read-checkpoint`.
Its diagnostic SHA256 is
`5eee0873444c9a8a00e77f931e8818f178acf15c69c67e027d103760d2f95ad9`.
CPU96,903,505/device108,428,587 is stopped before the first halfword read.

**CONFIRMED:** native entry `08183654` corresponds to original-image bytes at
`1838B8`, two bytes before the displayed C `sub_1838BA`. The raw function loads
the saved old-batch channel and gain from `BB61C/BB61E`: channel3 and gain168.
The currently staged new batch instead has channels4..7. **DISPROVED:** displayed
C constants3082/4110 describe this channel/gain; those are decompiler artifacts.
The queued callback and its saved data establish that this is the first batch's
deferred slot, rather than a result for the newest slot3 request.

**CONFIRMED:** the first read runs with SP`40005C38`, before native `SUB SP,#14`.
The two companion reads run with SP`40005C24`. Treating all three as the same
frame is disproved by unchanged instruction execution. Per-read registers,
saved caller returns, callback FIFO and copied dispatcher/filter code are
checked individually.

The ROM ordering flag is1. Raw zero is normalized by unchanged firmware to-750
using its signed-6000 offset, and the native converter returns category2. Family
definitions describe this as `Power_EQUNDERFLOW`; they support the category
name, not a physical interpretation of raw zero. The native channel3 filter
changes from-608 to-887, and the six-byte queue receives `000000000200`.
Its producer changes3 to4 while its consumer remains3. The first three records
and filters are preserved; the native job's consumed count stays3 until a later
consumer runs. This is not completion of the scan job or a Home milestone.

**CONFIRMED:** the queue callback receives full R1`58000002`, including a captured
high stack halfword. Its native six-byte copy retains the low halfword category2.
The regression preserves that stack state; it does not replace full R1 with2.
The two companion halfwords are deliberately supplied test data and persist in
the queue, even where a later underflow branch ignores them.

The independent isolated characterization, using unchanged ROM and frozen RAM,
is `research/deferred-receive-zero-characterization-20261103.json`, SHA256
`02004f485f9d8e9b443446cec88c008e5b96fe3241eae1baa8cd3bb16cef53ba`.
It executes203 native instructions, all three reads and native callbacks, then
returns to `400018D0` with unchanged ROM and no unexpected writes. Additional
guard provenance is `research/deferred-receive-guard-evidence-20261103.json`,
SHA256 `7c3b9c46464c1da44aebe8a0ca1eaf83f648b9169cf8a2dff0f3101d867b4895`.
These are isolated tests, not authorization or live input publication.

## Guard and strict boundary

The constructor accepts the external image plus `memory_read`, `registers`,
`request_snapshot`, `initial_policy_snapshot`, `timing_snapshot` and
`marker_snapshot` callbacks. `device_clock` is optional. `enabled` defaults
false; disabled operation consults no runtime callback and supplies no word.
The external image must match the exact supported unlocked identity.

Enabled operation requires all of the following actual owner/state evidence:

- The approved nine-word component is complete, with its original frame and
  digest of the first four pending MCU requests. The first four records retain
  their original schema; the second four have batch2/logical-serial metadata.
  Eight ordered command3 requests, two complete MCU output batches and all
  eight pending records are required. Their combined digest is frozen for this
  triplet. No pending state is retired or acknowledged.
- The separate marker owner has actually consumed two approved inputs under
  its native caller/frame/port/value convention. A retained word or timer alone
  creates no authorization. No marker token is consumed here.
- The actual old deferred FIFO record `08183655(arg3)` precedes the new immediate
  batch `08183581(arg6)` and delimiter. Saved channel3/gain168, new channels4..7,
  native request producer12/consumer8, result-context producer12/consumer3,
  job callbacks and first-three queue/filter/aggregator effects all match.
- The exact per-read PC, width, registers and native stack allocation match.
  Live consumer/converter/queue bytes, copied dispatcher/filter bytes and ROM
  ordering/normalization tables still match the external image.
- TDMA validation678/frame677 and the third actual DSP timing request followed
  by its withdrawal are observed. Its pulse is inactive. The bounded instruction
  clock, counter and optional device clock agree and never regress. These are
  request provenance checks, not physical timing or DSP-ready evidence.

The request owner's software capture capacity is distinct from its actual pending
count. Capacity8 requires the non-job mode; capacity2740 requires the explicit
boolean job-capture capability for this same identified native job. Both admit
only the exact eight actual requests and the same three reads here. A larger
output-capture capacity supplies no extra result word or receive epoch. Other
limits, mismatched capability flags and a ninth actual request remain diagnostic.

Only the three ordered halfword reads above can return zero. The new immediate
batch, every future deferred invocation, alternate byte ordering and other
ports/consumers remain strict. Wrong known widths, order, state or replay stop
diagnostically. No instructions, assertions, callbacks, RAM results or CPU
registers are patched. The provider only reads ordinary memory for its guards;
native firmware performs conversion, filter updates and queue writes.

## Validation

125 component and external-native checks pass without skips. They cover default
off, exact finite publication, strict future delegation, replay and wrong
width/order, every read-context register, stack allocation, old/new batch
correlation, request history, native code/data, caller frames, FIFO/job/filter
prefix, marker and timing provenance, and clock disagreement/regression.

The external regression starts at the captured first read, executes all three
reads and callbacks without stubs, returns to `400018D0`, obtains the expected
native queue/filter changes and preserves all eight pending request records,
the approved nine-word owner and the marker owner. ROM stays unchanged.
Firmware, C, native artifacts and captures remain external to the repository.
No claim is made for live enablement, later request epochs, Home or a physical
key transition.

Machine exposes `deferred_receive_policy="virtual-underflow"` as a separate
explicit selector. Its intrinsic default remains `strict`. The active unlocked
profile explicitly selects the separately approved triplet; immediate-word selection alone does not select the deferred
provider. The option requires both the approved initial-input policy and the
verified-request frame-input policy. Its constructor binds their actual owners
and the actual request/timing owners; it creates no input credit.

The nine profile checks and three Machine checks also pass with both external
firmware/checkpoint inputs configured, giving137 passing focused cases with no
skips. Machine tests reject an unproved initial frame, execute the unchanged
three-read conversion/filter/queue path through Board routing, preserve all
eight pending records and verify unsupported consumers still delegate to strict
retirement. Compilation and whitespace checks pass. At that prepared checkpoint,
no live word was enabled; the approved continuation is recorded below.

## Approved live continuation

The selected policy at the deferred read preserves CPU/CPSR, clocks, RAM
and all eight request records.
Native firmware reads all three test words, performs its own conversion and
channel3 filter update, and writes the fourth six-byte result record. The
initial nine-word provider remains at9 issued words, and the deferred provider
finishes at3. Every captured DSP request remains pending.

Execution continues279 admissions to the next immediate consumer at081835CE,
CPU96,903,784/device108,428,866. The initial provider stops at its original
nine-word limit before any next-batch value. The later identified-job provider has a separate budget and native guards.
[Identified-job policy](virtual-receive-job-underflow-proposal.md)
The external `approved-deferred-triplet-next-immediate-checkpoint/diagnostic.json`
SHA256 is `219fa5b4e46e0e463fcac3ad8866321d0d6320d8b845a031e5c736c2e6c5468c`.
The post-selection deferred/profile/Machine/request suites pass159 cases with
no skips. Device-definition validation also passes56 checks. The only frame is
the native startup logo in this capture. Its key callback count is zero.
[Native Home and input results](runtime-feature-milestones.md)
