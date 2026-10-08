# OT-715 Cyberpoint direct-access hack

**Emulation → Hack → Cyberpoint direct access** opens the native Cyberpoint
menu directly from the supported OT-715 firmware's game chooser. Changing this
option resets the phone through its original reset vector and retains committed
phone storage and SIM files.
The option is off by default and can be disabled through the same menu.
Headless runs can select it in the OT hardware profile with
`{"enable_cyberpoint": true}`.

Open Games, wait for its splash and press OK. From Killer Expo, press Down to
choose Run Run Run, then Down again to open Cyberpoint. With direct access off,
the second Down shows the original information screen before Cyberpoint opens.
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
`3E`. Its initializer clamps game index 2 to 1. A Down contact on Run Run Run
produces action 5, whose original transition destination is state `0F`; the
emulator option changes only that destination byte to `0C` for the exact
supported image. Native Cyberpoint initialization then selects game index 2.
Game menus, instructions, logic and graphics remain firmware-owned. The original
`0F` information screen arms a native 3000 ms timer and its action-19 event
opens `0C`. A fresh unmodified run reproduced this route; the chooser clamp
does not establish that the game is completely disabled.

The change is a protected NOR ARRAY-view overlay at `03F3F88D`, original `0F`
to enabled `0C`. The supplied image and physical persistent NOR remain
unchanged. Reset restores the option's chosen view; disabling reinstates the
original destination. Save states require a matching option because their
copied native transition table records the selected policy.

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
