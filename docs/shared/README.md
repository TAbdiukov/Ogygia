# Shared emulator components

## Status and scope

LG W5200, Alcatel OT-715, Alcatel OT-756 and experimental Alcatel OT-208 use
shared ARM/Thumb execution, image parsing, memory plumbing, host presentation
and save-state containers. PCM output and local test-card services are used
only by devices which implement those capabilities. Each device owns its loader, board map, firmware guards,
peripheral protocols and state adapter. Shared services do not imply identical
phone features or complete hardware emulation.

Streaming PCM retains ownership through pygame's queued-Sound handoff, including
its temporary idle indication. The [OT-715 distortion investigation](../devices/alcatel-ot715/ot715-vox-distortion.md)
records the shared queue correction and exact final-mixer checks. Host output
availability and queue state never supply device timing or completion events.

The device guides are the authority for firmware-dependent behavior:
[LG W5200](../devices/lg-w5200/README.md) and
[Alcatel OT-715](../devices/alcatel-ot715/README.md) and
[Alcatel OT-756](../devices/alcatel-ot756/README.md) and
[Alcatel OT-208](../devices/alcatel-ot208/README.md). New device evidence belongs
under its own `docs/devices/<machine-id>/` folder.

## Run and configuration

Follow the [repository setup and run guide](../../README.md) for source or
packaged launches. Supply firmware externally; firmware and supplied phone
reference C are never bundled, and that reference C is never compiled. The
launcher detects the supported OT-715 layout and exact OT-756/original OT-208 images, otherwise LG's loader,
or accepts an explicit `--machine`.
The filename and extension do not select the phone.

Bundled [device contracts](device-contracts.md) select trusted implementation
entrypoints and defaults. Editable `--host-config` JSON/TOML and repeated
`--host-set name=value` control shared preferences. Device hardware and
compatibility settings remain in the selected model's `--config` profile.
OT-208's unlocked package requires its explicit model profile. Its output
defaults outside the repository under `%LOCALAPPDATA%\w5200emu\ot208\latest`;
the other devices use `artifacts/devices/<machine-id>/latest`. Shared audits use
`artifacts/shared/`. See [runtime artifacts](artifacts.md).

## Controls and host features

All four devices have a clickable keypad, Reset, screen scaling,
Phone/Original numpad arrangements, rotation and five save-state slots.
F2 saves, F3 cycles slots and F4 loads. LG, OT-715 and OT-756 also implement
NVRAM import/export/reset, local SIM changes through F9 and optional native
direct typing. Those services remain unavailable on OT-208. Rotation remaps
directional controls while preserving native LCD captures.

OT-208 can load a genuine complete no-SIM standby state without repeating the
cold boot. The normal shared window's Star button has caused a native key
callback and visible `*` editor transition. This establishes clickable host
keypad input, while physical keyboard acceptance and later audio-stop cycles
remain unverified. No-SIM standby is distinct from the unverified SIM-present
Home route. See its [shared window](../devices/alcatel-ot208/shared-host-window.md)
and [state scope](../devices/alcatel-ot208/save-states.md).

| Feature | LG W5200 | Alcatel OT-715 | Alcatel OT-756 |
| --- | --- | --- | --- |
| Displays | Main and optional secondary | One native LCD | One native128×160 LCD |
| Rotation buttons by default | Hidden | Visible | Hidden |
| Dedicated volume shortcuts | PageUp/PageDown, Numpad +/− | Native navigation contacts | Native navigation where supported |
| SIM change | Native card transition | Restart retaining storage | Restart retaining storage |
| Phone storage | Import / export / reset NVRAM | Import / export / reset NVRAM | Import / export / reset NVRAM; native language durability verified |
| Serial services | Native AT | Native wired AT | Native wired AT and raw UART0/1; [validation scope](../devices/alcatel-ot756/uart.md) |
| Device keys/features | Secondary display | Personal key, optional Cyberpoint | Personal/Camera and alternate Call/End |

The [shared window](shared-host-window.md) defines common menus and input
ownership. [AT endpoints](at-interfaces.md) start Off and allow one Console,
command-line or TCP owner per channel. [Save states](save-states.md) require
matching firmware and compatible runtime/settings and are separate from
persistent phone storage.

[Portable NVRAM](nvram.md) includes device/configuration metadata without an exact
emulator-build requirement. Imports use the current device's local backing path;
confirmed storage reset starts a fresh native bootstrap. All phones default to
Auto scale, centered within the usable desktop with room for OS window borders.

## Validation and limitations

Shared tests verify reusable contracts and synthetic fixtures; native phone
behavior requires external-image integration checks. Firmware tests use
`W5200_FIRMWARE`, `OT715_FIRMWARE`, `OT756_FIRMWARE` and the OT-208 external-image/evidence variables; an unset variable skips its tests, and
skips are not passes. Historical counts in the detailed notes belong to their
stated checkpoint and scope, rather than a new validation of the current tree.

CPU execution is instruction-budget based, with incomplete peripheral coverage
and no cycle-accurate handset model. Nominal metadata and virtual clock ratios
do not establish a physical CPU frequency. Live cellular calls, live radio
service and optical IrDA links remain outside scope. Sound rendering combines
shared host output with device-owned transport and explicitly documented
approximations; consult the selected device's evidence for supported resources.

## Evidence index

- [Architecture and model boundaries](architecture.md)
- [Versioned device contracts and editable host settings](device-contracts.md)
- [Host AT channels, consoles and TCP endpoints](at-interfaces.md)
- [Shared window and per-phone capabilities](shared-host-window.md)
- [Save states and five-slot controls](save-states.md)
- [Portable NVRAM import, export and reset](nvram.md)
- [Runtime artifacts and per-device output folders](artifacts.md)
- [CPU backend and instruction compatibility](cpu-backend.md)
- [Display formats and capture boundaries](display-core.md)
- [Native observer acceleration](native-hooks.md)
- [Builds that preserve user files](build-packages.md)
