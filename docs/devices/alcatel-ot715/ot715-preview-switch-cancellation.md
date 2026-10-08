# Native preview-switch cancellation

Rapid navigation from Cow to Cuckoo can cancel an original file request before
its DSP START reaches the mailbox. The original firmware still queues RELEASE.
The earlier adapter rejected that command through the once-only startup guard,
because it had no owner for a cancelled, never-started file request.

This is a transport/lifecycle finding. No pitch, instrument, waveform, gain or
timebase coefficient is inferred or fitted here. It is separate from the
[ringtone acoustic investigation](ot715-ringtone-field-evidence.md) and the
existing [active VOX cancellation](ot715-vox-validation.md).

## Evidence identity and scope

**Firmware observation:** external KK188451 image SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The relevant original descriptor copy, cancellation callback, state dispatch,
queue producer and mailbox publication instructions execute from that image.

**Runtime observation:** evidence ID
`ot715-preview-switch-runtime-20261008-cow-cuckoo-offset0`, retained under the
ignored directory
`artifacts/devices/alcatel-ot715/preview-switch-20261008/cow-cuckoo-witness-offset0/`.
Its `switch-evidence.json` SHA-256 is
`46fbc76adb19b1ae76194c5f32f60e00c2f6307d95dc14248d0afce26f897744`;
`report.json` SHA-256 is
`c0de4e0d1db7d8289c2a7e25d121959812c9dfd2b484d732bfa8b1e57ea93f20`.
The report records executing-source hashes at revision
`46efcde6daac4833ece45067e2d9fcd00ecaff2d` and
`source_changed_during_run=false`.

This trial continues the reset-derived native Sounds checkpoint
`ringtone-field-20261008/native-ial-pulse-final/sounds.ppst`, SHA-256
`876137393304b01384f8094cb8323b31dbccbcbc1ef4c3dede78a68bde08217a`.
It starts at phase/quanta 13385 with `cold_reset=false`; it is a checkpoint
continuation, not another fresh boot measurement. Physical Down contacts select
Cow at native catalogue index 36, encoded source `90A3A326`, then Cuckoo at
index 37, source `90A3A327`. Those identities come from original menu records
and immutable resource lookup, not from audio or title-based dispatch.

The helper supplies physical keypad input and read-only observers. It does not
write guest registers, driver state, ready flags, queue results or completion
events. Existing factory/offline-DSP policy remains an explicit emulated board
policy; the trial does not establish physical handset timing or calibration.

Historical evidence-local `compact()` snapshots retained the mailbox's mutable
`staged` dictionary by reference. A later transfer could therefore change that
historical view before JSON serialization. These rows do not establish
concurrent WINDOW staging. Command conclusions here use immutable publication
words/source pairs, native hex strings, counters and event times. The diagnostic
now copies that dictionary for subsequent captures.

## Captured causal sequence

Times below are emulated board phases: nominal seconds are `phases * 3 / 5200`.
They are separate from host wall-clock time and from the driver's own frame
counter. The helper requests the next physical contact at offset zero from its
observed preview trigger; that does not mean instantaneous guest cancellation.

| Board phase | Original PC | Observation |
| ---: | --- | --- |
| 15619 | `03DC8C8E` | Preview callback enters for the selected Cow request. |
| 15620 | `03C42B54` | Observer sees the trigger at a returned execution boundary and requests the next Down contact. |
| 15633 | `03C04228` | Original descriptor copy exposes Cow `26a3a39001020002ffff0100`; VOX retains it as a pending descriptor. |
| 15639 | `03D19AA6` | Original stream API returns status zero. |
| 15649 | `03C029E2` | Original signed-parameter producer runs; the file request is still pending. |
| 15672 | native returned boundary | The contact has selected Cuckoo in the native menu. |
| 15681 | `03CD8624` | Original driver setup entry executes; the probe names this witness `driver_cancel_entry`. |
| 15681 | `03CD85E4` | Original action6 setup has format 1 and driver request ID 1. |
| 15683 | `03CD86AA` | Original shared cancellation callback enters with driver state 1, then changes it to state 8. |
| 15683 | `03CD86DE` | Original cancellation callback returns after rearming action6; the probe names this witness `release_producer`, but this PC is the callback's POP return. |
| 15712 | `03CD8DF6`, `03CD8E26` | Original driver cancellation/state branch continues. |
| 15712 | `00006022` | Native mailbox HEADER publication of RELEASE is rejected. |

The rejected packet is exactly `0437, 0001, 1CBA, 0001`, HEADER `0424`, with
halfwords read from `03093FA4`, `03093FA6`, `03093FA8`, `03093FAA`. The error is
`OT715 DSP stream release requires its completed startup stop`.
Startup STOP and RELEASE completion counts are already one each. Cow has zero
VOX START, CONTROL, DATA, decoded frames and STOP; both file endpoints remain
idle, with the Cow descriptor pending. There are no host PCM submissions in
`native-audio-events.json`. Thus this is not an active decoded voice being lost
or a partially rendered voice requiring a synthetic STOP.

Two preceding native configuration transfers were accepted: `035E,8300,0000`
at phase 15640 and `035E,8300,0000,0243,E100` at phase 15656. Acceptance of these
configuration commands does not imply a file DSP START or playback completion.

**High-confidence causal finding:** the supported native file request can be
cancelled before DSP START while still producing a real RELEASE. The original
command falls through because the adapter models idle file endpoints and the
separate completed startup lifecycle, but no pending-file cancellation owner.
The witness does not demonstrate a competing active endpoint stealing a reserved
transfer; that earlier audit hypothesis is not used as the explanation here.

## Adjacent boundary after START, before CONTROL

The separate source-stable baseline `cow-cuckoo-offset96` continues the saved
Cow trigger point `cow-cuckoo-preview-offset0/switch-point.ppst`, SHA-256
`b1e2690095f272ad830e23545d930b29d2cf1b8df6f7a30eb70e69b521822fec`.
Its `switch-evidence.json` SHA-256 is
`ffec4573aface97f8569803fe64539bb9da8d16d69139b79dc76401c1e6b1dd0`.
Offset 96 is additional board advancement after that saved trigger, not the
duration of a physical keypress or host delay.

The native four-word VOX START `0437,0001,1CBA,0000` is published at phase 15714
and completes at 15716. The next Down contact is pressed at 15716 and released
at 15722. At phase 15730 original event1918 cleanup calls
`03C0461A -> 03C029E2`; the adapter rejects it with
`OT715 VOX cleanup lacks its newly stopped native request`.
The endpoint is `started`, with START count one and CONTROL, DATA, STOP and
RELEASE counts zero. No decoded PCM has been submitted. The run traps during the
contact; it does not prove that Cuckoo became the final selected target.

The original callback uses a byte jump table at `03CD86A0` with bytes
`1f041f041f04041f04` and destination `03CD86A2 + 2 * table[state]`.
State 2 therefore enters `03CD86E0`: it clears the enabled byte `03098739`,
calls `03CDBA1C` with argument zero, clears the byte again and returns at
`03CD86EA`. This branch neither changes the driver to state 8 nor rearms action6.
States 1 and 3 enter the distinct `03CD86AA` state8 branch. This distinction comes
from the actual table bytes and original instructions, not a guessed shared
cancellation sequence.

**Verified boundary:** native service cleanup can arrive after
START but before CONTROL/DATA or a modeled STOP. It must not be assigned the
never-started cancellation counters, and the original service notification must
not be converted into a fabricated DSP success response. The source-stable
production continuation below establishes its retirement and subsequent output.

The tracked-tool trial `public-fixed-cow-cuckoo-offset96` completes this boundary
and a later physical C cancellation with `success=true` and
`source_changed_during_run=false`. Its `preview-evidence.json` SHA-256 is
`0f04a83ea5bf0a2b5cc6c8a28d1891888a3fa64655b2543cdd8f7015d3adaf04`;
`native-audio-events.json` SHA-256 is
`1b3bc4b63f74d6f72a8e4f60152fbcde5fcc256566af1975e697d15d95ed1cad`.
It continues the fresh repair-policy Sounds checkpoint, SHA-256
`f3cde2d915487208851a5a0b02498a439ba9cf169911b0193c50a0525a6fa487`,
from phase/quanta 13385; this remains a post-initialization continuation.

The source-matched Cow preview enters at phase 15619, is observed at returned
boundary 15620, and the additional 96-phase offset starts there. The retired Cow
request contributes one real START and `discarded_before_control=1`, with no
Cow CONTROL/DATA/STOP/RELEASE invented. Its Cuckoo successor contributes one
START/CONTROL, 465 DATA records and 465 accepted nonzero host PCM submissions,
totalling 205,065 samples at the existing mono 22,050 Hz output and gain 0.25.
Physical C then produces one actual STOP/RELEASE/cancellation and the successor's
normal cleanup. Final VOX state is idle, with two real STARTs, one discarded
before CONTROL, one CONTROL/STOP/RELEASE and two normal cleanups. There is no
output error or fabricated playback RX. Cuckoo is intentionally stopped before
EOF: this validates bounded output and cleanup, not natural whole-preview
completion or acoustic correctness.

## Baseline cross-format controls

All rows below are checkpoint continuations with unchanged executing source
hashes, retained separately under `preview-switch-20261008/`. The private
`findings.md` and each row's `switch-evidence.json` provide the detailed matrix.
A bounded successful diagnostic means its requested advancement ended without a
trap; it does not mean every source or successor completed playback.

| Native source and requested successor | Trial | Measured result |
| --- | --- | --- |
| Cow.VOX -> Cuckoo.VOX | `cow-cuckoo-witness-offset0`, `cow-cuckoo-offset32`, `cow-cuckoo-offset64` | Pre-START RELEASE rejection; source and successor START/CONTROL/DATA counts zero; no PCM. Native target selection reaches Cuckoo. |
| Bass.SEQ -> Bird.VOX | `bass-bird-preview-offset0` | Same pre-START RELEASE rejection; both file endpoints have zero START/CONTROL/DATA; no PCM. Native target reaches Bird. |
| Bird.VOX -> Bass.SEQ | `bird-bass-preview-offset0` | Same pre-START RELEASE rejection; both file endpoints have zero START/CONTROL/DATA; no PCM. Native target reaches Bass. |
| Cow.VOX -> Cuckoo.VOX | `cow-cuckoo-offset96` | START accepted, then original1918 cleanup rejected before CONTROL/DATA. Intended successor is not verified before the trap. |
| Cow.VOX -> Bass.SEQ | `cow-bass-controlled-offset128` | Existing controlled cancellation succeeds: Cow has one START/CONTROL/STOP/RELEASE/cleanup and one cancellation, zero DATA. Bass has START/CONTROL and 20 DATA records; no successor PCM yet, endpoint still controlled. |
| Cow.VOX -> Bass.SEQ | `cow-bass-controlled-offset128-playback` | Same Cow retirement; Bass reaches 60 DATA records and a pending playback reply with 378,290 submitted PCM frames. Final Bass endpoint is `reply`; full successor completion is not claimed. |
| Cow.VOX -> Mozart.IAL | `cow-mozart-controlled-offset128` | Same Cow retirement; two original IAL notes submit 6,717 and 3,867 PCM frames. This is a bounded cancellation/next-output control, not an acoustic or whole-piece pass. |

Early `cow-target-bass-offset0` and `cow-target-mozart-offset0` trials trap during
their multi-contact navigation. Their final observed selection remains Cow, so
they do not establish arrival at Bass or Mozart. The separate uninstrumented
`cow-cuckoo-dwell2000` control retains native START15714, CONTROL15746,
STOP15912, RELEASE15944 and cleanup15953; it has different event placement and
does not replace either failing boundary above.

## Shared SEQ setup evidence

The source-stable intermediate production trials `final-v2-bass-bird-prestart`
and `final-v2-bird-bass-prestart` exposed two remaining input assumptions in
the new shared guard. Both used the compatible reset-derived
`final-v2-fresh-sounds/sounds.ppst` checkpoint and physical contacts; neither
enabled a diagnostic admission. They are failed candidate evidence, not final
playback passes. Their `switch-evidence.json` SHA-256 values are respectively
`4459a653c904f4acc050230c395da69d44183cd361bb2350705706d37c1358ae`
and `ea1d58a95a1faf942307bf123ff6c17a77e35399626b956159389266ec505cfe`.

At native initial setup `03CD85E4`, both trials retain original Bass descriptor
`23a3a39001010002ffff0100`; the live parser descriptor's repeat byte is already
zero. Their scalar is 2367. At phase 15505, the first trial's original setup
body has bytes `00,3F,00,7F` at offsets 10..13, while the second trial at phase
17347 has `00,00,00,00`. Requiring the VOX setup's zero parameter bytes for
every encoded format rejects the genuine first SEQ request. The guard must
bind the original supplied SEQ parameters without replacing them with zeroes.

Both native file-reader buffers contain exactly 830 bytes with flags zero.
Their SHA-256 is
`05bbaeeaf9c07d20983e0b42bfca5cc093ee2fd2d90b6403fa8333966c29a511`.
Byte comparison against the authentic resource plan establishes that the buffer
is exactly `plan.source_body`: the 416-byte section repeated twice, omitting the
intermediate `01FE`, as the existing firmware decoder specifies. It is neither
the 450-byte original resource nor a single 416-byte section. Comparing its
length or prefix only with `section_data` therefore rejects genuine expanded
sequence data. This finding establishes the shared reader input; it does not
change sequence bytes, repeat count or playback timebase.

The first trial traps before its Bass cancellation callback. The second retires
Bird through its real pre-START RELEASE and signed cleanup, then traps at the
replacement Bass setup. Neither submits PCM before its trap. The measurements
justify admitting original shared-file semantics, with no ringtone-name
condition or acoustic correction.

## Repair and validation status

The repair uses an OT-local shared file-request cancellation witness for the
VOX and SEQ endpoints. It retains the genuine pending descriptor, original
setup/cancel/queue provenance and one-use transport reservation. Completion
retires only that cancelled pending request and leaves the separate startup
history intact. A never-started
request creates no START, CONTROL, DATA, STOP, ready/completion RX or PCM.

The implementation introduces
[`file_sound_prestart.py`](../../../src/ot715/file_sound_prestart.py), policy
`ot715-native-file-cancellation-v2`, shared by both file endpoints. Its code
retains an admitted original descriptor, source/read bounds, empty-ring
allocation, request ID, setup/callback stack, clock/action context and normal
lifecycle-counter baseline. A distinct cancellation/release counter pair tracks
the never-started request; a genuine START discards an unused setup witness.
Its reserved RELEASE retains exact mailbox/source ownership through scratch
reuse and has the existing two-board-tick transport deadline. The repair
also retains the original subsequent event1918 signed parameter copy and its
five-word CLEANUP in a separate queue-token owner. The old cancellation can be
retired only after that genuine cleanup completes; ordinary file cleanup keeps
its original owner after the next START. The repair adds a save-state policy
identity because older idle endpoint graphs cannot reconstruct this missing
pending-request provenance.

The separate state2 guard in
[`file_sound_precontrol.py`](../../../src/ot715/file_sound_precontrol.py)
retains a real, already delivered START whose original callback cancels before
CONTROL. It counts a completed native signed cleanup as
`discarded_before_control`, keeping the actual START history while excluding
that abandoned request from later CONTROL/STOP/RELEASE accounting. It creates
no extra DSP request, PCM, RX or clock-release response. The intended retirement
is validated by the source-stable production state2 trial above.

The source-stable pre-START cross-format controls now also pass, with no
diagnostic admissions. Both use the fresh checkpoint identified above and end
after genuine physical C cancellation with both file endpoints idle, no pending
mailbox transfer or output error, and startup STOP/RELEASE history still 1/1.

| Production trial | Measured source retirement | Measured successor and final cleanup |
| --- | --- | --- |
| `final-stable-bass-bird-prestart` | Bass has zero START/CONTROL/DATA/STOP; one separate pre-START cancellation, RELEASE and signed cleanup. | Bird has one START/CONTROL, 119 DATA records and 119 accepted nonzero PCM submissions totalling 52,479 samples; actual C STOP/RELEASE/cancellation/normal cleanup are one each. |
| `final-stable-bird-bass-prestart` | Bird has zero START/CONTROL/DATA/STOP; one separate pre-START cancellation, RELEASE and signed cleanup. | Bass has one START/CONTROL, 60 DATA records and one accepted nonzero PCM submission of 378,290 samples; actual C STOP/RELEASE/cancellation/normal cleanup are one each. Its pending scheduled playback reply is cancelled, with zero B7/ACK. |

The first trial's `switch-evidence.json` and `native-audio-events.json` SHA-256
are `c1dccfa27c8407379173db916ea00650c1b4588956fb6a3b425f639f8bc749ae`
and `03d99f414d20ac2620c14c83f6e03ec876264f888102a5d2cbd7085949be0f2d`.
The second's are
`a7402d5e322f466baacc195e2ef26894b1e9b4367068949153d7ea4c105855d7`
and `9238f5ba9bf714462e83bb10b1cc1605c4c192dcb39899594b9c932474736a33`.
Both report `source_changed_during_run=false`. Submitted complete SEQ-plan PCM
does not mean its cancelled preview played to completion. These are bounded
output/cancellation passes, not acoustic or natural-completion passes.

The source-stable intermediate trials `final-stable-bass-bird-state2` and
`final-stable-bird-bass-state2` establish why that separate check is needed.
Each source contributes one real START, then original state2 cancellation and
one completed signed cleanup, with zero CONTROL/DATA/STOP/RELEASE. The next
format's genuine START reaches the mailbox, but the former format still holds
its native clock flag. Both original file flags and the radio flag are one
(`010101`), and the real sound-client count is three. The earlier START guard
rejects this native state before successor PCM. Their `switch-evidence.json`
SHA-256 values are respectively
`4e6907029ba6d66fad1a4b4e40bc47ede4e249bf480d2ecd15c6bb7c9e1c330f`
and `52dea9cbbdda43daa1a54354b8b6c59752a2f590f2755b425186cb9be6a7829e`.

The shared clock matcher therefore requires a completed, validated retirement
token from each endpoint whose extra native file flag remains set. It checks
the exact native flags and their count, including the original pre-decrement
client-release boundary. It writes no flags, count or clock state and queues no
replacement release. This preserves the measured native lease instead of
loosening the guard for arbitrary client counts. The final direct cross-format
replays below verify that ownership with the production guard and no diagnostic
admissions. Each retains `source_changed_during_run=false` and
`diagnostic_script_changed_during_run=false`, uses the same fresh checkpoint,
switches at offset zero after observing the source START, advances 6,000 board
phases after the target contact, then closes the menu with physical C.

| Production trial | Measured source retirement | Measured successor and final cleanup |
| --- | --- | --- |
| `final-clock-bass-bird-state2` | Bass has one real START, one discarded-before-CONTROL request and one signed cleanup; CONTROL/DATA/STOP/RELEASE and pre-START counters remain zero. | Original Bird START at phase 17418 is accepted with native flags `010101` and client count three. Bird has one START/CONTROL, 118 DATA records and 118 accepted nonzero PCM submissions totalling 52,038 frames. Actual C STOP/RELEASE/cancellation/normal cleanup are one each. |
| `final-clock-bird-bass-state2` | Bird has one real START, one discarded-before-CONTROL request and one signed cleanup; CONTROL/DATA/STOP/RELEASE and pre-START counters remain zero. | Original Bass START at phase 17442 is accepted with native flags `010101` and client count three. Bass has one START/CONTROL, 60 DATA records and one accepted nonzero PCM submission of 378,290 frames. Actual C STOP/RELEASE/cancellation/normal cleanup are one each; the scheduled playback reply is cancelled with zero B7/ACK. |

Their `switch-evidence.json` SHA-256 values are, in table order,
`6b7228844e48e0df982893057ac26cf80f33946ecaf0a743a297275c2317a80a`
and `c06390ea14a918ef734bd6b8450d2fe48b166036b7e0428d754baea21db0b86f`.
Their `native-audio-events.json` SHA-256 values are
`338ec2e59d63174c109e6b146942a61c5fd1657985897f26348895bd5b0d1646`
and `8c5ca7e4144e9387fdb22e6ca32ba76d19c0a48920b12a437033d728c61d6abc`.
Both finish with both file endpoints idle, no pending mailbox transfer or queued
cleanup, no output error, and startup STOP/RELEASE history 1/1. The original retired
format's native clock flag remains: `000101` for Bass -> Bird and `010001`
for Bird -> Bass, with native client count two. The adapter preserves that
measured state; it does not manufacture a final native decrement. These are
bounded successor-output and C-cancellation passes, not whole-preview or
acoustic passes.

The additional current-source `final-frozen-cow96-cuckoo0-frog` trial chains
the two boundaries: Cow is discarded after START, Cuckoo is then cancelled
before START, and Foghorn produces 147 accepted nonzero PCM submissions totalling
64,827 frames. The directory's historical `frog` suffix is retained; the actual
native selection is `Foghorn.VOX`, catalogue index 38 and encoded source
`90A3A328`. Physical C produces Foghorn's real STOP/RELEASE/cancellation and
ordinary cleanup. Final VOX history contains two real STARTs, one discarded
before CONTROL, one CONTROL/STOP/RELEASE/cancellation, two normal cleanups and
one separate pre-START cancellation/RELEASE/cleanup. Both file endpoints are
idle and native flags/count return to `000001`/one. The run has unchanged
source and diagnostic script, with no diagnostic admission. Its evidence/audio
JSON SHA-256 values are
`92b4ae6ce8b090953ce9f6df9f8566f180062ec9792767963ddc80d8cc0ad9cc`
and `9560a3d730e5272c084bf9c369c02a8d7ae1f0787f685f93f1a66e7a48e9515c`.

This copied-snapshot capture also separates parameter preparation from DSP
transport ownership. Cuckoo's real RELEASE HEADER is accepted at phase 17592.
At phase 17593 original signed-parameter producer `03C029E2` and successful
queue-copy return `03C0461E` execute while RELEASE is still active, due at
17594; staged words still contain only the four RELEASE halfwords. The genuine
five-word CLEANUP HEADER arrives at 17601, after RELEASE delivery. Retaining
this original parameter copy must therefore not require prior RELEASE
completion, while reserving CLEANUP still requires that delivery. This is no
evidence of simultaneous DSP WINDOW staging. Driver request ID two is distinct
from the native cancellation argument one: original `03CD8E28` uses literal
pointer `03CD8EC8 = 03098739`, reads the enabled byte at `03CD8E3A`, notifies at
`03CD8E3C`, then clears it at `03CD8E42`. The cancellation argument is not a
substitute for the retained request ID.

The two final cross-format trials and repeated trial record current helper
SHA-256 values `600e1cc755b0ec46d313a345c75142450b5ccf32074cad68516325acb88614bc`
for `file_sound_prestart.py` and
`257056b77c8c231399e235c05006c5b2884ec6ee817d81f15f17cc325292ea26`
for `file_sound_precontrol.py`. Their shared diagnostic script SHA-256 is
`ec3ec7b1ef80f84209b8e7f76b3bafac0dc020a3211afda407756e70f375a023`.
Full executing-source maps remain in each evidence JSON, because a revision ID
alone does not distinguish these uncommitted validation epochs.

A separate earlier-source natural-completion control,
`final-stable-cow0-cuckoo-completion`, has unchanged source/script within its
run. Cow contributes one genuine pre-START cancellation/RELEASE/signed cleanup;
Cuckoo reaches EOF with 756 accepted nonzero PCM submissions totalling 333,396
frames, one START/CONTROL/STOP/RELEASE/ordinary cleanup, zero cancellations and
final idle state. Its evidence/audio JSON SHA-256 values are
`c62d72da5103650a2ae33bc5eb5d78c582c058f60305c8610eb20397203e0a3a`
and `b34596a762b2c73adfd7f6fe58279222d3587e8514db98d93ca3e92e37af8d14`.
It predates the final shared clock matcher and parameter-pipeline changes:
its pre-START/pre-CONTROL helper hashes are respectively
`60ba990af12e12169128d39965776c2bc1bf4bc66fe7d3cbc09e2c3a8fa00cd2`
and `fb41bb6fdc2d570cbea7b41baf37f1b57046de7028f6ea14be0d9cb1715e37ce`.
This preserves a measured natural EOF control without relabelling it as a full
natural-completion rerun of the final source.

The final source-stable pre-START component selection runs
[`test_ot715_file_sound_prestart.py`](../../../tests/test_ot715_file_sound_prestart.py):
**250 passed, zero skipped/failed/errors**, in 284.65 seconds. The retained
`prestart-component-validation-final.json`, `.log` and `.xml` identify the
external image, exact command and before/after source/test hashes. It covers
original cancellation instructions, exact delayed RELEASE/CLEANUP ownership,
request/argument separation, native source-body bounds, shared retired clocks,
ordinary lifecycle continuation and both archive formats during staged/active
transfers and pending parameter preparation. Negative cases include forged
typed mailbox/state data, missing retirement tokens and modified native code or
saved code caches; rejected loads preserve the live phone. These arranged
component boundary fixtures are distinct from the physical menu continuations
above. Historical 192/225-case results preceded the final changes and are not
the final validation count.

The final pre-CONTROL component selection,
[`test_ot715_file_sound_precontrol.py`](../../../tests/test_ot715_file_sound_precontrol.py),
has **168 passed, zero skipped/failed/errors**, in 165.85 seconds, retained in
`precontrol-final-component-tests.log`. It covers genuine state2 retirement,
normal cleanup history, subsequent START/ring replacement, strict foreign-clock
ownership and malformed or missing saved tokens. These results are separate
test selections; their counts do not assert disjoint coverage.

Additional current-source physical controls retain the neighboring boundaries.
`final-frozen-cow32-cuckoo` and `final-frozen-cow64-cuckoo` each deliver Cow's
real pre-START RELEASE/signed cleanup, then 32 accepted nonzero Cuckoo PCM
submissions totalling 14,112 frames and actual C STOP/RELEASE/cleanup. Their
evidence JSON hashes are
`cb195ee2c47be7eab5eae7467626cd655a0440f91b834c5bc2e9f15403a4dc93`
and `ddfc84b6132eb1c7ec407f2531979887c9d9ca56e72fadbb11a8dcbefcf65e60`;
their audio JSON hashes are
`3c3059eec1476467a15232449084896805d1d7bd6ed04190932cb44e5bdfc42d`
and `2c2a34f363c88b7f6450a6e4532f966126c7026e708f3c20feb7bc7c5c0c8596`.
The existing controlled boundary `final-frozen-cow128-bass` retires Cow with
one actual START/CONTROL/STOP/RELEASE/normal cleanup, admits Bass's real
START/CONTROL/60 DATA records and accepted nonzero 378,290-frame PCM, then
cancels Bass with physical C and its real STOP/RELEASE/normal cleanup. Its
evidence/audio hashes are
`609b6ba6816009b0799ca84ab8e2dc30bccf192d7e64098532818936516fc86c`
and `34f996b4ab84a0922b721a9205d01877bb411bb7070c60f441c8b49ddff66fef`.
All three have unchanged source/script, no diagnostic admissions, both file
endpoints idle and no output error. They are bounded cancellation controls.

The final native matrix also covers same-format SEQ replacement and a successor
using the independent original IAL tone path. Actual names below come from the
native selected catalogue and descriptors. The preserved
`final-frozen-galop-beethoven-state2` directory is historically misnamed: its
source is Circus.SEQ (index 24) and successor Vivaldi.SEQ (index 23); neither
directory word is a native asset identity.

| Production trial and actual path | Measured result |
| --- | --- |
| `final-frozen-galop-beethoven-state2`: Circus.SEQ -> Vivaldi.SEQ | Circus contributes one real START discarded before CONTROL and its signed cleanup. Vivaldi has real START/CONTROL, 43 DATA records and one accepted nonzero 462,771-frame PCM submission. Physical C produces its STOP/RELEASE/cancellation/normal cleanup; total SEQ STARTs/normal cleanups are two each, with one discarded START. |
| `final-frozen-cow128-mozart`: Cow.VOX -> Mozart.IAL | Cow's controlled request has one real STOP/RELEASE/normal cleanup. Mozart (index 22) has one IAL start, three notes and three rests; all six PCM submissions are accepted, totalling 25,849 frames, with three nonzero note submissions and three zero-valued rests. Physical C produces one IAL cancellation/disable, leaving it inactive. |
| `final-frozen-vivaldi-mozart-state2`: Vivaldi.SEQ -> Mozart.IAL | Vivaldi has one real START discarded before CONTROL and one signed cleanup, with zero CONTROL/DATA/STOP/RELEASE. Mozart has the same three note/three rest submissions and physical C cancellation/disable as the controlled VOX-to-IAL control. |

These three have unchanged source/script, no diagnostic admissions, idle file
endpoints and no output error. The two controlled/same-format controls finish
with native clock flags/count `000001`/one. The SEQ-to-IAL state2 control retains
the original SEQ lease, flags/count `000101`/two, without inventing its release.
The IAL rests are requested silence, not missing rendered notes. These are
bounded lifecycle/output controls, not complete pieces or acoustic matches.
In table order their evidence JSON SHA-256 values are
`866e280bbd6efcac63eed36808d0db2829c0605611cc30e111a0210548661e19`,
`019c9a85e2a95cae5949ab53d9cd7a04585dccbef55b1cbb61414d4071664117`
and `28db7a3573b5a905c2d3b98a971e64a20f57f2700082e946e7aed27b63351afd`;
their audio JSON hashes are
`7d3ab1702118d0d62c03de486d1f794fcf1f2868226f175df0788f1e117e5b2e`,
`f0ae8efab5638c574a66bf7ceb0a9b970b90a47942884743051b45bde96cad53`
and `e454dfa9ef88831c967b53ab2952a05219539992f7d0917dffc27f15eaed9343`.
The evidence-local `final-v2-production-matrix.json` (schema 2) retains the
complete native matrix, source identities, file/IAL counters and separate
historical failures. Its artifact names do not override actual catalogue names.

The final broader endpoint/clock/C selection has **508 passed, zero
skipped/failed/errors**, in 391.87 seconds (`final-clock-regressions.log`). It
covers VOX/SEQ stream and cleanup, activation/client clocks, generated key
wake/release and archives, C sound and archives, host cancellation and the
preview observer. The final shared/LG/UI selection has **383 passed, zero
skipped/failed/errors**, in 7.73 seconds (`final-shared-regressions.log`), with
an external LG image supplied through `W5200_FIRMWARE`. It covers device and
CPU definitions, runtime self-test, GPIO, host UI/actions/rotation/notices/fonts,
emulation UI, AT adapters/UI and startup UI. These are actual completed
selections, not proposed checks. The earlier 875-case broad protected run
predates the final shared-clock changes; the final selections above supplement
that earlier validation. The historical 254-case shared selection had two
skips and is not relabelled as a 256-case pass.

The final fresh-boot C regression,
`final-native-c-menu-repeat/report.json`, SHA-256
`acd71ed2c69ad9b2e44edf789b768073993e3fd4fb03a373ecf78b4d0898e788`,
starts at original PC zero with `cold_reset=true`, then uses physical menu/C
contacts. Two cues naturally complete, each with 2,999 PCM frames at 22,050 Hz
(136.009 ms) and the established native playback deadline of 139 ticks. All
twelve cue checks are true for each cue. Actual START/CONTROL/DATA/B7/ACK/STOP/
RELEASE/normal-cleanup counts reach two, cancellations remain zero, and the
endpoint is idle. The report has `success=true`, `source_unchanged=true`, no
failure, no native fatal self-branch and no native power-off. This is a current
fresh initialization and completion regression, separate from the file-preview
checkpoint continuations and the acoustic C-button source. No synthesis
coefficient was changed for this transport repair.

## Reproduction and retained artifacts

The evidence-local helper is
`artifacts/devices/alcatel-ot715/preview-switch-20261008/probe_switch.py`.
Its historical baseline-capture SHA-256 is
`a79bcb201998aadbbdbaf71b37b3fb99483bdccb54f1bbc6ecd09d60241b4f74`.
It uses the external image and Sounds checkpoint paths documented above; inspect
those inputs before rerunning and use a new output directory. The exact trial
arguments were:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot715/preview-switch-20261008/probe_switch.py `
  --source-index 36 --trigger preview --offset 0 --target-steps 1 `
  --settle 2600 --timeout 100 `
  --output artifacts/devices/alcatel-ot715/preview-switch-20261008/cow-cuckoo-repeat-new
```

This diagnostic reaches the historical failure on the baseline source. A
repair run must retain its own source identity, descriptor/command witnesses,
actual completion/cancellation counters and final idle/error state. Checkpoints
incompatible with the repair policy must be regenerated through the original
boot/menu route; never rewrite archive ownership to make a run proceed.

The committed native preview tool also accepts a source-matched switch plan.
The following command starts from the original boot/menu route with a fresh
output path. It is a reproduction instruction; the measured continuations above
retain their separate checkpoint identities. The tool requires a new preview request
after the final selection contact, matching the selected original encoded
source. Its `switch_trigger` records the event's native time and the returned
board boundary `observed_at`; the additional offset starts at that boundary.
Retain both values and the later physical-contact times instead of treating the
observation delay as an instantaneous guest switch:

```powershell
$firmware='C:\Projects\w5200emu\dist\w5200emu-release\___103_KK188451 (BF51G-1CALCN1).dat'
.\.venv\Scripts\python.exe scripts/render_ot715_ringtone_probe.py native $firmware `
  --output artifacts/devices/alcatel-ot715/preview-switch-20261008/reproduce-cow-cuckoo-new `
  --selection-steps 11,1 --switch-on-preview --switch-offset-phases 0 `
  --dwell-phases 6000 --close-menu --timeout 600

$switchRoot='artifacts/devices/alcatel-ot715/preview-switch-20261008'
.\.venv\Scripts\python.exe "$switchRoot/probe_switch.py" `
  --checkpoint "$switchRoot/final-v2-fresh-sounds/sounds.ppst" `
  --source-index 33 --target-steps 1 --trigger start --offset 0 `
  --settle 6000 --max-quanta 22000 --timeout 300 --close-menu `
  --output "$switchRoot/reproduce-bass-bird-state2-new"
.\.venv\Scripts\python.exe "$switchRoot/probe_switch.py" `
  --checkpoint "$switchRoot/final-v2-fresh-sounds/sounds.ppst" `
  --source-index 34 --target-steps -1 --trigger start --offset 0 `
  --settle 6000 --max-quanta 22000 --timeout 300 --close-menu `
  --output "$switchRoot/reproduce-bird-bass-state2-new"

$env:OT715_FIRMWARE=$firmware
$env:W5200_FIRMWARE=$firmware
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m pytest -q tests/test_ot715_file_sound_prestart.py `
  tests/test_ot715_file_sound_precontrol.py `
  --maxfail=2 -p no:faulthandler
.\.venv\Scripts\python.exe -m pytest tests/test_ot715_vox_stream.py `
  tests/test_ot715_vox_cleanup.py tests/test_ot715_melody_stream.py `
  tests/test_ot715_vox_clock.py tests/test_ot715_activation_clock.py `
  tests/test_ot715_key_sound_wake_release.py tests/test_ot715_key_sound_state.py `
  tests/test_ot715_c_sound.py tests/test_ot715_c_sound_state.py `
  tests/test_ot715_host_sound_cancel.py tests/test_ot715_preview_probe.py `
  -q --maxfail=2 -p no:faulthandler
.\.venv\Scripts\python.exe scripts/trace_ot715_c_sound.py $firmware `
  --context menu --hold-quanta 1200 --release-on-cue-retirement --repeat 2 `
  --max-quanta 30000 --timeout 600 `
  --output "$switchRoot/reproduce-native-c-menu-repeat-new"
```

`switch-evidence.json`, `report.json`, `checkpoints.json` and `trace.jsonl` retain
the original time, source, native-context and command evidence. Screenshots are
display derivatives and can lag the native selection record; the mapped native
selection and descriptor are the identity evidence used above. Failure RAM,
low-memory dumps, checkpoint, NVRAM, firmware and host audio stay outside commits.
