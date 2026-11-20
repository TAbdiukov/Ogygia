# Shared emulator components and phone models

LG W5200, Alcatel OT-715, OT-756 and OT-208 compose reusable ARM/image/memory
components. `phoneemu` contains no imports of `w5200`; the selected bundled
device contract resolves its model entrypoints. LG uses
`w5200.models.lg_w5200.machine.LGW5200Machine`; OT-715 uses `ot715.machine.OT715Machine`.
The legacy `w5200.*` import namespace, LG profiles, phone storage and capture
names remain supported. Current AT endpoint requests replace LG's retired
`at.enabled` terminal setting; see [AT interfaces](at-interfaces.md).

Each model executes original firmware UI paths and owns its hardware, loader
selection, boot contract and peripheral bindings. OT-756 uses
`ot756.machine.OT756Machine`. OT-208 uses `ot208.machine.OT208Machine` with the
ARM926 backend for ARMv5-compatible execution. Its physical CPU and clock
remain unknown. See the [OT-756](../devices/alcatel-ot756/README.md) and
[OT-208](../devices/alcatel-ot208/README.md) guides.

The shared host window owns presentation and common controls. Each model
supplies its phone bindings, supported options, SIM and serial adapters and
reset lifecycle.

Bundled `devices/<machine-id>/definition.json` files index trusted model
entrypoints, implementation authorities and evidence. The launcher reads this
versioned registry; editable host files can override only the common preference
allowlist. Memory maps and MMIO protocols remain model-owned code with focused
tests. See [device contracts](device-contracts.md) for both configuration layers
and the process for adding another phone.

## Responsibilities

The table names LG's implementation selections because the shared components
were extracted from that runtime. Each Alcatel model owns its board, timing,
IRQ, graphics and peripheral-service decisions. The bundled contracts index
those choices for [OT-715](../../devices/alcatel-ot715/definition.json),
[OT-756](../../devices/alcatel-ot756/definition.json) and
[OT-208](../../devices/alcatel-ot208/definition.json).

| Responsibility | Shared implementation | W5200-owned selection or behavior |
|---|---|---|
| ARM/Thumb execution | `phoneemu.cpu.UnicornCPU`, `CPUModel`, `BackendCapabilities` | TI925T backend, ARM7 load behavior; instruction fingerprints in `w5200.cpu_compatibility` |
| Power-on CPU state | `phoneemu.cpu.ResetState` | `models/lg_w5200/hardware.py`; original firmware still installs its own CPSR and banked stacks |
| Image parsing | `phoneemu.firmware` BIF/raw parsers | Existing auto detection and legacy raw-base inference in `w5200.loader` |
| RAM and device windows | `phoneemu.memory.AddressSpace`, `MemoryRegion` | Sizes, permissions, poison, shared regions, NOR and MMIO locations in model hardware/profile |
| Execution/bus plumbing | `phoneemu.machine.CoreMachine` | Original bootstrap observations, RTOS scheduling, resident services, SIM/AT/network/battery and compatibility policies in the LG model |
| Host/peripheral time | `phoneemu.timing.HostTickClock` | W5200 timer callback and calibrated 650/3 Hz tick remain model settings |
| Sound output and codecs | `phoneemu.audio` PCM sink, ADPCM/SMAF codecs and interfaces | `w5200.sound.W5200SoundAdapter`, native worker and score-device lifecycle |
| Local test SIM | `phoneemu.sim_card.SimCard` identity, files and T=0 commands | LG owns its native transport in `w5200.sim` |
| Screen capture and pixels | `phoneemu.display` descriptors, planar/RGB565 decoding | W5200 framebuffer/flush addresses, palettes and display declarations; phone host controls remain in `w5200.display` |
| Diagnostics | `phoneemu.trace`, `phoneemu.errors` | W5200 milestones and device-specific state |
| Host window and preferences | `phoneemu.window`, `phoneemu.device_definition` | Physical key mapping, optional features and model profile validation |
| Resumable save-state container | `phoneemu.savestates` | Explicit CPU/memory/device state coverage and safe model reconstruction |

```mermaid
flowchart TD
    LG[W5200 model and profile] --> CORE[CoreMachine]
    OT715[OT-715 model and profile] --> CORE
    OT756[OT-756 model and profile] --> CORE
    OT208[OT-208 model and profile] --> CORE
    CORE --> CPU[CPUModel and ResetState]
    CORE --> IMAGE[Independent image parser]
    CORE --> RAM[AddressSpace and MemoryRegion]
    LG --> RTOS[W5200 bootstrap, RTOS and peripherals]
    LG --> SOUND[W5200 sound adapter]
    SOUND --> PCM[Shared PCM sink and codecs]
    LG --> LCD[W5200 flush bindings]
    LCD --> FRAME[Shared screen descriptors and capture]
    LG --> LGSIM[LG SIM transport]
    OT715 --> OTSIM[OT-715 C300 serial and IRQ8]
    LGSIM --> CARD[Shared local test card]
    OTSIM --> CARD
    OT756 --> SIM756[OT-756 card transport and IRQ8]
    SIM756 --> CARD
    OT208 --> SIM208[OT-208 card transport and source 4]
    SIM208 --> CARD
```

## CPU state, frequency and limitations

Construction creates the selected CPU and applies `ResetState` **before** the
image parser is called. Reset entries set r0..r12, SP, LR, PC and optionally CPSR;
`None` preserves the fresh backend value. A CPU reset restores pristine banked
state while retaining mapped memory/hooks. Restarting the whole W5200 session
still constructs a fresh machine and executes the original bootstrap.

OT-715 selects explicit ARM7-compatible reset state at address zero. Shared `take_exception`
enters IRQ/FIQ and synchronous exceptions using real banked LR/SPSR; the optional
native SWI/undefined vector hooks are enabled only by the OT-715 model. LG's existing
exception behavior is unchanged. `AddressSpace.map_shared`/`map_alias` optionally
share storage between real executable mappings, while ordinary `map` retains its
existing backend allocation. Physical remap decisions belong to each board.

Parsing does not execute firmware or change CPU state. The W5200 model installs
its verified instruction-policy sites after resolving file offsets, maps the
image/devices, then selects the firmware entry. It does not pre-install the
firmware's 0xD3 CPSR, stacks, vectors or scatterload results. All scoped opcode
fingerprints belong to its model policy, rather than the shared CPU.

`CPUModel` selects the TI925T/ARMv4T or ARM926/ARMv5TEJ Unicorn backend and little
or big byte order. Actual ARM and Thumb execution is tested in both byte orders.
ARM7 unaligned-load correction and model-scoped exceptions currently support
little endian only. Unsupported combinations fail explicitly. The selected
backend is not an independent silicon-conformance implementation of every ARM7
instruction or undefined behavior.

`clock_hz` is optional nominal hardware metadata, not a conversion from host
quanta to cycles. W5200's CPU frequency is currently unknown and stays `None`.
Its calibrated 650/3 Hz OS/peripheral tick is separate. Execution remains
instruction-budget based, not cycle accurate; changing nominal metadata does
not speed up the guest. Profiles for a future model must establish CPU frequency
and interrupt/timer behavior separately.

## RAM, executable code and caches

A `MemoryRegion` declares base, exact byte size, permissions, optional initial
fill and cache policy. RAM may be data-only or executable. No model-independent
loader copies a firmware scatter table into RAM. The W5200 firmware continues
to copy and clear RAM, install vectors and execute its own RAM-resident code.
Synthetic alternate-board tests likewise copy code using guest instructions and
then execute it from RAM.

Unicorn maps pages, but the model's exact extent is enforced for guest execution.
Guest reads, writes and instruction fetches that enter or straddle padding
beyond a partial final page trap. Region overlap, address overflow and invalid
permissions are rejected.
MMIO callbacks preserve the original ARM/Thumb store width even when the backend
splits a transaction, including odd NOR halfword commands.

Only unified storage is implemented. There is no modeled instruction/data cache,
cache latency or split-cache maintenance; unknown cache policies fail instead of
being ignored. Guest stores retain the backend's executable-RAM behavior. For
explicit host debugger/code installation, `memory.write_code(address, bytes)`
also invalidates translated code. Ordinary `write` is a data operation and does
not pretend to be a CPU cache-management instruction. Ordinary RAM is
backend-owned. Opt-in shared/alias mappings use host backing retained for the
backend's lifetime, so aliases expose the same bytes. Guest writes through a
writable alias invalidate affected executable peers before the next instruction;
`write_code` also invalidates those peers. This translation maintenance does not
model a physical instruction cache or a firmware RAM anchor.

## Images, audio and screens

BIF start/end fields are a little-endian **file protocol**, independent of CPU
endianness. Generic raw parsing preserves every byte and requires an explicit
base; page alignment belongs to the mapper. The W5200 compatibility loader keeps
its historical first-word base inference for existing raw input/configuration.
Neither parser compiles reference C or embeds a firmware image.

Shared sound components accept PCM/tones or decode bounded SMAF/ADPCM data without
loading a phone or CPU. A phone-specific sound device drives that sink and owns
its chip protocol. W5200 retains its native callbacks, approximate
Composer voices, repeat/stop/completion behavior and unsupported-format policy.
This is not a new complete Yamaha chip emulator; the old sound-port register
shadow is unchanged. See [audio](../devices/lg-w5200/audio.md) for the explicit device/output split.

OT-715 owns its DSP mailbox, native SEQ/IAL/VOX request lifecycles and resource
authorization. It uses shared PCM output and bounded host synthesis, plus an
independent GSM-HR decoder for supported VOX resources. Its virtual calibration
and approximate instruments are device policies, not shared audio defaults;
see [OT-715 ringtone evidence](../devices/alcatel-ot715/ot715-ringtone-previews.md)
and [VOX playback](../devices/alcatel-ot715/ot715-vox-playback.md).

OT-208 captures MIDI bytes from guarded native requests and uses the shared
`HostAudio` sink for approximate PCM output. The board model owns the request
history and virtual DSP inputs. Mixer events leave guest execution and timing
under device control. See [OT-208 host MIDI audio](../devices/alcatel-ot208/host-midi-audio.md).

Shared screen descriptors carry independent dimensions, buffer addresses and
pixel formats. The current W5200 planar main/secondary screens are unchanged;
other descriptors can use alternate dimensions, optional screens and RGB565.
Capture does not know firmware flush addresses. A model supplies the observer or
hardware event that triggers it. See [screen formats](display-core.md).

## Starting a new model

A model composes these real components; it does not inherit the W5200 ABI:

```python
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.trace import Trace

# Illustrative board addresses, not a claim about a particular handset.
trace = Trace("artifacts/devices/candidate-board/latest")
core = CoreMachine(CPUModel("ARM926", endianness="little", clock_hz=None),
                   reset_state=ResetState(), trace=trace)
image = core.load_image("external.raw", format="raw", base=0x00100000)
core.map_image(permissions="rx")
core.memory.map(MemoryRegion(0x20000000, 0x10000, "work RAM", "rwx", 0))
core.cpu.branch(image.base)  # A real model must establish its own reset entry.
try:
    result = core.run(10, quantum=1000)
finally:
    trace.close()
```

Replace the illustrative choices with verified CPU/reset, image and memory data.
Attach the model's device windows with `map_device`, its sound device to a shared
PCM sink, and its screen descriptors to capture. Own the model's interrupts,
scheduler and firmware hooks in that model; override the bounded bare-machine
loop only when those requirements are understood. Keep unsupported operations
explicit, and retain external-firmware regression tests for each model.

## Validation

Shared-core tests execute a non-LG raw program with all `w5200` imports blocked.
They cover reset observed inside the parser, guest-written executable RAM,
self-modifying code, host translated-code invalidation, both endian memory/device
transactions, data-only RAM, exact bounds and invalid cache configurations.
Separate image, CPU, PCM and screen tests enforce their dependency boundaries.
The existing real-firmware suite remains the behavioral oracle for W5200,
including bootstrap/vector assertions, RTOS, both displays, key events, NVRAM,
SIM, AT, language/Names/Converter/ringtone regressions and Composer playback.
