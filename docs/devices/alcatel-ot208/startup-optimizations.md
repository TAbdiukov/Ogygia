# OT-208 startup optimizations

The verified unlocked ALNL1 profile offers **Emulation → Optimizations**.
The slider defaults to **Optimized defaults on first startup only** until a
mode is explicitly saved. Pick a preset and select **Apply**. The every-startup
selections ask for confirmation before resetting the phone.

| Selection | Effect |
| --- | --- |
| No action | Let the phone use its current settings at startup. Use the standard window execution batch. |
| Optimized defaults on first startup only (default) | Select English and turn **Auto keylock** off on a fresh phone. Use the tuned window batch. |
| Optimized defaults every startup | Select English and turn **Auto keylock** off on each reset. Use the tuned window batch. |
| Original firmware defaults every startup | Restore **Automatic** language and a **1 minute** keylock at each reset. Use the standard window batch. |

A reset without durable storage starts a fresh phone. A reset with an existing
`--storage` container uses the phone settings in that container unless an
every-startup preset is selected. The preference is stored in
`%LOCALAPPDATA%/w5200emu/ot208/startup-settings.json`. A complete save state
resumes its guest settings. You can save a new complete state once the startup
record read finishes. Headless runs can opt in explicitly
with `--startup-settings optimized-first` or `--startup-settings optimized-always`.
The locked startup-logo session has no slider.

The terminal reports changes when the preset writes the native settings
record. For example, `Auto keylock: 1 minute (0x02) -> Off (0x00)`.

## Native settings evidence

The native **Languages** and **Auto keylock** menus write byte offsets `0x0E`
and `0xC3` in NVRAM record `0xD8`, record index `1`, size `0x100`. Native menu
replays verified the `0xFF` → `0` and `2` → `0` transitions independently.
The preset supplies those two byte values when the firmware first loads its
settings cache at `0x0803A736`. The original cache initialization, language
selection, lock timer logic and NOR processing run through their normal paths.
The setting operates on automatic key locking. Manual keypad locking is still
available.

A cold run from the recorded Automatic-language container and its supported
cold-boot profile reached the native **Insert SIM / Options / SOS** screen,
with zero native keypad callbacks. The live record held English and Auto
keylock Off, and the complete 256-byte record also appeared in the NOR
data written by firmware. The source container stayed intact.
[Native language and storage evidence](native-menu-settings.md#native-language-change-and-exported-data)

## Interactive performance

The tuned mode groups up to four regular 512-admission steps between window
polls. It polls after one step during a phone key hold, and checks a 16 ms wall
time budget before starting each extra step. Guest device deadlines can shorten
any step. Headless and explicitly bounded runs use their configured quantum.
[Measured execution and polling times](performance.md#window-execution-batching)
