# Video camera evidence

This is the preserved investigation record through 29 October 2026.
Use the [Video camera reference](video-camera.md) for supported operation and policy.
Run numbers, test totals, source identities and statements such as
"current", "deferred" or "unaccepted" below describe their recorded
source and scenario. They do not describe later revisions automatically.
Earlier failed or partial runs are retained alongside the replacing
evidence; their checkpoints must keep their captured runtime settings.

## Current status and scope

The current v2 policy completes native Video initialization, deterministic
blank RGB/YUV frames, six original encoded frames over a positive recording
duration, physical Stop into retained review136, real discard confirmation,
ordinary Back to Photo/Video and physical reopen. Trial019 then runs2,000
settled epochs and exactly restores/resaves the complete native archive. Its
inspected final LCD shows native Video/MMS, a black image area and
Record/Options controls. No host camera supplies the result.

This is a saved native route under the captured profile and explicit2000/4
future invocation allowances, not a new uninterrupted cold-reset acceptance.
It deliberately discards the retained test recording. Permanent album3GP save
and playback remain unverified. The immediate Stop-review LCD still carries
the earlier Stop/timer image; the actual review C handler draws the retained
video warning and the later reopened viewfinder is visibly correct.

Trials014/017/018/019 establish the retained-recording route. Separate final-v2
trials015/015b/016 verify ordinary viewfinder exit/reopen and complete archive
replacement independently. Historical009 below remains a frozen-v1,
preview-only result and supplies no recording acceptance.

The still-camera capture and JPEG-review evidence is in
[virtual blank camera](camera.md). The shared NULL-descriptor Home layout rule
has [separate native Home/Menu/Back evidence](shared-image-widget-layout.md).
Neither behavior is substituted for the original Video control transitions.

## Virtual stream policy v2

The current transport policy is
`ot756-virtual-camera-static-rgb565-yuv420-black-jpeg-v2`. The recorded009
acceptance above retains its frozen v1 scope. The v2 protocol checks below
establish the new transport behavior separately from a saved native clip.

Original Video recording requires another sensor frame after Record. Native
03B327DC→03B2CE14 sets its pending-start byte, then the next real preview
callback, 03B2C15E→event7044→03B2C8D0, calls03B2C6B6. That routine changes
command20 to output2 and returns without command22. Original03B2C732 restores
output0 after recording, also without22. A single already-consumed preview
cannot complete these original asynchronous transitions.

The virtual sensor therefore reuses one blank frame at a declared3280 raw-tick
interval, about100ms of the existing32768-tick virtual counter. This is virtual
policy, not measured sensor timing. The last real bufferFFFF acknowledgment
and0505 notification arm the deadline only after every frame byte is consumed.
When that deadline is due and the complete link is idle, the model prepares one
new frame and queues its metadata for a later positive device epoch. An
unconsumed frame or unfinished metadata/IRQ prevents another frame. Stop,
configuration, close and reset clear or replace the deadline. The same command22
stream contract applies to Photo and Video; no application, caller or resolution
whitelist distinguishes them.

Output0 remains RGB565 zero. Native output2 recording uses128×96 planar4:2:0:
12,288 zero Y bytes followed by6,144 neutral128 chroma bytes,18,432 bytes total.
The original03B321DE converter derives its three planes at offsets0, width×height
and5×width×height/4. Neutral chroma makes plane ordering immaterial for this
blank image. Stream reads return constant scalar words; no frame raster is
allocated. The only stored image data remains the bounded immutable black-JPEG
catalog used for still capture.

Event23 words are `[size_high16, size_low16, format, extra]`; output2 therefore
publishes `[0, 9216, 2, 0]`. The original03B27484 parser computes the byte count
and records the format. An active output-format switch creates one replacement
frame after the real command20 reply; the complete reply/event batch is reserved
before changing camera state. Metadata response, stream extent, sequence,
FFFF acknowledgment and0505 notification retain their native ordering. The
model never writes guest pixels or LCD memory. Existing LCD projection caching
reuses unchanged pixels when original firmware repeats a blank display write.

Archives carry a single nullable `next_frame_ticks` scalar. Current v2 archives
require its exact field and clock/ownership grammar. A declared v1 archive
cannot contain a new deadline, YUV configuration, YUV event or retained YUV
command history. Loading an intact v1 fully consumed preview explicitly adopts
a future deadline at saved ticks+3280; other old camera phases adopt no deadline.
The saved CPU, clocks, old camera fields and memory remain unchanged. Historical
configuration identities are retained; an old label cannot conceal new work.

The firmware-free and controlled original-driver checks pass49 tests, with no
skips. Two additional original-driver cadence cases pass for128×96 and128×128:
the deadline queues metadata without immediate publication, repeated observation
does not duplicate it, real later CPU/epoch work admits it, and command27 stops
recurrence. Tests also consume real RGB→YUV→RGB streams without command22,
verify neutral chroma under halfword/word reads, and reject an overfull combined
reply/event batch before camera effects. These are scoped transport checks;
native recording/capture acceptance is documented separately when completed.

The binary span audit is preserved as
`video-record-stream-static-audit-20261029.json`, SHA-256
`b964f3e815efc95f6610ad04c35348055f7d27ab95048e1fdcd9226c5c6475f4`.
Focused JUnit results are `video-camera-v2-cadence-wire.xml` and
`video-camera-v2-epoch.xml` under the investigation directory below. Full
regression remains deferred and native MIDI investigation remains cancelled.

Archive checks separately pass81 camera-video/JPEG/image-layout cases and20
existing Camera state cases, with no failures or skips. The results are
`artifacts/shared/ot756-port/camera-video-state-focused-20261029-003.xml`
and `camera-video-legacy-state-20261029-004.xml`. The final idle-IRQ predicate
also passes the two cadence cases again in `video-camera-v2-final-epoch.xml`.
These selections contain152 distinct tests in total. Read-only native
admission036 verifies that the healthy007 preview's CPU/banks/CP15, adapter,
memory and all51 blob byte strings remain unchanged; the complete graph differs
only by the explicit new future deadline560412 at saved ticks557132. Its report
is `video-native-v2-admission-036/report.json`, SHA-256
`5e16a2fb78b7703f8a3e3a27e85217c00f75d06058394711eea79365c74514fa`.

## Native recording stream010

The clean source is the previously accepted native Menu archive
`clock-validation-20261027/accepted-home-lifecycle-q2000-ticks4-005/menu.ppst`,
SHA-256 `2f2b820ec36ba35a93d36c6e3d58d9656b4aae1eef424ac8ede2e05f9145f769`.
Its native shared-image descriptor/global/owned byte are all zero. The matching
`q16000-default-profile.json` has SHA-256
`383824eab5ada940285d1b24ab5e44ce9eda1355cc4fe1f542e4584640f4c866`;
the captured profile remains16000/32 and future invocation allowances are
explicitly2000/4, as in the accepted Menu continuation. This is not a clock
conversion or cold-reset result.

Trial007 physically navigates Menu→Photo/Video→Video and consumes the initial
RGB preview. Native left-soft Record executes03DE035E→03DDFCCC, then the
original asynchronous completion publishes132/root37. Native03E3C134/
03B33DA2 acquires descriptor03160B78 and03E3C1DA/03E3C1EE succeed. At the
later preserved boundary, the original pending-start byte is1 while the v1
single RGB preview is already consumed. This independently confirms the
next-frame requirement. A host NOR durable-rename `WinError5` stops007 at
Q47401/T582500. Its exact terminal CPU/RAM/report are retained and never
resumed. No ownership byte or original return value is forced to succeed.

Trial010 starts instead from007's earlier healthy post-Record-contact archive,
Q42083/T561228, SHA-256
`7e4fa86b4e31a07d8fe8735590f501936e2408d4f3006d9d10a5e5aee4a4feb7`.
Normal v1 admission preserves CPU/adapter and explicitly arms a future v2
deadline. A private external temporary NOR backing isolates subsequent commits.
Native recurring RGB callbacks progress to the real pending-start consumer;
03B2C6B6 executes atQ46217, original command20/output2 atQ46218 and the
original converter initialization atQ46219. The later event/response and36
native chunks fully consume18,432 YUV bytes byQ46234/T577832, without a Trap.
This is a genuine recording sensor-stream result; encoded clip creation,
Stop, saved review and reopen require their own later original transitions.

Trial010 status is `NATIVE_YUV_RECORD_FRAME_CONSUMED`; report SHA-256 is
`edff81572cb0bdbe60704f46469afa0613c226761e02fcf0fbbc38c02c9702db`.
Its healthy `01-native-YUV-Record-frame-consumed.ppst` has SHA-256
`94008db2a036d4b4f105342b402f5754a7127378896b9a872e56eda3dbda8967`.
This producer predates only the final conservative idle-IRQ exclusion; its
healthy result is handed to a final-producer continuation for subsequent
encoding and Stop work. The current source never schedules a new preview while
the old source10 IRQ remains asserted.

## Original encoder and Stop shadow boundary011–013

Trial011 normally loads the healthy010 YUV boundary using the final idle-IRQ
producer. The original03B2C7E8 conversion/dispatch returns0 atQ46377. Original
03B320F6 then returns1 atQ46782/T580024, matching the actual caller's
SP212644 and native TCB8444. Its success state03160A6C is3 and its original
output-length cell03160A70 is325. Read-only archive extraction retains the325
bytes from0318B028, SHA-256
`4aa0cdb246e3ca0e59fcf4606c0ee5f1c9572989a3844e0df7d53e346230da4a`.
No new host video encoder or firmware return substitution produces these bytes.
The healthy encoder-completed archive atQ46883/T580428 has SHA-256
`955493dae9d97f9962ee7693a212c4d2e7cf669a27c1e20fbe83402039996e03`.
The [independent H.263 bitstream audit](video-encoder-frame.md) verifies the
complete first encoded frame separately from clip/container creation.

Physical Stop is left-soft, whose control132 events21/22 hexadecimal dispatch
to original03DE0A34→03E3C1FA. C has a different discard-style path. Trial012
executes the actual Stop call and RGB restoration, but its strict old shadow
guard traps atQ47883/T584428, PC03B26FD2. Original03B2C732 has already switched
command20 back to RGB; the only outstanding work is its fresh owned event23
`[0,12288,0,0]`. There is no active read, ACK, reply, event response or asserted
IRQ. The original fixed-zero shadow setter03B26FB2 is independent of that
metadata packet and does not require the sensor stream to be idle.

The compatibility rule now admits that single owned queued-preview case for
the original zero store, preserving the complete pending packet, frame, clock
and IRQ state. Nonzero values, other modes, active reads/ACKs and an additional
completion remain rejected. Reads of3F03 still return the original virtual
buffer extent256; the write introduces no stored register or archive field.
Original-instruction checks cover both initial preview and YUV→RGB restoration;
before/after archives preserve the pending frame under current and both prior
external-link identities. Trial013 restarts from healthy011, never from012's
failed CPU, and passes the real Stop contact and shadow boundary with the new
RGB frame completely consumed atQ47907/T584524. Later native review and exit
remain separate transitions.

The guard and complete earlier identity checks pass56 tests; three additional
pending-preview archive cases pass,59 distinct cases total, with no skips.
JUnit evidence is `video-camera-pending-shadow.xml` and
`video-camera-pending-shadow-state.xml`. This expands a pure zero-store
admission rule and preserves the current identity/schema.

The short013 Stop ultimately returns native Video131, rather than retained-clip
review. Descriptor03160B78+72 remains0 both before and after Stop, despite the
separate325-byte encoder result. The physical Stop occurs less than one virtual
second after encoder success; this result does not establish a retained clip.
Once native131 is established, the host observation is cancelled rather than
spending its remaining133/136-only budget. Its exact last heartbeat,
Q50500/T594896, healthy Stop archive and cancellation reason remain in
`video-native-013-20261029/cancelled-observation.json`; no guest Trap occurs or
failed CPU is resumed. A longer recording starts independently from healthy011,
and the ordinary Back/reopen continuation starts from the healthy013 Stop
archive.

## Positive-duration recording and retained review014/017

Trial014 continues the healthy011 encoder-returned archive on the final
8e3e3ce producer for32,800 more raw counter ticks, about one virtual counter
second, using explicit2000/4 invocation allowances. Native Video132 remains
active without a Trap throughQ55083/T613228. Five more original03B320F6 calls
return1 with matching native task/SP; their actual caller length cells contain
13,1911,1913,1911 and1911 bytes. The native frame index now contains six
encoded frames, including the earlier325-byte first frame.

Descriptor+72 is the accumulated native frame timestamp delta, rather than a
byte count. Original03B3297E stores encoded length separately in each frame row;
03B32986 computes the timestamp delta,03B32990 adds it to descriptor+72 and
03B329B4 increments frame count. The first frame has delta0 by construction.
The accumulator progresses202→403→605→807→1009 during014. Existing frozen
observer fields named `retained_bytes` are preserved with this corrected
interpretation; they do not measure encoded byte length. See the independent
[frame timing audit](video-encoder-frame.md) for the original instructions.

Trial017 starts from that healthy positive-duration recording. Physical
left-soft Stop invokes original03DE0A34→03E3C1FA atQ55600; the service returns0
atQ55601. Original03DE093C now follows its retained-output branch. The driver
restores RGB through03B2C732, then performs original preview stop and camera
close atQ56205/Q56206. Original03DDFE38 publishes retained Video review136;
the healthy archive atQ56423/T618588 has frame count6 and timestamp total1211.
The camera is closed in processor mode2, with no frame or cadence deadline.

This verifies original initialization, blank RGB/YUV sensor transfers, native
encoding, a positive recording duration, real Stop and retained review. It does
not save a permanent album3GP file or invoke playback. The immediate136 LCD
capture still retains the earlier Stop/timer image while native review drawing
progresses; the actual new review's C handler subsequently draws the original
warning that the retained video will be lost. Native dialog confirmation,
normal Back and reopen are checked as a following continuation.

| Preserved evidence | SHA-256 |
| --- | --- |
| `video-native-014-20261029/report.json` | `9de1616c3edb4fcac207d9611764034d1b7f9699c575ef835f3ce83856c25217` |
| `video-native-014-20261029/01-native-recording-after-one-virtual-second.ppst` | `0707d9bb637458d3ffee039c3f6598332a90144a5664e0c813b6ecb9b5f3c2a7` |
| `video-native-017-20261029/report.json` | `69386017323ffd5d403952ee5c23604ceb51089ccaa071f609c32746e084c137` |
| `video-native-017-20261029/02-native-recorded-clip-review.ppst` | `8c60b206ec0f25cd90c68d16baca82be5205bcef417da418ec770acc955fedf1` |

## Retained recording discard, exit and reopen018/019

Trial018 normally loads017's healthy retained review. Physical C executes the
actual03DE1556 handler atQ56940 and displays the original loss confirmation,
control556/root183, atQ57447/T622684. Its inspected Russian warning explicitly
states that the video will be lost. An observer registration mistake later
rejects missing callback rows after the guest has already restored131; this is
a host-only assertion with no guest Trap. Its exact terminal evidence is
preserved and is never resumed.

Corrected019 starts from the intact018 confirmation archive, SHA-256
`043a892b00241e955a7d92152719d034db7fd0d66f49b7b1d07f9398ace4a867`.
It repeats only the physical Select confirmation and following lifecycle.
The registered original03DE14F0 entry and03DE14F6 post-load observation both
read result9 atQ58245. Original03E3C182 and03E3C140 return0, clear the native
descriptor/global/owned byte and call03DDFD6A. Original03B2CB70 returns0.
The real Video131/root37 viewfinder completely consumes its new24,576-byte
RGB preview atQ59109/T629332.

One ordinary C contact then executes03B2CB34, native lower close and the actual
root37 destructor; each observed return is0. Photo/Video266/root82 is active
atQ60133/T633428 with Video/node23 selected and the shared image engine
unowned. Physical Select starts native loading4095/root37 atQ61157/T637524.
Original initialization and a fresh full24,576-byte preview finish as native
Video131 atQ63633/T647428. No Home, callback return, readiness byte, ownership
flag or pixel is supplied by the observer.

Another2,000 epochs,8,000 raw ticks, settle atQ65633/T655428 without a Trap.
The actual final viewfinder remains131/root37, its RGB frame is fully consumed,
the next bounded preview deadline is657328, and the shared image engine is
unowned. Camera counters are opens3/closes2/previews24/retries9/generation33.
The camera's `captures` counter is JPEG-command25 only; native Video encoding
was proved by the retained six-frame index before its deliberate discard.
All three019 contacts have actual native press0x1680/release0x1684 receipts.

Normal replacement and resave execute no guest work. Complete CPU/banks/CP15,
adapter, identity, graph, memory, blob metadata and all52 raw blob byte strings
match. A separate ZIP-only audit checks the whole manifest except its creation
timestamp, unchanged low vectors, all327 frozen runtime files and unchanged
firmware/source/profile/runner inputs. The inspected final PNG has SHA-256
`480c1f29c6a80ea08b15577b18737131ada6081949a32bb83e42cb67489d55b9`.
The report status is `PASS_NATIVE_VIDEO_RECORD_REVIEW_DISCARD_EXIT_REOPEN`.

| Preserved evidence | SHA-256 |
| --- | --- |
| `video-native-019-20261029/report.json` | `9d98e671207012072e3c3c478d3ae07292349414d8558bf573b2dc4e04aa60c6` |
| `video-native-019-20261029/09-native-Video-settled-after-record-discard-exit-reopen.ppst` | `de3713684c457bb1d2ca8c720a1184ed1355e2e149b84a85a0e2fd94f7c7e27b` |
| `video-native-019-20261029/10-zero-guest-replacement-resave.ppst` | `ea49d591d3f469b2e83111fdc2e0d66a077988a1682f9be07cd284aee5f4f7d2` |
| `video-native-019-20261029/final-input-and-runtime-audit.json` | `0c32b61fab21f5439be023f208a2a67d1e017b73918c1373556d4e014a891ac3` |

## Independent final-policy viewfinder lifecycle015/016

The separate015 route starts from the healthy short-Stop013 archive. Native
Video131 is established atQ48013, with descriptor/global/owned/busy all clear.
Physical C returns to actual Photo/Video266/root82 atQ49037/T589044. Physical
Select reaches the expected loading4095/root37 atQ50061/T593140. The first
observer mistakenly rejects that intermediate loading control, without a guest
Trap;015b continues the intact post-Select archive with no additional contact.
Native camera open returns0 atQ52839 and Video131 fully consumes a new24,576-byte
RGB preview atQ53190. Another2,000 epochs settle atQ55190/T613656, visibly
showing the black native Video viewfinder with no active read/ACK/contact,
busy engine, orphaned ownership or vector change.

Trial016 restores/resaves that settled state with zero CPU runs. All51 raw
blobs and the complete manifest except its creation timestamp match exactly.
Inputs and frozen runtime are unchanged. The combined summary is
`video-native-lifecycle-015-016-summary.json`, SHA-256
`cc007a81ebbf4e913853415e81814e5dc0c410f8b707021dcde3c4e95d96977c`.
Its final archive is `video-native-015b-20261029/06-native-Video-reopened-settled.ppst`,
SHA-256 `946dac47c5dde67fc6b337e07afcb5c70b6589db38e31012b819cc2b62af95ec`.
This independently checks final-policy ordinary Back/reopen; retained-recording
acceptance belongs to the014/017/018/019 chain above.

## Native preview exit and reopen009

The external OT-756 image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The exact healthy source is
`video-native-003-20261029/03-video-recording-or-pending.ppst`, SHA-256
`56019db3be33614fa9991d059ab1c1208b08f9f44f8417b0b6a77eb66dee410a`.
Its historical filename does not establish a recording: the native source is
Video131/root37 with its RGB565 preview already consumed. The earlier JPEG
activity and capture counter belong to the preceding Camera investigation.

Trial009 copies that source's frozen runtime and retains the matching
`virtual-camera-menu-restored023-native-012-source-profile.json`. Each future
run opportunity explicitly uses2,000 instructions and4 counter ticks; no
profile, CPU, RAM, native return value or ownership flag is edited. The frozen
camera policy is `ot756-virtual-camera-static-rgb565-black-jpeg-v1`, with no
recurring preview or host camera. Its manifest SHA-256 is
`fff6d61fcc957a03b2e8450f26ffbca0a0cd2ea0db02b80765b750d3cafe21ff`.

The physical contact route is:

1. Start at Q111128/T444512 with actual Video131/root37. The preview is
   128×96 RGB565 black; all24,576 bytes have been read and acknowledged.
2. Press and release C, keypad API `back`, logical contact0x10. Original
   03DE0344→03DDF50C→03B2CB34 executes at Q111645, followed by lower close
   03B268B8 at Q111647 and original03DF4BD8 at Q111655. The actual parent is
   Photo/Video266/root82 at Q112152/T448608, retaining Video/node23.
3. Physically press and release Select, logical contact0x12. The native Video
   loading control4095/root37 is present at Q113176/T452704. Fresh native
   initialization publishes Video131/root37 and completely consumes another
   24,576-byte blank preview by Q115445/T461780.
4. Run2,000 further ordinary epochs with no contact. Video131/root37 remains
   active at Q117445/T469780 with the new preview fully consumed, no unfinished
   stream read or ACK, and the original low vectors unchanged.

Both physical contacts have original press0x1680 and release0x1684 receipts.
No guest Trap occurs. Camera opens6→8, closes2→3, previews3→4 and frame
generation4→5 record the actual reset/open/close progression. The capture
counter remains1; JPEG calls141, input bytes738 and live sessions0 remain
unchanged throughout. Those inherited values are not a Video capture result.

The source and settled LCD PNG hashes are equal, which is compatible with
reopening the same deterministic black viewfinder. The final image was
inspected separately; no host overlay supplies the native interface or blank
region. This proves neither a changing sensor image nor a recorded clip.

## Exact archive replacement and observer limits

After settling, trial009 saves the healthy native state, loads a replacement
machine, and resaves it without any guest call or contact. Full CPU state,
CPU adapter, identity, graph, memory descriptors, quanta and ticks compare
equal. A separate read-only ZIP audit verifies every one of the52 archive
blobs, including the six memory blobs and the remaining graph/data entries.
All326 files listed by the frozen runtime manifest retain their original
hashes. The firmware, source, profile and observer inputs remain unchanged.

The preceding008 attempt rejects a host-only key-name error before any
contact or guest execution: the keypad API names the C contact `back`, not
`c`. Its original report and healthy source capture are retained. Corrected009
starts again from the same intact003 source; it never resumes a failed CPU.
Its nine passive native entry records stay below the256-record bound. No
native recording initializer is invoked by009's C/parent-Select route.

The new preview transition uses original guest initialization, bus metadata,
stream consumption, UI operations and teardown. Full regression remains
deferred. Native MIDI investigation remains cancelled.

## Preserved evidence

These ignored outputs live under
`artifacts/devices/alcatel-ot756/camera-draft-20261026/`. Firmware, runtime
archives, reference inputs, generated captures and build output remain outside
commits.

| Relative evidence path | SHA-256 |
| --- | --- |
| `video-native-009-20261029/report.json` | `2587d84aa5820a4a6cd88446787215fdf41a5d8347d0e937a095ff7a716784f1` |
| `video-native-009-20261029/02-native-photo-video-parent.ppst` | `0ca3d53d37f3a1b32507de2a826f361536981634f8ca58aa9d0121cb206ff4b4` |
| `video-native-009-20261029/05-native-video-settled.ppst` | `27b009e1034b37d9fd2e982ccb791f32c9c154d637f00d123508dfaa94fbc14b` |
| `video-native-009-20261029/05-native-video-settled.png` | `480c1f29c6a80ea08b15577b18737131ada6081949a32bb83e42cb67489d55b9` |
| `video-native-009-20261029/06-replacement-resaved.ppst` | `2e49cf39c28bc5c7bff003e1024cf2f60cdd5ca3fbcdf02e08e5bacacc2e9daa` |
| `video-native-009-20261029/archive-replacement-audit.json` | `f0e7141ce508dc3e1b4dfd97e7ad1974c4b51a5637db4c54ad40533c8a08e4ba` |
