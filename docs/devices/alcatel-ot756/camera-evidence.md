# Photo camera evidence

This is the preserved investigation record through 29 October 2026.
Use the [Photo camera reference](camera.md) for supported operation and policy.
Run numbers, test totals, source identities and statements such as
"current", "deferred" or "unaccepted" below describe their recorded
source and scenario. They do not describe later revisions automatically.
Earlier failed or partial runs are retained alongside the replacing
evidence; their checkpoints must keep their captured runtime settings.

**Current v2 Photo lifecycle accepted:** the clean-Menu038/039 chain initializes
Camera, displays a native black viewfinder, captures an exact246-byte black
JPEG through original file-save return0, and completes visible native JPEG
review and cleanup. Ordinary physical controls discard that isolated test shot,
exit to the real Photo/Video parent and reopen Camera. The fresh reopened
viewfinder is visibly black after2,000 ordinary settled epochs; exact zero-work
replacement preserves all52 archive blobs, CPU, graph and clocks. No host camera
or host image overlay is used. This proves temporary capture/review; saving a
picture into an album is not part of the accepted route.

Open Photo/Video → Camera with Select, then use Select for the shutter. Wait for
the native captured-image review. Press C and wait for the actual loss question
before pressing Select to confirm discarding the test shot. Wait for the
viewfinder, then C returns to Photo/Video and Select reopens Camera. Native UI
transitions can take many host seconds; queued contacts can cancel a question
that has not finished appearing. The exact extra C/cancel/reopen contacts in039
are preserved below rather than presented as a required fixed key count.

[Video camera evidence](video-camera.md) separately records its preview,
native recording and retained-review lifecycle scopes. The
[shared NULL-image layout policy](shared-image-widget-layout.md) prevents the
reproduced Deny-to-Home low-vector corruption and passes bounded native
Home/Menu/Back controls; absent wallpaper and the native stop/ownership timeout
retain their documented limits.

The dated v1 chain below remains historical evidence. It completed native
capture, JPEG review and normal Back/reopen, but its one-shot preview left the
reopened LCD showing the earlier Photo/Video list. That stale-composition result
does not describe the inspected fresh and reopened v2 Camera checkpoints.

The current camera is an explicit virtual policy,
`ot756-virtual-camera-static-rgb565-yuv420-black-jpeg-v2`. It has no host-camera
input. V2 adds a preview cadence with backpressure and the native128×96
planar4:2:0 recording input described below. Dated native claims use v1 unless
a v2 source is explicitly named; the v1 saved-state chain is preserved.
The native still-camera application keeps its original initialization, image
consumer, filesystem calls, display operations and exit behavior. The processor
service supplies deterministic blank data through its original indexed bus.
Physical sensor identity, electrical operation, chip timing and image quality
remain unknown. This is separate from the camera-themed boot animation.

## Storage and output

The supported still-preview request has output kind0. Virtual RGB565 value0
represents black. Each original stream read obtains zero; there is no allocated
preview raster or conversion loop. Original firmware consumes the bytes into
its own framebuffer. Trial014 verifies that black data in saved native RAM;
the visible composition result retains the earlier Photo/Video list.

Native Video output kind2 is limited to128×96 planar4:2:0:12,288 luma bytes
equal0 followed by two3,072-byte neutral chroma planes equal128. The processor
supplies zero luma and repeating80 chroma bytes as scalar reads; it allocates
no YUV raster. This
18,432-byte input is consumed by the original Video encoder and display
converter. RGB565 still-preview data and the immutable JPEG catalog retain
their existing formats and values. [Video evidence](video-camera.md)
distinguishes preview, recording-input and saved-output acceptance.

The original resolution tables at raw `B84BDC`/`B84BA9` join native selectors to
128x96,128x72,128x160,128x128,64x64 and32x32. The largest native preview is
40,960bytes. The native descriptor still advertises two256-word processor
windows. This virtual camera reuses the first window and leaves the second
unavailable; its only mutable frame storage is bounded scalar progress.

Capture returns a valid baseline4:2:0 JPEG with Y0/Cb128/Cr128. The small encoder
runs once when the module is loaded, generating six immutable JPEGs totaling
1,278bytes. Individual encoded frames are156–270bytes, including an optional
trailing byte to satisfy the original halfword transport. Reopening and taking
another picture reuse those same byte objects. No firmware or reference image
is embedded. Independent JPEG decoding verifies the dimensions and that every
decoded RGB component is exactly zero.

The original capture consumer writes media type15, which the firmware identifies
as `.JPG`, under its `/TMP/CAM/IMAGE…` route. The virtual service does not write
that file or claim it was saved; actual native file return evidence is required
for application acceptance.

## Native protocol

The supported external raw16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Addresses below are original runtime addresses. Supplied decompiler text was
used for navigation only; instruction decoding confirms the bus operations.

| Native site | Role |
| --- | --- |
| `03B267B8` | Open mode1 through its native cached-mode check or command62 |
| `03B26978` | Setup command20 with four arguments |
| `03B26B38`, related wrappers | Variable-length command21 sensor configuration |
| `03B26E42` | Start preview with command22 |
| `03B2721E` | Capture: configuration21 then command25 |
| `03B26F2E` | Stop preview with command27 |
| `03B268B8` | Close with command29, then existing command62/mode2 |
| `03B27484` | Preview metadata event23, four payload words, one response word |
| `03B27524` | Capture metadata event26, three payload words, zero response words |
| `03B2728E` | Sequence poll, bounded stream reads,FFFF acknowledgment and0505 notification |
| `03BBAB68` | Original ARM eight-word stream load |

Command20 retains the guest's resolution, flags and output selection. Output
kind0 uses RGB565 at the six catalog dimensions; kind2 admits only128×96
planar4:2:0. Switching an active preview between these kinds creates a new frame
without requiring command22, matching native03B2C6B6/03B2C732. A command20
causal batch still publishes its real reply before its later metadata event.
Command24 stores no image work; its
native bounded settings retain the same blank output. Command28 is a declared
virtual sensor-register read returning status0/value0. The original consumer
checks status0 and copies the byte without an identity comparison; native
initialization usage of this query has not been observed.
The original BBA55E reply-length helper uses its generic30-word length for28;
the remaining28 words therefore also contain virtual zero. This is a bounded
60-byte reply, not a fabricated physical sensor identity.

Replies remain separate from metadata events. A preview or capture event cannot
publish until the original request retires, its reply is consumed and a positive
later existing board epoch occurs. Existing IRQ10 ownership and acknowledgment
remain with `ExternalLink`. The native dispatcher and callback consume the event.
Preview's original response payload0 releases the frame; capture's zero-word
response releases its JPEG.
Preview response1 is the original consumer's rejection/inhibit path. Its two
originalFFFF stores cancel both advertised windows. Only after both stores
retire can one replacement initial-frame event publish at a positive later
epoch. Event23 carries size-high16, size-low16, type and extra, rather than a
status followed by size: native03B27484 combines the first two words and
multiplies by2. RGB565 uses `[0, bytes/2, 0, 0]`; planar4:2:0 uses
`[0, 9216, 2, 0]`.

Data availability is a processor-local sequence, not an IRQ or guest flag. The
reader must consume every word in the current bounded window beforeFFFF can
acknowledge it. The subsequent original0505 notification makes the next sequence
available. Partial reads, overreads, skipped bytes, early acknowledgments and
orphan notifications reject. Reads and polls create no time. No host callback,
task wake, CPU return, guest RAM or LCD write implements completion.

V2 arms the next preview only after the accepted frame is fully consumed and
its final original0505 ACK retires. The saved scalar deadline is3,280 further
ticks of the declared32,768-tick counter, approximately100ms. When due, a new
frame can queue only with idle command/reply/event/transfer state and no
asserted link IRQ; publication still requires a positive later epoch and real
guest work. Each full read/ACK therefore applies backpressure. Capture,
stop27, close29 and processor-mode changes clear the old preview/deadline.
There is no per-frame raster allocation, host image conversion, callback or forced
LCD update. Original firmware owns composition, LCD operations and controls.
The cadence is virtual policy, not measured sensor timing.

The earlier v1 policy stopped after an accepted frame. The original Video
start request03B2CE14 only records pending work;03B2C8D0 needs a later genuine
preview completion before issuing the kind2 command20. Continued frames are
therefore required for native recording start and stop transitions. The
historical v1 lifecycle evidence below does not establish those v2 transitions.

The supported capture route does not stop preview first: `03B2CC86` requires
native preview state1 and queues7045; `03B2C0A8` calls `03B2721E`, which issues
configuration21 and capture25. The stop27 wrapper is absent from that path.
The original spans `03B2C0A8/66` and `03B2721E/54` have SHA-256
`9a2f19632046b0a3fb496fb662f0b2a82c5aeb7afca7a6b3ca92b45ea337ffa1`
and `d6bc6b2f632edac009f2694555feb9e7cab168f35f75edfaa84cecebeeeeb361`.

## State and validation

The camera is a dedicated processor-owned state object. Configuration, generation,
frame kind/size/offset, native read extent, sequence, acknowledgment, response
payload and optional next-preview deadline are serialized. Immutable JPEGs are reconstructed from the module policy
and are not archive payload blobs. Current archives require an explicit unique
camera attachment with exact primitive fields and bounded progress. A saved
frame must retain its actual metadata owner or completed native response.

V2 retains every preceding complete configuration identity. Genuine v1 camera
fields, CPU, clocks and memory blobs remain unchanged on adoption; a consumed
preview with its final ACK complete gains only a future next-frame deadline.
Unconsumed, pending-ACK or dormant v1 work gains no deadline. A v1 identity
cannot claim new type2 input or v2 cadence state. The101 focused state checks
pass without failures or skips, covering81 current/compatibility cases and20
retained camera-state cases. These are focused checks, not a full regression.
Their reports are
`artifacts/shared/ot756-port/camera-video-state-focused-20261029-003.xml` and
`artifacts/shared/ot756-port/camera-video-legacy-state-20261029-004.xml`.

The original v1 introduction retained every earlier complete identity. Its preceding current core was
appended as one final compatibility identity. It could adopt only the wholly
dormant constructor camera; it cannot hide active work in an older identity or
silently retime device clocks. The shared historical fixture projection removes
only that proven unused attachment before applying earlier sound projections.

Historical v1 production evidence under ignored `camera-draft-20261026/`:

- `production-focused-001.xml`:51PASS/0FAIL/0SKIP,60.13s. This contains29
  firmware-free policy checks,10 original native transport cases and12 archive
  cases. Independent JPEG decoding verifies every black frame. Native cases
  include sensor28's actual30-word reply, capture/close/reopen, preview stop and
  rejection/cancel/retry. The archive cases preserve six real wire boundaries,
  dormant preceding-core adoption and strict ownership/cursor rejection.
- Historical isolated `migration-first.xml`:82PASS/0FAIL/0SKIP,284.92s, covering
  sound state, external-link state and general NOR-tail state. This predates the
  final rejection-path extension; it is not a final-tree full-suite result.

Earlier failed attempts remain intact. `native-state-first.xml` preserves the
missing isolated device-definition-directory failure; copying the unchanged
definitions repaired setup. `native-final.xml` preserves an incomplete fixture
that skipped the original preview-sequence reset; the repaired fixture executes
the original metadata prefix through03B274D0. `native-final-r2.xml` preserves
the sensor28 response-extent failure; the model correction supplies the30 words
actually consumed by original BBA55E/B26580, rather than assuming only the two
used status/value words are transferred.

`production-migration-002.xml` passes96 cases in226.32s:14 camera archive
boundaries/rejections and82 retained sound, external-link and general NOR-tail
state cases. Its twelve previously selected camera archive cases overlap the
51-case run. The independent archive review then added a pre-camera provenance
fence: an old identity cannot omit the camera while retaining new commands,
replies, events, pending work, response ownership, historical receipts or camera
read selectors. The affected `production-provenance-003.xml` passes7 cases
(six new negative archives plus retained dormant adoption),15.84s, with13
unselected cases. Each negative proves rejection before saved-memory preparation.

The file-save observer ABI is also binary-confirmed. At03D62AFC/AFE the native
capture consumer loads its saved length intoR1 and JPEG allocation intoR0;
03D62AF8/FA supply media15 and photo ordinal, then03D62B00 calls03E1BFB6.
That wrapper preservesR0/R1 inR6/R7 and forwards them to03E1BEF4. Original spans
03D62A98/8C and03E1BFB6/34 have SHA-256
`33f233d43f5fbc166a507631df59b669ce7540364be2c7dfdacbda5528237385`
and `0bda1b1579207152f8ee9b6179189741bb0aa822ecd6db318d426a695408fdd1`.

These controlled checks exercise original request, reply, event, Thumb/ARM read,
FFFF ACK and0505 instructions under declared post-upload prerequisites. They do
not establish the full native camera application, successful file save, fresh
boot or full-regression acceptance. A prepared physical-key runner records the
native open/preview/capture/file-save/exit sites and actual successful file
returns, with checkpoints and independent clock/work/host-time measurements.
The configurable Personal/Camera key is not assumed to be a camera shortcut.

The 2026-10-27 static route review distinguishes the root subtype at header
byte2 from the control kind in the first halfword. This corrects earlier ignored
preparation notes; those files and their hashes remain preserved as superseded,
and they never established application acceptance. `DF44D6` assigns the root
subtype, while `DF4494` publishes the control kind. For example, the ordinary
menu is root81/control264, and its Photo/Video list is root82/control266. A
transient control4095 with subtype81 can therefore be the ordinary menu awaiting
publication. It is not evidence of a different application.

The proved still-camera candidate is physical Select from Home, Left from the
known Directory selection to Photo/Video, Select to open its list, then **another
Select on node22/action22**. That action requests root36, whose original
initializer is `D61600`. It calls `D61218` and the native open path, then
`D6115C` requests control121 with `DF4B8E(0x85,121)`. The retained partial physical
trial stopped at root82/control266 with node22 selected; its earlier
`camera-open` tag did not mean that the camera application had opened.

The supplied NOR and two later checkpoints contain short/long Personal values
`6032=3` and `6033=0`. Their bounded kind14 journal decoding is preserved, but
the earlier interpretation of long action0 as Camera confused root121 with
Camera control121. Action0 requests root121, which initializes at `D66A20` and
publishes control376; short action3 requests root35. Neither is treated as the
proved root36 still-camera route. The long-Personal runner is explicitly marked
superseded and must not be used for camera acceptance.

The replacement preparation requires original initialization/open/preview,
consumed preview bytes, actual control121 publication on root36, native JPEG
save success, and the original capture callback's busy-clear store and return.
Physical C is admitted only after the current busy byte is zero. Its ordinary
native exit closes the current root through `DF4BD8`; the runner observes the
resulting Home or menu parent and uses another physical route to reopen. It
does not supply a destination, flag or guest call. Those statements describe
the historical preparation scope. The corrected-clock stage gates have since
passed and actual trials012/013 have run. Neither trial establishes complete
Camera application acceptance; their failures and healthy checkpoints remain
preserved below.

The ignored `clock-validation-20261027/camera-route-correction-static-proof.json`
records the original code spans, header pairs, superseded identities and new
runner (`5ea50ee48eee7f8b857b8e2d4aca949dff9c5483e9e7e5bf0180c63bf6fc9d82`).
The correction record is SHA-256
`d1c56f38e71d48cd0c030466b3ff8f3e6717e10ed27c10781cf9740ba168c919`.

## Reset completion establishes the declared mode

Trial012 starts from the actual measured native Menu on restored runtime023,
then physically reaches Photo/Video and its child22 list. Its final opening
Select reaches the original reset/mode/configuration path, then stops at
Q91193/T364772, PC `03BBA3D4`, LR `03B26561`, SP `0314D028`. The fourteen-word
command21 contains thirteen valid sensor words; it has no unfinished frame or
read. The model instead remains modeNone/closed after reset63 advertised
successful mode1. Capture, exit and reopen have not been accepted. Aggregate
initializer/control-binding counters do not prove a CONTROL121 publication.

Original `B2521E(1)` reads cached halfword `0315F6E6`, compares1 at `B25226`
and takes its ordinary zero return through `B25266`. No command62[1] follows.
The bounded passive replay observes actual reset63 response `BBA454→BBA456`,
cached mode1, both native zero returns and the same later command21 failure.
All seventeen captures leave full guest state unchanged. Its diagnostic
checkpoint/closure has SHA-256
`de3b3609ed0c6f37604d784403bc15ebd0b2f7979b2bb87187bdb9d2167a5434`;
the first failure record has SHA-256
`b398932a213f96e66d5c515277017aab1878e801854b365e8240142c6f0f22e2`.
These are failure evidence, not application acceptance.

ExternalLink policy v2 establishes this already-declared reset mode only when
the complete native63 response retires. It requires the actual later mode1
notification and latest reset request; an older response cannot complete a
still-queued later reset. Request, status reads, notification and archive loads
do not make the camera ready. Explicit command62 handling remains unchanged,
without a second open at its63 response. The service changes only its bounded
camera state; it supplies no CPU return, guest RAM write, callback, IRQ change
or device-time step. RGB565 black, immutable JPEGs and the frame protocol are
unchanged.

All sixteen preceding capability catalogs and complete v1 cores remain exact;
profiles without the external service retain unchanged identities. Old raw
Camera modeNone/closed remains exact on load and resave. Old pending/partial
reset states may establish mode1 only when future original response instructions
execute. The state selection passes124 checks without failures or skips,
including35 new cases and89 retained Camera/external/historical cases. Report:
`camera-reset-mode-state-focused-20261028-001.xml` under the shared artifacts.

The first protocol selection has37 passes/eight new fixture failures: seven
compared opaque Unicorn context objects instead of exported architecture, and
one tried to finish a native request while its older response was still pending.
Correcting those fixtures requires no production change. The affected13-case
rerun passes. The native callback stores its actual cached mode, the original
mode API returns0 without62, and the exact initial sensor upload succeeds in
the controlled wire fixture. A separate full application retry remains required;
it will repeat only the final Select from the healthy Photo/Video child list.
The subsequent15-case protocol selection also passes without skips, including
all14 current reset-mode cases, the older-response/later-reset fence and the
retained active-audio reset. These selections overlap and are not summed.
Reports are `camera-reset-mode-protocol-20261028-001.xml`, `-002.xml` and
`-003.xml` under `artifacts/shared/ot756-port/`.

## Camera shadow zero write

Trial013 retries only the final opening Select from the healthy Photo/Video
list at Q83682/T334728. The reset response now establishes mode1 and two
original command21 sensor uploads complete: thirteen words, then six. It next
stops at Q91195/T364780, PC `03B26FD2`, LR `03B2C427`, SP `0314D0B4`, writing
halfword0 to DATA with index `3F03`. It has no configuration, frame, reply or
pending event. The failed CPU is not saved or resumed. The original failure
record is `camera013-native-index3F03-failure-preserved.json`, SHA-256
`d130b3c118860376e2379aaf435be0516b75660ddca8f3669c3a995ef5389825`.

Original `B26FB2` truncates its argument to a byte and writes the native
shadow's own +6 halfword before selecting3F03 and storing that value at
`B26FD2`. The opening caller supplies0 at `B2C422`. Preview restoration uses
the same zero helper after command20 with no frame; JPEG cleanup calls it at
`B2CD22` after the original reader has consumed the complete capture. No
broader value or physical register meaning is claimed.

ExternalLink policy v3 acknowledges only this original zero write in mode1
with an idle wire protocol and no unfinished read, chunk ACK or cancellation.
A frame must be absent or fully consumed. It preserves the existing camera
configuration, phase and frame fields, including a completed capture. The
firmware owns the preceding shadow-memory store and subsequent native logger.
The virtual acknowledgment allocates no storage or history and changes no
guest RAM, CPU, IRQ, timer or LCD state. Reads of3F03 retain the existing
256-word upload-layout value; this write does not create a new readback
register. Nonzero wire values, other original store sites, other modes and
unfinished work remain unsupported.

The final new protocol selection passes22 checks with external firmware/native
backend and no skips. It executes the complete original helper through its
logger and normal zero return, the isolated STRH retirement, configured and
fully drained preview/capture cases, native byte truncation, and rejected
stores that trap without retiring or changing the model. The preceding
67-case selection has52 passes/15 new negative-test failures; all45 retained
Camera, reset and mode-completion cases pass. Those fifteen fixtures incorrectly
waited for the instruction after a deliberately rejected store. Their repair
observes the real CPU-run pending trap at the original store instead, with no
production change. The22-case rerun overlaps the seven new passes in that
selection and is not added to its count. Earlier setup records also preserve
two missing-fixture-import errors, then one pass/one stale assertion about the
native INDEX change. Reports are `camera-shadow-zero-initial-20261028-001.xml`,
`-002.xml` and `camera-shadow-zero-protocol-20261028-003.xml`, `-004.xml` under
the shared artifacts.

State compatibility passes66 checks with external firmware/native backend,
zero failures/skips, retaining all16 preceding v2 catalogs and complete cores.
Current/v1/v2 archives preserve legal3F03 selection and ready, configured or
drained-capture states across the original store and normal replacement.
There are no new attributes or storage keys, raw-state migration or fence on
old3F03 reads. The initial state selection had32 passes/34 skips because its
firmware environment variable was missing; those skips are not passes. The
configured rerun is `camera-zero-shadow-state-focused-20261028-002.xml`,
SHA-256 `e8b2e123f43dd3414bcf39319ebf4247243d935d6080adb649af551e18507a71`.
These are focused protocol/archive checks. The full native Camera lifecycle
retry and final regression suite remain separate acceptance work.

## Native initialization and capture; later image-review stop

Trial014 runs the unchanged physical lifecycle checks on frozen runtime025,
starting at the exact healthy Photo/Video list checkpoint from012. It repeats
only the final opening Select, with no Home/Menu/list-navigation replay and
no inherited successful initialization receipts. Original initialization,
Camera open, preview request and CONTROL121 publication/retirement all execute
anew. At Q91226/T364904, root36/control121 owns the preview, configured as
`[3,1,0,0]`. All32,768 RGB565 bytes are consumed through64 native chunks.
The healthy open archive has SHA-256
`efce4df2c859ac673dbb28b0cb59d5382ae485135e2ad8d480dfcc6084d71cf9`.

Physical Select then executes the original snapshot consumer and file-save
path. The246-byte JPEG matches the deterministic catalog, SHA-256
`802bec35026611c6a727895df294e77958a3679c71998d10a528d74ce1e13484`.
The real media15 file API returns0 at Q91991. Original `D62F36` clears busy,
`D62F38` retires that store, and the callback returns through its actual caller.
The confirmed capture checkpoint is Q92250/T369000, SHA-256
`c18f66f8793c536bb7faf22690a77f5f6e22e4581995eb4a3ffa99c53df0155d`.
These results establish this native initialization/data/capture path, including
successful file return; they do not establish complete application lifecycle
or visible viewfinder behavior.

The subsequent exit/reopen portion stops at Q96573/T386292 with an unmapped
ARM fetch at `040076E4`, LR `03B5511D`, SP `000369F0`. The current native GUI is
control122/root36 in the image-review path. The absent JPEG/image ROM import
has not been implemented or given a substitute return. Exit to the real parent
and reopening are not accepted. The full failed CPU, pending trap, original
reports and both healthy checkpoints remain preserved; the failed CPU is not
saved for continuation. Failure record
`camera014-jpeg-fetch-failure-preserved.json` has SHA-256
`9304c18d326c8cdc84787cca97ca38dd867275e0fc95b7b73b286d62eb3c1876`.

The two native LCD captures, `02-photo-camera-open.png` and `03-snapshot.png`,
are byte-identical and visibly retain the Photo/Video list. An offline saved-RAM
review finds32,768 zero bytes at native framebuffer `03199024`, with128x128
geometry at x0/y16, SHA-256
`c35020473aed1b4642cd726cad727b63fff2824ad68cedd7ffb73c7cbd890479`.
Native GRAM-write counts advance from319,488 at the source to360,752 at open
and376,832 at capture. The ARM-side layer/update route exists; composition,
visibility and source selection remain unresolved. No missing external overlay
is established, and no host drawing is used to conceal the display limit.

Ignored trial evidence is under
`camera-draft-20261026/virtual-camera-photo-list-shadow025-native-014/`.
At the user's end-of-day stop, further investigation, the remaining fresh-boot
check and full regression are deferred. The focused checks above are not a
completed final regression suite.

## Catalog-only virtual JPEG review, 28 October 2026

Policy `ot756-jpeg-blank-catalog-library-v2` supplies the missing v62
decompressor ABI only for the six exact immutable `BLACK_JPEGS` camera outputs.
It does not map instructions at0400xxxx or provide a general JPEG decoder.
Modified JPEGs and unrelated images remain unsupported and retain a diagnostic
stop. The external image and complete original import bridges are verified.

The first original call at03B55118 supplies version62 and structure size460
through03C01814 to absent ARM040076E4 (`jpeg_CreateDecompress`). The native
common memory-manager initializer03B56F92 remains available and executes
normally. The adapter retains its real allocation, pool callbacks and native
source-manager setup. Header reading runs the original init/fill callbacks;
the file or RAM source supplies its bytes through original instructions.
Only a complete exact catalog match publishes the known image dimensions.

Native start, scanline, abort/reset and destroy imports retain their separate
lifetimes. The adapter supports the original RGB output and scale denominators
1,2,4,8. It writes black through a cached zero row into the native caller's
leased JPEG row storage and advances the real output-scanline field. It never
draws the LCD, supplies an application return or writes a host image file.
The original source readers and memory-manager pool/free callbacks execute as
guest instructions, including real heap cleanup; normal IRQs and device epochs
remain active during every native continuation. Generic close aborts unfinished
image work; it does not claim successful decode or terminate the source.

Host storage is bounded to four live scalar JPEG sessions and32 return records.
There is no retained input stream or decoded raster, growing preview buffer or
per-frame JPEG encoding. The existing immutable catalog and cached zero rows
are reused. Native JPEG pools remain guest-owned and their live allocation,
used-list and pool extents must own each source or row buffer. Save states
serialize only bounded session scalars; unfinished borrowed native callbacks
cannot be saved. Every complete preceding configuration identity remains exact
and may adopt only a wholly dormant JPEG constructor.

`blank-jpeg-focused-final-20261028.xml` under the shared OT-756 artifacts passes
40 checks with the external image/native backend, zero failures or skips,
in43.60s. The24 geometry/scale cases execute original import veneers, scanline
output and native source termination. Six exact-catalog cases execute the
original RAM-source fill and its native memcpy; a modified-JPEG case rejects
without header success. Nine negative cases retain target/code, allocation,
version/size, scale, output-lease and completion guards. Their allocator/pool
metadata are explicitly controlled fixtures, not executed allocation or phone
boot evidence. Full application and final regression acceptance remain
separate from these checks.

The focused archive selection retains213 distinct selected cases. Its first
complete result is190PASS/23FAIL/0SKIP; all23 failures are historical fixture
projections imported before their dormant-JPEG helper correction. The exact
affected rerun passes22 with one further hidden-node fixture ordering failure;
that final affected case passes after projecting the old graph before adding
its deliberately forged node. Reports `jpeg-state-focused-20261028-002.xml`,
`jpeg-state-affected-20261028-007.xml` and
`jpeg-gif-hidden-node-20261028-008.xml` preserve each result. Three additional
header/scanning/finished-session cases pass in
`jpeg-session-state-20261028-003.xml`, preserving complete CPU/banks/CP15,
graph and blobs across normal replacement/resave and matching resumed imports.
Their native heap/pool leases are declared synthetic prerequisites. The
216 distinct selected cases pass after those fixture repairs; this is not one
clean full-suite run. The48-case historical-catalog rerun overlaps them.
An earlier15PASS/11FAIL selection exposed rejection occurring after memory
preparation; the production validator now rejects the JPEG graph before saved
memory preparation. That original report remains preserved as
`jpeg-state-first-20261028.xml`.

## Native allocation boundary and file-header retry

Trial015 repeats the original trial014 physical route from the same healthy
Photo/Video list on source5e5a09b plus the subsequently committed JPEG adapter
bytes (`fcedc6c`). Initialization, preview consumption, native media15 save0
and the original capture busy-clear/caller return execute again. It then stops
at Q96574/T386296, ARM03C01980, before the read-header import: the new adapter's
heap guard checks the wrong footer in a native multi-page JPEG pool. The
complete failed report/CPU remains preserved; the failed CPU is not saved or
resumed. Report SHA-256 is
`6377ee0781c2ecca552474e3314e7c9ecbd5328b5f289c0e09d104ee916505d7`.

Probe016 instead normally loads the healthy015 post-capture checkpoint and
runs without a new contact to the original BL at03B5515A. At Q96470/T385880,
the native common memory manager and source setup have completed, and there
is no borrowed JPEG continuation. Its healthy archive is SHA-256
`2d8fcb3779778092137cc9f65e65f0431a0cabe59bba81809f8e50d71129bf79`.
The different work/IRQ history from015 is retained; this is a separate passive
continuation, not a resumption of that failed CPU.

The real pool begins031A2024. Its header stores4008 (`0FA8`) while its page
header declares three pages. Original copied allocation/free instructions
store request&FFF and reconstruct the full12,200-byte extent from that tail
and page count. The real footer at pool+12,200 isBC3C; pool+4008 contains0000.
The pool's native used1088/free11100 plus its12-byte header equal12,200.
The guard now follows that original geometry, halfword-rounded footer address
and exact-page/one-spare-byte footer omissions. It also distinguishes the
native small-pool row-pointer table from large-pool pixel chunks, as the
original `alloc_sarray` does. Live tags, allocation backlinks, complete RAM
extents and bounded pool traversal remain required.

The same focused repair excludes JPEG objects, error/source managers, native
input buffers, row tables and row pixels from the borrowed16-byte continuation
frame before mutation. Header/output progress also retains the native global
state200/202/205/200 for created/header/scanning/finished sessions.

Native017 normally loads the healthy016 pre-header archive. The original file
source consumes the exact246-byte black JPEG and the read-header call actually
returns1 at03B5515E, Q96472/T385888. The catalog-selected dimensions are128×128.
Its healthy header archive is SHA-256
`2fc0e6e9d25eff6788c62f33ce0e4dff7e8a5a2bc61fd7324b132b3b23e8faca`.
This establishes real file-source/header progress beyond015; native scanline,
review completion, exit and reopen remain separate continuation work.

Ignored evidence directories are `virtual-camera-catalog-jpeg-native-015/`,
`camera-jpeg-preheader-probe-016/` and `camera-jpeg-header-native-017/` beneath
the existing Camera investigation root. Probe016's report accidentally reuses
its `source` field for raw source-manager bytes; its separate source SHA-256,
copied runner and archive retain the actual source identity. The017 report
uses separate source-path and source-manager fields.

The repaired native-pool selection passes69 retained JPEG/import/state cases
without skips (`blank-jpeg-native-pools-focused-r2-20261028.xml`). Fourteen
additional multi-page/footer, malformed geometry, borrowed-frame, native-state
and session-cap cases pass without skips in the affected r5 selection. These
are83 distinct focused cases across those selections. Earlier reports preserve
one synthetic row guard byte that overwrote its own pool header, then new alias
fixtures with an unaligned SP and a row table just outside the intended borrowed
frame. Correcting those fixture positions requires no further production change.
The independent offline pool proof reads the healthy016 archive without guest
execution and retains unchanged CPU/clocks in
`camera016-allocator-offline-proof/report.json`.

## Generic header-only close is an abort, not decoded-frame completion

Trial018 normally loads the healthy017 header checkpoint under frozen22c9e5f.
Before any physical contact or decoder start/scanline call, the original generic
image-handle close at03B53B2E invokes03B54BC2. That callback unconditionally
calls03C018B4/ARM03C018C0 (absent04007ED0), ignores its return value, then calls
the known destroy-decompress import03C01894 before freeing the native object
and error manager. The header dimensions fit the native limits, and the
successful initializer's status10002C86 remains intact. This is ordinary
header-query disposal, not a failed dimension check.

V1 incorrectly named04007ED0 `finish` and required all rows before this call.
The trial stops at Q96473/T385892 with header phase/row0 and no new contact.
Full CPU, pending state, native records and all ordinary RAM dumps remain
preserved under `camera-jpeg-review-exit-reopen-native-018/`; no failed CPU is
saved or resumed. Its report SHA-256 is
`9fec9ae3b258bf91f85c5538130688f58ffb402cb1cb01cc360d32a2de47532b`.

V2 assigns the observed void abort/reset contract. It executes the actual
memory manager's `free_pool(cinfo,1)`, then resets native global state to200
and clears the model's pending decoder session progress. It does not advance
the native output-scanline field or call `term_source`. A later destroy still
uses the original destructor to release permanent pools and its memory manager.
The native caller establishes this cleanup contract; naming the absent entry
`jpeg_abort_decompress` is an inference. The public libjpeg
[decompressor abort wrapper](https://raw.githubusercontent.com/libjpeg-turbo/libjpeg-turbo/main/src/jdapimin.c)
and [common abort implementation](https://raw.githubusercontent.com/libjpeg-turbo/libjpeg-turbo/main/src/jcomapi.c)
corroborate that API behavior, not the unavailable physical ROM mapping.

The complete v1 configuration is appended after the unchanged earlier archive
identities. Genuine v1 `finish` history and `finished` raw sessions remain
unchanged on replacement and resave; loading creates no pool cleanup, source
callback, time step or invented return. Current abort receipts cannot be hidden
inside an archive claiming the preceding v1 contract.

`blank-jpeg-abort-v2-focused-20261028.xml` passes55 original-import/source/output
and guard cases, zero failures/skips, in28.28s. Header-only and partial-row
cases execute the real native `free_pool` entry with declared empty synthetic
image pools, assert no source-termination entry, and retain the actual0/1
decoded-row field. They establish the abort ABI without claiming executed
allocation/free of the synthetic leases. Native application cleanup and
exit/reopen remain separate continuation evidence.

`jpeg-abort-state-focused-20261028-001.xml` passes53 cases without failures or
skips in50.51s: eight v1 identity/adoption cases,29 current JPEG state cases
and16 retained historical catalog cases. The separate
`jpeg-v1-abort-provenance-20261028-002.xml` passes its one negative case,
rejecting a v1 identity carrying a v2 abort receipt before memory preparation.
The actual017 v1 header archive also loads and resaves through the normal v2
replacement with identical CPU/banks/CP15, execution adapter, graph and all
memory blobs. That zero-guest proof is
`camera-jpeg-v2-admission-019/report.json`; it executes no instructions, epochs
or contacts. No raw finished-session migration or cleanup is performed.

## Visible native review and actual Deny exit; post-exit redraw blocker

Trial019 starts from the exact healthy017 header checkpoint under frozen
7e61613/v2. Native header-query disposal runs first; after2,000 ordinary
matching-profile epochs, the original display path has executed128 scanline
reads and native abort/destroy cleanup. At Q98474/T393896, JPEG counters are
141 calls/738 source bytes/zero sessions. The three246-byte file-source reads
match the immutable catalog, and actual native row allocations and pool
destruction execute. `01-native-review-ready.png` visibly contains a black
image rectangle between native red bands. Its LCD RGB, native main framebuffer
and camera framebuffer are retained beside the genuine review archive.

The first two C contacts in019 open the native loss/Delete confirmation
(control556/root183) and cancel back to review122/root36. C is not the exit
contact in this screen. The bounded runner is then stopped by the host;
its `InterruptedError` report is preserved as a route-assumption stop, not a
guest Trap. Report SHA-256 is
`8bfc1fe1f0db77b247367a99558b79aee43a21568c16d1fbf37d81baabf02381`.

A short physical **Deny/End (F11)** is the proved exit route. Native conversion
maps logical17 through its original UI subcodes to event25; Camera root36
dispatches03D62556→03D610FC. Trials020/021 observe the original03B2C004 and
03B268B8 calls/returns, Camera-exit return0, the actual03D6166E destructor
return, and Home28/root11. The lower close reports the already-closed status
11000022 after capture/review; the original enclosing exit handles it and
returns0. A new command29 or hardware-open-counter increment is not required
to prove this native application transition.

Trial020 then stops on a host observer's nonexistent `ExternalLink.code`
attribute, with no guest Trap. Its original full report is preserved. The
corrected021 observer saves the healthy parent at Q99498/T397992, with the
original low-vector bytes still intact. That archive has SHA-256
`5437df5532c076be685c537310796fe3d4c49a2cb9a8caf24d135bce4ae902c0`.
The following Select leg fails before a Camera reinitialization. Its cleanup
release also trips the existing vector guard, masking the final JSON writer;
the original progress, native observations, CPU-output record, RAM dumps and
healthy parent remain preserved.

Trial022 normally loads that healthy parent and observes the first actual
vector writes before their effects. Original03E58900 stores71276FC2 to18;
03E58914 stores72C6F04A to1C. At both stores R1 is the widget's NULL local
image descriptor. The centering helper03E588D8 reads dimensions at
descriptor+0x40/+0x44, thereby reading original low ARM words and calculating those
replacement values. The later free-counter guard stops at0001712C after the
vector change; that resource traversal is not the writer. Its full report
SHA-256 is
`0f025cefabcc25a0486f1db2fa93df12e231ef6f9e0eb91c91778f1fe6d18d72`.

The separate023 no-input control reaches the same writer at Q99975 and stops
at Q99976/T399904, PC03B63A70, after478 epochs/616,213 completed instructions
from the healthy parent. It sends no contact. Thus Select is not the cause:
the natural post-exit Home redraw already reaches the NULL-descriptor path. Full
CPU, pre-effect writer registers, recent instructions, clocks, unchanged frozen
runtime and ordinary RAM dumps are retained; neither failed CPU is saved or
resumed. The surviving shared image-service handle at032D30E0 and its native
release/busy state remain under investigation. Stable Home and reopen through
that Deny route remain unaccepted.

Trial024 traces the original release sites during another genuine Deny exit.
Neither03E3C140 nor03B33DD0 executes, and the singleton does not change.
The actual busy byte03160C68 stays0 and the owned byte03160C70 stays1;
there is no observed rejected-busy release call. Archive-only ancestry finds
the same03160B78 singleton already in the pre-camera012 menu checkpoints.
This preserves the distinct shared-image/Home lifecycle boundary without
assigning its origin to JPEG decoding. The normal return-to-parent route below
avoids entering that defective Home redraw and requires no model change.

The later [shared image-widget audit](shared-image-widget-layout.md) identifies
the local descriptor/global singleton distinction, records native cleanup that
both succeeds and times out before Camera, and documents the caller-independent
NULL-image layout safety policy. It does not clear the surviving singleton or
claim that native stop/ownership failures are repaired. The failures above
describe the original022–024 runtime before that layout policy.

These ignored directories share the existing investigation root:
`camera-jpeg-review-exit-reopen-native-019/` through `-023/`. Native MIDI work
remains cancelled and the full regression remains deferred.

## Normal Back exit and reopen accepted, 29 October 2026

The tested still-camera route uses these original physical controls:

1. Open Photo/Video, select Camera/node22, then Select to enter Camera.
2. Select captures the blank frame into the original temporary media15 JPEG
   path; native file-save return0 and the actual busy-clear/caller return must
   complete before the next action.
3. From photo review, C (Backspace/Escape or on-screen C) opens the loss
   confirmation. Select confirms discarding
   this isolated test shot and restores the native viewfinder121/root36.
4. C from that viewfinder returns to the real Photo/Video parent266/root82.
   Select then initializes and opens Camera again.

This captures and renders the original temporary JPEG before deliberately
discarding it. Permanent photo-album save/persistence remains outside this
acceptance. Short Deny/End invokes the separately recorded Home route; it is
not interchangeable with normal C in this lifecycle.

Trial025 starts from the actual healthy019 review archive. Its physical C
produces the native loss confirmation. The original dialog's physical Select
subcodes9/10 emit event38 to03D639D2, then execute03D6203E→03D61ECC→03D61AA6
and the original03B2CB70 resume. Actual03D61A90 publishes control121. At
Q100879/T403516 the preview is fully consumed. The healthy viewfinder archive
has SHA-256
`41f483875476d32e131438769d999309554e9acefbc9990b74566772f01fad0c`.
A conservative host STOP, based on an earlier heartbeat, is consumed during
the following C leg; its `InterruptedError` report is preserved. The confirmed
viewfinder boundary remains a genuine resumable state.

Trial026 normally loads that healthy viewfinder with the frozen7e61613 runtime
and sends one ordinary C contact. The original normal-Back root callback,
Camera close/exit and actual app-destructor return execute. The native lower
close and Camera-exit service both return0. At Q101903/T407612 the actual
parent is Photo/Video266/root82 and Camera is closed. No Home is supplied or
entered by the host. Physical Select then executes a new native initializer,
the original camera-open return0, preview request and retired CONTROL121
publication. At Q104304/T417216 the new32768-byte preview has been completely
read through64 native chunks.

Another2,000 matching-profile epochs,8,000 raw ticks, complete without a trap
at Q106304/T425216. Trial026 measures4,661,889 completed native instructions
over its continuation. Final camera counters are opens5/closes2/previews3/
captures1/generation4, retaining the earlier capture; JPEG counters remain
141 calls/738 bytes/zero sessions. Native observations have no drops, cleanup
has no errors and the frozen runtime remains byte-exact. The report status is
`PASS_CONTINUED_VIEWFINDER_BACK_EXIT_REOPEN`, SHA-256
`28ce8035f2ab1ae2419c11af392f4ceba1e0c066fba9911cb464fe94d3645870`.

The settled viewfinder display limit is explicit. Native camera framebuffer
03199024 contains16,384 RGB565 zeros; the128×128 main-buffer rectangle at
x0/y16 contains16,256 transparentF81F pixels after settling. Native LCD pixel
writes increase499,712→516,096, yet the LCD RGB still equals the immediate
Photo/Video-list capture, SHA-256
`c48444b0db1d589387061d8b0dec11bee2943e1e8e8f20a69dff6c24d9fa8bf9`.
The reopened viewfinder therefore has data/protocol and lifecycle acceptance,
while visible live-preview composition remains unaccepted. The native black
photo-review image from019 is separately visible and verified. No recurring
preview work, new raster allocation or host overlay implements the result.

Trial027 normally loads and resaves the settled026 archive without guest work.
Full CPU/banks/CP15, execution adapter, complete graph, memory descriptors,
identity, blob metadata and all51 raw blob byte strings match exactly.
Pending bus/JPEG work and physical contacts are idle; the fully consumed
32768-byte preview is retained. Q106304/T425216, instruction entries88,332,653
and requested work476,307,970 remain unchanged. The report is
`PASS_ZERO_GUEST_FULL_ROUNDTRIP`, SHA-256
`ad7958d4ff3165240dd4425102764ebcdf3e988d8c30820971ec975ac8531df1`.
The source settled archive is SHA-256
`959fe9de864aab11a754f590fee8411824e7fedcd81952af49698c27ca273fa6`;
the resave is
`081aae2f75dfa3c8a0a3d5b51947d3358fd4f25f767c927f1cd8df280c8223f6`.

Acceptance covers the documented015 initialization/capture,017/019 JPEG
review,025 discard/viewfinder and026 normal Back/reopen continuation chain
under its captured clock/profile. Earlier failed CPUs are never resumed.
Fresh final-tree cold-cycle validation and full regression remain deferred;
Native MIDI remains cancelled. Evidence is under the ignored
`camera-jpeg-confirm-back-reopen-native-025/`,
`camera-jpeg-viewfinder-back-reopen-native-026/` and
`camera-jpeg-settled-roundtrip-native-027/` directories in the same investigation
root. The026 frozen manifest SHA-256 is
`a18fd3a0cb6438efca27d2eb33676cbde8a43e8600e68e0ad0c9ac0cc553507f`.

## V2 clean-source Photo initialization and capture038

Trial038 starts with the actual accepted native Menu264/root81, before any
Camera use, from
`clock-validation-20261027/accepted-home-lifecycle-q2000-ticks4-005/menu.ppst`.
Source SHA-256 is
`2f2b820ec36ba35a93d36c6e3d58d9656b4aae1eef424ac8ede2e05f9145f769`.
The shared image singleton, ownership and busy state are all0. The exact source
CPU/adapter is restored, with its captured profile and clocks unchanged;
future opportunities explicitly use2,000 instructions and4 ticks, matching
the earlier accepted route. A unique external temporary NVRAM backing keeps
the test independent of other runs.

Physical Left selects Photo/Video, Select opens its Camera/node22 list, and a
second Select enters Camera. Native121/root36 has completely consumed a new
32,768-byte128×128 RGB565 preview at Q37928/T544608. After2,000 ordinary epochs,
the inspected Q39928/T552608 LCD shows the native Camera interface, black
viewfinder and Capture/Options controls. The v1 stale-list composition result
is therefore not assigned to this v2 fresh-open checkpoint.

Physical Select starts a real capture while v2 preview cadence is active.
Original03D62A98 receives the native capture at Q40589;03E1BFB6 is invoked at
Q40596 with246 bytes, media15 and an exact selector3 `BLACK_JPEGS` match.
The payload SHA-256 is
`802bec35026611c6a727895df294e77958a3679c71998d10a528d74ce1e13484`.
The original file-save return is0 at Q40644/T555472. The inner03D62A98 consumer
returns with busy still1; the later healthy Q40952/T556704 checkpoint observes
busy0, one capture and the native temporary image handle. This narrower
observer does not claim to have recorded the outer busy-clear instruction.

No-input execution later advances the deferred post-capture activation into
the original JPEG loader. At Q45295/T574076, native JPEG calls reach140, input
bytes738 and128 successful scanlines, followed by abort0. One session remains
for the subsequent native destroy; the actual control is4095/root88. The host
observer then rejects its own history gap: the bounded32-entry history cannot
reconstruct all imports completed between its selected caller observations.
The original report, terminal CPU and RAM are preserved; this is not a camera
transport Trap, and that terminal CPU is never saved or resumed. Completed
cleanup, visible review, exit and reopen are not credited to038.

The earlier037 run was host-cancelled before capture after a preflight observer
review found deque slicing. Its healthy initialization/full-preview capture,
last heartbeat and exact cancellation reason remain preserved. Corrected038
starts afresh from the same clean Menu. Its production runtime and all inputs
remain unchanged, with frozen manifest SHA-256
`bccf5d4142f3f1bc2db84fadb6b127d09223818ace5669da505ed10c5806b748`.

Evidence remains under the ignored `photo-v2-native-038-20261029/` directory:

| File | SHA-256 |
| --- | --- |
| `report.json` | `b606bbdbf0de5ac280bb1f21c3f2d64d43471e493a651da7a6456383273d740f` |
| `05-native-photo-open-settled.ppst` | `7dd49c2088e27e740d2a5841940fff7f83ebf68997b2a2a0b1648295a38d25aa` |
| `05-native-photo-open-settled.png` | `fcef44cda2faf8007391e5fbfc6c118492ecd5f7a0532b54b9fbc141b3015ce6` |
| `06-physical-photo-capture.ppst` | `aab83f703f2ebea92f39c97d5b5d8b5832f3b1f63efc43a611ad75e687897cb6` |

## V2 native review, discard, exit and reopen039

Trial039 normally loads038's intact post-capture06 archive, preserving its full
CPU/adapter and all original guest state. It uses the final pending-preview
pure-zero shadow allowance, with camera/link/state source hashes pinned before
execution. The frozen manifest is
`6a9d1da196c0cb6f5b233a342beb1990952a830691cb4f99a7f6e345f3ec2ab8`.
Its passive `rom_jpeg/library_return` trace records every completed operation
directly, with a512-event bound. It does not reconstruct returns from the
32-entry history and does not change a native callback, flag, return or clock.

No additional shutter or C contact is sent before the deferred native review
finishes. At Q45305/T574116 the actual Camera review is122/root36, with all128
scanlines and original JPEG abort/destroy cleanup complete. Another2,000
ordinary epochs reach Q47305/T582116; the inspected LCD shows a black native
image region between the red top/bottom bands. The preceding image-loader
control4095/root88 is an intermediate state, not the final accepted review.

The exact physical contact sequence is retained:

| Contact/result | Native evidence |
| --- | --- |
| First C, Q47305→48329 | Original03D61E30 requests the loss question at Q47822; the next contact begins before the modal has finished appearing. |
| Second C, Q48329→49353 | Original03D639D2 handles cancellation at Q49058. Native review loads its image again; the checkpoint is the intermediate4095/root88. |
| Third C, Q49353→50377 | Original03D61E30 requests the question again at Q49931; actual556/root183 is ready at Q50377/T594404. |
| Select, Q50377→51401 | The exact native confirmation policy is checked, then03D639D2→03D6203E confirms discarding only the isolated test shot. |
| Viewfinder, Q51763/T599948 | Original03D61AA6→03B2CB70 resumes preview and03D61A90 publishes Camera121/root36; the entire frame is consumed. |
| C, Q51763→52787 | Original03D610FC/03B2CB34, lower close03B268B8 and destructor03D6166E execute; actual Photo/Video266/root82 retains Camera/node22. |
| Select, Q52787→53811, then native initialization | The real Camera loading control4095/root36 appears. Fresh native open/configuration completes, reaching121/root36 with a full new preview at Q55518/T614968. |

All six contacts have original press0x1680/release0x1684 receipts. The extra
C/cancel cycle is an observer pacing result. Operating instructions should wait
for the actual question rather than send those contacts by count or elapsed
host time.

The two genuine native128-row image renders account for278 JPEG operations:
five each of create/header/abort/destroy, two starts and256 successful scanline
returns. Original file input totals1,230 bytes; no JPEG session or borrowed
callback remains. The count is below the512-event trace bound, with no dropped
native entry records. The original post-capture activation progresses without
an injected completion or native audio investigation.

After reopen,2,000 further ordinary epochs finish at Q57518/T622968. Native
Camera121/root36 remains active and its inspected LCD shows the black
viewfinder and Capture/Options controls. All32,768 bytes of the latest RGB565
frame are consumed, the next virtual deadline is624892, and no read or ACK is
unfinished. Camera totals are opens5/closes2/previews8/captures1, generation9,
with no retry. The038/039 accepted chain spans24,155 future opportunities,
96,620 counter ticks and23,058,043 completed native instructions. This is a
bounded native workflow result, not fresh cold-boot or full-regression coverage.

The final healthy archive loads and resaves with zero guest work or contacts.
A separate read-only ZIP audit compares every manifest field except the normal
host `created_utc` timestamp and every one of52 archive blobs. CPU/banks/CP15,
CPU adapter, identity, graph, memory descriptors, quanta and ticks are exact.
The original low64 vector bytes also match across the initial clean Menu,
038 post-capture source,039 final archive and replacement. All frozen runtime
files and input hashes remain unchanged; no guest Trap or failed CPU is resumed.
The temporary shot was discarded; album-save durability remains unverified.

Evidence is under ignored `photo-v2-native-039-20261029/`:

| File | SHA-256 |
| --- | --- |
| `report.json` | `9af996fe8af716e6a8fb3a7a83fa4bb69e8a83559d70faf3a15f2db16a3ccfb7` |
| `08-native-photo-review-settled.ppst` | `ec2d37dec532ee2f1a8353820dde72e3ec218ed9635e79c06ed4b643a934c866` |
| `08-native-photo-review-settled.png` | `ffcb6db770ac0884864a0ded9c7a27288887c4851c5648cb553053a0d692f602` |
| `14-native-photo-video-parent.ppst` | `18ffb14b689fe099bc8097ea15590a034e124c59764140e459b4c14fcdc0a754` |
| `17-native-camera-reopened-settled.ppst` | `bd6bce4e6bc7ed95cbc1030e487eafccbf0c87c53be402e30f4af4f07c29e01c` |
| `17-native-camera-reopened-settled.png` | `fcef44cda2faf8007391e5fbfc6c118492ecd5f7a0532b54b9fbc141b3015ce6` |
| `18-replacement-resaved.ppst` | `3d3cc281211a243c0eb8954c64817994dffb7b0e33aabcd2f9e5f012836bc610` |
| `archive-replacement-audit.json` | `c9de44e68e24f1e6effa31f2cc9bd669c84da4318285f096d1adf1cd8f7a8881` |
