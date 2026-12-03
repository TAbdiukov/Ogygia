# OT-756 direct typing

**Scoped native number, SMS and browser URL-field typing is accepted.**
The opt-in **Emulation → Direct typing** adapter follows OT-715's approach:
committed host text calls the phone's original commit, encoded insertion,
commit and redraw routines. Native168 types numbers,177 reopens an idle field,
and178 types Latin/Cyrillic text in the actual SMS composer. Native211 reaches
the real **Enter address** form, and paired205 inserts `example.invalid` after
its native `http://` prefix while the control remains unchanged. Original
returns, complete CPU/frame/output restoration, real IRQs and native rendering
are observed. A real native timer wakes an idle GUI before editing on its own
stack. The URL field also supports a wake while the NOR worker is scanning
settings after the prefix has been cleared. HTML toolkit fields retain separate controlled validation; arbitrary
custom fields and complete Unicode coverage remain unaccepted. The
numeric-contact fallback is shelved.

Main keyboard text uses SDL `TEXTINPUT`. Numpad digits retain the selected
Phone/Original arrangement; arrows, OK, Backspace/C and the mouse keypad remain
physical contacts. Printable BMP characters use the native wide representation.
Proved number modes retain their original ASCII repertoire. Unsupported focus,
controls, surrogates and non-BMP characters report rejection.

## Original code and execution boundary

**CONFIRMED — binary:** the supported external 16 MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Original routines are commit `03E60E76`, insert `03E62D4E` and redraw `03DF4A24`.
Insertion takes widget ID, byte length and encoded bytes. A leading `80` selects
big-endian u16 characters. Native group 5 owns the first supported editor
layout; discovery checks the active controller, bindings, focus, visibility,
mode and allocation. Other groups require their own evidence.

**CONFIRMED — native saved-state continuation:** passive run165 finds the GUI
task's original successful receive join at `0001B930`, after native gate release.
Its actual task entry is `03E3D585`, with a mapped task-owned stack, a live
32-byte receive frame and a separate 12-byte output. This join may succeed
without blocking; it is not described as a mandatory wait. Some unrelated
tasks fail the conservative stack-reserve check and are excluded.

The copied receive range `[0001B838,0001B960)` comes from raw
`[00FDAD94,00FDAEBC)` under its independently verified scatter mapping. The
editor routines use the verified upper-ROM mapping, rather than a global alias.

**Virtual host-input policy:** borrow only this GUI receive boundary in
Thumb/SVC with native IRQ depth, scheduler busy byte and controller gate all
zero. Reprove original code, task allocation, receive frame/output and editor
ownership. Current admission requires 4,096 (`0x1000`) downward bytes on the GUI task
for the complete editor/redraw chain. The small original native timer producer
uses a separate 512-byte (`0x200`) workspace on another proved task; it never renders
there. These are explicit host guard policies, not recovered physical stack
limits. Only an eight-byte argument frame is supplied and restored. Original
instructions own allocation, insertion, cursor, layout and rendering.

Normal machine opportunities, IRQs and device clocks continue during calls.
After real callback returns, validate frame/output ownership and restore the
full interrupted CPU context, including banked state and CP15. The original
receive instruction then resumes. No input-mode/timer flag or successful
function result is supplied by the host.

## Lifecycle and limits

Queue capacity is 256 characters. Physical input, focus/menu loss, disable,
save, reset and load discard unconsumed host text. A started native call must
finish normally; save refuses an active borrow before state mutation. Disposing
an unfinished old session makes it nonresumable and unsaveable, without a
guessed callback return. Completed text remains ordinary saved guest RAM.
The host adapter and hook handles never enter the phone's state graph.

Run165 is a passive boundary witness. The preserved native166 partial result
and later native168 basic-number acceptance are recorded below.

## Focused validation and partial native166 result

The host handoff/refusal suite has 32 cases, and the SDL/Window integration
suite has 20. Declared host returns test restoration and lifecycle safeguards;
they are not evidence that original editor instructions executed.

The first focused wrapper preserves one pytest-selector mistake: exit status 4
with zero tests executed. Its corrected
invocation records 104 passes and one artificial manual-key-owner fixture
failure. After repairing that fixture and adding two guard checks, report066
passes all 87 selected cases: host handoff 32, Window input 20, CLI defaults 26
and SIM host controls 9. The source/test fingerprint is
`41dd4fb3f9d6cc865b8a370bb7527274941365b0508a878e5ec61e69116d7638`.
The 19 target-ownership checks and registry check pass in report065-r2; they
are outside report066's affected selection. No full regression was run.

Native166 compares two ordinary 1,000-opportunity continuations of the same
saved native editor. The no-input control ends BUDGET_EXHAUSTED2, keeps the
original `1` and has no finalization errors. The input leg queues `200` and
executes genuine COMMIT, INSERT and COMMIT returns for the first character;
the field becomes `12`, with count/cursor 2. Original REFRESH starts at
Q144780, and real IRQs execute during it. The leg's total budget ends at
Q145178 while that redraw is still borrowed, leaving two queued characters.

The input result is FAIL1 with the explicit diagnostic that the budget ended
during a borrowed native API. Save is refused and the unfinished old session
is disposed without a guessed return. This is partial native insertion and
IRQ evidence, not complete queued-text acceptance, full restoration or a
demonstrated deadlock. It does not establish browser or general Unicode field
acceptance. A healthy completed callback had not yet been observed in166.

| Preserved report | SHA-256 |
| --- | --- |
| `native-text-focused-20261024-065.json` | `004abf403d4953499c1e882abb6d011d13953f3a1f159c0070650e6fc5e47f6d` |
| `native-text-focused-20261024-065-r2.json` | `da3589da9870a5a8fe635ca66e6ecc3fcf66b4ce509190c304d76fd4ce145f6a` |
| `native-text-repair-20261024-066.json` | `6a911441ca600328f029288fadff9926f0e416328f40544567dc36a0eee98cfb` |
| Native166 control `run-manifest.json` | `de15f37702d7441024df1a031138e0eac72ac9a9da0607ba8219ffbf87f45961` |
| Native166 input `run-manifest.json` | `06b6848cdd648024738d242b68e7a8f9576b3c83a3b54be8c05aaea7ca3e214a` |

Focused reports are under `artifacts/shared/ot756-port/`; native manifests are
under `artifacts/devices/alcatel-ot756/native-editor-api-166-{control,input}/`.
Each focused report retains its exact command and scope pins. Neither a
budget result nor a successful host test is labelled firmware acceptance.

## Native168 completed basic-number insertion

**CONFIRMED — native saved-state continuation:** the unchanged production
bridge completes `200` in the same native number editor after extending only
the total budget to 5,000 ordinary opportunities. Input ends with `1200`,
count/cursor 4; the equal-budget no-input control retains `1`, count/cursor 1.
Both whole runs end BUDGET_EXHAUSTED2 without finalization errors, with the
same `41dd4fb3...` source/test identity and loaded DLL
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.
The actual native PNGs show `1200` versus `1`, as visually reviewed.

The passive CPU observer records all twelve original phase returns: commit,
insert, commit and redraw for each character. All three real INSERT results
are zero. Each redraw returns before full restoration; the complete CPU,
all ARM banks and CP15 at the GUI receive boundary are identical before the
borrow and after each completed character. The receive frame and output are
reproved before restore. Calls consume 656, 652 and 633 ordinary opportunities
and include 20, 21 and 19 real IRQ entries respectively. No function result,
IRQ return or guest editor byte is supplied by the host.

All ten closed checkpoint ZIPs validate their CRCs, every blob hash and length,
CPU/identity/profile metadata and unchanged save work. Final archived RAM
independently contains `1200` versus `1`; no host adapter is serialized.
The accepted scope is this native basic-number editor (view 93, widget 109,
mode 9). Ordinary wide-text fields, browser/custom editors, physical-key
typing equivalence and gameplay remain unaccepted. The earlier166 FAIL1 is
preserved rather than relabelled as a passing run. Full regression is deferred.

| Evidence | SHA-256 |
| --- | --- |
| `native168-semantic-audit/closed-basic-number-proof.json` | `7d1721b747cfd8636a3ac1c85d48326cf9ee04b41b88ca0c55672891366dd142` |
| Native168 input `run-manifest.json` | `b40a487b9e77f104feaffd5c3ec9b27910dc5c07ce2b7c25893ecb99e18fe30d` |
| Native168 control `run-manifest.json` | `e41abbe57d8e1cd941ebeb2ebfe9a841f2288936fde6a4a9ebd7920d9cbd03bf` |
| Native168 input `lcd.png` | `8b6b71ac4c1dde607548a379ae6ee4b88c5341596bd839a7dee4b2baa9feafd0` |
| Native168 control `lcd.png` | `2d92c5975f12c62f2e488c22a06ee6846a7394b2114abf350811ca80cf5a1856` |

### Enabling and reproducing

Enable **Emulation → Direct typing**, or persist the actual host setting
`allow_any_input=true` (not a guest profile field):

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --host-set allow_any_input=true
```

The ordinary editor must be focused before entering text. This switch changes
host input handling; it does not open an editor, change the native mode or
provide cellular service. Numpad and handset navigation remain physical.

The exact input/control runner commands, source154p5 archive/sidecar, runtime
and DLL pins are preserved in `commands.input` and `commands.control` of:

| Ignored reproduction file under `hle-investigation/` | SHA-256 |
| --- | --- |
| `native-editor-api-166-plan-2026-10-24/final-tool-pins.json` | `1c3cc1cb9f36603088fff29b056c1130c50ea016c18b4e51189120f969cb251f` |
| `native-editor-api-168-plan-2026-10-24/final-tool-pins.json` | `e2cd4dfce671622c03acf9202b80fb0604ee230f4ffe79135b4b43b7073cb523` |

Both use positional `resume` before the external firmware path. Native166
uses `--max-quanta 1000 --progress-every 250`;168 uses
`--max-quanta 5000 --progress-every 1000`. Input adds `--typing`, control
`--no-typing`. Reproduction requires the exact external154 editor archive and
a fresh output directory; the preserved outputs must not be overwritten.

## Idle GUI availability and native timer-assisted wake

**CONFIRMED — saved-state continuation171:** a new process normally restores
native168's completed `1200` field. Another 3,000 ordinary opportunities keep
that field intact, but queued `3` never starts: the GUI remains suspended in
its original indefinite receive, and only unrelated tasks reach completed
receive joins. The whole run ends BUDGET_EXHAUSTED2 without finalization errors.
Its typing availability criterion is NOT_OBSERVED; this result limits168's
successful basic-number observation rather than invalidating its completed
native callbacks or claiming load corruption.

**CONFIRMED — original binary:** the suspended GUI proof joins its actual
task allocation, native wait object/backlink, blocked status byte, saved
context-switch/wait frames and the receive frame. It uses dynamic task and
stack addresses, rather than a TCB whitelist. The original native timer API
`03E38BD8(1,3,0,1,3)` allocates its own 24-byte packet addressed to native
service `6000h` and registers a real one-shot timer. Delay1/mode3 converts to
three native frame counts (`floor(13 * 1 / 6) + 1`) through `[0001BC14,0001BCC8)`, raw
`[00FDB170,00FDB224)`. Host clocks and timer ratios are unchanged.
The earlier attribution of one timer tick is withdrawn; the original booking,
delivery, CPU restoration and input observations are unchanged.

The native GUI receiver handles class `6000h`, subtype1/code3 through
`03DF5590`, then skips app event dispatch. A newly allocated timer ID that
matches none of the three native animation receipts is ignored by that
handler and follows original message cleanup. Ordinary matching animation
receipts retain their original handler. The host adapter does not construct
a packet, write a dirty flag, alter a task's ready state or supply a timer
result.

**Virtual host-input policy:** while actual queued text needs a GUI boundary,
borrow only the small timer producer on another task's completed receive if
the GUI's original blocked-wait chain is intact, its three animation receipts
are `FFFFh`, and the current task owns the separate 512-byte workspace. Keep
the character queued. A transient instruction guard covers ARM and Thumb SVC
stack use and fails before GUI instructions execute if that GUI is scheduled
before the producer's real return and CPU restoration. Only the pinned native
incoming-TCB/before-SP-switch windows are excluded from the SP check.

After restoration, the next actual GUI receive can run the original four
editor APIs on the GUI's larger stack. The actual received timer packet,
rather than host cancellation history, supplies its protected timer ID.
Packet bytes and original frame/output are preserved. Before original packet
processing resumes, the ID must remain unmatched to all three animation
receipts; a generation-wrap collision is diagnostic. Disabling input or saving
can cancel host text after restoration while leaving the genuine one-shot
timer to expire and retire normally. No host queue or callback enters an
archive.

**Observed stack sample173:** for one original numeric `2`, INSERT reaches
168 bytes below its argument SP; COMMIT samples show no additional depth.
The passive observer records 885 INSERT instruction observations and 22/21
COMMIT observations, then removes itself before REFRESH. This is a sample,
not a maximum for arbitrary characters, redraw branches or shallow tasks.
An earlier REFRESH sample already reaches at least `0580h` bytes below its
borrowed argument SP, so a 1,024-byte guard is insufficient for that path.
Rendering remains on the actual GUI stack.

**CONFIRMED — native physical route172:** one public OK contact in the actual
Text/SMS choice opens specified view236 (`00ECh`), group5/style54. Its coherent
current bindings own focused widget109 with an empty 160-byte buffer. Both
the view and installed input engine report mode5. The original initializer
and type0 editor tables support the existing wide insertion ABI: each call
takes `80` plus a big-endian u16 character; two characters `A` and U+0416
would have whole-field storage `80 00 41 04 16`, native byte count5/cursor2.
Native172 itself supplies only the field and binary oracle. Native178 below
tests that storage oracle with original API calls; neither run sends a message.

### Focused validation after168

Report068 passes 35 selected host/code-identity checks, with no failure,
error or skip, on fingerprint `ace7fb53...`. Report069 passes seven metadata
checks on `04577556...`. Report070 passes 136 selected cases: 32 bridge host
cases, 25 wake lifecycle/guard cases, 19 target checks, five original-code
checks, 20 Window cases, 26 CLI defaults and nine SIM host controls. It has
zero failures, errors or skips, with its source/test tree unchanged at
`c36b74b00961e7f66d6cc56720f38bc257665c79d10bd0eaa286945d89d61193`.
Report071 then passes all 100 affected checks with zero failures, errors or
skips and unchanged final source/test fingerprint
`7c8ae8f7b5eb0520835fadc642cd96cd51080c2d7d408b86ec17aa277575d01e`.
Its command selects the bridge, 30 wake lifecycle/guard cases, five original
code checks and two parameterized pre-memory rejection groups for current
Window/card state. It validates the final stateless received-packet guard: a
common 16-byte header is read first, only native timer class `6000h` permits
a 24-byte packet read, and that packet cannot overlap borrowed stack space.
An already-matched legitimate animation receipt is deferred to its original
handler; an unmatched receipt keeps its actual packet ID/signature through
the API borrow, including cancellation or replacement-load history.
These overlapping selections are separate reports, not a summed unique-test
count or full regression result. The separate native177/178 results below
exercise the final guarded bridge on actual number and SMS fields.

| Evidence | SHA-256 |
| --- | --- |
| `native-text-code-guards-20261024-068.json` | `366f5405f52fec05de1c5bd9c346ce42c428be980f95af59c232ecb2d49246c4` |
| `native-text-metadata-20261024-069.json` | `ed1c125f180d1274c8ea88933f6de0bbff27271708b8b52ce796e86ac0f4bb37` |
| `native-text-wake-20261024-070.json` | `a6fc0eebaad030aeeb5f3e21023f5b4de2d36b3b735e7d11cda91b10c9ef3e44` |
| `native-text-receipt-20261024-071.json` | `591b31bb1e536c6e5858758fe1a1c4bafd15f244c1f53a92f3a4e3b32cc6b3c0` |
| Native171 `run-manifest.json` | `1774c0417a3e7d22daf79f19769156bb97b9bd7e324fc0deceb6346f5dfc1077` |
| `native171-semantic-audit/closed-idle-gui-receive-proof.json` | `c38f3572bdf4080ef2295da074ede7c637bccbfa0cfc5e5d30c9fc3fe696dc33` |
| Native173 `run-manifest.json` | `dc4fce7576b39351cc23ea128bc26f73efddd20875ea161c6bbbcf7b33fec2f6` |
| `native172-semantic-audit/closed-sms-owner-proof.json` | `5578f1d6b711b4d7a626f2d2f5186b95d737d3b9d58c52934d93f726d4c2b77d` |
| `text-radio-lookahead-2026-10-24/original-native-gui-wake-proof.json` (static only) | `edef377a61e38aa3fae5e82747c642ba9ec21e4b1b4ff15cf0fd4e41258625ed` |

Full regression remains deferred. Host checks alone do not establish native
typing; actual scoped acceptance is recorded separately below.

## Native177 idle number field and native178 ordinary SMS text

**CONFIRMED — paired native saved-state continuations with HLE:** both pairs
start through normal replacement loads, with the same source/profile/NOR/card
and exactly 5,000 requested and completed ordinary opportunities per leg.
All four runs retain raw BUDGET_EXHAUSTED2 and have no firmware trap or
finalization error. Their typing criteria pass; a raw budget result is not
converted into a whole-boot pass. Root review of the actual native PNGs agrees
with the saved editor contents.

Native177 reopens the idle `1200` number field that could not begin typing
in171. Input `3` now produces `12003`, native count/cursor5; the control keeps
`1200`, count/cursor4. Its one original four-phase chain returns INSERT result0,
takes 654 ordinary opportunities and includes 20 real IRQ entries. Its separate
native timer producer returns and restores in one opportunity, with no IRQ
during that small producer. Independent passive observations find identical
complete CPU/banked/CP15 contexts before and after both the wake producer and
the editor chain. All twelve output checkpoint ZIPs plus the source validate
their CRCs, every blob, sidecar CPU/profile/identity and unchanged save work.

Native178 uses the actual blank SMS composer236/group5/mode5 from172. Input
`A` and U+0416 gives whole-field bytes `80 00 41 04 16`, native byte count5
and character cursor2; its control remains blank with count/cursor0. Eight
original API entry/return observations cover the two complete four-phase
chains. Both INSERT results are0. They take 711 and702 opportunities with
22 real IRQ entries each. Independent complete GUI CPU/banked/CP15 hashes
are identical before, between and after the two calls; the wake worker has
its own before/after equality. All eleven output ZIPs (five input, six control)
plus the source pass the same full backing/metadata checks. An archive is
omitted while an API is still borrowed, rather than saving an unsafe context.

The production source is `2aad9bca3a722e7a6f687462090d0c0c6b792fd5810647fddc54653d91394f9a`
for `text_input.py`; all82 OT-756 runtime files remain unchanged on fingerprint
`7c8ae8f7b5eb0520835fadc642cd96cd51080c2d7d408b86ec17aa277575d01e`.
Both pairs use native DLL
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.
The phone owns all editor-buffer changes, task scheduling, IRQs and LCD writes;
the host supplies only the transient original-call ABI and restores its scratch.

After these runs, device-definition descriptions and documentation were updated
to record the results. Entrypoints, runtime policies and the Python sources
remain unchanged; the final metadata receives separate registry/link checks.
The source/test fingerprint above identifies the native validation tree, while
the final commit identifies the documentation and evidence descriptions.

### Native wake allocation and actual delivery

The native producer returns timer ID `071Eh` in177 and `0820h` in178. Each
then appears in an actual GUI receive packet with sender `FFFEh`, selector
class `6000h`, subtype1/code3 and resolved recipient `0062h`. Original
`03E3D62E` maps selector `6000h` to that native handle, and `03E3D68A` stores
it at packet+`0Ah`. The separate low-level receive channel index is `0017h`
(decimal23); these values are different namespaces.

The original passive observer incorrectly compared the recipient handle98
with channel index23, so its frozen reports retain `OTHER_PACKET` and
`matches_completed_native_wake=false`. The offline audits correct only that
diagnostic interpretation using the original resolver instructions, saved
cache, actual GUI ownership and matching generated timer ID. No original
report, guest value or model behavior is rewritten. The completed native
timer allocation and packet delivery are observed. Subsequent native packet
cleanup is **NOT_OBSERVED** because no cleanup hook was installed.

| Evidence under ignored `hle-investigation/` | SHA-256 |
| --- | --- |
| `native177-semantic-audit/closed-idle-number-proof.json` | `a499b45efe5312bbbd9b67d45720de1744b897e9212181ad7d0febb286d14630` |
| `native178-semantic-audit/closed-sms-wide-proof.json` | `674c6bfc09dde9a9dc9399550c4b6aab57de7009e6976140e2dac0f0b304e85e` |
| `native178-semantic-audit/recipient-correlation.json` | `72bffebcfc4469c47ab29d9431fd87822968ff327f3d13e0fb736c337fc77549` |
| `native174-semantic-audit/original-native-recipient-handle-proof.json` | `80cb56da394cdab00c6bf900e4e20975e1897ae4ba4b744561f78ff54a82c66d` |

| Original run manifest / native PNG | SHA-256 |
| --- | --- |
| Native177 input manifest | `f986b4b860c998f473b636636553340357db2ad20215288560f4a432eb9e96bb` |
| Native177 control manifest | `c93b068563a98a2bcbaa83b9f95b39be0ee190cdc6154399393e8227446ebe56` |
| Native177 input PNG / control PNG | `5981cfbb1a14369bbb5194e4378d7a86021e8d2e9806e944ced3b7f1470ca149` / `8b6b71ac4c1dde607548a379ae6ee4b88c5341596bd839a7dee4b2baa9feafd0` |
| Native178 input manifest | `d5926c9a2d838f782fc4fa86c2da113e5ebe88bc96ec008bcc387ee838be393f` |
| Native178 control manifest | `f37bdcbfa19043b77945c8b704fc3157d776c9419d35a61585e0c532c4fa41bc` |
| Native178 input PNG / control PNG | `60c5ae028a3d57b1a5ed65e015e9069e7c8aef0b29fdf482cc409245f3a402e4` / `0de11382a851d6e9e41a1ad4625cf3b952fe5ec653b577ac0fd5061c2ac7e3a8` |

### Reproducing the four reviewed legs

The exact four argument arrays, including source archives/sidecars, external
image, text, case hashes, budgets, input/control flags and distinct output
directories, remain in `native-text-validation-2026-10-24/tool-pins.json`,
SHA-256 `ecd56efd1b89750e91f6b5875d4ff83f96d45b6ab6358a2b313187722ebee80a`. Its `commands` keys are:

| Command key | Reviewed source and requested input |
| --- | --- |
| `idle-1200-input` | Normal171 final idle archive; `--text 3 --typing` |
| `idle-1200-control` | Same source; `--text 3 --no-typing` |
| `sms-wide-input` | Actual172 SMS archive; `--text A` plus U+0416, `--typing` |
| `sms-wide-control` | Same source/text tuple; `--no-typing` |

Each invokes `run_native_text_validation.py resume` with 5,000 opportunities
and 1,000-opportunity progress. The frozen case files are
`idle-1200-case.json` (SHA `232f468a0d773a05047afa1b133a7840e1fce7d31b3a52e36cbdc263c707957a`)
and `sms-wide-case.json` (SHA `a30a01157b346ae4b44c65bd3a75753fe16ff7c5095383a9804b8fae18204e50`).
Their captured execution-ready metadata remains historically labelled NOT_RUN;
the completed manifests and audits above record the subsequent execution.
The exact reviewed source captures and old outputs must be preserved; use a
new output directory for an explicitly repinned rerun.

For ordinary use, open a native field and enable **Emulation → Direct typing**
or launch with `--host-set allow_any_input=true` as shown above. A handset or
numpad digit opens the native number screen from Home. The observed SMS route
is Home OK, select **Messages**, **Create message**, then **Text/SMS**; follow
the actual visible selection and let the phone complete each native screen.
Type with the main keyboard only after the field owns focus. Direct typing
does not open an editor or force a mode. Numpad, arrows, OK and handset controls
remain physical contacts.

These pairs establish the exercised number field and SMS mode5 text field,
including the Latin/Cyrillic sample. Native URL-field evidence is recorded
separately below. They do not establish arbitrary Unicode/custom-field coverage,
phone calls, message sending, gameplay, clean game exit or a fresh-boot/full
regression pass. No network or physical radio service is supplied by typing.

## Browser HTML toolkit queue: controlled validation

**CONFIRMED — binary:** browser HTML text objects use a separate UTF-8 toolkit
and native event queue. Those objects have their own ABI; the native **Enter
address** dialog instead uses the group5 wide editor proved below. Original
`03EC2710` accepts event 2 and a packed UTF-8 character, returning zero when
accepted or `FFFFFFFFh` when the bounded priority queue is full. The native
worker dispatches that event through `03F02674`; insertion, cursor changes,
queue removal and rendering remain original phone work. No OT-715 widget
addresses or browser constants are reused.

**Virtual host-input policy:** the browser adapter borrows the already-proved
GUI completed-receive boundary only to call that original queue producer.
It preserves the receive frame/output and complete CPU context. It permits
one outstanding host character, then waits for native field progress before
posting another. Native refusal or a definite focus change cannot trigger a
duplicate retry. Once the producer accepts an event, that event belongs to
the guest: cancel, disable, save or detach may forget the host receipt but
must retain the native queued effect. Pending host characters remain transient.

Discovery verifies the current browser application/controller, root, view,
focused DOM input, logical heap handles, allocation owners and UTF-8 boundaries.
The initial supported text class is `03FBF238`; alternate class `03FABEEC`
is refused pending its own ABI evidence. Native mode is bounded to 0 through 4,
and the actual copied mode record's character callback is checked before
posting. The five original mode records select callbacks `03E876D1`,
`03E89A87` or `03F27215`. A callback/table mutation is a refusal, not an
unchecked indirect call. This is a guarded toolkit scope, not coverage of all
browser controls or Unicode input.

### Preserved setup errors and revised native fixture

Report080 records **154 passes, five setup errors, zero failures and zero
skips**. All five errors occur while the controlled fixture tries the complete
original browser constructor. A bounded passive diagnostic finds its first
unmet SDK/input-mode prerequisite in the bare fixture, followed by the native
error logger reaching an uninitialized RTOS table. Raising the execution
budget or supplying a successful constructor return would not establish that
prerequisite. The original errors and diagnostic captures are retained.

The revised fixture runs the real heap/object allocators, declares the native
160-byte field/default mode3 record, then executes the original format
initializer and enable routine. It runs the actual queue producer, the complete
original character consumer and dequeue routine. Its five cases exercise
ASCII and Cyrillic UTF-8, append/count/cursor behavior, queue refusal and
logical-handle ownership. It does **not** claim a completed constructor,
native worker scheduling, URL-screen arrival, rendering or browser service.
The fixture's R10 is its declared native stack base, rather than an arbitrary
nonvolatile-register sentinel.

Final report082 passes **53 checks, zero failures/errors/skips**: 40 target
guards, five controlled native cases and eight original-code mutation guards.
The source/test fingerprint remains
`72a8d51ac0b68ea508944874453b8eb31042b3f48645b2e7c2b8840d8e4af54c`
before and after the run. The actual loaded native DLL hash remains
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.
Report082 is an affected selection, not a rerun of all 154 earlier passing
cases; the overlapping counts are not added. Full regression remains deferred.

| Evidence | SHA-256 |
| --- | --- |
| `artifacts/shared/ot756-port/browser-text-20261024-080.json` | `404c68cb1a7a7295205e43d93e68430f19f1b7fab25e0580233b4eb86fb87271` |
| `artifacts/shared/ot756-port/browser-text-20261024-082.json` | `5fd181770ba3cdcaa284da9e04045394c51f5f7843149aeb2a8598c517bbb551` |
| `browser-toolkit-2026-10-24/original-queued-character-contract-r2.json` | `299b4438e2594ff04ddbf07f877b0d7609a2bb1190b2cdb0a10e68a1cdea1ed4` |
| `browser-toolkit-2026-10-24/native-fixture-r3-proof.json` | `a496231795e2fe1af2556e2043492787f83db287552de326b9577276d0cfc029` |

The last two paths are under the ignored OT-756 `hle-investigation/` directory.

### Preserved route and initialization diagnostics

Physical run181 reaches the main WAP item through the native menu. The partial
run183 instead reaches a native service-unavailable dialog; it was interrupted
without finalization, so it has no completed budget or final-save claim. The
initial interpretation that its local profile list was empty is withdrawn:
closed RAM contains three materialized entries. Original code instead joins
the local WAP Access choice, record `6008h`, to the direct-homepage/menu route.
That distinction does not establish network availability.

The guarded continuation189 starts from a healthy closed physical-route
checkpoint and corrects Back-key observation. Its physical schedule completes,
including a producer labelled Enter Address by the frozen observer, but the
final native screen is again **Service unavailable**. Subsequent original-code
review identifies that selected index1 path as **Bookmarks**, not Enter Address;
index3 is the real Enter Address route. The old capture and diagnostic labels
are preserved. It ends with the recorded budget status 2 after
16,000 ordinary opportunities, no finalization errors and no held host contacts.
All 17 closed ZIPs validate their CRCs, 39 blob hashes each, CPU/identity metadata
and unchanged save work. It supplies physical contacts only and does not type
into an assumed field. No supported URL target is observed.

**CONFIRMED — original code and closed RAM:** application state 6 is the native
manager's pending initialization command, awaiting its original `EAh` reply.
The toolkit is initialized, while the distinct GUI readiness byte remains 0.
The browser task has reached original toolkit persistent-cache initialization
and waits in native storage/queue work; completed NOR operations increase from
5,634 to 9,045 during 189. This is genuine activity, not a remaining-time bound or
proof of completed initialization. Continuation197 was prepared to observe the
real acknowledgement/state transition and GUI readiness before another physical
retry. Its later results and the distinction between early readiness and actual
callback return are recorded below. No ready flag or successful callback is
supplied.

| Closed route / prerequisite evidence under ignored `browser-toolkit-2026-10-24/` | SHA-256 |
| --- | --- |
| `closed-native188-proof.json` | `a367b048c677bbdf704cb0ebcbe369340594fef9135e1d85ba6e9d6a3bfd6334` |
| `closed-native189-proof.json` | `789119abb7491ae7baa5744dbe740f26c265d090e929473dede81a90b84c375e` |
| `native-browser-init-prerequisite-proof.json` | `5888e76e04d889f5af6e0eac47a7b8d4dea86a0b597a5b2a249d3749bcb23bdc` |

These earlier captures did not establish URL direct typing. The later211/205
acceptance below is a separate result; no profile, network result, GUI ownership
flag, successful function return or editor buffer is fabricated.


## Waking the URL editor after clearing the prefix

After the original **Enter address** field was cleared with handset Back,
the guest eventually put its GUI task into the original indefinite receive.
The only other completed receive observed in the continuation occurred before
the GUI blocked. All nine characters of `device:mt` remained queued through
2,240 more opportunities. A physical cursor contact woke the GUI in the
comparison run.

**Native observation.** The NOR worker continued through the original
lower-NOR read return at `00013AAE`, with LR `00013AAF`, a task-owned stack
`[0314DB38, 0314DF20)` and saved continuation `03B6DBA1`. The copied wrapper
`[00013A9C, 00013AB8)` matches raw `[00FD2FF8, 00FD3014)`. At the observed
return the flash was in array mode, the GUI receive was blocked and its
three animation receipts were `FFFFh`.

**Virtual host-input policy.** When text is queued for native view 346,
widget 109, the regular adapter may book the same original one-shot GUI
timer at this NOR read return. It checks the copied wrapper, the caller,
the worker's task-owned stack and saved return, the idle flash transaction,
and the complete blocked GUI receive. The original guest timer and scheduler
own delivery. The NOR worker's CPU and read frame are restored before the
GUI runs the original insertion and redraw routines. The fallback requires
no host cursor movement or injected guest text-buffer writes.

The headless continuation uses the external supported image and the original
Russian and Scarlet settings, with the local test SIM. The cleared editor
checkpoint SHA-256 is
`e0465f6718a794536f1dc74b59159a6aaad5e8f96f00ba3ef7e1ebc930d87ad6`.
Its captured legacy clock uses 32 ticks per opportunity. The headless runner
uses ordinary work allowances of 1,000 instructions in the NOR writer,
4,000 elsewhere and 10,000 during active native typing. With this wake,
the same checkpoint accepted all 9 characters of `device:mt` and all 13
characters of `device:status` in separate runs. Each run used one original
timer, completed all character calls and captured the exact editor text.
The physical Select contact then passed the exact string to the native
confirmation routine. Internal page rendering was outside these bounded
confirmation checks. Logs and capture hashes are retained in
`artifacts/devices/alcatel-ot756/openwave-device-pages-20261203/verified-original/`.

## Native211 actual URL form and paired205 direct typing

**CONFIRMED — original code and saved-state continuation:** WAP331 selection 3
runs `D8BCD4` case 3, generic100 initializer `D8915C`, then specified346
initializer `D89198`. Selection 1 is Bookmarks. The resulting native form is
group 5/style 54, focused widget109/mode 5, with actual `http://` content, native
byte count 7, character cursor 7 and capacity 245. It is a standard native wide
editor, distinct from the HTML toolkit object described above.

Native197 continues real cache/storage initialization. Native200 observes the
original `EAh` acknowledgement, application state 6→3 and GUI readiness 1.
Readiness is set before the enclosing GUI notification's synchronous helpers
return. Consequently202 and207 preserve safe host diagnostic aborts while the
old Down press/release remains in the native deferred queue. They do not
resend that key or supply a callback result.

Native211 waits for the actual source-owned `D5FBF4`/`DFDA18` callback return
at `DF5A64`, then for the original deferred queue to empty and selection 2 to
become real. Only then does it press Down to selection 3 and Select. Both
contacts have original `1680h` press and `1684h` release witnesses. The original346
initializer executes once; the field is observed together with 20,496 later
native pixel writes. The run stops diagnostically at 4,100 opportunities with
status 0 and no errors. All six ZIPs validate CRCs, all 44 blobs, sidecar CPU,
identity and unchanged save work. This establishes native URL-form arrival,
not a whole-browser or network pass.

**CONFIRMED — paired native205 saved-state continuations:** both legs normally
load that exact211 final state, with identical CPU, mapped memory, graph and
all backing blobs. Each completes 5,000 requested ordinary opportunities.
The explicit public `run(1, quantum=10000)` CPU allowance retains the source
profile's quantum 1000 and 32 device ticks per ordinary epoch. The budgets and
device epochs match; native instruction counts need not. See
[virtual time allowances](virtual-time.md) for the separate invocation policy.
No physical Hz, host-speed or FPS conclusion follows.

The input queues `example.invalid` through the production original-editor
adapter. Native `E62128` converts the existing ASCII prefix and appends the
wide characters, leaving one `80` prefix followed by big-endian u16 units.
The complete field is `http://example.invalid`, 45 bytes with cursor 22; the
control stays `http://`, 7 bytes with cursor 7. No Go/submit key is sent.

All 15 characters have native INSERT result 0 and completed full CPU, banked/CP15,
receive-frame and output restoration. Passive original-site counters observe
30 COMMIT, 15 INSERT and 15 REFRESH entries. The bounded observer retains 46 API
entry rows and a prefix of actual phase returns; its per-site retention limit
is not described as a complete 60-return trace. Independent full GUI CPU hashes
match at 14 retained boundaries. The 15 chains consume 1,265 opportunities and
include 40 real IRQ entries. A separate native timer producer returns ID `0F0A`
in one opportunity; the actual GUI packet has sender `FFFE`, recipient `0062`,
class `6000`, subtype 1/code 3 and the same ID. Native packet cleanup remains
**NOT_OBSERVED**.

Both legs end with raw BUDGET_EXHAUSTED2, no firmware trap and no finalization
errors; the PowerShell process wrappers report outer exit 1. Their scoped typing
criteria pass independently of that budget status. Five input and six control
ZIPs validate all 44 blobs in each archive, CRC, sidecar CPU/profile/identity and unchanged
save work. The final native input PNG wraps the complete address across two
lines; the control PNG retains the prefix. Both images were inspected.

The immutable runtime is revision `2b7f410f71e89ecf204af90725dc95850151e22a`,
source/test fingerprint
`c57feba7cb395f37178e0e1510871832eb6942f5147af2d5fa0ad93143266c1c`,
with 84 unchanged OT-756 runtime files and native DLL
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.
This is recorded saved-route acceptance; it does not claim a current full-suite
pass, native HTML worker acceptance, arbitrary Unicode, a submitted address or
network access.

### Reproduction and evidence

Open the phone's WAP menu and choose the actual **Enter address** item after
native initialization completes. The recorded route first selects **My Settings
→ More settings → WAP/GPRS → WAP access → Profile Access** through the phone's
own controls, then returns to WAP. This is a native preference change, not a
fabricated profile or a cold-persistence claim. A visible ready flag alone is
not proof that all startup callbacks have returned. Let each native screen and
queued key finish.

With the actual URL field focused, enable **Emulation → Direct typing** or use
`--host-set allow_any_input=true`, then type `example.invalid`. Ordinary handset
controls remain physical contacts. This test leaves the address unsubmitted.
The exact paired argument arrays are the `input` and `control` keys in ignored
`native-url-typing-205-plan-2026-10-24/final-tool-pins.json`; both use the same
211 final archive, sidecar, external image, 5,000-opportunity budget and 1,000-opportunity
progress, differing only in `--typing` versus `--no-typing` and their output paths.
Preserve the original outputs; repin a new output directory for a repeat.

| Evidence under ignored `hle-investigation/`, unless noted | SHA-256 |
| --- | --- |
| `browser-toolkit-2026-10-24/native-wap-enter-address-route-correction.json` | `20d023fdfcd9cfedd83d384506040e1a7bafde9aad716c7f61f169d8cbdf865f` |
| `browser-toolkit-2026-10-24/closed-browser-init-197-audit.json` | `1f52c90a099a019f8aabaf3c5a79f446bee3226960f1928da848865e73b528af` |
| `browser-toolkit-2026-10-24/closed-browser-init-200-audit.json` | `26602c73732f679287288840e9f332ceb87f007c6d23454ee1adfe17f0cbc84d` |
| `browser-toolkit-2026-10-24/closed-browser-202-deferred-input-proof.json` | `d57e59c19919ca8d821910b71b1780aadf0588686d27eabd98382485c4d414d0` |
| `browser-toolkit-2026-10-24/closed-browser-207-postinit-proof.json` | `57accdd819d5fb0b5b89196995738cd944a2c93877d289020c5ac1342fa5b1a4` |
| `browser-toolkit-2026-10-24/closed-native-url-211-proof.json` | `ad866b87c0fbafeb7b6a330c2d1d4d298ba675b8e5bb113d6b866e1d83e4ade8` |
| `browser-toolkit-2026-10-24/closed-native-url-205-proof.json` | `1c82d5c20926552ffc83fdc9c4a1f76d327bf029dea98b8b9da365964606afad` |
| `native205-independent-audit/closed-native-url-input-control-proof.json` | `c28660af8be114424200046861fdf9bfc1ab90cb81aac6a34e1044a3caedea48` |
| `native-url-typing-205-plan-2026-10-24/url-case.json` | `08280b6a0e27eed8502c4f66e65c4077ec86270a55ba69a173840108f6bd7358` |
| `native-url-typing-205-plan-2026-10-24/final-tool-pins.json` | `7c6e791ccdc974b66e6e281e80c7bf85cefff6d668cf458172e31e7c9c4a3d1a` |
| Native211 manifest / PNG | `1b1795a69f7163cdf6dd8bc6b33a56cdf45a509362cb35f74581403f98e35564` / `dee31df848b9d6e7d2163a014ecb312441261edb078362835ee6f4e0e51cd336` |
| Native205 input manifest / PNG | `3b7806076dcfcf30e530e765776baf77dbf3283e7f4c40a596f816827ca60eb1` / `b1645efc1e828ac6d8fdca9f77cc1295fe84533ce9aba3742943dbc5bda872df` |
| Native205 control manifest / PNG | `ff0ad8b1bef635f7aefaac34fce7aceb490504e4cec9f2f6b648a1660bf4f899` / `dee31df848b9d6e7d2163a014ecb312441261edb078362835ee6f4e0e51cd336` |
