# Shared Ogygia components

## Status and scope

LG W5200, Alcatel OT-715, Alcatel OT-756 and experimental Alcatel OT-208 use
shared ARM/Thumb execution, image parsing, memory plumbing, host presentation
and save-state containers. Each device owns its loader, board map, firmware
guards, peripheral protocols and state adapter.

Streaming PCM retains ownership through pygame's queued-Sound handoff, including
its temporary idle indication. The [OT-715 distortion investigation](../devices/alcatel-ot715/ot715-vox-distortion.md)
records the shared queue correction and exact final-mixer checks. Host output
availability and queue state never supply device timing or completion events.

For firmware-specific behavior and evidence, use the
[device guides](../README.md).

## Run and configuration

Follow the [repository setup and run guide](../../README.md) for source or
packaged launches. The launcher recognizes supported firmware by content and
also accepts explicit model selection. The OT-208 locked image is detected by
its exact hash. The external ALNL1 unlocked package requires an explicit
compatibility profile. See [OT-208 launch options](../devices/alcatel-ot208/README.md#run-and-configuration).

Bundled [device contracts](device-contracts.md) select trusted implementation
entrypoints and defaults. Editable `--host-config` JSON/TOML and repeated
`--host-set name=value` control shared preferences. Device hardware and
compatibility settings remain in the selected model's `--config` profile.
Capture defaults and shared audit locations are listed under
[runtime artifacts](artifacts.md).

## Controls and host features

All four devices have a clickable keypad, **Reboot phone**, screen scaling,
Phone/Original numpad arrangements, rotation and five save-state slots.
F2 saves, F3 cycles slots and F4 loads. Rotation remaps directional controls
while preserving native LCD captures.

| Feature | LG W5200 | Alcatel OT-715 | Alcatel OT-756 | Alcatel OT-208 |
| --- | --- | --- | --- | --- |
| Displays | Main and optional secondary | One native LCD | One native 128×160 LCD | One native 128×128 LCD |
| Rotation buttons by default | Hidden | Visible | Hidden | Hidden |
| Dedicated volume shortcuts | PageUp/PageDown, Numpad +/− | Native navigation contacts | Native navigation where supported | Host volume via launch option |
| Local test SIM | Native card transition | Reboot retaining storage | Reboot retaining storage | [Explicit boot policy](../devices/alcatel-ot208/virtual-sim-card.md) reaches Idle/Searching |
| Phone storage | Import / export / reset NVRAM | Import / export / reset NVRAM | Import / export / reset NVRAM | Persistent storage and import / export / reset NVRAM on the unlocked profile |
| Serial services | Native AT | Native wired AT | Native wired AT and raw UART0/1 ([validation scope](../devices/alcatel-ot756/uart.md)) | Raw polled UART0/1 |
| Direct typing | Optional native adapter | Optional native adapter | Optional native adapter | Unavailable |
| Device keys/features | Secondary display | Personal key, optional Cyberpoint | Personal/Camera and alternate Call/End | Dedicated Star, Hash, Send and End bindings |

OT-208's on-screen Star reaches the native number editor from a complete
no-SIM standby archive. Physical keyboard acceptance remains open.
See [OT-208 shared window](../devices/alcatel-ot208/shared-host-window.md) and
[state scope](../devices/alcatel-ot208/save-states.md).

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

Shared tests cover reusable contracts and synthetic fixtures. Native phone
behavior requires integration checks with the selected device's
[external firmware and scenario inputs](../README.md#reading-evidence).

CPU execution is instruction-budget based, with incomplete peripheral coverage
and no cycle-accurate handset model. Nominal metadata and virtual clock ratios
do not establish a physical CPU frequency. Live cellular calls, live radio
service and optical IrDA links remain outside scope. Sound rendering combines
shared host output with device-owned transport and explicitly documented
approximations; consult the selected device's evidence for supported resources.

## Evidence index

- [Shared Alcatel documentation](alcatel-README.md)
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
