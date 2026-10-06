# Guarded native VOX resources and virtual-board parameters

This implementation follow-up uses the external KK188451 image with SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
It extends the earlier [Games resource audit](ot715-game-audio-resources.md)
and [native transport investigation](ot715-vox-boundary.md). Those reports
describe the evidence and limitations before this implementation. Firmware,
resource payloads and runtime captures remain external development inputs.

## Immutable resource plans

**VERIFIED OBSERVATION:** `VoxResources` admits the eighteen original A6 Games assets
and twelve original A3 VOX assets. It requires the complete image hash,
native linked-bank kind/address/next-node, directory counts and offsets,
catalogue IDs and exact resource extents. A6 uses nineteen u16 offsets for
eighteen entries; the final sentinel reaches the next linked node. A3 uses
the separately validated existing sound catalogue and u32 directory.

Plans accept the observed twelve-byte encoded-file descriptor: four-byte
source followed by `01 02 00`, a guarded repeat count, and `FF FF 01 00`.
Games use repeat1. A fresh physical-contact Sounds selection of Cow uses
`26 A3 A3 90 01 02 00 02 FF FF 01 00`; repeat2 is admitted only for A3.
The complete source
is an original `.VOX` header followed by eighteen-byte records. Each record
has command/count `0990`, fourteen encoded bytes and flags `0200`, with
`4200` every twelfth record. The transport plan changes only `0990` to
`093C`; it adds no padding and retains every encoded byte and flag.
The eighteen Games assets contain 678 frames. No planner action opens a
guest file, supplies decoded guest memory, allocates the guest ring, or
acknowledges a stream operation.

**VERIFIED OBSERVATION, INDEPENDENT MEDIA EVIDENCE:** the original Alcatel PC-suite
converter identifies GSM-HR. Paired original VOX/WAV assets establish an
8,000Hz decoded rate and 160 samples per frame. The production decoder's
comparison and packing evidence are recorded separately; these media
properties do not establish the physical DSP clock or factory calibration.

## Exact native170C continuation

**VERIFIED OBSERVATION:** format2 enters the original VOX parser. The native getter's
wrapped saved return is `03C0419B`; the preceding file-metadata call has a
different return (`03C0418F`). The admitted getter requires task19A0,
the original parser stack returns/registers, `.VOX` header, exact native
descriptor, four-byte header-read extent and remaining original body
extent. The source and relevant native instructions must still match the
external image. A SEQ authorization cannot authorize this VOX continuation.

**VERIFIED OBSERVATION, EXHAUSTIVE BRANCH EQUIVALENCE:** original instructions
`03C0419A..03C041A2` extract factory bits4/5 into cache byte `0307EBA5`.
The result is always0..3. Both inspected original option consumers,
`03C05272` and `03C02F64`, test bit3 and therefore choose column10 for
every possible factory byte. An isolated external-firmware test executes
the original extraction and both consumers for all256 byte values.

**STRONG DEDUCTION / EXPLICIT VIRTUAL-BOARD POLICY:** the admitted original VOX caller uses
normalized zero for this equivalent two-bit result. This is not a recovered
physical factory byte or a codec selector. Only the two original one-byte
bit3 consumers may read the normalized cache; unknown readers, wide reads,
changed caller/source/code, or other descriptor formats stop at the strict
boundary. The SEQ policy retains its separate original-header guard.

## Mode12 and the original mutable repeat counter

**VERIFIED OBSERVATION:** native format2 selects mode12 and stream1. During original
body consumption, `03C03E46` reads `R4+0F`; `03C03E4E/50` decrements and
stores it. With the original globals base `R4=0307EBD4`, this is copied
descriptor byte7 at `0307EBE3`. Fresh execution observed initial1 become0
after reading the complete source body. The resource plan retains the
initial descriptor. Only subsequent guarded mode callers may see a smaller
remaining count, with all other eleven descriptor bytes unchanged and
original producer instructions intact. The header caller still requires
the admitted initial count.

**VERIFIED OBSERVATION:** the original repeat2 producer decrements2 to1,
then `03C03E7A..03C03E82` calls the original file seek with body offset4
and origin0. An isolated native execution stops at the seek entry rather
than supplying a seek result. The next original decrement changes1 to0.
The immutable A3 repeat2 plan consequently retains one source body and
repeats its transport records twice. It adds no second header or START,
and preserves the decoder history across the two passes.

**UNRESOLVED PHYSICAL CALIBRATION / EXPLICIT VIRTUAL-BOARD POLICY:** mode12
may consume the existing provisional zero row of resource1700 and zero
mask bit of1702 only in the admitted native VOX continuation after the
guarded option extraction. This extends the existing virtual board's
calibration policy. It does not claim original handset gain/filter values.

The original parameter getters retain `R5=0307EBE4`, their packet-template
base. `03C05294` then restores `R5=0307EB84`; the signed row load at
`03C052C4` and producer at `03C029E2` instead require that globals base
and `R7=0307EB94`. These distinct caller stages cannot exchange bases.
The original signed-row load and producer publish the existing two-word
zero-parameter packet `0243,E100`. Queue-copy and native return observers
retain the original success/full-queue authorization rules. They do not
generate readiness or audio completion.

## The already-inactive100E bit12 branch

**VERIFIED OBSERVATION:** fresh native mode12 configuration subsequently reaches
`03C03808` with `(R4,R5,R6,R7)=(5,1,12,0307EB84)`, mode cache12 and
feature cache `0307EB94=0`. Its wrapped getter saved return remains
`03C03823`, with outer return `03C054DB`, as in the earlier mode11 consumer.
Native `03C03826` shifts one by the actual mode; `03C03828` tests bit12;
`03C0382A` takes the zero-bit return without activating the feature.
Mode-kind byte `03C46637=5` is separately verified against the original image.

**UNRESOLVED PHYSICAL FEATURE MASK / EXPLICIT VIRTUAL-BOARD POLICY:** the existing provisional zero100E word
may supply this bit12 test only for the admitted native VOX source, task19A0,
normalized option, prior native1700/1702 admission, exact wrapper/outer returns,
and already-inactive feature. It does not recover the factory feature word
or disable an active feature. Unknown modes, callers, active cache values,
source/descriptor/code changes and missing VOX provenance still stop before
the word load. Original getter, shift, AND, branch and return execute unchanged.

## Original stream1 clock ownership

**VERIFIED OBSERVATION:** native driver `03CD8D10..03CD8D22` chooses
activation index4 when stream selector1 is set. Original `03CC199C` sets
activation flag `03094FA3`, indexes initialized-data table `030E33A2`, and
passes its original byte5 through the copied wrappers to `03C02482`.
The fresh caller has task1A20, `R5=4`, `R6=03094F9F`, wrapper return
`00016D01`, saved activation return `03CC19ED`, driver return `03CD8D23`,
and native selector/state bytes `03098714=01,01`.

The corresponding original driver release at `03CD8E78` passes index4
through `03CC193C` and `03C024AA`. It clears the activation flag before the
clock release, with wrapper return `00016CEF`, activation return `03CC1955`,
driver return `03CD8E7D`, and selector/state `01,00`. Fresh Killer EOF
executes this same release chain under original timer-service task17E0;
release admits task17E0 or1A20 only with the remaining exact ownership
guards. Physical Back during a recorded preview uses the same release
chain under task16E0; this task additionally requires a current native
cancellation token matching the stream generation and native request ID,
nonzero cancellation count, and matching STOP count. Request remains
restricted to task1A20. An isolated external-
firmware test executes both original call chains, including their critical
sections and reference counters. A duplicate request adds no second hold;
duplicate release causes no underflow.

**UNRESOLVED PHYSICAL1902 CLASS / EXPLICIT VIRTUAL-BOARD POLICY:** the
missing physical client5 mapping is not recovered. The virtual board maps
only this admitted stream1 activation4 caller to its existing class1, the
same active-stream class already used by the bounded SEQ route. It adds no
clock rows, synthetic deadlines, rate conversion or time advancement.
Unknown caller/task/selector/state/source/descriptor/option, alternate
reference-count bank, or changed original activation data/code still stops
before clock counters change.

This changes only synthetic1902 byte5 from inaccessible zero storage to
the guarded class1 mapping. Directory size and resource addresses remain
unchanged. Configuration includes
`factory_vox_clock_policy=ot715-vox-stream1-activation4-client5-class1-v1`;
archives with the preceding byte policy are explicitly incompatible rather
than repaired after loading their native pointers and caches.

## Fresh recorded-preview execution

**VERIFIED OBSERVATION:** a fresh reset with the normal diagnostic policy
reached native Home at tick10976. Original physical contacts selected My
Setup, Sounds, then eleven Down contacts selected index36, `Cow.VOX`,
source `90A3A326`. Its native repeat2 descriptor produced one START and
control, 126 DATA frames and2268 transport bytes, original file EOF, one
STOP, one RELEASE and one successful1919 cleanup. The final endpoint was
idle without a host output error. The single original source body remains
1134 bytes; the two passes decode20160 samples at8000Hz.

The capture has122860 frames at22050Hz: the existing startup67294 plus
55566 Cow frames. Its Cow suffix is byte-identical to an independently
decoded whole126-frame stream presented through the same host conversion;
SHA256 is `fab54aa47eb7ca4667df6465d72c6f0c84f39e7f12f882a6cbc9e50239f94bdd`.
The two decoded passes differ, confirming continuous codec history rather
than resetting the decoder at the native body rewind. Private evidence is
under `artifacts/devices/alcatel-ot715/vox-implementation-20261007/`
`cow-preview-fresh3/`, including source hashes, original file-read events,
packet/PCM capture and `pcm-control.json`. This trial establishes recorded
preview routing and EOF; it does not establish all other Sounds controls.

**VERIFIED OBSERVATION:** a separate fresh Cow trial pressed physical Back
while playback remained active. Original callback `03CD86AA` ran at
tick17849 under task1B20, retaining generation1/request1. After62 DATA
frames and1116 transport bytes, the native clock release ran at17912
under task16E0. The original signed1918 cleanup followed at17913 under
task19A0. The endpoint returned to idle with one cancellation, STOP,
RELEASE and cleanup, without file EOF or a host output error.

A complete checkpoint saved at17850 while the endpoint remained controlled
and its cancellation token was pending. Loading it and continuing to18343
reproduced the uninterrupted CPU, low-memory/RAM/NOR hashes, timers, IRQ,
keypad and final VOX snapshot exactly, and emitted zero future PCM frames.
Private `cow-preview-cancel-fresh4/` evidence includes the original caller
registers/stacks, checkpoint and `cancelled-resume-comparison.json`.

**VERIFIED OBSERVATION:** both recorded-preview trials were repeated from
fresh reset after the Hands-free calibration layout changed to
`native-voice-mode0-handsfree2-v3`. Current evidence is in
`cow-preview-v3-fresh/` and `cow-preview-v3-cancel-fresh/`; the preceding
`fresh3`/`fresh4` archives retain their earlier layout and are incompatible.
The new normal trial again accepted126 DATA frames/2268 bytes, native EOF,
STOP, RELEASE and1919 cleanup. Its55566-frame Cow suffix retains the same
SHA256 above and matches an independent whole-stream decode converted at
the native160-sample DATA boundaries. The new physical Back trial again
cancelled after62 frames/1116 bytes and completed the original1918 cleanup
without EOF. The current-layout pending-cancellation checkpoint restored
from tick17850 to18343 with identical CPU, low memory, RAM, NOR, timers, IRQ,
keypad and final VOX state, zero future PCM frames and no host output errors.
`cow-v3-final-summary.json` records both captures and source-hash checks.

## EOF and queued1918 cleanup

**VERIFIED OBSERVATION:** a broader mixed-contact Killer replay reached a
queued1918 cleanup after all57 frames of `shoot_1.vox` had already reached
EOF and the natural STOP had completed. The existing cancellation observer
correctly retained no cancellation token after EOF. At the original signed
producer `03C029E2`, task19A0 and return `03C0461F` still belonged to the
native1918 handler; the full accepted payload and1026-byte body counters
remained intact. The descriptor's repeat byte was0, the retired driver state
was00, request ID1 and stream selector1 remained, and the native EOF/feeder
flags had been cleared. The observed mode cache was26, event state8 and
incremented request ID2. This cached mode does not authorize factory row26.

The cleanup guard now accepts this exact retired-EOF context alongside its
existing owned-cancellation context. It binds the retained full payload,
original resource/code, body counters, descriptor, native request and retired
driver flags. The original1918 producer increments the ID and copies the
signed parameter into its native queue. EOF remains true and the cancellation
count remains unchanged; no replacement cancellation token or DSP response
is supplied. Other1918 callers, partial payloads without an owned cancellation,
changed requests/resources and altered terminal state remain rejected.

Evidence is under `killer-clock-20261007/realtime-mixed-original/` and the
subsequent `mixed-cleanup-fixed/` replay. The latter passed this boundary and
then exposed a separate clock-activation boundary, so this cleanup evidence
alone is not a claim that the complete mixed-contact scenario passed.

## Focused validation

The external-firmware resource/factory regression group passed **153 tests,
zero skips** after the native repeat and signed-row caller fixes. The resource
suite also rechecked all256 values against both original bit3 consumers.
Tests cover all admitted resource extents, exact framing and command rewrite,
immutable plans, unsupported sources/descriptors, altered code/resource bytes,
shared SEQ parser isolation, native repeat decrement, wrong caller bases and
the original signed parameter producer. Tests execute original instructions
with isolated ordinary caller data; no sound-success routine is replaced.

The expanded inventory/gate/resource/feature group passed **247 tests, zero
skips**. The clock/activation group passed **54 tests, zero skips**, including
the original class1 request/release chain and rejected client5 contexts.
After A3 repeat2 and timer-service release admission, the resource/clock/
activation group passed **96 tests, zero skips** and the VOX factory group
passed **46 tests, zero skips**. These include rejected Games repeat2,
the original A3 body rewind, and rejected timer-service clock requests.
The clock/activation group after preview-cancellation ownership admission
passed **65 tests, zero skips**. It rejects missing or stale cancellation
generations/requests, wrong native request ID, wrong phase/stop count and
attempted clock requests from either release-only task.

These tests establish resource and parameter admission. Fresh end-to-end
Games transport, PCM, native EOF, cancellation and restored in-flight state
are separate validation requirements recorded by the implementation report.

After the queued1918/EOF fix, the external-firmware VOX cleanup, stream and
startup-cleanup selection passed **144 tests, zero skips**. Tests execute the
original7-to8 transition, ID increment and signed queue copy, including full
and wrapping queues; check both cleanup/release orders; preserve the existing
non-EOF owned-cancellation route; and reject unrelated task/event, source,
pointer, descriptor, body-counter, payload and native-state changes.
