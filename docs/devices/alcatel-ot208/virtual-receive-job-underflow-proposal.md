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
- The three immediate results share one native timing epoch. Ordinary overlapping
  deferred slot3 requires a later actual TDMA request and withdrawal. The pulse is inactive;
  counter, validation epoch and optional device clock agree and never regress.
  Real credit pauses may leave gaps, but elapsed time creates no input credit.
  The separately guarded frame-marker consumer must have actually run.
  The separately proved empty-credit case below retains its prior request after
  native disable; it creates no later request credit.

Terminal scheduling-slot clearing at issued2740 is permitted under the known
native rule. It is distinct from consumed2740 and does not claim job completion.
After logical2740 no further test triplet is supplied. Other jobs, consumers,
status ports, DSP algorithms, RF success and future jobs remain unsupported.
The user has now given the separate whole-job approval, and the active unlocked
profile selects this bounded policy. Intrinsic and strict profiles remain off.
Other jobs and unsupported terminal contexts retain their diagnostic boundary;
selection supplies no live-outcome claim.

## Validation

The original83 component and external-input checks pass without skips. They include the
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

**UNKNOWN terminal runtime shape:** an empty-source branch has now been proved
at the first credit boundary, as recorded below. The same native branch is
guarded at exhausted548-sized plateaus, including2740 with scheduling already
retired. Synthetic terminal coverage establishes the guard, not actual arrival
at terminal2740. Any different real context remains diagnostic.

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

## Confirmed first credit boundary

The approved live continuation reaches deferred logical548 at`0818365E`,
CPU115,873,956, with548 captured requests still pending and547 native results.
The continuation has supplied1629 words/543 triplets; the two finite providers
supplied the first four results. This is a credit pause, not terminal completion:
issued=credit548 while the total target remains2740 and active slot`45860`
still contains`444CC`. Native result producer/consumer and job consumed are547;
the MCU request ring is empty at producer=consumer548.

The frozen external checkpoint is
`cold-unlocked-runtime-debug-20261103/approved-receive-job-first-credit-boundary`.
Diagnostic SHA256 is
`d895b8028ad8fe43867938f88a086aef588ec0247694e82b146659563783fea8`.
Its immutable`receive-job-host-state.json`, SHA256
`4d1388434ccb6e3b07c82ccccd56deb64e178b52ed386aec144c03be2f9e3f8dc`,
preserves the actual provider counters, history digests and earlier batch epoch.
The native regression restores this exported host state alongside unmodified
captured RAM; it does not fabricate a preceding publication sequence.

**CONFIRMED raw and runtime:** native job filler skips the job when issued has
reached its credit limit. With no other job ready, the request filler returns
without enqueueing. Equal`BB620/BB624` takes the empty branch at`080EDEE2`;
`080EE064` publishes batch count0 and`080EE066` skips the next immediate callback
and flag reassertion. The per-frame copy/reset has already changed`BB544/BB546`
from0/2 to0/0. The conditional marker enqueue is also skipped. Callback FIFO
producer836/consumer835 therefore identifies the old deferred record, followed
by only a null delimiter. Current arrays remain channels882..885/gains164, and
the saved older pair is885/164.

The same native flag clears only bit0 of TDMA EVTENA0. Actual enabled value is
`3006`, and the DSP timing-request lane is disabled and inactive. The cached
immediate epoch(frame812, validation813, request count138) becomes deferred
epoch(frame813, validation814, count138). No fresh request pulse occurs. The
already-consumed marker138 preceded this empty frame; requiring that history
does not enqueue or invent a new marker.

The empty-context extension requires deferred slot3 at serial=count=issued=
issue limit, a548-sized plateau, native consumed/result producer=serial−1,
the exact empty MCU ring, cleared flag/count, one-record null FIFO tail and
unchanged saved channel/gain/request history. It pins the native empty caller
and exact copied flag reset, marker condition and TDMA disable code. Only the
next native frame with the identical prior request/withdrawal count is admitted.
Normal overlap still requires count4, its three-record FIFO tail and a fresh
later request. No output, counter, event or readiness is created by this change.

Original C`sub_19A95C` at line439205 and`sub_18374C` at line415262 corroborate
credit exhaustion and no enqueue. C`sub_27F89C` around lines600884,601061 and
601125 supports the flag/count/marker/timing branches. The actual binary and
captured behavior control this interpretation.

The new17 focused checks and the original83 pass together: **100 passed,
0 skips**. They cover exact empty scheduling, malformed counters/credit/flags/
FIFO/code/timing, retained causal epoch, replay and a labelled synthetic terminal
guard case. The actual native548 regression executes all three reads unchanged,
advances the native result queue to548/547, changes filter671 from−608 to−885,
preserves all548 pending requests and keeps ROM unchanged. The disabled request
lane remains at138 assertions/138 withdrawals. The additional external input
is selected with`OT208_RECEIVE_JOB_CREDIT_CHECKPOINT`. Home, the physical-key
transition and actual terminal arrival remain open.

The combined boundary validation passes116 checks with0 skips in16.67 seconds:
the original83 component cases,17 new boundary cases,12 profile cases and4 Board
cases, including native548 routing with the actual exported host state. Compilation
and explicit whitespace checks pass. This validates the narrow boundary change;
the continuing live run and an updated cold launch are separate runtime evidence.

## Pending MCU audio request and coexisting receive flag

**CONFIRMED fresh runtime:** after the native audio configuration work, deferred
logical2212 reaches`0818365E` with current/previous receive words`2/2`, rather
than the earlier`0/2`. This is the sole mismatched tuple in the compound batch
guard: count4, period5000, other configuration256, channel/slot arrays and
callbacks/converter still match. CPU184,993,931/device199,308,587 has2216 captured
requests still pending and6621 already-published words. The earlier host-only
diagnostic had no matching fresh RAM and is not used as regression evidence.

The complete independent capture is
`cold-unlocked-bounded-gaps-20261103/audio-start-to-deferred2212-checkpoint`,
diagnostic SHA256
`f17e589e7eea8c9e81fe0109a772658970be18bf2efb0f5a61226044bfcb95ba`.
Its actual`receive-job-host-state.json` SHA256 is
`47376407c3322ee8201a1b2346e03478bedcea5c7004a35d9b25d51de9946442`.
It preserves the original sequence, batch, digest, timing and latest-native-state
metadata rather than reconstructing6621 earlier test words.

**CONFIRMED raw/captured bookkeeping:** native audio enqueue`080D9F48` calls
`080EAA64`, whose CPU instructions OR2 into`BB544` and clear`BB4C0`. It then
appends the callback/data record. The actual pending queue at`45BAC` has native
state0, producer1/consumer0, callback`08184AF9` and packed data`00020040`, matching
the FIR caller's raw arguments2/0040. Matching family source identifies0040
as the encoded sampling selection, not volume. Original C`sub_D9D54`, lines236400–236412, calls
`sub_197E38`; lines436373–436377 corroborate OR2 and the ordinary marker clear.
The separate static OR1000 route is not this captured state. No audio activation,
DSP response, readiness or physical completion is inferred from the queue.

Newer receive programming can also set this same ordinary flag: native
`080EE064` publishes count4,`080EE074` queues the main callback, and
`080EE078..7E` OR2 into`BB544`. C`sub_EDC4C`, lines256842–256849, supports the
nonempty-request condition. Native per-frame code copies current to previous
and clears current; subsequent CPU scheduling can therefore make current2
coexist with previous2. This is MCU bookkeeping, not an extra result word.

The current callback FIFO is producer2518/consumer2515: its in-flight entry
2514 is old deferred`08183655(arg3)`, followed by next main`08183581(arg6)`,
the marker and null delimiter. The copied dispatcher at`400018D0..1906` drains
that next main immediately. Neither receive consumer clears`BB544`; the same
tuple can persist through the following immediate triplets. Captured commands
are2216, while source producer/job issued is2220: four later source jobs are
queued but are not fabricated as captured DSP commands.

The extension admits only exact`2/2/5000/256` under the ordinary nonempty receive
context. It additionally requires the exact first pending audio queue entry,
native state/counts, marker0 and unchanged enqueue/OR2/FIR-caller code. Pending
audio/current-flag provenance may not switch inside a triplet. Other bits,
flag pairs, consumed/changed audio entries, audio-active states and altered
producer code remain diagnostic. All existing request, job, channel/gain,
saved older-pair, FIFO, timing and finite-input guards remain authoritative.
Empty-credit contexts are unchanged. No arbitrary mask, additional job, new
input address, event or completion is introduced.

20 new component/native checks pass with0 skips. The actual native fixture
executes deferred2212's three reads, and separately continues the unmodified
dispatcher into immediate2213..2215 for12 reads total. Native queue producer
advances2211→2212 or2215, consumer remains2211, and the respective native filter
updates execute. All2216 pending request records, the pending audio queue,
flags2/2 and ROM remain unchanged. Word count advances from6621 without reset.
The combined receive-job component union is120 passing checks with0 skips.
The new external evidence variable is`OT208_RECEIVE_JOB_AUDIO_FLAG_CHECKPOINT`;
the explicitly invalid older capture is rejected. This supports the already
approved job input and does not establish physical audio or a Home/key milestone.

The component/profile/Board union passes139 checks without skips in28.70
seconds, including both exact native callback phases and the new three-read
Board regression. Compilation and explicit whitespace checks pass. No live
receive word is added until the checked owner is installed without resetting
its captured prefix.
