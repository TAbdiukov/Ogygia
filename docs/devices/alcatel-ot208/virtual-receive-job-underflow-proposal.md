# Approved identified receive-job underflow continuation

The user has **separately approved** `VirtualReceiveJobUnderflowInputs` for
bounded unlocked bring-up. Intrinsic defaults remain off; the active unlocked
profile explicitly selects `receive_job_policy="virtual-underflow"`. The policy
supplies exactly one deliberately virtual raw `0/0/0` triplet per verified
logical request 5..2740 of the identified native job `444CC`. This is at most
2736 further triplets/8208 halfwords. It does not
extend the two finite providers implicitly: their approved first nine words and
separate deferred triplet must already be complete and remain unchanged.
Approval and selection do not establish a live continuation outcome. The
pre-selection runtime boundary below remains the latest acceptance recorded
here; terminal behavior, Home and the physical-key transition remain open.

All three fields, including the companion words, are explicit virtual test data.
Their physical meanings and real DSP producers remain **UNKNOWN**. Raw zero is
not presented as physical no-signal, a recovered error response or successful
radio operation. There is no DSP acknowledgement, readiness, completion, status
word or IRQ. Every actual MCU command remains pending in its existing owner,
even when ordinary native result/job counters later advance.

## Evidence and disproved hypotheses

**CONFIRMED runtime:** after the separately approved deferred triplet, native
firmware reaches the second batch's immediate B0 read at`081835CE`,
CPU96,903,784/device108,428,866. The external checkpoint is
`cold-unlocked-runtime-debug-20261103/approved-deferred-triplet-next-immediate-checkpoint`.
Eight MCU commands are captured, four native result records exist, and the
result FIFO producer/consumer are4/3. The first four channel filters are-887.
The stop is the earlier nine-word provider's deliberate limit. This is the
pre-selection checkpoint, not evidence of accepted whole-job continuation.

The supplied C `sub_1837E4` at line415285 and `sub_1838BA` at line415338 support
the immediate/deferred structure. Raw unlocked instructions establish the exact
addresses and operands; displayed C constants for deferred channel/gain were
previously disproved. Original C `sub_19A9F0` at line439229 supports the result
consumer. The [request evidence](dsp-runtime-request-evidence.md) records the
native producer, finite target, credit plateaus and scheduling/completion
distinction. The supplied C is never built into the emulator.

**CONFIRMED raw:** immediate PCs`081835CE/E6/EA` read the three halfwords at
`500000B0/B6/B8 +32*slot`, slots0..2. Deferred PCs`0818365E/76/7A` read
`50000110/116/118`, slot3. The deferred first read precedes native stack
allocation; its companions use SP−14h. Only registers participating in these
native operands, the loop bound, saved dispatcher return and prior zero-word
dependencies are guarded. **DISPROVED:** interrupted-task R8/R9/R11 literals
from the first capture are invariants of later epochs. Native code does not
use them to produce these reads.

**CONFIRMED raw:** callback producer/consumer live at`B9E3C/B9E40`; the16-entry
ring starts at`B9E44`. The current callback record is indexed by`(consumer−1)&15`.
Copied dispatcher`400018F2..40001902` corresponds to ROM`0827DE82..0827DE92`.
The native enqueue uses the same masked ring. Immediate and deferred records
must respectively be`08183581(arg6)` and`08183655(arg3)`. Their following
marker, delimiter and deferred/new-immediate records retain the observed order.
The result producer identifies the next logical request independently of reused
hardware slot addresses.

**CONFIRMED native numerical characterization:** the job's548-entry cursor maps
through native producer`080E3844` and lookup`0818FEC8` to channels0..124,
975..1023 and512..885. Five passes give target2740. Native gain values are not
constant: the independent first pass yields159..181, and later passes354..377.
Filters also continue changing. Therefore neither gain168 nor filter−887 can
be imposed across this job.

Each historical request already captures the MCU-authored BSI gain code at
`80220068+10h*slot`. The provider decodes that code with unchanged native ROM gain
rows and the bounded ordinary calibration-correction table. It compares the
result to the actual current gain or saved older deferred gain. It does not
invent a gain or a calibration measurement. For deferred input it retains the
older immediate batch's channel/gain; the newer current arrays cannot substitute
for that provenance. Correction-table bytes may not change within a triplet.

The independent external artifact
`research/receive-job-channel-gain-native-characterization-20261103.json`, SHA256
`217733dfa54d7602f8504d9c2e24f00f875d7f911cede18a9a17360a3c668d8c`,
executes unchanged producer, default-gain, correction, quantization and converter
code for all2740 positions. Every decoded gain matches its native result, every
raw-zero conversion yields category2, no device access occurs and ROM stays
unchanged. This is isolated numerical characterization, not a scheduler run or
physical DSP/RF evidence. Family `Power_EQUNDERFLOW` names the native category;
it does not establish a real raw-zero input.

## Guarded contract and boundary

The constructor accepts external firmware plus `memory_read`, `registers`,
`request_query`, `initial_policy_snapshot`, `deferred_policy_snapshot`,
`marker_snapshot`, `timing_snapshot` and optional `device_clock` callbacks.
`enabled` defaults false. Disabled operation reads no runtime state and supplies
no word. Before both finite providers complete, this continuation delegates so
their existing guards remain authoritative.

The request callback is the real owner's constant-size
`request_snapshot_for(logical_serial)`. A one-time bounded query of the first
eight records checks both approved providers' original history digests. Normal
publication queries only the relevant request, never the entire history.
Component and trace snapshots retain bounded latest/batch metadata.

Each admitted word requires all of the following:

- Host logical sequence starts5 and cannot skip or replay. Native result
  producer must be exactly logical serial−1 throughout its three reads. The
  preceding native six-byte record must actually be`0/0/2` before advancing.
  The provider writes no result queue, filter, job counter, PC or CPU register.
- The exact same job has producer/parser/completion callbacks
  `080E3845/081A63A5/080F8289`, wrap548 and target2740. Native consumed≤result
  producer<captured commands≤issued≤2740; pending-job depth is at most16 and
  the result FIFO has room below4. Native MCU request-ring counters agree,
  unread context pointers name the same job, indices equal counters modulo548,
  and the verified548-sized credit plateaus remain monotonic.
- Every relevant request exists, has exact logical/batch/slot/command/frame
  provenance and remains pending. Later requests retain their native job
  admission proof. A software capture capacity never substitutes for a real
  captured command. Partial native counter updates remain diagnostic.
- Current immediate arrays match the actual captured batch and native channel
  mapping. Historical BSI gain code, actual ordinary correction table and live
  gain agree. A deferred call uses the cached older pair and permits only its
  same captured batch or one following batch. Same-batch allowance supports
  credit pauses and terminal scheduling; several-batches-ahead lag is rejected.
- Live native code, copied dispatcher/filter code, callback ring, caller/stack
  operands and ROM ordering/normalization/threshold/gain tables still match the
  external image. Unknown widths, order, slots, jobs or consumers remain strict.
- The three immediate results share one native timing epoch. Deferred slot3
  requires a later actual TDMA request and withdrawal. The pulse is inactive;
  counter, validation epoch and optional device clock agree and never regress.
  Real credit pauses may leave gaps, but elapsed time creates no input credit.
  The separately guarded frame-marker consumer must have actually run.

Terminal scheduling-slot clearing at issued2740 is permitted under the known
native rule. It is distinct from consumed2740 and does not claim job completion.
After logical2740 no further test triplet is supplied. Other jobs, consumers,
status ports, DSP algorithms, RF success and future jobs remain unsupported.
The user has now given the separate whole-job approval, and the active unlocked
profile selects this bounded policy. Intrinsic and strict profiles remain off.
Other jobs and unsupported terminal contexts retain their diagnostic boundary;
selection supplies no live-outcome claim.

## Validation

83 component and external-input checks pass without skips. They include the
unchanged-ROM second immediate batch's nine reads and native callbacks, a
synthetic complete2736-triplet continuation through all548 wrap and credit
boundaries, strict terminal exhaustion, native result publication requirements,
replay, current/older deferred correlation, credit-pause epochs, timing/caller/
queue/job/code failures, malformed gain codes/correction tables and default off.
The external decoder comparison independently checks all2740 numerical cases.

The native second-batch regression obtains result producer7/consumer3 and native
underflow records, with filters-887 for channels0..6 and unchanged-608 for
channel7. It preserves all eight pending requests, both finite providers and
ROM. No callee is stubbed. The whole-job scheduling test uses explicitly
synthetic ordinary-state fixtures; it is not a live end-to-end scan result.

**UNKNOWN terminal callback shape:** the current deferred guard requires a
following argument6 immediate callback and a four-slot batch. The native
`080EDE10` empty-request path may omit that callback after the last requests
are scheduled. The provider will stop diagnostically if the final real context
differs. The synthetic terminal exercise does not establish this queue shape;
actual arrival must resolve it before any guard adjustment.

External tests use `OT208_UNLOCKED_FIRMWARE`, `OT208_RECEIVE_JOB_CHECKPOINT`
and `OT208_RECEIVE_JOB_CHARACTERIZATION`. Missing optional evidence skips its
check and is not a pass. Firmware, supplied C, captures and numerical artifacts
remain external. Home and a physical-key visible transition remain open.

The final focused union passes556 checks with0 skips in38.13 seconds. It includes
these83 component cases,15 profile/Machine cases, the finite receive regressions,
and launch/other-policy/device checks, with both external images, all three
receive checkpoints and the numerical artifact configured. This is focused
candidate validation, distinct from the earlier frozen full OT-208 regression.
That candidate validation did not establish live whole-phone continuation.
The subsequent approval permits explicit selection within the guarded bounds;
its runtime outcome must be recorded from the continuing firmware execution.
