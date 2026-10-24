# OT-756 direct typing

**Scoped native number and SMS text entry is accepted in continuations168,177,178.**
The opt-in **Emulation → Direct typing** adapter follows OT-715's approach:
committed host text calls the phone's original commit, encoded insertion,
commit and redraw routines. Host `200` produces `1200` from the saved native
field `1`, with genuine returns, full CPU restoration and real IRQs.
Idle-editor availability is then exercised by177 (`1200` to `12003` versus unchanged
control), and178 inserts `A` plus Cyrillic U+0416 in an actual SMS field versus
a blank control. A real original timer wakes the GUI before editing on its
own stack. Browser/custom editor ABI and complete Unicode coverage remain
unaccepted. A guarded original browser queue adapter now has the controlled
API validation described below; native URL arrival and rendering remain
pending. The numeric-contact fallback is shelved.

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
one native timer tick through `[0001BC14,0001BCC8)`, raw
`[00FDB170,00FDB224)`. Host clocks and timer ratios are unchanged.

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

Accepted scope is the exercised number field and this SMS mode5 text field,
including the Latin/Cyrillic sample. This does not establish arbitrary Unicode
coverage, browser/custom editors, phone calls, message sending, gameplay,
clean game exit or a fresh-boot/full-regression pass. No network or physical
radio service is supplied by the direct-typing bridge.

## Browser queued-character adapter: controlled validation

**CONFIRMED — binary:** OT-756's browser uses a separate UTF-8 toolkit and
native event queue. It does not use the group5 wide-text ABI above. Original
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

### Native URL route remains pending

Physical run181 reaches the main WAP item through the native menu. The partial
run183 instead reaches a native service-unavailable dialog; it was interrupted
without finalization, so it has no completed budget or final-save claim. The
initial interpretation that its local profile list was empty is withdrawn:
closed RAM contains three materialized entries. Original code instead joins
the local WAP Access choice, record `6008h`, to the direct-homepage/menu route.
That distinction does not establish network availability.

The guarded continuation189 starts from a healthy closed physical-route
checkpoint and corrects Back-key observation. Its physical schedule completes,
including the original Enter Address producer, but the final native screen is
again **Service unavailable**. It ends with the recorded budget status 2 after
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
proof of completed initialization. Continuation197 is prepared to observe the
real acknowledgement/state transition and GUI readiness before another physical
retry. It cannot supply a ready flag or successful callback.

| Closed route / prerequisite evidence under ignored `browser-toolkit-2026-10-24/` | SHA-256 |
| --- | --- |
| `closed-native188-proof.json` | `a367b048c677bbdf704cb0ebcbe369340594fef9135e1d85ba6e9d6a3bfd6334` |
| `closed-native189-proof.json` | `789119abb7491ae7baa5744dbe740f26c265d090e929473dede81a90b84c375e` |
| `native-browser-init-prerequisite-proof.json` | `5888e76e04d889f5af6e0eac47a7b8d4dea86a0b597a5b2a249d3749bcb23bdc` |

Until native URL arrival and a subsequent input/render continuation are assessed,
browser URL direct typing remains **not accepted**. No profile, network result,
GUI ownership flag, successful function return or editor buffer is fabricated.
