# Native Star contact changes no-SIM standby into the number editor

## Accepted scope

**CONFIRMED runtime:** both an internal headless matrix-contact7 press/release
and the user's on-screen Star button in the normal shared window cause native
MMI dispatch and a visible firmware-generated UI transition.
No-SIM standby screen36E5 becomes number-entry screen36ED and renders `*`.
The emulator supplies neither a replacement UI nor a direct MMI callback.
Physical keyboard-scancode acceptance remains **OPEN**. The shared-window
capture establishes the clickable host keypad; it has no raw keyboard events.

The completed normal-profile fresh-reset run confirms this chain with identical
start/end source hashes, no host-model upgrades, no guest patches and no reused
NVRAM. Earlier controlled continuations and the first failed reset remain
recorded below; their different native scheduling order is preserved.

## Shared-window and warm-state acceptance

The actual `shared-ui-normal-warm-20261103` run loads the genuine NoSIM archive
through the normal CLI and shared window. The user holds and releases its Star
button, confirms that `*` appears and closes normally. Result is `window_closed`,
with no error. Contact7 down/up precedes native code18 dispatch through08027EC1
at196,923,493 admissions and the editor's replay through08065C6D at197,745,552.
The latter is firmware-generated replay, not a separately proved release
callback. Screen36ED, native UTF-16 buffer735C, RAM framebuffer, RGB565 and PNG
all agree on the visible Star in frame19. Canvas SHA256:
`a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a`.
Diagnostic SHA256:
`e60be10c829e739ae1763846c1bebe897493341449638844d6c79695283a297d`.

The fresh keytone request's native Sleep2 advances kernel1659→1661 and device
328271114→328590833; the loader is not presenting a previously completed key
transition. There are zero raw keyboard-scancode records. Later contacts enter
the native queue, but produce no additional MMI dispatch behind the second
playing-stop wait. Final queue consumer/producer is03/10, matrix released,
and media state3/stopflag1. The original seven-stop and first-keytone budgets
stay spent. No later completion, general key coverage or SIM-present Home is
inferred. Three configured capture checks pass with zero skips.

Separately, the current-source cold run
`cold-unified-nosim-state-v2-20261103` creates a complete standby archive from
reset in448.307534s. Warm load takes1.701502s. Original and restored phones
match all18,041 guest graph nodes, CPU banks, RAM/NOR, clocks and meter phase.
Both internal-Star continuations reach the same frame19 at196,608,230 admissions
and match all18,232 guest nodes again. Three configured real-archive/native
continuation checks and five complete-run acceptance checks pass with zero
skips. See [save-state evidence and operating instructions](save-states.md).
The copied baseline frame8 is identified by the external baseline-copy
amendment; it is the cold CLI's actual last-frame raw image, not reconstructed
pixels. All execution-source start/end identities match.

## Complete normal-profile reset acceptance

External run:
`%LOCALAPPDATA%\w5200emu\ot208\runs\source-cold-native-star-final-20261103`.
The external ALNL1 firmware hash is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The probe exits0 with result `headless_native_star_visible`, no error,
196,608,230 instruction admissions,10,293 run admissions and19 native frames.
Elapsed time is508.507s on the recorded host, not a physical handset timing claim.

| Confirmed native observation | Complete-run value |
| --- | --- |
| Internal Star press after verified no-SIM key setup | CPU194613970, contact7, screen36E5 |
| Internal release after actual playing-stop commit | CPU195350121, PC080E90D0 |
| Fresh MCU playback request1 | H16 at08188108, continuous write ordinal35755, kernel995 |
| Actual Sleep2 return and approved start2 | kernel997; reply at device222350840 |
| First native MMI dispatch | CPU195388625, code18, kind1, handler08027EC1 |
| Native editor replay | CPU196210684, code18, kind0, handler08065C6D |
| Visible native Star redraw | CPU196608230, frame19, screen36ED/36ED, buffer735C starts2A000000 |

This run takes the pending-FF order: its original FF remains intact, native
gain44 and one second FF execute during the wait, and no partial1C, queued0 or
thirdFF history is created. The independent record keeps mask1F known and
FFE0 unknown. Both opaque read/low2 owners remain unissued. See
[the distinct restart output](pending-ff-restart-output-evidence.md).

Exactly one initial playback reply, seven bounded stop notifications and the
approved single keytone idle0/start2 pair are spent. The authored playback
word remains1. No later input or successful physical DSP result is supplied.

The final framebuffer matches the saved native RAM buffer byte for byte.
It differs from the standby baseline at1632 pixels; the white editor body
contains64 dark glyph pixels bounded by `[110,88,121,99]`.
RGB SHA256 is `1ae677e82fd4eb5d885b095747dead75f05bb421eea145427873b08f0f49c024`;
RGB565/native/canvas SHA256 is
`a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a`.

| Complete external file | SHA256 |
| --- | --- |
| `source-manifest.json` | `c3c3a4769a346729dc884685ccf6bd83ebdcbc2fb862ee60e25295dfd254db14` |
| `diagnostic.json` | `3004dc142cea0a4a076e3d8c61bef55200bf040327b06b23085f0611cdf130e8` |

Five configured acceptance checks in
`tests/test_ot208_source_cold_star_acceptance.py` pass with zero skips. They
verify the external firmware, current source/native-helper identities, all49
saved-file hashes, actual contact/release provenance and native dispatch chain,
native framebuffer/text state, finite input provenance and preserved pending-FF
histories. Set `OT208_UNLOCKED_FIRMWARE` to the external
package and `OT208_SOURCE_COLD_STAR_CAPTURE` to this complete run directory
before running that file. An unset input skips; it is not a pass.

Physical F3 acceptance is still OPEN; use the
[manual physical-key procedure](physical-star-acceptance.md). No-SIM standby
and the internal Star transition do not establish SIM-present Home, persistent
storage across launches, sound or later audio/peripheral compatibility.

## Window contact confirmation and rejected late F3 correlation

The normal CLI window run `physical-star-20261103-131613` independently renders
the same visible Star frame after window contact7, with actual native dispatches
at CPU196796336 and197618395. Its final RAM retains screen36ED/36ED and UTF-16
`*`. The user confirms seeing the glyph. No desktop/cursor/key automation was
used. Source identities sampled during startup and after exit match.

**Physical F3 causation is not accepted from this capture.** Trace lines425/435
record the first contact7 edges without a preceding host scancode. The native
dispatches and visible frame19 occur before the terminal assertion at line455.
Actual F3 scancode60 appears only at lines460/462, while the CPU is already
stopped. Those late host events cannot be joined to the earlier native event or
frame. The initial contact's input device is UNKNOWN in this trace; a mouse
contact is consistent with the window code. The recorded user observation does
not override that chronological limitation.

Two subsequent contact21 pairs precede a second playing-stop timeout in native
`jsmf.c` line2019. See [the actual timeout evidence](second-playing-stop-timeout-evidence.md).
The first seven approved stop inputs remain spent; no further reply is supplied.
The CLI preserves its frozen firmware frame and continues polling its stopped
window, so its trace can contain later host input beyond the saved diagnostic.
Any physical-key acceptance check must require the host edge to precede its new
native dispatch and visible redraw within live CPU execution.

| External saved file | SHA256 |
| --- | --- |
| `diagnostic.json` | `ad6543150271dfc985741d73a94b65cc6bf2500d12e284cbdcff74901efd0d94` |
| `trace.jsonl` | `d6701c505f3db55d5b07169330a82174766c6f22637551170f5155b35f73288f` |
| `physical-review.json` | `8481712a0ad3cdac4e30658bb40ac433b44fda14171d49bab1782468702b3c80` |

## Earlier controlled native chain

The startup melody stops through the approved seven-event policy and native
buffer cleanup/end handler. The subsequent Wood_mid request executes its
second coefficient/configuration setup. The separately approved idle0 is
consumed once, then the CPU writes actual request1 at ordinal35780 and reads
that authored1. During native Sleep2, the firmware performs its queued zero,
gain44 and third queuedFF outputs. Earlier records remain intact.

The actual Sleep2 returns at device222510834/kernel998. Its frame hash remains
`e6d4b05bf59aaf3f669a4ee0148976234745b83098a54cff463ef4977e6cab02`.
At222510841 the first subsequent poll consumes the one approved start2;
the authoritative MCU word remains1. No request age, wait return, eighth stop
event, DSP engine or physical playback is fabricated.

| Native observation | Evidence |
| --- | --- |
| First MMI dispatch | CPU195393952, code12hex/18decimal, kind1, handler08027EC1 at actual BLX0801F1B6 |
| New editor frame15 | CPU196215293, screen36ED,1543 pixels differ from prior standby |
| Editor replay dispatch | CPU196216011, same code, kind0, handler08065C6D |
| Inserted character | Native buffer735C begins UTF-16 `2A 00 00 00`; raw08065C74 supplies ASCII2A to the insertion routine |
| Visible completed redraw | Frame23 visibly contains `*`;1632 pixels differ from standby |

The second MMI dispatch is the editor's native replay of its stored triggering
key after drawing its category. These two dispatches must not be relabelled
as two independently proved hardware down/up callbacks. Matrix edges7true/false
are recorded separately; emulator code calls neither native handler.

## Code domains and corrected host bindings

Contact7 maps to driver0A through the native-installed matrix, then the
KeyInfo row0825361C maps it to MMI12hex. The editor's actual star-insertion
routine establishes its UI meaning. The old contact7/LSK inference skipped
this conversion and is superseded for the unlocked image.

[The complete composed mapping](unlocked-keypad-mapping.md) corrects the
unlocked host window. F3 now selects Star/contact7; F1 selects actual
LSK/contact18. The CLI selects the mapping explicitly by image variant.
Original-image defaults and the shelved native-logo support cap remain intact.

## Complete external captures

All paths below are under external run `cold-unlocked-wt-stop-observer-20261103`.

| Checkpoint | Diagnostic SHA256 |
| --- | --- |
| `third-analog-ff-to-first-native-key-callback-checkpoint` | `52a3f0fabf9302e060bb46ef4414ca878ac538d43997f3d272cfe57c3cb34c03` |
| `headless-native-key-first-changed-frame-checkpoint` | `336bb471e48d59c86b13f8b7cb00ee3b22841aa526e3045730ad2d97a03c6a9b0` |
| `headless-native-star-visible-frame-checkpoint` | `a9275326ff6914a4fa9c7abf7c594b4774fffc2c9bca94470853896b54bbad608` |

Each contains matching diagnostic/RAM/SRAM/trace, pending-owner sidecars and
source hashes. Standby RGB565 hash is
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`;
visible-star frame23 hash is
`a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a`.
Native source-buffer and projected-canvas hashes agree. Native current/previous
screen IDs712C6/712C8 are both36ED; no host screen state is substituted.

The final power/keytone/AFE union passes373 checks with zero skips. The
original normal-launch logo-cap regression passes separately. Unlocked and
original window mapping checks pass64 cases with zero skips using dummy SDL;
these simulated SDL tests do not establish physical keyboard acceptance.
No commits, staging, pushes or desktop automation occur under the user hold.

## Fresh-reset finding: analog cleanup can run later

The first full reset probe preserves complete external capture
`source-cold-native-star-20261103`, diagnostic SHA256
`d96ba874c2ca83bb66a9b65c2f2542aab6af709d12f9c1aa4a133d24bc4c96da`.
It passes every native no-SIM/key-setup guard, presses contact7 and releases
it after the genuinely committed playing-stop request. Seven approved stop
events complete, native state2 is observed, and the new Wood_mid request
arrives at the second FIR store, CPU195371858. No fresh keytone0/2 is spent.

**DISPROVED:** the prior analog read/low2 clear/queued-zero sequence is not
a native prerequisite of this second copy. At the fresh arrival the original
FF remains authored, both opaque owners are unissued, flag77 is still1 and
the register queue is1/1 with onlyFF. Every CPU register, the complete MED
frame, asset/handle and AM2/2 state match the controlled second-copy capture.
The old phase instead had flag77=0, queue2/1 and partial1C.

Raw dispatch080D977E skips the empty-queue refresh helper after consuming an
AM entry. Only a later idle visit performs that refresh and posts the separate
L1AUDIO work. Its execution order relative to the new MED invocation is not
fixed. No skipped operation may be marked complete to satisfy the model.

The second-copy owner now preserves a distinct immutable pending-FF proof;
the original partial1C path remains unchanged. Old65 plus fresh37 checks pass
102 cases without skips. Downstream binding and a retained development reset
then confirm the pending-FF configuration/operation/notification path and the
same approved idle0/request1/wait sequence. The first failed capture is
preserved; it is not reported as a successful reset-to-Star run.

That native wait produces a secondFF output with queue2/2 and no1C clear or
zero request. Its distinct record binds the current request/Sleep2/phase proof,
preserves the originalFF and keeps upper11 read bits unknown. The native wait
returns at kernel997 and uses the single approved start2 once. The controlled
continuation reaches a visibleStar frame19 atCPU196608232, with the same64
interior glyph pixels and1632 changed pixels as the earlier route. Capture
`source-cold-native-star-cached-20261103/pending-ff-restart-next-boundary-checkpoint`
has diagnostic SHA256
`c9ccd5b0a30f0acf72bc3b190902753bedf20c7cc4edae2bb897bc458f6067221`.
Its271-check restart/keytone/analog/dispatch union passes without skips.

This second controlled result includes labelled host-model upgrades. The
completed normal-profile reset above independently confirms the combined source.
Physical host-key acceptance remains open and no commits have been made.
