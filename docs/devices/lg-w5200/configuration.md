# Configuration reference

The emulator always loads a firmware path supplied at runtime. Configuration selects a W5200 memory/device profile; it does not supply firmware bytes. [profiles/lg-w5200.json](../../../profiles/lg-w5200.json) is a complete copy of the built-in defaults. [examples/related-image.toml](../../../examples/related-image.toml) is an illustrative override template, not a validated profile for another handset. Shared UI, save-state and AT endpoint preferences use `--host-config` and `--host-set` separately; see [device contracts](../../shared/device-contracts.md).

## Loading and precedence

Settings apply in this order: built-in defaults, one `--config` file, each `--set section.field=value` from left to right, then the dedicated `--nvram`, `--fresh-nvram`, `--read-only-nvram` and `--tick-hz` flags. AT endpoint options use the shared host interface manager. `--profile lg-w5200` names the only supported built-in profile; it does not automatically load the JSON file.

From a packaged executable directory:

```powershell
./ogygia-debug.exe C:/firmware/w5200.bif --config profiles/lg-w5200.json --fresh-nvram --output artifacts/devices/lg-w5200/my-run
./ogygia-debug.exe C:/firmware/w5200.bif --headless --set timer.enabled=false --max-quanta 200 --output artifacts/devices/lg-w5200/no-ticks
```

A `.toml` configuration uses TOML syntax; all other extensions use JSON. A partial file merges into existing sections. Arrays replace the entire previous array. `hle.services` and `mmio.defaults` are open dictionaries and replace their previous dictionary as a unit. Other unknown fields or sections are errors. A `--set` path must already exist; use a configuration file to introduce a new service/default dictionary entry.

`--set` first parses its value as JSON, then as a base-prefixed integer, and otherwise keeps a string. Examples: `timer.enabled=false`, `scheduler.quantum=100000`, `boot.entry=0x01004000`, and `boot.format=raw`. Shell quoting is necessary when a string contains spaces. JSON numbers are decimal; TOML and `--set` integer values can use `0x` hexadecimal notation.

Except for `display.scale` (the string `"auto"` or an integer 1–16), `timer.tick_hz` (a positive integer or rational string such as `"650/3"`) and `audio.volume` (an integer or float normalized to float), types match the built-in field type exactly: a boolean is not interchangeable with an integer. `boot.entry` and `boot.image_base` accept their default `null` or an explicit integer address. `nvram.path` is a string in file/CLI configuration; `nvram.path=null` is rejected. Object constructors also validate address mappings, geometry, key bindings and framebuffer formats. Invalid configuration is rejected. Equivalent valid clock fractions are reduced exactly (for example, `1300/6` becomes `650/3`); floating-point rates are rejected.

## Supported schema

The full numeric defaults are in `profiles/lg-w5200.json`. The following lists the supported fields; configuration does not permit adding a new section.

| Section | Fields and value types |
|---|---|
| `boot` | `format`: `auto`, `bif`, or `raw`; `entry_offset`, `cpsr_offset`, `continuation_offset`: integer file offsets; `entry`, `image_base`: nullable integer addresses; `thumb`, `assertions`: booleans. |
| `cpu` | `model`: `TI925T` or `ARM926`; `native_hooks`: `auto`, `native`, or `python`; `halfword_policy`: `strict` or `bytewise-scoped`; `halfword_file_offsets`: integer array; `thumb_bx_pc_policy`: `strict` or `word-align-scoped`; `thumb_bx_pc_file_offsets`: integer array. These are replaceable backend choices with explicit ARM7 compatibility checks. |
| `memory` | `sram_base`, `sram_size`, `ram_base`, `ram_size`, `hle_base`, `hle_size`, `poison`: integers; `sram_permissions`, `ram_permissions`, `image_permissions`: nonempty combinations of `r`, `w`, `x`; `shared`: array of `[base, size]` integer pairs. |
| `scheduler` | `quantum` bounds each guest instruction slice. `realtime_quantum` additionally caps the slice once the elapsed-time firmware timer is running (default 10,000 instructions). `max_quanta` limits slices. `stack_alignment` affects the separate HLE task scheduler. |
| `timer` | `callback`: integer code address; `tick_hz`: positive integer or rational string, default `"650/3"` Hz; `quanta_per_tick`: positive integer; `enabled`: boolean. Real-time mode uses exact integer arithmetic; deterministic mode queues ticks using `quanta_per_tick` (default ten). `--tick-hz 100` and existing integer profiles remain supported. |
| `mmio` | `pages`: array of page addresses; `ranges`: array of `[base, length]` pairs; `default`, `poll_limit`, `clock_delay_reads`: integers; `defaults`: dictionary keyed by lowercase `hex(address)` strings; `gpio_latches`, `lcd_data_context`, `native_audio_worker`, `unsupported_smaf_failure`, `null_text_store`, `null_ringtone_store`, `shared_handshake`, `dsp_init_completion`: booleans. |
| `display` | `framebuffer`, `width`, `height`, `bpp`, `flush`: integers; `scale`: `auto` (default) or integer 1–16; `bit_order`: `lsb` or `msb`; `palette`, `plane_order`: integer arrays; `show_secondary`, `dump_frames`, `startup_logo`: booleans. Secondary equivalents are `secondary_framebuffer`, `secondary_width`, `secondary_height`, `secondary_bpp`, `secondary_flush`, `secondary_bit_order`, `secondary_palette`, `secondary_plane_order`. |
| `input` | `callback`, `message_id`, `destination`: integers; `allow_any`: boolean, default false; `numpad_arrangement`: `phone` (default) or `original`; `bindings`: binding-object array; `virtual_rows`: arrays of logical key names. See [controls.md](controls.md) for binding fields, scancode identities and replacement behavior. |
| `audio` | `enabled`, `playback`, `keyclick_fallback`, `wav_dump`, `smaf_scores`: booleans; `volume`: number from 0 to 1; `sample_rate`, `click_frequency`, `click_duration_ms`: integers. See [audio](audio.md). |
| `sim` | `presence_detection`, `inserted`, `pin_required`: booleans; `operator_name`, `imsi`, `iccid`, `pin`: strings; `service_quantum`: positive integer. See [SIM](sim.md). |
| `network` | `local_registration`: boolean, default true; local registration with unavailable network service. |
| `battery` | `full`: boolean, default true; calibrated charged ADC input. |
| `nvram` | `base`, `size`, `sector_size`: integers; `path`: string; `fresh`, `read_only`: booleans. Default size is 1 MiB, sector size 64 KiB. Geometry is emulator policy. |
| `hle` | `services`: dictionary keyed by resident address strings; `quarantine_tasks`: reserved array, currently not consulted. Actual quarantine uses each service policy's explicit `allowed_tasks`. |
| `diagnostics` | `rtos_detail`: boolean, default false. Enable entry/return inspection of all known RTOS services; normal mode retains task/queue observation and callback safety checks. |
| `milestones` | `gui_entry`, `gui_loop`: integer code addresses used for observation. Additional arbitrary milestone fields cannot be added through configuration. |

Region sizes and quantum must be positive; the main display height must be divisible by eight. Mapped bases must satisfy the backend's page alignment and overlap checks. Display palettes must match the chosen bit depth. The current constructor does not expose every native RTOS address through this schema.

## Address conventions

The automatic BIF detector recognizes two little-endian words whose `end - start` equals file length minus eight. It maps the payload after those eight bytes at `start`. `format=raw` retains every file byte; without `image_base`, the first word still supplies the base. `format=bif` requires a valid header. The loader records the image hash for diagnostics and does not require a particular hash or filename.

Three coordinate conventions coexist and must not be mixed:

| Setting or value | Interpretation |
|---|---|
| `boot.entry_offset`, `boot.cpsr_offset`, `cpu.halfword_file_offsets`, `cpu.thumb_bx_pc_file_offsets` | File coordinates; effective instruction address is `image_base + file_offset - payload_offset`. |
| `boot.continuation_offset` | Offset of a pointer word in the complete original file. The pointer's stored value is an absolute guest address. |
| `timer.callback`, `input.callback`, display flush hooks, GUI milestone hooks | Legacy analysis code addresses: the configured value is reduced by `payload_offset`. For example `0x01028991` becomes callable Thumb address `0x01028989` for an eight-byte BIF header. These settings are not automatically rebased when changing `image_base`. |
| Memory bases, MMIO addresses, framebuffers, queue/TCB pointers and data read from firmware | Absolute guest addresses. Do not subtract the header size or add the image base. |
| Explicit `boot.entry` | Absolute guest entry; bit 0 selects Thumb. With no explicit entry, the offset calculation and `boot.thumb` choose entry/state. |

The copied native RTOS observer separately resolves old wrapped resident references with `(image_base - payload_offset + old_reference) & 0xFFFFFFFF`. Actual missing calls in `0xFFFE0000..0xFFFFFFFF` remain a separate HLE boundary.

## Evidence-supported policy switches

The MMIO compatibility switches, bootstrap assertions and timer default to enabled, except that `mmio.lcd_data_context` defaults to false; NVRAM fresh/read-only default to false. Disabling a prerequisite can intentionally leave the original firmware polling or produce a diagnostic trap.

- `boot.assertions`: observes and checks the original CPSR/stack, scatterload and vector sequence; it does not execute bootstrap on the firmware's behalf.
- `cpu.native_hooks=auto`: uses the native alignment filter and block-history ring when the helper is available; otherwise retains the full Python implementation. `python` forces the fallback and `native` requires the helper. Runtime summaries report the selected backend. See [native-hooks.md](../../shared/native-hooks.md).
- `diagnostics.rtos_detail=true`: restores full service entry/return snapshots for investigation at a substantial performance cost. It does not change native RTOS execution.
- `cpu.halfword_policy=bytewise-scoped`: permits only the configured, instruction-verified trailing repair and conditional leading-byte branches of the packed NOR writer, with source reads inside main RAM. `strict` rejects that access. This is a tentative compatibility policy, not generic ARMv4 unaligned-halfword behavior.
- `cpu.thumb_bx_pc_policy=word-align-scoped`: aligns the ARM target only at the configured, signature-verified numeric conversion thunk. This form of Thumb BX PC is architecturally unpredictable; `strict` stops with a diagnostic. See [Converter compatibility](converter.md).
- `mmio.gpio_latches`: updates the evidenced GPIO data/direction set/clear aliases. External sampled input remains separate.
- `mmio.shared_handshake`: supplies `0x110` at the identified first shared-handshake read. `mmio.dsp_init_completion`: consumes the identified DSP initialization ring transaction. Both are scoped emulated device completions.
- `mmio.native_audio_worker`: at verified channel-4 stop waits (inactive, combined start/stop or matching active stop), runs the original guest worker. It checks the request, native task/stack and return state and restores the full interrupted CPU context. It does not implement complete FIQ routing or audio output.
- `mmio.unsupported_smaf_failure`: returns failure (-1) only at the verified task8/channel4 audio-start boundary for recognized checksum-valid unsupported MTR synthesis. Original firmware executes its cleanup; supported ATR waves and unknown/unrelated requests retain existing behavior. See [language-settings.md](language-settings.md).
- `mmio.null_ringtone_store`: accepts only the verified ringtone destructor's zero byte write to `0x40C`, with instruction, register, stack and owner checks. The original audio-stop helper continues executing. Independent tentative write-only policy; see [Ring-tone evidence](ringtone.md).
- `mmio.null_text_store`: accepts only the verified original simple-text wrapper's two-byte write to `0x1A`, checking the opcode, null argument and saved call provenance. Other low-address accesses still trap. This is a tentative write-only bus policy; it does not establish a zero-page vector or RAM alias.
- `timer.enabled`: queues the original guest tick callback. Logical key injection also calls original firmware allocation/queue code. Altering the cadence can expose initialization-order assumptions; it is not a calibrated physical clock.
- `nvram.fresh`: starts erased and atomically replaces the configured NVRAM file on save. `nvram.read_only`: rejects program/erase and prevents persistence, including when combined with `fresh`.

Generic MMIO reads use a written shadow or the configured fallback; explicit device models take precedence. Setting a fallback is not equivalent to implementing an unknown device protocol. Use its trace and polling blocker to establish the required behavior.

HLE `services` entries can select `stateful`, `synthetic_completion`, `strict_trap`, or `block_unsupported_task`. Unknown addresses always trap even if given a generic completion policy. Known handlers enforce their own contracts. Unsupported-task blocking requires explicit `allowed_tasks` and rejects the GUI/dependencies identified in the HLE graph. The shipped native firmware runs its copied RTOS and does not use HLE task quarantine.

## Run controls and variants

`--output` selects trace/snapshot/frame files. `--trace` accepts comma-separated categories; assertion, bootstrap and poll diagnostics remain enabled. `--stop-at` stops when a named observed milestone is reached. `--max-quanta 0` runs until window close, interruption or a diagnostic; a positive budget returning `budget_exhausted` has exit status 2. Successful milestone/window completion returns 0; handled errors return 1; keyboard interruption returns 130. `--headless` disables the window. Windowed runs default to `--realtime`: elapsed host monotonic time becomes tick deltas for the original timer callback, anchored only when that timer is ready. Headless runs default to `--deterministic`, using the configured quanta per tick. Either flag explicitly overrides the default. Real-time timing is host policy, not cycle-accurate hardware emulation; it continues measuring time while a callback waits for a safe native task.

`--input-script` accepts the event-array format in `examples/dial-1.json`: `physical`, `action` (1 down, 0 up), and optional `after`, `quanta`, `tick` conditions. Conditions combine, and each event is delivered once through the same physical scancode map as the window. The no-input control in the runtime discoveries verifies that the documented digit-entry frame depends on the injected key.

A related image requires new bootstrap, callback, MMIO and native RTOS evidence. Changing geometry or entry addresses alone is insufficient: current-task globals, TCB layout, queue tables, task descriptors, input destination, timer semaphore and the two narrow deferred/low-bus policies still contain W5200-specific contracts in source. Keep uncertain policies disabled until their original instruction and state predicates have been validated. Configuration cannot make an unsupported variant equivalent to the tested firmware.

Validation: the actual `load_config` implementation loaded both shipped `profiles/lg-w5200.json` and `examples/related-image.toml`; the JSON exactly matched built-in defaults. Both input examples parsed with each profile. The documented boolean/hex overrides were accepted, and unknown keys, integer-as-boolean and `nvram.path=null` were rejected. This parser validation does not claim that the illustrative variant boots.

## Startup, SIM, sound and console

Windowed runs continue until closed by default. Use an explicit --max-quanta budget for a bounded window run; headless runs retain the configured finite budget.

- display.startup_logo enables the animated LG kaleidoscope until the first main LCD flush. It never writes guest framebuffer memory.
- sim.inserted chooses startup card presence (--sim). F9 or the **SIM** menu requests insertion/removal during execution through the original detector. sim.presence_detection=false disables the scoped host presence predicate.
- sim.operator_name (--operator-name) overrides the built-in local test provider name in EF-SPN and the local operator, using 1–16 printable ASCII characters without `%` in local mode. sim.imsi, sim.iccid, sim.pin and sim.pin_required configure the synthetic local card. Card-file updates remain in memory for this process; phone NOR settings still use the separate NVRAM file. The default PIN is `1234` and starts disabled.
- sim.service_quantum bounds native UART service slices; default 1000 instructions. SIM initialization can take substantially more host quanta than absent-card startup.
- audio.enabled (--mute disables it), audio.volume (--volume,0–1), audio.playback and audio.keyclick_fallback control output. Headless mode captures audio without opening a playback device. audio.wav_dump enables audio.wav in the run's output folder. Original sampled waves, composer scores and fallback key clicks remain separately identified in snapshots. `audio.smaf_scores` (default `true`) enables bounded composer score synthesis with approximate voices while retaining the original sequence lifecycle; see [composer audio](composer-audio.md).
- `--at-console native` opens a dedicated terminal; `--at-stdio native` uses the launching terminal; `--at-socket native=127.0.0.1:PORT` opens raw TCP. Endpoints default Off. `--at-script` retains diagnostic scripts. See [AT channels](../../shared/at-interfaces.md).
- `--enable-internet` starts the window with WAP enabled. `--wap-udp-adapter HOST:PORT` selects a gateway and connects at startup in headless mode. [Internet setup](README.md#internet)


`network.local_registration=true` enables the [local mobility endpoint](local-network.md)
after original SIM/PIN readiness. Outgoing establishment gets native unavailable
responses. `battery.full=true` supplies charged ADC channel11 input while the
original averaging and thresholds run; see [battery](battery.md). Set either
false to disable that policy independently. CLI summaries and snapshots identify
the policies and their observed native state.

The **Emulation** dropdown includes secondary display visibility, Auto/fixed
scale, numpad arrangement, Direct typing, rotation controls and save states. AT endpoints use **Interfacing**. **Phone** contains **Reboot phone** and **Change language**. **NVRAM** contains shared storage import, export and reset.
**SIM** contains insertion/removal. Menu changes last for this run;
use `--set` or save a profile to choose startup settings. Hiding the secondary
LCD affects presentation only; the firmware still owns and flushes both buffers.

`display.scale=auto` is the default. Resizing the window selects the largest
integer scale that fits the displays and controls. The available desktop or
user-resized area is retained separately from the fitted window; changing
secondary visibility or returning to Auto recalculates from that area.
Fixed values 1–16 remain
supported; existing integer-scale profiles still load. `display.show_secondary`
defaults to true.

`input.allow_any=false` preserves the physical handset keypad mapping. When
enabled, host text uses the original firmware character-input path; the current
widget and installed fonts determine what can be entered. Non-text controls
retain their evidenced handset mappings. See [controls](controls.md) for limits.

Socket defaults are shared host preferences `at_socket_host` and `at_socket_port`.
They never enable a listener automatically.


`input.numpad_arrangement=phone` is the current ergonomic mapping (physical
Numpad7/8/9 send phone digits 1/2/3). `original` maps each physical number to its
printed digit. Navigation and non-digit controls are unaffected. Explicit
`input.bindings` retain precedence over either built-in arrangement. Changing
the dropdown releases held keys before replacing the mapping.

**Reboot phone** boots the same external firmware again with saved NVRAM and current
emulation settings. **Reset NVRAM** clears the configured data file after its
confirmation and reboots erased; it does not delete the firmware. Read-only
NVRAM cannot be imported or reset from the menu, but can be exported.
See [portable NVRAM](../../shared/nvram.md) for metadata and import behavior,
and [reset](runtime-session.md) for lifecycle,
recording and persistence details.

## Clock and LCD diagnostics

The default clock is exactly 650/3 Hz, inferred from the original game delay
conversion; see [game timing](game-timing.md). Use `--tick-hz 650/3` or
`--set timer.tick_hz=650/3` to select it explicitly. Snapshots include the exact
rate numerator/denominator and fractional-tick remainder. Explicit legacy
100 Hz configurations retain that requested rate.

`mmio.lcd_data_context=false` is the default. Every LCD byte still executes and
updates device shadows, counters and recent-write history. Repeated byte stores
to the two known LCD data ports omit repeated task/PC lookup and mark the record
`context_sampled: false`. First accesses, commands, other widths and other MMIO
retain full context. Set `mmio.lcd_data_context=true` for per-byte task/PC
diagnostics, at a substantial performance cost.
