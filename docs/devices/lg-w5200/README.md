# LG W5200

Original BIF firmware execution, both displays, native RTOS, input, storage and local phone services.

## Start here

- [Display and host controls](controls.md).
- [Change language through the original phone menu](language-instructions.md).
- [Configuration reference](configuration.md).
- [Validated emulator milestones](validation.md).
- [Runtime discoveries](runtime-discoveries.md).
- [Reset and saved phone data](runtime-session.md).
- [Performance measurements and timing policy](performance.md).
- [Local test SIM](sim.md).
- [Audio output and firmware bridge](audio.md).

Shared controls use **F2** to save, **F3** to cycle five slots and **F4** to load. The phone contact previously bound to F2 is now **F10**; LG's right softkey/Back is **F11**. See [save states](../../shared/save-states.md) and [host preferences](../../shared/device-contracts.md). PC Numpad7 sends phone digit 1 by default; choose Original in Emulation to follow PC digit labels. **Screen and D-pad rotation** is hidden by default; enable it in Emulation or use `--host-set rotation_controls=true` for sideways game output. Keyboard arrows and the on-screen D-pad follow the rotated view; digits keep their native meanings.

## Hardware and runtime evidence

- [Original-firmware AT console](at-console.md).
- [Full local battery](battery.md).
- [Bootstrap blocker analysis: BIF container header](bootstrap-blocker-analysis.md).
- [Melody composer playback](composer-audio.md).
- [Converter input compatibility](converter.md).
- [Evidence inventory](evidence-inventory.md).
- [Game timing investigation](game-timing.md).
- [GPIO aliases and the original SIM absence path](gpio-runtime.md).
- [Exact-address resident HLE kernel](hle-kernel.md).
- [Implementation and validation status](implementation-plan.md).
- [Language confirmation and saved-preference compatibility](language-settings.md).
- [Local registration without network service](local-network.md).
- [Local operator-name encoding](local-operator.md).
- [Names and the right softkey](names.md).
- [Native RTOS and callback runtime discoveries](native-rtos-discoveries.md).
- [Ring-tone cleanup compatibility](ringtone.md).
- [Runtime discoveries: NOR flash](runtime-flash-evidence.md).
- [Optional host text input](text-input.md).
- [Machine-readable handoff evidence inventory](evidence-index.json).

[All phones](../../README.md) · [Shared core](../../shared/README.md).
