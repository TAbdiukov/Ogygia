# OT-756 bundled game evidence: GulosTale

**CONFIRMED — BINARY:** the supported external image contains the complete
bundled **GulosTale**, GameLoft version **1.7.0**, as an original ROM resource.
This finding comes from a valid JAR, its manifest, executable Java classfiles
and the linked native resource metadata; it is not inferred from a MIDP string
or another handset's game catalogue. **[Native game loading and title rendering are observed](#native156-game-owned-loading-and-native163-title);
the [practical first-level route with shortcuts](#native199-practical-first-level-playability-with-shortcuts)
is accepted. Unassisted completion, later levels and application exit remain UNVERIFIED.**
Native136 displays GulosTale in the original Java catalogue. Paired native138
physically selects that row as application ID1 and reaches the original Java
Powered display, while its no-input control remains on the catalogue. Native
framework progress does not identify this ROM package's opened bytes, a Java
method, a game frame, gameplay or clean game return. M6 remains partial.

The image identity is the 16,777,216-byte SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All raw and runtime intervals below have exclusive ends. The inspector uses
the bounded upper-bank translation established in [resources](resources.md).

## Original resource and package identity

| Native resource | Runtime data address | Raw file offset | Length | Contents |
| --- | --- | --- | --- | --- |
| Tag `0xA6`, field 0 | `0x039EDE00` | `0x9EDE00` | 128 | Two metadata rows naming `gulostale.JAD` and `gulostale.JAR`, sizes 318/108981 and selectors `0xA601/0xA602` |
| Tag `0xA6`, field 1 | `0x039EDE80` | `0x9EDE80` | 318 | Original JAD; title, vendor, version, entry class and declared JAR size |
| Tag `0xA6`, field 2 | `0x039EDFBE` | `0x9EDFBE` | 108982 | Original JAR, followed by one resource padding byte |

**CONFIRMED — BINARY:** the ZIP interval is raw
`[0x9EDFBE,0xA08973)`, exactly 108981 bytes, matching the JAD's declared
size. It has 18 members; ZIP central-directory bounds and every member CRC
validate. JAR SHA-256 is
`b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`.
Its manifest names `GulosTale.class` as the MIDlet entry and declares
CLDC-1.0 / MIDP-2.0. Its original assets include `res/GulosTale.png`, language
resources, five numbered game-resource files, `res/myfile.bin` and `res/sound.bin`.
No resource payload or image is copied into the repository.

Native tag `0x5C`, field 7, at runtime `0x0380CC18` / raw `0x80CC18`,
contains the path `/SDM/UD/JAVA/gulostale`. Its association with the ROM JAD/JAR
supports a built-in installation/menu route as **STRONG INFERENCE — BINARY**.
The later catalogue display does not establish installation from those ROM
resources or VM dispatch.

## Executable VM entry and callbacks

These are parsed original Java classfile methods and bytecode references,
**CONFIRMED — BINARY**, not executed VM traces. A classfile offset below is
an offset in the expanded named ZIP member, not an ARM address or a raw firmware
offset. The method-relative offsets identify actual JVM invocation instructions.
No global translation from classfile bytes to an executable ARM PC is implied.

| Function | Original method and classfile Code offset | Concrete instruction evidence |
| --- | --- | --- |
| VM application entry | `GulosTale.startApp()V`, `GulosTale.class +0xD11`, 93 bytes | Calls `a.E()` at method `+0x2F`; constructs `Thread(Runnable)` at `+0x3B`; calls `Display.setCurrent` at `+0x52` and `Thread.start` at `+0x59`. |
| Frame/update loop | `a.run()V`, `a.class +0x377F`, 95 bytes | Computes elapsed time from `System.currentTimeMillis` at `+0x09`, conditionally calls `Thread.sleep` at `+0x3A`, checks `isShown` at `+0x4A`, gets graphics at `+0x52`, calls `a.a(Graphics)` at `+0x55`, flushes at `+0x59`, and branches back to `+0x00` at `+0x5C`. |
| Combined frame/state and rendering callback | `a.a(Graphics)V`, `a.class +0x26FD`, 598 bytes | Switches on state field `a.K` at method `+0x75`; calls original state handlers including `a.A`, `a.N`, `a.j`, `a.i`, `a.h`, `a.w` and `a.c`; uses `Graphics.drawImage`, clipping, filling and text drawing. |
| Rendering/state-handler example | `a.A()V`, `a.class +0x60C6`, 3050 bytes | Called by the frame callback at `+0xC8` for switch state 6. It calls original helpers and repeated `Graphics.drawImage`, `drawRegion`, `setClip` and `drawString`; it also reads the native VM clock. Exact gameplay-state names remain unassigned. |
| Physical-key publication consumer | `a.keyPressed(I)V`, `a.class +0x2EC2`, 1313 bytes | Begins with `Canvas.getGameAction` at `+0x02`, dispatches through state/action switches, and calls original state handlers. Native keypad-to-VM event publication and handset button labels are not yet validated. |
| Release consumer | `a.keyReleased(I)V`, `a.class +0x36C9`, 47 bytes | Reads current action/state, updates `a.aQ` or calls `a.X()` at `+0x2B`; `a.X()` clears the stored input field. This is a distinct release path. |
| Pause | `GulosTale.pauseApp()V`, `GulosTale.class +0xDA2`, 12 bytes | Sets its pause flag and calls `a.u()` at `+0x08`; that method conditionally enters its original pause-state helper. |
| Exit/cleanup | `GulosTale.destroyApp(Z)V`, `GulosTale.class +0xDC8`, 23 bytes | Calls `a.V()` at `+0x04`, `a.W()` at `+0x0B`, its own display-clear helper at `+0x0F`, then `MIDlet.notifyDestroyed` at `+0x13`. |
| Media cleanup | `a.V()V`, `a.class +0x110ED`, and `a.W()V`, `a.class +0x11404` | `V` calls `Player.stop` / `deallocate`; `W` iterates original player references and calls `Player.close`. Unsupported audio cannot silently bypass this ownership/lifecycle. |

`GulosTale` extends `javax/microedition/midlet/MIDlet`.
Class `a` extends `javax/microedition/lcdui/game/GameCanvas` and implements
`java/lang/Runnable`. Class `b` is an additional game resource/helper class.
The callbacks and time-driven rendering/state loop are identified; individual
physics routines and meanings of obfuscated state fields remain **TENTATIVE**.
The per-frame `a.e()` helper concerns media-player state, and must not be
mislabelled a physics update merely because it runs every frame.

Expanded class identities:

| Member | SHA-256 |
| --- | --- |
| `GulosTale.class` | `a8e33f30785c6348156d0cf4fb743da49fbd848140bbdd49a93ec19537e5f59a` |
| `a.class` | `74c0905c13b27c11ffb2d33847d85afc9cb95af2ca92afc336473b48af598e3c` |
| `b.class` | `eafcf4afa65fb2c4b2244a986d8e3630810609945cd0e5cfde586ea695ae811b` |

## Scope and next runtime evidence

Package integrity, entry class, actual rendering/input/lifecycle bytecodes and
original resources establish this title's presence. They do not establish that
the ARM firmware's VM initializes, interprets this bytecode, publishes native
key events, renders through the LCD or returns cleanly to the phone menu.
The current saved-reset route reaches the original Java catalogue, as recorded
in [the native menu evidence](menu-leaf-type.md#native133135136-original-java-catalogue).
Native136 completes 20000 ordinary no-input opportunities without a trap and
retains the visible GulosTale row. Its final PNG SHA-256 is
`10841b19fb6af6c02f51d04f0a9ff5739af56e61fc9d45d4494d8b8a9299f412`;
manifest SHA-256 is
`ea38e4c939ab1cc321dbfd35f004d49f8921018148c2fa5e6167fb23accf1013`.
That native136 run remains BUDGET_EXHAUSTED2; its capture alone establishes
neither selection nor resource/JAR identity, a Java method or gameplay.

The later [paired physical selection](menu-leaf-type.md#native138-physical-application-selection-and-java-powered-display)
uses public Up/Select contacts from136p20. Immediately before Select atQ205691,
the original active-root/list fields prove GUI63, list IDs[1,2], selection0 and
selected application ID1. Input subsequently changes the same active root's
identifier to70 and ends with the original Java Powered display. Its no-input
control remains onGUI63 with selection1/catalogue at the sameQ214923 and
6877536 board ticks. Both complete10000 ordinary opportunities without a trap
or finalization error, with raw budget exit2 and unchanged524ec749 source/test
identity. Instruction and IRQ counts differ after input; no speed claim follows.

The ignored42-checkpoint audit
`hle-investigation/native138-closed-audit/closed-138-proof.json` has SHA-256
`f4cc3030d9264c9abacf6bd4ec6c10ae58b7891bdefee89a336fa0793ca1bb12`.
It verifies ZIP CRCs, all blob sizes/hashes, sidecar CPU/save-work equality,
selection/root chronology and the final native E000 context. This establishes
selection and framework progress, not the opened JAR's ROM-byte identity or an
identified MIDlet/interpreter method. Game rendering, input gameplay and exit
remain unverified.

## Native VM constructor and startApp observations

**CONFIRMED — native saved-reset continuations141 and143:** the published VM
frames identify `GulosTale.<init>` and later `GulosTale.startApp`, rather than
merely a launcher title or an ARM address. Original frame/method/name consumers
join the loaded class, interned method name/signature and bytecode position.
In141 the constructor waits at its original `new a` instruction, offset84,
while framework superclass initialization progresses. Its96-byte code has
native quickening changes; the unchanged tail matches the bundled constructor.
This identifies the method context without claiming the complete opened JAR
has the ROM package's byte identity.

In143p5, `GulosTale.startApp` has called its original `a.E()` at offset47;
the child frames include `a.E`, `GulosTale.b`, `RecordStore` and permission
initialization. Permission-factory frames later retire and the original RMS
class initializer advances between its property calls. Final PC `0002B6F8`
is in the original garbage-collection helper, not a missing property endpoint.
The source observer's zero future ARM-entry hits do not contradict earlier
execution. Published VM IP can remain stale inside the fast interpreter and
is not treated as a per-instruction trace.

Both no-input legs exhaust20000 opportunities with manifest status
**BUDGET_EXHAUSTED2**, no firmware trap or finalization error and stable
`2d19f3d8...` executable/test identity.143 ends atQ254923,130369001 instruction
entries and9098 IRQ entries. The LCD still shows the original Russian
Information/Loading/Wait view. Its bar is a native cyclic animation, not a
completion percentage or evidence that input is required. No permission
confirmation prompt, original game frame or gameplay is observed.

Ignored proof identities:

| Evidence | SHA-256 |
| --- | --- |
| `native141-semantic-audit/vm-frame-proof.json` | `c802196aaf2a859e6b5b2d87d7a75c3776601db527819585bbe94f147b133686` |
| `native143-semantic-audit/closed-startapp-p0-p8-proof.json` | `d870822073edb07bc7de6f3d652349825bdbd9c759d0a2184cc9aae4de1960e4` |
| `native143-semantic-audit/closed-startapp-p0-p20-proof.json` | `00f7abe49f423f822a7ca935decdfff75cd7f0adea0bcbd0e83e4897da28eb75` |
| `native141-loading-controller/loading-controller-proof.json` | `0fa4ce8d01c6222ec549c393fe64528ea16646079d5c899e85ffc462ee54471a` |
| `native-gulos-initializer-resume-143/run-manifest.json` | `67f1f2cd6782eb0fde6c57d7773e22074d00904700e1838392507696271129e2` |

The semantic/controller proof paths are under `hle-investigation/`. Reports retain actual
archive/sidecar identities and the limits of offline frame interpretation.
These observations add execution coverage, not another focused-test pass or
a full regression result.

Future acceptance must join native resource open/lifetime and package identity,
repeated original game-frame execution with changing LCD pixels,
causal physical press/release against equal-work control runs, and the original
`destroyApp` cleanup followed by a native menu return. Preserve native Java VM,
resource, rendering, input and media contracts; do not replace this game with a
host implementation or report a manually entered callback as a game boot.

Game-package bytes in the supplied user-storage area do not establish a
bundled ROM title or a working installed application, and are not used for
this claim. User-storage titles and payloads are omitted from this document.

Inspection metadata, selected bytecode references, package/class hashes and CRC
results are local ignored evidence at
`artifacts/devices/alcatel-ot756/games-presence/gulos-metadata.json`.
This documentation-only addition changes no production code, tests, dependencies
or packaging and does not extend execution coverage of the full regression gate.

## Native147 game thread and selected-controller blocker

**CONFIRMED — native saved-state continuation:** native145 advances the
original RMS/property initialization. In147, a new actual thread `030C030C`
has saved frame `00030F44`, method `03128D64`, code `03127D60` and IP
`03127D9D`. Original class/method consumers identify `a.run()V`,95 bytes,
with the saved IP at offset61 after its genuine `Thread.sleep` call at58.
This is execution beyond allocating a thread or publishing its entry.

The next original loop tests `isShown` at74. Its shown branch calls
`GameCanvas.getGraphics` at82, `a.a(Graphics)` at85 and `flushGraphics` at89,
then loops. These are future frame-evidence anchors, not observed rendering.
The display-transition thread is still executing `notifyDisplayableChanged`.
No playable frame, causal game input or clean game exit is claimed.

147 ends **FAIL1**, Q290976,160316868 instruction entries and10225 IRQs,
at original `000164B4`: a unary `C0` on the second controller descriptor was
incorrectly parsed as an ADC command. The [routing fix](serial-evidence.md#full-battery-routing-and-native147-blocker)
passes focused controlled checks; native replay from healthy147p16 remains
**NOT_RUN** at the user's requested stopping point. Full regression is deferred.

Ignored `hle-investigation/native147-semantic-audit/closed-vm-p0-p16-proof.json`
SHA-256 is `f310d56fcc73f4ee8d2266ba50001fa8d0b777fd116ecd47ce90e3ebbd22be7d`.
The run manifest SHA-256 is
`1f57161f84a40220c9415febb6adf74a5c97cf833c23df6b5e4cad162eeca4e0`.
The original `a.run` code SHA-256 is
`59c260b50e84032e4f54568d7dca1fa9e23b7bde7360a760109b21684fae2708`.

## Native156 game-owned loading and native163 title

**CONFIRMED — native saved-state continuations:** native156 publishes a real
`GameCanvas.flushGraphics` frame below `GulosTale.a`, `b`, `e`, `a.a(Graphics)`
and `a.run`. The original LCD contains Gameloft loading artwork and a partial
progress bar. Native161 advances through media initialization and further
native pixel writes. These are game-owned loading observations, not gameplay.

Native163 then renders the actual Gulo's Tale title artwork with a Russian
any-key prompt. Its final published frames include `java/lang/System.gc`,
`a.a` and `a.run`; final Q335160 has 196,867,232 instruction entries and
11,611 IRQ entries. The 20,000-opportunity leg ends BUDGET_EXHAUSTED2 without
a firmware trap or finalization error. The title is observed in the actual
native LCD output, rather than inferred from a catalogue selection or a host
callback. No physical key is supplied by this leg.

This establishes title display only. Causal gameplay input, a playable scene,
audio behavior and native `destroyApp`/menu return remain unverified. Native
quickening and loaded method identities do not establish the complete opened
package's byte identity. M6 remains incomplete; full regression is deferred.

The ignored evidence is under `hle-investigation/`:

| Evidence | SHA-256 |
| --- | --- |
| `native156-semantic-audit/closed-loading-flush-proof.json` | `f84c04505230c318652aa0a13cdea156207c4f2444c52f036356983963146516` |
| `native161-semantic-audit/closed-loading-progress-proof.json` | `123f00b6c444bc0b5046616a76354ee9bd8ea76dea07fabbbc8fba6db33d2444` |
| `native163-semantic-audit/final-title-frame-proof.json` | `664fec0cdb8cb35665f1ce62b4a154af0f7b577e065a1967fcf5a29c6b4268cb` |

Native163's run manifest SHA-256 is
`8f8113dda2bc4fa65229a80af391cb05c747d3e33f4f8a0ac2bbf96b133ccf40`;
its actual final PNG SHA-256 is
`eba7d04b4b6b6f63a877c72df4c2e5fbce83153fe45433f464cf22ef797b0959`.
These observations add no focused-test pass.

## Native175/176 finite loading work after the title

**CONFIRMED — bounded native frame/data evidence:** the physical-key trial and
later no-input continuations advance original loading work after the title.
The native media-loader loop is bounded by22 entries; at176p0 its current
zero-based index is20, and byp1 (Q374160) that routine has returned into
`GulosTale.a(0,4)`. A later176p10/Q392160 frame is in the original image loader
with group range `[22,44)`, within a73-entry table, and current index24. This
is an item in progress, not24/73 completed: filters and skipped entries prevent
that inference.

The actual final native LCD retains title artwork behind a loading label.
The observations identify finite loop/table bounds and changing native owners;
they do not prove a playable scene, a missing/lost RPC, total remaining work,
audio output, gameplay controls or clean exit. M6 remains incomplete.

| Ignored evidence under `native174-semantic-audit/` | SHA-256 |
| --- | --- |
| `closed-native176-progress.json` | `39754fe46d24ff7c4f67f97df95289660923fcada600e97de03c2720b776b2f9` |
| `original-media-loader-static-r2.json` | `1914f90a4f0f3288fa5afdb605ab003ed0d2a5b8e7e7b998c27230a2a0eee6b5` |

Native176's final PNG SHA-256 is
`ff35edf3a457a45acc3997b6ff8b490cb109a74787cf424d29d62a8d289f280a`.
These saved-state observations add no focused-test or full-regression pass.

## Native199: practical first-level playability with shortcuts

**CONFIRMED — native continuation with declared shortcuts:** continuation 199
reaches the original first-level exit branch after two user-authorized RAM
shortcuts. The operator accepts this demonstrated route as practical first-level
playability. It starts from native185's checkpoint with loading complete and the
original intro already retired. The position changes from `(70,540)` to
`(390,250)`. Checkpoints 0/1 have identical full CPU banks, CP15, work and
serialized device state; every backing byte agrees except the two declared
position words. No game state/result flag is written by that shortcut.

Public physical `5` is pressed at opportunity 39 and released at 44 after a
native press observation. A write hook records original `a.R()V` storing
`bw=9` under `a.keyPressed(I)V`. At 737, after that native collision/exit path,
the harness changes only the original exit-animation counter `ao` from `65536`
to `786432` and checks unchanged CPU/work and other RAM. The subsequent native
`a.I()V` stores `K=3` and `P=1`; its callbacks record counter 960 and the final
ordinary-boundary observation at 970 confirms those values. Published VM IPs
are quickened/helper boundaries, not direct original classfile offsets.

The run stops with diagnostic result
`host_observed_cheat_assisted_level_one_exit` / STOPPED0, no finalization
errors and no remaining host contacts. It uses the larger public allowance
of 10,000 instructions per opportunity; this is not timing or FPS acceptance.
All five output ZIP CRCs, 49 blob hashes per archive, CPU/metadata and unchanged
save-work joins verify, as do the source archive and sidecar. The frozen
runtime fingerprint remains
`cfba7a91a3a94663c8e7cd4fde0de4fb88b5bb66150dd5da4c6f852fb5e38519`.

The final native PNG still shows the level scene and activation prompt. The
native state transition therefore does not establish a separately rendered
result/next-level screen, unassisted gameplay, all-level completion, audio,
durable progress or clean MIDlet destruction/return to the phone menu. The
cheats remain confined to the ignored diagnostic runner; no emulator runtime
change or full regression accompanies this milestone.

Artifacts are under `native-gulos-level1-flush-shortcut-199/`. The independent
closed-archive proof is
`hle-investigation/native199-semantic-audit/closed-cheat-assisted-level-exit-proof.json`,
SHA-256 `cf2c86c6bcda3609a68a1673ccc99e403cc28f436d524ffb18c7e682ded3df20`.
