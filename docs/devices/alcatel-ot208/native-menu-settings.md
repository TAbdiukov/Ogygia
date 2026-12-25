# Native warm Home, menu and Settings

## FM Radio and power-off replay

**CONFIRMED.** From the TEST SIM main grid, OK on FM Radio renders
**Please plug in headset!** at native screen `2AFE`. The firmware's
own timer closes the prompt and restores the FM selection in screen
`0002` with the native ring drained at `0A/0A`. The run retains all
139 TEST SIM transactions. The external archives are
`native-sim-fm-entry-20261125/1-ok.ppst` and
`native-sim-fm-timeout-20261125/1-idle.ppst`.

Two released OK presses on the FM selection enter and dismiss the headset
prompt. From the cold TEST SIM path, the second press replaces a Wood tone
while the already consumed VoiceOn callback owns the authored H16 `13`.
An alternate timing reaches the same menu with ToneOn still pending at the
WT stop. Both paths preserve their actual AM queue baselines. Reopening
and dismissing the prompt again can consume one extra identical `13` in
the register ring while retaining the same VoiceOn. The saved pre-stop
replay verifies the single-entry advance and exact resulting ring contents.

Explicit Back and End reach the native keytone/programming path at
`080D97C4` before the prompt leaves. Inserting the virtual wired accessory
from the main grid instead reaches its actual queued FF store at
`080D8EAA`, with consumed register cursor 10/10 and AM cursor 9/9.
That native layout differs from the previously supported SOS editor
headset route. Tuner identity, station selection and audio remain
**UNKNOWN**. The startup FM policy still supplies only the evidenced
non-acknowledgment bit.

**CONFIRMED.** Restoring the established no-SIM
`native-virtual-power-off-20261104-061500/before-native-bbpu.ppst`
and resuming executes the original RTC BBPU halfword write and returns
`POWER_OFF`. A regression previously interpreted already sealed
programming records as live zeroes when the final AFE clear had run.
The restored validation checks the two live predecessor records against
the current zero while checking completed records against their own
historical operation word and VBI hashes.

**CONFIRMED.** Long End from native TEST SIM standby now reaches `POWER_OFF`.
The firmware frees the old player, plays and stops its shutdown resource,
deactivates the virtual SIM, and returns from its storage calls before the
RTC power-down command. See the [TEST SIM shutdown replay](virtual-rtc-power-off.md#test-sim-shutdown).

## TEST SIM menu traversal

**CONFIRMED.** Released matrix contacts traversed the following native routes
with all 139 TEST SIM transactions retained.

| Route | Native result | External replay |
| --- | --- | --- |
| Messages → Inbox | `Empty` notice at `2AFE`, then the native timeout returns to Messages `1740` | `native-sim-traverse-inbox-b`, `native-sim-traverse-inbox-back` |
| Messages → Create SMS | Native editor at `1743`. The 2 key enters `a`, Clear removes it and Back returns to Messages. | `native-sim-traverse-create-sms-direct`, `native-sim-traverse-sms-typing` |
| Games & Tools → Calculator | Entering `2 + 3` and confirming displays `5` at `14B6` | `native-sim-traverse-calc-use` |
| Settings → Display → Contrast | Left and Right update the indicator at `331E`. Back returns to Display at `3310` with the ring wrapped and drained at `00/00`. | `native-sim-traverse-contrast-edit` |
| Settings → Clock → Time/date | Native time/date fields and hour/minute editor draw | `native-sim-traverse-clock-time`, `native-sim-traverse-clock-edit` |
| Settings → Clock → Local city | `330F` becomes active before the first city-list frame. The firmware finishes sorting and draws the list with Amsterdam selected. Down and Back scroll the list and return to Clock. | `native-sim-traverse-local-city-settle`, `native-sim-traverse-local-city-return` |
| Standby or main grid → Directory | Both entry points open `03EB`. The grid route's Options action displays `The Dir. is empty!`. | `native-sim-traverse-directory-settle`, `native-sim-traverse-phonebook-options` |

**CONFIRMED.** Directory → Options from the cold TEST SIM standby can
dispatch the third Wood request with a zero halfword after MED message
`157A`. The producer at `0810B726` and dispatcher at `081B523A` use the
same halfword for the ID. The emulator retains both following bytes as
observed padding. Native Options draws at `03ED` and the key ring drains.

The Messages test originally stopped at `080E90CE` on Down. The live `157A`
packet owned the same native Wood player, dispatcher frame and supported
payload as the first grid transition. Its audio epoch was 5. The assumption
that only epoch 4 could own this replacement is **DISPROVED**. The original
binary at `081B675C` calls the common stop before applying the new packet,
consistent with the supplied C's `sub_1B67A0`. The stop check now uses the
actual packet and preceding program. The full save still verifies the
captured request digest after the packet allocation has expired.

After dismissing the empty Inbox notice by timeout, Up and OK both request
another Wood replacement while the native VoiceOn output remains active. The
first stop uses the already consumed ordinary playback and the later VoiceOn
callback at AM cursor `14/14`. The next stop uses the actually completed
replacement playback at `16/16`. Each has seven separate bounded WT
notifications and an independent native cleanup, and both retain the same
authored `13` and four preceding analog shutdowns. The unknown upper eleven
bits remain confined to the existing native read path. The new SMS editor
renders with the ring drained at `10/10` and all 139 SIM exchanges retained.
The replay uses `OT208_SIM_INBOX_RETURN_STATE` pointing to
`native-sim-traverse-inbox-back/1-idle.ppst`.

The Down/OK replay from the same Messages archive reduced repeated audio
descriptor validations from 974 to 470. Both paths reached the same frame
hash, CPU admissions and device tick. The measurement counts validations
during the two key presses, excluding archive load and save.
Set `OT208_SIM_MESSAGES_STATE` to `native-sim-menu-messages-b/1-ok.ppst`
for the regression.

## Local TEST SIM main menu

**CONFIRMED.** From released TEST SIM standby, contact 15 (OK) opens the
firmware's main grid, initially highlighting **Messages**. Contact 16 (Up)
highlights **FM Radio** and contact 17 (Right) highlights **Games & Tools**.
The grid is native screen `0002`. The key ring drains after each action,
and all 139 local TEST SIM transfers and cleanups remain in the machine.

**CONFIRMED, 2026-11-28.** The first Up from a fresh NTS main menu could stop
at the native second-keytone H16 zero store at `080D8EAA`. In the reported
capture and a headless replay, MED's Sleep2 node `28124` still headed the
native timer list with the same two-tick wait. Its successor was `2F8A4`
instead of the older capture's `2F5DC`. Both entries are firmware
application timers. The unlocked timer insertion at `08101CEC` orders
entries by their remaining delta and updates both links. The locked
decompiler's `sub_28181C` timer constructor corroborates the `TIME` owner
signature and timer-node fields.

The zero store and following FF store now accept the observed `2F8A4`
neighbor when its native timer owner, active MED head, reciprocal links and
live insertion code agree. The zero and FF still require the original
Sleep2 kernel tick and the immediately following tick, respectively. Both
writes are produced by the CPU. The existing low-five-bit authority and
per-request audio input budgets apply.

Replaying Up immediately and after an idle delay from
`ot208-ok-user-stop-20261126/replay-ok-render/state.ppst` rendered the FM
selection with native key code 12 and released ring `04/04`. The frame's
RGB565 SHA-256 is
`bb545fd157b22a9117ffb6a4e1b42830f2b8c1088d73a9eef89c040ed1c38f16`.
Set `OT208_COLD_MENU_UP_STATE` to that external archive for the regression.
The crash capture and replay evidence are under `research/ot208-menu-up-20261128/`.

Down from FM Radio exercised the next queued zero and FF in the third
keytone. The [earlier cycle3 capture](keytone-cycle3-initial-zero.md) has an
application timer at the head with delta 2 and MED immediately after it with
delta 0. The reported menu crash and the headless control both have MED at
the head with delta 2 and application timer `2F8A4` immediately after it.
Both arrangements are produced by the same native insertion routine.
The cycle3 guard now accepts the observed head arrangement with the same
embedded MED owner, kernel timer count, reciprocal links, TIME signature and
live code checks. The zero, FF and Sleep2 return keep their separate
request and clock checks.

Two Down replays from the FM selection reached the native Messages highlight
with callback code 13 and a released ring at `06/06`. The configured menu
regression follows both Up and Down and restores the resulting save.
Evidence is under `research/ot208-cycle3-ui-20261128/`.

OK from Messages opens screen `1740`, frame 77, with Create SMS, Inbox,
Sent, Drafts and Templates. OK from Games & Tools opens screen `138A`,
frame 87, with Games, Organizer, Stopwatch, Calculator and Converter.
Both captures have changed LCD pixels and a released, drained key ring.
The C's `sub_1547C` also passes `138A` to its original list builder.

| External archive | Ring | SHA256 |
| --- | --- | --- |
| `native-sim-menu-messages-b/1-ok.ppst` | `08/08` | `19dc61d372886c4d6cb0dede812031a9c583eaeee18806c1c4c223cf0211983e` |
| `native-sim-menu-games-b/1-ok.ppst` | `0C/0C` | `bcdd60e1c203839298b0ffad7058b89d0c2d1772066daa6562bd6c9719dabc07` |

OK on Games renders the native list **F1 Race**, **Copter**, **Game settings**
at screen `B05E`, frame 91. The released ring is `0E/0E` and the 139 SIM
transactions remain intact. The full save `native-sim-games-list-d/1-ok.ppst`
has SHA256 `eaff1a3e2754939206ac2629ad89dfdf25144773ee7f7fceac050327742dcdf9`.

The initial Games replay stopped at program 8's first FIR halfword store
at `080D97C4`. The actual MED allocation uses parameter `12820`, ILM `28078`,
registered player `127D8`, and the existing 36-byte play layout. The native
program executes FIR, MED configuration, AM enqueue and dequeue, and the
pending VBI request. At `080D8EAA` the firmware writes its own queued zero
and FF during the fresh Sleep2 request. The analog observer retains separate
per-request receipts for both halfword writes.

One Games save initially failed because the archive validator assumed stop 7
always came from the stop-by-string frame. The live Game request recorded
`27FE4`. The validator now uses the captured stop ABI and the retained
request digest. `OT208_SIM_GAMES_TOOLS_STATE` points to the external
Games & Tools archive for the regression.

At the next FIR store, the original MED transport owns the same type `157A`
with zero bytes at offsets `6..7`. The earlier request held `01 00` there.
The producer at `0810B726` stores its message ID as a halfword at offset 4.
The dispatcher at `081B523A` reads that same halfword. The supplied C's
`sub_1B7518` corroborates the write width and field offsets. The new proof
retains the complete 16-byte header and checks that it stays byte-identical
while the allocation remains owned. Routing and pointer checks still use
the declared fields.

## Native gameplay frames with the TEST SIM

**CONFIRMED.** The firmware renders the F1 Race and Copter menus with Start,
Best record and Help. Game settings opens the native Audio page with On and
Off. Starting either game switches to screen `B0C3` and executes an owned
MED `157C` stop through native state 2, the audio-off callback and its delayed
H16 zero store. The obsolete assumptions that `157C` belongs only to call
setup and that its parameter's final byte identifies a wired route are
**DISPROVED**. The six-byte local parameter ends in untouched padding, as
shown by the binary's sole payload store at `0810B8B4`. Copter observes `91`
in that byte. Its full value remains sealed as part of the packet receipt.
Another complete Copter entry, after using Game settings, reaches a native
`157C` ILM with `02 00` after the ID. The shared producer writes only the
message halfword, as with `157A`. The later play renders the same Copter
pixels in frame 127 and drains the ring at `02/02` after wrapping.

The selected `voice_audio_off_policy=virtual-game-start-idle` supplies one
virtual H16 zero at `080D8EE8`, after the saved game-start stop, the actual
queued write, the copied native frame and registered MMI task agree. The
firmware's comparison uses the whole word. The real write establishes only
`001F`, and physical readback of `FFE0` remains **UNKNOWN**. The following
AAFEON clear confines its own opaque upper 15 bits to the native clobber.
The strict profile stops at the full-word read. The selected policy supplies
no audio samples, physical DSP reply or further game input.

For an interactive launch with the local card, select `sim_policy=virtual-card`,
`sim_shutdown_policy=strict`, `sim_retry_policy=strict` and
`voice_audio_off_policy=virtual-game-start-idle`. The first game-start cleanup
is the scope of the idle input. Its receipt stays spent in a saved session.

| External archive | Native frame / ring | SHA256 |
| --- | --- | --- |
| `native-sim-f1-start-e/1-ok.ppst` | `97 / 12:12` | `a0081fc55e9100ac68b700a79a0a33354a21fb10ccd576c54b3b82a6ae172604` |
| `native-sim-copter-start-f/1-ok.ppst` | `100 / 14:14` | `e677b9ddb3344ae1cbd4d841f9d366018d83d9b586c192c72082dde29ecc63c8` |

Both captures retain all 139 local SIM transactions and DMA starts.
The full-state regressions use `OT208_SIM_F1_PLAY_STATE` and
`OT208_SIM_COPTER_PLAY_STATE` with the external unlocked image.

One held Left contact in F1 Race invokes `08022661`. The native code sets
the steering byte at `B7AF5`, then transfers frame 99 with the car moved
left. Release invokes `08022681`, clears the byte, and drains the ring at
`14/14`. The complete `native-sim-game-input-f1-b/released.ppst` save is
`b72382bffd206a075de5064d19986dc781cfaeaa70238471d3b4b41df84c5f4c`.
Set `OT208_SIM_F1_STEERING_STATE` to that archive for the callback regression.
From that save, RSK release invokes `08026B75` and returns to the native F1
Race menu. Frame 100 adds **Contin.** above Start, with ring `16/16`.

Copter with Audio On reaches the native DSP halfword read at `58000414`
even without an additional key. The control replay reaches the same read
before the native 5-down handler runs. The executable uses the whole value
to decide whether to assert. This waveform-start path remains diagnostic.

With **Audio Off**, Copter handles the native 5 control. From Game settings,
OK on the Audio field opens the radio selector, Up highlights Off, OK selects
it, and Done saves it. The native Done popup returns to Games. The firmware
stores `00` at `B2A71` and keeps that value after launching Copter. Compare the
C settings handler `sub_832BC` and its `loc_B2A70 + 1` assignment. Simply moving
Down from the original Audio field changes focus to Vibration.

The held 5 input runs `0808B5F9` and writes `01` at `D786`. The helicopter rises
by one pixel between the captured first and held frames. Release runs
`0808B651`, clears the control byte, and drains the wrapped ring at `04/04`.
The complete `native-sim-game-input-copter-off-a/released.ppst` save is
`7867a4580195ccd429bfa169542988f1264102e22220417d9279908c74b4fabc`.
Set `OT208_SIM_COPTER_CONTROL_STATE` to that archive for the callback regression.

The first grid key submits a fresh MED `157A` play while Wood_mid is already
active. The unlocked binary dispatch at `081B6760` enters the old-player stop
at `080E90CE`. The reference C's `sub_1B67A0` gives supporting dispatch
structure. The owned local parameters, original dispatch frame and preceding
program establish the stop's identity. The number-editor callback at `293E8`
is clear. Requiring it for every replacement play was a disproved hypothesis.
The drained analog queue is at `7/7` and its last retired slot contains zero.
The separate current analog receipt still establishes authored `FF` with mask
`001F`. The old slot grants no register read or hardware result.

The replay selects the existing interactive audio profile before the new
request. It then observes the original one-byte store and commit, and supplies
the existing finite seven-notification stop sequence. With the strict profile,
the same native request receives no notifications and reaches the original
state-2 timeout. Native event processing and LCD output remain guest work.

`OT208_SIM_MENU_GRID_STATE` points to the external
`native-sim-menu-ok-a/1-ok.ppst` for the fresh Up regression, alongside
`OT208_UNLOCKED_FIRMWARE`. Its SHA256 is
`8e6f41b57848851f24e7c91266630f3dd38f20f8526e95a307853db63595974d`.

## Second Up in the no-SIM options menu, 2026-11-28

A second Up in Menu-opties can leave MED at the head with delta 2 followed by
the `MMI_Base` application timer at `2F548`. The reported dump and a matched
headless replay have this layout at the third-keytone zero store. The previous
guard stopped at `080D8EAA` because it accepted only the `2F8A4` successor for
a MED head. The third-keytone guard now uses shared live timer validation for
both known successors.

The same saved state with the new guard executed the native zero and FF at
kernel ticks 1027 and 1028, then handled the Up release and rendered
Menu-opties with ring `06/06`. A delayed replay also passed with the
previously accepted MED delta-0 layout behind `MMI_Base`. The captures
are under `research/ot208-cycle3-followup-20261128/`. Set
`OT208_NO_SIM_SECOND_UP_STATE` to `approved/pre-second-up.ppst` there
for the native regression.

## Repeated zero digits without a SIM

**CONFIRMED.** The second-keytone capture on rapid `0` input stopped at the
native H16 write to `80500208` from `080D8EAA`. MED's pending `Sleep(2)`
timer was at `28124`. The original guard expected its own two-tick delta.
The reported dump instead has `MMI_Base` at the head with delta 2 and MED
immediately after it with delta 0. The current task remains IDLE and the MED
sleep is active. The original timer insertion at `08101CEC` compares and
subtracts earlier timer deltas before writing both neighboring links and the
remainder. A zero local delta in this layout does not indicate expiry.

Other captured input timings put MED first with `MMI_Base` next, or place
MED behind `MMI_Base` with deltas 1 and 1. In the last case the native
one-tick advance removes `MMI_Base` and leaves MED heading the list with delta
1 for the FF store. The second-keytone output guards verify the live head,
application and MED owners, linked timer nodes, kernel clock, and unchanged
native insertion code for these alternatives. The native zero and FF are
still separate writes and the prior request and wait histories still gate
the existing virtual start reply.

The headless regression uses the external `OT208_RAPID_ZERO_RUN` checkpoint
`after-first-matched.ppst` with `matched-settings.json` and
`OT208_UNLOCKED_FIRMWARE`. Three different input timings exercise all three
timer orders, drain the native key ring, and render `0000`. The framebuffer
SHA-256 is `3a79aa03b1d4918712993e61f374ed54a59cf336e53d1c71b72d15f171c50e2b`.

## Confirmed runtime route, 2026-11-04

The external unlocked firmware renders its original **Menu-opties** list and
**Instellingen** page through internal matrix contacts. These runs use the
immutable checked source tree23c6f6b, whose production code is committed in
fdb5e2e. No guest memory, UI callback, screen ID or frame is written by the
host. There is no cursor, focus or OS-key automation. This is further native
UI evidence, separate from physical shared-keyboard acceptance.

The normal complete-state loader restores the historical
`native-shutdown-20261103-235500/native_short_end_home.ppst`, SHA256
`487ce6bcff94e90d0979ef313d43dcca068ce6ab59a9daa5a17363cea3e3a3ae`.
**DISPROVED:** that filename, screen fields36E5 and any changed frame already
establish visible Home. Its frame51 still shows the `*#06#` number editor,
with one pending ring item. Normal execution without another contact drains
the ring and renders the actual Home pixels at frame53. The old capture and
its original label remain unchanged; they are not silently promoted.

The warm Home proof requires the actual Plaats SIM / Opties / SOS frame,
native36E5/36E5 fields, released contact and drained ring. Only then does
internal contact15 press and release. The original matrix sampling changes
the native ring after3000 admissions; the host releases the contact then.
Original UI20/down and UI20/up callbacks execute through0801F1B6, with
handlers08080B9D and08080BCD. The native screen becomes36E4 and frame56
shows Menu-opties with Games & Appl., Snelkopp., Profielen, Telefoonboek and
Instellingen. The [composed key table](unlocked-keypad-mapping.md) independently
maps contact15 to UI20/OK.

| Complete external archive | CPU / device clock | SHA256 |
| --- | --- | --- |
| `native-warm-menu-20261104-082600/native-warm-home.ppst` |205770418 /468408224|`71fb0ddfcc44b21068e220e8dcbc23b48e0083be2f1a8440a4d910a43bbf8ffa`|
| Same run, `native_menu_candidate.ppst` |206854885 /470108112|`188ed3ff8940193dba313785cf9480d9cfff02dc2288938ef58d76ba2d65aac3`|
| `native-settings-lookahead-20261104-083200/native-settings-menu.ppst` |210263195 /485693224|`4da29de35a2d7a9b1290cf4d3fe47e8c557875d6e3b53ab626e77257c399db41`|

The warm Home RGB565 SHA256 is
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`.
Menu frame56 is
`54a3bb9f6b44c9cc762483252ffe3bc2913fa3fb2d5404acac47de6eca671163`.
Native RAM screen/handler fields, released contact edges, LCD RGB565, decoded
RGB and saved PNGs agree. Both normal archives have empty refusal lists and
unchanged source manifests. No extra DSP/radio result, request completion or
input scope is selected: the original8208 virtual receive words stay spent
and all2740 captured DSP commands remain pending.

## Settings continuation and limits

Four internal Down contacts select Instellingen, followed by OK. Each Down
executes the native UI13 handler. The final frame77 has screen2329/2329,
26 native key callbacks, no held contact and a drained ring00/00 after the
actual ring wrap. Its RGB565 SHA256 is
`5431e42ccde39c251cbbe9c9857a0c88100328c352eae8334190dc1b284f0773`.
The image shows Display, Klok, Toetsen, Woordenlijst and Overige instell.
The archive retains13 independently created fresh audio epochs with their
own spent/pending histories; their existence is not a physical DSP claim.

A following internal OK opens the native Display page at screen3310/3310,
frame81, showing Bureaublad, Aan/Uit, Hoofdmenu, Contrast and Inzoomen.
The separate external run is `native-display-lookahead-20261104-083900`.
These positive menu routes do not establish every leaf. The separate native
language write and cold-storage/reboot evidence are below. The distinct
cold-key RF/audio overlap and SIM-present Home remain separate routes.

`tests/test_ot208_native_menu_transition.py` passes three checks with zero
skips in62.35seconds using `OT208_NATIVE_MENU_RUN` and the external unlocked
image. They check real callbacks/pixels/contacts and pending radio budgets,
normal full-graph restoration with256 native steps, and a fresh native
Home→OK→Menu replay at the original clocks without resetting any input owner.
A fourth Settings/ring-wrap/audio-epoch case passes separately in12.67seconds,
zero skipped and three deselected, using `OT208_NATIVE_SETTINGS_RUN`. These
are four distinct passing cases, not a claim of one four-case invocation.

## Native language change and exported data

The following original UI route is Settings→Overige instell.→Talen. The native
list shows Automatisch, English, Français, Deutsch and Nederlands. The retained
selection is initially Automatisch. One Down and OK select English. Native
frame115 displays Done; after2,000,000 further normal no-contact admissions,
frame117 visibly reads More settings / Auto keylock / Languages / Input mode /
Network / Greetings. No text or language byte is injected by the host.

The English selection is
`runs/native-language-english-20261104-085800/2-ok.ppst`, SHA256
`0b70515408a7459a68311fe0a0806d602cb5eb50f22bbf437d279d8bc4800f0c`.
The settled exports are under `runs/native-language-storage-20261104-090500`.
Both derive from normally loaded full states with the same immutable source;
the accepted originals remain unchanged. The host persistence layer runs only
after native execution, exports completed native sectors/owned virtual records
and reports one atomic commit for each separate timeline.

| Exported native timeline | Container SHA256 | Native sectors / virtual blocks |
| --- | --- | --- |
| Before English selection |`eeeb4fceeab81f191cf809c2bf3e4ff47d2da48000a170468e5c4c41f4618409`|9 /4|
| After English selection and settling |`350869aa1fabe7dbc11f7f5088e917bc429648cb93c238dc86161e4c878fef31`|9 /4|

The unchanged earlier timeline exactly matches the original accepted warm-Home
container. The English timeline has changed native storage while retaining the
same four owned virtual blocks. No physical NVRAM layout or chip cipher is
inferred from this labelled virtual storage policy.

## Confirmed changed-setting cold reboot

`runs/native-english-continuous-cold-20261104-091300` starts a new machine at
CPU/device clocks0 with a protected copy of the English container, nine native
sectors and four registered blocks. It loads no warm state. The single immutable
source includes the checked post-shutdown first548/credit contexts; copy and
execution manifests report no source changes. The driver SHA256 is
`fd3df86bddd34316a9461b476e180747c8cb3977b01cd21d54b2372a7635c311`.

Normal execution reaches the stock17/17 no-SIM checkpoint at0801C642,
CPU85254646/device146575302. Frame8 visibly reads **Insert SIM / Options / SOS**.
Its raw RGB565 SHA256 is
`0f0ffbc500fd13693e809fcbdee58e9ae30e933e029d32b0140cc384a19ff965`;
decoded RGB SHA256 is
`4188858d22623173ca179fa881f74e332329f65b675a63db37d843bec8191c08`.
The complete `cold-home-ready.ppst` SHA256 is
`3823dd82413561ed9c92cdd3ccc6e89543a64ee069e8bd3efabf7cca3da543d7`.

There are no native key callbacks, held contacts or extra contacts beyond the
two configured boot edges. The original164 and replacement1116 DSP commands
remain pending;3333 deliberately virtual words are spent. The native protected
files complete two decryptions and two encryptions. The copied input container
remains unchanged and is not flushed after execution. No guest text, language
byte, request age or history is injected. This closes changed-language
persistence through a continuous cold boot, without claiming RF registration,
every setting, physical DSP work or physical storage compatibility.

The combined checked source tree30fbe0e passes13 cases, zero skipped, in
350.61seconds: four native Menu/Settings cases, three language export/cold-Home/
complete-state cases, and six post-shutdown cold-Home cases. Its source hashes
remain unchanged. This integration includes the current V47 SIM/WT state
support and the first548/credit implementation; the historical captures retain
their original identities. External fixtures use `OT208_NATIVE_MENU_RUN`,
`OT208_NATIVE_SETTINGS_RUN`, `OT208_LANGUAGE_STORAGE_RUN`,
`OT208_LANGUAGE_COLD_RUN`, `OT208_POST_SHUTDOWN_COLD_HOME_RUN` and
`OT208_UNLOCKED_FIRMWARE`. Earlier test counts overlap this invocation.

## No-SIM menu audio ownership

**CONFIRMED.** No-SIM F1 Race start uses the fixed registered MIDI player at
`12748` and sends MED `157C`. A continuously captured programming request and
the matching AM dequeue establish the preceding playback even when the
original-order allocated-player descriptor is absent. The firmware accepts
the stop, reaches native state 2, drains the released key, and draws the race
at `B0C3`. Its delayed H16 zero and no-SIM MMI frame match the existing
virtual game-idle handler. The interactive compatibility policy can use
that same single guarded sample; strict still stops on unknown full-word
readback. This supplies no physical analog readback.

**CONFIRMED.** Score reset takes the `157A` replacement path with independently
active VoiceOn. It uses the fixed player's actual stop byte `12749`, while
the previously verified wired route can use `127D9`. The retained stop,
native clear, consumed AM callback, and observed reopen are used consistently
through the programming and start checks. The firmware displays **Gereed**.
For Agenda title editing, the native `157A` packet uses allocation `128B0` while
the active player remains `12748`; `127D8` contains unrelated editor data. The
packet, dispatcher frame, and live MED identifier are checked through
programming and playback start. Agenda draws **Opties**, including **Opslaa.**,
**Sjablonen**, **Invoermethode**, and **Talen**.

**CONFIRMED.** Profile activation sends MED `156C`, then the native code writes
the ring entry at `081841DE/1E0`, commits its producer at `081841E6`, and
consumes it at `080D8EA2` before the H16 `FF` store at `080D8EAA`. The
unlocked binary and the original reference C's `sub_D8E10` show the same
drain-and-write mechanism. The third write reasserts the same authored low
five bits after the keytone's zero/FF pair. It creates no new keytone
notification or readback credit. The firmware displays **Ingeschakeld** in
both tested activation sequences. The assumption that every write at this
store belongs to the active keytone pair is **DISPROVED**.

**CONFIRMED.** With game sound enabled, F1 Race sends MED `157A` after the
first gameplay frame. Its new registered player uses the MIDI at `08268B04`
(length `09AF`), and the old player allocation has become the new parameter
block. The native path consumes an AM callback, sets AFE operation bit 0,
writes gain `99` at `081AD114`, and consumes a single H16 `FF` power command
at `080D8EAA`. The earlier delayed H16 zero belongs to the game-start
cleanup. The assumption that this request must produce a new zero/FF pair
is **DISPROVED**.

The emulator requires the actual preceding stop, cleanup zero, registered
player, and native request and first wait. It uses the existing virtual
MIDI-start policy for the status reply, and the host audio bridge renders
the original MIDI bytes. Physical DSP samples and analog behavior are
**UNKNOWN**.

### Leaving F1 Race with game audio on

**Native observation.** Right softkey release dispatches `08026B75`. MED
receives `157C` with a six-byte stop-by-string parameter and reaches the U8
store at `080E90CE`. In the reported run and the headless replay, R4 is the
registered F1 player at `127D8`. The stop frame is at `27FEC` and returns
through `0810BE55`. The existing Wood player is a different allocation.
The F1 MIDI descriptor and consumed playback callback identify the actual
player and explain why the original stop guard stopped here.

**Native cleanup.** The firmware reaches player state 2, consumes the new AM
shutdown callback and writes `0839` as H16 to `80320004`. At the first H16
read of `80500208` from `080D8EE8`, the authored low controls are nonzero.
The binary and the original reference C's `sub_D8E10` show that the zero
branch is skipped. The usual low-two-bit clear writes `001C`, then the native
register queue carries a separate H16 zero at `080D8EAA`. The replay consumes
that slot from `13/13` to `14/14` in decimal and executes the second H16 read
in the registered NVRAM task. The firmware clears AFE bit 0 at `080D8EFE` and
renders the F1 Race menu at `B0C2` with the key ring drained.

**Virtual inputs.** The stop uses its own existing seven notifications and
42 ordered H16 reads. The game audio idle policy allows one full-word zero
sample after the exit's own consumed H16 zero and verified native frame.
The earlier game-start sample remains spent. The physical upper eleven bits
of `80500208` and upper fifteen bits of the AFE operation word remain unknown.

The headless regression uses four Left/Right pairs before releasing the
right softkey. It checks the steering callbacks, returned menu RGB565 hash,
and save/restore.

### Menu navigation after leaving the race

**Native observation.** Down after the exit starts Wood from idle. MED sends
`157A`, opens the player at `12748` and copies the first FIR halfword at
`080D97C4`. The new request uses `127D8` for parameters, which was the F1
player's address. The live parameters identify `082929AC`, size `0084`, and
format word `7FFFFF11`. The stopped F1 player is no longer the owner of the
new request. Checking for a reopen of that old player caused the trap.

**Native programming and power.** The completed race-exit zero and AFE clear
provide the idle baseline. The firmware consumes the Wood programming
callback, sets AFE bit 0, writes H16 gain `0044` at `081AD114` and consumes
one new H16 power-on `00FF` entry at `080D8EAA` during the first native wait.
The unlocked binary and the reference C's AM queue and AAPDN code corroborate
the downstream native writes. The exit zero remains bound to the original
cleanup. Subsequent menu movements replace the playing Wood request and
take the regular stop and zero/FF path with their own observed queue entries.

**Virtual inputs.** The new Wood request uses the existing bounded idle and
start replies at the native DSP poll sites. The first menu key supplies no
new analog idle sample. The low control bits follow observed CPU writes,
with the upper analog and AFE lanes still unknown.

Headless Down, Down, Up and Up move through **Contin.**, **Start** and
**Best record**, then restore the original selection pixels. The replay saves
and reloads the navigated menu, moves again, opens Best record at `B0C5` and
Help at `B0C6`, and returns from each to `B0C2`.

For the headless regressions, set `OT208_NO_SIM_MENU_TRAPS_RUN` to the external
replay root and `OT208_UNLOCKED_FIRMWARE` to the verified image. The
[test](../../../tests/test_ot208_no_sim_menu_traps.py) lists the exact
released checkpoints and verifies native screen IDs, complete RGB565
hashes, drained key rings and save/restore.
