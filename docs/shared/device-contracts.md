# Device contracts and editable settings

`devices/<machine-id>/definition.json` is a versioned, bundled index of each
implemented phone. It requires runtime entrypoints for CLI, parser, machine and
settings; optional entries select the detector and supported state adapter. An
optional `image_identity` entrypoint checks exact image ownership independently
of automatic detection: a positive match rejects explicit foreign model choices,
and requires explicit selection when that model has no detector. Models without
this entrypoint retain their existing loader behavior. It names the CPU backend, loader,
model-owned memory/device implementations, evidence, confidence and HLE
boundaries. The launcher consumes this registry; definitions are also useful
starting points for another phone port. They do not replace binary evidence or
implement peripherals by themselves.
The accompanying [JSON schema](../../devices/schema.json) describes version 1;
runtime validation enforces its required identity, entrypoint, evidence and host
preference fields without an additional JSON-schema dependency.

The optional `release_year` records the handset's release year for display and
ordering in the dashboard and Media Player. Firmware revisions and regional
variants of one device share that year. See the launch records for the
[Alcatel OT-715](https://gsmonline.pl/artykuly/premiera-nowego-telefonu-alcatel-ot-715),
[LG W5200](https://www.mforum.ru/phones/lgw5200.htm),
[Alcatel OT-756](https://www.gsmarena.com/alcatel_ot_756-676.php) and
[Alcatel OT-208](https://mobile.softpedia.com/phones/Alcatel/Alcatel-OT-208.shtml).

The optional `media_player` declaration gives the Media Player its external
file extensions. Its `media_library` entrypoint takes a firmware path and
an optional read-only storage snapshot and yields tracks. Its `media_render`
entrypoint takes a track and an optional firmware path and returns mono 16-bit
PCM and its sample rate. Devices can also declare `media_validate` to check
firmware before opening it in the player. The optional `media_notice`
entrypoint takes the selected track and returns a playback limitation to
display alongside it, or an empty string.

OT-208's detector recognizes the exact locked image and authenticated ALNL1
unlocked firmware. The dashboard uses the optional `firmware_variant` entrypoint
to label each recognized OT-208 source. The locked image normally stops at its
native startup logo. An unlocked source selects the matching profile by default.
The loader verifies the external sections.
See [OT-208 unlocked intake](../devices/alcatel-ot208/unlocked-variant.md).

Address maps have one implementation authority. The contract links that authority
instead of maintaining another set of addresses that can drift from the runtime.
Records classify their evidence as `CONFIRMED`, `STRONG INFERENCE`, `TENTATIVE`
or `UNKNOWN`. Confidence describes the recorded behavior; a confirmed driver
access does not make every aspect of a chip model confirmed. Absolute OT-715 CPU
frequency remains unknown, even where clock-domain ratios can be inferred.

The runtime reads these definitions, exposes immutable values and never writes
them. Frozen executables use their internal bundled copy, independent of the
current directory. A user preference file cannot redefine the registry,
entrypoints, firmware identity or hardware maps.

## Host preferences

Use a separate editable JSON or TOML file with `--host-config PATH`; repeat
`--host-set name=value` to override individual fields. The selected model
determines which controls apply. Start with
[profiles/host.json](../../profiles/host.json).

That example explicitly sets `rotation_controls=false`. Using it hides the
buttons, overriding OT-715's bundled `true` default. Remove
that field to retain the device default or set it to the desired preference.

Existing LG model preferences for numpad arrangement are retained unless a host
file or host override explicitly replaces them. Precedence is bundled defaults,
existing model preferences, host file, then repeated host overrides. A palette
selected in **Screen** supplies the phone's startup preference between the
bundled default and any explicit host file or override.

| Setting | Default | Accepted values |
| --- | --- | --- |
| `numpad_arrangement` | `"phone"` | `"phone"` maps PC Numpad7 to phone 1; `"original"` follows printed PC digits |
| `rotation_controls` | `true` on OT-715, `false` on other models | Boolean; show Screen and D-pad rotation buttons |
| `rotation` | `0` | Clockwise degrees: `0`, `90`, `180`, `270`; host D-pad directions follow the screen |
| `screen_palette` | `"lg-blue"` on W5200, `"ot715-blue"` on OT-715, `"grayscale"` for other monochrome LCDs | `"lg-blue"`, `"ot715-blue"`, `"siemens-c45"`, `"ot311"`, `"green"`, `"grayscale"`, `"one-day"`. The legacy `"amber"` ID resolves to `"siemens-c45"`. |
| `save_state_directory` | `"savestates"` | Nonempty directory path; relative paths use the process working directory |
| `timing_mode` | `"auto"` | `"auto"`, `"realtime"`, `"deterministic"`; each model owns its clock policy |
| `native_poll_cache` | `true` | Boolean; enable OT-715's guarded DSP/IRQ reads and repeated-store acceleration when the helper supports them |
| `at_socket_host` | `"127.0.0.1"` | Numeric IPv4/IPv6 address; other addresses require explicit selection |
| `at_socket_port` | `0` | Integer 0–65535; 0 allocates a free port |
| `allow_any_input` | `false` | Boolean; opt in to direct typing through a model's evidenced character adapter |

OT-715 shows the rotation buttons by default, starting at 0°. Use the buttons
for sideways game output, or choose a startup angle:

```powershell
.\ogygia-release.exe C:\firmware\ot715.dat --sim --host-set rotation=90
```

Rotation applies to the displayed host image and directional host controls; it
never changes firmware pixels, LCD bus writes or native frame captures. For
example, with clockwise 90° rotation, keyboard Up and the clickable Up position
deliver the phone's native Left contact. Digits, OK, C and volume keep their
original meaning. This applies to all phone adapters with a D-pad. Rotation
releases held directions; press them again to use the new orientation.
The arrangement and **Screen and D-pad rotation** controls are also available
through **Emulation**. Hiding the buttons retains the chosen rotation and input
mapping. Changing a live option does not rewrite the preference file; edit the
file to retain a startup preference. The existing `rotation_controls` and
`rotation` setting names remain unchanged.

On models with a character adapter, **Emulation → Direct typing** uses the
shared opt-in preference. LG retains
its guarded original semantic-character producer. OT-715 runs original text insertion,
cursor commit and view rendering through a guarded host adapter; see
[OT-715 direct typing](../devices/alcatel-ot715/ot715-direct-typing.md). Main keyboard
digits supply text; numpad, Backspace and Enter retain physical key actions.
Printable BMP characters require original glyph support, and OT-715 number fields
retain their native supported characters. Arbitrary Unicode is never converted into invented
matrix contacts. OT-756 supplies its own original-editor adapter for number/SMS/browser URL fields; see [OT-756 direct typing](../devices/alcatel-ot756/direct-typing.md). Additional phones can supply their own character adapter.
OT-208 uses its native keypad contacts. Direct typing is unavailable.
The setting is disabled by default for every bundled device. An explicit LG
`input.allow_any` model setting is preserved unless a host preference overrides it.
The existing `allow_any_input` host key and `input.allow_any` model key retain
their names for configuration compatibility; only the displayed caption changes.

For OT-715, Auto selects elapsed host pacing in a window and deterministic pacing
headlessly. Elapsed pacing begins only after native frame-timer initialization;
compare counters used by CPU calibration retain their guest-work domain. Explicit
`--realtime` / `--deterministic` take precedence over the host file. Headless
deterministic runs remain the regression reference. `native_poll_cache=false`
keeps the slower observer path available for diagnosis, including the guarded
IRQ reads and repeated stores. LG routes the timing
preference through its existing pacing policy; its default behavior is unchanged.
The polling cache is used only by OT-715.

The host allowlist rejects unknown fields and invalid types. Hardware and
compatibility choices continue to use the existing model profile:
LG accepts JSON/TOML `--config` and `--set section.field=value`; OT-715 accepts its
validated JSON profile through `--config`. See [LG settings](../devices/lg-w5200/configuration.md)
and [OT-715 bring-up](../devices/alcatel-ot715/ot715-bringup.md). These lower-level
options can change device behavior and are intended for controlled experiments.
For example, OT-715's `free_counter_ratio` may be set to `"1"` to reproduce legacy
slow timing; its normal compatibility profile uses `"6144/325"`. This is a
clock-domain policy, not a measured CPU frequency or host speed multiplier.
Elapsed host pacing remains limited by the computer's ability to execute the
original CPU, interrupt and rendering work. It cannot guarantee handset speed
on a slower host and does not establish the physical ARM clock frequency.

## Adding a device

1. Implement a separate model using the [shared core interfaces](architecture.md).
2. Add its version-1 definition and model-owned profile. Refer to implementation
   symbols and documentation; label unknown hardware explicitly.
3. Put its evidence and operating guide under `docs/devices/<machine-id>/` and
   add the device to the documentation index.
4. Supply the parser, loader/detection behavior, explicit state adapter and
   focused tests. Keep
   firmware inputs outside the repository and package.
5. Include its modules and definition in source and frozen distributions. A JSON
   entry alone cannot supply a missing runtime implementation.

`phoneemu.device_definition` validates definitions and host settings without
importing another phone's hardware. Entrypoints are resolved only from bundled
contracts. Save-state formats remain versioned separately from these definitions.

AT channel declarations, endpoint ownership and adapter extension are documented
in [host AT interfaces](at-interfaces.md). Socket preferences never start a listener.
