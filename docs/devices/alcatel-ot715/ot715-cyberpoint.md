# OT-715 Cyberpoint Games hack

**Enable Cyberpoint game**, directly in **Emulation** under the **Hacks** section,
exposes Cyberpoint as a visible choice in the supported OT-715 firmware's game
chooser. Select Cyberpoint and
press OK to open its native menu. Changing this
option resets the phone through its original reset vector and retains committed
phone storage and SIM files.
The option is off by default and can be disabled through the same menu.
The Hacks heading and option appear only for OT-715; LG's Emulation menu does
not include them. The heading is not an action or a separate window/submenu.
Headless runs can select it in the OT hardware profile with
`{"enable_cyberpoint": true}`.

Wait for each phone screen to finish drawing before pressing the next key.
With screen rotation at 0°, open Games, wait for its splash and press OK.
From Killer Expo, press Down to choose Run Run Run, then Down again to choose
Cyberpoint. Press OK to enter it. With the hack off, the original chooser and
its information-screen route remain intact.
Reset preserves host rotation. Use the following keyboard arrows to choose
the next game; the same directions apply to the on-screen D-pad:

| Host rotation | Next game in Games |
| --- | --- |
| 0° | Down |
| 90° | Left |
| 180° | Up |
| 270° | Right |

Cyberpoint's original list widgets use Left/Right to change the selection,
OK to choose and C to return; Up/Down do not move these lists.
The game draws its menus sideways. Clicking **Rotate <** once from the default
0° view sets the host view to 270° and makes them upright. The emulator then
maps Down/Up to the game's next/previous list contacts.

To start a match, select **Fight** (**战斗**), the second Cyberpoint menu item:
**Left → Enter** at 0°, or **Down → Enter** in the upright 270° view.
For a quick Training match, accept the defaults with **Enter on each of the
next eight screens**, waiting for each screen to finish drawing. This dismisses
the information screen, chooses Training and team1, confirms the setup screens
and arena, and skips the countdown into battle. The first top-level item,
**Team** (**团队**), manages bots instead.

With host rotation at 0°, the validated first-profile/editor route from the
Cyberpoint menu is **Enter → Enter → Left → Enter**. A further Left advances
the native program-row cursor. This opens the Bot/program editor; it does not
start a battle.

Cyberpoint is an embedded game, not an established easter egg. It is already
reachable in the unmodified image through a timed information screen, although
the ordinary chooser displays only Killer Expo and Run Run Run. The firmware
contains its own menu and game states, explicit win/lose/draw results and Games
sound resources. These are ordinary game and event paths; no secret input
sequence has been demonstrated.

## Evidence boundary

The external KK188451 image has SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The original Cyberpoint menu is framework state `0C`, with initializer
`03EE96E8`, input `03EE9718`, renderer `03EE9764` and cleanup `03EE978E`.
Its initializer selects game index 2 at `030DA064`. The native state table row
at `030E4DD4 + 32*0C` points to those functions, original menu data
`03F0B4C8` and menu state `030DA3D0`.

The normally visible Killer Expo / Run Run Run launcher uses a separate state
`3E`. Its initializer clamps game index 2 to 1, its input only cycles the first
two games, and its renderer excludes the third banner. A Down contact on
Run Run Run produces action 5, whose original transition destination is state
`0F`. The earlier `native-games-down-to-cyberpoint-v1` hack changed that
destination to `0C`, but did not add a visible chooser entry. The settled
Cyberpoint menu also used the firmware's label **Botwar**. These two behaviors
made the game difficult to recognize despite the verified hidden route.

The visible-choice policy allows indices 0, 1 and 2 in the existing launcher,
draws the third banner with the original firmware's `cyberpoint` name, and uses
action 5 to enter native state `0C` when OK is pressed on that third choice.
The shared Killer Expo / Run Run Run child options are hidden on the Cyberpoint
tile; its own Team, Fight, Botwar WAP site, Charts and Help menu opens on OK.
Game instructions, battle logic and graphics remain firmware-owned. The original
`0F` information screen arms a native 3000 ms timer and its action-19 event
opens `0C`. A fresh unmodified run reproduced this route; the chooser clamp
does not establish that the game is completely disabled.

The hack uses hash-guarded protected NOR ARRAY-view overlays for the chooser,
banner descriptor, name and action-5 destination at `03F3F88D` (`0F` to `0C`).
The supplied image and physical persistent NOR remain
unchanged. Reset restores the option's chosen view; disabling reinstates the
original destination. Save states require a matching option because their
copied native transition table and chooser code record the selected policy.
Enabled archives use `native-games-visible-cyberpoint-v2`; earlier enabled
direct-access archives require a fresh state. Disabled archive identities and
persistent phone storage retain their existing behavior.

The guarded chooser windows are `03EEC58A` (initializer), `03EEC5C6`
(input selector) and `03EEC62C` (banner renderer). The native third-banner
descriptor at `03F0B6F8` selects the firmware's existing ASCII game name at
`03EE3528`, using alignment padding at `03EE3527` for its length prefix.
The previous `save` string is unchanged. The action-5 overlay remains one byte,
while restore validation checks its entire original 22-byte transition map.
Both executable ROM aliases and physical NOR are checked for every guarded
code, title and transition window.

Original static calls below the earlier Games-audio inventory's scan range
associate the Cyberpoint engine with `/SDM/GAMES/botexplov0_1.vox` (slot 12,
call `03EE1CA6`), `botshot1v0_1.vox` (slot 13, `03EE214A`) and
`scanner_1.vox` (slot 16, `03EE27F2`). Result renderer `03EE3F58` contains
the native lose, win and even-game branches. These original instruction and
resource references support game classification; they are separate from
runtime proof of those sound effects or completed result screens.

## Repeatable validation

Use the external raw firmware image and a new output directory:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/validate_ot715_cyberpoint.py C:\firmware\ot715.dat --output artifacts/devices/alcatel-ot715/cyberpoint-new
```

The validator starts at the real reset vector and uses physical keypad contacts.
It records the original timed route and enabled direct route, Cyberpoint native
menu and Bot/program-editor callbacks, LCD changes, and disabling the option
through a storage-preserving reset. It retains the firmware hash, profile, host
settings, native helper identity, contacts and native captures. Runtime output,
NOR files and external firmware stay under ignored development paths.

Native framework state `12` is profile/stat configuration, rendered through
`03EE3190`. State `14` is the Bot/program editor, with initializer `03EEA29C`,
input `03EEA31A` and renderer `03EEA738` calling `03EE3594`; it is not active
combat. Static native rows identify later combat state `1C` (initializer
`03EEAB98`, renderer `03EEABDE` calling `03EE2E1A`) and result state `1E`
(renderer `03EEAE4A` calling `03EE3F58`). Battle completion, win/lose/draw result
screens and every Cyberpoint sound remain outside the runtime validation claim.

## 2026-10-09 validation

The frozen fresh run at
`artifacts/devices/alcatel-ot715/cyberpoint-20261009/final-editor-and-reset/`
passed all three cases. The original timed route reached visible Cyberpoint
at tick 18874. With direct access enabled, the native menu appeared at 13472
without any `0F` information callbacks, and the editor was visible at 14487.
Physical Left reached original editor input `03EEA31A` with action 3 and its
committed caller return at 14527. The callback changed native cursor halfword
`030D9EF2` from 1 to 9; the next original `03EE3594` render committed at 14770,
and new LCD pixels show the next program row selected. The enabled case ended
successfully at 14784 with no pending callback or hardware trap.

Disabling through the ordinary restart API returned PC, time and quanta to
zero, retained the exact committed physical NOR hash and SIM files, and
restored the original timed route; that final case completed at 18714.
Firmware, emulator source, validator and configuration hashes remained
unchanged throughout all three cases. The native helper was recorded with
SHA-256 `df95808228fff6067f662139e14d724cfa2b14890b3f53f19c92d15a4738875a`.
Ticks are diagnostic device phases, not a host performance measurement.

Syntax and CLI checks passed. A separate one-quantum negative reset run
correctly reported budget failure with no Cyberpoint callback or inferred
game milestone. Relevant emulator checks passed: 485 focused tests, with four
Windows symlink-privilege skips reported separately, and 146 external-firmware
regressions with no skips. The release build, staged and installed package
self-tests, and packaged two-quantum enabled-profile smoke also passed.

## Starting a Training match

A separate fresh-reset run at
`artifacts/devices/alcatel-ot715/cyberpoint-battle-20261009/fresh-battle/`
verified the default Training start sequence using physical keypad contacts
and unchanged original callbacks. After the Cyberpoint menu, Left selected
Fight, and nine Enter contacts traversed native states
`0C → 20 → 17 → 22 → 18 → 32 → 19 → 1A → 1B → 1C`.
The battle screen became visible at tick 15507 after original initialization
`03EEAB98` and rendering `03EEABDE` returned to their framework callers.
The bounded run ended successfully at tick 16507 with six committed battle
renders and five committed battle-input callbacks. Firmware and emulator
source hashes remained unchanged, and the native helper matched the hash
recorded above. This extends the runtime evidence to starting and briefly
running combat; completed battles, results and all game sounds remain unverified.

## Visible chooser and GUI follow-up

The earlier instructions assumed host rotation 0°. Rotation survives a hack
reset, so at 270° the host Down key sends native Left, while host Right sends
the native Down needed to change games. A baseline run using the installed
release's frozen modules and normal 80/150 ms SDL key presses reproduced the
old route in both orientations. After native drawing settled, the old game
menu was titled **Botwar**, and no third chooser tile existed. This explains
the visibility problem independently of the successful hidden-route tests.

The fresh `native-visible-v2` run under
`artifacts/devices/alcatel-ot715/cyberpoint-gui-20261009/` passed the disabled,
enabled and disabled-after-reset cases at ticks 18874, 14944 and 18714.
With the hack enabled, the shared native chooser stayed in state `3E`, game
index 2, and visibly rendered **cyberpoint** at tick 13504. Physical OK then
returned action 5 and opened native state `0C`. The editor became visible at
14652 and responded to its next physical input. Disabling restored the original
timed route, reset PC/time/quanta to zero, and retained the exact NOR hash and
SIM files. Firmware, source and configuration hashes remained unchanged.

External-image checks also exercised the actual Thumb chooser initializer
and input routine, including all three games, both navigation directions,
the third tile's Enter action, and the first two games' original option/setup
calls and caller registers. All 36 hack checks passed. Relevant host, CLI,
reset, state, factory and bus regressions covered 600 passing cases; four
Windows symlink-privilege cases skipped. The rebuilt staged package's runtime
self-test passed.

The final direct Emulation section passed 136 UI checks with the renamed
**Enable Cyberpoint game** caption. A broader host/CLI/rotation rerun passed
356 checks, with four Windows symlink-privilege skips. The final package's
shared window, OT window, CLI, chooser, profile and machine bytecode matched
the current source at release optimization level.

A minimal real-time GUI trial using 150 ms holds and 600 ms release intervals
lost the fifth Home-carousel Down contact. Home OK and the preceding four Down
contacts had filled the original five-contact quota within main-loop epoch
40465. Before the next OK, the epoch advanced naturally to 41313 and admission
resumed. This is a finite native input timing limit; it does not demonstrate
permanent scheduling starvation or a Cyberpoint chooser defect. The GUI trial
uses settled screens and slower physical inputs; it does not change the guest
quota or wait on its admission predicate.

The final frozen release passed fresh GUI runs at rotations 0° and 270° using
150 ms SDL key holds and fixed 2000 ms release intervals, without added guest
hooks or native admission waits. Both runs clicked the option directly in
Emulation, showed the named Cyberpoint tile and opened the original game menu.
The tile/menu appeared at ticks 16598/16897 at 0° and 22553/23862 at 270°.
Enabling and disabling returned PC/time/quanta to zero, retained exact NOR and
SIM data, and updated the authoritative checkmark. Firmware, source and
executable hashes stayed unchanged. Reports and screenshots are in
`final-packaged-gui-0` and `final-packaged-gui-270` under the capture directory
above. These timings show a tested input sequence, not a physical keypad-rate
guarantee.

The final release executable has SHA-256
`3464f0018f5f6b87cea878004b666504532567eabe56b0c10848d720d33d8b35`.
Staged and installed runtime self-tests passed. Installing preserved the
existing external firmware, NVRAM and save-state hashes. A final device-contract
check passed all 54 cases.
